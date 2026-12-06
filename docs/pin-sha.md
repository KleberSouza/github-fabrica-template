# Pinning por SHA completo vs. Tag (`@v1`)

Este guia explica por que fixar (*pin*) GitHub Actions e *reusable workflows* por **SHA completo de commit** em vez de usar apenas tags como `@v1`, como descobrir o SHA correto e qual é a política adotada nesta fábrica.

---

## 1. Tag vs. SHA: qual é a diferença?

Imagine um caderno de receitas com páginas numeradas:

- Uma **git tag** (como `v1` ou `v7.0.1`) é como um **post-it** colado na borda de uma página. Ele é fácil de ler, mas qualquer pessoa com permissão de escrita no repositório pode descolar o post-it e colá-lo em outra página — ou seja, **uma tag é um ponteiro mutável**.
- Um **commit SHA** completo (um código hexadecimal de 40 caracteres, como `3d3c42e5aac5ba805825da76410c181273ba90b1`) é a **impressão digital matemática** do conteúdo exato daquele commit. Se um único caractere de qualquer arquivo mudar, o SHA muda completamente — ou seja, **um SHA é imutável**.

### O ataque da tag movida (*supply-chain attack*)

Quando um workflow chama uma action de terceiros usando uma tag:

```yaml
# Risco: se o dono da action (ou um invasor) mover a tag v7, seu CI roda código novo sem aviso
uses: actions/checkout@v7
```

Se a conta daquela action sofrer invasão e o invasor apontar a tag `v7` para um commit malicioso (por exemplo, um script que lê variáveis de ambiente e segredos do runner), **todos os repositórios que usam `@v7` passam a executar o código malicioso automaticamente** na próxima execução do CI.

Quando você fixa o **SHA completo**:

```yaml
# Seguro: sempre executa exatamente este commit, mesmo se a tag v7.0.1 for movida
uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
```

Mesmo que alguém mova a tag `v7.0.1` no repositório remoto, o GitHub Actions continuará baixando o commit exato `3d3c42e5...`.

### Decisão adotada nesta fábrica

Adotamos um equilíbrio pragmático, claramente diferenciado entre terceiros e o próprio template:

1. **Actions de terceiros (`actions/*`)**: **sempre pinadas por SHA completo** com comentário de versão (`# vX.Y.Z`), atualizadas semanalmente pelo Dependabot.
2. **Nosso próprio reusable workflow (`github-fabrica-template`)**:
   - **No dia a dia / laboratório**: apps consumidores usam `@v1` para receber melhorias e correções do template sem precisar abrir PR em cada app.
   - **Em produção (e como resposta mais segura na prova GH-600)**: prefira **SHA completo** (com comentário `# v1`), aceitando o custo de atualizar a referência via PR quando quiser adotar uma nova versão.

---

## 2. Como encontrar o SHA completo de uma tag

Existem três formas principais de obter o SHA de 40 caracteres:

### Forma A: pela interface web do GitHub

1. Abra o repositório da action ou do template no GitHub.
2. Troque o seletor de branch/tag para a tag desejada (ex.: `v7.0.1` ou `v1`), ou abra a aba **Releases / Tags** e clique no commit associado.
3. Na página do commit, clique no botão **Copy full SHA** (ícone de prancheta ao lado do hash curto) para copiar os 40 caracteres completos.

### Forma B: localmente com `git` (atenção a tag leve vs. anotada!)

O Git possui dois tipos de tag:

- **Tag leve (*lightweight tag*)**, criada com `git tag v1`: aponta **diretamente** para o commit.
- **Tag anotada (*annotated tag*)**, criada com `git tag -a v1 -m "mensagem"`: cria um **objeto de tag** próprio (com autor, data e mensagem) que *aponta* para o commit.

Por isso, tenha cuidado com `git rev-parse`:

```bash
# Para tag leve, já devolve o SHA do commit.
# Para tag anotada, devolve o SHA do OBJETO da tag (NÃO do commit!).
git rev-parse v1

# Forma segura para QUALQUER tipo de tag (dereferencia até o commit real):
git rev-parse v1^{commit}
```

Se você usar o SHA do objeto de uma tag anotada em vez do commit, alguns linters e verificadores reclamam ou falham ao comparar com o histórico de commits. Sempre dereferencie com `^{commit}`.

### Forma C: via GitHub CLI (`gh api`)

Para consultar uma tag de qualquer repositório público sem cloná-lo:

```bash
gh api repos/OWNER/REPO/git/ref/tags/TAG
```

Exemplo real:

```bash
gh api repos/actions/checkout/git/ref/tags/v7.0.1
```

Observe os campos `object.type` e `object.sha` da resposta JSON:

- Se `"type": "commit"` (tag leve ou já apontando para commit): o campo `"sha"` já é o **SHA completo do commit**.
- Se `"type": "tag"` (tag anotada): o campo `"sha"` é o do **objeto de tag**. Faça uma segunda chamada para dereferenciar até o commit:

```bash
gh api repos/OWNER/REPO/git/tags/<SHA_DO_OBJETO_TAG> --jq '.object.sha'
```

---

## 3. Formato recomendado e automação com Dependabot

O formato padronizado nesta fábrica combina segurança (SHA) com legibilidade humana (comentário):

```yaml
uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
```

Manter SHAs atualizados na mão é trabalhoso. Para automatizar isso, configuramos o **Dependabot** em [`.github/dependabot.yml`](../.github/dependabot.yml):

- `package-ecosystem: "github-actions"` monitora todas as actions referenciadas em `.github/workflows/`.
- `schedule.interval: "weekly"` verifica novas versões uma vez por semana.
- `commit-message.prefix: "chore(ci)"` mantém os commits no padrão Conventional Commits.
- `groups` agrupa todas as atualizações de actions em um único PR semanal em vez de abrir vários PRs separados.
- Quando uma nova versão sai, o Dependabot abre um PR atualizando **tanto o SHA de 40 caracteres quanto o comentário `# vX.Y.Z`**.

---

## 4. Endurecimento opcional no repositório (`sha_pinning_required`)

O GitHub oferece uma configuração no nível de repositório (e de organização) chamada **"Require actions to be pinned to a full-length commit SHA"**, exposta na API de permissões do GitHub Actions pelo campo booleano `sha_pinning_required`.

Quando ligada (`sha_pinning_required: true`), o GitHub **bloqueia a execução** de qualquer workflow que referencie uma action ou reusable workflow de terceiros sem um SHA de 40 caracteres.

**Estado atual neste repositório**: mantemos **`sha_pinning_required: false`** (NÃO ligada) para que o laboratório continue compatível com exemplos educativos usando `@v1` em repositórios consumidores. Em ambientes corporativos ou de produção, ativar essa opção é uma prática recomendada de endurecimento (*hardening*).

---

## 5. Tabela de actions pinadas na base `v1`

Todas as actions de terceiros usadas nos workflows deste repositório foram resolvidas via `gh api repos/<OWNER>/<REPO>/git/ref/tags/<TAG>` em 5 dez 2026 (todas apontando diretamente para commit):

| Action | Versão | SHA completo (40 caracteres) | Uso nos workflows |
|---|---|---|---|
| `actions/checkout` | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` | Checkout do repo chamador e sparse-checkout de scripts do template |
| `actions/setup-node` | `v7.2.0` | `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` | Configuração opcional de Node.js em apps consumidores |
| `actions/setup-python` | `v7.1.0` | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | Configuração opcional de Python |
| `actions/upload-artifact` | `v7.0.2` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | Envio de relatórios de cobertura, `release-bundle` e traces |
| `actions/download-artifact` | `v8.0.2` | `9000827ccba6bdab643e8b6fd33ac0654aef8333` | Download de `release-bundle` (`reusable-deploy.yml`) e `factory-trace-*`/`factory-traces` (`reusable-trace.yml`) |

---

## 6. Como um app consumidor chama o reusable workflow (`@v1` vs. SHA)

Em desenvolvimento (conforme [`docs/exemplos/ci-consumidor.yml`](exemplos/ci-consumidor.yml)):

```yaml
jobs:
  ci:
    uses: KleberSouza/github-fabrica-template/.github/workflows/reusable-ci.yml@v1
    with:
      node-version-file: '.nvmrc'
      install-command: 'npm ci'
      test-command: 'npm test -- --coverage --coverageReporters=json-summary'
      coverage-file: 'coverage/coverage-summary.json'
      coverage-core-path: 'packages/split-core'
      coverage-core-min: 90
      coverage-default-min: 70
```

Em produção (pinado por SHA completo obtido com `gh api repos/KleberSouza/github-fabrica-template/git/ref/tags/v1`):

```yaml
jobs:
  ci:
    uses: KleberSouza/github-fabrica-template/.github/workflows/reusable-ci.yml@<SHA_COMPLETO_DE_40_CARACTERES> # v1
    with:
      node-version-file: '.nvmrc'
      install-command: 'npm ci'
      test-command: 'npm test -- --coverage --coverageReporters=json-summary'
      coverage-file: 'coverage/coverage-summary.json'
      coverage-core-path: 'packages/split-core'
      coverage-core-min: 90
      coverage-default-min: 70
```

Note que, para workflows no **mesmo repositório** (como `.github/workflows/ci.yml` chamando `./.github/workflows/reusable-ci.yml`), não se usa `@ref`: o GitHub sempre executa o arquivo do próprio commit do workflow chamador.
