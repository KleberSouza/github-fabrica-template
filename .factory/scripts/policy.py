#!/usr/bin/env python3
"""Avaliador da política de autonomia da fábrica (policy-as-code).

Lê ``.factory/autonomy-policy.yml`` (sempre da branch base do PR no CI), classifica os
arquivos alterados por *risk tier*, interpreta metadados do corpo do PR, detecta a etapa
(``stage``), aplica a via rápida (*fast lane*), a regra de retentativas (``max_retries``) e
os *hard gates* (``deploy`` e ``critical``), produzindo uma decisão determinística:

- ``auto``: pode seguir sem aprovação humana no environment.
- ``human``: precisa de aprovação humana no environment (ex.: ``factory-approval``).
- ``blocked``: CI falhando abaixo do limite de ``max_retries``; o agente deve corrigir e
  tentar de novo antes de chamar um humano.

Fail-closed: política ausente ou inválida resulta sempre em decisão ``human`` (nunca
``auto``), com saída 0 e motivo explícito.

Códigos de saída:
- 0: decisão produzida com sucesso (inclusive ``human``, ``blocked`` ou política inválida).
- 2: erro de uso da CLI (argumentos inválidos ou arquivo de entrada obrigatório ausente).
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Sequence

import yaml

TIERS: tuple[str, ...] = ("low", "medium", "high", "critical")
TIER_ORDER: dict[str, int] = {tier: idx for idx, tier in enumerate(TIERS)}
STAGES: tuple[str, ...] = (
    "spec_approval",
    "plan_approval",
    "implement",
    "merge_review",
    "deploy",
)
ALLOWED_STAGE_DECISIONS: frozenset[str] = frozenset({"auto", "human"})
ALLOWED_LANES: frozenset[str] = frozenset({"fast", "normal"})
FAILURE_CONCLUSIONS: frozenset[str] = frozenset({"failure", "timed_out"})
IGNORED_CONCLUSIONS: frozenset[str] = frozenset({"", "cancelled", "skipped"})
SPEC_PLACEHOLDERS: frozenset[str] = frozenset(
    {"", "-", "--", "n/a", "na", "none", "nenhum", "nenhuma", "todo", "tbd"}
)

_HTML_COMMENT_RX = re.compile(r"<!--.*?-->", re.DOTALL)
_ISSUE_FIELD_RX = re.compile(
    r"^[ \t]*(?:[-*][ \t]*)?(?:\*\*|__)?Issue(?:\*\*|__)?[ \t]*:[ \t]*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_ISSUE_KEYWORD_RX = re.compile(
    r"\b(?:closes?|closed|fix(?:es|ed)?|resolves?|resolved)\b[ \t]*:?[ \t]*#(\d+)\b",
    re.IGNORECASE,
)
_SPEC_FIELD_RX = re.compile(
    r"^[ \t]*(?:[-*][ \t]*)?(?:\*\*|__)?Spec(?:\*\*|__)?[ \t]*:[ \t]*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_RISK_TIER_FIELD_RX = re.compile(
    r"^[ \t]*(?:[-*][ \t]*)?(?:\*\*|__)?Risk[ \t]+Tier(?:\*\*|__)?[ \t]*:[ \t]*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_LANE_FIELD_RX = re.compile(
    r"^[ \t]*(?:[-*][ \t]*)?(?:\*\*|__)?Lane(?:\*\*|__)?[ \t]*:[ \t]*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_MD_LINK_RX = re.compile(r"^\[[^\]]+\]\(([^)]+)\)$")


class PolicyError(ValueError):
    """Erro levantado quando o arquivo YAML da política está malformado ou inválido."""


@dataclass(frozen=True)
class PRMetadata:
    """Metadados extraídos do corpo do Pull Request."""

    issue: int | None = None
    spec: str | None = None
    risk_tier: str | None = None
    lane: str | None = None


@dataclass(frozen=True)
class FileClassification:
    """Classificação de risco de um único arquivo alterado."""

    path: str
    tier: str
    matched_patterns: tuple[str, ...] = ()
    used_default: bool = False


@dataclass(frozen=True)
class Decision:
    """Resultado final da avaliação da política de autonomia."""

    decision: str  # "auto" | "human" | "blocked"
    tier: str  # "low" | "medium" | "high" | "critical"
    lane: str  # "fast" | "normal"
    stage: str  # uma das etapas em STAGES
    reasons: list[str]
    escalated: bool
    files: list[FileClassification] = field(default_factory=list)


# --------------------------------------------------------------------------------------
# Carregamento e validação da política
# --------------------------------------------------------------------------------------


def validate_policy(policy: Any) -> list[str]:
    """Valida a estrutura da política. Retorna lista de erros em pt-BR (vazia se válida)."""
    errors: list[str] = []
    if not isinstance(policy, dict):
        return ["A política deve ser um objeto YAML (mapeamento chave/valor)."]

    version = policy.get("version")
    if isinstance(version, bool) or version != 1:
        errors.append(f"Campo 'version' inválido ({version!r}): esperado version == 1.")

    if "default_tier" in policy:
        default_tier = policy["default_tier"]
        if not isinstance(default_tier, str) or default_tier not in TIER_ORDER:
            errors.append(
                f"Campo 'default_tier' inválido ({default_tier!r}): "
                f"tier desconhecido (esperado um de: {', '.join(TIERS)})."
            )

    if "risk_tiers" in policy:
        risk_tiers = policy["risk_tiers"]
        if not isinstance(risk_tiers, dict):
            errors.append("Campo 'risk_tiers' deve ser um mapeamento.")
        else:
            for tier_name in risk_tiers:
                if tier_name not in TIER_ORDER:
                    errors.append(
                        f"Tier desconhecido em 'risk_tiers': {tier_name!r} "
                        f"(esperado um de: {', '.join(TIERS)})."
                    )

    path_rules = policy.get("path_rules")
    if not isinstance(path_rules, list):
        errors.append("Campo obrigatório 'path_rules' ausente ou não é uma lista.")
    else:
        for idx, rule in enumerate(path_rules):
            if not isinstance(rule, dict):
                errors.append(f"Regra em 'path_rules[{idx}]' deve ser um objeto.")
                continue
            tier = rule.get("tier")
            if not isinstance(tier, str) or tier not in TIER_ORDER:
                errors.append(
                    f"Tier desconhecido em 'path_rules[{idx}]': {tier!r} "
                    f"(esperado um de: {', '.join(TIERS)})."
                )
            patterns = rule.get("paths")
            if (
                not isinstance(patterns, list)
                or not patterns
                or not all(isinstance(p, str) and p.strip() for p in patterns)
            ):
                errors.append(
                    f"Campo 'paths' em 'path_rules[{idx}]' deve ser uma lista não vazia de padrões."
                )

    stages = policy.get("stages")
    if not isinstance(stages, dict) or not stages:
        errors.append("Campo obrigatório 'stages' ausente ou inválido.")
    else:
        for stage_name in STAGES:
            if stage_name not in stages:
                errors.append(f"Etapa obrigatória ausente em 'stages': '{stage_name}'.")
                continue
            stage_map = stages[stage_name]
            if not isinstance(stage_map, dict):
                errors.append(f"Etapa 'stages.{stage_name}' deve ser um mapeamento tier -> decisão.")
                continue
            for tier_name in TIERS:
                if tier_name not in stage_map:
                    errors.append(
                        f"Etapa 'stages.{stage_name}' está sem o tier obrigatório '{tier_name}'."
                    )
            for tier_name, dec_val in stage_map.items():
                if tier_name not in TIER_ORDER:
                    errors.append(
                        f"Tier desconhecido '{tier_name}' em 'stages.{stage_name}'."
                    )
                    continue
                if not isinstance(dec_val, str) or dec_val not in ALLOWED_STAGE_DECISIONS:
                    errors.append(
                        f"Valor inválido em 'stages.{stage_name}.{tier_name}' ({dec_val!r}): "
                        "esperado 'auto' ou 'human'."
                    )
        for stage_name in stages:
            if stage_name not in STAGES:
                errors.append(
                    f"Etapa desconhecida em 'stages': {stage_name!r} "
                    f"(esperado uma de: {', '.join(STAGES)})."
                )

    if "quality" in policy:
        quality = policy["quality"]
        if not isinstance(quality, dict):
            errors.append("Campo 'quality' deve ser um mapeamento.")
        elif "max_retries" in quality:
            mr = quality["max_retries"]
            if isinstance(mr, bool) or not isinstance(mr, int) or mr < 1:
                errors.append(
                    f"Campo 'quality.max_retries' inválido ({mr!r}): esperado inteiro >= 1."
                )

    if "fast_lane" in policy:
        fast_lane = policy["fast_lane"]
        if not isinstance(fast_lane, dict):
            errors.append("Campo 'fast_lane' deve ser um mapeamento.")
        else:
            when = fast_lane.get("when")
            if when is not None and (not isinstance(when, str) or when not in TIER_ORDER):
                errors.append(
                    f"Tier desconhecido em 'fast_lane.when': {when!r} "
                    f"(esperado um de: {', '.join(TIERS)})."
                )
            req = fast_lane.get("require")
            if req is not None and (
                not isinstance(req, list) or not all(isinstance(r, str) for r in req)
            ):
                errors.append("Campo 'fast_lane.require' deve ser uma lista de strings.")

    return errors


def load_policy(text: str) -> dict[str, Any]:
    """Faz parse de YAML e valida a política. Levanta ``PolicyError`` se inválida."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PolicyError(f"YAML malformado na política: {exc}") from exc

    errors = validate_policy(data)
    if errors:
        raise PolicyError("Política inválida: " + "; ".join(errors))
    assert isinstance(data, dict)
    return data


# --------------------------------------------------------------------------------------
# Normalização e glob de caminhos
# --------------------------------------------------------------------------------------


def normalize_path(path: str) -> str:
    """Normaliza caminho relativo com separadores ``/``, removendo ``./`` e barras extras."""
    cleaned = path.replace("\\", "/").strip()
    if not cleaned:
        return ""
    norm = posixpath.normpath(cleaned)
    while norm.startswith("./"):
        norm = norm[2:]
    norm = norm.lstrip("/")
    return "" if norm == "." else norm


def _segment_to_regex(segment: str) -> str:
    """Converte um único segmento de glob (sem ``/``) em expressão regular."""
    out: list[str] = []
    for ch in segment:
        if ch == "*":
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(ch))
    return "".join(out)


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Compila padrão glob com ``**`` (zero ou mais diretórios) e ``*`` (não cruza ``/``)."""
    raw_parts = [p for p in pattern.split("/") if p]
    parts: list[str] = []
    for part in raw_parts:
        # Colapsa múltiplos '**' consecutivos em um único '**'
        if part == "**" and parts and parts[-1] == "**":
            continue
        parts.append(part)

    regex_parts: list[str] = ["^"]
    n = len(parts)
    for idx, seg in enumerate(parts):
        if seg == "**":
            if idx == n - 1:
                regex_parts.append(".+" if idx == 0 else "/.+")
            else:
                if idx > 0:
                    regex_parts.append("/")
                regex_parts.append("(?:[^/]+/)*")
        else:
            if idx > 0 and parts[idx - 1] != "**":
                regex_parts.append("/")
            regex_parts.append(_segment_to_regex(seg))
    regex_parts.append("$")
    return re.compile("".join(regex_parts))


def match_path(path: str, pattern: str) -> bool:
    """Retorna True se ``path`` casa com ``pattern`` (``**`` = 0+ pastas; ``*`` não cruza ``/``)."""
    norm_path = normalize_path(path)
    norm_pattern = normalize_path(pattern)
    if not norm_path or not norm_pattern:
        return False
    return _glob_to_regex(norm_pattern).match(norm_path) is not None


# --------------------------------------------------------------------------------------
# Classificação de arquivos, parsing do corpo do PR e detecção de etapa
# --------------------------------------------------------------------------------------


def classify_paths(
    paths: Sequence[str],
    policy: dict[str, Any],
) -> tuple[str, list[FileClassification]]:
    """Classifica cada arquivo pelo tier mais alto que casa e devolve o tier máximo do PR."""
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in paths:
        norm = normalize_path(raw)
        if norm and norm not in seen:
            seen.add(norm)
            normalized.append(norm)

    if not normalized:
        return "low", []

    default_tier = str(policy.get("default_tier", "medium"))
    rules = policy.get("path_rules") or []

    details: list[FileClassification] = []
    highest_tier = "low"

    for file_path in normalized:
        matched_tier: str | None = None
        matched_patterns: list[str] = []

        for rule in rules:
            rule_tier = str(rule["tier"])
            for pat in rule["paths"]:
                if match_path(file_path, pat):
                    matched_patterns.append(pat)
                    if matched_tier is None or TIER_ORDER[rule_tier] > TIER_ORDER[matched_tier]:
                        matched_tier = rule_tier

        if matched_tier is None:
            file_tier = default_tier
            used_default = True
        else:
            file_tier = matched_tier
            used_default = False

        details.append(
            FileClassification(
                path=file_path,
                tier=file_tier,
                matched_patterns=tuple(matched_patterns),
                used_default=used_default,
            )
        )
        if TIER_ORDER[file_tier] > TIER_ORDER[highest_tier]:
            highest_tier = file_tier

    return highest_tier, details


def _clean_field_value(raw: str) -> str:
    """Limpa espaços, backticks e formatação leve de um valor extraído do corpo do PR."""
    val = raw.strip()
    if len(val) >= 2 and val[0] == "`" and val[-1] == "`":
        val = val[1:-1].strip()
    return val


def parse_pr_body(body: str) -> PRMetadata:
    """Extrai Issue, Spec, Risk Tier e Lane do corpo do PR, ignorando comentários e placeholders."""
    if not body:
        return PRMetadata()

    cleaned_body = _HTML_COMMENT_RX.sub("", body)

    # 1. Issue: primeiro tenta o campo "**Issue**: #N"; fallback para Closes/Fixes/Resolves #N
    issue: int | None = None
    for match in _ISSUE_FIELD_RX.finditer(cleaned_body):
        val = _clean_field_value(match.group(1))
        num_match = re.search(r"#(\d+)\b", val) or re.search(r"/issues/(\d+)\b", val)
        if not num_match and re.fullmatch(r"\d+", val):
            num_match = re.fullmatch(r"(\d+)", val)
        if num_match:
            parsed_num = int(num_match.group(1))
            if parsed_num > 0:
                issue = parsed_num
                break

    if issue is None:
        kw_match = _ISSUE_KEYWORD_RX.search(cleaned_body)
        if kw_match:
            parsed_num = int(kw_match.group(1))
            if parsed_num > 0:
                issue = parsed_num

    # 2. Spec: caminho ou referência preenchida
    spec: str | None = None
    for match in _SPEC_FIELD_RX.finditer(cleaned_body):
        raw_val = _clean_field_value(match.group(1))
        md_link = _MD_LINK_RX.match(raw_val)
        if md_link:
            raw_val = md_link.group(1).strip()
        lowered = raw_val.lower()
        if (
            not raw_val
            or lowered in SPEC_PLACEHOLDERS
            or raw_val.startswith("<")
            or "caminho para" in lowered
        ):
            continue
        spec = raw_val
        break

    # 3. Risk Tier: ignora placeholders com '|'; se houver mais de um valor válido, usa o maior
    risk_tier: str | None = None
    for match in _RISK_TIER_FIELD_RX.finditer(cleaned_body):
        val = _clean_field_value(match.group(1))
        if not val or "|" in val:
            continue
        token = re.split(r"[\s(\[,;]+", val, maxsplit=1)[0].strip("`*_- ").lower()
        if token in TIER_ORDER:
            if risk_tier is None or TIER_ORDER[token] > TIER_ORDER[risk_tier]:
                risk_tier = token

    # 4. Lane: fast ou normal (ignora placeholders com '|')
    lane: str | None = None
    for match in _LANE_FIELD_RX.finditer(cleaned_body):
        val = _clean_field_value(match.group(1))
        if not val or "|" in val:
            continue
        token = re.split(r"[\s(\[,;]+", val, maxsplit=1)[0].strip("`*_- ").lower()
        if token in ALLOWED_LANES:
            lane = token
            break

    return PRMetadata(issue=issue, spec=spec, risk_tier=risk_tier, lane=lane)


def detect_stage(paths: Sequence[str], explicit: str | None = None) -> str:
    """Detecta a etapa da fábrica pelos caminhos alterados ou usa a etapa explícita."""
    if explicit is not None and explicit.strip():
        stage = explicit.strip().lower()
        if stage not in STAGES:
            raise ValueError(
                f"Etapa desconhecida ({explicit!r}): esperado uma de {', '.join(STAGES)}."
            )
        return stage

    norm_paths = [normalize_path(p) for p in paths]
    norm_paths = [p for p in norm_paths if p]
    if norm_paths and all(match_path(p, "specs/**") for p in norm_paths):
        if any(posixpath.basename(p) in {"plan.md", "tasks.md"} for p in norm_paths):
            return "plan_approval"
        return "spec_approval"
    return "merge_review"


def count_consecutive_failures(conclusions: Sequence[str | None]) -> int:
    """Conta falhas seguidas (do mais recente ao mais antigo) até o primeiro ``success``.

    Conta ``failure`` e ``timed_out``; ignora ``cancelled``, ``skipped`` e valores vazios.
    """
    count = 0
    for raw in conclusions:
        val = (raw or "").strip().lower()
        if val in IGNORED_CONCLUSIONS:
            continue
        if val == "success":
            break
        if val in FAILURE_CONCLUSIONS:
            count += 1
    return count


# --------------------------------------------------------------------------------------
# Motor principal de avaliação
# --------------------------------------------------------------------------------------


def evaluate(
    policy: dict[str, Any] | None,
    paths: Sequence[str],
    pr_body: str = "",
    stage: str | None = None,
    consecutive_failures: int = 0,
    ci_result: str = "success",
) -> Decision:
    """Avalia a política de autonomia e retorna uma ``Decision`` determinística."""
    effective_stage = detect_stage(paths, explicit=stage)

    # Fail-closed: política ausente ou inválida nunca resulta em 'auto'
    if policy is None:
        return Decision(
            decision="human",
            tier="critical",
            lane="normal",
            stage=effective_stage,
            reasons=[
                "Política de autonomia ausente na branch base (fail-closed): "
                "aprovação humana obrigatória."
            ],
            escalated=True,
            files=[],
        )

    validation_errors = validate_policy(policy)
    if validation_errors:
        return Decision(
            decision="human",
            tier="critical",
            lane="normal",
            stage=effective_stage,
            reasons=[
                "Política de autonomia inválida (fail-closed): " + "; ".join(validation_errors)
            ],
            escalated=True,
            files=[],
        )

    path_tier, file_details = classify_paths(paths, policy)
    meta = parse_pr_body(pr_body)
    reasons: list[str] = []
    escalated = False

    # (a) Tier efetivo = max(tier pelos caminhos, Risk Tier declarado no PR)
    effective_tier = path_tier
    if meta.risk_tier is not None:
        if TIER_ORDER[meta.risk_tier] > TIER_ORDER[path_tier]:
            effective_tier = meta.risk_tier
            reasons.append(
                f"Risk tier elevado de '{path_tier}' (caminhos) para '{meta.risk_tier}' "
                "conforme declarado no corpo do PR."
            )
        elif TIER_ORDER[meta.risk_tier] < TIER_ORDER[path_tier]:
            reasons.append(
                f"Risk tier '{meta.risk_tier}' declarado no PR foi ignorado porque é menor que "
                f"o tier pelos caminhos ('{path_tier}'); a declaração só sobe o risco, nunca abaixa."
            )
        else:
            reasons.append(
                f"Risk tier '{effective_tier}' confirmado pelos caminhos e pela declaração do PR."
            )
    elif file_details:
        reasons.append(f"Risk tier '{effective_tier}' determinado pelos caminhos alterados.")
    else:
        reasons.append(f"Nenhum arquivo alterado; risk tier padrão '{effective_tier}'.")

    # (b) Decisão base da matriz stages[stage][tier]
    base_decision = str(policy["stages"][effective_stage][effective_tier])
    decision = base_decision
    reasons.append(f"Regra da política: stages.{effective_stage}.{effective_tier} = {base_decision}.")

    # (c) Via rápida (fast lane)
    fast_cfg = policy.get("fast_lane") or {}
    fast_when = str(fast_cfg.get("when", "low"))
    fast_require = list(fast_cfg.get("require", ["issue_contract", "short_spec"]))
    lane = "normal"

    if effective_tier == fast_when:
        has_issue = meta.issue is not None
        has_short_spec = bool(meta.spec) or any(
            match_path(fc.path, "specs/*/spec.md") for fc in file_details
        )
        missing: list[str] = []
        if "issue_contract" in fast_require and not has_issue:
            missing.append("contrato da issue (**Issue**: #N ou Closes #N)")
        if "short_spec" in fast_require and not has_short_spec:
            missing.append("spec curta (**Spec**: caminho ou arquivo specs/*/spec.md)")

        if not missing:
            lane = "fast"
            reasons.append(
                "Via rápida (fast lane) qualificada: risco low com contrato da issue "
                "e spec curta presentes."
            )
        else:
            lane = "normal"
            decision = "human"
            reasons.append(
                "Via rápida exige contrato da issue e spec curta "
                f"(ausente: {', '.join(missing)}): decisão elevada para human."
            )
    elif meta.lane == "fast":
        reasons.append(
            f"Lane 'fast' declarada no PR foi ajustada para 'normal': a via rápida é "
            f"permitida apenas para risco '{fast_when}' (risco efetivo: '{effective_tier}')."
        )

    # (e) Hard gates (a política YAML não consegue afrouxar deploy nem critical para auto)
    if effective_stage == "deploy" and decision == "auto":
        decision = "human"
        reasons.append(
            "Hard gate: etapa 'deploy' exige aprovação humana sempre "
            "(a política YAML não consegue afrouxar)."
        )
    if effective_tier == "critical" and decision == "auto":
        decision = "human"
        reasons.append(
            "Hard gate: risk tier 'critical' exige aprovação humana sempre "
            "(a política YAML não consegue afrouxar)."
        )

    # (d) Retentativas e resultado do CI
    max_retries = int((policy.get("quality") or {}).get("max_retries", 2))
    ci_norm = (ci_result or "success").strip().lower()
    if ci_norm != "success":
        if consecutive_failures >= max_retries:
            decision = "human"
            escalated = True
            reasons.append(
                f"{consecutive_failures} falhas seguidas (max_retries={max_retries}): "
                "parar e chamar humano."
            )
        else:
            decision = "blocked"
            reasons.append(
                f"CI não passou (status='{ci_norm}') com {consecutive_failures} falha(s) "
                f"seguida(s) (limite max_retries={max_retries}): gate bloqueado para o agente "
                "corrigir e tentar de novo sem chamar humano."
            )

    return Decision(
        decision=decision,
        tier=effective_tier,
        lane=lane,
        stage=effective_stage,
        reasons=reasons,
        escalated=escalated,
        files=file_details,
    )


# --------------------------------------------------------------------------------------
# Formatação de saída (Markdown, JSON, GITHUB_OUTPUT, GITHUB_STEP_SUMMARY)
# --------------------------------------------------------------------------------------


def format_markdown_summary(result: Decision) -> str:
    """Formata resumo Markdown em pt-BR com decisão, motivos e tabela arquivo -> tier."""
    lines = [
        "### Política de Autonomia (policy-gate)",
        "",
        "| Campo | Valor |",
        "|---|---|",
        f"| **Decisão (`decision`)** | `{result.decision}` |",
        f"| **Risk Tier (`tier`)** | `{result.tier}` |",
        f"| **Via (`lane`)** | `{result.lane}` |",
        f"| **Etapa (`stage`)** | `{result.stage}` |",
        f"| **Escalonado (`escalated`)** | `{'true' if result.escalated else 'false'}` |",
        "",
        "#### Motivos",
        "",
    ]
    for reason in result.reasons:
        lines.append(f"- {reason}")

    lines.append("")
    if result.files:
        lines.extend(
            [
                "#### Arquivos alterados e classificação",
                "",
                "| Arquivo | Risk Tier | Origem |",
                "|---|---|---|",
            ]
        )
        for fc in result.files:
            origin = (
                "`default_tier`"
                if fc.used_default
                else ", ".join(f"`{p}`" for p in fc.matched_patterns)
            )
            lines.append(f"| `{fc.path}` | `{fc.tier}` | {origin} |")
        lines.append("")
    else:
        lines.append("_Nenhum arquivo alterado listado._")
        lines.append("")

    return "\n".join(lines)


def decision_to_dict(result: Decision) -> dict[str, Any]:
    """Serializa ``Decision`` para dicionário pronto para JSON."""
    payload = asdict(result)
    for item in payload["files"]:
        item["matched_patterns"] = list(item["matched_patterns"])
    return payload


def write_summary_file(path: Path, markdown: str) -> None:
    """Anexa o resumo Markdown ao arquivo de summary (ex.: ``$GITHUB_STEP_SUMMARY``)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(markdown)
        if not markdown.endswith("\n"):
            fh.write("\n")


def write_output_file(
    path: Path,
    result: Decision,
    *,
    consecutive_failures: int = 0,
    max_retries: int = 2,
) -> None:
    """Anexa as saídas chave=valor no formato do ``$GITHUB_OUTPUT``."""
    reason_line = "; ".join(result.reasons).replace("\r", " ").replace("\n", " ").strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(f"decision={result.decision}\n")
        fh.write(f"tier={result.tier}\n")
        fh.write(f"lane={result.lane}\n")
        fh.write(f"stage={result.stage}\n")
        fh.write(f"escalated={'true' if result.escalated else 'false'}\n")
        fh.write(f"consecutive-failures={consecutive_failures}\n")
        fh.write(f"max-retries={max_retries}\n")
        fh.write(f"reason={reason_line}\n")


def _parse_conclusions_text(raw_text: str) -> list[str | None]:
    """Lê conclusões de execuções do CI (JSON do ``gh run list``, lista JSON ou linhas)."""
    stripped = raw_text.strip()
    if not stripped:
        return []
    if stripped.startswith("["):
        parsed = json.loads(stripped)
        if not isinstance(parsed, list):
            raise ValueError("JSON de conclusões deve ser uma lista.")
        items: list[str | None] = []
        for entry in parsed:
            if isinstance(entry, dict):
                val = entry.get("conclusion")
                items.append(None if val is None else str(val))
            elif entry is None or isinstance(entry, str):
                items.append(entry)
            else:
                items.append(str(entry))
        return items
    return [line.strip() for line in stripped.splitlines()]


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Avalia a política de autonomia da fábrica (policy-as-code) a partir dos "
            "arquivos alterados, corpo do PR e histórico recente do CI."
        )
    )
    parser.add_argument(
        "--policy",
        required=True,
        help="Caminho do arquivo YAML da política (ex.: .factory/autonomy-policy.yml).",
    )
    parser.add_argument(
        "--changed-files",
        required=True,
        help="Arquivo texto contendo um caminho de arquivo alterado por linha.",
    )
    parser.add_argument(
        "--pr-body-file",
        default=None,
        help="Arquivo opcional com o corpo Markdown do Pull Request.",
    )
    parser.add_argument(
        "--stage",
        default=None,
        choices=STAGES,
        help="Etapa explícita da fábrica (padrão: detectada automaticamente pelos arquivos).",
    )
    parser.add_argument(
        "--consecutive-failures",
        type=int,
        default=None,
        help="Número de falhas seguidas do CI (inteiro >= 0).",
    )
    parser.add_argument(
        "--ci-conclusions-file",
        default=None,
        help=(
            "Arquivo opcional com conclusões recentes do CI (JSON do 'gh run list --json conclusion' "
            "ou uma conclusão por linha, da mais recente para a mais antiga)."
        ),
    )
    parser.add_argument(
        "--ci-result",
        default="success",
        help="Resultado atual do job de CI (ex.: success, failure, cancelled; padrão: success).",
    )
    parser.add_argument(
        "--output-file",
        default=None,
        help="Arquivo para anexar saídas chave=valor (ex.: $GITHUB_OUTPUT).",
    )
    parser.add_argument(
        "--summary-file",
        default=None,
        help="Arquivo para anexar a tabela Markdown de resumo (ex.: $GITHUB_STEP_SUMMARY).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Imprime a decisão em JSON no stdout em vez da tabela Markdown.",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    if args.consecutive_failures is not None and args.consecutive_failures < 0:
        print(
            "[ERRO] --consecutive-failures deve ser um inteiro >= 0.",
            file=sys.stderr,
        )
        return 2

    changed_files_path = Path(args.changed_files)
    if not changed_files_path.is_file():
        print(
            f"[ERRO] Arquivo de caminhos alterados não encontrado: {changed_files_path}",
            file=sys.stderr,
        )
        return 2

    try:
        changed_files = changed_files_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        print(f"[ERRO] Falha ao ler '{changed_files_path}': {exc}", file=sys.stderr)
        return 2

    pr_body = ""
    if args.pr_body_file:
        pr_body_path = Path(args.pr_body_file)
        if not pr_body_path.is_file():
            print(
                f"[ERRO] Arquivo de corpo do PR não encontrado: {pr_body_path}",
                file=sys.stderr,
            )
            return 2
        try:
            pr_body = pr_body_path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"[ERRO] Falha ao ler '{pr_body_path}': {exc}", file=sys.stderr)
            return 2

    failures_from_file = 0
    if args.ci_conclusions_file:
        conc_path = Path(args.ci_conclusions_file)
        if conc_path.is_file():
            try:
                conclusions = _parse_conclusions_text(conc_path.read_text(encoding="utf-8"))
                failures_from_file = count_consecutive_failures(conclusions)
            except (OSError, ValueError) as exc:
                print(
                    f"[AVISO] Não foi possível ler conclusões do CI em '{conc_path}': {exc}. "
                    "Assumindo 0 falhas seguidas.",
                    file=sys.stderr,
                )
        else:
            print(
                f"[AVISO] Arquivo de conclusões do CI não encontrado: '{conc_path}'. "
                "Assumindo 0 falhas seguidas.",
                file=sys.stderr,
            )

    if args.consecutive_failures is not None:
        effective_failures = max(args.consecutive_failures, failures_from_file)
    else:
        effective_failures = failures_from_file

    # Política ausente ou inválida => fail-closed (decision=human, exit 0)
    policy_path = Path(args.policy)
    policy_data: dict[str, Any] | None = None
    load_error: str | None = None
    max_retries = 2

    if not policy_path.is_file():
        load_error = (
            f"Arquivo de política '{policy_path}' não encontrado na branch base "
            "(fail-closed: aprovação humana obrigatória)."
        )
    else:
        try:
            policy_data = load_policy(policy_path.read_text(encoding="utf-8"))
            max_retries = int((policy_data.get("quality") or {}).get("max_retries", 2))
        except (OSError, PolicyError) as exc:
            load_error = f"Falha ao carregar política '{policy_path}' (fail-closed): {exc}"

    if load_error is not None:
        stage_detected = detect_stage(changed_files, explicit=args.stage)
        result = Decision(
            decision="human",
            tier="critical",
            lane="normal",
            stage=stage_detected,
            reasons=[load_error],
            escalated=True,
            files=[],
        )
    else:
        result = evaluate(
            policy_data,
            changed_files,
            pr_body=pr_body,
            stage=args.stage,
            consecutive_failures=effective_failures,
            ci_result=args.ci_result,
        )

    markdown = format_markdown_summary(result)
    if args.as_json:
        print(json.dumps(decision_to_dict(result), ensure_ascii=False, indent=2))
    else:
        print(markdown, end="")

    if args.summary_file:
        write_summary_file(Path(args.summary_file), markdown)
    if args.output_file:
        write_output_file(
            Path(args.output_file),
            result,
            consecutive_failures=effective_failures,
            max_retries=max_retries,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
