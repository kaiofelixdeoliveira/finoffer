---
type: prd-epic
status: accepted
id: epic-recommendation
title: "PRD — Epic Recommendation"
parent: epic-recommendation
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-recommendation/epic-recommendation.md
  - src/finoffer/modules/recommendation/
  - src/finoffer/modules/eligibility/engine.py
  - src/finoffer/modules/eligibility/schemas.py
  - src/finoffer/modules/product_catalog/schemas.py
  - src/finoffer/modules/customer/models.py
  - docs/ARCHITECTURE.md
created: 2026-12-03
---

# PRD — Epic Recommendation

## Visão geral

O módulo Recommendation responde a uma pergunta: **quais produtos este cliente pode receber, e em qual ordem?** A recomendação é calculada em processo, determinística, sem LLM, e reutiliza o engine de eligibility (R3) como único árbitro de elegibilidade.

**Por que agora:** Epic-eligibility (R3) está completo. Customer (R1) e ProductCatalog (R2) estão completos. Recommendation é o próximo passo natural no fluxo cliente → produto → elegibilidade → **oferta** → proposta.

---

## Contexto técnico

### Dependências já implementadas

**Engine de eligibility** (`src/finoffer/modules/eligibility/engine.py`):

```python
def evaluate(
    customer: Customer,
    rules: EligibilityRules,
    customer_id: uuid.UUID,
    product_id: uuid.UUID,
) -> EvaluationResponse:
    # retorna EvaluationResponse(eligible, customer_id, product_id, criteria)
```

**Produto — `EligibilityRules`** (`src/finoffer/modules/product_catalog/schemas.py`):

```python
class EligibilityRules(BaseModel):
    score_minimo: int | None = None
    renda_minima: float | None = None
    segmentos_permitidos: list[str] | None = None
    historico_excluido: list[uuid.UUID] | None = None
```

**Cliente — `Customer`** (`src/finoffer/modules/customer/models.py`):
```python
score_credito: Mapped[int]      # 0-1000
renda_mensal: Mapped[Decimal]   # BRL
segmento: Mapped[str]           # "varejo" | "premium" | "pme"
```

### Scaffolding existente (stubs)

- `src/finoffer/modules/recommendation/models.py` — TODO
- `src/finoffer/modules/recommendation/schemas.py` — TODO
- `src/finoffer/modules/recommendation/service.py` — TODO
- `src/finoffer/modules/recommendation/router.py` — stub com TODO
- Router registrado em `main.py` em `/v1/offers`

---

## Requisitos funcionais

### FR-01 — Listar ofertas disponíveis (FR-05)

**Endpoint:** `GET /v1/offers?customer_id={uuid}`

**Input:** `customer_id` (query param, UUID do cliente do mesmo tenant)

**Output (200 OK):**
```json
{
  "customer_id": "uuid",
  "total_products": 10,
  "eligible_count": 3,
  "offers": [
    {
      "product_id": "uuid",
      "product_name": "string",
      "product_tipo": "credito_pessoal",
      "eligible": true,
      "score": 0.85,
      "criteria": [
        {"rule": "score_minimo", "passed": true, "detail": "score 700 >= 500"}
      ]
    }
  ]
}
```

**Regras:**
- Busca todos os produtos do tenant (paginação interna, sem limite externo no MVP)
- Para cada produto, chama `engine.evaluate(customer, rules, customer_id, product_id)`
- Retorna apenas produtos com `eligible: true`, ordenados por `score` decrescente
- `customer_id` de outro tenant → 404
- `customer_id` não encontrado → 404
- Nenhum produto elegível → `offers: []`, `eligible_count: 0` (200 OK, não 404)

### FR-02 — Algoritmo de ranking (FR-06)

**Score de adequação:** função determinística em [0.0, 1.0] calculada sobre as margens dos critérios passados:

```
score = média ponderada das margens normalizadas dos critérios passed
```

Pesos fixos (configuráveis em constantes, não em banco):
- `score_minimo`: peso 0.4 — margem = `(score_cliente - score_minimo) / 1000`
- `renda_minima`: peso 0.3 — margem = `(renda_cliente - renda_minima) / renda_cliente`  
- `segmentos_permitidos`: peso 0.2 — 1.0 se passou, 0.0 se None (sem restrição)
- `historico_excluido`: peso 0.1 — 1.0 se passou

Critério com `rule=None` (sem restrição) contribui com score 1.0 no seu peso.

**Invariante:** mesmas entradas → mesmo score → mesma ordem. Sem aleatoriedade.

### FR-03 — Métricas de cobertura (FR-15)

Calculadas no response já:
- `total_products`: total de produtos do tenant avaliados
- `eligible_count`: total de produtos elegíveis para aquele cliente
- `coverage_ratio`: `eligible_count / total_products` (float 0.0-1.0)

---

## Requisitos não-funcionais

| ID | Requisito |
|----|-----------|
| NFR-01 | Determinismo: mesmos inputs → mesmo output, sem side effects |
| NFR-02 | Tenant isolation: `customer_id` e todos os `product_id` do mesmo tenant |
| NFR-03 | Stateless: sem persistência do resultado no MVP |
| NFR-04 | Mypy strict: zero erros em `src/finoffer/modules/recommendation/` |

---

## Critérios de aceitação (Given/When/Then)

### REC-01 — Engine + endpoint

1. **Listagem de ofertas elegíveis**
   - Given cliente com `score=700, renda=4000, segmento=varejo` e 3 produtos (1 elegível, 2 não)
   - When `GET /v1/offers?customer_id={id}`
   - Then retorna `eligible_count=1`, `offers` com 1 item, produto correto

2. **Ranking por score**
   - Given 3 produtos elegíveis com margens diferentes
   - When `GET /v1/offers?customer_id={id}`
   - Then `offers` ordenados por `score` decrescente

3. **Tenant isolation — customer**
   - Given customer_id de outro tenant
   - When `GET /v1/offers?customer_id={id}`
   - Then 404

4. **Cliente sem elegíveis**
   - Given cliente com score=0 e produtos com score_minimo=500
   - When `GET /v1/offers?customer_id={id}`
   - Then 200 OK, `offers: []`, `eligible_count: 0`

5. **Determinismo 3×**
   - Given mesmos customer_id e estado do banco
   - When endpoint chamado 3× seguidas
   - Then responses idênticos

6. **Contrato do response**
   - Given avaliação 200 OK
   - Then response contém: `customer_id`, `total_products`, `eligible_count`, `coverage_ratio`, `offers`
   - And cada offer: `product_id`, `product_name`, `product_tipo`, `eligible`, `score`, `criteria`

### REC-02 — Hardening

7. **Sem produtos no tenant**
   - Given tenant sem produtos cadastrados
   - When `GET /v1/offers?customer_id={id}`
   - Then 200 OK, `offers: []`, `total_products: 0`

8. **Score clamp**
   - Given margem calculada < 0.0 ou > 1.0
   - Then score clampado em [0.0, 1.0]

---

## Boundaries

- Sem tabela `recommendation_results` no MVP — stateless
- Sem paginação externa no MVP (todos os produtos do tenant avaliados)
- Sem LLM na geração da lista
- AI Assistant pode chamar este endpoint como ferramenta, mas não o implementa

## Open questions

Nenhuma — contratos base (Customer, Product, Eligibility) estão todos aceitos.
