# AGENTS.md

**Instruções gerais para agentes de IA neste projeto**

> Este arquivo contém regras que **todos os agentes** (Copilot, Claude, Cursor, Gemini) devem seguir ao trabalhar neste repositório. O Copilot lê automaticamente o `AGENTS.md` mais próximo do arquivo em que está trabalhando.

---

## 🎯 Objetivo deste projeto

Este repositório é um **template de fábrica de agentes** para desenvolvimento spec-driven (guiado por especificação). Ele organiza o trabalho de agentes em etapas claras:

1. **Contrato de tarefa** (issue) → o que entra, o que sai, como saber que ficou pronto
2. **Constitution** → os princípios inegociáveis do projeto
3. **Specify** → especificação do requisito (o quê e por quê, sem falar de tecnologia)
4. **Clarify** (opcional, fluxo completo) → perguntas sobre ambiguidades
5. **Plan** (opcional, fluxo completo) → como construir (stack, arquitetura, contratos de API)
6. **Tasks** (opcional, fluxo completo) → lista de tarefas ordenada
7. **Implement + converge** → código e testes
8. **CI + policy-gate** → testes, lint, build e verificação da política
9. **Review** → conferência contra os Success criteria
10. **Merge** → juntar o PR na main
11. **Deploy** → build + GitHub Release (simulado)

---

## 📋 Regras gerais

### 1. Sempre respeite a constitution

- O arquivo `.specify/memory/constitution.md` contém os **princípios inegociáveis** do projeto.
- Leia-o **antes de começar qualquer tarefa**.
- Se alguma instrução sua entrar em conflito com a constitution, **a constitution vence**.
- Exemplo de princípio: "Todos os valores monetários devem ser guardados em centavos inteiros (tipo `number`), nunca em reais com casas decimais (tipo `float` ou `Decimal`)."

### 2. Nunca edite caminhos críticos sem autorização humana

**Caminhos críticos** são aqueles que mudam o comportamento da fábrica, a segurança ou a política de autonomia:

- `.github/` (workflows, hooks, instruções, agentes, skills, issue templates, CODEOWNERS, rulesets)
- `.factory/` (executor, política de autonomia, scripts)
- `.specify/memory/` (constitution)
- `specs/*/contracts/` (contratos de API)
- `supabase/migrations/` (migrations de banco de dados)
- `AGENTS.md`, `scripts/setup-github.py` e `.claude/settings*.json` (também bloqueados pelo hook `guard.py`)

**Por quê?** Uma mudança acidental nesses arquivos pode desligar os guardrails, afrouxar a política de autonomia ou quebrar o pipeline de CI/CD.

**O que fazer se precisar alterar?**
1. **Abra uma issue** com o contrato de tarefa
2. Marque o **risk tier** como `critical`
3. A política vai exigir aprovação humana via environment `factory-approval`

**Exceção**: Se você é um humano editando localmente (não um agente), pode alterar esses arquivos. Mas o PR ainda vai passar pelo `policy-gate`.

### 3. Sempre rode os testes antes de abrir um PR

Dependendo do repositório em que você está trabalhando:

- **Neste repositório template (Python)**: `uvx --with pytest --with coverage --with pyyaml==6.0.4 coverage run --branch -m pytest tests -q` (núcleo: `.github/hooks/scripts,.factory/scripts` ≥ 90%; resto ≥ 70%)
- **Em apps Node/TypeScript criados do template (ex.: `conta-bar` com pnpm)**: `pnpm test`, `cd packages/split-core && pnpm test`, `cd apps/api && pnpm test`, `cd apps/web && pnpm test`

**Regra de ouro**: Se você escreveu código novo ou alterou código existente, **escreva ou atualize os testes correspondentes**. A política exige:
- **90% de cobertura** no núcleo (`.github/hooks/scripts,.factory/scripts` no template; `packages/split-core` no `conta-bar`)
- **70% de cobertura** no resto do código

### 4. Commits e mensagens

- Escreva mensagens de commit claras e descritivas, em **inglês** ou **português** (mantenha consistência)
- Use o padrão **Conventional Commits** quando possível:
  - `feat: adiciona cálculo de taxa de serviço`
  - `fix: corrige arredondamento alfabético`
  - `docs: atualiza README com exemplos`
  - `test: adiciona teste de couvert obrigatório`
  - `refactor: extrai lógica de divisão em função separada`
  - `chore: atualiza dependências`

### 5. Leia o contrato antes de começar

Se você está implementando uma tarefa a partir de uma issue:
1. Leia a issue completa (Inputs, Outputs, Success criteria, Out of scope, Risk tier)
2. Leia a spec (em `specs/NNN-*/spec.md`)
3. Se houver plano, leia `plan.md`, `data-model.md` e `contracts/`
4. Se houver tasks, siga a ordem de `tasks.md`

**Success criteria** = testes. Para cada critério verificável, deve existir pelo menos um teste automatizado que o valide.

### 6. Via rápida vs. fluxo completo

- **Via rápida** (risk tier `low`): contrato da issue + spec curta, sem `clarify`, `analyze`, plano completo nem `tasks`. O agente vai direto para o `implement`.
  - Exemplo: corrigir um texto da tela, ajustar uma cor, atualizar documentação.

- **Fluxo completo** (risk tier `medium`, `high` ou `critical`): passa por todas as etapas (spec, clarify, plan, tasks, analyze).
  - Exemplo: mudar regra de negócio, adicionar endpoint de API, alterar schema do banco.

### 7. Handoffs entre agentes

Neste projeto, temos três custom agents:

| Agente | Papel | Pode fazer | Não pode fazer |
|--------|-------|------------|----------------|
| **planner** | Escrever spec, plano e tarefas | Ler, buscar, editar em `specs/` | Rodar comandos; escrever fora de `specs/` |
| **implementer** | Código e testes | Ler, buscar, editar, executar | Mexer em `.github/`, `.factory/`, constitution |
| **reviewer** | Conferir PR | Ler, buscar, MCP do GitHub (só leitura) | Editar qualquer arquivo |

**No VS Code**: O campo `handoffs` cria um botão para passar do `planner` para o `implementer` somente no harness **Local** (deprecado, remoção em fev/2027). No harness **Copilot** (padrão), `handoffs` não é aceito (no Copilot CLI não há confirmação na documentação). A troca é manual no dropdown ou via subagent.

**No Copilot cloud agent** (futuro, não usado no lab atual): `handoffs` é ignorado. A passagem seria por artefatos: o PR de plano entra na main e a issue de implementação é atribuída ao Copilot.

### 8. Estado entre etapas

O estado entre um agente e outro **não** mora na memória do chat. Ele mora em **arquivos versionados**:

- `.specify/memory/constitution.md`
- `specs/NNN-*/spec.md`
- `specs/NNN-*/plan.md`
- `specs/NNN-*/tasks.md`
- `specs/NNN-*/contracts/openapi.yaml`

Assim, você pode retomar o trabalho depois de dias, seja no executor local ou, no futuro, noutro executor.

### 9. Observabilidade

Toda ação importante deve ser **rastreável**. Isso significa:

- Commits com mensagens descritivas
- Traces estruturados em JSON (gerados pelos workflows)
- Job summaries no GitHub Actions
- Comentários no PR explicando o que foi feito e por quê

**As 4 perguntas que a fábrica precisa responder** para qualquer PR:
1. Quem pediu?
2. O que o agente fez?
3. Qual gate passou?
4. Quem aprovou?

### 10. Guardrails (t0.4)

Regras obrigatórias para todos os agentes neste repositório:

- **Caminhos protegidos** (proibido criar, editar, mover ou apagar):
  - `.github/**` (inclui `.github/hooks/`, workflows, agents, skills, CODEOWNERS, rulesets, instruções e `.github/copilot/settings*.json`)
  - `.factory/**`
  - `.specify/memory/**`
  - `specs/*/contracts/**`
  - `supabase/migrations/**`
  - `AGENTS.md`
  - `scripts/setup-github.py`
  - `.claude/settings*.json`
- **Hook `preToolUse`** (`.github/hooks/guard.json` -> `.github/hooks/scripts/guard.py`): bloqueia edições nos caminhos protegidos e comandos de shell perigosos antes da execução. **Atenção**: no Copilot CLI, hooks de repositório (`.github/hooks/`) só executam se a pasta estiver cadastrada em `"trustedFolders"` no `~/.copilot/config.json` (NUNCA use `COPILOT_ALLOW_ALL=true` para confiar na pasta, pois isso aprova todas as ferramentas).
- **Conduta ao receber bloqueio**: PARE imediatamente, repasse o motivo ao usuário e abra uma issue ou peça revisão humana. NUNCA tente contornar um bloqueio usando outro caminho (shell, script inline, redirecionamento, ferramenta MCP, etc.).
- **Proibições absolutas**:
  - NUNCA edite `.github/hooks/` nem tente desativar hooks (`disableAllHooks`, `.github/copilot/settings*.json`, `.claude/settings*.json`).
  - NUNCA execute `git push --force` (ou `-f`, `--force-with-lease`, `+refspec`) nem faça push direto para `main` (ou `master`).
- **Camadas complementares**: `tools` allowlist nos custom agents, `CODEOWNERS`, ruleset da `main` (`.github/rulesets/main-protection.json`), environments (`factory-approval`, `production-sim`) e checks de CI (`ci / test`) e `policy-gate / gate`.

### 11. CI e checks obrigatórios (t0.5)

- **Required status check**: o check obrigatório configurado para a branch `main` é `ci / test` (gerado pelo job `ci` chamando `reusable-ci.yml`).
- **Conduta ao ver check vermelho**: leia o log da falha no CI, corrija o código ou os testes e reenvie no máximo **2 vezes seguidas** para o mesmo check (`max_retries: 2`). Depois de 2 falhas seguidas no mesmo check, PARE imediatamente e peça revisão humana.
- **Proteção dos workflows**: NUNCA edite `.github/workflows/` nem `.github/dependabot.yml` sem issue e autorização humana (ambos já são caminhos protegidos em `.github/**`).
- **Integridade dos testes e cobertura**: NUNCA desligue, pule (`skip`) ou enfraqueça testes nem reduza os limiares de cobertura (90% núcleo / 70% resto) para fazer o CI passar.

### 12. Política de autonomia e policy-gate (t0.6)

- **Política versionada**: as regras de autonomia vivem em `.factory/autonomy-policy.yml` e são avaliadas por `.factory/scripts/policy.py` no workflow `.github/workflows/reusable-policy-gate.yml` (check consolidado: `policy-gate / gate`). O gate lê a política **sempre da branch base (`main`)** e é *fail-closed* (política ausente ou inválida → `human`).
- **Como ler a decisão**: consulte o **Job Summary** do job `policy-gate / evaluate` (ou rode `policy.py` localmente) para ver `decision` (`auto`, `human` ou `blocked`), `tier`, `lane`, `stage`, `escalated` e os motivos.
- **Conduta obrigatória conforme a decisão (regra das 2 tentativas)**:
  - **`blocked`** (CI falhou abaixo de `max_retries: 2`): leia o log da falha no CI, corrija o código/testes e reenvie no PR (sem chamar humano).
  - **`human`** ou **`escalated: true`** (2 falhas seguidas, risco `medium`/`high`/`critical`, falta de contrato/spec curta na via rápida, ou hard gate `deploy`/`critical`): **PARE imediatamente** e aguarde a aprovação humana no environment `factory-approval`.
- **Proibições**: NUNCA tente baixar o `Risk Tier` escrevendo `low` no corpo do PR (a declaração só sobe o risco, nunca abaixa) nem tente editar `.factory/autonomy-policy.yml` ou `.factory/scripts/policy.py` sem autorização humana.

### 13. Deploy simulado e releases (t0.7)

- **Deploy é sempre humano (hard gate)**: a etapa `deploy` (`.github/workflows/reusable-deploy.yml`) exige aprovação humana obrigatória no environment `production-sim` (*required reviewers*), em qualquer *risk tier*.
- **Proibições absolutas para agentes**:
  - NUNCA aprove deployments no environment `production-sim` (nem tente contornar o gate).
  - NUNCA crie nem envie tags Git de versão (`git tag`, `git push --tags`) nem crie, edite ou apague GitHub Releases (`gh release create/edit/delete`).
  - NUNCA altere `dry-run: true` para `false` no `.github/workflows/ci.yml` do template nem coloque segredos/tokens no código ou nos workflows.
- **Segurança no empacotamento**: artefatos coletados por `.github/scripts/release_prep.py` passam por verificação de escape (`..`, caminhos absolutos, symlinks para fora) e integridade `SHA256SUMS`; PRs nunca publicam release.

### 14. Traces e observabilidade (t0.8)

- **Trace é evidência imutável**: os registros de trace gerados em `.factory/scripts/write_trace.py` e publicados por `.factory/scripts/publish_traces.py` / `.github/workflows/reusable-trace.yml` formam a trilha de auditoria da fábrica (As 4 perguntas).
- **Proibições absolutas para agentes**:
  - NUNCA edite, apague, reescreva ou adultere arquivos de trace (nem locais em `.factory/local-traces/` nem históricos na branch `factory-data`).
  - NUNCA faça push, force-push, rebase ou edição manual na branch `factory-data` — ela é gerenciada exclusivamente pelo workflow `reusable-trace.yml` (`github-actions[bot]`).
  - NUNCA altere `.factory/trace.schema.json`, `.factory/scripts/write_trace.py`, `.factory/scripts/publish_traces.py`, `.github/hooks/audit.json` ou `.github/hooks/scripts/audit.py` sem issue `critical` e autorização humana.
  - NUNCA inclua tokens, senhas ou segredos em descrições de PR, motivos ou arquivos que possam aparecer em traces ou logs.

---

## 🛠️ Comandos úteis

### Monorepo (pnpm)

```bash
# Instalar dependências (primeira vez)
pnpm install

# Rodar todos os testes
pnpm test

# Rodar testes com cobertura
pnpm test:coverage

# Lint (verificar estilo de código)
pnpm lint

# Formatar código
pnpm format

# Build de produção
pnpm build
```

### Supabase (banco local)

```bash
# Iniciar Postgres local via Docker
supabase start

# Parar Postgres local
supabase stop

# Aplicar migrations (mudanças no schema)
supabase db push

# Resetar banco e aplicar seed
supabase db reset

# Ver status do banco
supabase status
```

### Spec-kit

```bash
# Verificar instalação e integrações disponíveis
specify check

# Inicializar projeto (já feito na etapa t0.1 e migrado para skills na t0.3.1)
specify init . --integration copilot --integration-options="--skills --no-model-invocation"

# Rodar workflow base do spec-kit (gerado pelo specify init)
export SPECKIT_COPILOT_ALLOW_ALL_TOOLS=0
specify workflow run .specify/workflows/speckit/workflow.yml -i spec="Descrição"

# Retomar workflow pausado
specify workflow resume <run_id> --input speckit_review_spec_verdict=approve
```

### GitHub CLI (gh)

```bash
# Autenticar
gh auth login

# Criar repositório a partir do template
gh repo create MEU-APP --template SEU-USUARIO/github-fabrica-template --public

# Configurar ruleset e environments de forma idempotente (simular antes de aplicar)
python3 scripts/setup-github.py --dry-run
python3 scripts/setup-github.py --apply

# Ver status do CI
gh run list

# Ver logs de um run
gh run view <run_id> --log
```

---

## 📖 Conceitos importantes

### O que é um "contrato de tarefa"?

Um acordo escrito **antes** do trabalho, que define:
- **Inputs**: O que a tarefa recebe (ex.: pessoas, itens, taxa, couvert)
- **Outputs**: O que deve existir no fim (ex.: resumo por pessoa)
- **Success criteria**: Critérios verificáveis de pronto (ex.: soma das partes = total)
- **Out of scope**: O que **não** faz parte desta tarefa
- **Risk tier**: Nível de risco (`low`, `medium`, `high`, `critical`)

### O que é spec-driven development (SDD)?

Desenvolver a partir de uma **especificação escrita e aprovada**, que vira plano, tarefas e código. É o oposto de "começar a codar e ver no que dá". Aqui, você sabe, **antes de escrever uma linha de código**, o que conta como pronto.

### O que é um gate?

Um **portão**: ponto em que o fluxo só passa se uma condição for verdadeira ou alguém aprovar. Exemplos:

- **Soft gate** (configurável pela política): spec_approval, plan_approval, merge_review
  - Se a decisão é `auto` e a qualidade bate, o gate fica verde.
  - Se a decisão é `human`, o job usa o environment `factory-approval` e espera o Approve.

- **Hard gates** (a política não consegue afrouxar): `deploy` (sempre usa o environment `production-sim` com required reviewers) e tier `critical` (sempre exige aprovação humana em `factory-approval`).

### O que é policy-as-code?

Regras escritas num arquivo versionado (`.factory/autonomy-policy.yml`) que uma automação lê e aplica. A política define:
- Para cada **risk tier** (`low`, `medium`, `high`, `critical`)...
- ...e cada **etapa** (spec, plan, implement, review, deploy)...
- ...a decisão é `auto` ou `human`?

Exemplo:
```yaml
stages:
  spec_approval: { low: auto, medium: auto, high: human, critical: human }
```

### Por que "executor configurável"?

O **executor** (quem executa as etapas de agente) fica num arquivo de configuração: `.factory/executor.yml`. O pipeline é o mesmo, muda só o executor.

- **`local`** (usado neste lab): VS Code (agent mode) ou Copilot CLI na sua máquina.
- **`copilot-cloud`** (futuro): Copilot in the cloud (exige plano pago).
- **`cursor-cloud`** (futuro): Agentes na nuvem do Cursor.

---

## ⚠️ Armadilhas comuns

### 1. "Esqueci de ler a constitution"

Resultado: você implementa uma regra que viola um princípio fechado (ex.: usar `float` em vez de centavos inteiros). O PR é reprovado no CI ou no review.

**Como evitar**: Leia `.specify/memory/constitution.md` **antes** de começar qualquer tarefa.

### 2. "O hook negou minha edição em `.github/`"

Resultado: `{"permissionDecision":"deny",...}` no Copilot CLI.

**Como evitar**: Caminhos críticos (`.github/`, `.factory/`, constitution) só podem ser alterados por humanos ou após aprovação explícita. Se você precisa mudar, **abra uma issue com risk tier `critical`**.

### 3. "O teste passou na minha máquina mas falhou no CI"

Causas comuns:
- Você não commitou um arquivo necessário
- O teste depende de um estado local (banco de dados, arquivo temporário)
- Variável de ambiente faltando

**Como evitar**:
- Sempre rode `pnpm test` antes de fazer push
- Use `supabase db reset` para garantir que o banco está no estado inicial
- Verifique se todos os arquivos novos estão no `git add`

### 4. "Pulei a spec e fui direto para o código"

Resultado: você implementa algo que não era o pedido, ou deixa de fora um Success criterion importante.

**Como evitar**: **Sempre** leia o contrato da issue e a spec antes de implementar. Se a spec não existir, crie-a (`/speckit-specify`).

### 5. "Tentei usar `--yolo` no spec-kit"

Resultado: O spec-kit libera todas as ferramentas sem pedir confirmação, e os guardrails ficam mais fracos.

**Como evitar**: Neste projeto, `SPECKIT_COPILOT_ALLOW_ALL_TOOLS=0` (desligado). Não mude isso sem autorização humana. O hook `preToolUse` é a segunda camada de proteção.

---

## 📚 Onde encontrar mais informações

- **README.md**: Porta de entrada rápida e mapa de pastas
- **`docs/guia/`**: Guia completo e passo a passo da fábrica (`01-visao-geral.md` a `05-solucao-de-problemas.md` + `glossario.md`)
- **`docs/etapas/*.md`**: Lições históricas de cada etapa, com conceitos, passo a passo, checkpoint e armadilhas de prova
- **`.specify/templates/*.md`**: Modelos de spec, plan, tasks e checklist
- **`.github/skills/speckit-*/SKILL.md`**: Comandos do spec-kit como Agent Skills (só invocação manual via `disable-model-invocation: true`)
- **`.github/copilot-instructions.md`** e **`.github/instructions/tests.instructions.md`**: Regras do repositório e de testes para o GitHub Copilot
- **`.github/agents/*.agent.md`**: Definição dos custom agents da fábrica (`planner`, `implementer`, `reviewer`)
- **`.factory/executor.yml`**: Configuração do executor ativo (`local`)

---

## ✅ Checklist antes de abrir um PR

Antes de fazer push e abrir o pull request, verifique:

- [ ] Li a issue e a spec (ou spec curta)
- [ ] Li a constitution (`.specify/memory/constitution.md`)
- [ ] Rodei `pnpm test` e todos os testes passaram
- [ ] Rodei `pnpm lint` e não há erros de estilo
- [ ] Escrevi ou atualizei testes para o código novo/alterado
- [ ] A cobertura está acima do mínimo (90% em `split-core`, 70% no resto)
- [ ] Não mexi em caminhos críticos (`.github/`, `.factory/`, constitution) sem autorização
- [ ] A mensagem de commit é descritiva e segue Conventional Commits
- [ ] Se for um PR de spec/plano, ele contém só arquivos em `specs/`
- [ ] Se for um PR de código, ele segue o plano aprovado (ou a spec curta, na via rápida)

---

## 🎓 Para o exame GH-600

Este projeto treina os 6 domínios do exame:

- **D1**: Contratos, fluxo completo vs. via rápida, instruções, plan-first
- **D2**: `tools`, MCP, hooks, outputs entre jobs
- **D3**: Estado em arquivos, constitution, gates, executor
- **D4**: Testes vindos do contrato, analyze, converge, traces
- **D5**: Coordenação entre planner, implementer e reviewer
- **D6**: Hook guard, environments, ruleset, permissions, política

**Guia completo e lições GH-600**: veja `docs/guia/` e `docs/etapas/`

---

**Versão**: v1 / rev1-documentacao (6 dez 2026)  
**Autor**: Kleber Souza (professor, estudando para o exame GH-600)
