---
title: 'ELIG-02 — Hardening: testes de contrato, tenant isolation e determinismo'
type: feature
ticket: 2
created: '2026-12-03'
status: built
baseline_revision: 'c81368b4ff4e3e00e7c6d9d8e66c1d6e6b9e7a2f'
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

**Problem:** ELIG-01 entregou o engine e o endpoint, mas sem testes de integração HTTP que provem invariantes críticos: tenant isolation de ponta a ponta, determinismo programático e contrato exato do response. Os testes unitários existentes cobrem lógica de regras mas não verificam essas propriedades de forma explícita.

**Approach:** Adicionar um novo arquivo de testes de integração HTTP (`test_eligibility_hardening.py`) usando o mesmo padrão `AsyncClient` + SQLite in-memory já estabelecido por ELIG-01. Nenhuma mudança no código de produção — apenas testes.

## Boundaries & Constraints

**Always:**
- Testes usam `AsyncClient` + SQLite in-memory (mesmo padrão de `tests/conftest.py`)
- `TEST_TENANT_ID` e `OTHER_TENANT_ID` de `tests/conftest.py` — nunca hardcoded
- Determinismo verificado chamando o endpoint 3× e comparando responses com `==`
- tenant isolation verificada via HTTP completo (não apenas unit no service)

**Never:**
- Mudanças em código de produção (`src/`)
- Docker ou banco externo nos testes desta story
- Mocks do engine ou das funções de rules (o engine não tem estado externo)
- Duplicação exata de testes já em `test_eligibility.py` (complementar, não repetir)

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Tenant isolation customer (HTTP) | tenant-A avalia `customer_id` de tenant-B via TestClient | 404 sem vazar dados do tenant-B | — |
| Tenant isolation product (HTTP) | tenant-A avalia `product_id` de tenant-B via TestClient | 404 sem vazar dados do tenant-B | — |
| Determinismo 3× | mesmo `customer_id` + `product_id`, 3 chamadas seguidas | responses byte-idênticos (`eligible`, `criteria`, `detail`) | — |
| Contrato do response | avaliação bem-sucedida | exatamente: `eligible` bool, `customer_id` uuid, `product_id` uuid, `criteria` list[4] com `rule/passed/detail` | — |
| `historico_excluido: []` | produto com lista vazia explícita | `passed: true` (lista vazia ≠ None) | — |
| Sem I/O em rules.py | chamada direta às funções puras | retorno sem side effects verificável por teste sem mocks | — |

</frozen-after-approval>

## Code Map

- `tests/modules/eligibility/test_eligibility_hardening.py` — CRIAR: arquivo novo com todos os testes de hardening desta story
- `tests/modules/eligibility/test_eligibility.py` — LEITURA: padrão existente de `_create_customer` / `_create_product` / `AsyncClient`; NÃO MODIFICAR
- `tests/conftest.py` — `TEST_TENANT_ID`, `OTHER_TENANT_ID`, fixtures `client` e `db_session`; NÃO MODIFICAR
- `src/finoffer/modules/eligibility/rules.py` — referência para o teste de I/O (import e chamada direta); NÃO MODIFICAR
- `src/finoffer/modules/eligibility/schemas.py` — `EvaluateRequest`, `CriterionResult`, `EvaluationResponse`; campos esperados no contrato
- `src/finoffer/main.py` — `app` para `ASGITransport` nos testes de outro-tenant
- `tests/modules/eligibility/__init__.py` — existe (vazio); não criar nem modificar

## Tasks & Acceptance

**Execution:**
- [x] `tests/modules/eligibility/test_eligibility_hardening.py` — CRIADO com os 6 grupos de testes: (1) tenant isolation customer via HTTP, (2) tenant isolation product via HTTP, (3) determinismo 3× chamadas, (4) contrato exato do response (campos + tipos + 4 itens em criteria), (5) `historico_excluido: []` → passed: true, (6) rules.py sem I/O externo (chamada direta sem mock, verifica retorno sem side effects)

**Acceptance Criteria:**
- Given tenant-A, quando avalia customer_id de tenant-B via HTTP, then 404 ✓
- Given tenant-A, quando avalia product_id de tenant-B via HTTP, then 404 ✓
- Given mesmos customer_id + product_id, quando endpoint chamado 3× seguidas, then responses idênticos ✓
- Given avaliação 200 OK, when response analisado, then tem exatamente os campos `eligible/customer_id/product_id/criteria`; `criteria` tem 4 itens; cada item tem `rule/passed/detail` ✓
- Given `historico_excluido: []` explícito (não None), when avaliado com histórico vazio, then `passed: true` ✓
- Given rules.py importado e funções chamadas diretamente, then retornam `CriterionResult` sem side effects ✓
- `make test` passa; `make lint` passa; `make typecheck` passa ✓

## Implementation Notes

9 testes implementados em `tests/modules/eligibility/test_eligibility_hardening.py`. Nenhuma mudança em código de produção. 58/58 unit tests passam.

## Plan Change Log

## Review Triage Log

Quick lens — no findings. All 7 acceptance criteria verified by inspection: tenant isolation (customer + product), determinism 3×, response contract, `historico_excluido: []` edge case, and 4× direct rules.py call tests. No production code changes. No AGENTS.md rule violations. `other_client` correctly shares the `app.dependency_overrides` db session via `ASGITransport(app=app)`, making both tenant clients operate on the same in-memory SQLite instance — isolation is enforced by `tenant_id` header routing through `get_tenant_id()`, not by separate databases.

## Design Notes

**Determinismo sem mocks:** `rules.py` não tem estado — chamar 3× o endpoint HTTP retorna o mesmo JSON porque o engine é uma função pura sobre dados do banco. O teste não precisa de mocks adicionais; basta comparar `r1.json() == r2.json() == r3.json()`.

**Tenant isolation via HTTP completo:** diferente dos testes de ELIG-01 que verificam 404, esta story verifica explicitamente que o outro tenant também consegue avaliar seus próprios recursos (200 OK) — provando que o filtro é por tenant, não um bloqueio global.

**`historico_excluido: []` semântica:** `[]` (lista vazia) ≠ `None` (sem restrição). Com `[]`, nenhum UUID está excluído → `passed: true`.

**rules.py sem I/O:** o teste chama as 4 funções diretamente com inputs válidos e verifica que retornam `CriterionResult` — prova que não há I/O (qualquer I/O levantaria exceção em SQLite in-memory sem rede).

## Verification

**Commands:**
- `uv run pytest tests/modules/eligibility/test_eligibility_hardening.py -v` -- expected: 9 testes passam
- `uv run pytest tests/modules/eligibility/ -v` -- expected: suite completa de eligibility verde
- `uv run pytest --tb=short -q --ignore=tests/integration` -- expected: 58 passed
- `uv run ruff check tests/modules/eligibility/test_eligibility_hardening.py` -- expected: sem erros
- `uv run ruff format --check tests/modules/eligibility/test_eligibility_hardening.py` -- expected: sem erros
