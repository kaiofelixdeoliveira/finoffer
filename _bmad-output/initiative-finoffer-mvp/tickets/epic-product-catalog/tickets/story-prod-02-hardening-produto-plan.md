---
title: 'PROD-02 — Hardening e integração downstream do product_catalog'
type: feature
ticket: '2'
created: '2026-12-01'
status: built
baseline_revision: 'e3f4b9b2c81e858d92266d1110beb2d5b3487d1b'
route: full
route_source: pinned
risk: low
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** O módulo `product_catalog` tem CRUD completo (PROD-01) mas nenhum teste de integração com PostgreSQL real. Sem eles, o isolamento de tenants e a persistência completa de `eligibility_rules` não estão comprovados contra o banco de produção.

**Approach:** Adicionar `tests/integration/test_product_isolation.py` seguindo exatamente o padrão de `test_customer_isolation.py` (CUST-02): fixtures `client_a`/`client_b` compartilhadas do `integration/conftest.py` existente, cobrindo os 9 requisitos da story — isolamento de tenant, 404 para inexistente/cross-tenant, eligibility_rules round-trip, paginação, 409 de slug duplicado, e contrato de campos downstream.

## Boundaries & Constraints

**Always:**
- tenant_id apenas de `get_tenant_id()` — nunca de request body (C1)
- Reutilizar `TENANT_A_ID`, `TENANT_B_ID`, `client_a`, `client_b`, `_db_override` do `conftest.py` existente — não duplicar fixtures
- Testes de integração exigem `make docker-up` antes (PostgreSQL real)
- Alembic usa `DATABASE_URL_SYNC` (psycopg2), nunca asyncpg

**Never:**
- Modificar `tests/integration/conftest.py` — as fixtures já cobrem os dois tenants
- Implementar avaliação de eligibilidade (pertence a epic-eligibility)
- Adicionar endpoints PATCH ou DELETE (fora do escopo MVP)
- Tocar em `src/finoffer/modules/product_catalog/` — PROD-01 já está completo e mergeado

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| GET cross-tenant retorna 404 | tenant-B busca id de produto de tenant-A | 404 Not Found | sem vazar existência |
| GET lista não vaza tenant | tenant-B lista, tenant-A tem produtos | items só de tenant-B, tenant_a_id ausente | — |
| GET inexistente retorna 404 | UUID aleatório com tenant-A | 404 Not Found | — |
| eligibility_rules round-trip completo | POST com todos os campos (score_minimo, renda_minima, segmentos_permitidos, historico_excluido) | GET retorna idêntico ao enviado | — |
| eligibility_rules parcial aceito | POST com apenas score_minimo | 201, GET retorna só score_minimo | — |
| Contrato downstream exato | GET /v1/products/{id} | campos exatos: {id, tenant_id, nome, slug, tipo, descricao, eligibility_rules} | — |
| slug duplicado no mesmo tenant → 409 | dois POSTs com mesmo slug, mesmo tenant | segundo retorna 409 | não 500 |
| slug duplicado em tenants distintos → 201 | tenant-A e tenant-B com mesmo slug | ambos 201 | — |
| Paginação completa | tenant com 3 produtos, page=1&page_size=3 | total=3, len(items)=3; page=2 → items=[] | — |

</frozen-after-approval>

## Code Map

- `tests/integration/conftest.py` — fixtures `pg_engine` (cria/dropa schema PostgreSQL), `pg_session`, `_db_override` (inject na app), `client_a` (X-Tenant-Id: TENANT_A_ID), `client_b` (X-Tenant-Id: TENANT_B_ID); `TENANT_A_ID` e `TENANT_B_ID` importáveis — **não modificar**
- `tests/integration/test_customer_isolation.py` — referência de padrão: imports, estrutura de testes, uso de `client_a`/`client_b`, assertion de isolamento
- `tests/integration/__init__.py` — existe, vazio
- `tests/integration/test_product_isolation.py` — **criar**: 9 testes de integração cobrindo I/O Matrix completo
- `src/finoffer/modules/product_catalog/schemas.py` — `EligibilityRules` (score_minimo, renda_minima, segmentos_permitidos, historico_excluido — todos opcionais), `ProductResponse` (from_attributes=True com model_validator para coerção de historico_excluido)
- `src/finoffer/modules/product_catalog/models.py` — `Product(TenantBase)` com `eligibility_rules: Mapped[dict[str, Any]]` como JSON — PostgreSQL persiste sem transformação adicional

## Tasks & Acceptance

**Execution:**
- [x] `tests/integration/test_product_isolation.py` — criar com 9 testes de integração: (1) GET cross-tenant → 404, (2) GET lista não vaza entre tenants, (3) GET UUID inexistente → 404, (4) eligibility_rules round-trip completo, (5) eligibility_rules parcial aceito, (6) contrato downstream exato, (7) slug duplicado mesmo tenant → 409, (8) slug duplicado tenants distintos → 201, (9) paginação — importar fixtures do conftest existente

**Acceptance Criteria:**
- Given banco PostgreSQL com dois tenants, when GET /v1/products/{id_de_tenant_a} com X-Tenant-Id: tenant-B, then 404 (isolamento)
- Given tenant-B lista, when tenant-A tem produtos, then nenhum produto de tenant-A aparece na resposta de tenant-B
- Given eligibility_rules com todos os campos enviados no POST, when GET /v1/products/{id}, then campos retornados são byte-a-byte idênticos aos enviados
- Given POST com eligibility_rules parcial (apenas score_minimo), when GET, then apenas score_minimo presente
- Given GET /v1/products/{id}, when resposta 200, then campos exatos {id, tenant_id, nome, slug, tipo, descricao, eligibility_rules} sem extras
- Given slug duplicado no mesmo tenant, when segundo POST, then 409 (não 500)
- Given mesmo slug em tenants distintos, when ambos POSTam, then ambos 201
- Given tenant com 3 produtos, when page=1&page_size=3, then total=3 e len(items)=3; page=2 → items=[]
- `uv run pytest tests/integration/test_product_isolation.py -v` todos passam com PostgreSQL disponível

## Implementation Notes

- Created `tests/integration/test_product_isolation.py` with 9 integration tests
- All 9 I/O Matrix scenarios covered: cross-tenant 404, list isolation, nonexistent 404, eligibility_rules full/partial round-trip, exact response contract, slug duplicate 409, cross-tenant slug 201, pagination (full page + empty second page)
- Followed `test_customer_isolation.py` pattern exactly: imports `TENANT_A_ID` from conftest, uses `client_a`/`client_b` fixtures, zero new fixtures
- mypy src/ 0 errors; ruff 0 issues; ruff format clean; 37/37 unit tests pass (no regressions)
- Integration tests require `make docker-up` — not runnable without PostgreSQL

## Plan Change Log

## Review Triage Log

Pass 1 (quick) — 0 findings. Todos os 9 critérios de aceitação cobertos; sem violações de AGENTS.md. Nenhum source de product_catalog tocado; conftest.py não modificado; fixtures reutilizadas sem redefinição.

## Design Notes

**Reutilização de fixtures:** O `integration/conftest.py` já oferece `client_a`, `client_b` e `_db_override` para o banco PostgreSQL real. Seguir exatamente o mesmo padrão de `test_customer_isolation.py`: importar `TENANT_A_ID` do conftest, usar `client_a`/`client_b` como parâmetros de fixture — zero duplicação.

**eligibility_rules round-trip:** PostgreSQL armazena JSON sem transformação adicional. `historico_excluido` é serializado como lista de strings UUID no service (`_rules_to_dict`) e coercido de volta para `list[uuid.UUID]` via `model_validator` no `ProductResponse`. O teste deve enviar UUIDs como strings e verificar que o retorno os preserva exatamente.

**Contrato downstream:** O campo `eligibility_rules` no GET deve retornar um objeto JSON completo — nunca `null`. Mesmo com `eligibility_rules: {}` no POST, o GET deve retornar `{}` (não null), porque o model tem `default=dict` e `nullable=False`.

## Verification

**Commands:**
- `uv run pytest tests/integration/test_product_isolation.py -v` -- expected: 9/9 passed (requer `make docker-up`)
- `uv run mypy src/ tests/` -- expected: 0 erros
- `uv run ruff check src/ tests/` -- expected: 0 issues
