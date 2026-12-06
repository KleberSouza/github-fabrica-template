# Guia da Fábrica de Agentes (`github-fabrica-template`)

Bem-vindo ao guia oficial do repositório **`github-fabrica-template`**. Ele foi escrito para quem está começando (inclusive alunos de 1º período) e explica, em tópicos numerados e linguagem simples, o que é a fábrica, como cada peça funciona e como criar e operar um aplicativo real — usando o exemplo do **`conta-bar`** (um app que divide a conta de um bar entre amigos).

> **Estado atual da base `v1`** (verificado em 06/12/2026): as etapas `t0.1` a `t0.8` já estão na branch `main`, a tag anotada `v1` está publicada, o repositório é público com **Template repository** ativo, o ruleset `main-protection` (`ci / test`) está ativo e os environments `factory-approval` e `production-sim` já foram criados.

---

## Ordem de leitura recomendada

Leia os capítulos na ordem abaixo. Cada capítulo começa com o que você vai aprender e termina com um resumo e o link para o próximo passo.

1. **[01 — Visão geral](01-visao-geral.md)**  
   Apresenta a ideia central da fábrica usando a analogia de uma fábrica de carros (planta = template, carro = app). Explica o que já está pronto na base `v1`, o que fica para o futuro, para quem este repositório foi feito e quais ferramentas você precisa instalar antes de começar.

2. **[02 — Arquitetura da fábrica](02-arquitetura.md)**  
   Percorre cada peça do repositório em tópicos numerados — do formulário de issue aos traces de auditoria — dizendo o que é, onde fica, quem usa e um exemplo no `conta-bar`. Traz o diagrama completo dos componentes, a tabela de camadas de defesa (*defense in depth*) e o mapa de todos os *reusable workflows* com seus *inputs* e nomes exatos de *checks*.

3. **[03 — Fluxos de trabalho](03-fluxos.md)**  
   Mostra passo a passo, com diagramas Mermaid, os cinco fluxos principais: feature normal (risco médio/alto), via rápida (risco baixo), falha com retentativa e escalonamento, deploy simulado com aprovação humana e trilha de auditoria (*traces*). Em cada fluxo, você vê quem age, onde clicar, o que aparece no Pull Request e o que pode dar errado.

4. **[04 — Como usar o repositório passo a passo](04-como-usar.md)**  
   Roteiro prático de 13 passos para sair do zero e colocar um novo app (como o `conta-bar`) rodando na fábrica: criar o repositório a partir do template, clonar, rodar testes locais, configurar ruleset e environments com `setup-github.py`, adaptar a política e os workflows, trabalhar com os agentes, abrir Pull Requests, aprovar gates e ler traces.

5. **[05 — Solução de problemas](05-solucao-de-problemas.md)**  
   Tabela direta de **sintoma → causa provável → como resolver** cobrindo os erros mais comuns no dia a dia: checks que não aparecem, jobs parados em *Waiting*, hooks que não disparam fora de `trustedFolders`, prompt files no harness Copilot, cobertura abaixo do mínimo, deploy por tag recusado e push direto bloqueado.

6. **[Glossário](glossario.md)**  
   Dicionário em ordem alfabética com mais de 45 termos técnicos usados na fábrica e no GitHub (como *Agent*, *Artifact*, *Environment*, *Harness*, *Hook*, *Policy-as-code*, *Reusable workflow*, *Ruleset* e *Trace*), cada um com definição simples e exemplo prático no `conta-bar`.

---

## Outros documentos úteis no repositório

- **[README.md](../../README.md)**: porta de entrada rápida e mapa de pastas do repositório.
- **[AGENTS.md](../../AGENTS.md)**: regras operacionais lidas diretamente pelos agentes de IA.
- **[docs/pin-sha.md](../pin-sha.md)**: explicação detalhada sobre fixar actions e workflows por SHA completo de 40 caracteres vs. tag `@v1`.
- **[docs/exemplos/factory-consumidor.yml](../exemplos/factory-consumidor.yml)**: modelo completo de workflow para copiar nos apps criados a partir deste template.
- **[docs/etapas/](../etapas/)**: lições históricas das etapas `t0.1` a `t0.8` (úteis para estudar a evolução passo a passo e fazer mini-exercícios para o exame GH-600).

**Comece agora**: vá para o capítulo **[01 — Visão geral](01-visao-geral.md)**.
