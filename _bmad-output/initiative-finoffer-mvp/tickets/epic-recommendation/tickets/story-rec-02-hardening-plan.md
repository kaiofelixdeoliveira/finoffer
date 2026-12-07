---
title: 'REC-02 — Hardening: testes de contrato, tenant isolation e determinismo'
type: feature
ticket: 2
created: '2026-12-07'
status: in-progress
baseline_revision: 'f9eca48'
route: oneshot
route_source: auto
risk: low
review: quick
review_source: pinned
lenses_ran: []
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** REC-01 entregou testes unitários focados na lógica interna. REC-02 adiciona testes de hardening focados em invariantes HTTP: tenant isolation de ponta a ponta (200 próprio + 404 alheio no mesmo teste), determinismo 3×, contrato exato do response, edge cases via endpoint (sem produtos, score clamp), e ranker sem I/O externo.

**Approach:** Arquivo separado `test_rec02_hardening.py` com 6 testes mapeando 1:1 com os requirements do ticket. Sem alteração em código de produção.

## Boundaries & Constraints

**Always:**
- Apenas testes — zero mudança em arquivos de `src/`
- Usar `AsyncClient` + SQLite in-memory (mesmo padrão de `tests/conftest.py`)
- Determinismo verificado sem mocks adicionais
- Nenhum teste chama LLM real

**Never:**
- Modificar código de produção
- Duplicar literalmente testes já existentes em `test_recommendation.py`

</frozen-after-approval>

## Code Map

- `tests/modules/recommendation/test_rec02_hardening.py` — CRIAR: 6 testes de hardening

## Tasks & Acceptance

**Execution:**
- [ ] `tests/modules/recommendation/test_rec02_hardening.py` — CRIAR com 6 testes cobrindo os requirements do ticket

**Acceptance Criteria:**
- Tenant isolation HTTP: tenant-A retorna 200; tenant-A consultando customer de tenant-B retorna 404 — no mesmo teste ✓
- Determinismo 3×: responses idênticos ✓
- Contrato do response: campos exatos ✓
- Sem produtos no tenant: 200, `offers=[]`, `total_products=0` ✓
- Score clamp via endpoint: score em [0.0, 1.0] ✓
- ranker sem I/O: `rank_offers()` retorna sem side effects ✓
- `make test`, `make lint`, `make typecheck` passam ✓

## Verification

**Commands:**
- `uv run pytest tests/modules/recommendation/test_rec02_hardening.py -v` -- expected: 6 testes passam
- `uv run pytest --tb=short -q --ignore=tests/integration` -- expected: suite completa verde
- `uv run ruff check tests/modules/recommendation/test_rec02_hardening.py` -- expected: sem erros
- `uv run mypy src/finoffer/modules/recommendation/` -- expected: zero erros
