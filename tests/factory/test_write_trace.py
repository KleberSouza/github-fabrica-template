"""Testes unitários do gerador/validador de traces ``.factory/scripts/write_trace.py``.

Rodar: ``uvx --with pytest pytest tests/factory/test_write_trace.py -q``
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".factory" / "scripts" / "write_trace.py"
REAL_SCHEMA_PATH = ROOT / ".factory" / "trace.schema.json"

spec = importlib.util.spec_from_file_location("factory_write_trace", SCRIPT)
assert spec is not None and spec.loader is not None
wt = importlib.util.module_from_spec(spec)
sys.modules["factory_write_trace"] = wt
spec.loader.exec_module(wt)


def load_real_schema() -> dict:
    return json.loads(REAL_SCHEMA_PATH.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------
# Redação de segredos (redact)
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "forbidden"),
    [
        ("token ghp_abcdefghijklmnopqrstuvwxyz123456 vazou", "ghp_"),
        ("pat github_pat_11AAABBBCCC_0123456789abcdef fim", "github_pat_"),
        ("oauth gho_0123456789abcdef0123456789", "gho_"),
        ("server ghs_SecretTokenValue123456", "ghs_"),
        ("openai sk-proj-abc123456789XYZ", "sk-proj-"),
        ("key sk-1234567890abcdef", "sk-123456"),
        ("aws AKIAIOSFODNN7EXAMPLE aqui", "AKIAIOSFODNN7EXAMPLE"),
        ("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig", "eyJhbGci"),
    ],
)
def test_redact_masks_known_secret_patterns(raw, forbidden):
    cleaned = wt.redact(raw)
    assert forbidden not in cleaned
    assert "[REDACTED]" in cleaned


def test_redact_preserves_ordinary_text_and_empty_string():
    assert wt.redact("") == ""
    text = "stages.plan_approval.high = human (task-123, disk-01)"
    assert wt.redact(text) == text


# --------------------------------------------------------------------------------------
# build_trace e trace_filename
# --------------------------------------------------------------------------------------


def test_build_trace_populates_github_env_for_pr_and_redacts():
    env = {
        "GITHUB_REPOSITORY": "KleberSouza/github-fabrica-template-conta-bar",
        "GITHUB_RUN_ID": "987654321",
        "GITHUB_RUN_ATTEMPT": "2",
        "GITHUB_SHA": "3f2a9c1deadbeef0000000000000000000000000",
        "GITHUB_EVENT_NAME": "pull_request",
        "GITHUB_ACTOR": "KleberSouza",
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_REF": "refs/pull/12/merge",
    }
    trace = wt.build_trace(
        stage="policy_gate",
        agent="github-actions",
        executor="github-actions",
        status="success",
        risk_tier="high",
        decision="human",
        reason="Token ghp_secret1234567890 nunca deve aparecer",
        environment="factory-approval",
        issue=1,
        spec="specs/001-conta/spec.md",
        output_files=["plan.md", "  ", "contracts/openapi.yaml"],
        quality={"tests_pass": True, "note": "Bearer supersecret999"},
        duration_s=12.5,
        retries=0,
        env=env,
    )

    assert trace["schema_version"] == 1
    assert trace["trace_id"] == "github-fabrica-template-conta-bar#12"
    assert trace["repository"] == "KleberSouza/github-fabrica-template-conta-bar"
    assert trace["run_id"] == "987654321"
    assert trace["run_attempt"] == 2
    assert trace["sha"] == "3f2a9c1deadbeef0000000000000000000000000"
    assert trace["event"] == "pull_request"
    assert trace["requested_by"] == "KleberSouza"
    assert trace["run_url"] == (
        "https://github.com/KleberSouza/github-fabrica-template-conta-bar/actions/runs/987654321"
    )
    assert trace["output"]["files"] == ["plan.md", "contracts/openapi.yaml"]
    assert "ghp_" not in trace["gate"]["reason"]
    assert "[REDACTED]" in trace["gate"]["reason"]
    assert "supersecret999" not in trace["quality"]["note"]
    assert wt.validate_trace(trace, load_real_schema()) == []
    assert wt.trace_filename(trace) == "policy_gate-987654321-2.json"


def test_build_trace_uses_run_id_on_push_and_local_fallback_when_env_empty():
    push_env = {
        "GITHUB_REPOSITORY": "KleberSouza/app",
        "GITHUB_RUN_ID": "555",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_ACTOR": "KleberSouza",
    }
    push_trace = wt.build_trace(
        stage="ci",
        agent="github-actions",
        executor="github-actions",
        status="success",
        env=push_env,
    )
    assert push_trace["trace_id"] == "app#555"
    assert push_trace["run_attempt"] == 1
    assert wt.trace_filename(push_trace) == "ci-555-1.json"

    pr_env_override = {"GITHUB_REPOSITORY": "KleberSouza/app", "GITHUB_PR_NUMBER": "44"}
    pr_trace = wt.build_trace(
        stage="ci",
        agent="github-actions",
        executor="github-actions",
        status="success",
        env=pr_env_override,
    )
    assert pr_trace["trace_id"] == "app#44"

    local_trace = wt.build_trace(
        stage="plan_approval",
        agent="planner",
        executor="local",
        status="success",
        pr_number=7,
        env={},
    )
    assert local_trace["trace_id"] == "local#7"
    assert local_trace["repository"] is None
    assert local_trace["run_url"] is None
    assert wt.trace_filename(local_trace) == "plan_approval-local-1.json"
    assert wt.validate_trace(local_trace, load_real_schema()) == []


def test_trace_filename_sanitizes_unsafe_parts():
    assert wt.trace_filename({"stage": "../evil/stage", "run_id": "..", "run_attempt": None}) == (
        "evil_stage-local-1.json"
    )
    assert wt._parse_optional_int(True) is None
    assert wt._parse_optional_int("abc") is None
    assert wt._parse_optional_int(3) == 3


# --------------------------------------------------------------------------------------
# Validação do schema real com o exemplo TRACE_JSON do design e casos inválidos
# --------------------------------------------------------------------------------------


def test_real_schema_validates_design_trace_json_example():
    schema = load_real_schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"

    # Exemplo TRACE_JSON do design enriquecido com os campos de envelope da v1.
    design_trace = {
        "schema_version": 1,
        "trace_id": "github-fabrica-template-conta-bar#12",
        "stage": "plan_approval",
        "agent": "planner",
        "executor": "local",
        "status": "success",
        "repository": "KleberSouza/github-fabrica-template-conta-bar",
        "run_id": "100200300",
        "run_attempt": 1,
        "sha": "3f2a9c1deadbeef0000000000000000000000000",
        "event": "pull_request",
        "created_at": "2026-12-14T10:32:00-03:00",
        "requested_by": "SEU-USUARIO",
        "input": {"issue": 1, "spec": "specs/001-dividir-conta/spec.md@3f2a9c1"},
        "output": {"files": ["plan.md", "data-model.md", "contracts/openapi.yaml"]},
        "risk_tier": "high",
        "gate": {
            "decision": "human_required",
            "reason": "stages.plan_approval.high = human",
            "environment": "factory-approval",
            "approved_by": "SEU-USUARIO",
            "approved_at": "2026-12-14T10:32:00-03:00",
        },
        "quality": {"analyze_max_found": "low", "tests_pass": None},
        "duration_s": 412,
        "retries": 0,
        "run_url": "https://github.com/SEU-USUARIO/github-fabrica-template-conta-bar/actions/runs/100200300",
    }

    assert wt.validate_trace(design_trace, schema) == []


def test_validate_trace_catches_schema_violations():
    schema = load_real_schema()
    assert wt.validate_trace({}, "nao-schema") == ["Schema inválido: esperado um objeto JSON."]
    assert wt.validate_trace(["nao-objeto"], schema)

    base = wt.build_trace(
        stage="ci",
        agent="github-actions",
        executor="github-actions",
        status="success",
        created_at="2026-12-05T12:00:00+00:00",
        env={},
    )
    assert wt.validate_trace(base, schema) == []

    # Campo extra no topo (additionalProperties: false)
    extra = copy.deepcopy(base)
    extra["campo_desconhecido"] = "x"
    assert any("Propriedade adicional" in e for e in wt.validate_trace(extra, schema))

    # Campo obrigatório ausente
    missing = copy.deepcopy(base)
    del missing["stage"]
    assert any("obrigatório ausente" in e for e in wt.validate_trace(missing, schema))

    # Enum inválido e bool onde espera inteiro/número
    bad_vals = copy.deepcopy(base)
    bad_vals["schema_version"] = 2
    bad_vals["status"] = "unknown"
    bad_vals["risk_tier"] = "extreme"
    bad_vals["gate"]["decision"] = "maybe"
    bad_vals["retries"] = True
    bad_vals["duration_s"] = -1
    bad_vals["created_at"] = "2026-12-05T12:00:00"  # sem fuso horário
    bad_vals["output"]["files"] = [123]
    bad_vals["stage"] = ""
    errs = wt.validate_trace(bad_vals, schema)
    joined = "\n".join(errs)
    assert "schema_version" in joined
    assert "status" in joined
    assert "risk_tier" in joined
    assert "gate.decision" in joined
    assert "retries" in joined
    assert "duration_s" in joined
    assert "ISO 8601 com fuso horário" in joined
    assert "output.files[0]" in joined
    assert "string muito curta" in joined

    # Data completamente inválida e tipo desconhecido
    bad_date = copy.deepcopy(base)
    bad_date["created_at"] = "nao-e-data"
    assert any("ISO 8601" in e for e in wt.validate_trace(bad_date, schema))
    assert wt._matches_json_type(True, "boolean") is True
    assert wt._matches_json_type("x", "unknown_type") is False


# --------------------------------------------------------------------------------------
# CLI in-process (main(argv))
# --------------------------------------------------------------------------------------


def test_cli_main_writes_valid_redacted_trace(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", "KleberSouza/github-fabrica-template")
    monkeypatch.setenv("GITHUB_RUN_ID", "777")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", "abcdef1234567")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("GITHUB_ACTOR", "KleberSouza")
    monkeypatch.setenv("GITHUB_REF", "refs/pull/9/merge")

    file_list = tmp_path / "files.txt"
    file_list.write_text("docs/a.md\n\nsrc/b.py\n", encoding="utf-8")
    out_dir = tmp_path / "traces-out"

    rc = wt.main(
        [
            "--stage",
            "policy_gate",
            "--agent",
            "github-actions",
            "--executor",
            "github-actions",
            "--status",
            "success",
            "--risk-tier",
            "low",
            "--decision",
            "auto",
            "--reason",
            "auto ok (segredo ghp_1234567890abcdef removido)",
            "--environment",
            "factory-approval",
            "--issue",
            "9",
            "--spec",
            "specs/001/spec.md",
            "--output-file-list",
            str(file_list),
            "--duration-s",
            "4.2",
            "--retries",
            "0",
            "--quality-json",
            '{"tests_pass": true, "coverage": 96.5}',
            "--schema",
            str(REAL_SCHEMA_PATH),
            "--out-dir",
            str(out_dir),
        ]
    )

    assert rc == 0
    written_path = Path(capsys.readouterr().out.strip())
    assert written_path == out_dir / "policy_gate-777-1.json"
    assert written_path.is_file()

    payload = json.loads(written_path.read_text(encoding="utf-8"))
    assert payload["trace_id"] == "github-fabrica-template#9"
    assert payload["output"]["files"] == ["docs/a.md", "src/b.py"]
    assert payload["quality"] == {"tests_pass": True, "coverage": 96.5}
    assert "ghp_" not in payload["gate"]["reason"]
    assert "[REDACTED]" in payload["gate"]["reason"]


def test_cli_main_errors_return_1_without_writing_invalid_trace(tmp_path, capsys):
    out_dir = tmp_path / "out"

    # 1. Schema ausente
    rc_schema = wt.main(
        [
            "--stage",
            "ci",
            "--agent",
            "github-actions",
            "--executor",
            "github-actions",
            "--status",
            "success",
            "--schema",
            str(tmp_path / "nao-existe.json"),
            "--out-dir",
            str(out_dir),
        ]
    )
    assert rc_schema == 1
    assert "[ERRO]" in capsys.readouterr().err

    # 2. --output-file-list ausente
    rc_list = wt.main(
        [
            "--stage",
            "ci",
            "--agent",
            "github-actions",
            "--executor",
            "github-actions",
            "--status",
            "success",
            "--output-file-list",
            str(tmp_path / "missing.txt"),
            "--out-dir",
            str(out_dir),
        ]
    )
    assert rc_list == 1
    assert "[ERRO]" in capsys.readouterr().err

    # 3. --quality-json malformado e não-objeto
    rc_qbad = wt.main(
        [
            "--stage",
            "ci",
            "--agent",
            "github-actions",
            "--executor",
            "github-actions",
            "--status",
            "success",
            "--quality-json",
            "{quebrado",
            "--out-dir",
            str(out_dir),
        ]
    )
    assert rc_qbad == 1
    assert "[ERRO]" in capsys.readouterr().err

    rc_qlist = wt.main(
        [
            "--stage",
            "ci",
            "--agent",
            "github-actions",
            "--executor",
            "github-actions",
            "--status",
            "success",
            "--quality-json",
            "[1, 2]",
            "--out-dir",
            str(out_dir),
        ]
    )
    assert rc_qlist == 1
    assert "objeto JSON" in capsys.readouterr().err

    # 4. Trace inválido segundo schema (decision inválida)
    rc_invalid = wt.main(
        [
            "--stage",
            "ci",
            "--agent",
            "github-actions",
            "--executor",
            "github-actions",
            "--status",
            "success",
            "--decision",
            "invalida",
            "--out-dir",
            str(out_dir),
        ]
    )
    assert rc_invalid == 1
    assert "Trace inválido" in capsys.readouterr().err
    assert not out_dir.exists()

    # 5. Falha de escrita (--out-dir aponta para arquivo comum)
    blocking_file = tmp_path / "not_a_dir"
    blocking_file.write_text("x", encoding="utf-8")
    rc_io = wt.main(
        [
            "--stage",
            "ci",
            "--agent",
            "github-actions",
            "--executor",
            "github-actions",
            "--status",
            "success",
            "--out-dir",
            str(blocking_file),
        ]
    )
    assert rc_io == 1
    assert "Falha ao gravar" in capsys.readouterr().err


def test_cli_help_renders_without_error(capsys):
    with pytest.raises(SystemExit) as excinfo:
        wt.main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "--stage" in out
    assert "--out-dir" in out
    assert "--quality-json" in out
