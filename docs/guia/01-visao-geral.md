# 01 — Visão geral da fábrica

**Neste capítulo você vai aprender:**
1. O que é esta fábrica de agentes de IA e como funciona a analogia da fábrica de carros.
2. Qual é o exemplo prático usado em todo o guia (o app `conta-bar`).
3. O que já está pronto na base `v1` e o que é evolução futura.
4. Para quem este repositório foi feito e quais pré-requisitos instalar antes de começar.

---

## 1. O que é esta fábrica?

Uma **fábrica de agentes de IA** é um jeito organizado de desenvolver software com ajuda de inteligência artificial sem perder o controle da qualidade nem da segurança.

Em vez de pedir a um agente *"crie um app aí"* e torcer para dar certo, a fábrica trabalha com **Spec-Driven Development (SDD)** — desenvolvimento guiado por especificação. Antes de escrever código, você e os agentes registram por escrito:

1. **O que precisa ser feito** (um contrato escrito na Issue).
2. **Quais regras nunca podem ser quebradas** (a *constitution*, as leis do projeto).
3. **Como provar que ficou pronto** (critérios objetivos que viram testes automatizados).
4. **Quando o agente pode seguir sozinho e quando precisa chamar um humano** (uma política escrita em arquivo, chamada *policy-as-code*).

### A analogia da fábrica de carros

Pense numa montadora de automóveis:

- **A planta da fábrica** é o prédio com a linha de montagem, as fichas técnicas, os inspetores de qualidade e as travas de segurança das máquinas.
- **O carro** é o produto que sai dessa linha de montagem.

Neste projeto funciona exatamente igual:

| Na fábrica de carros | Na nossa fábrica de software | Onde fica |
|---|---|---|
| Planta da fábrica | Repositório **template** (`github-fabrica-template`) | Este repositório |
| Primeiro carro produzido | App de exemplo **`conta-bar`** (`github-fabrica-template-conta-bar`) | Novo repositório criado a partir do template |
| Ficha técnica do pedido | **Issue form** (contrato de tarefa) | `.github/ISSUE_TEMPLATE/task-contract.yml` |
| Normas internas da montadora | **Constitution** | `.specify/memory/constitution.md` |
| Operários especialistas | **Custom agents** (`planner`, `implementer`, `reviewer`) | `.github/agents/*.agent.md` |
| Trava de segurança na máquina | **Hooks** (`guard` e `audit`) | `.github/hooks/*.json` |
| Esteira automática de inspeção | **Reusable workflows** de CI, política, deploy e traces | `.github/workflows/reusable-*.yml` |
| Supervisor que aperta o botão final | **Environments** com *required reviewers* (`factory-approval` e `production-sim`) | Settings do repositório no GitHub |

### Duas formas de reaproveitamento

A fábrica reaproveita o trabalho de dois jeitos diferentes:

1. **Copiado uma vez (via Template repository)**: quando você cria um novo repositório a partir de um **template repository** (um repositório marcado como modelo no GitHub), o GitHub copia todos os arquivos de uma só vez e inicia um histórico limpo com um único commit ([Creating a repository from a template](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-repository-from-a-template)). Agentes, instruções, hooks, formulários e política vêm nessa cópia.
2. **Chamado sempre (via Reusable workflows)**: os pipelines de CI, avaliação de política, deploy simulado e traces moram **neste** repositório template. Cada app chama esses workflows remotamente usando `@v1` (uma tag de versão) ou um SHA fixo ([Reuse workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)). Se você melhorar um workflow no template e atualizar a tag `v1`, todos os apps passam a usar a melhoria.

> **Importante**: criar um repositório a partir de um template copia apenas os **arquivos**. Configurações do GitHub como **rulesets**, **environments** e **secrets** não são copiadas automaticamente — por isso existe o script `scripts/setup-github.py` (visto no capítulo [04 — Como usar](04-como-usar.md)).

---

## 2. O app de exemplo: `conta-bar`

Para explicar cada conceito sem ficar na teoria, este guia usa sempre o mesmo aplicativo de exemplo: o **`conta-bar`** (dividir a conta de um bar entre amigos).

Imagine que **Ana, Bruno e Carla** saíram juntos e fizeram o seguinte pedido:

- **Pizza**: R$ 60,00 dividida entre os três (R$ 20,00 cada).
- **2 cervejas**: R$ 24,00 divididas só entre Ana e Bruno (R$ 12,00 cada).
- **Refrigerante**: R$ 7,00 só para Carla.
- **Couvert artístico**: R$ 15,00 por pessoa, **obrigatório para todos da mesa**.
- **Taxa de serviço (10%)**: opcional para a mesa; quando ligada, incide sobre **itens + couvert**.

Resultado conferido:

- Subtotal dos itens: R$ 91,00 (Ana R$ 32,00, Bruno R$ 32,00, Carla R$ 27,00).
- Couvert: R$ 45,00 (R$ 15,00 cada).
- Base da taxa: R$ 136,00 (Ana R$ 47,00, Bruno R$ 47,00, Carla R$ 42,00).
- Taxa de 10%: R$ 13,60 (Ana R$ 4,70, Bruno R$ 4,70, Carla R$ 4,20).
- **Total da conta**: **R$ 149,60** (Ana **R$ 51,70**, Bruno **R$ 51,70**, Carla **R$ 46,20**).

Regras de ouro do cálculo (que viram testes automatizados):
1. Todo valor monetário é guardado em **centavos inteiros** (ex.: `14960` em vez de `149.60`), evitando erros de arredondamento de ponto flutuante (`0.1 + 0.2 != 0.3`).
2. Quando a divisão não é exata (ex.: R$ 50,00 / 3 = 1666 centavos e sobram 2 centavos), os centavos extras vão um a um em **ordem alfabética do nome** (Ana 1667, Bruno 1667, Carla 1666). Nenhum centavo some.

---

## 3. O que já está pronto (base `v1`) e o que é futuro

### O que já está pronto e funcionando hoje (base `v1`)

Todas as 9 etapas construtivas do template (`t0.1` a `t0.8`, incluindo a etapa corretiva `t0.3.1-skills`) já foram mergeadas na `main` (PRs `#1` a `#9`):

1. **Repositório configurado no GitHub**: público, com **Template repository** (`isTemplate: true`) ligado e tag anotada **`v1`** apontando para o fechamento da base (`b10f228`).
2. **Contratos e spec-kit**: Issue form (`task-contract.yml`), Pull Request template (`pull_request_template.md`), constitution base (`.specify/memory/constitution.md`) e os 9 comandos do spec-kit instalados como **Agent Skills** (`.github/skills/speckit-*/SKILL.md`).
3. **Agentes e instruções**: 3 custom agents (`planner`, `implementer`, `reviewer`), instruções gerais (`AGENTS.md`, `.github/copilot-instructions.md`), instruções de teste (`tests.instructions.md`) e executor configurado como `local` (`.factory/executor.yml`).
4. **Guardrails ativos**: hook `guard` (`preToolUse`), `CODEOWNERS`, ruleset `main-protection` aplicado ao vivo (exigindo PR com 0 aprovações e check `ci / test`, bloqueando force-push e deleção) e environments `factory-approval` e `production-sim` criados ao vivo.
5. **Pipelines reutilizáveis (`@v1`)**: `reusable-ci.yml` (com gate de cobertura 90% núcleo / 70% resto), `reusable-policy-gate.yml` (com `.factory/autonomy-policy.yml`), `reusable-deploy.yml` (deploy simulado com GitHub Release + `SHA256SUMS`) e `reusable-trace.yml` (consolidação de traces e resposta às 4 perguntas).
6. **Auditoria local testada ao vivo**: hook `audit` (`audit.json` / `audit.py`) testado ao vivo no Copilot CLI 1.0.121 em pasta confiável, gravando `.factory/local-traces/session-<id>.jsonl`.

> **Atenção ao modo seguro no próprio template (decisão do mantenedor)**: dentro deste repositório template (`.github/workflows/ci.yml`), o `policy-gate` roda em modo *report-only* (`enforce: false`), o deploy roda em `dry-run: true` e os traces rodam com `comment: false` e `publish: false` de propósito (sem comentar em PRs nem criar a branch `factory-data` aqui). Nos apps criados a partir do template (usando [`docs/exemplos/factory-consumidor.yml`](../exemplos/factory-consumidor.yml)), tudo isso vem ligado.

### O que fica para o futuro (fora da base `v1`)

1. **Construção do app `conta-bar` (`a1` a `a7`)**: criar o repositório `github-fabrica-template-conta-bar` a partir deste template e passar todas as etapas do app até o Release.
2. **Painel de métricas (`factory-dashboard.yml`)**: workflow futuro que lerá a branch `factory-data` para gerar indicadores (taxa de autonomia, pontos de falha, retries).
3. **Executores em nuvem (`copilot-cloud` e `cursor-cloud`)** e `copilot-setup-steps.yml`: o design prevê trocar `.factory/executor.yml` no futuro, sem mudar o pipeline. No laboratório atual, usamos apenas `executor: local`.
4. **Workflow customizado `.factory/workflows/sdd.yml`** e pasta **`docs/adr/`**: previstos no design inicial; hoje o repositório usa o workflow padrão gerado pelo spec-kit (`.specify/workflows/speckit/workflow.yml`), e os registros de decisão (`docs/adr/`) ficam previstos para a versão `t1.0`.
5. **Deploy em provedor real de nuvem** (Vercel, AWS, Supabase hospedado): fora do escopo do laboratório; o deploy da fábrica é simulado com GitHub Release.

---

## 4. Para quem é este repositório?

1. **Estudantes de graduação (a partir do 1º período)** que querem aprender engenharia de software moderna com Git, GitHub Actions e agentes de IA na prática.
2. **Desenvolvedores iniciantes em IA agêntica** que querem sair do "prompt solto no chat" e adotar especificações, testes automatizados e travas de segurança reais.
3. **Candidatos ao exame GitHub GH-600** (*GitHub Copilot / Agentic SDLC*): a fábrica pratica os 6 domínios do exame (contratos, ferramentas/hooks, estado, avaliação/traces, multiagente e guardrails).

---

## 5. Pré-requisitos (o que instalar e para quê)

Você **não precisa** de plano pago do GitHub para usar esta fábrica: o laboratório foi desenhado para funcionar em repositórios **públicos** na conta pessoal gratuita.

### Essenciais para usar o template

1. **Conta no GitHub (repositório público)**  
   Onde seus repositórios e automações do GitHub Actions ficam hospedados.  
   **Por que o repositório precisa ser público?** Segundo a documentação oficial do GitHub ([Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)), *"If you are on a GitHub Free, Pro, or Team plan, required reviewers are only available for public repositories."* Sem repositório público, os gates humanos (`factory-approval` e `production-sim`) não funcionam nesses planos (em repos privados, exigem Enterprise).

2. **`git`**  
   Sistema de controle de versão que guarda o histórico de mudanças (commits e branches) na sua máquina e sincroniza com o GitHub.

3. **`gh` (GitHub CLI)**  
   Ferramenta oficial de linha de comando do GitHub. Usamos para criar repositórios a partir do template, autenticar (`gh auth login`), aplicar ruleset e environments via `scripts/setup-github.py` e consultar execuções de workflows (`gh run list`).

4. **Python 3.12+** (e opcionalmente **`uv`**)  
   Linguagem usada pelos scripts da fábrica (`guard.py`, `audit.py`, `check_coverage.py`, `release_prep.py`, `policy.py`, `write_trace.py`, `publish_traces.py`, `setup-github.py`) e pelo `specify-cli` (spec-kit). O `uv` facilita rodar testes isolados com `uvx` sem precisar configurar ambiente virtual na mão — mas você também pode usar `python3 -m venv` + `pip`.

5. **VS Code com GitHub Copilot OU Copilot CLI**  
   Onde os agentes de IA rodam localmente (`executor: local`):
   - **VS Code (harness Copilot)**: o **harness** (motor que coordena modelo e ferramentas) atual e padrão é o **Copilot** ([VS Code custom agents](https://code.visualstudio.com/docs/agent-customization/custom-agents)), que compartilha o formato de **hooks** do CLI em Preview (exigindo pasta confiável via *Workspace Trust* e `chat.useHooks: true` nas User settings). O antigo harness **Local** está deprecado e será removido em fevereiro de 2027 ([migrate-customizations](https://code.visualstudio.com/docs/agent-customization/migrate-customizations)) — nossa fábrica **não** suporta o harness Local.
   - **Copilot CLI**: interface de terminal do Copilot, incluída em todos os planos ([Plans for GitHub Copilot](https://docs.github.com/en/copilot/get-started/plans)). É o caminho oficial para rodar `/speckit-*` no plano Free e onde os hooks de repositório (`.github/hooks/`) foram testados ao vivo por nós (versão `1.0.121`, em pasta confiável).
   - **Copilot Free e Agent Skills**: no **Copilot CLI**, Agent Skills funcionam em todos os planos; no **VS Code**, o Free **não é garantido** pela documentação oficial (a tabela de planos exclui *"Copilot Chat skills in IDEs"* no Free sem citar Agent Skills). Para quem prefere ficar na IDE no plano Free, criamos um fallback automático por custom instructions em `.github/instructions/speckit-fallback.instructions.md`. Veja a tabela completa com todas as fontes em **[07 — Compatibilidade](07-compatibilidade.md)**.

### Opcionais / só necessários depois (ao construir o app `conta-bar` ou validar workflows)

6. **Docker**: necessário se você quiser rodar o validador de workflows `actionlint` localmente (e depois para o banco Postgres local do Supabase).
7. **Node.js (LTS) + `pnpm` + Supabase CLI**: não são necessários para testar este template Python, mas serão usados quando você construir o app `conta-bar` (Next.js + NestJS + Postgres local).

> **Nota**: versões antigas do design citavam `jq` como pré-requisito para os hooks em shell. Os hooks reais da fábrica foram implementados em **Python padrão** (`guard.py` e `audit.py`), então **`jq` não é mais necessário**.

---

## Resumo

- A fábrica separa **planta** (`github-fabrica-template`) de **carro** (apps como o `conta-bar`), combinando arquivos copiados uma vez (template) com pipelines chamados sempre (`reusable workflows @v1`).
- Toda a base `v1` (`t0.1` a `t0.8`) já está pronta e aplicada na `main`, com ruleset, environments e tag `v1`.
- Para começar, você precisa de conta GitHub (repo público), `git`, `gh`, Python 3.12+ e VS Code com Copilot ou Copilot CLI.

**Próximo passo**: entenda como cada peça se encaixa em **[02 — Arquitetura da fábrica](02-arquitetura.md)**.
