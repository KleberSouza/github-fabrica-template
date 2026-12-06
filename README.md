# github-fabrica-template

**Fábrica de Agentes de IA para desenvolvimento spec-driven com GitHub Copilot**

> Template base para construir aplicações com agentes de IA, contratos escritos, gates de qualidade e pipelines automatizados. Material de estudo para o exame GitHub GH-600.

---

## 📖 O que é esta fábrica?

Imagine uma fábrica de carros. Existe a **planta da fábrica** (a linha de montagem, as fichas técnicas, os inspetores de qualidade) e existe o **carro** que sai dela. Aqui é a mesma ideia:

- **Este repositório (`github-fabrica-template`)** = a planta da fábrica
- **O app que você cria a partir dele** = o carro (exemplo: `github-fabrica-template-conta-bar`)

A fábrica organiza o trabalho de agentes de IA em etapas claras, com **contratos escritos** (o que entra, o que sai, como saber que ficou pronto), **gates de qualidade** (pontos onde o trabalho só passa se atender os critérios), **pipelines de CI/CD** (testes, lint, build e deploy automatizados) e **observabilidade** (você consegue responder, depois, o que aconteceu e por quê).

### Por que "fábrica"?

Porque ela tem **duas formas de reaproveitamento**:

1. **Copiado uma vez**: Quando você cria um app novo a partir deste template, ele recebe todos os arquivos (agentes, instruções, hooks, templates, política, executor). Ajustes no template não chegam automaticamente ao app — você precisa copiar de novo ou abrir um PR de sincronização.

2. **Chamado sempre**: Os pipelines de CI/CD ficam em **reusable workflows** (arquivos YAML reutilizáveis). O app chama esses workflows com `@v1` (uma tag de versão). Quando você corrige o template e republica a tag, **todos os apps passam a usar a correção** sem precisar mudar nada.

### Onde o agente trabalha?

O **executor** (quem executa as etapas de agente) é **configurável**. Neste laboratório, o executor é `local`: você usa o **VS Code** (agent mode) ou o **Copilot CLI**, ambos incluídos no **Copilot Free**. No futuro, o executor pode ser `copilot-cloud` (Copilot in the cloud, que exige plano pago) ou `cursor-cloud` (agentes na nuvem do Cursor). O pipeline é o mesmo; muda só onde o agente roda.

---

## 🏗️ Arquitetura: dois repositórios

Este laboratório tem **dois repositórios públicos** na sua conta pessoal:

| Repositório | O que é | Para quê |
|-------------|---------|----------|
| **`github-fabrica-template`** | Template base | A planta da fábrica: agentes, instruções, hooks, templates, política, workflows reutilizáveis |
| **`github-fabrica-template-conta-bar`** | App de exemplo | O primeiro "carro": aplicação real que divide a conta de um bar entre amigos |

### Por que públicos?

Ambos são públicos porque, segundo a documentação oficial do GitHub, os **required reviewers** dos environments (gates humanos) estão disponíveis **apenas em repositórios públicos** nos planos **Free, Pro e Team** (em repositórios privados, exigem Enterprise). Além disso, o laboratório pode ser usado como material de ensino.

### Como criar um app a partir do template

1. No GitHub, vá ao repositório `github-fabrica-template`
2. Clique em **Use this template** → **Create a new repository**
3. Nomeie o novo repositório (ex.: `github-fabrica-template-conta-bar`)
4. Clone o novo repositório na sua máquina:
   ```bash
   gh repo clone SEU-USUARIO/github-fabrica-template-conta-bar
   cd github-fabrica-template-conta-bar
   ```
5. Configure o executor no arquivo `.factory/executor.yml` (já vem como `local`)
6. Importe o ruleset da branch `main` (ver documentação de cada etapa)
7. Crie os environments `factory-approval` e `production-sim` em Settings
8. Abra sua primeira issue usando o template **Contrato de tarefa**

---

## 🗺️ Mapa das etapas de implementação

A fábrica é implementada **incrementalmente**, etapa por etapa. Cada etapa termina com uma **git tag** (etiqueta de versão), para você poder voltar e ver exatamente como estava naquele ponto.

### Etapas do template (t0.1 a t0.8)

| Tag | Status | O que entrega | Como validar |
|-----|--------|---------------|--------------|
| **`t0.1-esqueleto`** | ✅ Entregue | README, AGENTS.md, `specify init` com `--skills --no-model-invocation` | 9 skills do spec-kit em `.github/skills/`; `/speckit` no chat do VS Code e `/skills list` no Copilot CLI |
| **`t0.2-contratos`** | ✅ Entregue | Issue form, PR template, constitution base | Abrir uma issue de teste |
| **`t0.3-agentes`** | ✅ Entregue | 3 custom agents (planner, implementer, reviewer), instruções, `executor.yml` = local | O reviewer não consegue editar; 3 agentes no dropdown do VS Code; handoff planner → implementer só funciona no harness Local (deprecado; no harness Copilot a troca é manual) |
| **`t0.3.1-skills`** | ✅ Entregue | Migração do spec-kit de prompt files para Agent Skills (`.github/skills/speckit-*/SKILL.md`, `disable-model-invocation: true`) | `/speckit` aparece no chat do VS Code; `Chat: Open Customizations` → **Skills** lista 9 skills; no CLI `/skills list` |
| **`t0.4-guardrails`** | 🟡 Em PR | Hook guard (`preToolUse`), CODEOWNERS, ruleset JSON (0 aprovações), environments e script de setup (`scripts/setup-github.py`) | `uvx --with pytest pytest tests/hooks tests/scripts -q`; teste manual do hook no Copilot CLI em pasta descartável |
| **`t0.5-ci`** | 🟡 Em PR | `reusable-ci.yml`, `check_coverage.py` (90%/70%), `ci.yml` + `actionlint`, `dependabot.yml`, `docs/exemplos/ci-consumidor.yml`, `docs/pin-sha.md` e ruleset/setup com `ci / test` | `uvx --with pytest --with coverage coverage run --branch -m pytest tests -q && coverage json -o coverage.json`; `actionlint`; check `ci / test` verde no PR e chamada cross-repo via `@v1` |
| **`t0.6-politica`** | 🟡 Em PR | Política `.factory/autonomy-policy.yml`, avaliador `.factory/scripts/policy.py`, via rápida, `reusable-policy-gate.yml` (*report-only* no template) e `docs/exemplos/policy-gate-consumidor.yml` | `uvx --with pytest --with coverage --with pyyaml==6.0.4 coverage run --branch -m pytest tests -q`; `actionlint`; cenários A, B e C locais e no Job Summary do PR |
| **`t0.7-deploy`** | 🟡 Em PR | `reusable-deploy.yml`, `release_prep.py` (SemVer, `SHA256SUMS`, notas), `deploy-dry-run` no template e `docs/exemplos/deploy-consumidor.yml` | `pytest tests/ci/test_release_prep.py`, `actionlint`, `deploy-dry-run / build` verde e `deploy-dry-run / release` pulado no PR; nos apps, Release só nasce após Approve and deploy no `production-sim` |
| **`t0.8-traces`** | ⬜ Pendente | Scripts Python, artifact, comentário no PR e publicação na branch `factory-data` | As 4 perguntas respondidas num PR; o trace permanece na branch depois |

> **Aviso verificado em 5 dez 2026 (pendência resolvida na `t0.3.1-skills`)**: a migração dos antigos prompt files do spec-kit foi **resolvida** na etapa corretiva [`t0.3.1-skills`](docs/etapas/t0.3.1-skills.md) — os 9 comandos agora são **Agent Skills** em `.github/skills/speckit-*/SKILL.md`, compatíveis com o harness **Copilot** (padrão no VS Code desde a versão 1.143) e com o Copilot CLI. O aviso sobre **`handoffs` continua válido**: eles só funcionam no harness **Local**, deprecado e com remoção prevista para fevereiro de 2027 (no harness Copilot e no CLI a troca de agente é manual). Detalhes em [`docs/etapas/t0.3-agentes.md`](docs/etapas/t0.3-agentes.md) e [`docs/etapas/t0.3.1-skills.md`](docs/etapas/t0.3.1-skills.md).

### Etapas do app (a1 a a7)

Depois que o template está pronto, você cria o app `conta-bar` e o faz passar pela linha de montagem:

| Tag | O que entrega | Como validar |
|-----|---------------|--------------|
| **`a1-constitution`** | App criado do template; constitution do app | Mudança na constitution passa pelo `factory-approval` |
| **`a2-spec`** | `specify` + `clarify` da conta do bar | Spec aprovada no `factory-approval` |
| **`a3-plano`** | `plan`, `tasks`, `analyze`; PR de plano | Plano na main depois do environment |
| **`a4-split-core`** | Cálculo e testes no executor local (`implement` fase 1) | Testes: soma 149,60, taxa sobre o couvert, R$ 50,00 / 3 em ordem alfabética |
| **`a5-api-db`** | NestJS + migrations Supabase, ainda no executor local | Teste de contrato verde |
| **`a6-web`** | Tela Next.js | Exemplo Ana, Bruno e Carla na tela, com totais 51,70 / 51,70 / 46,20 |
| **`a7-release`** | Deploy simulado: build + GitHub Release aprovado | Release visível na aba Releases |

### Tag final

- **`t1.0`**: Ajustes aprendidos com o app + republicação da tag `v1`

---

## 🛠️ Pré-requisitos

### O que você precisa instalar

| Ferramenta | Para quê | Incluído no Copilot Free? |
|------------|----------|---------------------------|
| **GitHub Copilot** | Agent mode, CLI, skills do spec-kit | ✅ Sim (ressalva: skills em IDEs podem não estar no Free; CLI incluído em todos os planos) |
| **VS Code** + extensão GitHub Copilot | Agent mode e custom agents (handoffs só no harness Local, deprecado) | ✅ Sim |
| **Copilot CLI** | `specify workflow run` e hooks com garantia oficial | ✅ Sim |
| **Python 3.11+** e **uv** | spec-kit, scripts da fábrica (política e traces), hook guard (`guard.py`, só biblioteca padrão) e testes (`uvx --with pytest`) | ➖ Precisa instalar |
| **Node.js** (versão LTS) | Next.js e NestJS (para o app `conta-bar`) | ➖ Precisa instalar |
| **Docker** e **Supabase CLI** | Postgres local, migrations e seed | ➖ Precisa instalar |
| **gh** (GitHub CLI) e **git** | Criar repos, importar ruleset, abrir PRs, ver runs | ➖ Precisa instalar |

### Comandos de instalação

```bash
# Python e uv (gerenciador de pacotes)
curl -LsSf https://astral.sh/uv/install.sh | sh

# spec-kit CLI
uv tool install specify-cli

# Node.js (use o instalador oficial ou nvm)
# https://nodejs.org/

# Docker Desktop
# https://www.docker.com/products/docker-desktop/

# Supabase CLI
brew install supabase/tap/supabase  # macOS
# ou siga https://supabase.com/docs/guides/cli

# GitHub CLI
brew install gh  # macOS
# ou siga https://cli.github.com/
```

### Sobre o Copilot Free e planos educacionais

O **Copilot Free** inclui:
- ✅ **Agent mode** no editor (planeje, edite arquivos, rode comandos)
- ✅ **Copilot CLI** e **Copilot app** (*"All plans include Copilot CLI and the Copilot app"*) — no CLI, os hooks têm garantia oficial de disparar e as docs consultadas não registram restrição de plano para skills (não confirmado em conta Free)
- ✅ **MCP** (Model Context Protocol, para ligar ferramentas e dados externos)
- ✅ **Instruções personalizadas** (`copilot-instructions.md`, `*.instructions.md`) e **custom agents** (`.github/agents/*.agent.md`)

**Ressalva importante sobre Agent Skills no VS Code**:
- ❌ Pela página de planos do GitHub, *"Copilot Chat skills in IDEs"* **não está disponível no Copilot Free** (a doc marca só o Free como sem esse recurso; Student, Pro, Pro+ e Max aparecem sem essa restrição).
- ⚠️ A matriz de recursos lista *"Agent skills"* (✓ no VS Code e Visual Studio, P (preview) no JetBrains) sem distinguir planos. Presumimos que seja o mesmo recurso, mas a documentação não afirma isso literalmente e **não foi testado numa conta Free**. Por isso, no VS Code com Copilot Free os skills em `.github/skills/` podem não carregar; nesse caso, o **Copilot CLI** (incluído em todos os planos) é a alternativa local documentada.
- ❌ O Copilot Free também **não inclui** Copilot in the cloud (cloud agent), resumos de PR nem escolha manual de modelo.

**Fontes**: [Plans for GitHub Copilot](https://docs.github.com/en/copilot/get-started/plans) e [Copilot feature matrix](https://docs.github.com/en/copilot/reference/copilot-feature-matrix)

> **Planos gratuitos para estudantes e professores**: estudantes verificados têm acesso gratuito ao **Copilot Student** (a doc não marca restrição de skills nesse plano), e professores verificados (assim como mantenedores de projetos open source populares) podem ser elegíveis ao **Copilot Pro** gratuito. Veja https://docs.github.com/en/copilot/get-started/plans.

---

## 🎯 Fluxo de trabalho: da issue ao deploy

```mermaid
flowchart TD
    I[Issue com contrato] --> C[constitution]
    C --> S[specify]
    S -->|risco low: via rápida| IM[implement + converge<br/>executor local]
    S -->|risco medium/high/critical| CL[clarify]
    CL --> G1{Gate: spec<br/>factory-approval}
    G1 -->|aprovada| P[plan]
    P --> G2{Gate: plan<br/>factory-approval}
    G2 -->|aprovado| T[tasks + analyze]
    T --> MP[merge do PR de plano]
    MP --> IM
    IM --> CI[CI + policy-gate]
    CI --> R{Review<br/>factory-approval se human}
    R --> M[merge]
    M --> D{Deploy: build + Release<br/>production-sim}
    G1 -->|ajustar| S
    G2 -->|ajustar| P
    R -->|pedir mudanças| IM
```

### O que acontece em cada etapa

1. **Issue com contrato**: Você abre uma issue usando o formulário **Contrato de tarefa**, preenchendo Inputs, Outputs, Success criteria, Out of scope e Risk tier.

2. **Constitution**: O agente `planner` propõe os princípios do projeto (ex.: valores sempre em centavos inteiros, TDD obrigatório no cálculo). Um humano aprova via environment `factory-approval`.

3. **Specify**: O agente escreve a especificação (o quê e por quê, sem falar de tecnologia).
   - **Via rápida** (risco `low`): spec curta, sem `clarify`, `plan` completo nem `tasks`. O agente vai direto para o `implement`.
   - **Fluxo completo** (risco `medium`, `high` ou `critical`): passa por `clarify`, `plan` e `tasks`.

4. **Clarify** (só no fluxo completo): O agente faz até 5 perguntas sobre pontos ambíguos. Você responde, e as respostas voltam para a spec.

5. **Plan** (só no fluxo completo): Como construir: stack, arquitetura, modelo de dados e contratos de API. Precisa de aprovação humana via `factory-approval`.

6. **Tasks** (só no fluxo completo): Lista de tarefas pequenas, em ordem de dependência.

7. **Analyze** (só no fluxo completo): Auditoria de leitura que cruza spec, plan e tasks procurando lacunas e contradições.

8. **Implement + converge**: O agente `implementer` executa as tarefas no **executor local** (VS Code ou Copilot CLI). Depois, o `converge` confere se o código cobre tudo. Você abre o PR a partir da sua máquina.

9. **CI + policy-gate**: Testes, lint, build e cobertura rodam no GitHub Actions. O `policy-gate` verifica se a qualidade passou e se o gate humano é necessário. Se for, o job usa o environment `factory-approval` e espera você clicar em **Approve**.

10. **Review**: O agente `reviewer` confere o PR contra os Success criteria. Se a política exigir gate humano, você aprova via `factory-approval`.

11. **Merge**: Com os checks verdes e o policy-gate verde, você faz o merge (ou liga o auto-merge).

12. **Deploy**: Build + GitHub Release. Sempre passa pelo environment `production-sim` com required reviewers (você clica em **Approve and deploy**).

---

## 📚 Conceitos importantes

### O que é spec-driven development (SDD)?

Desenvolver a partir de uma **especificação escrita e aprovada**, que vira plano, tarefas e código. É o oposto de "começar a codar e ver no que dá". Aqui, você sabe, **antes de escrever uma linha de código**, o que conta como pronto.

### O que é um custom agent?

Um perfil de agente escrito num arquivo `.agent.md`: um cabeçalho YAML (nome, descrição, **ferramentas permitidas**) e, abaixo dele, instruções em Markdown. É como o crachá e a descrição de cargo de um funcionário.

Nesta fábrica temos três agentes:

| Agente | Missão | Pode fazer | Não pode fazer |
|--------|--------|------------|----------------|
| **planner** | Escrever spec, plano e tarefas (ou só a spec curta, na via rápida) | Ler, buscar, editar arquivos em `specs/` | Rodar comandos; escrever fora de `specs/` |
| **implementer** | Código e testes a partir do plano aprovado (ou da spec curta) | Ler, buscar, editar, executar comandos | Mexer em `.github/`, `.factory/`, constitution |
| **reviewer** | Conferir o PR contra os Success criteria | Ler, buscar, MCP do GitHub (só leitura) | Editar qualquer arquivo |

### O que são guardrails?

São as **grades de proteção** da estrada: não dirigem por você, mas impedem que o carro caia no barranco. Na fábrica:

- **Hook `preToolUse`** (Copilot CLI): Barra o agente de editar caminho crítico ou rodar comando perigoso.
- **`tools` allowlist**: O `reviewer` não consegue editar, o `planner` não consegue executar.
- **`permissions` mínimas**: Workflows com só o poder de que precisam.
- **Required checks**: Merge só com testes verdes e policy-gate verde.
- **Environments**: Gates humanos (`factory-approval` para etapas de alto risco, `production-sim` para deploy).

### Por que o gate humano é um environment, não uma aprovação de PR?

Num repositório de **uma pessoa só**, exigir aprovação de pull request trava o próprio dono: o GitHub não deixa você aprovar o PR que você mesmo abriu. Já num **environment**, por padrão, quem disparou o job pode aprovar o próprio job — desde que a opção **Prevent self-reviews** esteja desligada.

Por isso o ruleset deste laboratório pede **zero aprovações de PR**, e o `policy-gate`, quando a decisão é `human`, usa o environment `factory-approval`.

### O que é a via rápida (fast lane)?

Um atalho para **risco low**: contrato da issue + spec curta, sem `clarify`, `analyze`, plano completo nem `tasks`. Você ainda tem um **escrito verificável** (a spec curta), mas não paga o custo do fluxo completo. Exemplo: corrigir um acento na tela.

### Por que `@v1` em vez de fixar o SHA?

No **desenvolvimento**, `@v1` é prático: você corrige o template, move a tag e os apps passam a usar a correção. Na **prova GH-600** (e em produção mais cuidadosa), a referência **mais segura** é o **SHA completo do commit**, porque uma tag pode ser movida para outro commit e o SHA não.

Exemplo:
```yaml
# Desenvolvimento
uses: SEU-USUARIO/github-fabrica-template/.github/workflows/reusable-ci.yml@v1

# Produção (mais seguro)
uses: SEU-USUARIO/github-fabrica-template/.github/workflows/reusable-ci.yml@a1b2c3d4e5f6...
```

**Fonte**: https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows

Ver também: [`docs/pin-sha.md`](docs/pin-sha.md)

---

## 🔐 Observabilidade: as 4 perguntas

Para qualquer PR, a fábrica consegue responder:

1. **Quem pediu?** → Issue + histórico do environment
2. **O que o agente fez?** → Session log (VS Code/CLI) + traces
3. **Qual gate passou?** → Required checks + policy-gate
4. **Quem aprovou?** → Histórico do environment `factory-approval` ou `production-sim`

Os **traces** (rastros estruturados em JSON) são gravados por scripts Python e publicados na branch `factory-data`, que não dispara o pipeline do app. Os artifacts do GitHub Actions expiram em 90 dias por padrão (máximo em repo público), mas a branch não expira.

---

## 🧪 Mapa para o exame GH-600

| Domínio | Peso | Onde a fábrica treina |
|---------|------|----------------------|
| **D1** Prepare agent architecture and SDLC processes | 15-20% | Contratos, fluxo issue → plano → PR → Release, AGENTS.md, instruções, plan-first e via rápida |
| **D2** Implement tool use and environment interaction | 20-25% | `tools`, MCP, hooks no CLI, outputs entre jobs, Supabase local; `copilot-setup-steps.yml` só como estudo / futuro |
| **D3** Manage memory, state, and execution | 10-15% | Estado em arquivos do spec-kit, constitution, pausa e retomada de gates, executor configurável |
| **D4** Perform evaluation, error analysis, and tuning | 15-20% | Testes vindos do contrato, analyze, converge, traces, branch `factory-data`, retries |
| **D5** Orchestrate multi-agent coordination | 15-20% | planner, implementer e reviewer; handoff no VS Code (lab) e, na prova, a limitação do cloud agent |
| **D6** Implement guardrails and accountability | 10-15% | Hook guard, environments, ruleset, permissions, política de autonomia, proteções do cloud agent (estudo) |

**Plano de estudos completo**: https://cursor.com/canvas/store-d99b43c3-e3ce-4940-b5af-1eac58f696fd/89ad2774-0946-4d4f-b4a8-3493a82d1364

---

## ⚠️ Guardrails: o que ainda falta aplicar

Os arquivos da etapa `t0.4-guardrails` estão versionados no repositório, mas o **ruleset** (`.github/rulesets/main-protection.json`) e os **environments** (`factory-approval` e `production-sim`) **ainda NÃO estão aplicados** na configuração remota do GitHub.

**Passo manual do Kleber (após o merge do PR)**:
1. Conferir o plano sem alterar nada: `python3 scripts/setup-github.py --dry-run`
2. Aplicar o ruleset e os environments: `python3 scripts/setup-github.py --apply` (ou importar/criar manualmente pela UI em **Settings > Rules > Rulesets** e **Settings > Environments**)
3. Confirmar em **Settings > Actions > General** que a aprovação de workflows para PRs de forks está ligada e que a execução automática de workflows do cloud agent continua desligada

Detalhes completos em [`docs/etapas/t0.4-guardrails.md`](docs/etapas/t0.4-guardrails.md).

---

## 📂 Estrutura de arquivos (após t0.7)

```
github-fabrica-template/
├── README.md                          # você está aqui
├── AGENTS.md                          # regras gerais para qualquer agente
├── .coveragerc                        # escopo do coverage.py (scripts + policy; exclui tests/)
├── .factory/
│   ├── autonomy-policy.yml            # política de autonomia versionada (policy-as-code)
│   ├── executor.yml                   # quem executa as etapas (local)
│   └── scripts/
│       └── policy.py                  # avaliador determinístico da política (fail-closed)
├── .specify/                          # gerado por specify init
│   ├── memory/constitution.md         # constitution com os 10 princípios da fábrica
│   ├── templates/                     # modelos de spec, plan, tasks e checklist
│   └── scripts/                       # scripts auxiliares do spec-kit
├── .github/
│   ├── actionlint.yaml                # ignora falso positivo de job.workflow_repository/sha
│   ├── CODEOWNERS                     # donos dos caminhos críticos da fábrica
│   ├── copilot-instructions.md        # instruções repo-wide para o Copilot
│   ├── dependabot.yml                 # atualização semanal agrupada das GitHub Actions
│   ├── hooks/
│   │   ├── guard.json                 # hook preToolUse (Copilot CLI e cloud agent)
│   │   └── scripts/
│   │       └── guard.py               # bloqueia caminhos críticos e shell perigoso
│   ├── scripts/
│   │   ├── check_coverage.py          # gate de cobertura de linhas (Istanbul + coverage.py)
│   │   └── release_prep.py            # prepara versão SemVer, checksums SHA-256 e notas de release
│   ├── workflows/
│   │   ├── reusable-ci.yml            # workflow reutilizável genérico de CI (workflow_call)
│   │   ├── reusable-policy-gate.yml   # workflow reutilizável do policy-gate (workflow_call)
│   │   ├── reusable-deploy.yml        # workflow reutilizável de deploy simulado (production-sim)
│   │   └── ci.yml                     # caller do template (ci / test, policy-gate, deploy-dry-run, lint)
│   ├── rulesets/
│   │   └── main-protection.json       # ruleset da branch main (0 aprovações + ci / test)
│   ├── instructions/
│   │   └── tests.instructions.md      # instruções path-specific (applyTo) para testes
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
│   │   └── test_policy.py             # testes unitários do avaliador de política
│   ├── hooks/
│   │   └── test_guard.py              # testes unitários do hook guard
│   └── scripts/
│       └── test_setup_github.py       # testes unitários do setup-github.py
└── docs/
    ├── pin-sha.md                     # guia de pinning por SHA completo vs. @v1
    ├── exemplos/
    │   ├── ci-consumidor.yml          # exemplo de caller de CI para apps consumidores
    │   ├── policy-gate-consumidor.yml # exemplo de caller CI + policy-gate (enforce: true)
    │   └── deploy-consumidor.yml      # exemplo de caller CI + deploy simulado (dry-run: false)
    └── etapas/
        ├── t0.1-esqueleto.md          # lição da etapa 1
        ├── t0.2-contratos.md          # lição da etapa 2
        ├── t0.3-agentes.md            # lição da etapa 3
        ├── t0.3.1-skills.md           # lição da etapa corretiva 3.1 (Agent Skills)
        ├── t0.4-guardrails.md         # lição da etapa 4 (guardrails)
        ├── t0.5-ci.md                 # lição da etapa 5 (CI reutilizável e cobertura)
        ├── t0.6-politica.md           # lição da etapa 6 (política de autonomia e policy-gate)
        └── t0.7-deploy.md             # lição da etapa 7 (deploy simulado e GitHub Release)
```

### O que vem nas etapas seguintes

Na próxima etapa (`t0.8-traces`), você vai adicionar:

- **`.factory/`**: schema e scripts de traces (`write_trace.py`, `publish_traces.py`) e workflow SDD
- **`.github/workflows/`**: reusable workflow de traces (`reusable-trace.yml`) com publicação na branch `factory-data`
- **`docs/`**: walkthrough, ADRs e lição da etapa `t0.8-traces`

**Placeholder para etapas futuras**: Essas pastas e arquivos serão criados na etapa `t0.8-traces`.

---

## 🚀 Próximos passos

1. **Clone este repositório** (ou crie um app a partir dele com **Use this template**)
2. **Instale os pré-requisitos** (Python, uv, Node.js, Docker, etc.)
3. **Leia a lição da etapa atual**: [`docs/etapas/t0.7-deploy.md`](docs/etapas/t0.7-deploy.md)
4. **Valide os testes, a cobertura e os workflows**: rode `uvx --with pytest --with coverage --with pyyaml==6.0.4 coverage run --branch -m pytest tests -q`, confira `check_coverage.py` com `--core-path .github/hooks/scripts,.factory/scripts` e valide com `actionlint`
5. **Continue para a próxima etapa** (`t0.8-traces`: traces em JSON, comentário no PR e publicação na branch `factory-data`)

---

## 📖 Glossário rápido

| Termo | O que é |
|-------|---------|
| **Agente de IA** | Programa com um modelo de IA que decide passos e usa ferramentas (ler arquivo, rodar comando) para cumprir uma tarefa |
| **Agent mode** | Modo do Copilot no editor em que o agente planeja, edita arquivos e roda comandos, com você acompanhando (incluído no Copilot Free) |
| **Template repository** | Repositório marcado como modelo; novos repositórios nascem como cópia dos seus arquivos, sem ligação de histórico |
| **Issue form** | Versão da issue com campos obrigatórios (formulário) |
| **Pull request (PR)** | Pedido para juntar uma branch na `main`; é onde acontecem a revisão e os checks |
| **Reusable workflow** | Workflow que outros workflows chamam como uma função; fica num lugar só |
| **Status check / required check** | Resultado verde ou vermelho no PR; required é o que precisa estar verde para o merge |
| **Ruleset** | Conjunto nomeado de regras de proteção de branches (configuração, não arquivo do repo) |
| **Environment** | Ambiente de destino de um job, com regras de proteção, como required reviewers |
| **Custom agent** | Perfil de agente com papel, instruções e lista de ferramentas permitidas |
| **Hook** | Comando que roda automaticamente em pontos da sessão do agente |
| **Spec-driven development (SDD)** | Desenvolver a partir de uma especificação escrita e aprovada, que vira plano, tarefas e código |
| **Gate** | Portão: ponto em que o fluxo só passa se uma condição for verdadeira ou alguém aprovar |
| **Policy-as-code** | Regras escritas num arquivo versionado que uma automação lê e aplica |
| **Trace** | Rastro estruturado de uma execução, etapa por etapa |

**Glossário completo**: Ver design da fábrica (seção 14)

---

## 📚 Fontes consultadas

- [github/spec-kit](https://github.com/github/spec-kit) (v1.4.8)
- [spec-kit: Copilot integration](https://github.github.com/spec-kit/integrations/copilot.html)
- [spec-kit: Agentic SDD](https://github.github.io/spec-kit/reference/agentic-sdd.html)
- [Plans for GitHub Copilot](https://docs.github.com/en/copilot/get-started/plans)
- [About Agent Skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills)
- [Agent Skills specification (agentskills.io)](https://agentskills.io/specification)
- [Custom agents configuration](https://docs.github.com/en/copilot/reference/custom-agents-configuration)
- [GitHub Copilot hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference)
- [Reuse workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)
- [Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
- [MS Learn: Reliable workflows](https://learn.microsoft.com/pt-br/training/modules/design-agent-architecture-integration/6-reliable-workflows)

---

## 📄 Licença

Este projeto é material educacional para estudo do exame GitHub GH-600. Use, copie, modifique e ensine livremente.

---

**Autor**: Kleber Souza (professor, estudando para o exame GH-600)  
**Versão**: t0.7-deploy (5 dez 2026)
