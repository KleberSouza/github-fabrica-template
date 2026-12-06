#!/usr/bin/env python3
"""Verifica limiares de cobertura de linhas no CI da fábrica.

Suporta automaticamente dois formatos JSON de cobertura:

1. Istanbul / Jest / Vitest ``json-summary`` (ex.: ``coverage/coverage-summary.json``):
   ``{"total": {"lines": {"total": N, "covered": N, "pct": X}}, "<caminho>": {"lines": ...}}``
2. coverage.py ``coverage json`` (ex.: ``coverage.json``):
   ``{"files": {"<caminho>": {"summary": {"covered_lines": N, "num_statements": N, "percent_covered": X}}}, "totals": ...}``

A cobertura é calculada por **agregação de linhas** (soma de linhas cobertas dividida pela
soma do total de linhas do grupo), e nunca por média simples dos percentuais de cada arquivo.

Quando ``--core-path`` é informado (um prefixo ou vários separados por vírgula), os
arquivos são divididos em dois grupos:
- **Núcleo**: arquivos cujo caminho relativo começa por algum dos prefixos informados (limiar ``--core-min``).
  Se nenhuma linha for encontrada no núcleo, o resultado é falha explícita.
- **Resto**: todos os demais arquivos (limiar ``--default-min``).
  Se não houver linhas no resto, o status é ``n/a (ok)``.

Quando ``--core-path`` não é informado, todos os arquivos formam o grupo **Geral** avaliado
contra ``--default-min``.

Códigos de saída:
- 0: todos os limiares foram atingidos.
- 1: cobertura abaixo do limiar ou grupo núcleo vazio.
- 2: arquivo ausente, ilegível, JSON inválido ou formato não reconhecido.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Any, Sequence


@dataclass(frozen=True)
class FileCoverage:
    """Contagem de linhas cobertas e totais de um único arquivo."""

    path: str
    covered: int
    total: int


@dataclass(frozen=True)
class GroupStats:
    """Estatísticas agregadas de cobertura de linhas de um grupo de arquivos."""

    name: str
    covered: int
    total: int
    files: int

    @property
    def pct(self) -> float | None:
        """Percentual agregado de linhas cobertas (ou None se total == 0)."""
        if self.total <= 0:
            return None
        return (self.covered / self.total) * 100.0


@dataclass(frozen=True)
class GroupEvaluation:
    """Resultado da avaliação de um grupo frente ao seu limiar mínimo."""

    stats: GroupStats
    threshold: float
    passed: bool
    status: str  # "OK" | "FALHA" | "n/a (ok)"
    reason: str


@dataclass(frozen=True)
class EvaluationReport:
    """Relatório completo da verificação de cobertura."""

    total: GroupStats
    core: GroupEvaluation | None
    rest: GroupEvaluation
    passed: bool


# --------------------------------------------------------------------------------------
# Normalização de caminhos
# --------------------------------------------------------------------------------------


def _normalize_prefix(prefix: str) -> str:
    """Normaliza prefixo de pasta/arquivo para comparação relativa com separador ``/``."""
    cleaned = prefix.replace("\\", "/").strip()
    if not cleaned:
        return ""
    norm = posixpath.normpath(cleaned).strip("/")
    return "" if norm == "." else norm


def normalize_path(raw_path: str, root: Path | str | None = None) -> str:
    """Converte caminho absoluto ou relativo para caminho relativo com separadores ``/``."""
    cleaned = raw_path.replace("\\", "/").strip()
    if not cleaned:
        return ""

    is_windows_abs = len(cleaned) >= 3 and cleaned[1] == ":" and cleaned[2] == "/"
    is_posix_abs = cleaned.startswith("/")

    if (is_posix_abs or is_windows_abs) and root is not None:
        root_candidates: list[str] = []
        raw_root = str(root).replace("\\", "/").rstrip("/")
        if raw_root:
            root_candidates.append(raw_root)
        try:
            resolved_root = str(Path(root).resolve()).replace("\\", "/").rstrip("/")
            if resolved_root and resolved_root not in root_candidates:
                root_candidates.append(resolved_root)
        except OSError:
            pass

        for candidate in root_candidates:
            try:
                rel = PurePosixPath(cleaned).relative_to(PurePosixPath(candidate))
                norm_rel = posixpath.normpath(rel.as_posix())
                return "" if norm_rel == "." else norm_rel
            except ValueError:
                continue

        try:
            rel_resolved = Path(cleaned).resolve().relative_to(Path(root).resolve())
            norm_rel = posixpath.normpath(rel_resolved.as_posix())
            return "" if norm_rel == "." else norm_rel
        except (ValueError, OSError):
            pass

    norm = posixpath.normpath(cleaned)
    while norm.startswith("./"):
        norm = norm[2:]
    if is_posix_abs:
        norm = norm.lstrip("/")
    return "" if norm == "." else norm


def _parse_core_prefixes(core_path: str | None) -> tuple[str, ...]:
    """Extrai um ou mais prefixos de núcleo separados por vírgula, sem duplicatas."""
    if not core_path:
        return ()
    prefixes: list[str] = []
    for raw in core_path.split(","):
        norm = _normalize_prefix(raw)
        if norm and norm not in prefixes:
            prefixes.append(norm)
    return tuple(prefixes)


def _matches_core_prefix(rel_path: str, core_prefix: str) -> bool:
    """Verifica se ``rel_path`` pertence ao prefixo do núcleo (respeitando fronteira de segmento)."""
    if not core_prefix:
        return False
    return rel_path == core_prefix or rel_path.startswith(core_prefix + "/")


def _matches_any_core_prefix(rel_path: str, core_prefixes: Sequence[str]) -> bool:
    """Verifica se ``rel_path`` pertence a pelo menos um dos prefixos do núcleo."""
    return any(_matches_core_prefix(rel_path, prefix) for prefix in core_prefixes)


# --------------------------------------------------------------------------------------
# Parsers dos formatos suportados
# --------------------------------------------------------------------------------------


def _extract_non_negative_int(container: dict[str, Any], key: str, context: str) -> int:
    value = container.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"Campo '{key}' inválido em {context}: esperado inteiro >= 0.")
    return value


def parse_istanbul(data: dict[str, Any], root: Path | str | None = None) -> list[FileCoverage]:
    """Lê relatório Istanbul / Jest / Vitest ``json-summary``."""
    if not isinstance(data, dict) or not data:
        raise ValueError("JSON Istanbul vazio ou não é um objeto.")

    results: list[FileCoverage] = []
    saw_valid_entry = False

    for raw_key, entry in data.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("lines"), dict):
            raise ValueError(
                f"Entrada '{raw_key}' inválida no formato Istanbul: objeto 'lines' ausente."
            )
        lines = entry["lines"]
        total = _extract_non_negative_int(lines, "total", f"Istanbul['{raw_key}'].lines")
        covered = _extract_non_negative_int(lines, "covered", f"Istanbul['{raw_key}'].lines")
        if covered > total:
            raise ValueError(
                f"Linhas cobertas ({covered}) maiores que total ({total}) em '{raw_key}'."
            )
        saw_valid_entry = True
        if raw_key == "total":
            continue
        results.append(
            FileCoverage(
                path=normalize_path(str(raw_key), root),
                covered=covered,
                total=total,
            )
        )

    if not saw_valid_entry:
        raise ValueError("Formato Istanbul sem entradas válidas.")
    return results


def parse_coveragepy(data: dict[str, Any], root: Path | str | None = None) -> list[FileCoverage]:
    """Lê relatório ``coverage json`` gerado pelo coverage.py."""
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        raise ValueError("JSON coverage.py inválido: campo objeto 'files' ausente.")

    results: list[FileCoverage] = []
    for raw_path, entry in data["files"].items():
        if not isinstance(entry, dict) or not isinstance(entry.get("summary"), dict):
            raise ValueError(
                f"Entrada '{raw_path}' inválida no formato coverage.py: objeto 'summary' ausente."
            )
        summary = entry["summary"]
        total = _extract_non_negative_int(
            summary, "num_statements", f"coverage.py['{raw_path}'].summary"
        )
        covered = _extract_non_negative_int(
            summary, "covered_lines", f"coverage.py['{raw_path}'].summary"
        )
        if covered > total:
            raise ValueError(
                f"Linhas cobertas ({covered}) maiores que num_statements ({total}) em '{raw_path}'."
            )
        results.append(
            FileCoverage(
                path=normalize_path(str(raw_path), root),
                covered=covered,
                total=total,
            )
        )
    return results


def parse_coverage_data(data: Any, root: Path | str | None = None) -> list[FileCoverage]:
    """Detecta automaticamente o formato (coverage.py ou Istanbul) e extrai os arquivos."""
    if not isinstance(data, dict) or not data:
        raise ValueError("Arquivo de cobertura deve conter um objeto JSON não vazio.")

    if "files" in data and isinstance(data["files"], dict):
        return parse_coveragepy(data, root)

    if "total" in data and isinstance(data["total"], dict) and isinstance(data["total"].get("lines"), dict):
        return parse_istanbul(data, root)

    # Aceita também Istanbul json-summary sem a chave 'total', desde que entradas tenham 'lines'
    first_val = next(iter(data.values()))
    if isinstance(first_val, dict) and isinstance(first_val.get("lines"), dict):
        return parse_istanbul(data, root)

    raise ValueError(
        "Formato de cobertura não reconhecido: esperado coverage.py ('files') "
        "ou Istanbul json-summary ('total.lines')."
    )


# --------------------------------------------------------------------------------------
# Agregação e avaliação de limiares
# --------------------------------------------------------------------------------------


def aggregate(
    files: Sequence[FileCoverage],
    core_path: str | None = None,
) -> tuple[GroupStats, GroupStats | None, GroupStats]:
    """Agrega linhas cobertas e totais para Total geral, Núcleo (opcional) e Resto/Geral."""
    core_prefixes = _parse_core_prefixes(core_path)

    total_cov = sum(f.covered for f in files)
    total_lines = sum(f.total for f in files)
    total_stats = GroupStats(
        name="Total geral",
        covered=total_cov,
        total=total_lines,
        files=len(files),
    )

    if not core_prefixes:
        general_stats = GroupStats(
            name="Geral",
            covered=total_cov,
            total=total_lines,
            files=len(files),
        )
        return total_stats, None, general_stats

    core_files = [f for f in files if _matches_any_core_prefix(f.path, core_prefixes)]
    rest_files = [f for f in files if not _matches_any_core_prefix(f.path, core_prefixes)]
    core_label = ", ".join(core_prefixes)

    core_stats = GroupStats(
        name=f"Núcleo ({core_label})",
        covered=sum(f.covered for f in core_files),
        total=sum(f.total for f in core_files),
        files=len(core_files),
    )
    rest_stats = GroupStats(
        name="Resto",
        covered=sum(f.covered for f in rest_files),
        total=sum(f.total for f in rest_files),
        files=len(rest_files),
    )
    return total_stats, core_stats, rest_stats


def _meets_threshold(covered: int, total: int, threshold: float) -> bool:
    """Compara covered/total * 100 >= threshold sem erro de ponto flutuante."""
    lhs = Decimal(covered) * Decimal(100)
    rhs = Decimal(str(threshold)) * Decimal(total)
    return lhs >= rhs


def evaluate(
    files: Sequence[FileCoverage],
    *,
    default_min: float,
    core_path: str | None = None,
    core_min: float = 90.0,
) -> EvaluationReport:
    """Avalia grupos agregados contra os limiares configurados."""
    total_stats, core_stats, rest_stats = aggregate(files, core_path=core_path)

    core_eval: GroupEvaluation | None = None
    if core_stats is not None:
        if core_stats.total == 0:
            core_eval = GroupEvaluation(
                stats=core_stats,
                threshold=core_min,
                passed=False,
                status="FALHA",
                reason="nenhuma linha encontrada no prefixo de núcleo informado",
            )
        elif _meets_threshold(core_stats.covered, core_stats.total, core_min):
            core_eval = GroupEvaluation(
                stats=core_stats,
                threshold=core_min,
                passed=True,
                status="OK",
                reason="atingiu o limiar mínimo do núcleo",
            )
        else:
            core_eval = GroupEvaluation(
                stats=core_stats,
                threshold=core_min,
                passed=False,
                status="FALHA",
                reason=f"abaixo do limiar mínimo de {core_min:.2f}%",
            )

    if rest_stats.total == 0:
        rest_eval = GroupEvaluation(
            stats=rest_stats,
            threshold=default_min,
            passed=True,
            status="n/a (ok)",
            reason="nenhuma linha neste grupo",
        )
    elif _meets_threshold(rest_stats.covered, rest_stats.total, default_min):
        rest_eval = GroupEvaluation(
            stats=rest_stats,
            threshold=default_min,
            passed=True,
            status="OK",
            reason="atingiu o limiar mínimo padrão",
        )
    else:
        rest_eval = GroupEvaluation(
            stats=rest_stats,
            threshold=default_min,
            passed=False,
            status="FALHA",
            reason=f"abaixo do limiar mínimo de {default_min:.2f}%",
        )

    passed = rest_eval.passed and (core_eval.passed if core_eval is not None else True)
    return EvaluationReport(
        total=total_stats,
        core=core_eval,
        rest=rest_eval,
        passed=passed,
    )


# --------------------------------------------------------------------------------------
# Formatação de saída (terminal, GITHUB_STEP_SUMMARY e GITHUB_OUTPUT)
# --------------------------------------------------------------------------------------


def _fmt_pct(pct: float | None) -> str:
    return "n/a" if pct is None else f"{pct:.2f}%"


def _fmt_output_pct(pct: float | None) -> str:
    return "n/a" if pct is None else f"{pct:.2f}"


def format_markdown_report(report: EvaluationReport) -> str:
    """Formata tabela Markdown legível em pt-BR para terminal e GITHUB_STEP_SUMMARY."""
    lines = [
        "### Cobertura de linhas",
        "",
        "| Grupo | Arquivos | Linhas cobertas | Total de linhas | Cobertura | Limiar | Status |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]

    if report.core is not None:
        c = report.core
        lines.append(
            f"| {c.stats.name} | {c.stats.files} | {c.stats.covered} | {c.stats.total} | "
            f"{_fmt_pct(c.stats.pct)} | {c.threshold:.2f}% | {c.status} |"
        )
        r = report.rest
        lines.append(
            f"| {r.stats.name} | {r.stats.files} | {r.stats.covered} | {r.stats.total} | "
            f"{_fmt_pct(r.stats.pct)} | {r.threshold:.2f}% | {r.status} |"
        )
        overall_status = "OK" if report.passed else "FALHA"
        lines.append(
            f"| **{report.total.name}** | **{report.total.files}** | **{report.total.covered}** | "
            f"**{report.total.total}** | **{_fmt_pct(report.total.pct)}** | - | **{overall_status}** |"
        )
    else:
        r = report.rest
        lines.append(
            f"| {r.stats.name} | {r.stats.files} | {r.stats.covered} | {r.stats.total} | "
            f"{_fmt_pct(r.stats.pct)} | {r.threshold:.2f}% | {r.status} |"
        )

    failures: list[str] = []
    if report.core is not None and not report.core.passed:
        failures.append(f"- {report.core.stats.name}: {report.core.reason}")
    if not report.rest.passed:
        failures.append(f"- {report.rest.stats.name}: {report.rest.reason}")
    if failures:
        lines.append("")
        lines.append("Motivos de reprovação:")
        lines.extend(failures)

    lines.append("")
    return "\n".join(lines)


def write_summary_file(path: Path, markdown: str) -> None:
    """Anexa a tabela Markdown ao arquivo de resumo (ex.: GITHUB_STEP_SUMMARY)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(markdown)
        if not markdown.endswith("\n"):
            fh.write("\n")


def write_output_file(path: Path, report: EvaluationReport) -> None:
    """Anexa ``coverage=<pct>`` e ``core-coverage=<pct>`` no formato do GITHUB_OUTPUT."""
    total_val = _fmt_output_pct(report.total.pct)
    core_val = _fmt_output_pct(report.core.stats.pct) if report.core is not None else "n/a"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(f"coverage={total_val}\n")
        fh.write(f"core-coverage={core_val}\n")


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Verifica limiares de cobertura de linhas em relatórios JSON "
            "(Istanbul json-summary ou coverage.py)."
        )
    )
    parser.add_argument(
        "--file",
        required=True,
        dest="coverage_file",
        help="Caminho do arquivo JSON de cobertura.",
    )
    parser.add_argument(
        "--core-path",
        default="",
        help=(
            "Um ou mais prefixos de caminho relativo do grupo núcleo separados por vírgula "
            "(ex.: packages/split-core ou .github/hooks/scripts,.factory/scripts)."
        ),
    )
    parser.add_argument(
        "--core-min",
        type=float,
        default=90.0,
        help="Limiar mínimo de cobertura (%%) para o grupo núcleo (padrão: 90).",
    )
    parser.add_argument(
        "--default-min",
        type=float,
        required=True,
        help="Limiar mínimo de cobertura (%%) para o resto (ou grupo geral).",
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Diretório raiz usado para relativizar caminhos absolutos (padrão: diretório atual).",
    )
    parser.add_argument(
        "--summary-file",
        default=None,
        help="Arquivo para anexar a tabela Markdown de resumo (ex.: $GITHUB_STEP_SUMMARY).",
    )
    parser.add_argument(
        "--output-file",
        default=None,
        help="Arquivo para anexar saídas chave=valor (ex.: $GITHUB_OUTPUT).",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    coverage_path = Path(args.coverage_file)

    if not coverage_path.is_file():
        print(
            f"[ERRO] Arquivo de cobertura não encontrado: {coverage_path}",
            file=sys.stderr,
        )
        return 2

    try:
        raw_text = coverage_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
        files = parse_coverage_data(data, root=Path(args.root))
    except (OSError, ValueError) as exc:
        print(
            f"[ERRO] Falha ao ler relatório de cobertura '{coverage_path}': {exc}",
            file=sys.stderr,
        )
        return 2

    report = evaluate(
        files,
        default_min=args.default_min,
        core_path=args.core_path or None,
        core_min=args.core_min,
    )
    markdown = format_markdown_report(report)
    print(markdown, end="")

    if args.summary_file:
        write_summary_file(Path(args.summary_file), markdown)
    if args.output_file:
        write_output_file(Path(args.output_file), report)

    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
