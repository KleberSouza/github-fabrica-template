# Constitution — Princípios da Fábrica

> **Constitution** = As leis inegociáveis do projeto. Toda etapa seguinte (spec, plan, tasks, implement) precisa respeitar esses princípios.

**Versão**: 1.0.2 (rev1-documentacao)  
**Última atualização**: 6 dez 2026  
**Status**: Base do template (será customizada para cada app na etapa a1)

---

## 1. Contratos escritos sempre

**Princípio**: Nenhum trabalho começa sem um contrato escrito.

**Por quê**: "Acho que está bom" vira "o teste passou". Contratos transformam opinião em critério verificável.

**Como aplicar**:
- Toda issue usa o formulário **Contrato de Tarefa** (Inputs, Outputs, Success criteria, Out of scope, Risk tier)
- Toda spec lista os requisitos verificáveis
- Todo Success criterion vira pelo menos um teste automatizado

**Violação**: Implementar sem ler a issue/spec; código sem testes; critério de pronto ambíguo.

---

## 2. Testes antes do merge

**Princípio**: Todo PR precisa de testes automatizados que cubram os Success criteria.

**Por quê**: Se não tem teste, não dá para saber se funciona. Se não dá para saber se funciona, não está pronto.

**Como aplicar**:
- **Cobertura mínima**: 90% em pacotes core (regras de negócio), 70% no resto
- Testes rodam no CI antes do merge (required check)
- Success criteria do contrato viram casos de teste (unitários, integração ou contrato)
- TDD obrigatório em código crítico (cálculos, validações, transformações de dados)

**Violação**: PR sem testes; cobertura abaixo do mínimo; Success criterion sem teste correspondente.

---

## 3. Nunca quebrar a main

**Princípio**: A branch `main` precisa estar sempre em estado deployable.

**Por quê**: Se a main quebra, todo mundo para. O trabalho vira consertar, não avançar.

**Como aplicar**:
- Todo merge passa pelo CI (testes, lint, build) como required check
- Required checks do ruleset: `ci / test` (obrigatório hoje), `ci / contract` (quando o app definir `contract-command`) e `policy-gate / gate` (nos apps com `enforce: true`)
- Merge só com checks verdes
- Se um commit quebrar a main, reverter imediatamente ou consertar em < 1 hora

**Violação**: Merge com check vermelho; commit direto na main sem PR; push --force na main.

---

## 4. Caminhos críticos são protegidos

**Princípio**: Certos caminhos só podem ser alterados por humanos ou após aprovação explícita.

**Por quê**: Uma mudança acidental nesses arquivos pode desligar os guardrails, afrouxar a política de autonomia ou quebrar o pipeline.

**Caminhos críticos**:
- `.github/` (workflows, hooks, instruções, agentes, issue templates)
- `.factory/` (executor, política de autonomia, scripts)
- `.specify/memory/` (constitution)
- `specs/*/contracts/` (contratos de API, quando houver)
- Migrations de banco de dados (quando houver, ex: `supabase/migrations/`)

**Como aplicar**:
- Hook `preToolUse` nega edições nesses caminhos (criado na etapa t0.4; no Copilot CLI exige pasta em `trustedFolders`)
- Alterações fora de `specs/` em um PR fazem o `policy-gate` classificar a etapa como `merge_review` (exigindo aprovação humana em `medium`/`high`/`critical`), e o `reviewer` verifica o escopo do PR de plano
- PRs que tocam caminhos críticos têm risk tier `critical` e passam por `factory-approval`

**Violação**: Agente edita `.github/workflows/` sem autorização; PR de plano altera código do app.

---

## 5. Dados íntegros e determinísticos

**Princípio**: Dados monetários, quantidades e medidas devem ser armazenados de forma íntegra, sem perda de precisão.

**Por quê**: 0,1 + 0,2 ≠ 0,3 em ponto flutuante. Dinheiro não desaparece por causa de arredondamento.

**Como aplicar** (exemplos genéricos):
- Valores monetários em **centavos inteiros** (tipo `number` ou `integer`), nunca em reais com casas decimais (tipo `float` ou `Decimal`)
- Quantidades fracionárias em milésimos, microlitros ou outra unidade inteira apropriada
- Divisões não exatas: todos recebem a parte inteira; resto distribuído de forma **determinística** (ex: ordem alfabética, ordem de ID, regra da aplicação)
- A soma das partes tem de ser **exatamente** o total (nenhum centavo some, nenhum centavo é criado)

**Violação**: Usar `float` ou `double` para dinheiro; arredondamento que faz a soma das partes ≠ total; divisão de resto aleatória.

---

## 6. Via rápida só para risco low

**Princípio**: A via rápida (fast lane) só pode ser usada para mudanças de risco `low`.

**Por quê**: Mudanças de risco médio, alto ou crítico exigem clarify, plan e tasks para reduzir erros.

**Como aplicar**:
- **Via rápida** (risk tier `low`): contrato da issue + spec curta, sem clarify/plan/tasks. Ex.: corrigir texto, ajustar cor, atualizar doc.
- **Via normal** (risk tier `medium`/`high`/`critical`): fluxo completo (clarify, plan, tasks, analyze).

**Violação**: Usar via rápida para risk tier `medium` ou superior; pular o plano numa mudança de regra de negócio.

---

## 7. Commits atômicos e reversíveis

**Princípio**: Cada commit deve ser uma unidade lógica de mudança, com mensagem descritiva e passível de reverter.

**Por quê**: Se algo der errado, você consegue reverter só o commit problemático, sem desfazer todo o trabalho.

**Como aplicar**:
- Mensagens de commit seguem **Conventional Commits**: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`
- Cada commit compila e passa nos testes (commits intermediários quebrados não entram na main)
- Commits grandes são quebrados em pequenos (ex: 1 commit = adicionar campo no modelo; outro = adicionar validação; outro = adicionar teste)

**Violação**: Commit com mensagem vaga ("fix", "update"); commit que quebra a build; commit gigante com 20 arquivos mudados sem relação.

---

## 8. Observabilidade de ponta a ponta

**Princípio**: Para qualquer PR, conseguimos responder: quem pediu, o que o agente fez, qual gate passou, quem aprovou.

**Por quê**: Sem observabilidade, não dá para aprender com erros, auditar decisões ou melhorar a política.

**Como aplicar**:
- Traces estruturados (JSON) gravados em cada etapa e publicados na branch `factory-data` (criado na etapa t0.8)
- Job summaries no GitHub Actions mostram decisões e métricas
- Histórico de aprovações nos environments (`factory-approval`, `production-sim`)
- Hooks `sessionStart`, `postToolUse` e `postToolUseFailure` registram ações do agente localmente (criado na etapa t0.8)

**Violação**: Decisão importante sem registro; trace incompleto ou ausente; não conseguir responder "quem aprovou o plano?".

---

## 9. Falhar rápido e explicitamente

**Princípio**: Quando algo está errado, falhar imediatamente com mensagem clara, em vez de seguir com estado inválido.

**Por quê**: Erros silenciosos viram bugs em produção. Erros explícitos são consertados antes do merge.

**Como aplicar**:
- Validações de entrada no começo da função (fail-fast)
- Tipos estritos (TypeScript strict mode, Zod, contratos de API validados)
- Erros com mensagens úteis: "Item sem consumidor na linha 3" > "Invalid input"
- Testes que esperam falha: `expect(() => divide(0)).toThrow("Division by zero")`

**Violação**: Função retorna `null` em vez de lançar erro; validação frouxa que deixa estado inválido passar; mensagem de erro genérica.

---

## 10. Política de autonomia é versionada e auditável

**Princípio**: As regras de quando o agente pode seguir sozinho (auto) ou precisa parar e chamar alguém (human) ficam num arquivo versionado.

**Por quê**: Se a política não está escrita, ela não existe. Se não está versionada, não dá para auditar quem mudou o quê.

**Como aplicar**:
- Política em `.factory/autonomy-policy.yml` (criado na etapa t0.6)
- O policy-gate lê a política da `main`, nunca da branch do agente
- Mudar a política é mudar um arquivo `critical`, que passa por `factory-approval`
- Hard gates (deploy, ruleset) não podem ser afrouxados pela política

**Violação**: Política só na cabeça do time; agente lê a política da própria branch (pode mudar a regra do jogo); gate humano ignorado.

---

## 🔄 Como atualizar esta constitution

A constitution é **caminho crítico**. Para alterá-la:

1. Abrir uma issue com **Contrato de Tarefa**, risk tier `critical`
2. Um humano aplica a mudança em `.specify/memory/constitution.md` (agentes como o `planner` podem sugerir o texto, mas não editam arquivos protegidos)
3. PR de constitution passa pelo environment `factory-approval` (gate humano)
4. Depois de aprovada, todas as etapas seguintes respeitam a nova versão

**Nunca** edite a constitution direto na branch de código. Sempre via PR de constitution, aprovado por humano.

---

## 📚 Referências

- [MS Learn: Reliable workflows](https://learn.microsoft.com/pt-br/training/modules/design-agent-architecture-integration/6-reliable-workflows)
- [GitHub: Custom agents configuration](https://docs.github.com/en/copilot/reference/custom-agents-configuration)
- [GitHub: Hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference)
- [GitHub: Reuse workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)
- [github/spec-kit](https://github.com/github/spec-kit)

---

**Esta constitution é a base do template**. Quando você criar um app a partir deste template (etapa a1), customize-a com os princípios específicos do seu app (ex.: regras de negócio fechadas, stack escolhida, convenções de código).
