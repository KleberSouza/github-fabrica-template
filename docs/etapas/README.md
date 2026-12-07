# Índice das Etapas de Implementação (`docs/etapas/`)

Esta pasta guarda as **lições históricas** da construção incremental da fábrica de agentes, etapa por etapa. Cada lição explica os conceitos daquela fase, mostra o passo a passo seguido na época e traz **armadilhas de prova e mini-exercícios para o exame GH-600**.

> **Procurando a documentação atual consolidada da base `v1`?**  
> Comece pelo **[Guia completo da fábrica](../guia/README.md)** (capítulos `01` a `06` + Glossário). As lições abaixo preservam o registro histórico de cada entrega.

---

## 1. Etapas do template (`t0.1` a `t0.8` — Base `v1` concluída)

Todas as 9 entregas abaixo já foram mergeadas na branch `main` (PRs `#1` a `#9`), e a tag anotada **`v1`** aponta para o fechamento da base (`b10f228`).

| Etapa / Tag | Status | Lição | O que entrega | Como validar |
|---|---|---|---|---|
| **`t0.1-esqueleto`** | ✅ Concluída | [`t0.1-esqueleto.md`](t0.1-esqueleto.md) | `README.md`, `AGENTS.md` e `specify init` (migrado na `t0.3.1` para `--skills --no-model-invocation`) | 9 skills do spec-kit em `.github/skills/`; `/speckit` no chat do VS Code e `/skills list` no Copilot CLI |
| **`t0.2-contratos`** | ✅ Concluída | [`t0.2-contratos.md`](t0.2-contratos.md) | Issue form (`task-contract.yml`), PR template (`pull_request_template.md`) e constitution base | Abrir uma issue usando o formulário **Contrato de Tarefa** |
| **`t0.3-agentes`** | ✅ Concluída | [`t0.3-agentes.md`](t0.3-agentes.md) | 3 custom agents (`planner`, `implementer`, `reviewer`), instruções (`copilot-instructions.md` e `tests.instructions.md`), `.factory/executor.yml` = `local` | `reviewer` não edita; 3 agentes no dropdown do VS Code; `handoffs` só funcionam no harness Local (deprecado; no harness Copilot a troca é manual) |
| **`t0.3.1-skills`** | ✅ Concluída | [`t0.3.1-skills.md`](t0.3.1-skills.md) | Migração do spec-kit de *prompt files* para **Agent Skills** (`.github/skills/speckit-*/SKILL.md`, `disable-model-invocation: true`) | `/speckit` no chat; `Chat: Open Customizations → Skills` lista 9 skills; `/skills list` no Copilot CLI |
| **`t0.4-guardrails`** | ✅ Concluída | [`t0.4-guardrails.md`](t0.4-guardrails.md) | Hook `guard` (`preToolUse`), `CODEOWNERS`, ruleset `main-protection.json` (0 aprovações), environments (`factory-approval`, `production-sim`) e `scripts/setup-github.py` | `uvx --with pytest pytest tests/hooks tests/scripts -q`; ruleset e environments ativos no GitHub; teste do hook no Copilot CLI em pasta em `trustedFolders` |
| **`t0.5-ci`** | ✅ Concluída | [`t0.5-ci.md`](t0.5-ci.md) | `reusable-ci.yml`, `check_coverage.py` (90%/70%), `ci.yml` + `actionlint`, `dependabot.yml`, `docs/exemplos/ci-consumidor.yml`, `docs/pin-sha.md` e `ci / test` no ruleset | `coverage run --branch -m pytest tests -q` + `check_coverage.py`; `actionlint`; check `ci / test` verde no PR |
| **`t0.6-politica`** | ✅ Concluída | [`t0.6-politica.md`](t0.6-politica.md) | Política `.factory/autonomy-policy.yml`, avaliador `.factory/scripts/policy.py`, via rápida, `reusable-policy-gate.yml` (*report-only* no template) e `docs/exemplos/policy-gate-consumidor.yml` | `pytest tests/factory/test_policy.py -q`; `actionlint`; Job Summary de `policy-gate / evaluate` no PR |
| **`t0.7-deploy`** | ✅ Concluída | [`t0.7-deploy.md`](t0.7-deploy.md) | `reusable-deploy.yml`, `release_prep.py` (SemVer, `SHA256SUMS`, notas), `deploy-dry-run` no template e `docs/exemplos/deploy-consumidor.yml` | `pytest tests/ci/test_release_prep.py -q`; `deploy-dry-run / build` verde e `deploy-dry-run / release` pulado no PR; nos apps, Release só nasce após **Approve and deploy** em `production-sim` |
| **`t0.8-traces`** | ✅ Concluída | [`t0.8-traces.md`](t0.8-traces.md) | `trace.schema.json`, `write_trace.py`, `publish_traces.py`, hook local `audit.json`/`audit.py` (testado ao vivo no CLI `1.0.121`), `reusable-trace.yml` e `docs/exemplos/factory-consumidor.yml` | `pytest tests/factory tests/hooks -q`; Job Summary de `traces / collect` respondendo às 4 perguntas; nos apps, comentário sticky e branch `factory-data` |

> **Nota verificada sobre `t0.3.1-skills` e `handoffs`**: os antigos *prompt files* do spec-kit (`.github/prompts/`) foram substituídos por **Agent Skills** (`.github/skills/speckit-*/SKILL.md`), compatíveis com o harness **Copilot** (padrão no VS Code desde a versão 1.143) e com o Copilot CLI. Já o campo `handoffs` continua funcionando apenas no harness **Local** (deprecado na 1.146, remoção em fevereiro de 2027); no harness Copilot e no cloud agent ele é ignorado e a troca de agente é manual ou via subagent.

---

## 2. Próxima fase — Etapas do app de exemplo `conta-bar` (`a1` a `a7`)

Com a base `v1` concluída, o próximo passo é criar o repositório `github-fabrica-template-conta-bar` a partir deste template, copiar [`docs/exemplos/factory-consumidor.yml`](../exemplos/factory-consumidor.yml) para `.github/workflows/factory.yml` e percorrer as etapas abaixo:

| Tag planejada | O que entrega | Como validar |
|---|---|---|
| **`a1-constitution`** | App criado do template; constitution customizada do `conta-bar` | Mudança na constitution passa pelo `factory-approval` |
| **`a2-spec`** | `/speckit-specify` + `/speckit-clarify` da conta do bar | Spec aprovada no `factory-approval` |
| **`a3-plano`** | `/speckit-plan`, `/speckit-tasks` e `/speckit-analyze`; PR de plano | Plano na `main` depois da aprovação no environment |
| **`a4-split-core`** | Cálculo e testes no executor local (`/speckit-implement` fase 1) | Testes: soma R$ 149,60, taxa sobre itens + couvert, R$ 50,00 / 3 em ordem alfabética |
| **`a5-api-db`** | NestJS + migrations Supabase, no executor local | Teste de contrato (`ci / contract`) verde |
| **`a6-web`** | Tela Next.js | Exemplo Ana, Bruno e Carla na tela com totais R$ 51,70 / R$ 51,70 / R$ 46,20 |
| **`a7-release`** | Deploy simulado: build + GitHub Release aprovado no `production-sim` | Release visível na aba **Releases** com `SHA256SUMS` |

### Tag final planejada do template

- **`t1.0`**: ajustes aprendidos durante a construção do `conta-bar` (incluindo evolução do painel `factory-dashboard.yml` sobre a branch `factory-data` e eventuais ADRs em `docs/adr/`) + republicação da tag `v1`.

---

## Links relacionados

- **[Guia completo da fábrica](../guia/README.md)** — documentação principal atualizada da base `v1`
- **[Mapa para o exame GH-600](../guia/06-mapa-gh600.md)** — tabela de domínios D1–D6 e roteiro de estudo
- **[README raiz](../../README.md)** — visão resumida e status atual do repositório
