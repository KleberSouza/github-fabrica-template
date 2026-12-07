#!/usr/bin/env python3
"""Prepara os metadados e artefatos do deploy simulado (t0.7-deploy).

Este script é executado pelo job ``build`` de ``.github/workflows/reusable-deploy.yml``
(ou localmente para teste) usando apenas a biblioteca padrão do Python 3.12+.

Responsabilidades:
- Resolver e validar a versão SemVer com prefixo ``v`` (ou gerar uma pré-release
  determinística ``v0.0.0-sim.<YYYYMMDD>.<sha7>`` quando nenhuma tag/versão for informada).
- Coletar arquivos de artefato dentro de ``--artifacts-dir`` a partir de padrões glob
  relativos, bloqueando caminhos absolutos, ``..`` e symlinks que escapem do diretório.
- Calcular checksums SHA-256 no formato ``sha256sum`` (``<hash>  <nome>``).
- Gerar notas do Release em Markdown (pt-BR) com tabela de artefatos e aviso de
  deploy simulado.
- Decidir se o job ``release`` deve ser acionado (``should_release``): PR nunca publica,
  ``dry-run`` nunca publica e apenas ``push`` ou ``workflow_dispatch`` na branch padrão
  (``refs/heads/<default_branch>``) liberam a publicação; tags ``refs/tags/*`` são
  recusadas para alinhar com a política do environment ``production-sim``.
- Escrever saídas no formato ``GITHUB_OUTPUT`` (usando delimitador heredoc seguro para
  a lista ``files``) e resumo Markdown no ``GITHUB_STEP_SUMMARY``.

Códigos de saída:
- 0: sucesso.
- 1: erro de validação ou falha de E/S (mensagem clara em ``stderr``).
- 2: erro de uso da CLI (argumentos inválidos via ``argparse``).
"""

from __future__ import annotations

import argparse
import hashlib
import posixpath
import re
import secrets
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple, Sequence

# SemVer 2.0.0 com prefixo 'v' obrigatório (major.minor.patch sem zeros à esquerda,
# pré-release opcional após '-', metadados de build opcionais após '+').
SEMVER_TAG_RE = re.compile(
    r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)

SHA_HEX_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
DATE_YYYYMMDD_RE = re.compile(r"^\d{8}$")
HASH_CHUNK_SIZE = 65536


class ResolvedVersion(NamedTuple):
    """Versão resolvida e indicação booleana de pré-release."""

    version: str
    prerelease: bool


@dataclass(frozen=True)
class ArtifactInfo:
    """Metadados de um arquivo de artefato pronto para o Release."""

    name: str
    size: int
    sha256: str


# --------------------------------------------------------------------------------------
# Resolução de versão (SemVer)
# --------------------------------------------------------------------------------------


def _match_semver(value: str) -> tuple[bool, bool]:
    """Retorna ``(eh_valido, eh_prerelease)`` para uma string de tag SemVer."""
    match = SEMVER_TAG_RE.fullmatch(value)
    if not match:
        return False, False
    has_prerelease = match.group(4) is not None
    return True, has_prerelease


def resolve_version(
    explicit: str | None,
    ref_name: str | None,
    sha: str,
    date: str | None = None,
) -> ResolvedVersion:
    """Resolve a versão do Release e indica se é uma pré-release.

    Regras:
    1. Se ``explicit`` for informado (não vazio), valida SemVer com prefixo ``v``
       (ex.: ``v1.2.3``, ``v1.2.3-rc.1``; rejeita ``1.2.3``, ``v1.2``, ``latest``).
    2. Senão, se ``ref_name`` já for uma tag SemVer válida com prefixo ``v``, usa-a.
    3. Senão, gera ``v0.0.0-sim.<YYYYMMDD>.<sha7>`` com ``prerelease=True``.
    """
    explicit_clean = (explicit or "").strip()
    if explicit_clean:
        valid, is_pre = _match_semver(explicit_clean)
        if not valid:
            raise ValueError(
                f"Versão explícita inválida '{explicit_clean}': esperado SemVer com prefixo "
                f"'v' (ex.: v1.2.3 ou v1.2.3-rc.1)."
            )
        return ResolvedVersion(explicit_clean, is_pre)

    ref_clean = (ref_name or "").strip()
    if ref_clean:
        valid, is_pre = _match_semver(ref_clean)
        if valid:
            return ResolvedVersion(ref_clean, is_pre)

    sha_clean = (sha or "").strip()
    if not SHA_HEX_RE.fullmatch(sha_clean):
        raise ValueError(
            f"SHA de commit inválido '{sha_clean}': esperado hexadecimal entre 7 e 40 caracteres."
        )
    sha7 = sha_clean[:7].lower()

    date_clean = (date or "").strip()
    if not date_clean:
        date_clean = datetime.now(timezone.utc).strftime("%Y%m%d")
    else:
        if not DATE_YYYYMMDD_RE.fullmatch(date_clean):
            raise ValueError(
                f"Data inválida '{date_clean}': esperado formato YYYYMMDD (ex.: 20261205)."
            )
        try:
            datetime.strptime(date_clean, "%Y%m%d")
        except ValueError as exc:
            raise ValueError(
                f"Data inexistente '{date_clean}': esperado data válida no formato YYYYMMDD."
            ) from exc

    return ResolvedVersion(f"v0.0.0-sim.{date_clean}.{sha7}", True)


# --------------------------------------------------------------------------------------
# Coleta segura de artefatos
# --------------------------------------------------------------------------------------


def parse_patterns(patterns: str | Sequence[str]) -> list[str]:
    """Extrai lista de padrões glob a partir de strings separadas por linha ou vírgula."""
    raw_items: Sequence[str] = (patterns,) if isinstance(patterns, str) else patterns
    result: list[str] = []
    for item in raw_items:
        for line in str(item).splitlines():
            for part in line.split(","):
                cleaned = part.strip()
                if cleaned:
                    result.append(cleaned)
    return result


def _validate_pattern(pattern: str) -> None:
    """Rejeita padrões absolutos ou com travessia de diretório (``..``)."""
    normalized = pattern.replace("\\", "/")
    if (
        normalized.startswith("/")
        or normalized.startswith("~")
        or (len(normalized) >= 2 and normalized[1] == ":")
    ):
        raise ValueError(
            f"Padrão de artefato '{pattern}' não pode ser caminho absoluto."
        )
    segments = [seg for seg in normalized.split("/") if seg]
    if ".." in segments:
        raise ValueError(
            f"Padrão de artefato '{pattern}' não pode conter '..' (escape de diretório)."
        )


def collect_artifacts(
    artifacts_dir: Path | str,
    patterns: str | Sequence[str],
) -> list[Path]:
    """Lista arquivos de artefato em ``artifacts_dir`` que casam com ``patterns``.

    Retorna uma lista ordenada e sem duplicatas de caminhos ``Path`` dentro de
    ``artifacts_dir`` (resolvido). Lança ``ValueError`` se o diretório não existir,
    se nenhum arquivo casar ou se qualquer padrão/symlink escapar do diretório.
    """
    base_dir = Path(artifacts_dir)
    if not base_dir.exists() or not base_dir.is_dir():
        raise ValueError(f"Diretório de artefatos não encontrado: '{base_dir}'.")

    parsed = parse_patterns(patterns)
    if not parsed:
        raise ValueError("Nenhum padrão de artefato informado.")

    for pat in parsed:
        _validate_pattern(pat)

    base_resolved = base_dir.resolve(strict=True)
    matched: dict[str, Path] = {}

    for pat in parsed:
        # Normaliza prefixos redundantes como './' mantendo o glob relativo.
        clean_pat = pat.replace("\\", "/")
        while clean_pat.startswith("./"):
            clean_pat = clean_pat[2:]
        if not clean_pat:
            raise ValueError(f"Padrão de artefato inválido: '{pat}'.")

        for candidate in base_dir.glob(clean_pat):
            # Verifica escape ANTES de filtrar diretórios para capturar symlinks de pasta.
            resolved = candidate.resolve(strict=False)
            if not resolved.is_relative_to(base_resolved):
                kind = "symlink" if candidate.is_symlink() else "caminho"
                raise ValueError(
                    f"Artefato '{candidate}' ({kind}) escapa do diretório permitido "
                    f"'{base_resolved}'."
                )

            if candidate.is_symlink() and not resolved.exists():
                raise ValueError(f"Symlink quebrado encontrado nos artefatos: '{candidate}'.")

            if resolved.is_dir():
                continue

            if resolved.is_file():
                rel_posix = posixpath.normpath(
                    candidate.relative_to(base_dir).as_posix()
                )
                matched[rel_posix] = base_resolved / rel_posix

    if not matched:
        raise ValueError(
            f"Nenhum artefato encontrado em '{base_dir}' para os padrões: {', '.join(parsed)}."
        )

    return [matched[key] for key in sorted(matched)]


# --------------------------------------------------------------------------------------
# Checksums SHA-256 e staging
# --------------------------------------------------------------------------------------


def sha256_file(path: Path | str) -> str:
    """Calcula o hash SHA-256 em hexadecimal minúsculo de um arquivo."""
    file_path = Path(path)
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(HASH_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _display_artifact_name(file_path: Path, base_dir: Path | None) -> str:
    """Retorna nome relativo POSIX em relação a ``base_dir`` (ou o nome do arquivo)."""
    if base_dir is not None:
        base_resolved = base_dir.resolve(strict=False)
        for candidate_base in (base_dir, base_resolved):
            try:
                return file_path.relative_to(candidate_base).as_posix()
            except ValueError:
                pass
        file_resolved = file_path.resolve(strict=False)
        if file_resolved.is_relative_to(base_resolved):
            return file_resolved.relative_to(base_resolved).as_posix()
    return file_path.name


def write_checksums(
    files: Sequence[Path | str],
    out: Path | str,
    *,
    base_dir: Path | str | None = None,
) -> list[tuple[str, str]]:
    """Grava checksums no formato ``sha256sum`` (``<hash>  <nome>``) em ``out``.

    Retorna lista ordenada de pares ``(nome, sha256)``.
    """
    base_path = Path(base_dir) if base_dir is not None else None
    entries: list[tuple[str, str]] = []
    for item in files:
        file_path = Path(item)
        name = _display_artifact_name(file_path, base_path)
        entries.append((name, sha256_file(file_path)))

    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{digest}  {name}\n" for name, digest in entries]
    out_path.write_text("".join(lines), encoding="utf-8")
    return entries


def stage_artifacts(
    files: Sequence[Path | str],
    base_dir: Path | str,
    stage_dir: Path | str,
) -> list[Path]:
    """Copia os artefatos coletados para ``stage_dir`` preservando caminhos relativos."""
    base_resolved = Path(base_dir).resolve(strict=True)
    dest_root = Path(stage_dir)
    dest_root.mkdir(parents=True, exist_ok=True)
    staged: list[Path] = []
    for item in files:
        src = Path(item)
        rel = _display_artifact_name(src, base_resolved)
        dst = dest_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        staged.append(dst)
    return staged


# --------------------------------------------------------------------------------------
# Notas do Release e decisão de publicação
# --------------------------------------------------------------------------------------


def _format_size(num_bytes: int | None) -> str:
    """Formata tamanho em bytes de forma legível para humanos."""
    if num_bytes is None:
        return "-"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB ({num_bytes} B)"
    return f"{num_bytes / (1024 * 1024):.2f} MB ({num_bytes} B)"


def _coerce_artifact_entry(entry: Any) -> tuple[str, int | None, str]:
    """Normaliza ``ArtifactInfo``, tupla ``(nome, tamanho, hash)``, ``(nome, hash)`` ou dict."""
    if isinstance(entry, ArtifactInfo):
        return entry.name, entry.size, entry.sha256
    if isinstance(entry, dict):
        return str(entry["name"]), entry.get("size"), str(entry["sha256"])
    if isinstance(entry, tuple):
        if len(entry) == 3:
            return str(entry[0]), entry[1], str(entry[2])
        if len(entry) == 2:
            return str(entry[0]), None, str(entry[1])
    raise ValueError(f"Entrada de artefato inválida em files_with_hashes: {entry!r}")


def render_release_notes(
    version: str,
    sha: str,
    repo: str | None,
    run_url: str | None,
    files_with_hashes: Sequence[Any],
    approver_note: str | None = None,
) -> str:
    """Gera notas do GitHub Release em Markdown (pt-BR)."""
    sha_clean = (sha or "").strip()
    sha7 = sha_clean[:7] if sha_clean else "desconhecido"
    repo_clean = (repo or "").strip()
    run_clean = (run_url or "").strip()
    approver_clean = (approver_note or "").strip()

    if repo_clean and sha_clean:
        commit_display = f"[`{sha7}`](https://github.com/{repo_clean}/commit/{sha_clean}) (`{sha_clean}`)"
    else:
        commit_display = f"`{sha_clean or 'n/a'}`"

    run_display = f"[Ver execução no GitHub Actions]({run_clean})" if run_clean else "n/a"

    lines = [
        f"## Release `{version}`",
        "",
        "> **Aviso — deploy simulado: nenhum site publicado.** "
        "Este pacote contém apenas os artefatos de build e checksums gerados pela fábrica.",
        "",
        f"- **Versão**: `{version}`",
        f"- **Commit**: {commit_display}",
    ]
    if repo_clean:
        lines.append(f"- **Repositório**: `{repo_clean}`")
    lines.append(f"- **Workflow run**: {run_display}")
    if approver_clean:
        lines.append(f"- **Aprovação**: {approver_clean}")

    lines.extend(
        [
            "",
            "### Artefatos incluídos",
            "",
            "| Arquivo | Tamanho | SHA-256 |",
            "|---|---:|---|",
        ]
    )

    for raw in files_with_hashes:
        name, size, digest = _coerce_artifact_entry(raw)
        lines.append(f"| `{name}` | {_format_size(size)} | `{digest}` |")

    lines.extend(
        [
            "",
            "Para verificar a integridade dos arquivos baixados:",
            "",
            "```bash",
            "sha256sum -c SHA256SUMS",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def should_release(
    dry_run: bool,
    event_name: str,
    ref: str,
    default_branch: str,
) -> tuple[bool, str]:
    """Decide se o workflow deve disparar o job ``release`` (e o environment).

    Regras:
    - Em ``pull_request`` (ou ``pull_request_target``): sempre ``False`` ("PR nunca publica").
    - Se ``dry_run`` for ``True``: sempre ``False``.
    - Eventos aceitos: apenas ``push`` e ``workflow_dispatch`` (``release`` é ignorado).
    - Tags (``refs/tags/*``): sempre ``False`` (política do ``production-sim``: deploy só
      a partir da branch padrão; para versão específica use ``workflow_dispatch`` na ``main``).
    - Ref aceita: apenas ``refs/heads/<default_branch>``.
    """
    event = (event_name or "").strip().lower()
    ref_clean = (ref or "").strip()
    branch = (default_branch or "main").strip()

    if event in {"pull_request", "pull_request_target"}:
        return False, "PR nunca publica release (evento pull_request)."

    if dry_run:
        return False, "dry-run: release NÃO criado; environment não acionado."

    if event == "release":
        return False, "Evento 'release' ignorado para evitar loop recursivo."

    if event not in {"push", "workflow_dispatch"}:
        label = event or "desconhecido"
        return (
            False,
            f"Evento '{label}' não libera publicação (permitidos: push, workflow_dispatch).",
        )

    if ref_clean.startswith("refs/tags/"):
        return (
            False,
            f"Ref '{ref_clean}' recusada: deploy só a partir da {branch}; "
            "tags não publicam — política do production-sim.",
        )

    if ref_clean != f"refs/heads/{branch}":
        return (
            False,
            f"Ref '{ref_clean}' não autorizada para release "
            f"(esperado refs/heads/{branch}).",
        )

    return True, f"Publicação liberada para evento '{event}' em '{ref_clean}'."


# --------------------------------------------------------------------------------------
# Saídas para GITHUB_OUTPUT e GITHUB_STEP_SUMMARY
# --------------------------------------------------------------------------------------


def _make_safe_delimiter(value: str) -> str:
    """Gera delimitador heredoc único que não ocorre no texto de ``value``."""
    while True:
        delimiter = f"EOF_{secrets.token_hex(12)}"
        if delimiter not in value:
            return delimiter


def _sanitize_single_line(value: str) -> str:
    """Remove quebras de linha para valores de saída de linha única no GITHUB_OUTPUT."""
    return value.replace("\r", " ").replace("\n", " ").strip()


def write_output_file(
    path: Path,
    *,
    version: str,
    prerelease: bool,
    files: Sequence[str],
    checksums_file: str,
    notes_file: str,
    release: bool,
    release_reason: str,
) -> None:
    """Anexa saídas ao ``GITHUB_OUTPUT`` usando heredoc seguro para ``files``."""
    files_block = "\n".join(files)
    delimiter = _make_safe_delimiter(files_block)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(f"version={_sanitize_single_line(version)}\n")
        fh.write(f"prerelease={'true' if prerelease else 'false'}\n")
        fh.write(f"files<<{delimiter}\n")
        if files_block:
            fh.write(f"{files_block}\n")
        fh.write(f"{delimiter}\n")
        fh.write(f"checksums-file={_sanitize_single_line(checksums_file)}\n")
        fh.write(f"notes-file={_sanitize_single_line(notes_file)}\n")
        fh.write(f"release={'true' if release else 'false'}\n")
        fh.write(f"release-reason={_sanitize_single_line(release_reason)}\n")


def format_step_summary(
    *,
    version: str,
    prerelease: bool,
    sha: str,
    dry_run: bool,
    release: bool,
    release_reason: str,
    artifacts: Sequence[ArtifactInfo],
) -> str:
    """Formata resumo Markdown em pt-BR para ``GITHUB_STEP_SUMMARY``."""
    lines = [
        "### Preparação do deploy simulado (`release_prep`)",
        "",
        "| Campo | Valor |",
        "|---|---|",
        f"| **Versão** | `{version}` |",
        f"| **Pré-release** | `{'true' if prerelease else 'false'}` |",
        f"| **Commit** | `{sha[:7]}` |",
        f"| **Modo `dry-run`** | `{'true' if dry_run else 'false'}` |",
        f"| **Liberar job `release`** | `{'true' if release else 'false'}` |",
        f"| **Motivo** | {release_reason} |",
        f"| **Artefatos** | {len(artifacts)} |",
        "",
    ]

    if dry_run:
        lines.extend(
            [
                "> **dry-run: release NÃO criado; environment não acionado.**",
                "",
            ]
        )

    lines.extend(
        [
            "| Arquivo | Tamanho | SHA-256 |",
            "|---|---:|---|",
        ]
    )
    for item in artifacts:
        lines.append(f"| `{item.name}` | {_format_size(item.size)} | `{item.sha256}` |")
    lines.append("")
    return "\n".join(lines)


def write_summary_file(path: Path, markdown: str) -> None:
    """Anexa o resumo Markdown ao arquivo (ex.: ``GITHUB_STEP_SUMMARY``)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(markdown)
        if not markdown.endswith("\n"):
            fh.write("\n")


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------


def _parse_bool_flag(raw: str | bool) -> bool:
    if isinstance(raw, bool):
        return raw
    norm = raw.strip().lower()
    if norm in {"1", "true", "yes", "sim"}:
        return True
    if norm in {"0", "false", "no", "nao", "não", ""}:
        return False
    raise argparse.ArgumentTypeError(
        f"Valor booleano inválido '{raw}': esperado true ou false."
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Prepara versão SemVer, checksums SHA-256, notas de Release e decisão de "
            "publicação para o deploy simulado da fábrica."
        )
    )
    parser.add_argument(
        "--artifacts-dir",
        required=True,
        help="Diretório que contém os arquivos gerados pelo build.",
    )
    parser.add_argument(
        "--pattern",
        action="append",
        required=True,
        dest="patterns",
        help=(
            "Padrão glob relativo dentro de --artifacts-dir (pode ser repetido ou conter "
            "múltiplas linhas/vírgulas; ex.: '**/*.tar.gz')."
        ),
    )
    parser.add_argument(
        "--version",
        default="",
        help="Versão SemVer explícita com prefixo 'v' (ex.: v1.2.3 ou v1.2.3-rc.1).",
    )
    parser.add_argument(
        "--ref-name",
        required=True,
        help="Nome da ref Git (ex.: main ou v1.2.3).",
    )
    parser.add_argument(
        "--sha",
        required=True,
        help="SHA do commit alvo (7 a 40 dígitos hexadecimais).",
    )
    parser.add_argument(
        "--repo",
        default="",
        help="Repositório no formato owner/name (usado para links nas notas).",
    )
    parser.add_argument(
        "--run-url",
        default="",
        help="URL completa da execução no GitHub Actions.",
    )
    parser.add_argument(
        "--notes-file",
        default=None,
        help="Caminho de saída para as notas Markdown do Release (padrão: <artifacts-dir>/release-notes.md).",
    )
    parser.add_argument(
        "--checksums-file",
        default=None,
        help="Caminho de saída para o arquivo SHA256SUMS (padrão: <artifacts-dir>/SHA256SUMS).",
    )
    parser.add_argument(
        "--stage-dir",
        default=None,
        help="Diretório opcional para copiar os artefatos coletados preservando caminhos relativos.",
    )
    parser.add_argument(
        "--output-file",
        default=None,
        help="Arquivo para anexar saídas no formato GITHUB_OUTPUT.",
    )
    parser.add_argument(
        "--summary-file",
        default=None,
        help="Arquivo para anexar o resumo Markdown no formato GITHUB_STEP_SUMMARY.",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="Data UTC no formato YYYYMMDD para versões simuladas (padrão: data atual UTC).",
    )
    parser.add_argument(
        "--dry-run",
        nargs="?",
        const=True,
        default=False,
        type=_parse_bool_flag,
        help="Ativa modo dry-run (não libera o job release nem aciona o environment).",
    )
    parser.add_argument(
        "--event-name",
        default="",
        help="Nome do evento do GitHub Actions (ex.: push, pull_request, workflow_dispatch).",
    )
    parser.add_argument(
        "--ref",
        default="",
        help="Ref completa do GitHub Actions (ex.: refs/heads/main; refs/tags/* é recusada).",
    )
    parser.add_argument(
        "--default-branch",
        default="main",
        help="Nome da branch padrão autorizada para release (padrão: main).",
    )
    parser.add_argument(
        "--approver-note",
        default="",
        help="Nota sobre aprovação humana incluída nas notas do Release.",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    artifacts_dir = Path(args.artifacts_dir)

    try:
        resolved_version = resolve_version(
            args.version,
            args.ref_name,
            args.sha,
            args.date,
        )
        artifact_paths = collect_artifacts(artifacts_dir, args.patterns)

        checksums_path = (
            Path(args.checksums_file)
            if args.checksums_file
            else artifacts_dir / "SHA256SUMS"
        )
        notes_path = (
            Path(args.notes_file)
            if args.notes_file
            else artifacts_dir / "release-notes.md"
        )

        checksum_pairs = write_checksums(
            artifact_paths,
            checksums_path,
            base_dir=artifacts_dir,
        )
        artifacts_info = [
            ArtifactInfo(name=name, size=file_path.stat().st_size, sha256=digest)
            for file_path, (name, digest) in zip(artifact_paths, checksum_pairs, strict=True)
        ]

        if args.stage_dir:
            stage_artifacts(artifact_paths, artifacts_dir, Path(args.stage_dir))

        notes_md = render_release_notes(
            resolved_version.version,
            args.sha,
            args.repo,
            args.run_url,
            artifacts_info,
            args.approver_note,
        )
        notes_path.parent.mkdir(parents=True, exist_ok=True)
        notes_path.write_text(notes_md, encoding="utf-8")

        release_ok, release_reason = should_release(
            bool(args.dry_run),
            args.event_name,
            args.ref,
            args.default_branch,
        )

        summary_md = format_step_summary(
            version=resolved_version.version,
            prerelease=resolved_version.prerelease,
            sha=args.sha.strip(),
            dry_run=bool(args.dry_run),
            release=release_ok,
            release_reason=release_reason,
            artifacts=artifacts_info,
        )
        print(summary_md, end="")

        if args.summary_file:
            write_summary_file(Path(args.summary_file), summary_md)

        if args.output_file:
            write_output_file(
                Path(args.output_file),
                version=resolved_version.version,
                prerelease=resolved_version.prerelease,
                files=[item.name for item in artifacts_info],
                checksums_file=str(checksums_path),
                notes_file=str(notes_path),
                release=release_ok,
                release_reason=release_reason,
            )
    except (OSError, ValueError) as exc:
        print(f"[ERRO] Falha na preparação do release: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
