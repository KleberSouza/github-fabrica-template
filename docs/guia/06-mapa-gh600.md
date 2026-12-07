# 06 — Mapa para o exame GH-600

**Neste capítulo você vai aprender:**
1. Como os 6 domínios do exame **GitHub GH-600** (e seus pesos) se conectam às peças reais desta fábrica.
2. Onde estudar e praticar cada domínio nos capítulos do guia, nas lições históricas e nos arquivos do repositório.
3. Quais pontos do exame exigem atenção especial por terem mudado recentemente no ecossistema do GitHub Copilot (como *Agent Skills* e o fim do harness *Local*).

---

## 1. Tabela de domínios (D1 a D6)

| Domínio | Peso | Onde a fábrica treina |
|---|---|---|
| **D1** Prepare agent architecture and SDLC processes | 15–20% | Contratos de tarefa (`task-contract.yml`), fluxo issue → plano → PR → Release, `AGENTS.md`, instruções repo-wide e `applyTo`, *Agent Skills* (`/speckit-*` em `.github/skills/`, migrados de *prompt files* na `t0.3.1-skills`), *plan-first* e via rápida (`fast lane`) |
| **D2** Implement tool use and environment interaction | 20–25% | Allowlist `tools` em `.agent.md`, MCP (`github/*` somente leitura no cloud agent), hooks determinísticos no VS Code harness Copilot (Preview, *Workspace Trust* + `chat.useHooks: true`) e no Copilot CLI (`guard.json` em `preToolUse` e `audit.json` em `sessionStart`/`postToolUse`/`postToolUseFailure`, exigindo `trustedFolders`), `outputs` entre jobs e *reusable workflows*, Supabase local (no `conta-bar`); `copilot-setup-steps.yml` só como estudo / futuro |
| **D3** Manage memory, state, and execution | 10–15% | Estado versionado em arquivos do spec-kit (`specs/NNN-*/`), `constitution.md` (regras inegociáveis), pausa e retomada em gates humanos (`factory-approval`, `production-sim`) e workflows do spec-kit, executor configurável (`.factory/executor.yml` = `local`) |
| **D4** Perform evaluation, error analysis, and tuning | 15–20% | Testes derivados dos *Success Criteria*, gate de cobertura (90% núcleo / 70% resto), `/speckit-analyze`, `/speckit-converge`, traces estruturados (`trace.schema.json`), Job Summary + comentário sticky + branch `factory-data` (retenção > 90 dias), auditoria local JSONL e escalonamento após `max_retries: 2` |
| **D5** Orchestrate multi-agent coordination | 15–20% | Especialização entre `planner`, `implementer` e `reviewer` com estado passado via artefatos em `specs/` e PRs; atenção às limitações de plataforma: `handoffs` só funcionam no harness **Local** do VS Code (deprecado na 1.146, remoção em fev/2027) e são ignorados no harness **Copilot** e no cloud agent — na prática a troca é manual ou via subagent (e os comandos do spec-kit são *Agent Skills*, não *prompt files*) |
| **D6** Implement guardrails and accountability | 10–15% | Hook `guard` (`preToolUse`, *fail-closed* em erro e *fail-open* em timeout, exige `trustedFolders`), allowlist `tools`, `CODEOWNERS`, ruleset `main-protection` (`bypass_actors: []`), environments com *required reviewers* (somente em repos públicos nos planos Free, Pro e Team; `prevent_self_review: false`), `permissions` mínimas + pin por SHA, política de autonomia lida da `main` (*fail-closed*), proteções nativas do cloud agent e OIDC (estudo) |

**Plano de estudos completo**: [Plano de estudos GH-600](https://cursor.com/canvas/store-d99b43c3-e3ce-4940-b5af-1eac58f696fd/89ad2774-0946-4d4f-b4a8-3493a82d1364)

---

## 2. Como estudar cada domínio neste repositório

### D1 — Prepare agent architecture and SDLC processes (15–20%)
Comece entendendo a separação entre planta (template) e app consumidor (`conta-bar`), o ciclo *Spec-Driven Development* (SDD) e a diferença entre fluxo completo e via rápida (`low`) nos capítulos [01 — Visão geral](01-visao-geral.md) e [03 — Fluxos de trabalho](03-fluxos.md). Para a hierarquia de instruções (`AGENTS.md`, `.github/copilot-instructions.md` e `.github/instructions/tests.instructions.md` com `applyTo`) e a migração de *prompt files* para **Agent Skills** (`.github/skills/speckit-*/SKILL.md`, `disable-model-invocation: true`), revise [02 — Arquitetura](02-arquitetura.md) (itens 1 a 5) e as lições [`t0.1`](../etapas/t0.1-esqueleto.md), [`t0.2`](../etapas/t0.2-contratos.md) e [`t0.3.1-skills`](../etapas/t0.3.1-skills.md).

### D2 — Implement tool use and environment interaction (20–25%)
Este é o domínio de maior peso na prova. Estude como a lista `tools` nos custom agents (`.github/agents/*.agent.md`) atua como barreira real de permissão (incluindo o alias `github/*` do MCP), como os hooks `guard.json` e `audit.json` seguem o contrato JSON de `stdin`/`stdout` no Copilot CLI (exigindo `trustedFolders` em `~/.copilot/config.json`) e como os 4 *reusable workflows* trocam `inputs`, `outputs` e artifacts entre jobs em [02 — Arquitetura](02-arquitetura.md) (itens 4, 6 e seção 4), [04 — Como usar](04-como-usar.md) (Passos 6 e 8) e na lição [`t0.4-guardrails`](../etapas/t0.4-guardrails.md). Lembre-se de que `copilot-setup-steps.yml` (usado pelo cloud agent) fica como tópico teórico/futuro.

### D3 — Manage memory, state, and execution (10–15%)
O princípio-chave é que **o estado não mora na memória do chat**: ele vive em arquivos versionados (`.specify/memory/constitution.md` e `specs/NNN-*/`). Veja como o trabalho pausa e retoma em gates humanos (`factory-approval` e `production-sim`) e como `.factory/executor.yml` (`executor: local`) desacopla onde o agente roda do restante do pipeline em [02 — Arquitetura](02-arquitetura.md) (itens 2, 11 e 14), [03 — Fluxos de trabalho](03-fluxos.md) (Fluxos 1 e 4) e nas lições [`t0.2-contratos`](../etapas/t0.2-contratos.md) e [`t0.3-agentes`](../etapas/t0.3-agentes.md).

### D4 — Perform evaluation, error analysis, and tuning (15–20%)
Pratique a transformação de *Success Criteria* em testes automatizados, a conferência de cobertura com `.github/scripts/check_coverage.py` (90% núcleo / 70% resto), as etapas `/speckit-analyze` e `/speckit-converge` e o ciclo de erro com teto de retentativas (`max_retries: 2`: 1ª falha `blocked`, 2ª falha `human` + `escalated`). Para observabilidade duradoura (Job Summary, comentário sticky, API de approvals, retenção de 90 dias de artifacts/runs/checks vs. branch `factory-data` e auditoria local JSONL), leia [03 — Fluxos de trabalho](03-fluxos.md) (Fluxos 3 e 5), [04 — Como usar](04-como-usar.md) (Passos 10 e 13) e as lições [`t0.5-ci`](../etapas/t0.5-ci.md), [`t0.6-politica`](../etapas/t0.6-politica.md) e [`t0.8-traces`](../etapas/t0.8-traces.md).

### D5 — Orchestrate multi-agent coordination (15–20%)
Compare as responsabilidades e restrições dos 3 perfis (`planner`, `implementer`, `reviewer`) em [02 — Arquitetura](02-arquitetura.md) (item 4) e no Fluxo 1 de [03 — Fluxos de trabalho](03-fluxos.md). Para questões de prova sobre coordenação no VS Code e no cloud agent, guarde dois fatos atualizados: (1) `handoffs` existem **apenas no harness Local** do VS Code (deprecado na 1.146, remoção em fev/2027) e são **ignorados** no harness Copilot (padrão) e no cloud agent — a passagem segura ocorre por troca manual/subagent e por artefatos versionados em `specs/` e PRs; (2) `.github/prompts/*.prompt.md` também só carregam no harness Local, motivo pelo qual usamos *Agent Skills*. Detalhes em [05 — Solução de problemas](05-solucao-de-problemas.md) e [`t0.3-agentes`](../etapas/t0.3-agentes.md).

### D6 — Implement guardrails and accountability (10–15%)
Domine o modelo de **7 camadas de defesa** em [02 — Arquitetura](02-arquitetura.md) (seção 3) e as pegadinhas clássicas de prova: *policy-as-code* lida **sempre da branch base (`main`)** e *fail-closed* (`.factory/autonomy-policy.yml`), *required reviewers* disponíveis apenas em repositórios **públicos** nos planos Free, Pro e Team, por que o gate humano usa environment com `prevent_self_review: false` em vez de aprovação de PR em repo solo, *pinning* por SHA completo vs. `@v1` ([`docs/pin-sha.md`](../pin-sha.md)), `permissions` mínimas em *reusable workflows* (só mantêm ou restringem, nunca elevam) e proteções nativas do Copilot cloud agent (branch `copilot/`, *Approve and run workflows*, autor não aprova próprio PR). Revise também [`t0.4-guardrails`](../etapas/t0.4-guardrails.md), [`t0.6-politica`](../etapas/t0.6-politica.md), [`t0.7-deploy`](../etapas/t0.7-deploy.md) e [Glossário](glossario.md) (incluindo *OIDC* e *Script injection*).

---

## Resumo

- A fábrica cobre na prática os **6 domínios do exame GH-600** (com destaque para **D2**, **D1/D4/D5** e **D3/D6**), além de exercícios e armadilhas de prova em cada lição de [`docs/etapas/README.md`](../etapas/README.md).
- Dois pontos atualizados críticos para a prova: *prompt files* foram substituídos por **Agent Skills** no harness Copilot, e `handoffs` existem apenas no harness **Local** (deprecado, remoção em fev/2027).

**Próximo passo**: confira o que funciona em cada plano e superfície em **[07 — Compatibilidade](07-compatibilidade.md)** ou consulte o **[Glossário](glossario.md)**.
