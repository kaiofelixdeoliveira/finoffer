---
title: 'PROD-01 — CRUD de produto com regras de elegibilidade'
type: feature
ticket: '1'
created: '2026-11-30'
status: built
baseline_revision: '9bbce42482907ea06ea2aff05d7b8a535ac44ea0'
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

**Problem:** O módulo `product_catalog` existe como stub vazio; não há modelo, schema, service, router funcional nem migration para a tabela `products`. Sem este módulo, Eligibility não pode consumir regras de elegibilidade e Recommendation não tem catálogo.

**Approach:** Implementar CRUD completo de `Product` seguindo exatamente o padrão estabelecido pelo módulo Customer (TenantBase, get_tenant_id, Pydantic extra="ignore"), adicionando unique constraint (tenant_id, slug) com 409 Conflict e `eligibility_rules` como JSON com schema validado por Pydantic.

## Boundaries & Constraints

**Always:**
- tenant_id apenas de `get_tenant_id()` — nunca de request body/query params (C1)
- `Product` estende `TenantBase` (C2)
- `eligibility_rules` é persistido como JSON sem avaliação — Product Catalog não avalia elegibilidade (C3)
- Alembic usa DATABASE_URL_SYNC (psycopg2); migration com `sa.String(36)` para UUID (mesmo padrão da migration Customer)
- Pydantic `extra="ignore"` em todos os schemas de entrada
- Slug único por tenant: UniqueConstraint(tenant_id, slug) → 409 Conflict

**Never:**
- Implementar avaliação de elegibilidade (pertence a epic-eligibility)
- PATCH /products/{id} (fora do escopo MVP)
- Mudar o contrato de `get_tenant_id()` em `src/finoffer/dependencies.py`
- Tocar em código de outros módulos (customer, eligibility, etc.)
- PROD-02 (hardening e integração downstream) — próxima story

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Criar produto válido | POST /v1/products com payload completo, X-Tenant-Id válido | 201, objeto completo com id gerado, tenant_id do contexto | — |
| tenant_id no body ignorado | POST com campo tenant_id no body | 201, tenant_id = X-Tenant-Id header | — |
| Sem X-Tenant-Id | POST sem header | 401 Unauthorized | — |
| slug duplicado no mesmo tenant | POST com slug já existente para o tenant | 409 Conflict | — |
| slug duplicado em tenant diferente | POST com slug existente em outro tenant | 201, persiste normalmente | — |
| eligibility_rules parcial | POST com apenas score_minimo preenchido | 201, outros campos null | — |
| eligibility_rules inválido | POST com score_minimo = "abc" | 422 Unprocessable Entity | campo indicado |
| eligibility_rules vazio | POST com eligibility_rules = {} | 201, persiste como {} | — |
| GET /{id} dono correto | GET com tenant dono do produto | 200, produto completo | — |
| GET /{id} cross-tenant | GET com tenant diferente do dono | 404 Not Found | sem vazar existência |
| GET /{id} inexistente | UUID não cadastrado | 404 Not Found | — |
| GET / isolamento | tenant-B lista, tenant-A tem produtos | items só de tenant-B | — |
| GET / paginação | N produtos, page=1&page_size=N | total=N, len(items)=N | — |
| GET / segunda página vazia | N produtos, page=2&page_size=N | total=N, items=[] | — |

</frozen-after-approval>

## Code Map

- `src/finoffer/modules/product_catalog/models.py` — stub `# to be implemented`; criar `TipoProduto` (StrEnum) e `Product(TenantBase)`
- `src/finoffer/modules/product_catalog/schemas.py` — stub; criar `EligibilityRules`, `ProductCreate`, `ProductResponse`, `ProductListResponse`
- `src/finoffer/modules/product_catalog/service.py` — stub; criar `create_product`, `get_product`, `list_products`; `create_product` captura `IntegrityError` para 409
- `src/finoffer/modules/product_catalog/router.py` — stub com `GET ""`; substituir por POST, GET `/{id}`, GET `/`
- `src/finoffer/main.py` — `catalog_router` já registrado em `/v1/products` (linha `app.include_router(catalog_router, ...)`); nenhuma mudança
- `src/finoffer/shared/base.py` — `TenantBase` com `id` (Uuid native_uuid=False), `tenant_id`, `created_at`, `updated_at`; não modificar
- `src/finoffer/dependencies.py` — `TenantId = Annotated[uuid.UUID, Depends(get_tenant_id)]`; não modificar
- `alembic/versions/20261130_0522_create_customers_table.py` — referência para o padrão de migration (sa.String(36) para UUID, sa.JSON para JSON, without op.create_index manual)
- `tests/conftest.py` — `TEST_TENANT_ID`, `OTHER_TENANT_ID`, fixture `client` com SQLite; não modificar
- `tests/modules/customer/test_customer.py` — referência para padrão de testes (pytest.mark.asyncio, AsyncClient, VALID_PAYLOAD)
- `tests/modules/product_catalog/__init__.py` — criar vazio (módulo de testes)
- `tests/modules/product_catalog/test_product.py` — criar: testes unit para todos os cenários do I/O Matrix

## Tasks & Acceptance

**Execution:**
- [x] `src/finoffer/modules/product_catalog/models.py` — implementar `TipoProduto(StrEnum)` e `Product(TenantBase)` com campos nome, slug, tipo, descricao, eligibility_rules (JSON) e UniqueConstraint(tenant_id, slug) — base do modelo
- [x] `src/finoffer/modules/product_catalog/schemas.py` — implementar `EligibilityRules` (todos opcionais: score_minimo, renda_minima, segmentos_permitidos, historico_excluido), `ProductCreate` (extra="ignore"), `ProductResponse` (from_attributes=True), `ProductListResponse` — contrato de API
- [x] `src/finoffer/modules/product_catalog/service.py` — implementar `create_product` (com captura de IntegrityError → raises ValueError), `get_product` (filtra id AND tenant_id), `list_products` (filtra tenant_id, paginação) — lógica de domínio
- [x] `src/finoffer/modules/product_catalog/router.py` — implementar POST `""`, GET `"/{product_id}"`, GET `""` usando TenantId e DbSession; converter ValueError de slug duplicado em 409 — endpoints REST
- [x] `alembic/versions/20261130_HHMM_create_products_table.py` — migration com create_table para products (sa.String(36) para UUIDs, sa.JSON para eligibility_rules, sa.UniqueConstraint(tenant_id, slug)), downgrade dropa tabela — persistência
- [x] `tests/modules/product_catalog/__init__.py` — criar vazio — módulo de testes
- [x] `tests/modules/product_catalog/test_product.py` — criar ~15 unit tests cobrindo: criar válido, tenant_id ignorado no body, sem header 401, slug duplicado 409, slug em tenant diferente 201, eligibility_rules parcial/inválido/vazio, GET /{id} correto/cross-tenant/inexistente, GET / isolamento, paginação — cobertura do I/O Matrix

**Acceptance Criteria:**
- Given POST /v1/products com payload válido e X-Tenant-Id, when criar, then 201 e tenant_id = header
- Given POST com campo tenant_id no body, when criar, then tenant_id do body é ignorado (extra="ignore")
- Given POST sem X-Tenant-Id, when criar, then 401
- Given POST com slug já existente no mesmo tenant, when criar, then 409 Conflict
- Given POST com slug existente em outro tenant, when criar, then 201
- Given GET /v1/products/{id} com tenant errado, when buscar, then 404
- Given GET /v1/products com tenant-B, when tenant-A tem produtos, then items não contém produtos de tenant-A
- Given N produtos, when GET ?page=1&page_size=N, then total=N e len(items)=N; page=2 retorna items=[]
- `make typecheck` passa sem erros; `uv run pytest tests/modules/product_catalog/ -v` todos passam

## Implementation Notes

- Implemented all 7 tasks; 17 unit tests pass (SQLite in-memory)
- Patches applied from quick review: `Mapped[str | None]` for `descricao`, removed redundant inner import in `_rules_to_dict`, tightened pagination assertion to `== 3`, added `test_list_does_not_leak_across_tenants` for cross-tenant GET / isolation
- mypy strict: 0 issues; ruff: 0 issues

## Plan Change Log

## Review Triage Log

Pass 1 (quick) — 4 patch, 8 false. Patches applied: (1) `Mapped[str | None]` for nullable descricao column; (2) moved `EligibilityRules` import to top-level, removed forward reference quote in `_rules_to_dict`; (3) `>= 3` → `== 3` in pagination test; (4) added `test_list_does_not_leak_across_tenants` to cover cross-tenant GET / scenario from I/O Matrix. False findings: tipo Mapped[str] consistent with Customer pattern; db.rollback() safe (per-request session); created_at/updated_at intentionally excluded; nullable=False without server_default consistent with Customer; dependency_overrides pattern safe (same session reused, outer fixture clears); EligibilityRules validator converts ORM dict before Pydantic validates nested model.

## Design Notes

**eligibility_rules como JSON:** Armazenado como `sa.JSON()` (compatível com SQLite para unit tests e PostgreSQL para integração). O schema Pydantic `EligibilityRules` valida os campos na entrada; na leitura o JSON retorna como dict e é coercido via `model_validator`. Padrão idêntico ao `historico_produtos` do Customer.

**UniqueConstraint para slug:** Usar `sa.UniqueConstraint("tenant_id", "slug", name="uq_products_tenant_slug")` no `__table_args__`. Na migration, usar `sa.UniqueConstraint("tenant_id", "slug", name="uq_products_tenant_slug")` dentro do `op.create_table`. No service, capturar `sqlalchemy.exc.IntegrityError` no `create_product` e re-raise como `ValueError("slug already exists")`. O router converte `ValueError` em `HTTPException(409)`.

**TipoProduto enum:** `StrEnum` com valores `credito_pessoal`, `credito_consignado`, `cartao`, `investimento`. Armazenado como `String(32)` no banco (mesmo padrão do `Segmento` em Customer).

**historico_excluido em EligibilityRules:** `list[uuid.UUID] | None` com `default=None`. JSON armazena como lista de strings; `model_validator` coerce na leitura (mesmo padrão de `historico_produtos` em Customer).

## Verification

**Commands:**
- `uv run pytest tests/modules/product_catalog/ -v` -- expected: todos os testes passam
- `uv run mypy src/` -- expected: 0 erros
- `uv run ruff check src/ tests/` -- expected: 0 issues
- `uv run ruff format --check src/ tests/` -- expected: 0 issues
