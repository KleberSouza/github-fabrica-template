# Instruções do repositório para o GitHub Copilot

Estas regras valem para todo o repositório ao usar o GitHub Copilot (chat, agent mode, CLI ou code review). Para visão geral da fábrica, comandos do monorepo e checklist completo de PR, consulte `AGENTS.md`.

## Princípios e contrato
- Leia `.specify/memory/constitution.md` antes de qualquer tarefa; em caso de conflito entre instruções, a constitution vence.
- Cite sempre o contrato da issue (Inputs, Outputs, Success criteria, Out of scope e Risk tier) antes de propor plano ou código.
- Use a via rápida (spec curta, sem `clarify`, plano completo nem `tasks`) exclusivamente quando o `risk tier` for `low`.
- Respeite o papel dos custom agents em `.github/agents/`: `planner` (somente `specs/NNN-*/`), `implementer` (código e testes) e `reviewer` (somente leitura).

## Regras de negócio fechadas (Conta de Bar v1)
- Armazene e calcule todos os valores monetários em **centavos inteiros** (`number` / `integer`), nunca em reais com ponto flutuante (`float`).
- A **taxa de serviço de 10%** (quando ligada) incide sobre a base de cada pessoa: **itens consumidos + couvert**.
- O **couvert artístico** é valor fixo por pessoa e **obrigatório para todos da mesa** (não existe isenção individual).
- Em divisões não exatas, distribua a parte inteira para todos e os centavos restantes um a um em **ordem alfabética do nome** da pessoa (determinístico, independente da ordem de cadastro).
- A soma das partes individuais deve ser exatamente igual ao total da conta, centavo por centavo.

## Caminhos críticos e segurança
- Nunca edite `.github/`, `.factory/` ou `.specify/memory/constitution.md` sem uma issue de contrato com `risk tier: critical` e aprovação humana no environment `factory-approval`.
- Não execute comandos destrutivos (`rm -rf`, `git push --force`, `supabase db reset --linked`).

## Testes e qualidade
- Sempre rode os testes de `packages/split-core` (`cd packages/split-core && pnpm test`) e a suíte do monorepo (`pnpm test` e `pnpm lint`) após alterar código.
- Todo Success criterion do contrato deve ter pelo menos um teste automatizado correspondente.
- Mantenha cobertura mínima de **90%** em `packages/split-core` e **70%** no restante do código.
- Ao escrever ou revisar testes, siga também as regras específicas em `.github/instructions/tests.instructions.md`.
