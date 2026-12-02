---
type: prd-epic
status: accepted
id: epic-eligibility
title: "PRD — Epic Eligibility"
parent: epic-eligibility
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/epic-eligibility.md
  - src/finoffer/modules/product_catalog/schemas.py
  - src/finoffer/modules/customer/models.py
  - src/finoffer/modules/customer/schemas.py
  - src/finoffer/modules/eligibility/
  - docs/ARCHITECTURE.md
created: 2026-12-02
---

# PRD — Epic Eligibility

## Visão geral

O módulo Eligibility responde a uma pergunta binária: **dado este cliente, ele pode receber este produto?** A avaliação é local, determinística, sem I/O externo, e retorna um resultado estruturado com o diagnóstico de cada critério.

**Por que agora:** Epic-customer (R1) e epic-product-catalog (R2) estão completos. `EligibilityRules` está definido e acordado. O scaffolding existe. Recommendation (R4) e Application Workflow (R6) dependem de eligibility funcionando.

---

## Contexto técnico

### Contrato de entrada já existente

**Produto — `EligibilityRules`** (`src/finoffer/modules/product_catalog/schemas.py`):

```python
class EligibilityRules(BaseModel):
    model_config = {"extra": "ignore"}
    score_minimo: int | None = None          # 0-1000; None = sem restrição
    renda_minima: float | None = None        # BRL; None = sem restrição
    segmentos_permitidos: list[str] | None = None   # ["varejo", "premium", "pme"]
    historico_excluido: list[uuid.UUID] | None = None  # UUIDs de produtos incompatíveis
```

**Cliente — `Customer`** (`src/finoffer/modules/customer/models.py`):

```python
score_credito: Mapped[int]           # 0-1000
renda_mensal: Mapped[Decimal]        # BRL, Numeric(14,2)
segmento: Mapped[str]                # "varejo" | "premium" | "pme"
historico_produtos: Mapped[list[Any]]  # JSON, lista de UUID strings
```

> ⚠️ **INC-03 (audit):** `renda_mensal` é `Decimal`; `renda_minima` é `float`. O engine converte `Decimal → float` antes da comparação. Nunca o contrário (risco de precisão).

### Scaffolding existente (todos stubs)

- `src/finoffer/modules/eligibility/engine.py` — TODO
- `src/finoffer/modules/eligibility/rules.py` — TODO
- `src/finoffer/modules/eligibility/schemas.py` — TODO
- `src/finoffer/modules/eligibility/models.py` — TODO
- `src/finoffer/modules/eligibility/service.py` — TODO
- `src/finoffer/modules/eligibility/router.py` — stub
- Router registrado em `main.py:13,59` — `/v1/eligibility`

---

## Requisitos funcionais

### FR-01 — Avaliação de elegibilidade

**Endpoint:** `POST /v1/eligibility/evaluate`

**Input:**
```json
{
  "customer_id": "uuid",
  "product_id": "uuid"
}
```

**Output (200 OK):**
```json
{
  "eligible": true,
  "customer_id": "uuid",
  "product_id": "uuid",
  "criteria": [
    {"rule": "score_minimo",          "passed": true,  "detail": "score 750 >= 500"},
    {"rule": "renda_minima",          "passed": true,  "detail": "renda 5000.00 >= 3000.00"},
    {"rule": "segmentos_permitidos",  "passed": true,  "detail": "segmento premium em [varejo, premium]"},
    {"rule": "historico_excluido",    "passed": true,  "detail": "sem produto incompatível no histórico"}
  ]
}
```

**Regra de elegibilidade:** `eligible = true` apenas se **todos** os critérios passarem. Regra `None` = critério ausente = `passed: true` (sem restrição).

### FR-02 — Isolamento de tenant

- Cliente e produto devem pertencer ao mesmo tenant (extraído de `get_tenant_id()`).
- Se `customer_id` não existir no tenant: `404 Not Found`.
- Se `product_id` não existir no tenant: `404 Not Found`.
- Nunca revelar existência de recursos de outro tenant.

### FR-03 — Determinismo e stateless

- Sem side effects durante a avaliação.
- Sem escrita em banco durante a avaliação (read-only).
- Sem chamadas a LLM, serviços externos ou cache compartilhado de estado.
- Mesmas entradas sempre produzem o mesmo output.

### FR-04 — Regras de avaliação

| Critério | Lógica | `passed` quando |
|----------|--------|-----------------|
| `score_minimo` | `customer.score_credito >= rules.score_minimo` | regra `None` **ou** score >= mínimo |
| `renda_minima` | `float(customer.renda_mensal) >= rules.renda_minima` | regra `None` **ou** renda >= mínimo |
| `segmentos_permitidos` | `customer.segmento in rules.segmentos_permitidos` | regra `None` **ou** segmento na lista |
| `historico_excluido` | nenhum produto em `historico_excluido` aparece em `customer.historico_produtos` | regra `None` **ou** sem interseção |

### FR-05 — Erros esperados

| Situação | HTTP | Detalhe |
|----------|------|---------|
| `X-Tenant-Id` ausente | 401 | `get_tenant_id()` falha |
| `customer_id` inválido (não-UUID) | 422 | validação Pydantic |
| `product_id` inválido (não-UUID) | 422 | validação Pydantic |
| `customer_id` não encontrado no tenant | 404 | sem revelar tenant alheio |
| `product_id` não encontrado no tenant | 404 | sem revelar tenant alheio |

---

## Requisitos não-funcionais

- **NFR-01 Determinismo:** sem LLM, sem I/O externo, sem estado mutável durante avaliação.
- **NFR-02 Cobertura:** testes cobrem todos os 4 critérios (pass + fail), tenant isolation (404 de outro tenant), campo `None` = sem restrição.
- **NFR-03 Typecheck:** `make typecheck` (mypy strict) passa sem erros.

---

## Arquitetura interna proposta

```
router.py          ← HTTP layer: valida input, extrai tenant, devolve EvaluationResponse
  └─ service.py    ← orquestra: busca Customer + Product, chama engine, retorna resultado
       ├─ customer query  (async SQLAlchemy, filtra por id + tenant_id)
       ├─ product query   (async SQLAlchemy, filtra por id + tenant_id)
       └─ engine.py       ← avalia EligibilityRules contra Customer, sem I/O
            └─ rules.py   ← uma função pura por critério
```

**Sem modelo ORM novo:** o resultado de eligibilidade é stateless; `models.py` pode ficar vazio ou guardar apenas enums/tipos. Não há tabela `eligibility_results` nesta epic.

---

## Fora do escopo (esta epic)

- Persistência de resultados de elegibilidade (Recommendation / Application Workflow)
- Histórico de avaliações
- Regras customizadas por tenant (futuro)
- Batch evaluation
- Cache de resultados

---

## Stories

| ID | Título | Cobertura |
|----|--------|-----------|
| ELIG-01 | Engine de elegibilidade + endpoint REST | FR-01, FR-02, FR-03, FR-04, FR-05 |
| ELIG-02 | Hardening: testes de contrato, tenant isolation, determinismo | NFR-01, NFR-02, NFR-03 |

---

## Open Questions

- **OQ-1 (fechada):** Schema de `EligibilityRules` — acordado com Product Catalog (PROD-01 mergeado). Campos: `score_minimo`, `renda_minima`, `segmentos_permitidos`, `historico_excluido`, todos opcionais.
- **OQ-2:** `historico_excluido` referencia UUIDs de produto (product.id). Confirmado: UUIDs, não slugs (baseado em `EligibilityRules.historico_excluido: list[uuid.UUID]`).
