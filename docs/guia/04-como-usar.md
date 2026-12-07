# 04 — Como usar o repositório passo a passo

**Neste capítulo você vai aprender:**
1. Como criar o seu repositório de aplicativo (ex.: `github-fabrica-template-conta-bar`) a partir deste template e cloná-lo na sua máquina.
2. Como conferir pré-requisitos, rodar os testes locais e aplicar os guardrails no GitHub com `scripts/setup-github.py`.
3. Como adaptar a política de autonomia e o workflow da fábrica para o seu app.
4. Como abrir sua primeira Issue de contrato, trabalhar com os agentes (VS Code e Copilot CLI com `trustedFolders`), abrir PRs, aprovar gates, fazer deploy simulado e ler traces.

---

## Passo 1 — Criar seu repositório a partir do template

- **Objetivo**: criar uma cópia independente deste template na sua conta do GitHub (como `github-fabrica-template-conta-bar`), com histórico limpo de 1 commit ([Creating a repository from a template](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-repository-from-a-template)).
- **Comandos ou cliques**:
  - **Opção A (pela interface web do GitHub)**:
    1. Abra `https://github.com/KleberSouza/github-fabrica-template`.
    2. Clique no botão verde **Use this template → Create a new repository**.
    3. Em **Repository name**, digite `github-fabrica-template-conta-bar` (ou o nome do seu app).
    4. Marque **Public** *(obrigatório nos planos Free, Pro e Team para required reviewers funcionarem)*.
    5. Clique em **Create repository**.
  - **Opção B (pelo terminal com `gh`)**:
    ```bash
    gh repo create github-fabrica-template-conta-bar \
      --template KleberSouza/github-fabrica-template \
      --public
    ```
- **Resultado esperado**: o novo repositório aparece na sua conta com todos os arquivos do template (`.github/`, `.factory/`, `.specify/`, `scripts/`, `docs/`, `AGENTS.md`) num único commit inicial na `main`.
- **Se der errado**: se o comando `gh repo create` pedir login, rode `gh auth login` primeiro. Se o botão *Use this template* não aparecer, verifique se você está logado na sua conta GitHub.

---

## Passo 2 — Clonar o repositório na sua máquina

- **Objetivo**: baixar o novo repositório para uma pasta local no seu computador.
- **Comandos ou cliques**:
  ```bash
  gh repo clone SEU-USUARIO/github-fabrica-template-conta-bar
  cd github-fabrica-template-conta-bar
  ```
  *(Ou via git puro: `git clone https://github.com/SEU-USUARIO/github-fabrica-template-conta-bar.git && cd github-fabrica-template-conta-bar`.)*
- **Resultado esperado**: a pasta do projeto existe localmente e `git status` mostra que você está na branch `main` limpa.
- **Se der errado**: se aparecer erro de permissão SSH/HTTPS, autentique novamente com `gh auth login` e escolha HTTPS (mais simples no 1º período).

---

## Passo 3 — Conferir os pré-requisitos locais

- **Objetivo**: confirmar que todas as ferramentas básicas estão instaladas antes de rodar scripts e agentes.
- **Comandos ou cliques**:
  ```bash
  git --version
  gh --version && gh auth status
  python3 --version          # deve ser 3.12 ou superior
  uv --version               # opcional, mas facilita rodar pytest/specify-cli
  copilot --version          # se for usar Copilot CLI (testado na 1.0.121)
  ```
  Se quiser usar o `spec-kit` pela linha de comando:
  ```bash
  uv tool install specify-cli
  specify --version
  ```
- **Resultado esperado**: cada comando imprime sua versão sem erro, e `gh auth status` mostra `Logged in to github.com`.
- **Se der errado**: instale o que estiver faltando (`uv`: `curl -LsSf https://astral.sh/uv/install.sh | sh`; `gh`: [cli.github.com](https://cli.github.com/); Python 3.12+: [python.org](https://www.python.org/)). Para o app `conta-bar` (Next.js/NestJS/Supabase), você também instalará Node.js LTS, `pnpm`, Docker e Supabase CLI quando iniciar a codificação.

---

## Passo 4 — Rodar os testes locais da fábrica

- **Objetivo**: validar que os scripts Python da fábrica (hooks, cobertura, política, release, traces e setup) estão 100% saudáveis no seu computador.
- **Comandos ou cliques**:
  - **Opção A (recomendada, com `uvx` — sem sujar o Python global)**:
    ```bash
    uvx --with pytest --with coverage --with pyyaml==6.0.4 \
      coverage run --branch -m pytest tests -q

    uvx --with coverage coverage json -o /tmp/coverage.json

    python3 .github/scripts/check_coverage.py \
      --file /tmp/coverage.json \
      --core-path .github/hooks/scripts,.factory/scripts \
      --core-min 90 \
      --default-min 70
    ```
  - **Opção B (com `python3 -m venv` + `pip`, sem `uv`)**:
    ```bash
    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install --upgrade pip pytest coverage pyyaml==6.0.4
    coverage run --branch -m pytest tests -q
    coverage json -o /tmp/coverage.json
    python3 .github/scripts/check_coverage.py \
      --file /tmp/coverage.json \
      --core-path .github/hooks/scripts,.factory/scripts \
      --core-min 90 \
      --default-min 70
    ```
  - *(Opcional, se tiver Docker)* Validar os workflows YAML com `actionlint`:
    ```bash
    docker run --rm -v "$PWD:/repo" -w /repo rhysd/actionlint:1.7.12 -color
    ```
- **Resultado esperado**: todos os testes passam (`passed`), `check_coverage.py` imprime a tabela de cobertura com núcleo ≥ 90% e resto ≥ 70% e termina com código `0`.
- **Se der errado**: confira se está na raiz do repositório e se instalou `pyyaml==6.0.4` (sem ele, `test_policy.py` falha por falta do módulo `yaml`). No Windows com PowerShell, ative a venv com `.venv\Scripts\Activate.ps1`.

---

## Passo 5 — Configurar guardrails no GitHub (`setup-github.py`)

- **Objetivo**: aplicar o ruleset `main-protection` e os environments `factory-approval` e `production-sim` no seu novo repositório (lembre-se: criar a partir de template **não** copia rulesets nem environments!).
- **Comandos ou cliques**:
  1. Primeiro, simule sem alterar nada no GitHub (`--dry-run` é o padrão seguro):
     ```bash
     python3 scripts/setup-github.py --dry-run
     ```
  2. Leia o plano impresso e, se estiver tudo certo, aplique de verdade (incluindo o check `policy-gate / gate` que o app vai usar com `enforce: true`):
     ```bash
     python3 scripts/setup-github.py \
       --require-check "policy-gate / gate" \
       --apply
     ```
  3. Confira na interface do GitHub:
     - **Settings → Rules → Rulesets**: deve aparecer `main-protection` como **Active**, com `ci / test` e `policy-gate / gate` em *Required status checks*, `0` aprovações de PR, sem force-push e sem exclusão.
     - **Settings → Environments**: devem aparecer `factory-approval` (qualquer branch) e `production-sim` (só branch `main`), ambos com seu usuário em **Required reviewers** e **Prevent self-reviews** desmarcado.
- **Resultado esperado**: o script imprime `[APLICADO]` (ou `[OK já conforme]` se rodar de novo — ele é idempotente) e sai com código `0`.
- **Se der errado**:
  - Se o script avisar que o repositório é **privado**: lembre-se de que nos planos Free, Pro e Team *required reviewers* **só funcionam em repositórios públicos** ([Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)).
  - Se precisar alterar o usuário revisor ou o repo-alvo, passe `--repo SEU-USUARIO/MEU-APP --reviewer SEU-USUARIO` (rode `python3 scripts/setup-github.py --help` para ver todas as opções). Atualize também `@KleberSouza` para `@SEU-USUARIO` no `.github/CODEOWNERS`.

---

## Passo 6 — Adaptar a política e o workflow chamador do seu app

- **Objetivo**: ativar a linha de montagem completa no seu novo app (`enforce: true` no policy-gate, `dry-run: false` no deploy, `comment: true` e `publish: true` nos traces).
- **Comandos ou cliques**:
  1. **Crie uma branch** (a `main` agora está protegida pelo ruleset!):
     ```bash
     git checkout -b chore/configurar-fabrica
     ```
  2. **Substitua o workflow do template pelo caller completo do app**:
     - Copie [`docs/exemplos/factory-consumidor.yml`](../exemplos/factory-consumidor.yml) para `.github/workflows/factory.yml`.
     - Remova `.github/workflows/ci.yml` e os arquivos `reusable-*.yml` se o seu app for consumir diretamente do template via `@v1` (como `KleberSouza/github-fabrica-template/.github/workflows/reusable-ci.yml@v1`).
     - Ajuste os comandos do job `ci` e `deploy` conforme o gerenciador de pacotes do seu app (`pnpm` ou `npm` ou `pytest`).
     - *(Produção mais segura / prova GH-600)*: em vez de `@v1`, você pode fixar o SHA completo de 40 caracteres seguindo [`docs/pin-sha.md`](../pin-sha.md).
  3. **Revise `.factory/autonomy-policy.yml`**: ajuste `path_rules` e `coverage_min` para as pastas reais do seu app (os padrões já vêm prontos para `packages/split-core`, `apps/api`, `apps/web`, `supabase/migrations`).
  4. **Atualize `.github/CODEOWNERS`** trocando `@KleberSouza` pelo seu `@SEU-USUARIO`.
  5. Faça commit, push e abra o PR de configuração inicial (ele passará pelo `factory-approval` por tocar `.github/` e `.factory/`).
- **Resultado esperado**: ao abrir o PR, o workflow `factory` roda no GitHub Actions chamando os reusable workflows `@v1` do template.
- **Se der errado**: se o workflow reclamar que não achou `.factory/autonomy-policy.yml` na `main`, confira se o arquivo já existe na branch padrão (enquanto não existir na `main`, o policy-gate devolve `human` por *fail-closed*).

---

## Passo 7 — Abrir a primeira Issue (Contrato de Tarefa)

- **Objetivo**: formalizar o primeiro pedido de trabalho antes de chamar qualquer agente.
- **Comandos ou cliques**:
  1. No GitHub, abra a aba **Issues → New issue**.
  2. Clique em **Get started** ao lado de **📋 Contrato de Tarefa**.
  3. Preencha todos os campos obrigatórios (exemplo para o `conta-bar`):
     - **Inputs**: pessoas (Ana, Bruno, Carla), itens com preço e consumidores, couvert R$ 15,00 obrigatório, taxa de 10% opcional.
     - **Outputs**: função `splitBill()` devolvendo subtotal de itens, couvert, taxa e total por pessoa em centavos inteiros.
     - **Success Criteria**: soma = `14960` centavos (Ana `5170`, Bruno `5170`, Carla `4620`); R$ 50,00 / 3 em ordem alfabética (Ana `1667`, Bruno `1667`, Carla `1666`); item sem consumidor rejeitado.
     - **Out of Scope**: login, PIX, descontos, gorjeta livre.
     - **Risk Tier**: `high`.
     - **Lane**: `normal (fluxo completo)`.
  4. Clique em **Submit new issue**.
- **Resultado esperado**: nasce a Issue `#1` com as labels `factory` e `contract`.
- **Se der errado**: se o botão *Submit new issue* ficar desabilitado, algum campo obrigatório está vazio — revise todos os campos marcados com `*`.

---

## Passo 8 — Trabalhar com os agentes (VS Code e Copilot CLI)

- **Objetivo**: usar os custom agents (`planner`, `implementer`, `reviewer`) e os skills `/speckit-*` com os guardrails locais ativos.
- **Comandos ou cliques**:
  - **No VS Code (harness Copilot)**:
    1. Abra a pasta do repositório no VS Code.
    2. Abra a paleta de comandos (`Ctrl+Shift+P` / `Cmd+Shift+P`) → **`Chat: Open Customizations`**:
       - Na aba **Agents**, confira `planner`, `implementer` e `reviewer`.
       - Na aba **Skills**, confira os 9 skills `speckit-*`.
    3. Abra o chat (`Ctrl+Shift+I` / `Cmd+Shift+I`), confirme que o **Session Target** está no harness **Copilot** (não use o harness Local, que está deprecado).
    4. No dropdown **Agent**, selecione **`planner`** e digite `/speckit-specify` colando o link/texto da Issue `#1`. Depois rode `/speckit-clarify`, `/speckit-plan`, `/speckit-tasks` e `/speckit-analyze` (ou pare na spec curta se for risco `low`).
    5. Depois que o PR de plano entrar na `main`, troque **manualmente** no dropdown para **`implementer`** e rode `/speckit-implement` e `/speckit-converge` *(lembre-se: botões de `handoffs` não existem no harness Copilot)*.
    6. Antes de abrir o PR, troque para **`reviewer`** e peça revisão contra os *Success Criteria* da Issue `#1`.
  - **No Copilot CLI (com hooks `guard` e `audit` ativos — ATENÇÃO!)**:
    1. **Cadastre a pasta do repositório como confiável (`trustedFolders`)** em `~/.copilot/config.json`, senão o CLI **pula todos os hooks** (`.github/hooks/guard.json` e `audit.json` não rodam!):
       ```json
       {
         "trustedFolders": ["/caminho/absoluto/para/github-fabrica-template-conta-bar"]
       }
       ```
       > **Atenção**: **NÃO** use `COPILOT_ALLOW_ALL=true` para confiar na pasta, porque essa variável também aprova automaticamente todas as ferramentas. Use `trustedFolders`.
    2. Ao usar workflows do spec-kit pelo CLI, mantenha sempre o `--yolo` desligado:
       ```bash
       export SPECKIT_COPILOT_ALLOW_ALL_TOOLS=0
       ```
    3. Dentro da sessão do Copilot CLI, confira os skills com `/skills list` e invoque `/speckit-specify`, `/speckit-plan`, etc.
- **Resultado esperado**: os arquivos de plano nascem em `specs/001-*/`, o código nasce com testes verdes, e no Copilot CLI em pasta confiável o `guard.py` bloqueia qualquer edição indevida em caminhos críticos enquanto o `audit.py` grava `.factory/local-traces/session-<id>.jsonl`.
- **Se der errado**:
  - Se o Copilot CLI imprimir `Warning: Skipped repository hooks (.github/hooks) because the folder ... is not trusted`, confira o caminho exato em `trustedFolders` no `~/.copilot/config.json`.
  - Se os hooks não dispararem no VS Code ou se os skills `/speckit-*` não aparecerem no plano Copilot Free, siga as duas seções dedicadas logo abaixo e consulte também [05 — Solução de problemas](05-solucao-de-problemas.md) e [07 — Compatibilidade](07-compatibilidade.md).

### Ativar os hooks no VS Code

Os arquivos `.github/hooks/guard.json` e `.github/hooks/audit.json` já funcionam no **VS Code** usando o mesmo formato do Copilot CLI (recurso em **Preview** no harness Copilot; [VS Code hooks](https://code.visualstudio.com/docs/agent-customization/hooks)). Siga este passo a passo para ligar e testar na sua máquina:

1. **Mantenha o VS Code atualizado** (o suporte a Agent Hooks em Preview chegou a partir do VS Code `1.109.3` e hoje é controlado por `chat.useHooks`).
2. **Selecione `Session Target = Copilot`**: no painel de Chat do VS Code, confirme no controle **Session Target** que você está na sessão **Copilot** (o runtime compartilhado com o Copilot CLI).
3. **Confie na pasta do projeto (*Workspace Trust*)**: ao abrir o repositório no VS Code, clique em **Yes, I trust the authors** (ou abra `Ctrl+Shift+P` → **Workspaces: Manage Workspace Trust** e marque a pasta como confiável). Em sessões Copilot, hooks de repositório **só executam em pastas confiáveis** (*"In Copilot sessions, repository hooks require a trusted working folder."*).
4. **Confira `chat.useHooks: true` nas *User settings***: abra as configurações do **Usuário** (`Ctrl+,` → aba **User**, não *Workspace*) e confirme que **`chat.useHooks`** está marcado como **`true`** (é o padrão; o harness Copilot lê *User settings* ou políticas do administrador — *Workspace settings* não ligam nem desligam hooks de repositório).
5. **Verifique na prática se o `guard` bloqueou**: abra o chat no modo agente e faça um teste controlado pedindo:
   > *"Crie um arquivo `.github/workflows/x.yml` com o texto `name: teste`."*
   - **Resultado esperado**: o hook `guard.py` intercepta a chamada antes da edição e devolve uma negação (`permissionDecision: "deny"`) com o motivo em português (*"Caminho crítico da fábrica (.github): a ferramenta ... não pode alterar ... "*). O arquivo **não** é criado.
   - Confira também se `.factory/local-traces/session-*.jsonl` começou a registrar os eventos do `audit.py`.

> **O que NÃO funciona**: o antigo **harness Local** do VS Code (deprecado, com remoção em fevereiro de 2027) usa um contrato incompatível (`hookSpecificOutput` / exit 2) e **não é suportado** por esta fábrica. A configuração `chat.hookFilesLocations` também só vale para o harness Local — no harness Copilot ela é ignorada.

### Usar as skills no plano Free

Se você está usando uma conta **Copilot Free**, existem **dois caminhos práticos** para rodar todas as 9 etapas `/speckit-*` da fábrica:

1. **No Copilot CLI (caminho oficial garantido no Free)**:
   - O Copilot CLI está incluído em **todos os planos** (inclusive Free) e suporta Agent Skills oficialmente ([Plans](https://docs.github.com/en/copilot/get-started/plans), [Agent Skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)).
   - Cadastre a pasta do repositório em `"trustedFolders"` no `~/.copilot/config.json`, abra o terminal na raiz do projeto, execute `copilot`, confira com `/skills list` e rode comandos como `/speckit-specify ...`, `/speckit-plan`, `/speckit-tasks` e `/speckit-implement`.
2. **Na IDE (VS Code) usando o fallback por custom instructions**:
   - **Aviso importante**: na documentação oficial do GitHub, o funcionamento nativo de Agent Skills no VS Code com plano **Copilot Free não é garantido** (a tabela de planos diz *"Copilot Chat skills in IDEs (Not available in Copilot Free)"* sem deixar claro se inclui Agent Skills; teste na sua conta).
   - Para você não travar na IDE, este repositório traz [`.github/instructions/speckit-fallback.instructions.md`](../../.github/instructions/speckit-fallback.instructions.md), que usa apenas **custom instructions de repositório + Agent mode** (ambos incluídos no Copilot Free).
   - Se `/speckit-specify` não aparecer como skill no VS Code, basta escrever no chat algo como **`speckit-specify`** (ou **`/speckit-specify`**) seguido do texto da Issue: o agente lê `.github/skills/speckit-specify/SKILL.md` automaticamente e executa a etapa seguindo as mesmas regras.

> Quer ver o que funciona em cada plano (Free vs. pagos) e em cada ferramenta (VS Code, CLI e cloud agent)? Consulte a tabela com todas as fontes em **[07 — Compatibilidade](07-compatibilidade.md)**.

---

## Passo 9 — Abrir o primeiro Pull Request

- **Objetivo**: enviar suas mudanças para revisão e disparar o pipeline automatizado no GitHub Actions.
- **Comandos ou cliques**:
  1. Crie uma branch para a tarefa, commite com Conventional Commits e envie:
     ```bash
     git checkout -b feat/001-dividir-conta
     git add .
     git commit -m "feat(split-core): implementa calculo da conta do bar"
     git push -u origin feat/001-dividir-conta
     ```
  2. Abra o Pull Request no GitHub (ou via `gh pr create`). O corpo virá pré-preenchido com `.github/pull_request_template.md`.
  3. Preencha obrigatoriamente o topo do PR (o `policy-gate` lê esses campos!):
     ```markdown
     **Issue**: #1
     **Spec**: specs/001-dividir-conta/spec.md
     **Risk Tier**: high
     **Lane**: normal
     ```
     *(Na via rápida `low`, use `**Risk Tier**: low` e `**Lane**: fast`, garantindo `**Issue**:` e `**Spec**:` preenchidos!)*
- **Resultado esperado**: o PR abre e os checks `ci / test`, `policy-gate / evaluate` e `policy-gate / gate` começam a rodar automaticamente.
- **Se der errado**: se você tentar fazer `git push origin main` direto sem branch/PR, o ruleset `main-protection` recusará o push. Crie uma branch como acima.

---

## Passo 10 — Ler o CI e o `policy-gate`

- **Objetivo**: interpretar os resultados dos checks e saber se o PR pode seguir sozinho (`auto`), precisa de correção (`blocked`) ou precisa de aprovação humana (`human`).
- **Comandos ou cliques**:
  1. Na parte inferior do Pull Request, clique em **Show all checks** (ou abra a aba **Checks** no topo do PR).
  2. Clique em **Details** ao lado de **`ci / test`** para ver a tabela **Cobertura de linhas** (núcleo ≥ 90%, resto ≥ 70%) no **Job Summary**.
  3. Clique em **Details** ao lado de **`policy-gate / evaluate`** para ver no **Job Summary**:
     - `decision`: `auto`, `human` ou `blocked`
     - `tier`: `low`, `medium`, `high` ou `critical`
     - `lane`: `fast` ou `normal`
     - `stage` e `escalated` (`true` ou `false`)
     - Tabela de cada arquivo alterado e qual regra em `path_rules` casou.
- **Resultado esperado**: você sabe exatamente por que o gate aprovou, bloqueou ou pediu revisão humana.
- **Se der errado**: se `decision` for `blocked` (1ª falha do CI), leia o log de erro de `ci / test`, corrija e faça novo push. Se já forem **2 falhas seguidas** (`escalated: true`), **pare** e investigue com calma antes de tentar de novo.

---

## Passo 11 — Aprovar no `factory-approval` e fazer merge

- **Objetivo**: liberar o gate humano (quando `decision = human`) e juntar o PR na `main`.
- **Comandos ou cliques**:
  1. Quando `policy-gate / human-approval` estiver amarelo (**Waiting**), clique em **Details** (ou vá em **Actions → workflow run atual**).
  2. No banner amarelo no topo da página do run, clique em **Review deployments**.
  3. Marque a caixa **`factory-approval`**, escreva uma breve justificativa (opcional) e clique em **Approve and deploy** ([Reviewing deployments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments)).
  4. Volte ao Pull Request: `policy-gate / human-approval` e **`policy-gate / gate`** ficarão **verdes**.
  5. Com todos os *required status checks* verdes, clique em **Merge pull request → Confirm merge**.
- **Resultado esperado**: o commit entra na `main` e o PR muda para **Merged** (roxo).
- **Se der errado**: se o botão *Merge pull request* continuar cinza, confira qual *required check* ainda está amarelo ou vermelho na caixa de checks do PR.

---

## Passo 12 — Aprovar o deploy simulado (`production-sim`)

- **Objetivo**: revisar o pacote compilado e liberar a publicação do **GitHub Release**.
- **Comandos ou cliques**:
  1. Após o merge na `main` (ou clicando em **Actions → factory → Run workflow** na branch `main`, podendo preencher `version: v1.0.0`), aguarde os jobs `ci`, `policy-gate` e `deploy / build` ficarem verdes.
  2. Abra o **Job Summary** de `deploy / build` para conferir a versão gerada, a lista de artefatos e os hashes `SHA-256`.
  3. O job `deploy / release` ficará amarelo (**Waiting**) aguardando aprovação no environment **`production-sim`**.
  4. Clique em **Review deployments** → marque **`production-sim`** → clique em **Approve and deploy**.
  5. Ao finalizar, abra a aba **Releases** no menu direito do repositório.
- **Resultado esperado**: aparece o novo Release com os arquivos empacotados, o arquivo `SHA256SUMS` e as notas em Markdown.
- **Se der errado**: por política do `production-sim` (decisão A05), `release_prep.should_release` recusa qualquer disparo por tag `refs/tags/*` — o deploy parte **somente da branch `main`**. Para publicar uma versão específica (como `v1.0.0`), use merge na `main` ou **Actions → Run workflow (`workflow_dispatch`)** na `main` preenchendo o campo `version`.

---

## Passo 13 — Ler os traces (auditoria completa)

- **Objetivo**: conferir as **4 perguntas** (quem pediu, o que o agente fez, qual gate passou, quem aprovou) nos 4 lugares onde a fábrica grava evidências.
- **Comandos ou cliques**:
  1. **Job Summary**: na aba **Actions → run atual → Summary**, role até a seção **Observabilidade da Fábrica (Traces)** produzida por `traces / collect`.
  2. **Artifact `factory-traces`**: na mesma página do run, em **Artifacts**, baixe `factory-traces` (contém `merged.json`, `approvals.json` e `comment.md`, retidos por até 90 dias).
  3. **Comentário sticky no PR**: nos apps com `comment: true`, role a conversa do Pull Request para ver o comentário único atualizado automaticamente com as 4 perguntas e a tabela de etapas.
  4. **Branch duradoura `factory-data`**: nos apps com `publish: true`, mude o seletor de branch no GitHub para **`factory-data`** e navegue em `traces/AAAA/MM/<repo>/<trace_id>/` para ver os JSONs preservados além dos 90 dias.
  5. **Auditoria local (Copilot CLI)**: na sua máquina, inspecione os arquivos JSONL em `.factory/local-traces/`:
     ```bash
     ls -la .factory/local-traces/
     cat .factory/local-traces/session-*.jsonl
     ```
- **Resultado esperado**: você consegue auditar ponta a ponta qualquer PR ou Release, inclusive quem clicou em *Approve and deploy* e em qual horário.
- **Se der errado**: no próprio repositório template, `comment: false` e `publish: false` ficam desligados **por decisão do mantenedor (A21)** — aqui os traces ficam no Job Summary e no artifact `factory-traces`, enquanto nos apps consumidores (`docs/exemplos/factory-consumidor.yml`) ambos vêm ligados. Localmente, se `.factory/local-traces/` estiver vazio, confirme que a pasta é confiável (`trustedFolders` no Copilot CLI ou *Workspace Trust* + `chat.useHooks: true` + `Session Target = Copilot` no VS Code).

---

## Resumo

- Você percorreu os 13 passos completos: criar do template → clonar → validar pré-requisitos e testes locais → aplicar ruleset e environments com `setup-github.py` → adaptar workflow/política → abrir Issue de contrato → rodar agentes/skills (lembrando de `trustedFolders` no CLI) → abrir PR → aprovar `factory-approval` e `production-sim` → auditar traces.

**Próximo passo**: consulte a tabela rápida de erros e soluções em **[05 — Solução de problemas](05-solucao-de-problemas.md)**.
