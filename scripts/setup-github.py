#!/usr/bin/env python3
"""Configura guardrails remotos no GitHub (ruleset e environments) via ``gh api``.

Este script implementa a aplicação idempotente dos guardrails das etapas t0.4, t0.5 e t0.6:

- Ruleset de proteção da branch padrão (por padrão ``.github/rulesets/main-protection.json``),
  aplicando sempre ``DEFAULT_REQUIRED_CHECKS`` (``ci / test``) em ``required_status_checks``
  e aceitando checks adicionais via ``--require-check`` (repetível, sem duplicar — por exemplo,
  ``--require-check "policy-gate / gate"`` quando um app consumidor usar ``enforce: true``).
- Environment ``factory-approval`` com revisor obrigatório e ``prevent_self_review: false``.
- Environment ``production-sim`` com revisor obrigatório, ``prevent_self_review: false`` e
  política de branch restrita a ``main``.

Padrao seguro: sem ``--apply``, o script opera em modo dry-run (executa apenas leituras GET
e imprime o plano de ações). Nenhuma alteração é feita no GitHub sem ``--apply``.

Codigos de saída:
- 0: sucesso (plano impresso, tudo já conforme ou alterações aplicadas).
- 1: erro retornado pelo ``gh`` durante leitura de recurso ou aplicação.
- 2: falha de pré-checagem (argumentos inválidos, ``gh`` ausente/não autenticado, repositório
     inexistente ou JSON do ruleset inválido).
"""

from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, Sequence

API_HEADERS: tuple[str, ...] = (
    "-H",
    "Accept: application/vnd.github+json",
    "-H",
    "X-GitHub-Api-Version: 2022-11-28",
)

ALLOWED_RULE_TYPES: frozenset[str] = frozenset(
    {
        "deletion",
        "non_fast_forward",
        "pull_request",
        "required_status_checks",
        "creation",
        "update",
    }
)

ALLOWED_ENFORCEMENTS: frozenset[str] = frozenset({"disabled", "active", "evaluate"})
ALLOWED_TARGETS: frozenset[str] = frozenset({"branch", "tag", "push"})
RULESET_API_FIELDS: tuple[str, ...] = (
    "name",
    "target",
    "enforcement",
    "bypass_actors",
    "conditions",
    "rules",
)
# Checks obrigatórios padrão do template. Em apps consumidores que habilitarem o
# policy-gate com `enforce: true`, passe `--require-check "policy-gate / gate"` na CLI
# (não incluído aqui porque o próprio template roda o policy-gate em modo report-only).
DEFAULT_REQUIRED_CHECKS: tuple[str, ...] = ("ci / test",)


@dataclass(frozen=True)
class CommandResult:
    """Resultado de uma invocacao externa de comando."""

    returncode: int
    stdout: str = ""
    stderr: str = ""


class Runner(Protocol):
    """Interface injetável para executar comandos ``gh`` (permite fakes em testes)."""

    def is_available(self, binary: str) -> bool:
        """Indica se o binario existe no PATH."""

    def run(self, args: Sequence[str], input_text: str | None = None) -> CommandResult:
        """Executa o comando sem shell e devolve código de saída, stdout e stderr."""


class SubprocessRunner:
    """Executor padrão que chama o binario real via ``subprocess.run`` (sem shell)."""

    def is_available(self, binary: str) -> bool:
        return shutil.which(binary) is not None

    def run(self, args: Sequence[str], input_text: str | None = None) -> CommandResult:
        proc = subprocess.run(
            list(args),
            input=input_text,
            text=True,
            capture_output=True,
            check=False,
            shell=False,
        )
        return CommandResult(
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )


@dataclass(frozen=True)
class ActionPlan:
    """Representa uma ação planejada (criar, atualizar ou nenhuma mudanca)."""

    action: str  # "create" | "update" | "noop"
    resource: str
    method: str | None
    endpoint: str
    payload: dict[str, Any] | None
    reason: str


# --------------------------------------------------------------------------------------
# Funções puras (validação, construcao de payloads, comparacao e planejamento)
# --------------------------------------------------------------------------------------


def validate_ruleset(data: Any) -> list[str]:
    """Valida a estrutura basica do JSON de ruleset. Retorna lista de erros (vazia se ok)."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["O arquivo de ruleset deve conter um objeto JSON."]

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append("Campo obrigatório 'name' ausente ou vazio.")

    enforcement = data.get("enforcement")
    if enforcement not in ALLOWED_ENFORCEMENTS:
        errors.append(
            f"Campo 'enforcement' inválido ({enforcement!r}); esperado um de: "
            f"{', '.join(sorted(ALLOWED_ENFORCEMENTS))}."
        )

    target = data.get("target")
    if target is not None and target not in ALLOWED_TARGETS:
        errors.append(
            f"Campo 'target' inválido ({target!r}); esperado um de: "
            f"{', '.join(sorted(ALLOWED_TARGETS))}."
        )

    if "bypass_actors" in data and not isinstance(data["bypass_actors"], list):
        errors.append("Campo 'bypass_actors' deve ser uma lista.")

    if "conditions" in data and not isinstance(data["conditions"], dict):
        errors.append("Campo 'conditions' deve ser um objeto JSON.")

    rules = data.get("rules")
    if not isinstance(rules, list) or not rules:
        errors.append("Campo obrigatório 'rules' deve ser uma lista não vazia.")
    else:
        for idx, rule in enumerate(rules):
            if not isinstance(rule, dict):
                errors.append(f"Regra na posicao {idx} deve ser um objeto JSON.")
                continue
            rtype = rule.get("type")
            if rtype not in ALLOWED_RULE_TYPES:
                errors.append(
                    f"Tipo de regra inválido na posicao {idx} ({rtype!r}); permitidos: "
                    f"{', '.join(sorted(ALLOWED_RULE_TYPES))}."
                )
            if "parameters" in rule and not isinstance(rule["parameters"], dict):
                errors.append(f"Campo 'parameters' da regra {idx} deve ser um objeto JSON.")

    return errors


def sanitize_ruleset_payload(ruleset: dict[str, Any]) -> dict[str, Any]:
    """Extrai somente os campos aceitos pela API de rulesets (ignora campos extras)."""
    payload: dict[str, Any] = {}
    for field in RULESET_API_FIELDS:
        if field in ruleset:
            payload[field] = copy.deepcopy(ruleset[field])
    payload.setdefault("target", "branch")
    payload.setdefault("bypass_actors", [])
    return payload


def merge_required_checks(ruleset: dict[str, Any], checks: Sequence[str]) -> dict[str, Any]:
    """Injeta ou atualiza a regra ``required_status_checks`` sem modificar o dict original."""
    result = copy.deepcopy(ruleset)
    cleaned: list[str] = []
    for ctx in checks:
        c = ctx.strip()
        if c and c not in cleaned:
            cleaned.append(c)
    if not cleaned:
        return result

    rules = result.setdefault("rules", [])
    existing_rule: dict[str, Any] | None = None
    for rule in rules:
        if isinstance(rule, dict) and rule.get("type") == "required_status_checks":
            existing_rule = rule
            break

    if existing_rule is None:
        rules.append(
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": False,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [{"context": c} for c in cleaned],
                },
            }
        )
        return result

    params = existing_rule.setdefault("parameters", {})
    params["strict_required_status_checks_policy"] = False
    params.setdefault("do_not_enforce_on_create", False)
    current_items = params.setdefault("required_status_checks", [])
    existing_contexts = {
        item.get("context") for item in current_items if isinstance(item, dict)
    }
    for c in cleaned:
        if c not in existing_contexts:
            current_items.append({"context": c})
            existing_contexts.add(c)
    return result


def build_environment_payload(
    reviewer_id: int,
    *,
    restricted_to_custom_branches: bool = False,
) -> dict[str, Any]:
    """Monta o corpo JSON do ``PUT /repos/{repo}/environments/{name}``."""
    branch_policy: dict[str, bool] | None
    if restricted_to_custom_branches:
        branch_policy = {
            "protected_branches": False,
            "custom_branch_policies": True,
        }
    else:
        branch_policy = None

    return {
        "wait_timer": 0,
        "prevent_self_review": False,
        "reviewers": [{"type": "User", "id": reviewer_id}],
        "deployment_branch_policy": branch_policy,
    }


def _normalize_bypass_actors(actors: Any) -> list[tuple[Any, Any, Any]]:
    if not isinstance(actors, list):
        return []
    normalized = [
        (a.get("actor_type"), a.get("actor_id"), a.get("bypass_mode"))
        for a in actors
        if isinstance(a, dict)
    ]
    return sorted(normalized, key=lambda item: (str(item[0]), str(item[1]), str(item[2])))


def _normalize_conditions(conditions: Any) -> dict[str, list[str]]:
    if not isinstance(conditions, dict):
        return {"include": [], "exclude": []}
    ref_name = conditions.get("ref_name")
    if not isinstance(ref_name, dict):
        return {"include": [], "exclude": []}
    return {
        "include": sorted(str(x) for x in (ref_name.get("include") or [])),
        "exclude": sorted(str(x) for x in (ref_name.get("exclude") or [])),
    }


def _rule_matches(current_rule: dict[str, Any], desired_rule: dict[str, Any]) -> bool:
    if current_rule.get("type") != desired_rule.get("type"):
        return False
    des_params = desired_rule.get("parameters")
    if not des_params:
        return True
    cur_params = current_rule.get("parameters")
    if not isinstance(cur_params, dict):
        return False

    rtype = desired_rule.get("type")
    if rtype == "required_status_checks":
        if cur_params.get("strict_required_status_checks_policy") != des_params.get(
            "strict_required_status_checks_policy"
        ):
            return False
        if "do_not_enforce_on_create" in des_params and cur_params.get(
            "do_not_enforce_on_create", False
        ) != des_params.get("do_not_enforce_on_create"):
            return False
        cur_checks = cur_params.get("required_status_checks") or []
        des_checks = des_params.get("required_status_checks") or []
        cur_ctx = sorted(
            str(item.get("context", "")) for item in cur_checks if isinstance(item, dict)
        )
        des_ctx = sorted(
            str(item.get("context", "")) for item in des_checks if isinstance(item, dict)
        )
        return cur_ctx == des_ctx

    for key, des_val in des_params.items():
        cur_val = cur_params.get(key)
        if key == "allowed_merge_methods" and isinstance(des_val, list):
            if not isinstance(cur_val, list) or sorted(cur_val) != sorted(des_val):
                return False
        elif cur_val != des_val:
            return False
    return True


def ruleset_matches(current: dict[str, Any], desired: dict[str, Any]) -> bool:
    """Compara ruleset retornado pela API com o desejado, ignorando campos extras do servidor."""
    if current.get("enforcement") != desired.get("enforcement"):
        return False

    if _normalize_bypass_actors(current.get("bypass_actors")) != _normalize_bypass_actors(
        desired.get("bypass_actors")
    ):
        return False

    if _normalize_conditions(current.get("conditions")) != _normalize_conditions(
        desired.get("conditions")
    ):
        return False

    cur_rules = [r for r in (current.get("rules") or []) if isinstance(r, dict)]
    des_rules = [r for r in (desired.get("rules") or []) if isinstance(r, dict)]
    if len(cur_rules) != len(des_rules):
        return False

    used: set[int] = set()
    for des_rule in des_rules:
        matched_idx: int | None = None
        for idx, cur_rule in enumerate(cur_rules):
            if idx not in used and _rule_matches(cur_rule, des_rule):
                matched_idx = idx
                break
        if matched_idx is None:
            return False
        used.add(matched_idx)
    return True


def _extract_environment_state(current: dict[str, Any]) -> dict[str, Any]:
    """Extrai revisores, prevent_self_review, wait_timer e deployment_branch_policy."""
    if isinstance(current.get("protection_rules"), list):
        wait_timer = 0
        prevent_self_review = False
        reviewers: set[tuple[str | None, Any]] = set()
        for rule in current["protection_rules"]:
            if not isinstance(rule, dict):
                continue
            rtype = rule.get("type")
            if rtype == "wait_timer":
                wait_timer = int(rule.get("wait_timer", 0))
            elif rtype == "required_reviewers":
                prevent_self_review = bool(rule.get("prevent_self_review", False))
                for rev in rule.get("reviewers") or []:
                    if not isinstance(rev, dict):
                        continue
                    inner = rev.get("reviewer")
                    rid = inner.get("id") if isinstance(inner, dict) else rev.get("id")
                    reviewers.add((rev.get("type"), rid))
    else:
        wait_timer = int(current.get("wait_timer", 0))
        prevent_self_review = bool(current.get("prevent_self_review", False))
        reviewers = {
            (rev.get("type"), rev.get("id"))
            for rev in (current.get("reviewers") or [])
            if isinstance(rev, dict)
        }

    return {
        "wait_timer": wait_timer,
        "prevent_self_review": prevent_self_review,
        "reviewers": reviewers,
        "deployment_branch_policy": current.get("deployment_branch_policy"),
    }


def environment_matches(current: dict[str, Any], desired: dict[str, Any]) -> bool:
    """Verifica se um environment existente já está conforme o payload desejado."""
    state = _extract_environment_state(current)
    desired_reviewers = {
        (rev.get("type"), rev.get("id"))
        for rev in (desired.get("reviewers") or [])
        if isinstance(rev, dict)
    }

    if state["wait_timer"] != int(desired.get("wait_timer", 0)):
        return False
    if state["prevent_self_review"] != bool(desired.get("prevent_self_review", False)):
        return False
    if state["reviewers"] != desired_reviewers:
        return False

    cur_dbp = state["deployment_branch_policy"]
    des_dbp = desired.get("deployment_branch_policy")
    if des_dbp is None:
        return cur_dbp is None
    if not isinstance(cur_dbp, dict):
        return False
    return (
        bool(cur_dbp.get("protected_branches")) == bool(des_dbp.get("protected_branches"))
        and bool(cur_dbp.get("custom_branch_policies"))
        == bool(des_dbp.get("custom_branch_policies"))
    )


def plan_ruleset(
    repo: str,
    desired: dict[str, Any],
    existing: dict[str, Any] | None,
) -> ActionPlan:
    """Decide se o ruleset precisa ser criado, atualizado ou mantido."""
    name = desired["name"]
    if existing is None:
        return ActionPlan(
            action="create",
            resource=f"ruleset '{name}'",
            method="POST",
            endpoint=f"/repos/{repo}/rulesets",
            payload=desired,
            reason="ruleset ainda não existe",
        )
    if ruleset_matches(existing, desired):
        return ActionPlan(
            action="noop",
            resource=f"ruleset '{name}'",
            method=None,
            endpoint=f"/repos/{repo}/rulesets/{existing['id']}",
            payload=None,
            reason="já está conforme",
        )
    return ActionPlan(
        action="update",
        resource=f"ruleset '{name}' (id={existing['id']})",
        method="PUT",
        endpoint=f"/repos/{repo}/rulesets/{existing['id']}",
        payload=desired,
        reason="configuração atual difere do arquivo desejado",
    )


def plan_environment(
    repo: str,
    env_name: str,
    desired: dict[str, Any],
    existing: dict[str, Any] | None,
) -> ActionPlan:
    """Decide se um environment precisa ser criado, atualizado ou mantido."""
    endpoint = f"/repos/{repo}/environments/{env_name}"
    if existing is None:
        return ActionPlan(
            action="create",
            resource=f"environment '{env_name}'",
            method="PUT",
            endpoint=endpoint,
            payload=desired,
            reason="environment ainda não existe",
        )
    if environment_matches(existing, desired):
        return ActionPlan(
            action="noop",
            resource=f"environment '{env_name}'",
            method=None,
            endpoint=endpoint,
            payload=None,
            reason="já está conforme",
        )
    return ActionPlan(
        action="update",
        resource=f"environment '{env_name}'",
        method="PUT",
        endpoint=endpoint,
        payload=desired,
        reason="revisores, prevent_self_review ou política de branch diferem",
    )


def plan_branch_policy(
    repo: str,
    env_name: str,
    branch_name: str,
    existing_policies: Sequence[dict[str, Any]] | None,
) -> ActionPlan:
    """Decide se a deployment branch policy para ``branch_name`` precisa ser criada."""
    endpoint = f"/repos/{repo}/environments/{env_name}/deployment-branch-policies"
    policies = existing_policies or []
    has_policy = any(
        isinstance(p, dict)
        and p.get("name") == branch_name
        and p.get("type", "branch") == "branch"
        for p in policies
    )
    if has_policy:
        return ActionPlan(
            action="noop",
            resource=f"branch policy '{branch_name}' em '{env_name}'",
            method=None,
            endpoint=endpoint,
            payload=None,
            reason="já está conforme",
        )
    return ActionPlan(
        action="create",
        resource=f"branch policy '{branch_name}' em '{env_name}'",
        method="POST",
        endpoint=endpoint,
        payload={"name": branch_name, "type": "branch"},
        reason=f"política para a branch '{branch_name}' não encontrada",
    )


# --------------------------------------------------------------------------------------
# Camada de integração com gh CLI
# --------------------------------------------------------------------------------------


def _format_gh_error(res: CommandResult) -> str:
    msg = (res.stderr or res.stdout or "").strip()
    return msg or f"código de saída {res.returncode}"


def _is_not_found(res: CommandResult) -> bool:
    combined = f"{res.stderr}\n{res.stdout}".lower()
    return "404" in combined or "not found" in combined


def _gh_api_get(runner: Runner, endpoint: str) -> tuple[CommandResult, Any]:
    args = ["gh", "api", *API_HEADERS, endpoint]
    res = runner.run(args)
    if res.returncode != 0:
        return res, None
    try:
        return res, json.loads(res.stdout) if res.stdout.strip() else None
    except ValueError as exc:
        return CommandResult(1, res.stdout, f"Resposta JSON inválida de {endpoint}: {exc}"), None


def _gh_api_write(
    runner: Runner,
    method: str,
    endpoint: str,
    payload: dict[str, Any],
) -> CommandResult:
    args = ["gh", "api", "--method", method, *API_HEADERS, endpoint, "--input", "-"]
    body = json.dumps(payload, ensure_ascii=False)
    return runner.run(args, input_text=body)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Configura ruleset e environments da fábrica no GitHub via gh api. "
            "Sem --apply, opera em modo dry-run (somente leitura)."
        )
    )
    parser.add_argument(
        "--repo",
        default=None,
        help="Repositório no formato OWNER/REPO (padrão: repositório atual via gh repo view).",
    )
    parser.add_argument(
        "--reviewer",
        default="KleberSouza",
        help="Login GitHub do revisor obrigatório nos environments (padrão: KleberSouza).",
    )
    parser.add_argument(
        "--ruleset-file",
        default=".github/rulesets/main-protection.json",
        help="Caminho do arquivo JSON do ruleset (padrão: .github/rulesets/main-protection.json).",
    )
    parser.add_argument(
        "--require-check",
        action="append",
        default=[],
        metavar="CONTEXT",
        help=(
            "Adiciona um status check obrigatório extra ao ruleset "
            f"(pode ser repetido; padrão sempre incluído: {', '.join(DEFAULT_REQUIRED_CHECKS)}; "
            "em apps consumidores com policy-gate em enforce: true, passe "
            "'--require-check \"policy-gate / gate\"')."
        ),
    )
    parser.add_argument(
        "--skip-ruleset",
        action="store_true",
        help="Pula a configuração do ruleset.",
    )
    parser.add_argument(
        "--skip-environments",
        action="store_true",
        help="Pula a configuração dos environments.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa somente leituras e exibe o plano (comportamento padrão sem --apply).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Aplica efetivamente as mudanças planejadas no GitHub.",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def _execute_plan(
    runner: Runner,
    plan: ActionPlan,
    *,
    apply: bool,
    counters: dict[str, int],
) -> bool:
    if plan.action == "noop":
        print(f"[OK já conforme] {plan.resource} ({plan.reason})")
        counters["noop"] += 1
        return True

    verb = "Criar" if plan.action == "create" else "Atualizar"
    print(f"[PLANO] {verb} {plan.resource} via {plan.method} {plan.endpoint} ({plan.reason})")
    if not apply:
        counters["planned"] += 1
        return True

    assert plan.method is not None and plan.payload is not None
    res = _gh_api_write(runner, plan.method, plan.endpoint, plan.payload)
    if res.returncode != 0:
        print(
            f"[ERRO] Falha ao aplicar {plan.resource}: {_format_gh_error(res)}",
            file=sys.stderr,
        )
        return False

    print(f"[APLICADO] {plan.resource} via {plan.method} {plan.endpoint}")
    counters["applied"] += 1
    return True


def main(argv: Sequence[str] | None = None, runner: Runner | None = None) -> int:
    args = parse_args(argv)
    if args.dry_run and args.apply:
        print(
            "[ERRO] Não é permitido combinar --dry-run e --apply na mesma execução.",
            file=sys.stderr,
        )
        return 2

    apply_mode = bool(args.apply)
    exec_runner = runner or SubprocessRunner()

    # 1. Pré-checagem: gh instalado e autenticado
    if not exec_runner.is_available("gh"):
        print("[ERRO] Pré-checagem falhou: 'gh' (GitHub CLI) não encontrado no PATH.", file=sys.stderr)
        return 2

    print("[LEITURA] Verificando autenticação no GitHub CLI (gh auth status)...")
    auth_res = exec_runner.run(["gh", "auth", "status"])
    if auth_res.returncode != 0:
        print(
            f"[ERRO] Pré-checagem falhou: 'gh' não autenticado: {_format_gh_error(auth_res)}",
            file=sys.stderr,
        )
        return 2

    # 2. Pré-checagem: validar JSON do ruleset localmente (antes de tocar na rede se possível)
    desired_ruleset: dict[str, Any] | None = None
    if not args.skip_ruleset:
        ruleset_path = Path(args.ruleset_file)
        print(f"[LEITURA] Lendo e validando ruleset local: {ruleset_path}")
        if not ruleset_path.is_file():
            print(
                f"[ERRO] Pré-checagem falhou: arquivo de ruleset não encontrado: {ruleset_path}",
                file=sys.stderr,
            )
            return 2
        try:
            raw_ruleset = json.loads(ruleset_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(
                f"[ERRO] Pré-checagem falhou: JSON inválido em {ruleset_path}: {exc}",
                file=sys.stderr,
            )
            return 2

        validation_errors = validate_ruleset(raw_ruleset)
        if validation_errors:
            for err in validation_errors:
                print(f"[ERRO] Ruleset inválido: {err}", file=sys.stderr)
            return 2

        desired_ruleset = sanitize_ruleset_payload(raw_ruleset)
        effective_checks = [*DEFAULT_REQUIRED_CHECKS, *args.require_check]
        desired_ruleset = merge_required_checks(desired_ruleset, effective_checks)

    # 3. Pré-checagem: descobrir e validar repositório
    repo = args.repo
    if not repo:
        print("[LEITURA] Descobrindo repositório atual via gh repo view...")
        repo_view = exec_runner.run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"])
        if repo_view.returncode != 0 or not repo_view.stdout.strip():
            print(
                f"[ERRO] Pré-checagem falhou: não foi possível detectar o repositório: {_format_gh_error(repo_view)}",
                file=sys.stderr,
            )
            return 2
        repo = repo_view.stdout.strip()

    print(f"[LEITURA] Consultando metadados do repositório {repo}...")
    repo_res, repo_data = _gh_api_get(exec_runner, f"/repos/{repo}")
    if repo_res.returncode != 0 or not isinstance(repo_data, dict):
        print(
            f"[ERRO] Pré-checagem falhou: repositório '{repo}' inacessivel: {_format_gh_error(repo_res)}",
            file=sys.stderr,
        )
        return 2

    is_private = bool(repo_data.get("private")) or (
        repo_data.get("visibility") is not None and repo_data.get("visibility") != "public"
    )
    if is_private:
        print(
            "[AVISO] Repositório privado detectado: nos planos GitHub Free, Pro e Team, "
            "required reviewers de environments funcionam apenas em repositórios públicos."
        )

    counters = {"planned": 0, "applied": 0, "noop": 0}

    # 4. Ruleset
    if not args.skip_ruleset and desired_ruleset is not None:
        print(f"[LEITURA] Listando rulesets existentes em {repo}...")
        rs_res, rs_list = _gh_api_get(exec_runner, f"/repos/{repo}/rulesets")
        if rs_res.returncode != 0 or not isinstance(rs_list, list):
            print(
                f"[ERRO] Falha ao listar rulesets: {_format_gh_error(rs_res)}",
                file=sys.stderr,
            )
            return 1

        existing_rs: dict[str, Any] | None = None
        for item in rs_list:
            if isinstance(item, dict) and item.get("name") == desired_ruleset["name"]:
                existing_rs = item
                break

        if existing_rs is not None and "rules" not in existing_rs and "id" in existing_rs:
            rs_id = existing_rs["id"]
            print(f"[LEITURA] Consultando detalhes do ruleset '{desired_ruleset['name']}' (id={rs_id})...")
            detail_res, detail_data = _gh_api_get(exec_runner, f"/repos/{repo}/rulesets/{rs_id}")
            if detail_res.returncode != 0 or not isinstance(detail_data, dict):
                print(
                    f"[ERRO] Falha ao ler detalhes do ruleset {rs_id}: {_format_gh_error(detail_res)}",
                    file=sys.stderr,
                )
                return 1
            existing_rs = detail_data

        rs_plan = plan_ruleset(repo, desired_ruleset, existing_rs)
        if not _execute_plan(exec_runner, rs_plan, apply=apply_mode, counters=counters):
            return 1

    # 5. Environments
    if not args.skip_environments:
        print(f"[LEITURA] Consultando ID do revisor '{args.reviewer}'...")
        user_res, user_data = _gh_api_get(exec_runner, f"/users/{args.reviewer}")
        if user_res.returncode != 0 or not isinstance(user_data, dict) or "id" not in user_data:
            print(
                f"[ERRO] Pré-checagem falhou: usuário '{args.reviewer}' não encontrado: "
                f"{_format_gh_error(user_res)}",
                file=sys.stderr,
            )
            return 2
        reviewer_id = int(user_data["id"])

        env_specs = (
            ("factory-approval", False),
            ("production-sim", True),
        )
        for env_name, restricted in env_specs:
            print(f"[LEITURA] Consultando environment '{env_name}' em {repo}...")
            env_res, env_data = _gh_api_get(exec_runner, f"/repos/{repo}/environments/{env_name}")
            existing_env: dict[str, Any] | None
            if env_res.returncode != 0:
                if _is_not_found(env_res):
                    existing_env = None
                else:
                    print(
                        f"[ERRO] Falha ao consultar environment '{env_name}': {_format_gh_error(env_res)}",
                        file=sys.stderr,
                    )
                    return 1
            else:
                existing_env = env_data if isinstance(env_data, dict) else None

            desired_env = build_environment_payload(
                reviewer_id,
                restricted_to_custom_branches=restricted,
            )
            env_plan = plan_environment(repo, env_name, desired_env, existing_env)
            if not _execute_plan(exec_runner, env_plan, apply=apply_mode, counters=counters):
                return 1

            if restricted:
                existing_policies: list[dict[str, Any]] | None = None
                if existing_env is not None or apply_mode:
                    print(
                        f"[LEITURA] Consultando deployment branch policies de '{env_name}'..."
                    )
                    pol_res, pol_data = _gh_api_get(
                        exec_runner,
                        f"/repos/{repo}/environments/{env_name}/deployment-branch-policies",
                    )
                    if pol_res.returncode != 0:
                        if _is_not_found(pol_res):
                            existing_policies = []
                        else:
                            print(
                                f"[ERRO] Falha ao listar branch policies de '{env_name}': "
                                f"{_format_gh_error(pol_res)}",
                                file=sys.stderr,
                            )
                            return 1
                    elif isinstance(pol_data, dict):
                        raw_pols = pol_data.get("branch_policies")
                        existing_policies = raw_pols if isinstance(raw_pols, list) else []
                    elif isinstance(pol_data, list):
                        existing_policies = pol_data

                bp_plan = plan_branch_policy(repo, env_name, "main", existing_policies)
                if not _execute_plan(exec_runner, bp_plan, apply=apply_mode, counters=counters):
                    return 1

    mode_label = "APPLY" if apply_mode else "DRY-RUN"
    print(
        f"Resumo ({mode_label}) para {repo}: "
        f"{counters['applied']} aplicado(s), "
        f"{counters['planned']} planejado(s), "
        f"{counters['noop']} já conforme(s)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
