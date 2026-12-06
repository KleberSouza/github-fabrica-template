"""Testes unitários de ``.factory/scripts/publish_traces.py``.

Rodar: ``uvx --with pytest pytest tests/factory/test_publish_traces.py -q``
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".factory" / "scripts" / "publish_traces.py"

spec = importlib.util.spec_from_file_location("factory_publish_traces", SCRIPT)
assert spec is not None and spec.loader is not None
pt = importlib.util.module_from_spec(spec)
sys.modules["factory_publish_traces"] = pt
spec.loader.exec_module(pt)


def make_trace(
    *,
    stage: str = "ci",
    run_id: str = "100",
    run_attempt: int = 1,
    created_at: str = "2026-12-05T10:00:00+00:00",
    decision: str = "n/a",
    reason: str | None = None,
    environment: str | None = None,
    approved_by: str | None = None,
    approved_at: str | None = None,
    status: str = "success",
    risk_tier: str | None = "low",
    files: list[str] | None = None,
    requested_by: str | None = "KleberSouza",
    repository: str | None = "KleberSouza/github-fabrica-template",
    trace_id: str = "github-fabrica-template#9",
) -> dict:
    return {
        "schema_version": 1,
        "trace_id": trace_id,
        "stage": stage,
        "agent": "github-actions",
        "executor": "github-actions",
        "status": status,
        "repository": repository,
        "run_id": run_id,
        "run_attempt": run_attempt,
        "sha": "3d3c42e5aac5ba805825da76410c181273ba90b1",
        "event": "pull_request",
        "created_at": created_at,
        "requested_by": requested_by,
        "input": {"issue": 1, "spec": "specs/001/spec.md"},
        "output": {"files": files or []},
        "risk_tier": risk_tier,
        "gate": {
            "decision": decision,
            "reason": reason,
            "environment": environment,
            "approved_by": approved_by,
            "approved_at": approved_at,
        },
        "quality": {"tests_pass": True},
        "duration_s": 10,
        "retries": 0,
        "run_url": f"https://github.com/KleberSouza/github-fabrica-template/actions/runs/{run_id}",
    }


# --------------------------------------------------------------------------------------
# merge_traces
# --------------------------------------------------------------------------------------


def test_merge_traces_sorts_by_created_at_and_deduplicates(tmp_path):
    t_late = make_trace(stage="policy_gate", created_at="2026-12-05T10:05:00+00:00", decision="auto")
    t_early_old = make_trace(stage="ci", created_at="2026-12-05T10:00:00+00:00", reason="versao antiga")
    t_early_new = make_trace(stage="ci", created_at="2026-12-05T10:01:00+00:00", reason="versao nova")
    t_deploy = make_trace(stage="deploy_build", created_at="2026-12-05T10:06:00+00:00")

    f1 = tmp_path / "a.json"
    f2 = tmp_path / "b.json"
    f3 = tmp_path / "c.json"
    f1.write_text(json.dumps(t_late), encoding="utf-8")
    f2.write_text(json.dumps([t_early_old, t_deploy]), encoding="utf-8")
    f3.write_text(json.dumps(t_early_new), encoding="utf-8")

    merged = pt.merge_traces([f1, f2, f3])
    assert [t["stage"] for t in merged] == ["ci", "policy_gate", "deploy_build"]
    assert merged[0]["gate"]["reason"] == "versao nova"


def test_merge_traces_rejects_malformed_or_invalid_structures(tmp_path):
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{quebrado", encoding="utf-8")
    with pytest.raises(ValueError, match="Falha ao ler"):
        pt.merge_traces([bad_json])

    scalar_json = tmp_path / "scalar.json"
    scalar_json.write_text("123", encoding="utf-8")
    with pytest.raises(ValueError, match="objeto ou lista"):
        pt.merge_traces([scalar_json])

    bad_item = tmp_path / "bad_item.json"
    bad_item.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(ValueError, match="cada trace deve ser um objeto"):
        pt.merge_traces([bad_item])


# --------------------------------------------------------------------------------------
# apply_approvals
# --------------------------------------------------------------------------------------


def test_apply_approvals_matches_approved_environment_without_mutating_input():
    t_gate = make_trace(
        stage="policy_gate",
        decision="human",
        environment="factory-approval",
        reason="risk high",
    )
    t_deploy = make_trace(
        stage="deploy_release",
        decision="human",
        environment="production-sim",
    )
    t_auto = make_trace(stage="ci", decision="n/a", environment=None)
    originals = [t_gate, t_deploy, t_auto]
    snapshot = copy.deepcopy(originals)

    approvals = [
        {
            "environments": [{"id": 1, "name": "factory-approval"}],
            "state": "rejected",
            "user": {"login": "Outro"},
            "created_at": "2026-12-05T10:09:00Z",
        },
        {
            "environments": [{"id": 1, "name": "factory-approval"}],
            "state": "approved",
            "user": {"login": "KleberSouza"},
            "created_at": "2026-12-05T10:10:00Z",
        },
        {
            "environment": "production-sim",
            "state": "approved",
            "user": {"login": "KleberSouza"},
            "approved_at": "2026-12-05T10:20:00Z",
        },
        {
            "environments": ["env-sem-user"],
            "state": "approved",
            "user": {},
        },
        "ignorado",
    ]

    enriched = pt.apply_approvals(originals, approvals)
    assert originals == snapshot  # função pura
    assert enriched[0]["gate"]["approved_by"] == "KleberSouza"
    assert enriched[0]["gate"]["approved_at"] == "2026-12-05T10:10:00Z"
    assert enriched[1]["gate"]["approved_by"] == "KleberSouza"
    assert enriched[1]["gate"]["approved_at"] == "2026-12-05T10:20:00Z"
    assert enriched[2]["gate"]["approved_by"] is None

    # Não-lista ou vazio devolve cópia intacta
    assert pt.apply_approvals(originals, None) == snapshot
    assert pt.apply_approvals(originals, []) == snapshot


# --------------------------------------------------------------------------------------
# answer_four_questions e render_markdown
# --------------------------------------------------------------------------------------


def test_answer_four_questions_and_render_markdown_cover_all_cases():
    # 1. Lista vazia
    empty_ans = pt.answer_four_questions([])
    assert empty_ans["quem_aprovou"] == "ninguém (auto)"
    empty_md = pt.render_markdown([], empty_ans)
    assert pt.STICKY_MARKER in empty_md
    assert "As 4 perguntas" in empty_md
    assert "Nenhum trace encontrado" in empty_md

    # 2. Fluxo auto com muitos arquivos (>10)
    many_files = [f"src/f{i}.py" for i in range(12)]
    t_auto = make_trace(
        stage="policy_gate",
        decision="auto",
        reason="via rápida low " + ("x" * 90),
        files=many_files,
    )
    ans_auto = pt.answer_four_questions([t_auto])
    assert ans_auto["quem_pediu"] == "KleberSouza"
    assert "+2 arquivo(s)" in ans_auto["o_que_o_agente_fez"]
    assert "auto" in ans_auto["qual_gate_passou"]
    assert ans_auto["quem_aprovou"] == "ninguém (auto)"

    md_auto = pt.render_markdown([t_auto], ans_auto)
    assert md_auto.startswith("<!-- factory-trace -->")
    assert "### As 4 perguntas" in md_auto
    assert "ninguém (auto)" in md_auto
    assert "..." in md_auto  # motivo longo truncado na tabela

    # 3. Fluxo human pendente
    t_pending = make_trace(stage="policy_gate", decision="human", environment="factory-approval")
    ans_pending = pt.answer_four_questions([t_pending])
    assert ans_pending["quem_aprovou"] == "pendente de aprovação humana"
    assert "pendente" in pt.render_markdown([t_pending], ans_pending)

    # 4. Fluxo human aprovado e sem run_url
    t_approved = make_trace(
        stage="deploy_release",
        decision="human",
        environment="production-sim",
        approved_by="KleberSouza",
        approved_at="2026-12-05T11:00:00Z",
    )
    t_approved["run_url"] = None
    ans_app = pt.answer_four_questions([t_approved])
    assert "KleberSouza" in ans_app["quem_aprovou"]
    assert "production-sim" in ans_app["quem_aprovou"]
    assert "2026-12-05T11:00:00Z" in ans_app["quem_aprovou"]
    md_app = pt.render_markdown([t_approved], ans_app)
    assert "`KleberSouza` (2026-12-05T11:00:00Z)" in md_app

    # 5. Apenas n/a sem reason
    t_na = make_trace(stage="ci", decision="n/a", reason=None)
    ans_na = pt.answer_four_questions([t_na])
    assert "`ci`: `n/a`" in ans_na["qual_gate_passou"]


# --------------------------------------------------------------------------------------
# target_path e stage_publish (idempotência + conflito)
# --------------------------------------------------------------------------------------


def test_target_path_formats_and_sanitizes_segments():
    t = make_trace(
        stage="policy_gate",
        run_id="999",
        run_attempt=2,
        created_at="2026-12-14T10:32:00-03:00",
        repository="KleberSouza/github-fabrica-template",
        trace_id="github-fabrica-template#12",
    )
    rel = pt.target_path(t)
    assert rel.as_posix() == (
        "traces/2026/12/KleberSouza-github-fabrica-template/"
        "github-fabrica-template-12/policy_gate-999-2.json"
    )

    # Timestamp ausente e segmentos perigosos
    t_weird = {"repository": "../../etc", "trace_id": "..", "stage": "ci", "run_id": None}
    rel_weird = pt.target_path(t_weird)
    parts = rel_weird.parts
    assert parts[0] == "traces"
    assert len(parts[1]) == 4 and parts[1].isdigit()
    assert len(parts[2]) == 2 and parts[2].isdigit()
    assert ".." not in parts
    assert parts[4] == "unknown-trace"
    assert parts[5] == "ci-local-1.json"


def test_stage_publish_idempotency_and_conflict_rejection(tmp_path):
    dest = tmp_path / "factory-data-wt"
    t1 = make_trace(stage="ci", run_id="200")
    t2 = make_trace(stage="policy_gate", run_id="200", decision="auto")

    # Primeira gravação
    staged = pt.stage_publish([t1, t2], dest)
    assert len(staged) == 2
    for rel in staged:
        assert (dest / rel).is_file()

    # Segunda gravação idêntica => idempotente, sem erro
    staged_again = pt.stage_publish([t1, t2], dest)
    assert staged_again == staged

    # Conteúdo diferente no mesmo target_path => erro claro sem sobrescrever
    t1_modified = copy.deepcopy(t1)
    t1_modified["status"] = "failure"
    with pytest.raises(FileExistsError, match="Conflito de trace imutável"):
        pt.stage_publish([t1_modified], dest)

    # Arquivo original permanece intacto
    saved = json.loads((dest / staged[0]).read_text(encoding="utf-8"))
    assert saved["status"] == "success"

    # Arquivo existente corrompido => erro claro sem sobrescrever
    (dest / staged[0]).write_text("{corrompido", encoding="utf-8")
    with pytest.raises(FileExistsError, match="não pôde ser comparado"):
        pt.stage_publish([t1], dest)


# --------------------------------------------------------------------------------------
# CLI in-process (merge e stage-publish)
# --------------------------------------------------------------------------------------


def test_cli_merge_and_stage_publish_end_to_end(tmp_path, capsys):
    in_dir = tmp_path / "raw"
    (in_dir / "nested").mkdir(parents=True)
    t_ci = make_trace(stage="ci", created_at="2026-12-05T10:00:00+00:00")
    t_gate = make_trace(
        stage="policy_gate",
        created_at="2026-12-05T10:02:00+00:00",
        decision="human",
        environment="factory-approval",
    )
    (in_dir / "ci-100-1.json").write_text(json.dumps(t_ci), encoding="utf-8")
    (in_dir / "nested" / "policy_gate-100-1.json").write_text(json.dumps(t_gate), encoding="utf-8")

    approvals_file = tmp_path / "approvals.json"
    approvals_file.write_text(
        json.dumps(
            [
                {
                    "environments": [{"name": "factory-approval"}],
                    "state": "approved",
                    "user": {"login": "KleberSouza"},
                    "created_at": "2026-12-05T10:03:00Z",
                }
            ]
        ),
        encoding="utf-8",
    )

    merged_out = tmp_path / "bundle" / "merged.json"
    summary_file = tmp_path / "summary.md"
    markdown_file = tmp_path / "comment.md"

    rc_merge = pt.main(
        [
            "merge",
            "--in-dir",
            str(in_dir),
            "--approvals-file",
            str(approvals_file),
            "--out",
            str(merged_out),
            "--summary-file",
            str(summary_file),
            "--markdown-file",
            str(markdown_file),
        ]
    )
    out_md = capsys.readouterr().out
    assert rc_merge == 0
    assert pt.STICKY_MARKER in out_md
    assert "KleberSouza" in out_md
    assert summary_file.read_text(encoding="utf-8") == markdown_file.read_text(encoding="utf-8")

    merged_data = json.loads(merged_out.read_text(encoding="utf-8"))
    assert len(merged_data) == 2
    assert merged_data[1]["gate"]["approved_by"] == "KleberSouza"

    # Subcomando stage-publish
    wt_dir = tmp_path / "wt"
    rc_stage = pt.main(
        [
            "stage-publish",
            "--merged",
            str(merged_out),
            "--dest-dir",
            str(wt_dir),
        ]
    )
    lines = capsys.readouterr().out.strip().splitlines()
    assert rc_stage == 0
    assert len(lines) == 2
    assert all((wt_dir / line).is_file() for line in lines)


def test_cli_edge_cases_and_errors(tmp_path, capsys):
    # merge com diretório vazio e approvals ausente/inválido -> sucesso com aviso
    empty_dir = tmp_path / "empty"
    merged_out = tmp_path / "merged.json"
    rc = pt.main(
        [
            "merge",
            "--in-dir",
            str(empty_dir),
            "--approvals-file",
            str(tmp_path / "sem-approvals.json"),
            "--out",
            str(merged_out),
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0
    assert "[AVISO]" in captured.err
    assert json.loads(merged_out.read_text(encoding="utf-8")) == []

    bad_approvals = tmp_path / "bad_approvals.json"
    bad_approvals.write_text("{invalido", encoding="utf-8")
    rc_bad_app = pt.main(
        [
            "merge",
            "--in-dir",
            str(empty_dir),
            "--approvals-file",
            str(bad_approvals),
            "--out",
            str(merged_out),
        ]
    )
    assert rc_bad_app == 0
    assert "[AVISO]" in capsys.readouterr().err

    # merge com trace corrompido -> exit 1
    bad_in = tmp_path / "bad_in"
    bad_in.mkdir()
    (bad_in / "broken.json").write_text("{broken", encoding="utf-8")
    assert pt.main(["merge", "--in-dir", str(bad_in), "--out", str(merged_out)]) == 1
    assert "[ERRO]" in capsys.readouterr().err

    # stage-publish com merged ausente, não-lista e conflito -> exit 1
    assert (
        pt.main(["stage-publish", "--merged", str(tmp_path / "no.json"), "--dest-dir", str(tmp_path / "d")])
        == 1
    )
    not_list = tmp_path / "not_list.json"
    not_list.write_text('{"a": 1}', encoding="utf-8")
    assert pt.main(["stage-publish", "--merged", str(not_list), "--dest-dir", str(tmp_path / "d")]) == 1
    assert "[ERRO]" in capsys.readouterr().err

    # Conflito via CLI
    m1 = tmp_path / "m1.json"
    m2 = tmp_path / "m2.json"
    dest = tmp_path / "dest_conflict"
    m1.write_text(json.dumps([make_trace(stage="ci", status="success")]), encoding="utf-8")
    m2.write_text(json.dumps([make_trace(stage="ci", status="failure")]), encoding="utf-8")
    assert pt.main(["stage-publish", "--merged", str(m1), "--dest-dir", str(dest)]) == 0
    assert pt.main(["stage-publish", "--merged", str(m2), "--dest-dir", str(dest)]) == 1
    assert "Conflito" in capsys.readouterr().err


def test_cli_help_renders_without_error(capsys):
    for argv in (["--help"], ["merge", "--help"], ["stage-publish", "--help"]):
        with pytest.raises(SystemExit) as excinfo:
            pt.main(argv)
        assert excinfo.value.code == 0
    assert capsys.readouterr().out
