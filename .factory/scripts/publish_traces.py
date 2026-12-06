#!/usr/bin/env python3
"""Consolidação, resumo e preparação de publicação de traces da fábrica (t0.8-traces).

Subcomandos da CLI:
- ``merge``: junta arquivos de trace JSON, aplica aprovações obtidas da API do GitHub
  Actions, gera ``merged.json``, responde às 4 perguntas da observabilidade e grava
  Markdown para Job Summary e comentário sticky no Pull Request.
- ``stage-publish``: copia cada trace de ``merged.json`` para o caminho hierárquico
  ``traces/YYYY/MM/<repo>/<trace_id>/<stage>-<run_id>-<attempt>.json`` dentro do
  worktree da branch ``factory-data`` (idempotente se idêntico; erro claro se houver
  conflito de conteúdo). Operações ``git`` ficam no workflow, nunca neste script.

Códigos de saída:
- 0: sucesso.
- 1: erro de validação, conflito de arquivo ou falha de E/S (mensagem em ``stderr``).
- 2: erro de uso da CLI (argumentos inválidos via ``argparse``).
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

STICKY_MARKER = "<!-- factory-trace -->"

_SAFE_SEGMENT_RX = re.compile(r"[^A-Za-z0-9._-]+")
_MULTI_DASH_RX = re.compile(r"-{2,}")


# --------------------------------------------------------------------------------------
# Utilidades de normalização e ordenação
# --------------------------------------------------------------------------------------


def _sanitize_segment(raw: Any, fallback: str = "unknown") -> str:
    """Sanitiza um segmento de caminho (sem ``/``, ``..`` ou caracteres inválidos)."""
    text = str(raw if raw is not None else "").strip()
    replaced = _SAFE_SEGMENT_RX.sub("-", text)
    collapsed = _MULTI_DASH_RX.sub("-", replaced).strip(".-")
    if not collapsed or collapsed in {".", ".."}:
        return fallback
    return collapsed


def _parse_iso_timestamp(raw: Any) -> datetime | None:
    """Converte string ISO 8601 para ``datetime`` UTC-aware (ou ``None`` se inválida)."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw.strip())
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _trace_dedup_key(trace: Mapping[str, Any]) -> tuple[str, str, str, int]:
    """Chave de deduplicação: ``(trace_id, stage, run_id, run_attempt)``."""
    attempt = trace.get("run_attempt")
    attempt_int = attempt if isinstance(attempt, int) and not isinstance(attempt, bool) else 1
    return (
        str(trace.get("trace_id") or ""),
        str(trace.get("stage") or ""),
        str(trace.get("run_id") or ""),
        attempt_int,
    )


def _trace_sort_key(trace: Mapping[str, Any]) -> tuple[str, str, str, int]:
    """Chave de ordenação cronológica determinística por ``created_at``."""
    dt = _parse_iso_timestamp(trace.get("created_at"))
    iso_key = dt.isoformat() if dt is not None else str(trace.get("created_at") or "")
    attempt = trace.get("run_attempt")
    attempt_int = attempt if isinstance(attempt, int) and not isinstance(attempt, bool) else 1
    return (
        iso_key,
        str(trace.get("stage") or ""),
        str(trace.get("run_id") or ""),
        attempt_int,
    )


def _escape_md_cell(value: Any) -> str:
    """Escapa quebras de linha e pipes para células de tabela Markdown."""
    text = str(value if value is not None else "-")
    cleaned = text.replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
    return cleaned if cleaned else "-"


# --------------------------------------------------------------------------------------
# Funções puras principais
# --------------------------------------------------------------------------------------


def merge_traces(paths: Sequence[Path | str]) -> list[dict[str, Any]]:
    """Lê arquivos JSON de trace, deduplica por ``(trace_id, stage, run_id, run_attempt)``
    e ordena cronologicamente por ``created_at``.
    """
    deduped: dict[tuple[str, str, str, int], dict[str, Any]] = {}

    for raw_path in paths:
        file_path = Path(raw_path)
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Falha ao ler trace JSON '{file_path}': {exc}") from exc

        if isinstance(data, dict):
            records: list[Any] = [data]
        elif isinstance(data, list):
            records = data
        else:
            raise ValueError(
                f"Arquivo '{file_path}' deve conter um objeto ou lista JSON de traces."
            )

        for entry in records:
            if not isinstance(entry, dict):
                raise ValueError(
                    f"Entrada inválida em '{file_path}': cada trace deve ser um objeto JSON."
                )
            item = copy.deepcopy(entry)
            key = _trace_dedup_key(item)
            existing = deduped.get(key)
            if existing is None:
                deduped[key] = item
            else:
                new_dt = _parse_iso_timestamp(item.get("created_at"))
                old_dt = _parse_iso_timestamp(existing.get("created_at"))
                if old_dt is None or (new_dt is not None and new_dt >= old_dt):
                    deduped[key] = item

    return sorted(deduped.values(), key=_trace_sort_key)


def apply_approvals(
    traces: Sequence[Mapping[str, Any]],
    approvals_json: Any,
) -> list[dict[str, Any]]:
    """Preenche ``gate.approved_by`` e ``gate.approved_at`` com base na resposta de
    ``GET /repos/{owner}/{repo}/actions/runs/{run_id}/approvals``.

    Casa pelo nome do environment e exige ``state == "approved"``.
    Não muta os dicionários de entrada.
    """
    result = [copy.deepcopy(dict(t)) for t in traces]
    if not isinstance(approvals_json, list):
        return result

    approved_by_env: dict[str, tuple[str | None, str | None]] = {}
    for entry in approvals_json:
        if not isinstance(entry, Mapping):
            continue
        if str(entry.get("state") or "").strip().lower() != "approved":
            continue

        user = entry.get("user")
        login: str | None = None
        if isinstance(user, Mapping):
            raw_login = user.get("login")
            if isinstance(raw_login, str) and raw_login.strip():
                login = raw_login.strip()
        if not login:
            continue

        raw_ts = (
            entry.get("approved_at")
            or entry.get("created_at")
            or entry.get("updated_at")
        )
        approved_at = raw_ts.strip() if isinstance(raw_ts, str) and raw_ts.strip() else None

        env_names: list[str] = []
        raw_envs = entry.get("environments")
        if isinstance(raw_envs, list):
            for env_item in raw_envs:
                if isinstance(env_item, Mapping):
                    name = env_item.get("name")
                    if isinstance(name, str) and name.strip():
                        env_names.append(name.strip())
                elif isinstance(env_item, str) and env_item.strip():
                    env_names.append(env_item.strip())
        elif isinstance(entry.get("environment"), str) and entry["environment"].strip():
            env_names.append(entry["environment"].strip())

        for env_name in env_names:
            approved_by_env[env_name] = (login, approved_at)

    if not approved_by_env:
        return result

    for trace in result:
        gate = trace.get("gate")
        if not isinstance(gate, dict):
            continue
        env_name = gate.get("environment")
        if not isinstance(env_name, str) or not env_name.strip():
            continue
        match = approved_by_env.get(env_name.strip())
        if match is None:
            continue
        login, approved_at = match
        if not gate.get("approved_by"):
            gate["approved_by"] = login
        if not gate.get("approved_at") and approved_at is not None:
            gate["approved_at"] = approved_at

    return result


def answer_four_questions(traces: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    """Responde às 4 perguntas da observabilidade da fábrica a partir dos traces."""
    if not traces:
        return {
            "quem_pediu": "desconhecido (nenhum trace registrado)",
            "o_que_o_agente_fez": "nenhuma etapa registrada",
            "qual_gate_passou": "nenhum gate registrado",
            "quem_aprovou": "ninguém (auto)",
        }

    # 1. Quem pediu?
    requesters: list[str] = []
    for t in traces:
        req = t.get("requested_by")
        if isinstance(req, str) and req.strip() and req.strip() not in requesters:
            requesters.append(req.strip())
    quem_pediu = ", ".join(requesters) if requesters else "desconhecido"

    # 2. O que o agente fez? (agent + stage + output.files)
    actions: list[str] = []
    files_seen: list[str] = []
    for t in traces:
        agent = str(t.get("agent") or "desconhecido")
        stage = str(t.get("stage") or "etapa")
        status = str(t.get("status") or "")
        label = f"{agent} em `{stage}` ({status})" if status else f"{agent} em `{stage}`"
        if label not in actions:
            actions.append(label)
        out = t.get("output")
        if isinstance(out, Mapping):
            raw_files = out.get("files")
            if isinstance(raw_files, list):
                for f in raw_files:
                    if isinstance(f, str) and f.strip() and f.strip() not in files_seen:
                        files_seen.append(f.strip())
    if files_seen:
        files_fmt = ", ".join(f"`{f}`" for f in files_seen[:10])
        if len(files_seen) > 10:
            files_fmt += f" (+{len(files_seen) - 10} arquivo(s))"
        o_que_fez = f"{'; '.join(actions)} — arquivos: {files_fmt}"
    else:
        o_que_fez = "; ".join(actions)

    # 3. Qual gate passou? (gate.decision / reason)
    gate_notes: list[str] = []
    for t in traces:
        stage = str(t.get("stage") or "etapa")
        gate = t.get("gate") if isinstance(t.get("gate"), Mapping) else {}
        decision = str(gate.get("decision") or "n/a")
        reason = gate.get("reason")
        if decision != "n/a" or (isinstance(reason, str) and reason.strip()):
            if isinstance(reason, str) and reason.strip():
                gate_notes.append(f"`{stage}`: `{decision}` ({reason.strip()})")
            else:
                gate_notes.append(f"`{stage}`: `{decision}`")
    if not gate_notes:
        gate_notes = [
            f"`{t.get('stage') or 'etapa'}`: `{(t.get('gate') or {}).get('decision') or 'n/a'}`"
            for t in traces
        ]
    qual_gate = "; ".join(gate_notes)

    # 4. Quem aprovou? (gate.approved_by / approved_at ou "ninguém (auto)")
    approvals: list[str] = []
    needs_human = False
    for t in traces:
        gate = t.get("gate") if isinstance(t.get("gate"), Mapping) else {}
        decision = str(gate.get("decision") or "n/a")
        approved_by = gate.get("approved_by")
        approved_at = gate.get("approved_at")
        env_name = gate.get("environment")
        if isinstance(approved_by, str) and approved_by.strip():
            parts = [f"`{approved_by.strip()}`"]
            if isinstance(env_name, str) and env_name.strip():
                parts.append(f"em `{env_name.strip()}`")
            if isinstance(approved_at, str) and approved_at.strip():
                parts.append(f"({approved_at.strip()})")
            note = " ".join(parts)
            if note not in approvals:
                approvals.append(note)
        elif decision in {"human", "human_required"}:
            needs_human = True

    if approvals:
        quem_aprovou = "; ".join(approvals)
    elif needs_human:
        quem_aprovou = "pendente de aprovação humana"
    else:
        quem_aprovou = "ninguém (auto)"

    return {
        "quem_pediu": quem_pediu,
        "o_que_o_agente_fez": o_que_fez,
        "qual_gate_passou": qual_gate,
        "quem_aprovou": quem_aprovou,
    }


def render_markdown(
    traces: Sequence[Mapping[str, Any]],
    answers: Mapping[str, str],
) -> str:
    """Renderiza relatório Markdown com marcador sticky, As 4 perguntas e tabela de etapas."""
    lines: list[str] = [
        STICKY_MARKER,
        "## Observabilidade da Fábrica (Traces)",
        "",
        "### As 4 perguntas",
        "",
        f"1. **Quem pediu?** {answers.get('quem_pediu', 'desconhecido')}",
        f"2. **O que o agente fez?** {answers.get('o_que_o_agente_fez', '-')}",
        f"3. **Qual gate passou?** {answers.get('qual_gate_passou', '-')}",
        f"4. **Quem aprovou?** {answers.get('quem_aprovou', 'ninguém (auto)')}",
        "",
        "### Etapas registradas",
        "",
    ]

    if not traces:
        lines.append("_Nenhum trace encontrado nesta execução._")
        lines.append("")
        return "\n".join(lines)

    lines.extend(
        [
            "| Etapa | Status | Agente | Executor | Risk Tier | Gate | Aprovado por | Execução |",
            "|---|---|---|---|---|---|---|---|",
        ]
    )

    for t in traces:
        stage = _escape_md_cell(t.get("stage") or "-")
        status = _escape_md_cell(t.get("status") or "-")
        agent = _escape_md_cell(t.get("agent") or "-")
        executor = _escape_md_cell(t.get("executor") or "-")
        risk_tier = _escape_md_cell(t.get("risk_tier") or "-")
        gate = t.get("gate") if isinstance(t.get("gate"), Mapping) else {}
        decision = _escape_md_cell(gate.get("decision") or "n/a")
        reason = gate.get("reason")
        gate_cell = f"`{decision}`"
        if isinstance(reason, str) and reason.strip():
            short_reason = reason.strip()
            if len(short_reason) > 80:
                short_reason = short_reason[:77] + "..."
            gate_cell = f"`{decision}` — {_escape_md_cell(short_reason)}"

        approved_by = gate.get("approved_by")
        approved_at = gate.get("approved_at")
        if isinstance(approved_by, str) and approved_by.strip():
            approver_cell = f"`{_escape_md_cell(approved_by)}`"
            if isinstance(approved_at, str) and approved_at.strip():
                approver_cell += f" ({_escape_md_cell(approved_at)})"
        else:
            approver_cell = "ninguém (auto)" if decision in {"auto", "n/a"} else "pendente"

        run_url = t.get("run_url")
        run_id = t.get("run_id") or "run"
        if isinstance(run_url, str) and run_url.strip():
            run_cell = f"[`{_escape_md_cell(run_id)}`]({run_url.strip()})"
        else:
            run_cell = f"`{_escape_md_cell(run_id)}`"

        lines.append(
            f"| `{stage}` | `{status}` | `{agent}` | `{executor}` | `{risk_tier}` "
            f"| {gate_cell} | {approver_cell} | {run_cell} |"
        )

    lines.append("")
    return "\n".join(lines)


def target_path(trace: Mapping[str, Any]) -> Path:
    """Calcula o caminho relativo duradouro na branch ``factory-data``:

    ``traces/YYYY/MM/<repo-sanitizado>/<trace_id-sanitizado>/<stage>-<run_id>-<attempt>.json``
    """
    dt = _parse_iso_timestamp(trace.get("created_at"))
    if dt is None:
        dt = datetime.now(timezone.utc)
    year = f"{dt.year:04d}"
    month = f"{dt.month:02d}"

    repo_seg = _sanitize_segment(trace.get("repository"), fallback="unknown-repo")
    trace_id_seg = _sanitize_segment(trace.get("trace_id"), fallback="unknown-trace")
    stage_seg = _sanitize_segment(trace.get("stage"), fallback="stage")
    run_id_seg = _sanitize_segment(trace.get("run_id"), fallback="local")
    attempt_raw = trace.get("run_attempt")
    attempt_seg = _sanitize_segment(
        attempt_raw if attempt_raw is not None else 1,
        fallback="1",
    )
    filename = f"{stage_seg}-{run_id_seg}-{attempt_seg}.json"
    return Path("traces") / year / month / repo_seg / trace_id_seg / filename


def stage_publish(
    traces: Sequence[Mapping[str, Any]],
    dest_dir: Path | str,
) -> list[Path]:
    """Copia os traces para ``target_path(trace)`` dentro de ``dest_dir``.

    - Idempotente: se o arquivo de destino já existir com conteúdo JSON equivalente, mantém
      sem erro.
    - Imutável: se já existir com conteúdo diferente, levanta ``FileExistsError`` com
      mensagem clara sem sobrescrever.
    """
    dest_root = Path(dest_dir)
    dest_root.mkdir(parents=True, exist_ok=True)
    root_resolved = dest_root.resolve(strict=True)

    staged_rel_paths: list[Path] = []
    for trace in traces:
        rel = target_path(trace)
        dest = dest_root / rel
        resolved_dest = dest.resolve(strict=False)
        if not resolved_dest.is_relative_to(root_resolved):
            raise ValueError(
                f"Caminho de destino '{dest}' escapa do diretório permitido '{root_resolved}'."
            )

        serialized = json.dumps(trace, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if dest.exists():
            try:
                existing_raw = dest.read_text(encoding="utf-8")
                existing_obj = json.loads(existing_raw)
            except (OSError, ValueError) as exc:
                raise FileExistsError(
                    f"Arquivo de trace já existe em '{rel.as_posix()}' e não pôde ser "
                    f"comparado com segurança ({exc}); abortando sem sobrescrever."
                ) from exc

            if existing_obj != dict(trace):
                raise FileExistsError(
                    f"Conflito de trace imutável: '{rel.as_posix()}' já existe em "
                    f"'{dest_root}' com conteúdo diferente; abortando sem sobrescrever."
                )
            staged_rel_paths.append(rel)
            continue

        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(serialized, encoding="utf-8")
        staged_rel_paths.append(rel)

    return staged_rel_paths


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Consolida traces da fábrica, gera resumo Markdown (As 4 perguntas) e "
            "prepara arquivos para publicação na branch factory-data."
        )
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_merge = subparsers.add_parser(
        "merge",
        help="Junta traces JSON de um diretório, aplica aprovações e gera resumo Markdown.",
    )
    p_merge.add_argument(
        "--in-dir",
        required=True,
        help="Diretório contendo os arquivos JSON de trace baixados dos jobs.",
    )
    p_merge.add_argument(
        "--approvals-file",
        default=None,
        help="Arquivo JSON opcional com a resposta da API de aprovações do workflow run.",
    )
    p_merge.add_argument(
        "--out",
        required=True,
        help="Caminho do arquivo merged.json de saída.",
    )
    p_merge.add_argument(
        "--summary-file",
        default=None,
        help="Arquivo opcional onde anexar o resumo Markdown (ex.: $GITHUB_STEP_SUMMARY).",
    )
    p_merge.add_argument(
        "--markdown-file",
        default=None,
        help="Arquivo opcional onde gravar o Markdown para comentário sticky no PR.",
    )

    p_stage = subparsers.add_parser(
        "stage-publish",
        help="Copia traces de merged.json para o worktree da branch factory-data.",
    )
    p_stage.add_argument(
        "--merged",
        required=True,
        help="Caminho para o arquivo merged.json gerado pelo subcomando merge.",
    )
    p_stage.add_argument(
        "--dest-dir",
        required=True,
        help="Diretório do worktree da branch factory-data onde gravar os traces.",
    )

    return parser.parse_args(list(argv) if argv is not None else None)


def _cmd_merge(args: argparse.Namespace) -> int:
    in_dir = Path(args.in_dir)
    trace_paths: list[Path] = []
    if in_dir.is_dir():
        trace_paths = sorted(p for p in in_dir.rglob("*.json") if p.is_file())

    try:
        traces = merge_traces(trace_paths)
    except ValueError as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1

    if args.approvals_file:
        approvals_path = Path(args.approvals_file)
        if approvals_path.is_file():
            try:
                approvals_data = json.loads(approvals_path.read_text(encoding="utf-8"))
                traces = apply_approvals(traces, approvals_data)
            except (OSError, ValueError) as exc:
                print(
                    f"[AVISO] Não foi possível ler aprovações em '{approvals_path}': {exc}. "
                    "Seguindo sem enriquecer aprovações.",
                    file=sys.stderr,
                )
        else:
            print(
                f"[AVISO] Arquivo de aprovações não encontrado: '{approvals_path}'. "
                "Seguindo sem enriquecer aprovações.",
                file=sys.stderr,
            )

    answers = answer_four_questions(traces)
    markdown = render_markdown(traces, answers)

    out_path = Path(args.out)
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(traces, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if args.summary_file:
            summary_path = Path(args.summary_file)
            summary_path.parent.mkdir(parents=True, exist_ok=True)
            with summary_path.open("a", encoding="utf-8") as fh:
                fh.write(markdown)
                if not markdown.endswith("\n"):
                    fh.write("\n")
        if args.markdown_file:
            md_path = Path(args.markdown_file)
            md_path.parent.mkdir(parents=True, exist_ok=True)
            md_path.write_text(markdown, encoding="utf-8")
    except OSError as exc:
        print(f"[ERRO] Falha ao gravar saídas do merge: {exc}", file=sys.stderr)
        return 1

    print(markdown, end="")
    return 0


def _cmd_stage_publish(args: argparse.Namespace) -> int:
    merged_path = Path(args.merged)
    try:
        raw_traces = json.loads(merged_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[ERRO] Não foi possível ler '{merged_path}': {exc}", file=sys.stderr)
        return 1

    if not isinstance(raw_traces, list) or not all(isinstance(t, dict) for t in raw_traces):
        print(
            f"[ERRO] '{merged_path}' deve conter uma lista JSON de objetos de trace.",
            file=sys.stderr,
        )
        return 1

    try:
        rel_paths = stage_publish(raw_traces, Path(args.dest_dir))
    except (OSError, ValueError) as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1

    for rel in rel_paths:
        print(rel.as_posix())
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "merge":
        return _cmd_merge(args)
    return _cmd_stage_publish(args)


if __name__ == "__main__":
    raise SystemExit(main())
