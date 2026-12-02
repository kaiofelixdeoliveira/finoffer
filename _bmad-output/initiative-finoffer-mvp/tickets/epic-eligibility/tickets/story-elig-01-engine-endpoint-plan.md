---
title: 'ELIG-01 — Engine de elegibilidade + endpoint REST'
type: feature
ticket: 1
created: '2026-12-02'
status: built
baseline_revision: '631634fc42f70bc56b0d5ee025f0d80d7ef3df65'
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

**Problem:** O módulo Eligibility está 100% stub — 6 arquivos com TODOs, endpoint retorna `{"message": "not implemented"}`. Sem isso, Recommendation (R4) e Application Workflow (R6) ficam bloqueados.

**Approach:** Implementar o engine determinístico em camadas (`rules.py` → `engine.py` → `service.py` → `router.py`): funções puras por critério em `rules.py`, agregação em `engine.py`, busca async + orquestração em `service.py`, HTTP em `router.py`. Stateless — sem tabela nova, sem migration.

## Boundaries & Constraints

**Always:**
- `tenant_id` exclusivamente de `get_tenant_id()` / `TenantId` annotated dependency — jamais do body
- Engine determinístico: sem LLM, sem I/O externo, sem estado mutável durante avaliação
- `Decimal → float` antes de comparar `renda_mensal` com `renda_minima` (nunca o contrário)
- `extra = "ignore"` nos schemas Pydantic
- Todas as queries filtram por `tenant_id` do contexto

**Never:**
- Tabela `eligibility_results` (stateless nesta story)
- Migration Alembic (sem modelo ORM novo)
- Chamada a LLM ou serviço externo
- Escrita em banco durante avaliação
- ELIG-02 (testes de integração HTTP e determinismo): coberto na próxima story

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Cliente elegível (tudo passa) | customer com score=750, renda=5000, segmento=premium, historico=[]; produto com score_minimo=500, renda_minima=3000, segmentos=[varejo,premium] | 200 `eligible:true`, 4 critérios `passed:true` | — |
| Score insuficiente | score=400, score_minimo=500 | 200 `eligible:false`, score_minimo `passed:false` | — |
| Renda insuficiente | renda=Decimal("1500.00"), renda_minima=3000.0 | 200 `eligible:false`, renda_minima `passed:false` | — |
| Segmento não permitido | segmento="pme", segmentos_permitidos=["varejo","premium"] | 200 `eligible:false`, segmentos_permitidos `passed:false` | — |
| Histórico excluído | historico_produtos=[uuid-A], historico_excluido=[uuid-A] | 200 `eligible:false`, historico_excluido `passed:false` | — |
| Regras todas None | eligibility_rules={} | 200 `eligible:true`, 4 critérios `passed:true` | — |
| Score exatamente no limite | score=500, score_minimo=500 | 200 `eligible:true` (>= é inclusivo) | — |
| segmentos_permitidos=[] | segmento qualquer, lista vazia | 200 `eligible:false` ([] ≠ None) | — |
| customer_id de outro tenant | customer pertence a OTHER_TENANT_ID | 404 Not Found | sem vazar existência |
| product_id de outro tenant | product pertence a OTHER_TENANT_ID | 404 Not Found | sem vazar existência |
| Sem X-Tenant-Id header | — | 401 Unauthorized | get_tenant_id() HTTPException |
| UUID inválido em customer_id | "not-a-uuid" | 422 Unprocessable Entity | validação Pydantic |

</frozen-after-approval>

## Code Map

- `src/finoffer/modules/eligibility/rules.py` — 4 funções puras: `evaluate_score`, `evaluate_renda`, `evaluate_segmento`, `evaluate_historico`; cada retorna `CriterionResult`
- `src/finoffer/modules/eligibility/engine.py` — `EligibilityEngine.evaluate(customer, rules) → EligibilityResult`; agrega os 4 critérios
- `src/finoffer/modules/eligibility/schemas.py` — `EvaluateRequest`, `CriterionResult`, `EvaluationResponse`
- `src/finoffer/modules/eligibility/models.py` — pode ficar vazio (sem ORM novo)
- `src/finoffer/modules/eligibility/service.py` — `evaluate_eligibility(db, customer_id, product_id, tenant_id)`: busca Customer+Product com select+where tenant_id, chama engine
- `src/finoffer/modules/eligibility/router.py` — POST /evaluate com `EvaluateRequest` + `TenantId` + `DbSession`
- `src/finoffer/modules/product_catalog/schemas.py` — `EligibilityRules` já definido; importar diretamente
- `src/finoffer/modules/customer/models.py` — `Customer` (score_credito:int, renda_mensal:Decimal, segmento:str, historico_produtos:list[Any])
- `src/finoffer/modules/product_catalog/models.py` — `Product` (eligibility_rules:dict[str,Any] JSON)
- `src/finoffer/dependencies.py` — `TenantId`, `DbSession` annotated types
- `src/finoffer/modules/customer/service.py` — padrão de `get_customer()`: `select().where(id==..., tenant_id==...)` → replicar no service de eligibility
- `src/finoffer/modules/product_catalog/router.py` — padrão de router com `TenantId` + `DbSession`
- `tests/conftest.py` — `TEST_TENANT_ID`, `OTHER_TENANT_ID`, fixtures `client` e `db_session`
- `tests/modules/customer/test_customer.py` — padrão de testes: `VALID_PAYLOAD`, `pytest.mark.asyncio`, `AsyncClient`
- `tests/modules/eligibility/` — diretório existe (vazio exceto `__init__.py`), colocar `test_eligibility.py` aqui

## Tasks & Acceptance

**Execution:**
- [ ] `src/finoffer/modules/eligibility/schemas.py` — definir `EvaluateRequest(customer_id, product_id)`, `CriterionResult(rule, passed, detail)`, `EvaluationResponse(eligible, customer_id, product_id, criteria)` — base dos contratos da camada HTTP e do engine
- [ ] `src/finoffer/modules/eligibility/rules.py` — implementar `evaluate_score`, `evaluate_renda`, `evaluate_segmento`, `evaluate_historico`; cada aceita os campos relevantes do Customer + a regra, retorna `CriterionResult`; `Decimal → float` em `evaluate_renda`
- [ ] `src/finoffer/modules/eligibility/engine.py` — implementar função `evaluate(customer, rules) → EvaluationResponse`; chama as 4 funções de `rules.py`, calcula `eligible = all(c.passed for c in criteria)`, retorna `EvaluationResponse` preenchida com `customer_id` e `product_id` passados como parâmetros
- [ ] `src/finoffer/modules/eligibility/service.py` — implementar `evaluate_eligibility(db, customer_id, product_id, tenant_id) → EvaluationResponse`; busca Customer (404 se não encontrado ou outro tenant), busca Product (404 se não encontrado ou outro tenant), extrai `EligibilityRules` do JSON do produto, chama `engine.evaluate`
- [ ] `src/finoffer/modules/eligibility/router.py` — substituir stub por endpoint `POST /evaluate` que valida `EvaluateRequest`, injeta `TenantId` + `DbSession`, chama service, devolve `EvaluationResponse`; levanta `HTTPException(404)` quando service retorna `None` para customer ou product
- [ ] `src/finoffer/modules/eligibility/models.py` — deixar com um comentário `# No ORM model needed — eligibility evaluation is stateless`
- [ ] `tests/modules/eligibility/test_eligibility.py` — criar arquivo com testes cobrindo: elegível (happy path), cada critério falhando individualmente, regras todas None, score no limite exato, segmentos_permitidos=[], tenant isolation customer, tenant isolation product, sem header 401, UUID inválido 422

**Acceptance Criteria:**
- Given `POST /v1/eligibility/evaluate` com customer e product do mesmo tenant com regras de elegibilidade, when avaliado, then retorna 200 com `eligible` bool e 4 itens em `criteria` cada com `rule`, `passed`, `detail`
- Given regra `None` em qualquer campo de `eligibility_rules`, when avaliado, then critério retorna `passed: true`
- Given `customer_id` de outro tenant, when avaliado, then retorna 404
- Given `product_id` de outro tenant, when avaliado, then retorna 404
- Given request sem `X-Tenant-Id`, when avaliado, then retorna 401
- Given `customer_id` não-UUID, when avaliado, then retorna 422
- `make test` passa; `make lint` passa; `make typecheck` passa

## Implementation Notes

## Plan Change Log

## Review Triage Log

**2026-12-02 — quick review, iteration 0**

No findings. All acceptance criteria verified:
- 12/12 unit tests pass (`uv run pytest tests/modules/eligibility/ -v`)
- `uv run ruff check src/finoffer/modules/eligibility/` — no errors
- `uv run mypy src/finoffer/modules/eligibility/ --strict` — no errors
- Engine is stateless, deterministic, no I/O, no LLM
- `tenant_id` only from `TenantId` dependency
- `Decimal → float` conversion in `evaluate_renda` only
- No new ORM model, no migration

## Design Notes

**`EvaluationResponse` como schema puro (sem ORM):** o engine retorna `EvaluationResponse` diretamente, construído com `customer_id` e `product_id` passados pelo service. Não há `model_validate` de ORM aqui.

**Importar `EligibilityRules` de `product_catalog`:** o engine importa `EligibilityRules` de `finoffer.modules.product_catalog.schemas` — sem duplicar o schema. O service deserializa o JSON do produto: `EligibilityRules.model_validate(product.eligibility_rules)`.

**`historico_excluido` como set para interseção:** converter `historico_excluido` e `historico_produtos` em `set[uuid.UUID]` para a comparação. O JSON do customer armazena strings; fazer `uuid.UUID(str(v))` em cada elemento.

**Engine como função, não classe:** `evaluate(customer, rules, customer_id, product_id)` como função de módulo é mais simples que uma classe quando não há estado.

## Verification

**Commands:**
- `uv run pytest tests/modules/eligibility/ -v` -- expected: todos os testes passam
- `uv run pytest --tb=short -q` -- expected: suite completa verde
- `uv run ruff check src/finoffer/modules/eligibility/` -- expected: sem erros
- `uv run mypy src/finoffer/modules/eligibility/ --strict` -- expected: sem erros
