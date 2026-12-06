"""Testes unitários do avaliador de política ``.factory/scripts/policy.py``.

Rodar: ``uvx --with pytest --with pyyaml==6.0.4 pytest tests/factory -q``
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".factory" / "scripts" / "policy.py"
REAL_POLICY = ROOT / ".factory" / "autonomy-policy.yml"

spec = importlib.util.spec_from_file_location("factory_policy", SCRIPT)
assert spec is not None and spec.loader is not None
pol = importlib.util.module_from_spec(spec)
sys.modules["factory_policy"] = pol
spec.loader.exec_module(pol)


def load_real_policy() -> dict:
    return pol.load_policy(REAL_POLICY.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------
# Carregamento e validação da política
# --------------------------------------------------------------------------------------


def test_real_autonomy_policy_file_is_valid():
    data = load_real_policy()
    assert data["version"] == 1
    assert data["default_tier"] == "medium"
    assert data["quality"]["max_retries"] == 2
    assert pol.validate_policy(data) == []


def test_load_policy_rejects_malformed_yaml():
    with pytest.raises(pol.PolicyError, match="YAML malformado"):
        pol.load_policy("version: [1, 2\n")


def test_validate_policy_rejects_non_mapping():
    errors = pol.validate_policy(["nao", "e", "dict"])
    assert len(errors) == 1
    assert "objeto YAML" in errors[0]


@pytest.mark.parametrize("bad_version", [None, 2, "1", True, False])
def test_validate_policy_rejects_invalid_version(bad_version):
    data = load_real_policy()
    data["version"] = bad_version
    errors = pol.validate_policy(data)
    assert any("version" in e for e in errors)


def test_validate_policy_rejects_unknown_tiers_and_invalid_stages():
    data = load_real_policy()
    data["default_tier"] = "ultra"
    data["risk_tiers"]["mega"] = "desconhecido"
    data["path_rules"].append({"tier": "extreme", "paths": []})
    data["path_rules"].append("nao-dict")
    del data["stages"]["merge_review"]["critical"]
    data["stages"]["merge_review"]["low"] = "maybe"
    data["stages"]["merge_review"]["bogus"] = "auto"
    data["stages"]["etapa_extra"] = {"low": "auto", "medium": "auto", "high": "auto", "critical": "auto"}
    del data["stages"]["deploy"]
    data["quality"]["max_retries"] = 0
    data["fast_lane"]["when"] = "unknown"
    data["fast_lane"]["require"] = "nao-lista"

    errors = pol.validate_policy(data)
    joined = "\n".join(errors)
    assert "default_tier" in joined
    assert "risk_tiers" in joined
    assert "path_rules" in joined
    assert "sem o tier obrigatório 'critical'" in joined
    assert "esperado 'auto' ou 'human'" in joined
    assert "Tier desconhecido 'bogus'" in joined
    assert "Etapa desconhecida" in joined
    assert "Etapa obrigatória ausente" in joined
    assert "max_retries" in joined
    assert "fast_lane.when" in joined
    assert "fast_lane.require" in joined


def test_validate_policy_rejects_wrong_container_types():
    bad = {
        "version": 1,
        "risk_tiers": "nao-dict",
        "path_rules": "nao-lista",
        "stages": {
            "spec_approval": "nao-dict",
            "plan_approval": "nao-dict",
            "implement": "nao-dict",
            "merge_review": "nao-dict",
            "deploy": "nao-dict",
        },
        "quality": "nao-dict",
        "fast_lane": "nao-dict",
    }
    errors = pol.validate_policy(bad)
    assert len(errors) >= 6


# --------------------------------------------------------------------------------------
# Normalização e matching de globs
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "pattern", "expected"),
    [
        # **/*.md casa raiz e subpastas profundas
        ("README.md", "**/*.md", True),
        ("./README.md", "**/*.md", True),
        ("docs/a.md", "**/*.md", True),
        ("docs/a/b.md", "**/*.md", True),
        (r"docs\a\b.md", "**/*.md", True),
        ("README.txt", "**/*.md", False),
        ("docs/a.mdx", "**/*.md", False),
        # .github/**
        (".github/x/y.yml", ".github/**", True),
        (".github/CODEOWNERS", ".github/**", True),
        (".github-extra/x.yml", ".github/**", False),
        # specs/*/contracts/** (* não cruza /)
        ("specs/001-conta/contracts/openapi.yaml", "specs/*/contracts/**", True),
        ("specs/001-conta/contracts/v2/api.yaml", "specs/*/contracts/**", True),
        ("specs/a/b/contracts/openapi.yaml", "specs/*/contracts/**", False),
        ("specs/contracts/openapi.yaml", "specs/*/contracts/**", False),
        ("specs/001-conta/spec.md", "specs/*/contracts/**", False),
        # apps/web/src/**/*.css (zero ou mais diretórios no meio)
        ("apps/web/src/global.css", "apps/web/src/**/*.css", True),
        ("apps/web/src/styles/main.css", "apps/web/src/**/*.css", True),
        ("apps/web/messages/pt.css", "apps/web/src/**/*.css", False),
        # * não cruza /
        ("README.md", "*.md", True),
        ("docs/README.md", "*.md", False),
        # ? e ** sozinho / consecutivo
        ("a/b1.py", "a/b?.py", True),
        ("a/b12.py", "a/b?.py", False),
        ("qualquer/coisa.txt", "**", True),
        ("a/b/c.py", "a/**/**/c.py", True),
        # vazios
        ("", "**/*.md", False),
        ("README.md", "", False),
        (".", "**/*.md", False),
    ],
)
def test_match_path(path, pattern, expected):
    assert pol.match_path(path, pattern) is expected


# --------------------------------------------------------------------------------------
# Classificação de arquivos
# --------------------------------------------------------------------------------------


def test_classify_paths_empty_returns_low():
    policy = load_real_policy()
    tier, details = pol.classify_paths(["", "   "], policy)
    assert tier == "low"
    assert details == []


def test_classify_paths_uses_highest_matching_rule_and_default_tier():
    policy = load_real_policy()
    paths = [
        "README.md",                     # low (**/*.md)
        "apps/web/src/styles/app.css",   # casa medium (apps/web/src/**) E low (apps/web/src/**/*.css) => medium
        "scripts/helper.py",             # sem regra => default_tier (medium)
        "README.md",                     # duplicado deve ser deduplicado
    ]
    tier, details = pol.classify_paths(paths, policy)
    assert tier == "medium"
    assert len(details) == 3

    by_path = {d.path: d for d in details}
    assert by_path["README.md"].tier == "low"
    assert by_path["README.md"].used_default is False
    assert by_path["apps/web/src/styles/app.css"].tier == "medium"
    assert len(by_path["apps/web/src/styles/app.css"].matched_patterns) == 2
    assert by_path["scripts/helper.py"].tier == "medium"
    assert by_path["scripts/helper.py"].used_default is True


def test_classify_paths_pr_tier_is_max_across_files():
    policy = load_real_policy()
    tier, details = pol.classify_paths(
        ["apps/web/messages/pt.json", "packages/split-core/src/calc.ts"],
        policy,
    )
    assert tier == "high"
    assert [d.tier for d in details] == ["low", "high"]


# --------------------------------------------------------------------------------------
# Parsing do corpo do PR
# --------------------------------------------------------------------------------------


def test_parse_pr_body_extracts_all_template_fields():
    body = """
    ## Contrato
    <!-- comentário inicial -->
    **Issue**: #42
    **Spec**: `specs/001-conta/spec.md`
    **Risk Tier**: high
    **Lane**: normal (fluxo completo)

    ## Risco
    **Risk Tier**: <!-- low | medium | high | critical -->
    """
    meta = pol.parse_pr_body(body)
    assert meta == pol.PRMetadata(
        issue=42,
        spec="specs/001-conta/spec.md",
        risk_tier="high",
        lane="normal",
    )


def test_parse_pr_body_ignores_html_comments_and_placeholders():
    template_unfilled = """
    **Issue**: #<!-- número da issue -->
    **Spec**: <!-- caminho para specs/NNN-*/spec.md, se houver -->
    **Risk Tier**: <!-- low | medium | high | critical -->
    **Lane**: <!-- fast (via rápida) | normal (fluxo completo) -->
    **Risk Tier**: low | medium | high | critical
    **Lane**: fast | normal
    """
    meta = pol.parse_pr_body(template_unfilled)
    assert meta == pol.PRMetadata(issue=None, spec=None, risk_tier=None, lane=None)


@pytest.mark.parametrize(
    ("body", "expected_issue"),
    [
        ("Closes #17", 17),
        ("Fixes: #23", 23),
        ("Resolves #99\nMais texto", 99),
        ("**Issue**: https://github.com/KleberSouza/app/issues/55", 55),
        ("**Issue**: 12", 12),
    ],
)
def test_parse_pr_body_accepts_issue_variants(body, expected_issue):
    assert pol.parse_pr_body(body).issue == expected_issue


def test_parse_pr_body_markdown_spec_link_and_empty_body():
    assert pol.parse_pr_body("") == pol.PRMetadata()
    meta = pol.parse_pr_body(
        "**Spec**: [spec curta](specs/002-texto/spec.md)\n**Lane**: `fast`"
    )
    assert meta.spec == "specs/002-texto/spec.md"
    assert meta.lane == "fast"

    # Placeholders de spec devem ser ignorados
    meta_na = pol.parse_pr_body("**Spec**: N/A")
    assert meta_na.spec is None


def test_parse_pr_body_empty_fields_do_not_consume_next_line():
    meta_spec = pol.parse_pr_body("**Spec**:\n**Lane**: fast\n")
    assert meta_spec.spec is None
    assert meta_spec.lane == "fast"

    meta_spec_crlf = pol.parse_pr_body("**Spec**:   \r\n**Lane**: fast\r\n")
    assert meta_spec_crlf.spec is None
    assert meta_spec_crlf.lane == "fast"

    meta_issue = pol.parse_pr_body("**Issue**:\n#7 algo\n")
    assert meta_issue.issue is None

    meta_risk = pol.parse_pr_body("**Risk Tier**:\nhigh\n")
    assert meta_risk.risk_tier is None


# --------------------------------------------------------------------------------------
# Detecção de etapa e contagem de falhas seguidas
# --------------------------------------------------------------------------------------


def test_detect_stage_automatic_and_explicit():
    assert pol.detect_stage(["specs/001-bar/spec.md"]) == "spec_approval"
    assert pol.detect_stage(["specs/001-bar/spec.md", "specs/001-bar/plan.md"]) == "plan_approval"
    assert pol.detect_stage(["specs/001-bar/tasks.md"]) == "plan_approval"
    assert pol.detect_stage(["specs/001-bar/spec.md", "apps/api/a.ts"]) == "merge_review"
    assert pol.detect_stage(["apps/web/messages/pt.json"]) == "merge_review"
    assert pol.detect_stage([]) == "merge_review"

    assert pol.detect_stage(["apps/api/a.ts"], explicit="deploy") == "deploy"
    with pytest.raises(ValueError, match="Etapa desconhecida"):
        pol.detect_stage([], explicit="invalida")


def test_count_consecutive_failures():
    assert pol.count_consecutive_failures([]) == 0
    assert pol.count_consecutive_failures(["success", "failure", "failure"]) == 0
    assert pol.count_consecutive_failures(["failure", "timed_out", "success", "failure"]) == 2
    assert (
        pol.count_consecutive_failures(
            [None, "", "cancelled", "failure", "skipped", "timed_out", "success", "failure"]
        )
        == 2
    )


# --------------------------------------------------------------------------------------
# Avaliação da política: cenários do design (A, B, C) e todas as regras
# --------------------------------------------------------------------------------------


def test_scenario_a_fast_lane_low_auto_in_merge_review():
    policy = load_real_policy()
    pr_body = """
    **Issue**: #10
    **Spec**: specs/002-acento/spec.md
    **Risk Tier**: low
    **Lane**: fast
    """
    res = pol.evaluate(policy, ["apps/web/messages/pt.json"], pr_body=pr_body)

    assert res.tier == "low"
    assert res.lane == "fast"
    assert res.stage == "merge_review"
    assert res.decision == "auto"
    assert res.escalated is False


def test_scenario_a_accepts_short_spec_among_changed_files():
    policy = load_real_policy()
    res = pol.evaluate(
        policy,
        ["apps/web/messages/pt.json", "specs/002-acento/spec.md"],
        pr_body="Closes #11",
    )
    assert res.tier == "low"
    assert res.lane == "fast"
    assert res.stage == "merge_review"
    assert res.decision == "auto"


def test_scenario_b_split_core_high_human_in_merge_and_spec_approval():
    policy = load_real_policy()
    res_merge = pol.evaluate(policy, ["packages/split-core/src/x.ts"])
    assert res_merge.tier == "high"
    assert res_merge.lane == "normal"
    assert res_merge.stage == "merge_review"
    assert res_merge.decision == "human"

    res_spec = pol.evaluate(
        policy,
        ["packages/split-core/src/x.ts"],
        stage="spec_approval",
    )
    assert res_spec.tier == "high"
    assert res_spec.stage == "spec_approval"
    assert res_spec.decision == "human"


def test_scenario_c_critical_hard_gate_cannot_be_relaxed_by_yaml():
    relaxed = copy.deepcopy(load_real_policy())
    relaxed["stages"]["merge_review"]["critical"] = "auto"

    res = pol.evaluate(relaxed, [".github/workflows/ci.yml"])
    assert res.tier == "critical"
    assert res.decision == "human"
    assert any("Hard gate" in r and "critical" in r for r in res.reasons)


def test_deploy_hard_gate_cannot_be_relaxed_by_yaml():
    relaxed = copy.deepcopy(load_real_policy())
    relaxed["stages"]["deploy"]["low"] = "auto"

    res = pol.evaluate(
        relaxed,
        ["apps/web/messages/pt.json"],
        pr_body="**Issue**: #1\n**Spec**: specs/001/spec.md",
        stage="deploy",
    )
    assert res.tier == "low"
    assert res.stage == "deploy"
    assert res.decision == "human"
    assert any("Hard gate" in r and "deploy" in r for r in res.reasons)


def test_declared_risk_tier_can_only_raise_never_lower():
    policy = load_real_policy()

    # Agente tenta baixar critical para low -> ignorado
    res_lower = pol.evaluate(
        policy,
        [".github/workflows/ci.yml"],
        pr_body="**Issue**: #1\n**Spec**: specs/001/spec.md\n**Risk Tier**: low",
    )
    assert res_lower.tier == "critical"
    assert res_lower.decision == "human"
    assert any("nunca abaixa" in r for r in res_lower.reasons)

    # Autor sobe arquivo low (README.md) para high -> sobe para high
    res_raise = pol.evaluate(
        policy,
        ["README.md"],
        pr_body="**Issue**: #2\n**Risk Tier**: high",
    )
    assert res_raise.tier == "high"
    assert res_raise.decision == "human"
    assert any("elevado" in r for r in res_raise.reasons)


def test_fast_lane_missing_spec_or_issue_forces_human():
    policy = load_real_policy()

    res_no_spec = pol.evaluate(
        policy,
        ["apps/web/messages/pt.json"],
        pr_body="**Issue**: #10\n**Lane**: fast",
    )
    assert res_no_spec.tier == "low"
    assert res_no_spec.lane == "normal"
    assert res_no_spec.decision == "human"
    assert any(
        "via rápida exige contrato da issue e spec curta" in r.lower()
        for r in res_no_spec.reasons
    )

    res_no_issue = pol.evaluate(
        policy,
        ["apps/web/messages/pt.json"],
        pr_body="**Spec**: specs/002-texto/spec.md",
    )
    assert res_no_issue.decision == "human"
    assert res_no_issue.lane == "normal"


def test_declared_fast_lane_with_tier_above_low_keeps_base_decision_and_normal_lane():
    policy = load_real_policy()
    # Em implement, medium tem decisão base 'auto'; declarar Lane: fast não deve mudar para human
    res = pol.evaluate(
        policy,
        ["apps/api/src/bills.ts"],
        pr_body="**Issue**: #15\n**Lane**: fast",
        stage="implement",
    )
    assert res.tier == "medium"
    assert res.lane == "normal"
    assert res.decision == "auto"
    assert any("apenas para risco 'low'" in r for r in res.reasons)


def test_retries_blocked_below_limit_and_human_escalated_at_limit():
    policy = load_real_policy()
    body = "**Issue**: #10\n**Spec**: specs/002-acento/spec.md"

    # 1 falha (< max_retries=2) => blocked, sem chamar humano
    res_1 = pol.evaluate(
        policy,
        ["apps/web/messages/pt.json"],
        pr_body=body,
        ci_result="failure",
        consecutive_failures=1,
    )
    assert res_1.decision == "blocked"
    assert res_1.escalated is False

    # 2 falhas (>= max_retries=2) => human, escalated=True
    res_2 = pol.evaluate(
        policy,
        ["apps/web/messages/pt.json"],
        pr_body=body,
        ci_result="failure",
        consecutive_failures=2,
    )
    assert res_2.decision == "human"
    assert res_2.escalated is True
    assert any("2 falhas seguidas (max_retries=2): parar e chamar humano" in r for r in res_2.reasons)


def test_evaluate_missing_or_invalid_policy_fails_closed_to_human():
    res_none = pol.evaluate(None, ["README.md"])
    assert res_none.decision == "human"
    assert res_none.escalated is True

    res_bad = pol.evaluate({"version": 99}, ["README.md"])
    assert res_bad.decision == "human"
    assert res_bad.escalated is True
    assert any("inválida" in r for r in res_bad.reasons)


# --------------------------------------------------------------------------------------
# CLI in-process (main(argv))
# --------------------------------------------------------------------------------------


def test_cli_main_writes_output_and_summary_files(tmp_path, capsys):
    changed = tmp_path / "changed.txt"
    changed.write_text("apps/web/messages/pt.json\n", encoding="utf-8")

    body_file = tmp_path / "pr_body.md"
    body_file.write_text(
        "**Issue**: #7\n**Spec**: specs/002-texto/spec.md\n**Lane**: fast\n",
        encoding="utf-8",
    )

    out_file = tmp_path / "github_output.txt"
    sum_file = tmp_path / "github_summary.md"

    rc = pol.main(
        [
            "--policy",
            str(REAL_POLICY),
            "--changed-files",
            str(changed),
            "--pr-body-file",
            str(body_file),
            "--output-file",
            str(out_file),
            "--summary-file",
            str(sum_file),
        ]
    )
    stdout = capsys.readouterr().out

    assert rc == 0
    assert "### Política de Autonomia" in stdout
    assert "apps/web/messages/pt.json" in stdout

    outputs = dict(line.split("=", 1) for line in out_file.read_text(encoding="utf-8").splitlines())
    assert outputs["decision"] == "auto"
    assert outputs["tier"] == "low"
    assert outputs["lane"] == "fast"
    assert outputs["stage"] == "merge_review"
    assert outputs["escalated"] == "false"

    summary = sum_file.read_text(encoding="utf-8")
    assert "| **Decisão (`decision`)** | `auto` |" in summary
    assert "`apps/web/messages/pt.json`" in summary


def test_cli_main_json_output_and_ci_conclusions_file(tmp_path, capsys):
    changed = tmp_path / "changed.txt"
    changed.write_text("apps/web/messages/pt.json\n", encoding="utf-8")

    conclusions = tmp_path / "conclusions.json"
    conclusions.write_text(
        json.dumps([{"conclusion": "failure"}, {"conclusion": "timed_out"}, {"conclusion": "success"}]),
        encoding="utf-8",
    )

    rc = pol.main(
        [
            "--policy",
            str(REAL_POLICY),
            "--changed-files",
            str(changed),
            "--ci-conclusions-file",
            str(conclusions),
            "--ci-result",
            "failure",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert rc == 0
    assert payload["decision"] == "human"
    assert payload["escalated"] is True
    assert any("2 falhas seguidas (max_retries=2)" in r for r in payload["reasons"])


def test_cli_main_conclusions_variants_and_fallback(tmp_path, capsys):
    changed = tmp_path / "changed.txt"
    changed.write_text("", encoding="utf-8")

    # Lista JSON de strings + --consecutive-failures
    c_list = tmp_path / "list.json"
    c_list.write_text(json.dumps(["failure", "success"]), encoding="utf-8")
    rc = pol.main(
        [
            "--policy",
            str(REAL_POLICY),
            "--changed-files",
            str(changed),
            "--ci-conclusions-file",
            str(c_list),
            "--consecutive-failures",
            "1",
            "--ci-result",
            "failure",
            "--json",
        ]
    )
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "blocked"

    # Texto linha a linha
    c_lines = tmp_path / "lines.txt"
    c_lines.write_text("failure\nfailure\nsuccess\n", encoding="utf-8")
    rc2 = pol.main(
        [
            "--policy",
            str(REAL_POLICY),
            "--changed-files",
            str(changed),
            "--ci-conclusions-file",
            str(c_lines),
            "--ci-result",
            "failure",
            "--json",
        ]
    )
    assert rc2 == 0
    assert json.loads(capsys.readouterr().out)["escalated"] is True

    # Conclusões inválidas ou ausentes -> fallback 0 com aviso em stderr
    c_bad = tmp_path / "bad.json"
    c_bad.write_text("[json quebrado", encoding="utf-8")
    rc3 = pol.main(
        [
            "--policy",
            str(REAL_POLICY),
            "--changed-files",
            str(changed),
            "--ci-conclusions-file",
            str(c_bad),
            "--ci-result",
            "failure",
            "--json",
        ]
    )
    captured = capsys.readouterr()
    assert rc3 == 0
    assert "[AVISO]" in captured.err
    assert json.loads(captured.out)["decision"] == "blocked"

    rc4 = pol.main(
        [
            "--policy",
            str(REAL_POLICY),
            "--changed-files",
            str(changed),
            "--ci-conclusions-file",
            str(tmp_path / "nao-existe.json"),
            "--json",
        ]
    )
    assert rc4 == 0
    assert "[AVISO]" in capsys.readouterr().err


def test_cli_main_missing_or_invalid_policy_returns_0_human_fail_closed(tmp_path, capsys):
    changed = tmp_path / "changed.txt"
    changed.write_text("README.md\n", encoding="utf-8")
    out_file = tmp_path / "out.txt"

    # Política ausente
    rc_missing = pol.main(
        [
            "--policy",
            str(tmp_path / "ausente.yml"),
            "--changed-files",
            str(changed),
            "--output-file",
            str(out_file),
            "--json",
        ]
    )
    payload_missing = json.loads(capsys.readouterr().out)
    assert rc_missing == 0
    assert payload_missing["decision"] == "human"
    assert payload_missing["escalated"] is True
    assert "decision=human\n" in out_file.read_text(encoding="utf-8")

    # Política inválida
    bad_policy = tmp_path / "bad.yml"
    bad_policy.write_text("version: 99\n", encoding="utf-8")
    rc_bad = pol.main(
        [
            "--policy",
            str(bad_policy),
            "--changed-files",
            str(changed),
            "--json",
        ]
    )
    payload_bad = json.loads(capsys.readouterr().out)
    assert rc_bad == 0
    assert payload_bad["decision"] == "human"
    assert payload_bad["escalated"] is True


def test_cli_main_usage_errors_return_2(tmp_path, capsys):
    changed = tmp_path / "changed.txt"
    changed.write_text("README.md\n", encoding="utf-8")

    # --changed-files ausente
    assert (
        pol.main(["--policy", str(REAL_POLICY), "--changed-files", str(tmp_path / "nao.txt")])
        == 2
    )
    # --pr-body-file ausente
    assert (
        pol.main(
            [
                "--policy",
                str(REAL_POLICY),
                "--changed-files",
                str(changed),
                "--pr-body-file",
                str(tmp_path / "sem-body.md"),
            ]
        )
        == 2
    )
    # --consecutive-failures negativo
    assert (
        pol.main(
            [
                "--policy",
                str(REAL_POLICY),
                "--changed-files",
                str(changed),
                "--consecutive-failures",
                "-1",
            ]
        )
        == 2
    )
    assert "[ERRO]" in capsys.readouterr().err


def test_cli_help_renders_without_error(capsys):
    with pytest.raises(SystemExit) as excinfo:
        pol.main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "--policy" in out
    assert "--changed-files" in out
    assert "--ci-conclusions-file" in out
