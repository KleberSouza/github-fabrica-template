---
applyTo: "**"
---

# Fallback de skills `/speckit-*` na IDE (Copilot Free)

Use esta regra **apenas** quando o usuário pedir explicitamente `speckit-<etapa>` ou `/speckit-<etapa>` e a Agent Skill nativa não estiver disponível na IDE (por exemplo, no VS Code em uma conta Copilot Free):

1. Leia o arquivo `.github/skills/speckit-<etapa>/SKILL.md` correspondente e siga integralmente suas instruções, respeitando `.specify/memory/constitution.md` e as restrições do custom agent ativo.
2. **Nunca** execute nenhuma dessas etapas por conta própria sem pedido explícito do usuário (equivalente a `disable-model-invocation: true`).

## Mapa das 9 etapas e arquivos

| Comando pedido | Arquivo de instruções a ler |
|---|---|
| `speckit-constitution` / `/speckit-constitution` | `.github/skills/speckit-constitution/SKILL.md` |
| `speckit-specify` / `/speckit-specify` | `.github/skills/speckit-specify/SKILL.md` |
| `speckit-clarify` / `/speckit-clarify` | `.github/skills/speckit-clarify/SKILL.md` |
| `speckit-plan` / `/speckit-plan` | `.github/skills/speckit-plan/SKILL.md` |
| `speckit-tasks` / `/speckit-tasks` | `.github/skills/speckit-tasks/SKILL.md` |
| `speckit-analyze` / `/speckit-analyze` | `.github/skills/speckit-analyze/SKILL.md` |
| `speckit-implement` / `/speckit-implement` | `.github/skills/speckit-implement/SKILL.md` |
| `speckit-converge` / `/speckit-converge` | `.github/skills/speckit-converge/SKILL.md` |
| `speckit-checklist` / `/speckit-checklist` | `.github/skills/speckit-checklist/SKILL.md` |
