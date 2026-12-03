---
title: 'REC-01 — Engine de recomendação + endpoint REST'
type: feature
ticket: 1
created: '2026-12-03'
status: in-progress
baseline_revision: '1e9c67463a2c2f0b5400e0693eaec0480fe37da3'
route: full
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

**Problem:** O módulo Recommendation existe apenas como stub — `GET /v1/offers` retorna um placeholder. Não há engine de ranking, serviço de orquestração nem schemas de resposta.

**Approach:** Implementar `schemas.py`, `ranker.py` (novo arquivo, função pura), `service.py` e `router.py` no módulo recommendation. Reutilizar `engine.evaluate()` de eligibility como único árbitro. Adicionar testes unitários com SQLite in-memory no padrão estabelecido.

## Boundaries & Constraints

**Always:**
- `tenant_id` exclusivamente via `get_tenant_id()` de `dependencies.py`
- Reutilizar `engine.evaluate()` de `src/finoffer/modules/eligibility/engine.py` — não reimplementar regras
- Resultado stateless — sem escrita em banco, sem nova migration
- Score clampado em [0.0, 1.0]; mesmas entradas → mesmo score (determinismo)
- Testes usam `AsyncClient` + SQLite in-memory (padrão `tests/conftest.py`)

**Never:**
- Tabela `recommendation_results` (REC-02 não cobre persistência também)
- LLM na geração da lista
- Paginação externa no MVP
- Modificar `engine.py`, `rules.py` ou qualquer arquivo de eligibility
- Modificar `main.py` (router já registrado em `/v1/offers`)

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Happy path — ofertas elegíveis | customer elegível, 3 produtos (2 elegíveis) | 200, `eligible_count=2`, `offers` ordenados por score desc | — |
| Sem produtos elegíveis | customer não elegível para nenhum produto | 200, `offers=[]`, `eligible_count=0`, `coverage_ratio=0.0` | — |
| Tenant isolation | customer_id de outro tenant | 404 | — |
| Customer não encontrado | customer_id inexistente no tenant | 404 | — |
| Sem produtos no tenant | tenant sem produtos cadastrados | 200, `offers=[]`, `total_products=0` | — |
| Score clamp | produto com score_minimo=0, cliente score=1000 | score em [0.0, 1.0] | — |

</frozen-after-approval>

## Code Map

- `src/finoffer/modules/recommendation/schemas.py` — CRIAR: `OfferItem`, `RecommendationResponse` (importa `CriterionResult` de eligibility)
- `src/finoffer/modules/recommendation/ranker.py` — CRIAR: `compute_score(customer, rules) -> float` função pura + `rank_offers(customer, evaluated) -> list[OfferItem]`
- `src/finoffer/modules/recommendation/service.py` — SUBSTITUIR stub: `get_offers(customer_id, tenant_id, session)` async
- `src/finoffer/modules/recommendation/router.py` — SUBSTITUIR stub: `GET /offers?customer_id={uuid}`
- `src/finoffer/modules/recommendation/models.py` — NÃO MODIFICAR (sem ORM novo)
- `src/finoffer/modules/eligibility/engine.py` — LEITURA: `evaluate(customer, rules, cid, pid) -> EvaluationResponse`
- `src/finoffer/modules/eligibility/schemas.py` — LEITURA: `CriterionResult` (importar em schemas.py)
- `src/finoffer/modules/product_catalog/models.py` — LEITURA: `Product` ORM (campo `eligibility_rules: dict`)
- `src/finoffer/modules/product_catalog/schemas.py` — LEITURA: `EligibilityRules` Pydantic + `ProductResponse.coerce_eligibility_rules` (padrão de coerção JSON→Pydantic)
- `src/finoffer/modules/customer/models.py` — LEITURA: `Customer` (score_credito int, renda_mensal Decimal, segmento str, historico_produtos list)
- `src/finoffer/modules/product_catalog/service.py:list_products` — REUTILIZAR: padrão SQLAlchemy select com tenant_id; buscar todos produtos sem paginação aqui
- `src/finoffer/dependencies.py` — LEITURA: `TenantId`, `DbSession` (padrão injeção)
- `tests/conftest.py` — LEITURA: `TEST_TENANT_ID`, `OTHER_TENANT_ID`, `client` fixture, padrão `_create_customer/_create_product`
- `tests/modules/recommendation/__init__.py` — CRIAR vazio
- `tests/modules/recommendation/test_recommendation.py` — CRIAR: 8+ testes cobrindo todos os ACs

## Tasks & Acceptance

**Execution:**
- [ ] `src/finoffer/modules/recommendation/schemas.py` — IMPLEMENTAR: `OfferItem(product_id, product_name, product_tipo, eligible, score, criteria)` e `RecommendationResponse(customer_id, total_products, eligible_count, coverage_ratio, offers)`
- [ ] `src/finoffer/modules/recommendation/ranker.py` — CRIAR: `compute_score` (pesos: score=0.4, renda=0.3, segmento=0.2, historico=0.1) + `rank_offers` que filtra elegíveis e ordena por score desc
- [ ] `src/finoffer/modules/recommendation/service.py` — IMPLEMENTAR: busca customer (404 se ausente), busca todos products do tenant, chama engine.evaluate por produto, filtra elegíveis, chama ranker, retorna `RecommendationResponse`
- [ ] `src/finoffer/modules/recommendation/router.py` — IMPLEMENTAR: `GET /offers` com `customer_id: uuid.UUID = Query(...)`, chama service, retorna response
- [ ] `tests/modules/recommendation/__init__.py` — CRIAR vazio
- [ ] `tests/modules/recommendation/test_recommendation.py` — CRIAR: testes de happy path, tenant isolation, sem elegíveis, sem produtos, score ordering, contrato do response

**Acceptance Criteria:**
- Given cliente elegível e 2 produtos (1 elegível), when `GET /v1/offers?customer_id={id}`, then 200 OK, `eligible_count=1`, `total_products=2`, `offers` com 1 item ✓
- Given 2 produtos elegíveis com scores diferentes, when listagem, then `offers[0].score >= offers[1].score` ✓
- Given customer_id de outro tenant, when `GET /v1/offers?customer_id={id}`, then 404 ✓
- Given cliente sem produtos elegíveis, when listagem, then 200, `offers=[]`, `eligible_count=0`, `coverage_ratio=0.0` ✓
- Given response 200 OK, then campos: `customer_id`, `total_products`, `eligible_count`, `coverage_ratio`, `offers`; cada offer: `product_id`, `product_name`, `product_tipo`, `eligible`, `score`, `criteria` ✓
- Given tenant sem produtos, when listagem, then 200, `total_products=0`, `offers=[]` ✓
- `make test`, `make lint`, `make typecheck` passam ✓

## Implementation Notes

## Plan Change Log

## Review Triage Log

## Design Notes

**Coerção de EligibilityRules:** `Product.eligibility_rules` é `dict` no ORM. Coercionar com `EligibilityRules(**product.eligibility_rules)` antes de passar ao engine — mesmo padrão de `ProductResponse.coerce_eligibility_rules` em product_catalog/schemas.py.

**compute_score — margens normalizadas:**
- `score_minimo`: margem = `(score_cliente - score_minimo) / 1000.0`; None → contribui 1.0
- `renda_minima`: margem = `(float(renda_cliente) - renda_minima) / float(renda_cliente)` se renda_cliente > 0; None → 1.0
- `segmentos_permitidos`: 1.0 se segmento do cliente na lista, 0.0 se não; None → 1.0
- `historico_excluido`: 1.0 se nenhum item do histórico do cliente está na lista; None → 1.0
- Resultado clampado em [0.0, 1.0] com `max(0.0, min(1.0, score))`

**Produtos sem paginação:** MVP busca todos produtos do tenant em uma query simples — `select(Product).where(Product.tenant_id == tenant_id)`. Sem OFFSET/LIMIT.

## Verification

**Commands:**
- `uv run pytest tests/modules/recommendation/test_recommendation.py -v` -- expected: todos testes passam
- `uv run pytest --tb=short -q --ignore=tests/integration` -- expected: suite completa verde
- `uv run ruff check src/finoffer/modules/recommendation/ tests/modules/recommendation/` -- expected: sem erros
- `uv run ruff format --check src/finoffer/modules/recommendation/ tests/modules/recommendation/` -- expected: sem erros
- `uv run mypy src/finoffer/modules/recommendation/` -- expected: zero erros
