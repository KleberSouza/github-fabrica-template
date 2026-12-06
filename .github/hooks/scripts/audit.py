#!/usr/bin/env python3
"""Hook local de auditoria da fábrica (``sessionStart``, ``postToolUse``, ``postToolUseFailure``).

Registra uma trilha enxuta em JSONL (uma linha por evento) em
``.factory/local-traces/session-<sessionId>.jsonl`` (pasta ignorada pelo Git).

Garantias obrigatórias de segurança e comportamento:
- Aceita tanto o payload camelCase do Copilot CLI quanto o formato VS Code
  (``hook_event_name`` em PascalCase e chaves em snake_case).
- NUNCA grava ``textResultForLlm`` / ``text_result_for_llm`` nem conteúdo bruto de arquivos.
- ``args_summary`` registra apenas nomes de chaves e caminhos encontrados, truncado a 200
  caracteres e passado por redação de segredos (``redact``).
- SEMPRE encerra com código de saída ``0`` e NUNCA imprime nada em ``stdout``
  (em ``postToolUse``, saída em stdout pode alterar o resultado da ferramenta; em
  ``postToolUseFailure``, exit code 2 vira *recovery guidance*). Erros internos vão
  exclusivamente para ``stderr`` (fail-open).
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

MAX_SUMMARY_LEN = 200

PATH_KEYS = frozenset(
    {
        "path",
        "paths",
        "file",
        "files",
        "file_path",
        "filepath",
        "filename",
        "target",
        "target_file",
        "destination",
        "dest",
        "to",
        "new_path",
        "old_path",
        "directory",
        "dir",
        "cwd",
    }
)

_EVENT_ALIASES: dict[str, str] = {
    "sessionstart": "sessionStart",
    "session_start": "sessionStart",
    "posttooluse": "postToolUse",
    "post_tool_use": "postToolUse",
    "posttoolusefailure": "postToolUseFailure",
    "post_tool_use_failure": "postToolUseFailure",
}

_SAFE_SESSION_RX = re.compile(r"[^A-Za-z0-9._-]+")

_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"github_pat_[A-Za-z0-9_]+"), "[REDACTED]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]+"), "[REDACTED]"),
    (re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{6,}"), "[REDACTED]"),
    (re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])"), "[REDACTED]"),
    (re.compile(r"\b(Bearer)\s+[A-Za-z0-9._~+/=-]{6,}", re.IGNORECASE), r"\1 [REDACTED]"),
)


# --------------------------------------------------------------------------------------
# Utilidades puras
# --------------------------------------------------------------------------------------


def redact(text: str) -> str:
    """Mascara padrões conhecidos de tokens/credenciais em texto livre."""
    if not text:
        return text
    cleaned = text
    for pattern, replacement in _REDACT_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def truncate(text: str, limit: int = MAX_SUMMARY_LEN) -> str:
    """Trunca ``text`` para no máximo ``limit`` caracteres (adicionando ``...`` se cortar)."""
    cleaned = text.replace("\r", " ").replace("\n", " ").strip()
    if len(cleaned) <= limit:
        return cleaned
    if limit <= 3:
        return cleaned[:limit]
    return cleaned[: limit - 3] + "..."


def sanitize_session_id(raw: Any) -> str:
    """Normaliza ``session_id`` para compor o nome de arquivo sem risco de travessia."""
    text = str(raw if raw is not None else "").strip()
    cleaned = _SAFE_SESSION_RX.sub("_", text).strip("._-")
    if not cleaned or cleaned in {".", ".."}:
        return "unknown"
    return cleaned[:80]


def find_repo_root(cwd: str | None) -> Path:
    """Sobe a partir de ``cwd`` até encontrar ``.git``; se não achar, usa ``cwd``."""
    base = Path(os.path.realpath(cwd or os.getcwd()))
    probe = base
    while True:
        if (probe / ".git").exists():
            return probe
        parent = probe.parent
        if parent == probe:
            return base
        probe = parent


def normalize_timestamp(raw: Any) -> str:
    """Converte timestamp (epoch ms/s ou string ISO) para ISO 8601 UTC."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        seconds = raw / 1000.0 if abs(raw) >= 1e11 else float(raw)
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat(timespec="seconds")
        except (OSError, OverflowError, ValueError):
            return datetime.now(timezone.utc).isoformat(timespec="seconds")

    if isinstance(raw, str) and raw.strip():
        text = raw.strip()
        try:
            dt = datetime.fromisoformat(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.isoformat(timespec="seconds")
        except ValueError:
            pass
        try:
            num = float(text)
            seconds = num / 1000.0 if abs(num) >= 1e11 else num
            return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat(timespec="seconds")
        except (OSError, OverflowError, ValueError):
            pass

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def detect_event_name(payload: Mapping[str, Any]) -> str:
    """Identifica o evento (``sessionStart``, ``postToolUse``, ``postToolUseFailure``)."""
    explicit = (
        payload.get("hook_event_name")
        or payload.get("hookEventName")
        or payload.get("event")
    )
    if isinstance(explicit, str) and explicit.strip():
        key = explicit.strip().lower()
        return _EVENT_ALIASES.get(key, explicit.strip())

    if payload.get("error") is not None:
        return "postToolUseFailure"
    if "toolName" in payload or "tool_name" in payload:
        return "postToolUse"
    if (
        "source" in payload
        or "initialPrompt" in payload
        or "initial_prompt" in payload
    ):
        return "sessionStart"
    return "unknown"


def _extract_path_values(args: Mapping[str, Any]) -> list[str]:
    """Coleta valores de chaves que representam caminhos de arquivo/diretório."""
    paths: list[str] = []
    for key, val in sorted(args.items()):
        if str(key).lower() not in PATH_KEYS:
            continue
        if isinstance(val, str) and val.strip():
            paths.append(val.strip())
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, str) and item.strip():
                    paths.append(item.strip())
    return paths


def summarize_args(raw_args: Any, limit: int = MAX_SUMMARY_LEN) -> str | None:
    """Resume argumentos de ferramenta mostrando somente chaves e caminhos, com redação."""
    if raw_args is None:
        return None

    args = raw_args
    if isinstance(args, str):
        stripped = args.strip()
        if not stripped:
            return None
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, dict):
                args = parsed
        except ValueError:
            pass

    if isinstance(args, Mapping):
        if not args:
            return None
        keys = sorted(str(k) for k in args)
        paths = _extract_path_values(args)
        parts = [f"keys=[{', '.join(keys)}]"]
        if paths:
            parts.append(f"paths=[{', '.join(paths)}]")
        return truncate(redact("; ".join(parts)), limit=limit)

    if isinstance(args, list):
        return truncate(f"list(len={len(args)})", limit=limit)

    text = str(args).strip()
    if not text:
        return None
    return truncate(redact(text), limit=limit)


def summarize_error(raw_error: Any, limit: int = MAX_SUMMARY_LEN) -> str | None:
    """Extrai, sanitiza e trunca a mensagem de erro de ``postToolUseFailure``."""
    if raw_error is None:
        return None
    if isinstance(raw_error, Mapping):
        msg = raw_error.get("message") or raw_error.get("error") or json.dumps(
            raw_error, ensure_ascii=False, sort_keys=True
        )
        return truncate(redact(str(msg)), limit=limit)
    text = str(raw_error).strip()
    if not text:
        return None
    return truncate(redact(text), limit=limit)


def build_audit_record(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Constrói uma linha de auditoria enxuta (sem ``textResultForLlm``)."""
    event = detect_event_name(payload)
    session_id = str(
        payload.get("sessionId")
        or payload.get("session_id")
        or "unknown"
    ).strip() or "unknown"
    timestamp = normalize_timestamp(payload.get("timestamp"))

    raw_tool = payload.get("toolName") or payload.get("tool_name")
    tool_name = str(raw_tool).strip() if isinstance(raw_tool, str) and raw_tool.strip() else None

    if event == "sessionStart":
        raw_source = payload.get("source")
        status = str(raw_source).strip() if isinstance(raw_source, str) and raw_source.strip() else "started"
        args_summary = f"source={truncate(redact(status), limit=60)}"
        error_text = None
    elif event == "postToolUseFailure":
        status = "failure"
        raw_args = payload.get("toolArgs") if "toolArgs" in payload else payload.get("tool_input")
        args_summary = summarize_args(raw_args)
        error_text = summarize_error(payload.get("error"))
    else:
        raw_result = payload.get("toolResult") or payload.get("tool_result")
        result_type: str | None = None
        if isinstance(raw_result, Mapping):
            rt = raw_result.get("resultType") or raw_result.get("result_type")
            if isinstance(rt, str) and rt.strip():
                result_type = rt.strip()
        status = result_type or "success"
        raw_args = payload.get("toolArgs") if "toolArgs" in payload else payload.get("tool_input")
        args_summary = summarize_args(raw_args)
        error_text = None

    return {
        "event": event,
        "session_id": sanitize_session_id(session_id),
        "timestamp": timestamp,
        "tool_name": tool_name,
        "status": status,
        "args_summary": args_summary,
        "error": error_text,
    }


def record_event(payload: Mapping[str, Any]) -> Path:
    """Grava UMA linha JSONL em ``.factory/local-traces/session-<sessionId>.jsonl``."""
    cwd = payload.get("cwd")
    root = find_repo_root(str(cwd) if isinstance(cwd, str) and cwd.strip() else None)
    record = build_audit_record(payload)
    out_dir = root / ".factory" / "local-traces"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"session-{record['session_id']}.jsonl"
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with out_file.open("a", encoding="utf-8") as fh:
        fh.write(line)
    return out_file


def main() -> int:
    """Ponto de entrada do hook: fail-open, sempre exit 0, nunca escreve em stdout."""
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return 0
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            sys.stderr.write("audit.py: evento ignorado (esperado objeto JSON).\n")
            return 0
        record_event(payload)
    except Exception as exc:  # noqa: BLE001 - hook de auditoria é sempre fail-open
        sys.stderr.write(f"audit.py: aviso (fail-open): {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
