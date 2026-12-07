# 03 — Fluxos de trabalho

**Neste capítulo você vai aprender:**
1. Como funciona o fluxo completo de uma feature normal (risco `medium` ou `high`).
2. Como funciona a via rápida (*fast lane*) para mudanças de risco `low`.
3. O que acontece quando o CI falha 1 vez (`blocked`) ou 2 vezes seguidas (`human` / `escalated`).
4. Como funciona o deploy simulado com aprovação humana no `production-sim`.
5. Como funciona o fluxo de auditoria (*traces* no GitHub Actions + hook local `audit`).

Em todos os exemplos abaixo, usamos o app **`conta-bar`** com os workflows completos ligados (`docs/exemplos/factory-consumidor.yml`: `enforce: true`, `dry-run: false`, `comment: true`, `publish: true`).

> **Onde os hooks locais rodam durante os fluxos abaixo**: tanto o `guard` (`preToolUse`, que impede edições em caminhos críticos e comandos destrutivos) quanto o `audit` (`sessionStart`/`postToolUse`/`postToolUseFailure`, que grava `.factory/local-traces/`) rodam automaticamente no **VS Code (harness Copilot, em Preview)** — desde que a pasta seja confiável (*Workspace Trust*), `Session Target = Copilot` e `chat.useHooks: true` nas User settings —, no **Copilot CLI** (com a pasta cadastrada em `trustedFolders`) e no **Copilot cloud agent**. Eles **não** rodam no harness Local do VS Code (deprecado; não suportado). Veja como ativar no capítulo [04 — Como usar](04-como-usar.md) e a tabela completa em [07 — Compatibilidade](07-compatibilidade.md).

---

## 1. Fluxo 1 — Feature normal (risco `medium` ou `high`)

**Exemplo no `conta-bar`**: implementar o cálculo de divisão da conta com taxa de serviço de 10% sobre itens + couvert e arredondamento alfabético em `packages/split-core/` (`risk tier: high`).

No fluxo normal, trabalhamos em **dois Pull Requests** (abordagem *plan-first*): primeiro a especificação e o plano entram na `main`; depois entra o PR de código e testes.

```mermaid
flowchart TD
    A["1. Humano abre Issue\nContrato de Tarefa (high)"] --> B["2. planner executa\n/speckit-specify e /speckit-clarify"]
    B --> C["3. planner executa\n/speckit-plan, /speckit-tasks e /speckit-analyze"]
    C --> D["4. Humano abre PR de plano\nsomente arquivos em specs/"]
    D --> E["5. GitHub roda CI + policy-gate\nstage: plan_approval, tier: high -> human"]
    E --> F{"6. Humano aprova\nfactory-approval"}
    F --> G["7. Merge do PR de plano na main"]
    G --> H["8. implementer executa\n/speckit-implement e /speckit-converge"]
    H --> I["9. Humano abre PR de codigo\n+ reviewer confere Success Criteria"]
    I --> J["10. GitHub roda CI (ci / test)\n+ policy-gate (merge_review -> human)"]
    J --> K{"11. Humano aprova\nfactory-approval"}
    K --> L["12. Merge na main\n-> dispara Deploy"]
```

### Passo a passo

1. **Abrir a Issue de contrato** — *Quem age: Humano*.  
   - **Onde clicar**: aba **Issues → New issue → 📋 Contrato de Tarefa**.
   - Preencha *Inputs*, *Outputs*, *Success Criteria*, *Out of Scope*, selecione **Risk Tier = `high`** e **Lane = `normal`**.
2. **Gerar spec e tirar dúvidas** — *Quem age: Agente `planner` + Humano*.  
   - **Onde agir**: no VS Code (harness Copilot) ou Copilot CLI, selecione o agente **`planner`** no dropdown **Agent** e digite `/speckit-specify` passando o texto da issue. Depois rode `/speckit-clarify` (o agente faz até 5 perguntas sobre ambiguidades e grava as respostas em `specs/NNN-*/spec.md`).
3. **Criar plano, tarefas e auditoria de consistência** — *Quem age: Agente `planner`*.  
   - Ainda no agente `planner`, rode na ordem: `/speckit-plan` (gera `plan.md`, `data-model.md`, `contracts/openapi.yaml`), `/speckit-tasks` (gera `tasks.md`) e `/speckit-analyze` (verifica lacunas entre spec, plano e tarefas sem editar arquivos).
4. **Abrir o PR de plano e aprovar no `factory-approval`** — *Quem age: Humano + GitHub*.  
   - Crie uma branch, faça commit apenas de `specs/NNN-*/`, abra o Pull Request preenchendo `**Issue**: #1`, `**Spec**: specs/001-dividir-conta/spec.md`, `**Risk Tier**: high` e `**Lane**: normal`.
   - **O que aparece no PR**: o `policy-gate / evaluate` detecta `stage = plan_approval` e `tier = high` → `decision = human`. O check `policy-gate / human-approval` fica **amarelo (Waiting)**.
   - **Onde clicar**: clique em **Details** do job em espera (ou aba **Actions → run atual**) → **Review deployments** → marque **`factory-approval`** → **Approve and deploy**. O check `policy-gate / gate` fica verde. Faça o merge na `main`.
5. **Implementar código e testes** — *Quem age: Agente `implementer` + Humano*.  
   - Atualize sua `main` local, crie nova branch de código, troque manualmente no dropdown para o agente **`implementer`** e rode `/speckit-implement` seguido de `/speckit-converge` (até convergir). Rode os testes localmente.
6. **Revisar e abrir o PR de código** — *Quem age: Agente `reviewer` + Humano + GitHub*.  
   - Troque para o agente **`reviewer`** (somente leitura) para conferir cada *Success Criterion* e as regras da constitution.
   - Abra o PR de código. **O que aparece no PR**: `ci / test` (e `ci / contract`, se configurado) rodam testes + cobertura (90% em `packages/split-core`, 70% no resto); `policy-gate` classifica `merge_review` + `high` → `human` e pausa em `factory-approval`.
7. **Aprovar e fazer merge** — *Quem age: Humano*.  
   - Aprove o deployment em `factory-approval`. Quando `ci / test` e `policy-gate / gate` ficarem verdes, clique em **Merge pull request** (0 aprovações de PR são exigidas pelo ruleset).

### O que pode dar errado neste fluxo
- **Esquecer de trocar o agente**: o `planner` não tem `execute`, então não consegue rodar testes; o `reviewer` não tem `edit`, então não consegue corrigir nada.
- **Alterar arquivo fora de `specs/` no PR de plano**: o `policy-gate` detecta mudança fora de `specs/` e classifica como `merge_review` (em vez de `plan_approval`), e o `reviewer` apontará violação de escopo.
- **Cobertura abaixo de 90% no `split-core`**: `ci / test` falha vermelho e impede o merge.

---

## 2. Fluxo 2 — Via rápida (*Fast lane*, risco `low`)

**Exemplo no `conta-bar`**: corrigir o acento do texto `"Taxa de servico"` para `"Taxa de serviço"` em `apps/web/messages/pt-BR.json` (`risk tier: low`).

A via rápida existe para você não pagar o custo de `clarify`, `plan`, `tasks` e `analyze` numa mudança trivial — **mas ainda exige contrato na Issue e spec curta verificável**. Tudo entra em um único PR.

```mermaid
flowchart LR
    I["1. Humano abre Issue\nRisk Tier: low, Lane: fast"] --> S["2. planner roda\n/speckit-specify\n(spec curta)"]
    S --> IM["3. implementer aplica\ncorrecao + teste"]
    IM --> PR["4. PR unico com\nIssue + Spec preenchidos"]
    PR --> CI["5. GitHub: ci / test\nverde"]
    CI --> PG["6. GitHub: policy-gate\nlow + fast -> auto\n(sem factory-approval)"]
    PG --> M["7. Humano clica Merge"]
```

### Passo a passo

1. **Abrir a Issue** — *Quem age: Humano*.  
   - **Issues → New issue → 📋 Contrato de Tarefa** com **Risk Tier = `low`** e **Lane = `fast`**.
2. **Escrever a spec curta** — *Quem age: Agente `planner`*.  
   - Rode `/speckit-specify` gerando uma spec curta em `specs/NNN-*/spec.md` (sem `clarify`, `plan`, `tasks` nem `analyze`).
3. **Implementar e abrir o PR único** — *Quem age: Agente `implementer` + Humano*.  
   - Troque para `implementer`, altere `apps/web/messages/pt-BR.json` e o teste correspondente, e abra o PR preenchendo obrigatoriamente:
     - `**Issue**: #12`
     - `**Spec**: specs/002-acento/spec.md` (ou incluindo o arquivo `specs/.../spec.md` no próprio PR)
     - `**Risk Tier**: low`
     - `**Lane**: fast`
4. **Conferir os checks automáticos** — *Quem age: GitHub*.  
   - **O que aparece no PR**: `ci / test` fica verde; `policy-gate / evaluate` confirma que todos os arquivos casam com `low` e que Issue + Spec curta estão presentes → `decision = auto`, `lane = fast`. O job `policy-gate / human-approval` é **pulado (`skipped`)** e `policy-gate / gate` fica **verde automaticamente**!
5. **Fazer merge** — *Quem age: Humano*.  
   - Clique em **Merge pull request** (ou habilite *auto-merge*).

### O que pode dar errado neste fluxo
- **Esquecer `**Issue**:` ou `**Spec**:` no corpo do PR**: o avaliador recusa a via rápida (`lane: normal`), sobe a decisão para **`human`** e pausa em `factory-approval`. Basta editar o corpo do PR (o evento `pull_request` com `edited` reavalia automaticamente!).
- **Tocar sem querer num arquivo `medium`, `high` ou `critical`** (ex.: `.css` dentro de `apps/web/src/` casa tanto `medium` quanto `low`, e **o tier mais alto vence → `medium`**): o PR sai da via rápida e exige aprovação em `factory-approval`.
- **Tentar rebaixar risco escrevendo `**Risk Tier**: low` num PR `high`**: a declaração no corpo do PR **só sobe** o risco, nunca abaixa.

---

## 3. Fluxo 3 — Falha do CI e escalonamento (`max_retries: 2`)

**Exemplo no `conta-bar`**: o `implementer` abre um PR e o teste de arredondamento de R$ 50,00 / 3 falha no CI.

A fábrica evita que um agente fique em loop infinito queimando minutos de Actions: ela permite **1 tentativa de correção automática** e **escala para humano na 2ª falha seguida**.

```mermaid
sequenceDiagram
    participant Agente as implementer (local)
    participant GH as GitHub Actions (CI + policy-gate)
    participant Humano as Revisor (factory-approval)

    Agente->>GH: Push 1 no PR (teste quebrado)
    GH->>GH: ci / test = failure (1a falha < 2)
    GH-->>Agente: policy-gate / gate = VERMELHO (decision: blocked)
    Note over Agente: Agente le log do CI, corrige e tenta de novo
    Agente->>GH: Push 2 no PR (ainda quebrado)
    GH->>GH: ci / test = failure (2a falha >= 2)
    GH->>Humano: decision: human, escalated: true -> Waiting (factory-approval)
    Note over Agente: Agente PARA imediatamente!
    Humano->>GH: Investiga causa raiz / orienta correcao
```

### Passo a passo

1. **1ª falha seguida (`1 < max_retries`)** — *Quem age: GitHub → Agente*.  
   - **O que aparece no PR**: `ci / test` fica vermelho; `policy-gate / evaluate` consulta `gh run list`, conta `1` falha seguida e devolve **`decision = blocked`**, `escalated = false`.
   - O job `policy-gate / human-approval` **não** é acionado; `policy-gate / gate` falha vermelho com a mensagem *"CI falhando abaixo do limite: corrija e tente de novo (tentativa 1 de 2)"*.
   - O agente lê o log do erro, corrige o código ou os testes (sem nunca pular ou enfraquecer testes!) e envia um novo push.
2. **2ª falha seguida (`2 >= max_retries`)** — *Quem age: GitHub → Humano*.  
   - **O que aparece no PR**: `ci / test` falha novamente; `policy-gate / evaluate` conta `2` falhas seguidas (`failure` ou `timed_out`; `cancelled` e `skipped` são ignorados) e devolve **`decision = human`**, **`escalated = true`**.
   - **Regra obrigatória**: o agente **para imediatamente** e não envia um 3º chute.
   - O job `policy-gate / human-approval` entra em **Waiting** no environment `factory-approval`.
   - **Onde clicar**: o humano investiga o erro no log, decide o ajuste (ou corrige localmente) e faz novo push; assim que um run do CI der **`success`**, a contagem de falhas seguidas volta para **`0`**.

### O que pode dar errado neste fluxo
- **Agente tentar "trapacear" pulando testes (`skip`)**: proibido pela constitution e por `AGENTS.md`; o `reviewer` e o gate de cobertura (90% / 70%) pegam a redução de cobertura.
- **Perder o motivo da decisão**: abra o **Job Summary** do job `policy-gate / evaluate` para ler exatamente a tabela com `decision`, `tier`, `lane`, `escalated` e todos os motivos.

---

## 4. Fluxo 4 — Deploy simulado com aprovação (`production-sim`)

**Exemplo no `conta-bar`**: depois que o PR da feature entra na `main`, a fábrica empacota o build e espera o humano liberar o **GitHub Release**.

```mermaid
flowchart LR
    M["1. Push na main\n(ou workflow_dispatch na main)"] --> B["2. GitHub: deploy / build\npermissions: contents: read\nbuild + release_prep.py + SHA256SUMS"]
    B -->|"dry-run: true (no template)\nou evento PR"| SK["deploy / release PULADO\n(environment nao acionado)"]
    B -->|"dry-run: false (nos apps)\npush na main"| W{"3. Environment\nproduction-sim\nStatus: Waiting"}
    W -->|"4. Humano clica\nReview deployments\n-> Approve and deploy"| R["5. GitHub: deploy / release\npermissions: contents: write\nsha256sum -c + gh release create"]
    R --> REL["6. Release publicado\nna aba Releases"]
```

### Passo a passo

1. **Disparo após merge na `main`** — *Quem age: GitHub (ou Humano via `workflow_dispatch`)*.  
   - Nos apps consumidores (`docs/exemplos/factory-consumidor.yml`), o job `deploy` roda **somente** após `ci` e `policy-gate` em `push` ou `workflow_dispatch` na `main` (PRs nunca publicam).
2. **Build e empacotamento (`deploy / build`)** — *Quem age: GitHub*.  
   - Roda com `permissions: contents: read`. Compila o app (`pnpm build`), valida os arquivos com `release_prep.py` (bloqueando `..`, caminhos absolutos e symlinks para fora), calcula `SHA256SUMS`, gera notas em Markdown e sobe o artefato temporário `release-bundle` (retido por 7 dias).
   - Se nenhuma versão SemVer explícita for passada, gera a pré-release simulada `v0.0.0-sim.<YYYYMMDD>.<sha7>`.
3. **Pausa obrigatória no `production-sim`** — *Quem age: GitHub → Humano*.  
   - **O que aparece no run**: o job `deploy / release` fica **amarelo (Waiting)** com aviso *"Waiting for review"*. Nenhum Release existe ainda, e eventuais *environment secrets* futuros ainda não foram liberados.
4. **Aprovação humana** — *Quem age: Humano*.  
   - **Onde clicar**: abra a aba **Actions → run atual** → clique no botão **Review deployments** → marque **`production-sim`** → (opcional: escreva comentário) → clique em **Approve and deploy** (ou **Reject** para cancelar).
5. **Publicação do Release (`deploy / release`)** — *Quem age: GitHub*.  
   - Roda com `permissions: contents: write`, baixa `release-bundle`, confere `sha256sum -c ../SHA256SUMS`, verifica idempotência (nunca sobrescreve um Release ou tag já existente) e publica com `gh release create`.
   - O Release aparece na aba **Releases** do repositório, e o link clicável aparece no deployment do environment.

> **Diferença no próprio repositório template**: em `.github/workflows/ci.yml`, o job `deploy-dry-run` usa **`dry-run: true`**. Assim, `deploy-dry-run / build` testa o empacotamento em todo PR, mas `deploy-dry-run / release` fica **`skipped`** (não cria Release nem aciona `production-sim`).

### O que pode dar errado neste fluxo
- **Deploy disparado por tag `v*` é recusado (decisão A05)**: por política do environment `production-sim` (restrito à branch `main`), `release_prep.should_release` recusa explicitamente qualquer `refs/tags/*` com o motivo *"deploy só a partir da main; tags não publicam — política do production-sim"*. Para publicar com uma versão específica (ex.: `v1.0.0`), use **Actions → Run workflow (`workflow_dispatch`) na branch `main`** preenchendo o input `version`.
- **Release já existente**: se a versão `v1.0.0` já existir, o job falha explicitamente para não sobrescrever histórico.
- **Repositório privado em Free/Pro/Team**: o job não pausará em *Waiting*, pois *required reviewers* só funcionam em repositórios **públicos** nesses planos ([Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)).

---

## 5. Fluxo 5 — Auditoria e observabilidade (*Traces*)

**Objetivo**: responder às **4 perguntas** para qualquer PR — (1) quem pediu, (2) o que o agente fez, (3) qual gate passou e (4) quem aprovou — sem perder os registros quando o GitHub apagar os artifacts após 90 dias.

```mermaid
flowchart LR
    S1["reusable-ci\nfactory-trace-ci"] --> COL["traces / collect\nwrite_trace + approvals API\n-> merged.json"]
    S2["reusable-policy-gate\nfactory-trace-policy_gate"] --> COL
    S3["reusable-deploy\ndeploy_build / deploy_release"] --> COL
    COL --> SUM["Job Summary\n+ artifact factory-traces\n(ate 90 dias)"]
    COL -->|"if: comment && PR"| COM["traces / comment\nComentario sticky no PR"]
    COL -->|"if: publish"| PUB["traces / publish\nBranch factory-data\n(duradoura)"]
    LOC["Maquina local\nCopilot CLI em trustedFolders\naudit.json / audit.py"] --> JL[".factory/local-traces/\nsession-ID.jsonl\n(so local, no .gitignore)"]
```

### Passo a passo

1. **Emissão por etapa (no GitHub Actions)** — *Quem age: GitHub*.  
   - Ao final de cada reusable (`ci`, `policy-gate`, `deploy`), um step com `if: always()` e `continue-on-error: true` chama `.factory/scripts/write_trace.py`, mascara segredos (`redact`), valida contra `.factory/trace.schema.json` e sobe um artifact temporário `factory-trace-<etapa>` (7 dias). Uma falha de trace nunca derruba o CI nem o deploy.
2. **Consolidação (`traces / collect`)** — *Quem age: GitHub*.  
   - Baixa todos os `factory-trace-*`, consulta `GET /repos/{owner}/{repo}/actions/runs/{run_id}/approvals` (`actions: read`) para descobrir exatamente **quem clicou em Approve** em `factory-approval` ou `production-sim`, gera o **Job Summary** com as **4 perguntas** e sobe o artifact consolidado **`factory-traces`** (até 90 dias).
3. **Comentário sticky no PR (`traces / comment`)** — *Quem age: GitHub*.  
   - Quando `comment: true` em Pull Request (ativo nos apps consumidores em `docs/exemplos/factory-consumidor.yml`; desligado no próprio template por decisão do mantenedor — A21), procura um comentário com o marcador invisível `<!-- factory-trace -->`. Se existir, atualiza (`PATCH`); senão, cria (`POST`). Assim o PR tem sempre um único painel atualizado.
4. **Arquivamento duradouro (`traces / publish`)** — *Quem age: GitHub (`github-actions[bot]`)*.  
   - Quando `publish: true` (ativo nos apps consumidores em `docs/exemplos/factory-consumidor.yml`; desligado no próprio template por decisão do mantenedor — A21), grava os JSONs em `traces/YYYY/MM/<repo>/<trace_id>/<stage>-<run_id>-<attempt>.json` na branch órfã **`factory-data`** (sem nunca fazer force-push e sem sobrescrever evidência divergente). Pushes feitos com `GITHUB_TOKEN` não disparam novos workflows ([`GITHUB_TOKEN`](https://docs.github.com/en/actions/concepts/security/github_token)), e o caller ainda mantém `branches-ignore: [factory-data]`.
5. **Auditoria local na máquina do desenvolvedor (`audit.json` + `audit.py`)** — *Quem age: VS Code (harness Copilot em pasta confiável) ou Copilot CLI (em `trustedFolders`)*.  
   - Testado ao vivo no Copilot CLI 1.0.121 e compatível com o VS Code harness Copilot (Preview): grava eventos `sessionStart`, `postToolUse` e `postToolUseFailure` em `.factory/local-traces/session-<id>.jsonl` com timestamps UTC (`+00:00`), sem gravar saídas de ferramentas (`textResultForLlm`). Esse arquivo fica **apenas na sua máquina** (listado no `.gitignore`; não sobe para `factory-data`).

### O que pode dar errado neste fluxo
- **Nenhum comentário no PR nem branch `factory-data` no template**: comportamento intencional por decisão do mantenedor (A21) — em `.github/workflows/ci.yml` do template, `comment: false` e `publish: false` ficam desligados (leia o Job Summary de `traces / collect` e baixe o artifact `factory-traces`); nos apps consumidores, use `docs/exemplos/factory-consumidor.yml` com ambos ligados.
- **PR vindo de fork**: o `GITHUB_TOKEN` é somente leitura em forks, então `comment` e `publish` emitem `::warning::` e encerram com sucesso sem quebrar o PR.
- **Pasta local não confiável**: no Copilot CLI fora de `trustedFolders` ou no VS Code fora do *Workspace Trust* (ou com `chat.useHooks: false` / harness Local), os hooks não rodam e nada é gravado em `.factory/local-traces/`.
- **Procurar bloqueios do `guard` no `.jsonl` do `audit`**: negações do `guard` (`preToolUse`) **não** geram `postToolUseFailure` e **não** entram no log do `audit`; elas aparecem diretamente na saída da sessão do CLI.

---

## Resumo

- **Feature normal (`medium`/`high`)**: 2 PRs (plano primeiro, código depois), com paradas no `factory-approval`.
- **Via rápida (`low`)**: 1 PR único, pulando `clarify`/`plan`/`tasks`/`analyze`, exigindo Issue + Spec curta e passando em `auto`.
- **Falhas do CI**: 1ª falha = `blocked` (agente corrige); 2ª falha seguida = `human` + `escalated` (agente para).
- **Deploy simulado**: `build` (só leitura) → pausa em `production-sim` → clique humano → `release` (`contents: write`) → GitHub Release.
- **Auditoria**: Job Summary + artifact `factory-traces` + comentário sticky + branch `factory-data` (nos apps) + JSONL local no Copilot CLI confiável.

**Próximo passo**: coloque a mão na massa seguindo os 13 passos de **[04 — Como usar o repositório](04-como-usar.md)**.
