# 07 — Compatibilidade: planos × superfícies × recursos

**Neste capítulo você vai aprender:**
1. Quais recursos de customização da fábrica (skills, hooks, custom agents, custom instructions e prompt files) funcionam no **Copilot Free** e nos **planos pagos (Pro / Pro+ / Business)**.
2. O que funciona em cada superfície: **VS Code (harness Copilot)**, **Copilot CLI** e **Copilot cloud agent**.
3. Por que **não suportamos o harness Local** do VS Code e qual é o caminho seguro se você usa conta **Copilot Free**.

> **Regra de honestidade deste capítulo**: quando a documentação oficial do GitHub ou do VS Code não confirma um recurso em um plano específico, marcamos explicitamente **"a doc não diz"** ou **"não garantido"**, sempre com o link da fonte oficial para você conferir.

---

## 1. Matriz: Plano × Superfície × Recurso

Legenda das células:
- **sim**: confirmado na documentação oficial.
- **não**: explicitamente indisponível ou não suportado naquela superfície/plano.
- **não garantido**: há ambiguidade na doc oficial; teste na sua conta ou use a alternativa recomendada.
- **a doc não diz**: a documentação oficial não afirma nem nega disponibilidade para aquele plano.

| Recurso | Plano | VS Code (harness Copilot) | Copilot CLI | Copilot cloud agent |
|---|---|---|---|---|
| **Agent Skills** (`.github/skills/speckit-*/SKILL.md`) | **Copilot Free** | **não garantido** (*a doc não diz* sobre Agent Skills no Free; a tabela de planos exclui *"Copilot Chat skills in IDEs"* no Free — use o CLI ou o fallback por instructions) ([plans](https://docs.github.com/en/copilot/get-started/plans), [agent-skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills), [vscode skills](https://code.visualstudio.com/docs/agent-customization/agent-skills)) | **sim** (CLI está incluído em todos os planos e suporta Agent Skills) ([plans](https://docs.github.com/en/copilot/get-started/plans), [agent-skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)) | **não** (cloud agent exige plano pago) ([plans](https://docs.github.com/en/copilot/get-started/plans), [agent-skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)) |
| **Agent Skills** (`.github/skills/speckit-*/SKILL.md`) | **Pagos (Pro / Pro+ / Business)** | **sim** (GA desde VS Code 1.109; `chat.useAgentSkills: true` por padrão) ([vscode skills](https://code.visualstudio.com/docs/agent-customization/agent-skills), [ai-settings](https://code.visualstudio.com/docs/agents/reference/ai-settings), [cheat-sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)) | **sim** ([agent-skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills), [cheat-sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)) | **sim** ([agent-skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills), [plans](https://docs.github.com/en/copilot/get-started/plans)) |
| **Hooks** (`.github/hooks/guard.json` e `audit.json`) | **Copilot Free** | **a doc não diz** (recurso em Preview; exige pasta confiável via *Workspace Trust* e `chat.useHooks: true` nas User settings; docs não citam restrição de plano) ([vscode hooks](https://code.visualstudio.com/docs/agent-customization/hooks), [ai-settings](https://code.visualstudio.com/docs/agents/reference/ai-settings), [plans](https://docs.github.com/en/copilot/get-started/plans)) | **a doc não diz** (CLI está em todos os planos e lista Hooks, mas `hooks-reference` e `plans` não mencionam Free; exige `trustedFolders`) ([copilot-cli](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli), [hooks-reference](https://docs.github.com/en/copilot/reference/hooks-reference), [plans](https://docs.github.com/en/copilot/get-started/plans)) | **não** (cloud agent exige plano pago) ([plans](https://docs.github.com/en/copilot/get-started/plans), [agent-skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)) |
| **Hooks** (`.github/hooks/guard.json` e `audit.json`) | **Pagos (Pro / Pro+ / Business)** | **sim** (em Preview; mesmo formato do CLI; exige *Workspace Trust* e `chat.useHooks: true` nas User settings) ([vscode hooks](https://code.visualstudio.com/docs/agent-customization/hooks), [ai-settings](https://code.visualstudio.com/docs/agents/reference/ai-settings), [hooks-reference](https://docs.github.com/en/copilot/reference/hooks-reference)) | **sim** (exige pasta em `trustedFolders` no `~/.copilot/config.json`) ([hooks-reference](https://docs.github.com/en/copilot/reference/hooks-reference), [copilot-cli](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli)) | **sim** ([hooks-reference](https://docs.github.com/en/copilot/reference/hooks-reference), [plans](https://docs.github.com/en/copilot/get-started/plans)) |
| **Custom agents** (`.github/agents/*.agent.md`) | **Copilot Free** | **a doc não diz** ([custom-agents](https://docs.github.com/en/copilot/concepts/customizations/custom-agents), [plans](https://docs.github.com/en/copilot/get-started/plans)) | **a doc não diz** (CLI está em todos os planos e lista Custom agents, mas `custom-agents` e `plans` não mencionam Free) ([copilot-cli](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli), [custom-agents](https://docs.github.com/en/copilot/concepts/customizations/custom-agents)) | **não** (cloud agent exige plano pago) ([plans](https://docs.github.com/en/copilot/get-started/plans)) |
| **Custom agents** (`.github/agents/*.agent.md`) | **Pagos (Pro / Pro+ / Business)** | **sim** ([custom-agents](https://docs.github.com/en/copilot/concepts/customizations/custom-agents), [agent file ref](https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference)) | **sim** ([copilot-cli](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli), [custom-agents](https://docs.github.com/en/copilot/concepts/customizations/custom-agents)) | **sim** ([custom-agents](https://docs.github.com/en/copilot/concepts/customizations/custom-agents), [plans](https://docs.github.com/en/copilot/get-started/plans)) |
| **Custom instructions** (`.github/copilot-instructions.md` e `.github/instructions/*.instructions.md`) | **Copilot Free** | **sim** (repositório e pessoais incluídas no Free; instruções de organização = não) ([plans](https://docs.github.com/en/copilot/get-started/plans), [cheat-sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)) | **sim** (repositório e pessoais incluídas; organização = não) ([plans](https://docs.github.com/en/copilot/get-started/plans), [copilot-cli](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli)) | **não** (cloud agent exige plano pago) ([plans](https://docs.github.com/en/copilot/get-started/plans)) |
| **Custom instructions** (`.github/copilot-instructions.md` e `.github/instructions/*.instructions.md`) | **Pagos (Pro / Pro+ / Business)** | **sim** ([plans](https://docs.github.com/en/copilot/get-started/plans), [cheat-sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)) | **sim** ([plans](https://docs.github.com/en/copilot/get-started/plans), [copilot-cli](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli)) | **sim** ([plans](https://docs.github.com/en/copilot/get-started/plans), [cheat-sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)) |
| **Prompt files** (`.github/prompts/*.prompt.md`) | **Copilot Free** | **não** (o harness Copilot **não carrega** `*.prompt.md`; eles só existem no harness Local deprecado) ([migrate](https://code.visualstudio.com/docs/agent-customization/migrate-customizations#convert-prompt-files-to-skills), [plans](https://docs.github.com/en/copilot/get-started/plans)) | **não** ([cheat-sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)) | **não** (cloud agent exige plano pago e não usa prompt files) ([plans](https://docs.github.com/en/copilot/get-started/plans), [cheat-sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)) |
| **Prompt files** (`.github/prompts/*.prompt.md`) | **Pagos (Pro / Pro+ / Business)** | **não** (o harness Copilot **não carrega** `*.prompt.md`; só no harness Local deprecado) ([migrate](https://code.visualstudio.com/docs/agent-customization/migrate-customizations#convert-prompt-files-to-skills)) | **não** ([cheat-sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)) | **não** ([cheat-sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)) |

---

## 2. Por que NÃO suportamos o harness Local do VS Code?

O VS Code teve durante um tempo dois motores (*harnesses*) para agentes:
1. **Harness Copilot** (atual e padrão): compartilha o mesmo runtime e formato de hooks do **Copilot CLI** (`.github/hooks/*.json`, `version: 1`, `preToolUse`, decisão `permissionDecision` no topo do JSON) e usa **Agent Skills** (`.github/skills/`).
2. **Harness Local** (legado): foi **deprecado** e tem remoção marcada para **fevereiro de 2027** ([migrate-customizations](https://code.visualstudio.com/docs/agent-customization/migrate-customizations)). Ele exige um contrato de hooks incompatível (`hookSpecificOutput` em vez de `permissionDecision` no topo, além de nomes de ferramentas legados como `#edit/editFiles` e `#execute/runInTerminal`) e é o único lugar onde `*.prompt.md` e `handoffs` funcionam.

Para manter a fábrica simples, segura e alinhada com o futuro do Copilot, **esta fábrica suporta apenas o harness Copilot** (tanto no VS Code quanto no Copilot CLI). Sempre verifique se o controle **Session Target** no VS Code está em **Copilot**.

---

## 3. Resumo prático para quem está no Copilot Free

Se você é estudante ou está testando com uma conta **Copilot Free**, não precisa travar:

1. **Para rodar `/speckit-*` oficialmente**: use o **Copilot CLI** (`copilot` dentro da pasta cadastrada em `trustedFolders`). O CLI vem em todos os planos e suporta Agent Skills diretamente.
2. **Para continuar dentro do VS Code**: use o **fallback por custom instructions** em [`.github/instructions/speckit-fallback.instructions.md`](../../.github/instructions/speckit-fallback.instructions.md). Como custom instructions de repositório e Agent mode estão incluídos no Copilot Free, basta pedir `speckit-specify ...` (ou qualquer uma das 9 etapas) no chat e o agente lê o arquivo `.github/skills/speckit-<etapa>/SKILL.md` e segue suas instruções.
3. **Para ativar os hooks no VS Code**: siga o passo a passo na seção **"Ativar os hooks no VS Code"** do capítulo [04 — Como usar](04-como-usar.md) (pasta confiável + `Session Target = Copilot` + `chat.useHooks: true` nas User settings) e teste com um pedido bloqueado em `.github/workflows/x.yml`.

---

## Resumo

- No **Copilot Free**, o caminho documentado e garantido para `/speckit-*` é o **Copilot CLI**; na IDE, o fallback por **custom instructions** resolve a incerteza sem depender de prompt files legados.
- **Hooks** no VS Code funcionam em Preview no **harness Copilot** (mesmo schema do CLI) desde que a pasta seja confiável e `chat.useHooks` esteja `true` nas User settings.
- **Prompt files** e o **harness Local** ficam de fora por estarem deprecados (remoção em fevereiro de 2027).

**Próximo passo**: consulte a definição simples de cada termo técnico no **[Glossário](glossario.md)**.
