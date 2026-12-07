"""Testes unitários do hook local de auditoria ``.github/hooks/scripts/audit.py``.

Rodar: ``uvx --with pytest pytest tests/hooks/test_audit.py -q``
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
AUDIT_JSON = ROOT / ".github" / "hooks" / "audit.json"
AUDIT_SCRIPT = ROOT / ".github" / "hooks" / "scripts" / "audit.py"

spec = importlib.util.spec_from_file_location("factory_audit_hook", AUDIT_SCRIPT)
assert spec is not None and spec.loader is not None
audit = importlib.util.module_from_spec(spec)
sys.modules["factory_audit_hook"] = audit
spec.loader.exec_module(audit)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / "src").mkdir()
    return tmp_path


# --------------------------------------------------------------------------------------
# Configuração .github/hooks/audit.json
# --------------------------------------------------------------------------------------


def test_audit_json_matches_expected_hook_contract():
    cfg = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
    assert cfg["version"] == 1
    hooks = cfg["hooks"]
    for event_name in ("sessionStart", "postToolUse", "postToolUseFailure"):
        assert event_name in hooks
        entries = hooks[event_name]
        assert len(entries) == 1
        entry = entries[0]
        assert entry["type"] == "command"
        assert entry["timeoutSec"] == 5
        assert ".github/hooks/scripts/audit.py" in entry["bash"]
        assert ".github/hooks/scripts/audit.py" in entry["powershell"]


# --------------------------------------------------------------------------------------
# Utilidades puras: redact, truncate, timestamp, detect_event_name, summarize_args
# --------------------------------------------------------------------------------------


def test_redact_and_truncate_and_sanitize():
    assert audit.redact("") == ""
    assert "[REDACTED]" in audit.redact("ghp_1234567890abcdef")
    assert "[REDACTED]" in audit.redact("github_pat_11AAA_bbb")
    assert "[REDACTED]" in audit.redact("gho_abcdefgh123456")
    assert "[REDACTED]" in audit.redact("ghs_abcdefgh123456")
    assert "[REDACTED]" in audit.redact("sk-1234567890abcdef")
    assert "[REDACTED]" in audit.redact("AKIAIOSFODNN7EXAMPLE")
    assert "Bearer [REDACTED]" in audit.redact("Bearer token_secret_value")

    assert audit.truncate("curto", limit=20) == "curto"
    long_res = audit.truncate("a" * 300, limit=200)
    assert len(long_res) == 200
    assert long_res.endswith("...")
    assert audit.truncate("abcdef", limit=3) == "abc"

    assert audit.sanitize_session_id("../../evil/session") == "evil_session"
    assert audit.sanitize_session_id("..") == "unknown"
    assert audit.sanitize_session_id(None) == "unknown"


def test_normalize_timestamp_handles_ms_seconds_iso_and_invalid():
    assert audit.normalize_timestamp(1764979200000) == "2025-12-06T00:00:00+00:00"
    assert audit.normalize_timestamp(1764979200) == "2025-12-06T00:00:00+00:00"
    assert audit.normalize_timestamp("1764979200000") == "2025-12-06T00:00:00+00:00"
    assert audit.normalize_timestamp("2026-12-05T10:30:00-03:00") == "2026-12-05T10:30:00-03:00"
    assert audit.normalize_timestamp("2026-12-05T10:30:00") == "2026-12-05T10:30:00+00:00"
    # Fallback para entrada inválida ou ausente devolve ISO válido com fuso
    fallback = audit.normalize_timestamp("nao-e-timestamp")
    assert "T" in fallback and ("+" in fallback or "Z" in fallback)
    assert "T" in audit.normalize_timestamp(None)


def test_detect_event_name_and_summarize_helpers():
    assert audit.detect_event_name({"hook_event_name": "SessionStart"}) == "sessionStart"
    assert audit.detect_event_name({"hook_event_name": "PostToolUse"}) == "postToolUse"
    assert audit.detect_event_name({"hook_event_name": "PostToolUseFailure"}) == "postToolUseFailure"
    assert audit.detect_event_name({"source": "startup"}) == "sessionStart"
    assert audit.detect_event_name({"toolName": "edit"}) == "postToolUse"
    assert audit.detect_event_name({"toolName": "bash", "error": "boom"}) == "postToolUseFailure"
    assert audit.detect_event_name({}) == "unknown"

    assert audit.summarize_args(None) is None
    assert audit.summarize_args("") is None
    assert audit.summarize_args({}) is None
    assert audit.summarize_args([1, 2, 3]) == "list(len=3)"
    assert audit.summarize_args(json.dumps({"path": "src/a.py", "file_text": "conteudo enorme"})) == (
        "keys=[file_text, path]; paths=[src/a.py]"
    )
    assert "conteudo enorme" not in (
        audit.summarize_args({"path": "src/a.py", "file_text": "conteudo enorme"}) or ""
    )
    summary_multi = audit.summarize_args({"paths": ["a.py", "b.py"], "token": "ghp_1234567890"})
    assert summary_multi is not None
    assert "ghp_" not in summary_multi
    assert "paths=[a.py, b.py]" in summary_multi

    raw_secret = audit.summarize_args("comando com Bearer secret_token_123456 " + ("z" * 250))
    assert raw_secret is not None
    assert len(raw_secret) <= 200
    assert "secret_token_123456" not in raw_secret

    assert audit.summarize_error(None) is None
    assert audit.summarize_error("   ") is None
    err_dict = audit.summarize_error({"message": "falhou com sk-1234567890abcdef"})
    assert err_dict is not None
    assert "sk-123456" not in err_dict
    assert "[REDACTED]" in err_dict


# --------------------------------------------------------------------------------------
# Dois formatos de hook (Copilot CLI camelCase + VS Code PascalCase/snake_case)
# --------------------------------------------------------------------------------------


def test_cli_camelcase_events_write_jsonl_and_never_log_text_result_for_llm(repo):
    cli_events = [
        {
            "sessionId": "sess-cli-01",
            "timestamp": 1764979200000,
            "cwd": str(repo / "src"),
            "source": "startup",
            "initialPrompt": "segredo ghp_promptsecret123456",
        },
        {
            "sessionId": "sess-cli-01",
            "timestamp": 1764979205000,
            "cwd": str(repo),
            "toolName": "edit",
            "toolArgs": {"path": "src/calc.py", "file_text": "CONTEUDO_SECRETO_DO_ARQUIVO"},
            "toolResult": {
                "resultType": "success",
                "textResultForLlm": "SAIDA_COMPLETA_PROIBIDA_NO_TRACE",
            },
        },
        {
            "sessionId": "sess-cli-01",
            "timestamp": 1764979210000,
            "cwd": str(repo),
            "toolName": "bash",
            "toolArgs": {"command": "pytest"},
            "error": "Falha autenticando com Bearer my_secret_jwt_12345",
        },
    ]

    for ev in cli_events:
        out_file = audit.record_event(ev)

    expected_file = repo / ".factory" / "local-traces" / "session-sess-cli-01.jsonl"
    assert out_file == expected_file
    raw_content = expected_file.read_text(encoding="utf-8")
    assert "SAIDA_COMPLETA_PROIBIDA_NO_TRACE" not in raw_content
    assert "CONTEUDO_SECRETO_DO_ARQUIVO" not in raw_content
    assert "ghp_promptsecret" not in raw_content
    assert "my_secret_jwt" not in raw_content

    lines = [json.loads(line) for line in raw_content.splitlines()]
    assert [row["event"] for row in lines] == ["sessionStart", "postToolUse", "postToolUseFailure"]
    assert lines[0]["status"] == "startup"
    assert lines[0]["tool_name"] is None
    assert lines[1]["tool_name"] == "edit"
    assert lines[1]["status"] == "success"
    assert "paths=[src/calc.py]" in lines[1]["args_summary"]
    assert lines[2]["status"] == "failure"
    assert "Bearer [REDACTED]" in lines[2]["error"]


def test_vscode_format_events_write_jsonl_without_text_result(repo):
    vs_events = [
        {
            "hook_event_name": "SessionStart",
            "session_id": "vs-42",
            "timestamp": "2026-12-05T15:00:00Z",
            "cwd": str(repo),
            "source": "new",
            "initial_prompt": "corrigir texto",
        },
        {
            "hook_event_name": "PostToolUse",
            "session_id": "vs-42",
            "timestamp": "2026-12-05T15:00:05Z",
            "cwd": str(repo),
            "tool_name": "read_file",
            "tool_input": {"file_path": "README.md"},
            "tool_result": {
                "result_type": "success",
                "text_result_for_llm": "TEXTO_GRANDE_QUE_NAO_DEVE_SER_GRAVADO",
            },
        },
        {
            "hook_event_name": "PostToolUseFailure",
            "session_id": "vs-42",
            "timestamp": "2026-12-05T15:00:09Z",
            "cwd": str(repo),
            "tool_name": "edit_file",
            "tool_input": {"file_path": "src/a.py"},
            "error": "EACCES permission denied",
        },
    ]

    for ev in vs_events:
        out_file = audit.record_event(ev)

    raw_content = out_file.read_text(encoding="utf-8")
    assert "TEXTO_GRANDE_QUE_NAO_DEVE_SER_GRAVADO" not in raw_content
    rows = [json.loads(line) for line in raw_content.splitlines()]
    assert [r["event"] for r in rows] == ["sessionStart", "postToolUse", "postToolUseFailure"]
    assert rows[1]["tool_name"] == "read_file"
    assert "paths=[README.md]" in rows[1]["args_summary"]
    assert rows[2]["error"] == "EACCES permission denied"


def test_pascalcase_alias_with_claude_tool_names_via_main(repo, monkeypatch, capsys):
    # Alias PascalCase no harness Copilot (snake_case + nomes estilo Claude Write/Edit/Bash)
    events = [
        {
            "hook_event_name": "SessionStart",
            "session_id": "copilot-pascal-01",
            "timestamp": "2026-12-07T10:00:00Z",
            "cwd": str(repo),
            "source": "startup",
        },
        {
            "hook_event_name": "PostToolUse",
            "session_id": "copilot-pascal-01",
            "timestamp": "2026-12-07T10:00:02Z",
            "cwd": str(repo),
            "tool_name": "Write",
            "tool_input": {"file_path": "src/split.py", "content": "CONTEUDO_SECRETO_WRITE"},
            "tool_result": {
                "result_type": "success",
                "text_result_for_llm": "SAIDA_PROIBIDA_PASCAL",
            },
        },
        {
            "hook_event_name": "PostToolUse",
            "session_id": "copilot-pascal-01",
            "timestamp": "2026-12-07T10:00:04Z",
            "cwd": str(repo),
            "tool_name": "Edit",
            "tool_input": {"filePath": "src/split.py", "old_string": "a", "new_string": "b"},
            "tool_result": {"result_type": "success"},
        },
        {
            "hook_event_name": "PostToolUseFailure",
            "session_id": "copilot-pascal-01",
            "timestamp": "2026-12-07T10:00:06Z",
            "cwd": str(repo),
            "tool_name": "Bash",
            "tool_input": {"command": "pytest"},
            "error": "exit code 1 com ghp_secret123456",
        },
    ]

    for ev in events:
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(ev)))
        rc = audit.main()
        captured = capsys.readouterr()
        assert rc == 0
        assert captured.out == ""
        assert captured.err == ""

    out_file = repo / ".factory" / "local-traces" / "session-copilot-pascal-01.jsonl"
    raw = out_file.read_text(encoding="utf-8")
    assert "CONTEUDO_SECRETO_WRITE" not in raw
    assert "SAIDA_PROIBIDA_PASCAL" not in raw
    assert "ghp_secret123456" not in raw
    rows = [json.loads(line) for line in raw.splitlines()]
    assert [r["event"] for r in rows] == ["sessionStart", "postToolUse", "postToolUse", "postToolUseFailure"]
    assert [r["tool_name"] for r in rows] == [None, "Write", "Edit", "Bash"]
    assert "paths=[src/split.py]" in rows[1]["args_summary"]
    assert "paths=[src/split.py]" in rows[2]["args_summary"]
    assert "[REDACTED]" in rows[3]["error"]


def test_find_repo_root_without_git_falls_back_to_cwd(tmp_path):
    orphan = tmp_path / "sem-git"
    orphan.mkdir()
    assert audit.find_repo_root(str(orphan)) == orphan.resolve()


# --------------------------------------------------------------------------------------
# main() in-process: SEMPRE exit 0 e NUNCA imprime em stdout (fail-open)
# --------------------------------------------------------------------------------------


def test_main_valid_event_exits_0_with_empty_stdout(repo, monkeypatch, capsys):
    payload = {
        "sessionId": "main-ok",
        "timestamp": 1764979200000,
        "cwd": str(repo),
        "toolName": "view",
        "toolArgs": {"path": "README.md"},
        "toolResult": {"resultType": "success", "textResultForLlm": "NAO_GRAVAR"},
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    rc = audit.main()
    captured = capsys.readouterr()

    assert rc == 0
    assert captured.out == ""
    assert captured.err == ""
    out_file = repo / ".factory" / "local-traces" / "session-main-ok.jsonl"
    assert out_file.is_file()
    assert "NAO_GRAVAR" not in out_file.read_text(encoding="utf-8")


@pytest.mark.parametrize("raw_stdin", ["", "   \n", "{json invalido", "[1, 2, 3]"])
def test_main_invalid_or_empty_stdin_always_exits_0_without_stdout(raw_stdin, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(raw_stdin))
    rc = audit.main()
    captured = capsys.readouterr()
    assert rc == 0
    assert captured.out == ""


def test_main_io_error_is_fail_open_exit_0_without_stdout(monkeypatch, capsys):
    def boom(_payload):
        raise OSError("disco cheio simulado")

    monkeypatch.setattr(audit, "record_event", boom)
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"sessionId": "x", "source": "startup"}'))
    rc = audit.main()
    captured = capsys.readouterr()
    assert rc == 0
    assert captured.out == ""
    assert "fail-open" in captured.err
