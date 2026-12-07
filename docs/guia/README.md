# Guia da Fábrica de Agentes (`github-fabrica-template`)

Bem-vindo ao guia oficial do repositório **`github-fabrica-template`**. Ele foi escrito para quem está começando (inclusive alunos de 1º período) e explica, em tópicos numerados e linguagem simples, o que é a fábrica, como cada peça funciona e como criar e operar um aplicativo real — usando o exemplo do **`conta-bar`** (um app que divide a conta de um bar entre amigos).

> **Estado atual da base `v1`** (verificado em 06/12/2026): as etapas `t0.1` a `t0.8` já estão na branch `main`, a tag anotada `v1` está publicada, o repositório é público com **Template repository** ativo, o ruleset `main-protection` (`ci / test`) está ativo e os environments `factory-approval` e `production-sim` já foram criados.

---

## Ordem de leitura recomendada

Leia os capítulos na ordem abaixo. Cada capítulo começa com o que você vai aprender e termina com um resumo e o link para o próximo passo.

1. **[01 — Visão geral](01-visao-geral.md)**  
   Apresenta a ideia central da fábrica usando a analogia de uma fábrica de carros (planta = template, carro = app). Explica o que já está pronto na base `v1`, o que fica para o futuro, para quem este repositório foi feito e quais ferramentas você precisa instalar antes de começar.

2. **[02 — Arquitetura da fábrica](02-arquitetura.md)**  
   Percorre cada peça do repositório em tópicos numerados — do formulário de issue aos traces de auditoria — dizendo o que é, onde fica, quem usa e um exemplo no `conta-bar`. Traz o diagrama completo dos componentes, a tabela de camadas de defesa (*defense in depth*), o mapa dos *reusable workflows* e a árvore completa de arquivos comentada.

3. **[03 — Fluxos de trabalho](03-fluxos.md)**  
   Mostra passo a passo, com diagramas Mermaid, os cinco fluxos principais: feature normal (risco médio/alto), via rápida (risco baixo), falha com retentativa e escalonamento, deploy simulado com aprovação humana e trilha de auditoria (*traces*). Em cada fluxo, você vê quem age, onde clicar, o que aparece no Pull Request e o que pode dar errado.

4. **[04 — Como usar o repositório passo a passo](04-como-usar.md)**  
   Roteiro prático de 13 passos para sair do zero e colocar um novo app (como o `conta-bar`) rodando na fábrica: criar o repositório a partir do template, clonar, rodar testes locais, configurar ruleset e environments com `setup-github.py`, adaptar a política e os workflows, ativar os hooks no VS Code, usar as skills no plano Free (CLI ou fallback), abrir Pull Requests, aprovar gates e ler traces.

5. **[05 — Solução de problemas](05-solucao-de-problemas.md)**  
   Tabela direta de **sintoma → causa provável → como resolver** cobrindo os erros mais comuns no dia a dia: checks que não aparecem, jobs parados em *Waiting*, hooks que não disparam (no VS Code ou no CLI), skills no plano Free, cobertura abaixo do mínimo, deploy por tag recusado e push direto bloqueado.

6. **[06 — Mapa para o exame GH-600](06-mapa-gh600.md)**  
   Conecta os 6 domínios do exame **GitHub GH-600** (D1 a D6, com pesos) aos capítulos do guia, lições históricas e arquivos do repositório, incluindo o link do plano de estudos e os ajustes recentes do ecossistema Copilot (*Agent Skills* e remoção do harness *Local*).

7. **[07 — Compatibilidade: planos × superfícies × recursos](07-compatibilidade.md)**  
   Tabela factual (com fontes oficiais em cada célula) cruzando **Copilot Free** e **planos pagos (Pro / Pro+ / Business)** nas três superfícies (**VS Code harness Copilot**, **Copilot CLI** e **cloud agent**) para skills, hooks, custom agents, custom instructions e prompt files, além do porquê de não suportarmos o harness Local.

8. **[Glossário](glossario.md)**  
   Dicionário em ordem alfabética com 65 termos técnicos usados na fábrica e no GitHub (como *Agent*, *Artifact*, *chat.useHooks*, *Environment*, *Gate*, *Harness*, *Hook*, *Policy-as-code*, *Reusable workflow*, *Ruleset*, *SDD*, *Session Target*, *Trace* e *Workspace Trust*), cada um com definição simples e exemplo prático no `conta-bar`.

---

## Outros documentos úteis no repositório

- **[README.md](../../README.md)**: porta de entrada rápida, status da base `v1`, mapa de pastas e licença.
- **[AGENTS.md](../../AGENTS.md)**: regras operacionais lidas diretamente pelos agentes de IA.
- **[docs/pin-sha.md](../pin-sha.md)**: explicação detalhada sobre fixar actions e workflows por SHA completo de 40 caracteres vs. tag `@v1`.
- **[docs/exemplos/factory-consumidor.yml](../exemplos/factory-consumidor.yml)**: modelo completo de workflow para copiar nos apps criados a partir deste template.
- **[docs/etapas/README.md](../etapas/README.md)**: índice das lições históricas das etapas `t0.1` a `t0.8` (todas concluídas) e do roteiro futuro do app `conta-bar` (`a1` a `a7`).

---

## Fontes oficiais

Todas as afirmações técnicas deste guia e do repositório baseiam-se na documentação oficial consultada abaixo:

### Spec-kit e Agent Skills
- [github/spec-kit](https://github.com/github/spec-kit) (v1.4.8)
- [spec-kit: Copilot integration](https://github.github.com/spec-kit/integrations/copilot.html)
- [spec-kit: Agentic SDD](https://github.github.io/spec-kit/reference/agentic-sdd.html)
- [GitHub Docs: About Agent Skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills)
- [Agent Skills specification (agentskills.io)](https://agentskills.io/specification)

### GitHub Copilot, Custom Agents, Hooks e VS Code
- [GitHub Docs: Plans for GitHub Copilot](https://docs.github.com/en/copilot/get-started/plans)
- [GitHub Docs: Copilot feature matrix](https://docs.github.com/en/copilot/reference/copilot-feature-matrix)
- [GitHub Docs: Customization cheat sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)
- [GitHub Docs: GitHub Copilot CLI](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli)
- [GitHub Docs: Agent skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)
- [GitHub Docs: Custom agents](https://docs.github.com/en/copilot/concepts/customizations/custom-agents)
- [GitHub Docs: Custom agents configuration](https://docs.github.com/en/copilot/reference/custom-agents-configuration)
- [VS Code Docs: Agent hooks](https://code.visualstudio.com/docs/agent-customization/hooks)
- [VS Code Docs: Agent skills](https://code.visualstudio.com/docs/agent-customization/agent-skills)
- [VS Code Docs: AI settings](https://code.visualstudio.com/docs/agents/reference/ai-settings)
- [VS Code Docs: Migrate customizations (Local harness deprecation)](https://code.visualstudio.com/docs/agent-customization/migrate-customizations)
- [VS Code Docs: Custom agents](https://code.visualstudio.com/docs/agent-customization/custom-agents)
- [VS Code Docs: Custom agent file reference](https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference)
- [GitHub Changelog: VS Code retires the Local harness in February 2027](https://blog.github.com/changelog/2026-11-16-vs-code-retires-the-local-harness-in-february-2027/)
- [GitHub Docs: Add repository custom instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions)
- [GitHub Docs: GitHub Copilot hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference)
- [GitHub Docs: Copilot cloud agent — risks and mitigations](https://docs.github.com/en/copilot/concepts/agents/cloud-agent/risks-and-mitigations)
- [MS Learn: Reliable workflows](https://learn.microsoft.com/pt-br/training/modules/design-agent-architecture-integration/6-reliable-workflows)

### GitHub Repositories e GitHub Actions
- [GitHub Docs: Creating a repository from a template](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-repository-from-a-template)
- [GitHub Docs: About code owners](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners)
- [GitHub Docs: Reuse workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)
- [GitHub Docs: Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
- [GitHub Docs: Reviewing deployments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments)
- [GitHub Docs: Use `GITHUB_TOKEN` for authentication in workflows](https://docs.github.com/en/actions/concepts/security/github_token)
- [GitHub Docs: REST API — Get the review history for a workflow run (approvals)](https://docs.github.com/en/rest/actions/workflow-runs#get-the-review-history-for-a-workflow-run)
- [GitHub Docs: Removing workflow artifacts (retention)](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/remove-workflow-artifacts)
- [GitHub Changelog: Actions retention will cover checks, workflow runs, and statuses](https://github.blog/changelog/2026-07-17-actions-retention-will-cover-checks-workflow-runs-and-statuses/)

---

**Comece agora**: vá para o capítulo **[01 — Visão geral](01-visao-geral.md)**.
