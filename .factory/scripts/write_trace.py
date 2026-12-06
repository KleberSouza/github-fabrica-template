#!/usr/bin/env python3
"""Gerador e validador de registros de trace da fábrica (t0.8-traces).

Produz um arquivo JSON estruturado por etapa executada, validado contra
``.factory/trace.schema.json`` (usando apenas a biblioteca padrão do Python 3.12+)
e sanitizado para nunca gravar tokens ou segredos em disco.

Códigos de saída:
- 0: trace válido gerado e gravado em ``<out-dir>/<stage>-<run_id>-<attempt>.json``.
- 1: trace inválido segundo o schema, JSON de entrada malformado ou falha de E/S.
- 2: erro de uso da CLI (argumentos inválidos via ``argparse``).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parents[1] / "trace.schema.json"

ALLOWED_STATUSES: tuple[str, ...] = ("success", "failure", "skipped", "cancelled")
ALLOWED_DECISIONS: tuple[str, ...] = ("auto", "human", "blocked", "human_required", "n/a")
ALLOWED_RISK_TIERS: tuple[str, ...] = ("low", "medium", "high", "critical")

_PR_REF_RX = re.compile(r"^refs/pull/(\d+)/(?:merge|head)$")
_SAFE_PART_RX = re.compile(r"[^A-Za-z0-9._-]+")

# Padrões de tokens/credenciais que NUNCA devem ser gravados em traces.
_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"github_pat_[A-Za-z0-9_]+"), "[REDACTED]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]+"), "[REDACTED]"),
    (re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{6,}"), "[REDACTED]"),
    (re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])"), "[REDACTED]"),
    (re.compile(r"\b(Bearer)\s+[A-Za-z0-9._~+/=-]{6,}", re.IGNORECASE), r"\1 [REDACTED]"),
)


# --------------------------------------------------------------------------------------
# Redação de segredos e utilidades
# --------------------------------------------------------------------------------------


def redact(text: str) -> str:
    """Mascara padrões conhecidos de tokens e credenciais em uma string."""
    if not text:
        return text
    cleaned = text
    for pattern, replacement in _REDACT_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def _redact_value(value: Any) -> Any:
    """Aplica ``redact`` recursivamente em strings, listas e dicionários."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, dict):
        return {k: _redact_value(v) for k, v in value.items()}
    return value


def _sanitize_filename_part(raw: Any, fallback: str) -> str:
    """Normaliza um componente de nome de arquivo para evitar separadores ou ``..``."""
    text = str(raw if raw is not None else "").strip()
    cleaned = _SAFE_PART_RX.sub("_", text).strip("._-")
    if not cleaned or cleaned in {".", ".."}:
        return fallback
    return cleaned


def _clean_optional_str(value: str | None) -> str | None:
    """Retorna string aparada ou ``None`` quando vazia."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


def _extract_pr_number(
    pr_number: int | str | None,
    environ: Mapping[str, str],
) -> str | None:
    """Resolve número de Pull Request explícito ou a partir de variáveis ``GITHUB_*``."""
    if pr_number is not None and str(pr_number).strip():
        return str(pr_number).strip()
    env_pr = (environ.get("GITHUB_PR_NUMBER") or "").strip()
    if env_pr:
        return env_pr
    ref = (environ.get("GITHUB_REF") or "").strip()
    match = _PR_REF_RX.match(ref)
    if match:
        return match.group(1)
    return None


def _parse_optional_int(raw: str | int | None) -> int | None:
    """Converte string/inteiro positivo opcional para ``int`` (ou ``None``)."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


# --------------------------------------------------------------------------------------
# Construção, nomeação e validação de trace
# --------------------------------------------------------------------------------------


def build_trace(
    *,
    stage: str,
    agent: str,
    executor: str,
    status: str,
    risk_tier: str | None = None,
    decision: str = "n/a",
    reason: str | None = None,
    environment: str | None = None,
    approved_by: str | None = None,
    approved_at: str | None = None,
    issue: int | None = None,
    spec: str | None = None,
    output_files: Sequence[str] | None = None,
    quality: dict[str, Any] | None = None,
    duration_s: float | int | None = None,
    retries: int | None = None,
    trace_id: str | None = None,
    requested_by: str | None = None,
    repository: str | None = None,
    run_id: str | None = None,
    run_attempt: int | None = None,
    sha: str | None = None,
    event: str | None = None,
    run_url: str | None = None,
    created_at: str | None = None,
    pr_number: int | str | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Monta um registro de trace estruturado preenchendo metadados a partir de ``env``.

    Função pura: não lê ``os.environ`` implicitamente; passe ``env=os.environ`` na CLI.
    Todos os campos textuais passam por ``redact`` para evitar vazamento de segredos.
    """
    environ: Mapping[str, str] = env if env is not None else {}

    repo_val = _clean_optional_str(repository) or _clean_optional_str(
        environ.get("GITHUB_REPOSITORY")
    )
    run_id_val = _clean_optional_str(run_id) or _clean_optional_str(
        environ.get("GITHUB_RUN_ID")
    )
    attempt_val = (
        run_attempt
        if run_attempt is not None
        else _parse_optional_int(environ.get("GITHUB_RUN_ATTEMPT"))
    )
    if attempt_val is None and run_id_val is not None:
        attempt_val = 1

    sha_val = _clean_optional_str(sha) or _clean_optional_str(environ.get("GITHUB_SHA"))
    event_val = _clean_optional_str(event) or _clean_optional_str(
        environ.get("GITHUB_EVENT_NAME")
    )
    actor_val = _clean_optional_str(requested_by) or _clean_optional_str(
        environ.get("GITHUB_ACTOR")
    )

    server_url = (_clean_optional_str(environ.get("GITHUB_SERVER_URL")) or "https://github.com").rstrip("/")
    resolved_run_url = _clean_optional_str(run_url)
    if resolved_run_url is None and repo_val and run_id_val:
        resolved_run_url = f"{server_url}/{repo_val}/actions/runs/{run_id_val}"

    resolved_trace_id = _clean_optional_str(trace_id)
    if resolved_trace_id is None:
        repo_short = repo_val.split("/")[-1] if repo_val else "local"
        ref_part = _extract_pr_number(pr_number, environ) or run_id_val or "local"
        resolved_trace_id = f"{repo_short}#{ref_part}"

    resolved_created_at = _clean_optional_str(created_at) or datetime.now(
        timezone.utc
    ).isoformat(timespec="seconds")

    files_list = [
        redact(item.strip())
        for item in (output_files or ())
        if isinstance(item, str) and item.strip()
    ]

    trace: dict[str, Any] = {
        "schema_version": 1,
        "trace_id": redact(resolved_trace_id),
        "stage": redact(stage.strip()),
        "agent": redact(agent.strip()),
        "executor": redact(executor.strip()),
        "status": status.strip(),
        "repository": redact(repo_val) if repo_val is not None else None,
        "run_id": redact(run_id_val) if run_id_val is not None else None,
        "run_attempt": attempt_val,
        "sha": redact(sha_val) if sha_val is not None else None,
        "event": redact(event_val) if event_val is not None else None,
        "created_at": resolved_created_at,
        "requested_by": redact(actor_val) if actor_val is not None else None,
        "input": {
            "issue": issue,
            "spec": redact(_clean_optional_str(spec)) if _clean_optional_str(spec) else None,
        },
        "output": {
            "files": files_list,
        },
        "risk_tier": _clean_optional_str(risk_tier),
        "gate": {
            "decision": (_clean_optional_str(decision) or "n/a"),
            "reason": (
                redact(_clean_optional_str(reason))
                if _clean_optional_str(reason) is not None
                else None
            ),
            "environment": (
                redact(_clean_optional_str(environment))
                if _clean_optional_str(environment) is not None
                else None
            ),
            "approved_by": (
                redact(_clean_optional_str(approved_by))
                if _clean_optional_str(approved_by) is not None
                else None
            ),
            "approved_at": _clean_optional_str(approved_at),
        },
        "quality": _redact_value(quality) if quality is not None else None,
        "duration_s": duration_s,
        "retries": retries,
        "run_url": redact(resolved_run_url) if resolved_run_url is not None else None,
    }
    return trace


def trace_filename(trace: Mapping[str, Any]) -> str:
    """Retorna o nome de arquivo determinístico ``<stage>-<run_id>-<attempt>.json``."""
    stage_part = _sanitize_filename_part(trace.get("stage"), "stage")
    run_id_part = _sanitize_filename_part(trace.get("run_id"), "local")
    attempt_raw = trace.get("run_attempt")
    attempt_part = _sanitize_filename_part(
        attempt_raw if attempt_raw is not None else 1,
        "1",
    )
    return f"{stage_part}-{run_id_part}-{attempt_part}.json"


def _matches_json_type(value: Any, expected: str) -> bool:
    """Verifica se ``value`` corresponde a um tipo primitivo JSON Schema."""
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return False


def _is_iso8601_with_tz(value: str) -> bool:
    """Retorna True se ``value`` for ISO 8601 válido contendo fuso horário explícito."""
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _validate_node(
    value: Any,
    schema: Mapping[str, Any],
    path: str,
    errors: list[str],
) -> None:
    """Valida recursivamente um nó de dados contra um subconjunto do JSON Schema."""
    expected_type = schema.get("type")
    if expected_type is not None:
        allowed_types = (
            [expected_type] if isinstance(expected_type, str) else list(expected_type)
        )
        if not any(_matches_json_type(value, t) for t in allowed_types):
            errors.append(
                f"Campo '{path}': tipo inválido ({type(value).__name__}); "
                f"esperado {' ou '.join(allowed_types)}."
            )
            return

    if "enum" in schema and value not in schema["enum"]:
        errors.append(
            f"Campo '{path}': valor inválido ({value!r}); "
            f"esperado um de {schema['enum']!r}."
        )
        return

    if value is None:
        return

    if isinstance(value, str):
        min_len = schema.get("minLength")
        if isinstance(min_len, int) and len(value) < min_len:
            errors.append(
                f"Campo '{path}': string muito curta (mínimo {min_len} caractere(s))."
            )
        if schema.get("format") == "date-time" and not _is_iso8601_with_tz(value):
            errors.append(
                f"Campo '{path}': data/hora inválida ({value!r}); "
                "esperado formato ISO 8601 com fuso horário."
            )

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        if isinstance(minimum, (int, float)) and value < minimum:
            errors.append(
                f"Campo '{path}': valor {value} é menor que o mínimo permitido ({minimum})."
            )

    if isinstance(value, list):
        item_schema = schema.get("items")
        if isinstance(item_schema, Mapping):
            for idx, item in enumerate(value):
                _validate_node(item, item_schema, f"{path}[{idx}]", errors)

    if isinstance(value, dict):
        required = schema.get("required") or []
        for req_key in required:
            if req_key not in value:
                child = f"{path}.{req_key}" if path != "$" else req_key
                errors.append(f"Campo obrigatório ausente: '{child}'.")

        properties = schema.get("properties") or {}
        if schema.get("additionalProperties") is False:
            for key in sorted(value):
                if key not in properties:
                    child = f"{path}.{key}" if path != "$" else key
                    errors.append(f"Propriedade adicional não permitida: '{child}'.")

        for key, prop_schema in properties.items():
            if key in value and isinstance(prop_schema, Mapping):
                child = f"{path}.{key}" if path != "$" else key
                _validate_node(value[key], prop_schema, child, errors)


def validate_trace(trace: Any, schema: Mapping[str, Any]) -> list[str]:
    """Valida ``trace`` contra ``schema`` (required, type, enum, additionalProperties, etc.).

    Retorna lista de mensagens de erro em pt-BR (vazia quando válido).
    """
    errors: list[str] = []
    if not isinstance(schema, Mapping):
        return ["Schema inválido: esperado um objeto JSON."]
    _validate_node(trace, schema, "$", errors)
    return errors


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Gera, sanitiza e valida um registro de trace da fábrica contra "
            ".factory/trace.schema.json."
        )
    )
    parser.add_argument(
        "--stage",
        required=True,
        help="Nome da etapa da fábrica (ex.: ci, policy_gate, deploy_build, deploy_release).",
    )
    parser.add_argument(
        "--agent",
        required=True,
        help="Agente ou ator responsável pela etapa (ex.: github-actions, planner, implementer).",
    )
    parser.add_argument(
        "--executor",
        required=True,
        help="Executor onde a etapa rodou (ex.: github-actions, local).",
    )
    parser.add_argument(
        "--status",
        required=True,
        choices=ALLOWED_STATUSES,
        help="Status final da etapa (success, failure, skipped ou cancelled).",
    )
    parser.add_argument(
        "--risk-tier",
        default=None,
        help="Risk tier avaliado (low, medium, high ou critical).",
    )
    parser.add_argument(
        "--decision",
        default="n/a",
        help="Decisão do gate (auto, human, blocked, human_required ou n/a; padrão: n/a).",
    )
    parser.add_argument(
        "--reason",
        default=None,
        help="Motivo textual da decisão do gate (passa por redação automática de segredos).",
    )
    parser.add_argument(
        "--environment",
        default=None,
        help="Nome do environment usado no gate humano (ex.: factory-approval, production-sim).",
    )
    parser.add_argument(
        "--approved-by",
        default=None,
        help="Login do revisor que aprovou o environment, quando já conhecido.",
    )
    parser.add_argument(
        "--approved-at",
        default=None,
        help="Timestamp ISO 8601 com fuso horário da aprovação, quando já conhecido.",
    )
    parser.add_argument(
        "--issue",
        type=int,
        default=None,
        help="Número da issue associada ao contrato de tarefa.",
    )
    parser.add_argument(
        "--spec",
        default=None,
        help="Caminho ou referência da spec vinculada à etapa.",
    )
    parser.add_argument(
        "--output-file-list",
        default=None,
        help="Arquivo texto contendo um caminho de arquivo de saída por linha.",
    )
    parser.add_argument(
        "--duration-s",
        type=float,
        default=None,
        help="Duração da etapa em segundos (número >= 0).",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=None,
        help="Quantidade de retentativas registradas (inteiro >= 0).",
    )
    parser.add_argument(
        "--quality-json",
        default=None,
        help="Objeto JSON com métricas de qualidade (ex.: '{\"tests_pass\": true, \"coverage\": 95.0}').",
    )
    parser.add_argument(
        "--schema",
        default=str(DEFAULT_SCHEMA_PATH),
        help="Caminho para o arquivo trace.schema.json (padrão: .factory/trace.schema.json).",
    )
    parser.add_argument(
        "--out-dir",
        required=True,
        help="Diretório de saída onde <stage>-<run_id>-<attempt>.json será gravado.",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    schema_path = Path(args.schema)
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[ERRO] Não foi possível carregar o schema '{schema_path}': {exc}", file=sys.stderr)
        return 1

    output_files: list[str] = []
    if args.output_file_list:
        list_path = Path(args.output_file_list)
        try:
            output_files = [
                line.strip()
                for line in list_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        except OSError as exc:
            print(
                f"[ERRO] Não foi possível ler --output-file-list '{list_path}': {exc}",
                file=sys.stderr,
            )
            return 1

    quality_data: dict[str, Any] | None = None
    if args.quality_json is not None and args.quality_json.strip():
        try:
            parsed_quality = json.loads(args.quality_json)
        except ValueError as exc:
            print(f"[ERRO] --quality-json inválido: {exc}", file=sys.stderr)
            return 1
        if not isinstance(parsed_quality, dict):
            print("[ERRO] --quality-json deve ser um objeto JSON.", file=sys.stderr)
            return 1
        quality_data = parsed_quality

    trace = build_trace(
        stage=args.stage,
        agent=args.agent,
        executor=args.executor,
        status=args.status,
        risk_tier=args.risk_tier,
        decision=args.decision,
        reason=args.reason,
        environment=args.environment,
        approved_by=args.approved_by,
        approved_at=args.approved_at,
        issue=args.issue,
        spec=args.spec,
        output_files=output_files,
        quality=quality_data,
        duration_s=args.duration_s,
        retries=args.retries,
        env=os.environ,
    )

    errors = validate_trace(trace, schema)
    if errors:
        print("[ERRO] Trace inválido segundo o schema:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    out_dir = Path(args.out_dir)
    dest = out_dir / trace_filename(trace)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            json.dumps(trace, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        print(f"[ERRO] Falha ao gravar trace em '{dest}': {exc}", file=sys.stderr)
        return 1

    print(str(dest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
