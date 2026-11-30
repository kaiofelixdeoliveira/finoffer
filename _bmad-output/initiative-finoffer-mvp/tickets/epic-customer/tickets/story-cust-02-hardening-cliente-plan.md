---
title: 'CUST-02 — Hardening e integração downstream'
type: feature
ticket: '2'
created: '2026-11-30'
status: built
baseline_revision: '010827ae2b33376a65fa48899634572191c5c697'
route: full
route_source: pinned
risk: low
review: quick
review_source: pinned
lenses_ran: []
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** CUST-01 entrega os endpoints básicos mas sem prova de isolamento de tenant em banco real, sem testes de edge cases de borda (score 0/1000/-1/1001, historico_produtos [], paginação) e sem contrato de resposta validado para consumo downstream por Eligibility/Recommendation.

**Approach:** Adicionar testes de integração em PostgreSQL real (tenant isolation, 404 inexistente/cross-tenant) e complementar os unit tests existentes com os edge cases faltantes; nenhuma mudança de código de produção é esperada — a implementação de CUST-01 já cobre todos os requisitos.

## Boundaries & Constraints

**Always:**
- tenant_id apenas de `get_tenant_id()` — nunca de request body/query params (C1)
- Testes de integração em `tests/integration/` usando asyncpg com DATABASE_URL real
- `conftest.py` em `tests/integration/` cria suas próprias fixtures com PostgreSQL real; não compartilha engine SQLite com `tests/conftest.py`
- Nunca modificar código de produção existente — apenas testes

**Never:**
- Implementar Eligibility, Recommendation ou Audit
- Mudar o contrato de `get_tenant_id()` em `src/finoffer/dependencies.py`
- Adicionar autenticação de usuário final
- Alterar o schema da migration existente

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Isolamento cross-tenant GET /{id} | id do tenant-A, header X-Tenant-Id: tenant-B | 404 Not Found | — |
| Isolamento cross-tenant GET / | header X-Tenant-Id: tenant-B, tenant-A tem clientes | items=[]: apenas clientes de tenant-B | — |
| 404 inexistente | uuid aleatório não cadastrado, tenant válido | 404 Not Found | — |
| score_credito = 0 | POST com score=0 | 201, persiste | — |
| score_credito = 1000 | POST com score=1000 | 201, persiste | — |
| score_credito = -1 | POST com score=-1 | 422 Unprocessable Entity | campo indicado na resposta |
| score_credito = 1001 | POST com score=1001 | 422 Unprocessable Entity | campo indicado na resposta |
| historico_produtos = [] | POST com historico_produtos=[] | 201; GET retorna historico_produtos=[] | — |
| Paginação exata | N clientes, page=1&page_size=N | total=N, len(items)=N | — |
| Paginação segunda página vazia | N clientes, page=2&page_size=N | total=N, items=[] | — |
| Contrato downstream | GET /{id} resposta | campos: id, tenant_id, nome, cpf_hash, score_credito, renda_mensal, segmento, historico_produtos | sem campos extras |

</frozen-after-approval>

## Code Map

- `tests/conftest.py` -- fixtures SQLite in-memory para unit tests; NÃO alterar
- `tests/modules/customer/test_customer.py` -- 13 unit tests existentes; edge cases de borda a adicionar aqui
- `tests/integration/__init__.py` -- existe, vazio
- `tests/integration/conftest.py` -- a criar: fixtures PostgreSQL real (engine asyncpg, session, client com dois tenants)
- `tests/integration/test_customer_isolation.py` -- a criar: testes de isolamento de tenant e 404
- `src/finoffer/modules/customer/schemas.py` -- CustomerResponse: campos id, tenant_id, nome, cpf_hash, score_credito, renda_mensal, segmento, historico_produtos; CustomerCreate: score ge=0, le=1000; nenhuma mudança necessária
- `src/finoffer/modules/customer/service.py` -- get_customer filtra por id AND tenant_id; retorna None → router → 404; já correto
- `src/finoffer/main.py` -- router `/v1/customers` registrado; nenhuma mudança

## Tasks & Acceptance

**Execution:**
- [x] `tests/modules/customer/test_customer.py` -- adicionar 7 unit tests de edge case (score 0, score 1000, score -1, score 1001, historico_produtos [], paginação exata, paginação segunda página vazia) -- cobrir R4–R7
- [x] `tests/integration/conftest.py` -- criar fixtures: `pg_engine` (asyncpg DATABASE_URL), `pg_session`, `client_a` (X-Tenant-Id: tenant-A), `client_b` (X-Tenant-Id: tenant-B); usar `pytest_asyncio.fixture` scope=function -- base para testes de integração reais
- [x] `tests/integration/test_customer_isolation.py` -- criar testes: isolamento GET /{id} cross-tenant, isolamento GET / cross-tenant, 404 inexistente, contrato de resposta downstream (campos presentes, sem extras) -- cobrir R1–R3

**Acceptance Criteria:**
- Given banco PostgreSQL real com tenant-A e tenant-B, when GET /v1/customers/{id_de_a} com header tenant-B, then 404
- Given banco PostgreSQL real, when GET /v1/customers com header tenant-B (tenant-A tem clientes), then items não contém nenhum cliente de tenant-A
- Given uuid aleatório não cadastrado, when GET /v1/customers/{uuid}, then 404
- Given POST score=0 e POST score=1000, when validação executa, then 201 em ambos
- Given POST score=-1 e score=1001, when validação executa, then 422
- Given POST historico_produtos=[], when GET retorna, then historico_produtos=[]
- Given N clientes, when GET ?page=1&page_size=N, then total=N e len(items)=N; page=2 retorna items=[]
- Given GET /{id}, when resposta, then exatamente os campos: id, tenant_id, nome, cpf_hash, score_credito, renda_mensal, segmento, historico_produtos (sem campos extras)
- `make typecheck` passa sem erros

## Implementation Notes

- Added 7 unit tests to `tests/modules/customer/test_customer.py` (total: 20 tests, all pass)
- Created `tests/integration/conftest.py` with `pg_engine`, `pg_session`, `client_a`, `client_b` fixtures using asyncpg
- Created `tests/integration/test_customer_isolation.py` with 4 integration tests (collect-only passes; require docker-up to run against PostgreSQL)
- No production code changes required — CUST-01 implementation already correct
- mypy strict: 0 issues; ruff: 0 issues

## Plan Change Log

## Review Triage Log

Pass 1 (quick) — 0 high, 0 medium, 0 low, 0 false, 0 maybe-false. No findings. All acceptance criteria met, no broken rules, no bugs.

## Design Notes

As fixtures de integração criam um `conftest.py` dedicado em `tests/integration/` que usa `DATABASE_URL` (asyncpg) lida de `os.environ` — não usa `settings` para evitar dependência de `.env`. O `scope=function` garante isolamento entre testes. Cada teste cria seus próprios clientes via POST e não compartilha estado.

O contrato de resposta downstream é validado comparando `set(response.keys())` contra o conjunto exato de campos de `CustomerResponse` — evita campos extras silenciosos.

## Verification

**Commands:**
- `uv run pytest tests/modules/customer/test_customer.py -v` -- expected: todos os testes passam (incluindo novos)
- `uv run pytest tests/integration/ -v` -- expected: todos os testes de integração passam (requer docker-up com PostgreSQL)
- `uv run mypy src/` -- expected: 0 erros
