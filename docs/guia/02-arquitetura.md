# 02 — Arquitetura da fábrica

**Neste capítulo você vai aprender:**
1. Todos os 14 componentes da fábrica: o que cada um faz, onde fica, quem usa e um exemplo no `conta-bar`.
2. Como os componentes se conectam de ponta a ponta (diagrama completo).
3. Como funcionam as camadas de defesa (*defense in depth*) e o que cada trava impede.
4. Todos os *reusable workflows*, seus principais parâmetros (*inputs*) e os nomes exatos dos *checks* no Pull Request.
5. A árvore completa de arquivos comentada do repositório na base `v1`.

---

## 1. Mapa visual dos componentes

O diagrama abaixo mostra o caminho de um pedido desde a abertura da Issue até o arquivamento dos traces. Os **losangos** representam os **environments** de aprovação humana (`factory-approval` e `production-sim`).

```mermaid
flowchart TD
    ISSUE["1. Issue Form\nContrato de Tarefa"] --> AGENTS["2. Agentes e Skills\nplanner / implementer / reviewer\n+ /speckit-* + instructions"]
    CONST["Constitution\nLeis do projeto"] -.-> AGENTS
    EXEC["Executor: local\nVS Code ou Copilot CLI"] -.-> AGENTS
    AGENTS --> HOOKS["3. Hooks locais\nguard (preToolUse)\naudit (sessionStart / postToolUse)"]
    HOOKS --> PR["4. Pull Request\nPR template + CODEOWNERS\nRuleset main-protection"]
    PR --> CI["5. CI Reutilizavel\nreusable-ci.yml\nci / test e ci / contract"]
    CI --> PG["6. Policy Gate\nreusable-policy-gate.yml\nautonomy-policy.yml da main"]
    PG -->|"decision = human"| ENV1{"Environment\nfactory-approval\nRequired reviewers"}
    PG -->|"decision = auto"| GATE["Check final\npolicy-gate / gate"]
    ENV1 -->|"Approve and deploy"| GATE
    GATE --> MERGE["7. Merge na main"]
    MERGE --> BUILD["8. Deploy Simulado\nreusable-deploy.yml\njob: build + SHA256SUMS"]
    BUILD -->|"dry-run: false"| ENV2{"Environment\nproduction-sim\nRequired reviewers"}
    ENV2 -->|"Approve and deploy"| REL["GitHub Release\njob: release"]
    CI --> TRACE["9. Traces\nreusable-trace.yml\nJob Summary + artifact\n+ PR comment + factory-data"]
    GATE --> TRACE
    BUILD --> TRACE
    REL --> TRACE
```

---

## 2. Componentes da fábrica (em tópicos numerados)

### 1. Issue Form — Contrato de Tarefa
- **O que é**: um formulário estruturado em YAML (um formato de arquivo de configuração fácil de ler) que obriga quem pede uma tarefa a preencher **Inputs** (entradas), **Outputs** (saídas), **Success Criteria** (critérios verificáveis de pronto), **Out of Scope** (o que fica fora), **Risk Tier** (nível de risco) e **Lane** (via rápida ou normal). O GitHub não deixa abrir a issue se algum campo obrigatório estiver vazio.
- **Onde fica**: [`.github/ISSUE_TEMPLATE/task-contract.yml`](../../.github/ISSUE_TEMPLATE/task-contract.yml) e [`.github/ISSUE_TEMPLATE/config.yml`](../../.github/ISSUE_TEMPLATE/config.yml).
- **Quem usa**: humano (ao pedir uma feature ou correção) e agentes (que leem o contrato antes de planejar ou programar).
- **Exemplo no `conta-bar`**: Issue #1 com *Inputs* = pessoas, itens, taxa 10%, couvert R$ 15,00; *Success Criteria* = soma das partes igual a R$ 149,60; *Risk Tier* = `high`.

### 2. Constitution (Constituição do projeto)
- **O que é**: documento com os **10 princípios inegociáveis** da fábrica (contratos escritos, testes antes do merge, nunca quebrar a `main`, caminhos críticos protegidos, dados íntegros em centavos, via rápida só para `low`, commits atômicos, observabilidade, falhar rápido e política versionada). Se qualquer outra instrução conflitar com ela, a constitution vence.
- **Onde fica**: [`.specify/memory/constitution.md`](../../.specify/memory/constitution.md) (caminho protegido).
- **Quem usa**: todos os agentes (`planner`, `implementer`, `reviewer`) e humanos.
- **Exemplo no `conta-bar`**: proíbe guardar preços em `float` (reais com vírgula) e exige centavos inteiros (`14960` para R$ 149,60).

### 3. Spec-kit Agent Skills (`/speckit-*`)
- **O que é**: **Agent Skills** são pastas no padrão aberto (`agentskills.io`) que contêm um arquivo `SKILL.md` com instruções passo a passo carregadas sob demanda ([About Agent Skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills)). Instalamos os **9 comandos do spec-kit** (ferramenta open source do GitHub para Spec-Driven Development) como skills com `disable-model-invocation: true`, ou seja, o modelo **não** dispara um passo sozinho — só quando você digita `/speckit-...`.
  - Os 9 skills: `/speckit-constitution`, `/speckit-specify`, `/speckit-clarify`, `/speckit-plan`, `/speckit-tasks`, `/speckit-analyze`, `/speckit-implement`, `/speckit-converge` e `/speckit-checklist`.
- **Onde fica**: `.github/skills/speckit-*/SKILL.md` (e modelos/workflow base em `.specify/templates/` e `.specify/workflows/speckit/workflow.yml`).
- **Quem usa**: humano + agente no VS Code (harness Copilot) ou no Copilot CLI. No plano **Copilot Free**, o caminho oficial garantido é o **Copilot CLI**; na IDE, caso a skill nativa não esteja disponível, o fallback em `.github/instructions/speckit-fallback.instructions.md` instrui o agente a ler o `SKILL.md` correspondente (veja a matriz completa em **[07 — Compatibilidade](07-compatibilidade.md)**).
- **Por que Skills e não Prompt files?** No VS Code, o harness **Copilot** (padrão desde a versão 1.143) não carrega arquivos `.github/prompts/*.prompt.md`; eles só funcionam no harness **Local**, deprecado na 1.146 e com remoção marcada para fevereiro de 2027 ([GitHub Changelog](https://blog.github.com/changelog/2026-11-16-vs-code-retires-the-local-harness-in-february-2027/)).
- **Exemplo no `conta-bar`**: digitar `/speckit-specify` para gerar `specs/001-dividir-conta/spec.md` a partir da Issue #1.

### 4. Custom Agents (`planner`, `implementer`, `reviewer`)
- **O que é**: perfis especializados de agente escritos em arquivos `.agent.md` com um cabeçalho YAML (chamado **frontmatter**) que define a **lista `tools`** (as únicas ferramentas permitidas) e instruções em Markdown ([Custom agents configuration](https://docs.github.com/en/copilot/reference/custom-agents-configuration)). Instrução em texto é só um pedido; a lista `tools` é a fechadura real:
  - **`planner`**: `tools: ["read", "search", "edit"]` e `disable-model-invocation: true`. Escreve apenas especificações, planos e tarefas em `specs/NNN-*/`; não tem `execute`, então não roda comandos.
  - **`implementer`**: `tools: ["read", "search", "edit", "execute"]`. Implementa código e testes seguindo o plano (ou spec curta) e roda a suíte de testes.
  - **`reviewer`**: `tools: ["read", "search", "github/*"]`. Revisa o Pull Request em modo estritamente somente leitura contra os *Success Criteria* (sem `edit` e sem `execute`).
- **Onde fica**: [`.github/agents/planner.agent.md`](../../.github/agents/planner.agent.md), [`.github/agents/implementer.agent.md`](../../.github/agents/implementer.agent.md) e [`.github/agents/reviewer.agent.md`](../../.github/agents/reviewer.agent.md).
- **Quem usa**: humano selecionando o agente no dropdown **Agent** do VS Code ou no Copilot CLI. *(Nota: o campo `handoffs` em `planner.agent.md` só mostra botão no harness Local, deprecado; no harness Copilot e no cloud agent ele é ignorado — a troca é manual ou via subagent; suporte no Copilot CLI é a confirmar.)*
- **Exemplo no `conta-bar`**: o `planner` cria `specs/001-dividir-conta/plan.md`; você muda para `implementer` para escrever `packages/split-core/`; depois usa `reviewer` para conferir se os testes cobrem R$ 149,60 e o arredondamento de R$ 50,00 / 3.

### 5. Custom Instructions e `AGENTS.md`
- **O que é**: arquivos de regras que o Copilot (e outros agentes) leem automaticamente ([Add repository custom instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions)):
  - **`AGENTS.md`**: manual aberto entendido por Copilot, Claude, Cursor e Gemini (o mais próximo do arquivo trabalhado tem precedência; no VS Code harness Copilot são combinados).
  - **`.github/copilot-instructions.md`**: regras sempre ativas em todo o repositório no Copilot.
  - **`.github/instructions/tests.instructions.md`**: regras ativadas **apenas** quando o arquivo casa com o padrão **glob** (curingas de caminho como `**/*.test.ts` ou `**/test_*.py`) definido em `applyTo`.
  - **`.github/instructions/speckit-fallback.instructions.md`**: instrução curta (`applyTo: "**"`) que serve de **fallback na IDE para contas Copilot Free**: quando você pede `speckit-<etapa>` ou `/speckit-<etapa>` e a Agent Skill nativa não está disponível, o agente lê `.github/skills/speckit-<etapa>/SKILL.md` e segue as instruções dele (sem duplicar o conteúdo das skills).
- **Onde fica**: [`AGENTS.md`](../../AGENTS.md), [`.github/copilot-instructions.md`](../../.github/copilot-instructions.md), [`.github/instructions/tests.instructions.md`](../../.github/instructions/tests.instructions.md) e [`.github/instructions/speckit-fallback.instructions.md`](../../.github/instructions/speckit-fallback.instructions.md).
- **Quem usa**: todos os agentes automaticamente.
- **Exemplo no `conta-bar`**: quando o `implementer` abre `packages/split-core/split.test.ts`, o Copilot carrega `copilot-instructions.md` **e** `tests.instructions.md`, lembrando dos casos obrigatórios (R$ 149,60 e R$ 50,00 / 3).

### 6. Hooks (`guard` e `audit`)
- **O que é**: scripts executados automaticamente pelo Copilot em pontos fixos da sessão ([Hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference)):
  - **`guard` (`preToolUse`)**: roda **antes** de cada ferramenta. Bloqueia edições em 8 caminhos críticos (`.github`, `.factory`, `.specify/memory`, `specs/*/contracts`, `supabase/migrations`, `AGENTS.md`, `scripts/setup-github.py`, `.claude/settings*.json`) — inclusive via URIs `file://` e chaves `uri`/`uris`/`filePath` — e comandos de shell perigosos (`git push --force`, push na `main`, `rm -rf /`, `curl | sh`, etc.), incluindo ferramentas qualificadas de terminal do VS Code como `vscode/runInTerminal`. É **fail-closed** em erro (`exit != 0` nega a chamada), mas atenção: **timeout é fail-open** (se demorar mais que `10s`, libera!). Quando não bloqueia, imprime `{}` (nunca `"allow"`), preservando o pedido normal de permissão.
  - **`audit` (`sessionStart`, `postToolUse`, `postToolUseFailure`)**: grava uma linha JSON por evento em `.factory/local-traces/session-<id>.jsonl` (ignorado pelo Git) com timestamps em UTC e redação automática de segredos (`[REDACTED]`), sem gravar a saída completa das ferramentas. É **fail-open** (sempre sai com `0` e nunca imprime no `stdout`). **Testado ao vivo: OK** no Copilot CLI 1.0.121.
- **Onde fica**: [`.github/hooks/guard.json`](../../.github/hooks/guard.json) → `.github/hooks/scripts/guard.py` e [`.github/hooks/audit.json`](../../.github/hooks/audit.json) → `.github/hooks/scripts/audit.py`.
- **Quem usa**: **VS Code (harness Copilot, em Preview)**, **Copilot CLI** e **Copilot cloud agent** ([VS Code hooks](https://code.visualstudio.com/docs/agent-customization/hooks); [Hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference)). Todos os três compartilham o mesmo schema (`.github/hooks/*.json`, `version: 1`, `permissionDecision` no topo). No VS Code, exige pasta confiável (**Workspace Trust**), **Session Target = Copilot** e `chat.useHooks: true` nas **User settings** (padrão `true`; veja passo a passo no capítulo [04 — Como usar](04-como-usar.md)). **Não suportamos o harness Local** (deprecado, remoção em fev/2027), que usa um contrato incompatível (`hookSpecificOutput` / exit 2).
- **Dois alertas críticos do teste ao vivo (Copilot CLI 1.0.121)**:
  1. **Pasta confiável (`trustedFolders`) obrigatória**: se a pasta do projeto **não** estiver cadastrada em `"trustedFolders"` no `~/.copilot/config.json`, o Copilot CLI exibe aviso e **ignora tanto `guard.json` quanto `audit.json`**. Nunca use `COPILOT_ALLOW_ALL=true` para contornar isso, pois ele também aprova todas as ferramentas.
  2. **Negações do `guard` não entram no log do `audit`**: quando `preToolUse` nega uma chamada, o CLI não dispara `postToolUseFailure` (pois a ferramenta não falhou — ela foi impedida antes de rodar). Logo, as negações aparecem na saída da sessão do CLI, não no arquivo `.jsonl` do `audit`.
- **Exemplo no `conta-bar`**: se o `implementer` tentar editar `.github/workflows/factory.yml` pelo Copilot CLI (em pasta confiável), o `guard.py` bloqueia imediatamente antes de tocar no arquivo.

### 7. `CODEOWNERS`
- **O que é**: arquivo na branch base (`main`) que lista quem é responsável por cada caminho crítico (`@KleberSouza`). O último padrão que casa vence ([About code owners](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners)).
- **Onde fica**: [`.github/CODEOWNERS`](../../.github/CODEOWNERS).
- **Quem usa**: GitHub (exibe o dono e pede review automaticamente quando um PR toca esses caminhos).
- **Importante**: como este laboratório é de uma pessoa só e o autor não pode aprovar o próprio PR, deixamos `require_code_owner_review: false` no ruleset — aqui o `CODEOWNERS` documenta e notifica, mas o bloqueio humano real fica nos **environments**.
- **Exemplo no `conta-bar`**: um PR que altera `supabase/migrations/` marca automaticamente o dono para revisão.

### 8. Ruleset (`main-protection`)
- **O que é**: conjunto de regras de proteção da branch `main` configurado no servidor do GitHub (Settings → Rules → Rulesets) e versionado em JSON no repositório para ser importado ou aplicado via `scripts/setup-github.py`.
- **Onde fica**: [`.github/rulesets/main-protection.json`](../../.github/rulesets/main-protection.json) (e aplicado ao vivo no GitHub).
- **Quem usa**: servidor do GitHub a cada tentativa de `git push` ou merge na `main`.
- **O que impõe hoje**: bloqueia exclusão da `main` (`deletion`), bloqueia `git push --force` (`non_fast_forward`), exige Pull Request com `0` aprovações (`bypass_actors: []` — nem o dono fura!) e exige o *required status check* `ci / test` (nos apps com política ligada, adiciona-se `policy-gate / gate`).
- **Exemplo no `conta-bar`**: impede que alguém dê `git push origin main` por acidente sem rodar os testes do `split-core`.

### 9. CI Reutilizável (`reusable-ci.yml` + `check_coverage.py`)
- **O que é**: workflow reutilizável (`on: workflow_call`) que instala dependências, roda lint, testes automatizados, testes de contrato (opcional) e verifica os **limiares de cobertura de linhas** (**90% no núcleo / 70% no resto**), aceitando relatórios **Istanbul/Jest/Vitest** (Node/TS) e **coverage.py** (Python). Usa apenas `permissions: contents: read` e ações pinadas por SHA completo (veja [`docs/pin-sha.md`](../pin-sha.md)).
- **Onde fica**: [`.github/workflows/reusable-ci.yml`](../../.github/workflows/reusable-ci.yml) e `.github/scripts/check_coverage.py`.
- **Quem usa**: chamado pelo `.github/workflows/ci.yml` do template e pelo `.github/workflows/factory.yml` dos apps consumidores (`@v1`).
- **Exemplo no `conta-bar`**: se a cobertura de `packages/split-core` cair para `88%`, `check_coverage.py` falha o check `ci / test` e bloqueia o merge.

### 10. Policy-Gate e Política de Autonomia (`autonomy-policy.yml`)
- **O que é**: o cérebro de governança da fábrica (**policy-as-code**). Um arquivo YAML define os 4 **risk tiers** (`low`, `medium`, `high`, `critical`), as regras de caminho (`path_rules`), a **via rápida** (`fast_lane`, exclusiva de `low` com issue + spec curta), a matriz etapa × risco (`auto` ou `human`) e o teto de retentativas (`max_retries: 2`). O script `policy.py` é executado pelo `reusable-policy-gate.yml` lendo a política **sempre da branch base (`main`)** — nunca da branch do PR — e é **fail-closed** (se a política sumir ou estiver inválida, exige `human`).
- **Onde fica**: [`.factory/autonomy-policy.yml`](../../.factory/autonomy-policy.yml), `.factory/scripts/policy.py` e [`.github/workflows/reusable-policy-gate.yml`](../../.github/workflows/reusable-policy-gate.yml).
- **Quem usa**: GitHub Actions em todo Pull Request (e você pode rodar `policy.py` localmente para testar).
- **Nota sobre PRs de plano**: na implementação real, se um PR mexer em arquivos fora de `specs/`, não existe um check separado de erro no CI — o `policy-gate` classifica a etapa como `merge_review` (exigindo aprovação humana para `medium`/`high`/`critical`), e a verificação de escopo fica com o `reviewer` e o humano.
- **Exemplo no `conta-bar`**: corrigir `"Taxa de servico"` em `apps/web/messages/pt-BR.json` com issue e spec curta → `low` / `fast` / `auto`; alterar a taxa de 10% em `packages/split-core/` → `high` / `normal` / `human`.

### 11. Environments (`factory-approval` e `production-sim`)
- **O que é**: portões de aprovação humana no GitHub Actions ([Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)):
  - **`factory-approval`**: acionado pelo `policy-gate` sempre que a decisão for `human` (com `enforce: true`). Aceita qualquer branch.
  - **`production-sim`**: acionado pelo deploy simulado (com `dry-run: false`). Configurado ao vivo para aceitar **apenas a branch `main`**.
- **Por que um environment, e não uma aprovação de PR?** Num repositório de **uma pessoa só**, exigir aprovação de Pull Request trava o próprio dono, porque o GitHub não permite aprovar o PR que você mesmo abriu. Já num **environment**, quem disparou o job pode aprová-lo desde que **Prevent self-reviews** esteja desligado (`prevent_self_review: false`). Por isso o ruleset pede `0` aprovações de PR e o `policy-gate` delega o gate humano ao `factory-approval`.
- **Onde fica**: configuração remota do GitHub em **Settings → Environments** (provisionada por `scripts/setup-github.py`).
- **Quem usa**: revisor humano (até 6 revisores; basta 1 aprovar; `prevent_self_review: false` para o dono aprovar o próprio job num repo solo).
- **Exemplo no `conta-bar`**: um PR alterando `packages/split-core/` pausa no `factory-approval` esperando você clicar em **Review deployments → Approve and deploy**.

### 12. Deploy Simulado com GitHub Release (`reusable-deploy.yml`)
- **O que é**: workflow reutilizável em dois jobs — `build` (só leitura: compila, valida caminhos contra escape/symlinks, gera `SHA256SUMS` e notas em Markdown com `release_prep.py`) e `release` (`permissions: contents: write` só aqui, atrás do environment `production-sim`: confere `sha256sum -c` e cria um **GitHub Release** com `gh release create`). Não hospeda site real na nuvem.
- **Onde fica**: [`.github/workflows/reusable-deploy.yml`](../../.github/workflows/reusable-deploy.yml) e `.github/scripts/release_prep.py`.
- **Quem usa**: acionado após merge na `main` nos apps consumidores (`dry-run: false`); no próprio template roda com `dry-run: true` (o job `release` é pulado).
- **Exemplo no `conta-bar`**: após o merge na `main`, o job `deploy / release` pausa em `production-sim`; depois do seu clique em **Approve and deploy**, nasce o Release `v0.0.0-sim.<data>.<sha7>` (ou `v1.0.0`) na aba **Releases**.

### 13. Traces e Branch `factory-data` (`reusable-trace.yml`)
- **O que é**: sistema de observabilidade estruturada. Cada reusable workflow grava um JSON validado contra o **JSON Schema** (`.factory/trace.schema.json`) usando `write_trace.py`. Ao final do run, `reusable-trace.yml` junta os traces (`collect`), consulta a API de aprovações (`/actions/runs/{run_id}/approvals`) para descobrir quem aprovou cada environment, responde às **4 perguntas** (quem pediu, o que o agente fez, qual gate passou, quem aprovou) no Job Summary, atualiza um **comentário sticky** (um único comentário fixo atualizado a cada push) no PR (`comment`) e arquiva os JSONs na branch órfã **`factory-data`** (`publish`) — porque artifacts, logs, checks e runs do GitHub Actions expiram em **90 dias** por padrão (máximo em repo público; [GitHub Changelog](https://github.blog/changelog/2026-07-17-actions-retention-will-cover-checks-workflow-runs-and-statuses/)).
- **Onde fica**: [`.factory/trace.schema.json`](../../.factory/trace.schema.json), `.factory/scripts/write_trace.py`, `.factory/scripts/publish_traces.py` e [`.github/workflows/reusable-trace.yml`](../../.github/workflows/reusable-trace.yml).
- **Quem usa**: GitHub Actions automaticamente ao final de cada run. **Decisão do mantenedor (A21)**: no próprio repositório template (`.github/workflows/ci.yml`), `comment: false` e `publish: false` ficam desligados de propósito (os traces ficam no Job Summary e no artifact `factory-traces`, sem comentar em PRs nem criar `factory-data` no modelo); nos apps consumidores (como o `conta-bar`, via [`docs/exemplos/factory-consumidor.yml`](../exemplos/factory-consumidor.yml)), ambos vêm ligados (`comment: true`, `publish: true`).
- **Exemplo no `conta-bar`**: meses depois do PR #12, você abre a branch `factory-data` e vê exatamente quem pediu, quais testes passaram e que `@KleberSouza` aprovou no `factory-approval`.

### 14. Executor Configurável (`.factory/executor.yml`)
- **O que é**: arquivo de 1 linha ativa (`executor: local`) que desacopla *onde* o agente trabalha do restante da linha de montagem. Hoje é `local` (VS Code ou Copilot CLI na sua máquina); `copilot-cloud` e `cursor-cloud` ficam previstos como opções futuras.
- **Onde fica**: [`.factory/executor.yml`](../../.factory/executor.yml).
- **Quem usa**: humanos e documentação da equipe para saber onde executar as etapas de agente.
- **Exemplo no `conta-bar`**: você trabalha hoje com `executor: local`; se no futuro migrar para `copilot-cloud`, os workflows de CI, policy-gate, deploy e traces continuam idênticos.

---

## 3. Camadas de defesa (*Defense in Depth*)

Nenhuma proteção isolada é perfeita. A fábrica empilha **7 camadas independentes** (modelo do queijo suíço): se uma falha ou é contornada, a próxima barra o problema no servidor do GitHub.

| Camada | Recurso | Onde age | O que impede | Limitação conhecida |
|---|---|---|---|---|
| **1. Allowlist de ferramentas** | `tools` em `.github/agents/*.agent.md` | Sessão do agente | `reviewer` editar código; `planner` rodar comandos de terminal | Não restringe *qual pasta* um agente com `edit` pode tocar |
| **2. Hook `preToolUse`** | `.github/hooks/guard.json` + `guard.py` | Máquina do agente (VS Code harness Copilot em Preview, Copilot CLI e cloud agent) | Edição em 8 caminhos críticos (incl. URIs `file://`) e comandos perigosos (`push --force`, `rm -rf /`, `vscode/runInTerminal`, etc.) | Exige pasta confiável (*Workspace Trust* + `chat.useHooks: true` nas User settings no VS Code; `trustedFolders` no CLI); não suporta harness Local; timeout (10s) é *fail-open*; filtro de shell é heurística, não sandbox |
| **3. `CODEOWNERS`** | `.github/CODEOWNERS` (da branch base) | Abertura de PR no GitHub | Garante visibilidade e pede review automático em caminhos críticos | Com `require_code_owner_review: false`, não trava o merge sozinho |
| **4. Ruleset da `main`** | `main-protection` (Settings → Rulesets) | **Servidor do GitHub** | Push direto na `main`, force-push, exclusão da `main` e merge sem `ci / test` | Com `0` aprovações de PR (repo solo), depende do `policy-gate` para travas humanas |
| **5. CI e cobertura** | `reusable-ci.yml` + `check_coverage.py` | **Servidor do GitHub** | Código com testes falhando, erro de lint ou cobertura abaixo de 90% / 70% | Só verifica o que tem teste automatizado |
| **6. Policy-gate + `factory-approval`** | `reusable-policy-gate.yml` + `autonomy-policy.yml` (da `main`) | **Servidor do GitHub** | Merge sem aprovação humana em risco `medium`/`high`/`critical`, via rápida sem contrato/spec ou após 2 falhas seguidas (`max_retries`) | No próprio template está em `enforce: false` (*report-only*); nos apps usa `enforce: true` |
| **7. Hard gate de deploy + permissões mínimas** | `reusable-deploy.yml` + `production-sim` + `permissions` | **Servidor do GitHub** | Publicação de Release sem clique humano (**Approve and deploy**) ou com permissões excessivas no `build` | *Required reviewers* exigem repositório **público** nos planos Free, Pro e Team |

---

## 4. Tabela de *Reusable Workflows*

Todos os workflows reutilizáveis ficam diretamente em `.github/workflows/` (o GitHub não permite subpastas). O nome do status check que aparece no Pull Request segue sempre o padrão **`<id do job no caller> / <nome do job no reusable>`**.

| Reusable workflow | Principais `inputs` | Outputs | Jobs internos | Nome do check (com id padrão no caller) | Permissões exigidas no job caller |
|---|---|---|---|---|---|
| **`reusable-ci.yml`** | `node-version-file`, `python-version`, `install-command`, `lint-command`, `test-command`, `contract-command`, `coverage-file`, `coverage-core-path`, `coverage-core-min` (`90`), `coverage-default-min` (`70`), `artifact-name` | `result`, `coverage`, `core-coverage` | `test`, `contract` (se `contract-command` preenchido) | **`ci / test`** *(required)*, **`ci / contract`** | `contents: read` |
| **`reusable-policy-gate.yml`** | `policy-path` (`.factory/autonomy-policy.yml`), `stage`, `ci-workflow` (`ci.yml`), `ci-result`, `approval-environment` (`factory-approval`), `enforce` (default `true`; template usa `false`), `python-version` | `decision`, `tier`, `lane`, `stage` | `evaluate`, `human-approval` (se `enforce && human`), `gate` | `policy-gate / evaluate`, `policy-gate / human-approval`, **`policy-gate / gate`** *(required nos apps)* | `contents: read`, `pull-requests: read`, `actions: read` |
| **`reusable-deploy.yml`** | `build-command` *(obrigatório)*, `install-command`, `artifacts-dir` (`dist`), `artifact-patterns` (`**/*`), `node-version-file`, `python-version`, `version`, `environment` (`production-sim`), `dry-run` (default `true`; apps usam `false`) | `version`, `release-url` | `build`, `release` (se `should_release == true`) | `deploy / build`, `deploy / release` *(no template: `deploy-dry-run / build` e `deploy-dry-run / release`)* | `contents: write` *(o job `build` restringe de volta para `contents: read`)* |
| **`reusable-trace.yml`** | `comment` (default `true`; template usa `false`), `publish` (default `true`; template usa `false`), `data-branch` (`factory-data`), `retention-days` (`90`) | *(sem outputs de workflow)* | `collect`, `comment` (se `comment && PR`), `publish` (se `publish`) | `traces / collect`, `traces / comment`, `traces / publish` | `contents: write`, `pull-requests: write`, `actions: read` *(cada job interno usa só o mínimo)* |

> **Regra importante de permissões**: um reusable workflow só pode **manter ou reduzir** as permissões do workflow chamador — nunca elevar ([Reuse workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)). Por isso o caller mantém `contents: read` no topo e concede escrita apenas no job específico que chama `reusable-deploy.yml` ou `reusable-trace.yml`.

---

## 5. Mapa completo de arquivos

Árvore completa comentada do repositório na base `v1`:

```text
github-fabrica-template/
├── README.md                          # porta de entrada curta, status da base v1 e links
├── AGENTS.md                          # regras gerais para qualquer agente de IA
├── .coveragerc                        # escopo do coverage.py (scripts + policy + traces; exclui tests/)
├── .gitignore                         # ignora artefatos Python e .factory/local-traces/
├── .factory/
│   ├── autonomy-policy.yml            # política de autonomia versionada (policy-as-code)
│   ├── executor.yml                   # quem executa as etapas (local)
│   ├── trace.schema.json              # JSON Schema (draft 2020-12) do registro de trace
│   └── scripts/
│       ├── policy.py                  # avaliador determinístico da política (fail-closed)
│       ├── write_trace.py             # gera, redige segredos e valida traces por etapa
│       └── publish_traces.py          # merge, approvals API, 4 perguntas, Markdown e stage-publish
├── .specify/                          # gerado por specify init
│   ├── memory/constitution.md         # constitution com os 10 princípios da fábrica
│   ├── templates/                     # modelos de spec, plan, tasks e checklist
│   ├── workflows/speckit/workflow.yml # workflow base do spec-kit
│   └── scripts/                       # scripts auxiliares do spec-kit
├── .github/
│   ├── actionlint.yaml                # ignora falso positivo de job.workflow_repository/sha
│   ├── CODEOWNERS                     # donos dos caminhos críticos da fábrica
│   ├── copilot-instructions.md        # instruções repo-wide para o Copilot
│   ├── dependabot.yml                 # atualização semanal agrupada das GitHub Actions
│   ├── hooks/
│   │   ├── guard.json                 # hook preToolUse (VS Code harness Copilot, CLI e cloud agent)
│   │   ├── audit.json                 # hook sessionStart/postToolUse/postToolUseFailure (auditoria local)
│   │   └── scripts/
│   │       ├── guard.py               # bloqueia caminhos críticos e shell perigoso (fail-closed)
│   │       └── audit.py               # grava JSONL em .factory/local-traces/ (fail-open, exit 0)
│   ├── scripts/
│   │   ├── check_coverage.py          # gate de cobertura de linhas (Istanbul + coverage.py)
│   │   └── release_prep.py            # prepara versão SemVer, checksums SHA-256 e notas de release
│   ├── workflows/
│   │   ├── reusable-ci.yml            # workflow reutilizável genérico de CI (+ trace ci)
│   │   ├── reusable-policy-gate.yml   # workflow reutilizável do policy-gate (+ trace policy_gate)
│   │   ├── reusable-deploy.yml        # workflow reutilizável de deploy simulado (+ trace deploy_*)
│   │   ├── reusable-trace.yml         # workflow reutilizável de observabilidade (summary, PR e factory-data)
│   │   └── ci.yml                     # caller do template (ci, policy-gate, deploy-dry-run, traces, lint)
│   ├── rulesets/
│   │   └── main-protection.json       # ruleset da branch main (0 aprovações + ci / test)
│   ├── instructions/
│   │   ├── tests.instructions.md             # instruções path-specific (applyTo) para testes
│   │   └── speckit-fallback.instructions.md  # fallback de /speckit-* na IDE para Copilot Free
│   ├── ISSUE_TEMPLATE/
│   │   ├── task-contract.yml          # formulário obrigatório de Contrato de Tarefa
│   │   └── config.yml                 # configuração do issue chooser
│   ├── pull_request_template.md       # template de PR com seções de contrato
│   ├── agents/                        # apenas os 3 custom agents da fábrica
│   │   ├── planner.agent.md           # spec, plano e tasks em specs/ (sem execute)
│   │   ├── implementer.agent.md       # código e testes a partir do plano/spec curta
│   │   └── reviewer.agent.md          # revisão somente leitura (sem edit/execute)
│   └── skills/                        # 9 Agent Skills do spec-kit (disable-model-invocation: true)
│       ├── speckit-analyze/SKILL.md
│       ├── speckit-checklist/SKILL.md
│       ├── speckit-clarify/SKILL.md
│       ├── speckit-constitution/SKILL.md
│       ├── speckit-converge/SKILL.md
│       ├── speckit-implement/SKILL.md
│       ├── speckit-plan/SKILL.md
│       ├── speckit-specify/SKILL.md
│       └── speckit-tasks/SKILL.md
├── scripts/
│   └── setup-github.py                # aplica ruleset (ci / test) e environments via gh api
├── tests/
│   ├── ci/
│   │   ├── test_check_coverage.py     # testes unitários do gate de cobertura
│   │   └── test_release_prep.py       # testes unitários do preparador de release
│   ├── factory/
│   │   ├── test_policy.py             # testes unitários do avaliador de política
│   │   ├── test_write_trace.py        # testes unitários de schema, redact e write_trace.py
│   │   └── test_publish_traces.py     # testes unitários de merge, approvals, sticky e stage-publish
│   ├── hooks/
│   │   ├── test_guard.py              # testes unitários do hook guard
│   │   └── test_audit.py              # testes unitários do hook de auditoria local
│   └── scripts/
│       └── test_setup_github.py       # testes unitários do setup-github.py
└── docs/
    ├── pin-sha.md                     # guia de pinning por SHA completo vs. @v1
    ├── guia/                          # guia principal da base v1
    │   ├── README.md                  # índice do guia e fontes oficiais
    │   ├── 01-visao-geral.md          # visão geral, conta-bar e pré-requisitos
    │   ├── 02-arquitetura.md          # você está aqui
    │   ├── 03-fluxos.md               # 5 fluxos de trabalho com diagramas
    │   ├── 04-como-usar.md            # roteiro prático em 13 passos
    │   ├── 05-solucao-de-problemas.md # diagnóstico rápido de erros comuns
    │   ├── 06-mapa-gh600.md           # mapa de domínios D1–D6 do exame GH-600
    │   ├── 07-compatibilidade.md      # matriz plano × superfície × recurso (com fontes)
    │   └── glossario.md               # glossário com 65 termos técnicos
    ├── exemplos/
    │   ├── ci-consumidor.yml          # exemplo de caller só de CI
    │   ├── policy-gate-consumidor.yml # exemplo de caller CI + policy-gate (enforce: true)
    │   ├── deploy-consumidor.yml      # exemplo de caller CI + deploy simulado (dry-run: false)
    │   └── factory-consumidor.yml     # caller completo: CI + policy-gate + deploy + traces
    └── etapas/
        ├── README.md                  # índice das etapas t0.1–t0.8 e roteiro do app (a1–a7)
        ├── t0.1-esqueleto.md          # lição da etapa 1
        ├── t0.2-contratos.md          # lição da etapa 2
        ├── t0.3-agentes.md            # lição da etapa 3
        ├── t0.3.1-skills.md           # lição da etapa corretiva 3.1 (Agent Skills)
        ├── t0.4-guardrails.md         # lição da etapa 4 (guardrails)
        ├── t0.5-ci.md                 # lição da etapa 5 (CI reutilizável e cobertura)
        ├── t0.6-politica.md           # lição da etapa 6 (política de autonomia e policy-gate)
        ├── t0.7-deploy.md             # lição da etapa 7 (deploy simulado e GitHub Release)
        └── t0.8-traces.md             # lição da etapa 8 (observabilidade, traces e factory-data)
```

---

## Resumo

- A fábrica combina **14 componentes** organizados em contrato, especificação, agentes, guardrails locais, proteção de servidor, automação reutilizável e observabilidade duradoura.
- As **7 camadas de defesa** evitam que um erro ou comando indevido do agente chegue à `main` ou a um Release sem aprovação.
- Os 4 *reusable workflows* geram checks previsíveis no formato `<job do caller> / <job do reusable>` (ex.: `ci / test` e `policy-gate / gate`), e o mapa de arquivos acima serve de referência rápida para localizar cada peça.

**Próximo passo**: veja esses componentes em movimento no capítulo **[03 — Fluxos de trabalho](03-fluxos.md)**.
