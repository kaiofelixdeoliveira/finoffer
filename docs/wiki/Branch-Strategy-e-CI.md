# Branch Strategy e CI

Documentado em [ADR-011](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-011-branch-strategy-ci-ai-review.md).

## Branches

| Branch | Propósito | Quem pode fazer push |
|--------|-----------|---------------------|
| `main` | Branch padrão; código aceito | Apenas via PR ou release workflow |
| `develop` | Integração contínua de features | PRs de `feature/*`, `fix/*`, `docs/*` |
| `homolog` | Pré-produção | Automático via promote-homolog workflow |
| `stable` | Versão estável versionada | Apenas via release workflow |

## Fluxo completo

```
feature/X  ──PR──►  develop  ──CI verde──►  homolog  ──validação manual──►  stable  ──►  main
                                (auto)                      (manual)
```

## Workflows GitHub Actions

### `ci.yml` — roda em toda PR e push

Gates em ordem:

1. **Lint** (`ruff check + format --check`) — paralelo
2. **Typecheck** (`mypy strict`) — paralelo
3. **Testes unitários** (`pytest`, sem banco) — após lint+typecheck
4. **Testes de integração** (`pytest` + PostgreSQL 16 + Redis 7) — após lint+typecheck
5. **AI Review** (`Claude Haiku`) — apenas em PRs, posta comentário, bloqueia em critical/high
6. **Security** (`pip-audit + bandit`) — após lint
7. **CI Passed** — job de agregação, gate final

### `promote-homolog.yml` — roda em push em `develop`

- Verifica que o gate CI Passed está verde no SHA
- Faz merge `develop → homolog` automaticamente

### `release.yml` — manual via workflow dispatch

Inputs: `version` (semver ex: `0.2.0`), `source_branch` (default: `homolog`)

Passos:
1. Valida formato semver
2. Verifica CI Passed no branch de origem
3. Cria tag `v0.2.0`
4. Merge `homolog → stable`
5. Merge `stable → main`
6. Cria GitHub Release com notas automáticas

## AI Review — como funciona

Script: `.github/scripts/ai_review.py`

- Pega o diff da PR (`src/`, `tests/`)
- Envia para Claude Haiku via API Anthropic
- Analisa: correctness, segurança, tenant isolation, async correctness
- Posta comentário na PR com findings classificados
- **Bloqueia CI apenas em findings `critical` ou `high`**
- Findings `medium`/`low` são informativos

**Secret necessário:** `ANTHROPIC_API_KEY` em Settings → Secrets → Actions.

## Configurando proteção de branches (manual)

No GitHub, configure em Settings → Branches → Add rule para cada branch:

**Para `main`, `homolog`, `stable`:**
- Require a pull request before merging
- Require status checks to pass: `CI Passed`
- Do not allow bypassing the above settings

**Para `develop`:**
- Require a pull request before merging
- Require at least 1 approval
- Require status checks to pass: `CI Passed`
