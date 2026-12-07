# github-fabrica-template

Template base de uma **fábrica de agentes de IA** para desenvolvimento guiado por especificação (*Spec-Driven Development*) com GitHub Copilot e GitHub Actions. Assim como numa montadora, este repositório é a **planta da fábrica** (contratos, agentes, guardrails e pipelines reutilizáveis), e cada app criado a partir dele — como o exemplo **`conta-bar`** — é um carro produzido na linha de montagem. Também serve como laboratório prático para o exame **GitHub GH-600**.

## Status atual — Base `v1` concluída

- [x] Etapas `t0.1` a `t0.8` (incluindo `t0.3.1-skills`) concluídas e mergeadas na `main` (PRs `#1` a `#9`).
- [x] Tag anotada **`v1`** publicada na `main` (`b10f228`) para consumo de *reusable workflows*.
- [x] Repositório **público** com **Template repository** (`isTemplate: true`) ligado (necessário para *required reviewers* nos planos Free, Pro e Team).
- [x] Ruleset `main-protection` ativo (`ci / test`, 0 aprovações de PR, sem force-push/delete, `bypass_actors: []`).
- [x] Environments `factory-approval` e `production-sim` criados com *required reviewers* e `prevent_self_review: false`.
- [x] Hook de auditoria local (`audit.json` / `audit.py`) testado ao vivo no Copilot CLI `1.0.121` (requer pasta em `trustedFolders`).
- *(Modo seguro no próprio template — decisão do mantenedor)*: `policy-gate` roda com `enforce: false`, deploy com `dry-run: true` (somente a partir da `main`; tags `refs/tags/*` são recusadas) e traces com `comment: false` e `publish: false` de propósito (sem comentar em PRs nem criar `factory-data` aqui; nos apps consumidores tudo vem ligado em [`docs/exemplos/factory-consumidor.yml`](docs/exemplos/factory-consumidor.yml)).

## Comece por aqui

Leia o guia completo em **[`docs/guia/`](docs/guia/README.md)** (escrito em passos simples para iniciantes):

1. **[01 — Visão geral](docs/guia/01-visao-geral.md)** — o que é a fábrica, pronto vs. futuro e pré-requisitos
2. **[02 — Arquitetura](docs/guia/02-arquitetura.md)** — componentes, diagrama, camadas de defesa, *reusable workflows* e árvore de arquivos
3. **[03 — Fluxos de trabalho](docs/guia/03-fluxos.md)** — feature normal, via rápida, falhas, deploy simulado e auditoria
4. **[04 — Como usar passo a passo](docs/guia/04-como-usar.md)** — 13 passos para criar e operar seu app do zero (inclui hooks no VS Code e skills no plano Free)
5. **[05 — Solução de problemas](docs/guia/05-solucao-de-problemas.md)** — sintomas comuns, causas e correções
6. **[06 — Mapa para o exame GH-600](docs/guia/06-mapa-gh600.md)** — domínios D1–D6, pesos, plano de estudos e onde praticar
7. **[07 — Compatibilidade](docs/guia/07-compatibilidade.md)** — tabela plano × superfície × recurso (Copilot Free vs. pagos, com fontes oficiais)
8. **[Glossário](docs/guia/glossario.md)** — 65 termos técnicos explicados com exemplos no `conta-bar`

## Mapa rápido de pastas

| Pasta / arquivo | Para quê serve |
|---|---|
| [`docs/guia/`](docs/guia/README.md) | Documentação principal, passo a passo da base `v1` e fontes oficiais |
| [`docs/exemplos/`](docs/exemplos/) | Callers prontos para apps consumidores (use [`factory-consumidor.yml`](docs/exemplos/factory-consumidor.yml)) |
| [`docs/pin-sha.md`](docs/pin-sha.md) | Guia de pinning de actions e workflows por SHA completo vs. `@v1` |
| [`docs/etapas/`](docs/etapas/README.md) | Índice e lições históricas das etapas `t0.1` a `t0.8` + roteiro do app (`a1`–`a7`) |
| [`.github/`](.github/) | Workflows reutilizáveis, custom agents, skills `/speckit-*`, hooks, `CODEOWNERS`, ruleset e templates |
| [`.factory/`](.factory/) | `executor.yml` (`local`), `autonomy-policy.yml`, `trace.schema.json` e scripts Python |
| [`.specify/`](.specify/) | `memory/constitution.md` (leis do projeto), templates e workflow base do spec-kit |
| [`scripts/setup-github.py`](scripts/setup-github.py) | Script idempotente (`--dry-run` / `--apply`) que configura ruleset e environments no GitHub |
| [`tests/`](tests/) | Suíte de testes unitários Python (meta: 90% núcleo / 70% resto) |
| [`AGENTS.md`](AGENTS.md) | Regras operacionais lidas diretamente pelos agentes de IA |

## Lições históricas por etapa (estudo GH-600)

Veja o índice completo e o roteiro do app `conta-bar` em **[`docs/etapas/README.md`](docs/etapas/README.md)**, ou acesse direto cada lição:
[`t0.1-esqueleto`](docs/etapas/t0.1-esqueleto.md) · [`t0.2-contratos`](docs/etapas/t0.2-contratos.md) · [`t0.3-agentes`](docs/etapas/t0.3-agentes.md) · [`t0.3.1-skills`](docs/etapas/t0.3.1-skills.md) · [`t0.4-guardrails`](docs/etapas/t0.4-guardrails.md) · [`t0.5-ci`](docs/etapas/t0.5-ci.md) · [`t0.6-politica`](docs/etapas/t0.6-politica.md) · [`t0.7-deploy`](docs/etapas/t0.7-deploy.md) · [`t0.8-traces`](docs/etapas/t0.8-traces.md)

## 📄 Licença

Este projeto é material educacional para estudo do exame GitHub GH-600. Use, copie, modifique e ensine livremente.

---

**Autor**: Kleber Souza · **Versão**: `v1` (`rev1-documentacao`, 6 dez 2026)
