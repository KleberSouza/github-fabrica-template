## 🔗 Contrato (Contract)

<!-- Link para a issue com o contrato de tarefa -->

**Issue**: #<!-- número da issue -->

**Spec**: <!-- caminho para specs/NNN-*/spec.md, se houver -->

**Risk Tier**: <!-- low | medium | high | critical -->

**Lane**: <!-- fast (via rápida) | normal (fluxo completo) -->

---

## 📝 Plano ou Spec Curta

<!-- 
Para FLUXO COMPLETO (via normal):
- Link para o plano aprovado (specs/NNN-*/plan.md)
- Link para as tasks (specs/NNN-*/tasks.md)

Para VIA RÁPIDA (via fast):
- Resumo da spec curta aqui (o quê e por quê, em poucas linhas)
-->

---

## ✅ Success Criteria (do contrato)

<!-- Copie os Success Criteria da issue. Marque cada um conforme for implementado. -->

- [ ] <!-- Success criterion 1 -->
- [ ] <!-- Success criterion 2 -->
- [ ] <!-- Success criterion 3 -->

---

## 🧪 Evidências (Evidence)

### Testes

<!-- Descreva os testes que cobrem os Success Criteria -->

- **Cobertura de testes**: <!-- ex: 92% no split-core, 75% no resto -->
- **Testes que passam**: <!-- ex: 42/42 -->
- **Testes de contrato**: <!-- ex: openapi.yaml validado contra a API -->

### Comandos para validar localmente

```bash
# Rodar testes
pnpm test

# Rodar testes com cobertura
pnpm test:coverage

# Lint
pnpm lint

# Build
pnpm build
```

### Screenshots ou gravações (se aplicável)

<!-- Adicione screenshots ou links para gravações de tela mostrando a funcionalidade -->

---

## ⚠️ Risco (Risk)

**Risk Tier**: <!-- low | medium | high | critical -->

### O que pode dar errado?

<!-- Liste os riscos potenciais desta mudança -->

- <!-- Risco 1 -->
- <!-- Risco 2 -->

### Como mitigar?

<!-- Descreva as estratégias de mitigação -->

- <!-- Mitigação 1 -->
- <!-- Mitigação 2 -->

---

## 🔄 Rollback

<!-- Como desfazer esta mudança se algo der errado em produção? -->

**Plano de rollback**:

1. <!-- Passo 1 do rollback -->
2. <!-- Passo 2 do rollback -->

**Tempo estimado de rollback**: <!-- ex: 5 minutos -->

**Impacto do rollback**: <!-- ex: Sem downtime; apenas reverte a feature -->

---

## 📋 Checklist (antes de mergear)

<!-- Marque cada item quando estiver pronto -->

- [ ] Li a issue e a spec (ou spec curta)
- [ ] Li a constitution (`.specify/memory/constitution.md`)
- [ ] Rodei `pnpm test` e todos os testes passaram
- [ ] Rodei `pnpm lint` e não há erros de estilo
- [ ] A cobertura está acima do mínimo (90% em pacotes core, 70% no resto)
- [ ] Não mexi em caminhos críticos sem autorização (`.github/`, `.factory/`, constitution)
- [ ] A mensagem de commit é descritiva e segue Conventional Commits
- [ ] Se for PR de spec/plano, contém só arquivos em `specs/`
- [ ] Se for PR de código, segue o plano aprovado (ou a spec curta, na via rápida)
- [ ] Todos os Success Criteria estão marcados ✅
- [ ] O policy-gate ficará verde (risk tier vs. policy)

---

## 🤖 Para o agente revisor

<!-- Instruções para o agente reviewer -->

**Foco da revisão**:

1. Conferir se todos os **Success Criteria** do contrato foram atendidos
2. Verificar se os **testes** cobrem os critérios verificáveis
3. Validar que nenhum **caminho crítico** foi alterado sem autorização
4. Confirmar que a **cobertura** está acima do mínimo
5. Checar se o código segue o **plano aprovado** (fluxo completo) ou a **spec curta** (via rápida)

**Lembrete**: O agente reviewer **não edita** nada. Apenas lê, analisa e comenta.
