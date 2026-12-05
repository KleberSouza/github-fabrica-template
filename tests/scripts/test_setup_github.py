"""Testes unitarios do script ``scripts/setup-github.py`` sem chamar ``gh`` nem a rede.

Rodar: ``uvx --with pytest pytest tests/scripts -q``
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "setup-github.py"
RULESET_FILE = ROOT / ".github" / "rulesets" / "main-protection.json"

spec = importlib.util.spec_from_file_location("setup_github", SCRIPT)
assert spec is not None and spec.loader is not None
sg = importlib.util.module_from_spec(spec)
sys.modules["setup_github"] = sg
spec.loader.exec_module(sg)

REPO = "KleberSouza/github-fábrica-template"
REVIEWER = "KleberSouza"
REVIEWER_ID = 424242


@dataclass
class RecordedCall:
    kind: str  # "auth" | "repo_view" | "GET" | "POST" | "PUT" | "DELETE" | "PATCH"
    endpoint: str
    args: list[str]
    input_text: str | None

    @property
    def payload(self) -> Any:
        return json.loads(self.input_text) if self.input_text else None


class FakeRunner:
    """Runner falso baseado em dicionario de respostas para testar sem ``gh`` real."""

    def __init__(
        self,
        responses: dict[tuple[str, str], Any],
        *,
        gh_available: bool = True,
    ) -> None:
        self.responses = responses
        self.gh_available = gh_available
        self.calls: list[RecordedCall] = []

    def is_available(self, binary: str) -> bool:
        return self.gh_available if binary == "gh" else False

    def run(self, args: Sequence[str], input_text: str | None = None) -> Any:
        arg_list = list(args)
        if arg_list[:3] == ["gh", "auth", "status"]:
            key = ("auth", "")
        elif arg_list[:3] == ["gh", "repo", "view"]:
            key = ("repo_view", "")
        elif arg_list[:2] == ["gh", "api"]:
            method = "GET"
            if "--method" in arg_list:
                idx = arg_list.index("--method")
                method = arg_list[idx + 1]
            endpoint = next((a for a in arg_list[2:] if a.startswith("/")), "")
            key = (method, endpoint)
        else:
            raise AssertionError(f"Comando inesperado no FakeRunner: {arg_list}")

        self.calls.append(RecordedCall(key[0], key[1], arg_list, input_text))
        if key not in self.responses:
            raise AssertionError(f"Resposta não configurada no FakeRunner para {key}")
        entry = self.responses[key]
        if callable(entry):
            return entry(arg_list, input_text)
        return entry

    def writes(self) -> list[RecordedCall]:
        return [c for c in self.calls if c.kind in {"POST", "PUT", "DELETE", "PATCH"}]


def ok_json(data: Any) -> Any:
    return sg.CommandResult(0, json.dumps(data), "")


def not_found() -> Any:
    return sg.CommandResult(1, "", "gh: Not Found (HTTP 404)")


def load_real_ruleset() -> dict[str, Any]:
    return json.loads(RULESET_FILE.read_text(encoding="utf-8"))


def base_responses(*, private: bool = False) -> dict[tuple[str, str], Any]:
    return {
        ("auth", ""): sg.CommandResult(0, "Logged in to github.com", ""),
        ("repo_view", ""): sg.CommandResult(0, f"{REPO}\n", ""),
        ("GET", f"/repos/{REPO}"): ok_json(
            {"full_name": REPO, "private": private, "visibility": "private" if private else "public"}
        ),
        ("GET", f"/users/{REVIEWER}"): ok_json({"login": REVIEWER, "id": REVIEWER_ID}),
        ("GET", f"/repos/{REPO}/rulesets"): ok_json([]),
        ("GET", f"/repos/{REPO}/environments/factory-approval"): not_found(),
        ("GET", f"/repos/{REPO}/environments/production-sim"): not_found(),
        ("GET", f"/repos/{REPO}/environments/production-sim/deployment-branch-policies"): ok_json(
            {"total_count": 0, "branch_policies": []}
        ),
    }


def compliant_responses(ruleset: dict[str, Any] | None = None) -> dict[tuple[str, str], Any]:
    rs = ruleset or load_real_ruleset()
    server_rs = {
        **rs,
        "id": 99,
        "source": REPO,
        "source_type": "Repository",
        "node_id": "RRS_abc",
        "_links": {"self": {"href": "https://api.github.com/..."}},
    }
    resp = base_responses()
    # Simula listagem resumida sem 'rules', forcando GET de detalhes por id
    resp[("GET", f"/repos/{REPO}/rulesets")] = ok_json(
        [{"id": 99, "name": rs["name"], "target": "branch", "enforcement": rs["enforcement"]}]
    )
    resp[("GET", f"/repos/{REPO}/rulesets/99")] = ok_json(server_rs)
    resp[("GET", f"/repos/{REPO}/environments/factory-approval")] = ok_json(
        {
            "name": "factory-approval",
            "protection_rules": [
                {
                    "id": 1,
                    "type": "required_reviewers",
                    "prevent_self_review": False,
                    "reviewers": [{"type": "User", "reviewer": {"id": REVIEWER_ID, "login": REVIEWER}}],
                }
            ],
            "deployment_branch_policy": None,
        }
    )
    resp[("GET", f"/repos/{REPO}/environments/production-sim")] = ok_json(
        {
            "name": "production-sim",
            "protection_rules": [
                {
                    "id": 2,
                    "type": "required_reviewers",
                    "prevent_self_review": False,
                    "reviewers": [{"type": "User", "reviewer": {"id": REVIEWER_ID, "login": REVIEWER}}],
                }
            ],
            "deployment_branch_policy": {
                "protected_branches": False,
                "custom_branch_policies": True,
            },
        }
    )
    resp[("GET", f"/repos/{REPO}/environments/production-sim/deployment-branch-policies")] = ok_json(
        {"total_count": 1, "branch_policies": [{"id": 7, "name": "main", "type": "branch"}]}
    )
    return resp


# ---------------------------------------------------------------- dry-run e flags


@pytest.mark.parametrize("extra_args", [[], ["--dry-run"]])
def test_dry_run_never_writes(extra_args, capsys):
    runner = FakeRunner(base_responses())
    rc = sg.main(["--repo", REPO, "--ruleset-file", str(RULESET_FILE), *extra_args], runner=runner)
    out = capsys.readouterr().out

    assert rc == 0
    assert runner.writes() == []
    assert "[LEITURA]" in out
    assert "[PLANO]" in out
    assert "[APLICADO]" not in out
    assert "DRY-RUN" in out


def test_dry_run_and_apply_together_fails(capsys):
    runner = FakeRunner(base_responses())
    rc = sg.main(
        ["--repo", REPO, "--ruleset-file", str(RULESET_FILE), "--dry-run", "--apply"],
        runner=runner,
    )
    err = capsys.readouterr().err

    assert rc == 2
    assert runner.calls == []
    assert "--dry-run" in err and "--apply" in err


# ---------------------------------------------------------------- apply: criacao, idempotencia, update


def test_apply_creates_ruleset_environments_and_branch_policy(capsys):
    responses = base_responses()
    responses[("POST", f"/repos/{REPO}/rulesets")] = ok_json({"id": 101})
    responses[("PUT", f"/repos/{REPO}/environments/factory-approval")] = ok_json({"name": "factory-approval"})
    responses[("PUT", f"/repos/{REPO}/environments/production-sim")] = ok_json({"name": "production-sim"})
    responses[("POST", f"/repos/{REPO}/environments/production-sim/deployment-branch-policies")] = ok_json(
        {"id": 1, "name": "main", "type": "branch"}
    )
    runner = FakeRunner(responses)

    rc = sg.main(["--repo", REPO, "--ruleset-file", str(RULESET_FILE), "--apply"], runner=runner)
    out = capsys.readouterr().out

    assert rc == 0
    assert "[APLICADO]" in out
    assert "4 aplicado(s)" in out

    writes = runner.writes()
    assert [(w.kind, w.endpoint) for w in writes] == [
        ("POST", f"/repos/{REPO}/rulesets"),
        ("PUT", f"/repos/{REPO}/environments/factory-approval"),
        ("PUT", f"/repos/{REPO}/environments/production-sim"),
        ("POST", f"/repos/{REPO}/environments/production-sim/deployment-branch-policies"),
    ]

    # Confere cabecalhos oficiais e --input - em todas as escritas
    for w in writes:
        assert "Accept: application/vnd.github+json" in w.args
        assert "X-GitHub-Api-Version: 2022-11-28" in w.args
        assert "--input" in w.args and "-" in w.args

    # Confere payloads exatos dos environments e da branch policy
    factory_payload = writes[1].payload
    assert factory_payload == {
        "wait_timer": 0,
        "prevent_self_review": False,
        "reviewers": [{"type": "User", "id": REVIEWER_ID}],
        "deployment_branch_policy": None,
    }

    prod_payload = writes[2].payload
    assert prod_payload == {
        "wait_timer": 0,
        "prevent_self_review": False,
        "reviewers": [{"type": "User", "id": REVIEWER_ID}],
        "deployment_branch_policy": {
            "protected_branches": False,
            "custom_branch_policies": True,
        },
    }

    bp_payload = writes[3].payload
    assert bp_payload == {"name": "main", "type": "branch"}


def test_idempotency_second_run_writes_nothing(capsys):
    runner = FakeRunner(compliant_responses())
    rc = sg.main(["--repo", REPO, "--ruleset-file", str(RULESET_FILE), "--apply"], runner=runner)
    out = capsys.readouterr().out

    assert rc == 0
    assert runner.writes() == []
    assert out.count("[OK já conforme]") == 4
    assert "0 aplicado(s)" in out


def test_apply_updates_when_ruleset_or_environment_differs(capsys):
    responses = compliant_responses()
    # Divergencia no ruleset (enforcement diferente) e em factory-approval (prevent_self_review True)
    divergent_rs = {**load_real_ruleset(), "id": 99, "enforcement": "disabled"}
    responses[("GET", f"/repos/{REPO}/rulesets/99")] = ok_json(divergent_rs)
    responses[("GET", f"/repos/{REPO}/environments/factory-approval")] = ok_json(
        {
            "name": "factory-approval",
            "protection_rules": [
                {
                    "type": "required_reviewers",
                    "prevent_self_review": True,
                    "reviewers": [{"type": "User", "reviewer": {"id": REVIEWER_ID}}],
                }
            ],
            "deployment_branch_policy": None,
        }
    )
    responses[("PUT", f"/repos/{REPO}/rulesets/99")] = ok_json({"id": 99})
    responses[("PUT", f"/repos/{REPO}/environments/factory-approval")] = ok_json({"name": "factory-approval"})

    runner = FakeRunner(responses)
    rc = sg.main(["--repo", REPO, "--ruleset-file", str(RULESET_FILE), "--apply"], runner=runner)
    out = capsys.readouterr().out

    assert rc == 0
    writes = runner.writes()
    assert [(w.kind, w.endpoint) for w in writes] == [
        ("PUT", f"/repos/{REPO}/rulesets/99"),
        ("PUT", f"/repos/{REPO}/environments/factory-approval"),
    ]
    assert writes[0].payload["enforcement"] == "active"
    assert writes[1].payload["prevent_self_review"] is False
    assert "2 aplicado(s)" in out
    assert "2 já conforme(s)" in out


# ---------------------------------------------------------------- --require-check


def test_merge_required_checks_injects_rule_without_integration_id():
    original = load_real_ruleset()
    updated = sg.merge_required_checks(original, ["ci / test", "ci / lint", "ci / test"])

    # Funcao pura: não altera original
    assert not any(r["type"] == "required_status_checks" for r in original["rules"])

    rsc = next(r for r in updated["rules"] if r["type"] == "required_status_checks")
    assert rsc["parameters"]["strict_required_status_checks_policy"] is False
    assert rsc["parameters"]["required_status_checks"] == [
        {"context": "ci / test"},
        {"context": "ci / lint"},
    ]
    for item in rsc["parameters"]["required_status_checks"]:
        assert "integration_id" not in item


def test_cli_require_check_sends_required_status_checks_rule():
    responses = base_responses()
    responses[("POST", f"/repos/{REPO}/rulesets")] = ok_json({"id": 55})
    runner = FakeRunner(responses)

    rc = sg.main(
        [
            "--repo",
            REPO,
            "--ruleset-file",
            str(RULESET_FILE),
            "--require-check",
            "ci / test",
            "--require-check",
            "policy-gate",
            "--skip-environments",
            "--apply",
        ],
        runner=runner,
    )

    assert rc == 0
    writes = runner.writes()
    assert len(writes) == 1
    rsc = next(r for r in writes[0].payload["rules"] if r["type"] == "required_status_checks")
    assert rsc == {
        "type": "required_status_checks",
        "parameters": {
            "strict_required_status_checks_policy": False,
            "required_status_checks": [
                {"context": "ci / test"},
                {"context": "policy-gate"},
            ],
        },
    }


# ---------------------------------------------------------------- validacoes e pre-checagens


@pytest.mark.parametrize(
    "content",
    [
        "{json quebrado",
        json.dumps([]),
        json.dumps({"enforcement": "active", "rules": [{"type": "deletion"}]}),
        json.dumps({"name": "x", "enforcement": "bogus", "rules": [{"type": "deletion"}]}),
        json.dumps({"name": "x", "enforcement": "active", "rules": []}),
        json.dumps({"name": "x", "enforcement": "active", "rules": [{"type": "tipo_invalido"}]}),
    ],
)
def test_invalid_ruleset_json_fails_with_exit_2(tmp_path, content, capsys):
    bad_file = tmp_path / "bad.json"
    bad_file.write_text(content, encoding="utf-8")
    runner = FakeRunner(base_responses())

    rc = sg.main(["--repo", REPO, "--ruleset-file", str(bad_file)], runner=runner)
    err = capsys.readouterr().err

    assert rc == 2
    assert runner.writes() == []
    assert "[ERRO]" in err


def test_private_repo_warns_only_in_dry_run(capsys):
    runner = FakeRunner(base_responses(private=True))
    rc = sg.main(["--repo", REPO, "--ruleset-file", str(RULESET_FILE)], runner=runner)
    out = capsys.readouterr().out

    assert rc == 0
    assert runner.writes() == []
    assert "[AVISO]" in out
    assert "Free" in out


def test_gh_missing_or_unauthenticated_returns_2(capsys):
    runner_missing = FakeRunner(base_responses(), gh_available=False)
    assert sg.main(["--repo", REPO, "--ruleset-file", str(RULESET_FILE)], runner=runner_missing) == 2

    responses = base_responses()
    responses[("auth", "")] = sg.CommandResult(1, "", "not logged into any GitHub hosts")
    runner_unauth = FakeRunner(responses)
    rc = sg.main(["--repo", REPO, "--ruleset-file", str(RULESET_FILE)], runner=runner_unauth)
    assert rc == 2
    assert "not logged into" in capsys.readouterr().err


def test_auto_detect_repo_via_gh_repo_view():
    runner = FakeRunner(compliant_responses())
    rc = sg.main(["--ruleset-file", str(RULESET_FILE), "--skip-environments"], runner=runner)

    assert rc == 0
    assert any(c.kind == "repo_view" for c in runner.calls)
    assert runner.writes() == []


def test_real_repository_ruleset_file_is_valid():
    data = load_real_ruleset()
    assert sg.validate_ruleset(data) == []
    assert sg.ruleset_matches({**data, "id": 1, "source": REPO, "_links": {}}, data) is True


def test_build_environment_payload_pure_function():
    assert sg.build_environment_payload(7, restricted_to_custom_branches=False) == {
        "wait_timer": 0,
        "prevent_self_review": False,
        "reviewers": [{"type": "User", "id": 7}],
        "deployment_branch_policy": None,
    }
    assert sg.build_environment_payload(7, restricted_to_custom_branches=True) == {
        "wait_timer": 0,
        "prevent_self_review": False,
        "reviewers": [{"type": "User", "id": 7}],
        "deployment_branch_policy": {
            "protected_branches": False,
            "custom_branch_policies": True,
        },
    }
