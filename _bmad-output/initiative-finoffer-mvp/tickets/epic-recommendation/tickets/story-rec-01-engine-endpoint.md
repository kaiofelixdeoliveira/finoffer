---
id: 1
type: story
title: "Engine de recomendação + endpoint REST"
parent: epic-recommendation
covers: ["R4"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-recommendation/epic-recommendation.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-recommendation/prd-epic-recommendation/prd-epic-recommendation.md
after: []
hitl: false
risk: low
refined: true
unknown: ""
---

# REC-01 — Engine de recomendação + endpoint REST

## Description

Implementa o módulo Recommendation completo: schemas de request/response, algoritmo de ranking determinístico (`ranker.py`), serviço que busca Customer + Products e chama o engine de eligibility para cada produto (`service.py`), e router que expõe `GET /v1/offers`.

Stateless por design — sem escrita em banco. Reutiliza o engine de eligibility (R3) como único árbitro.

## Verify

`GET /v1/offers?customer_id={uuid}` retorna lista de produtos elegíveis ordenados por score; `customer_id` de outro tenant retorna 404; nenhum produto elegível retorna 200 com `offers: []`; determinismo verificado com 3 chamadas idênticas; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Listar ofertas disponíveis** (R4 / FR-05)
   **Given** operador envia `GET /v1/offers?customer_id={uuid}` de cliente do mesmo tenant
   **When** cliente existe e há produtos no tenant
   **Then** sistema retorna 200 OK com lista de produtos elegíveis ordenados por score

2. **Ranking por score** (R4 / FR-06)
   **Given** múltiplos produtos elegíveis com margens diferentes
   **When** `GET /v1/offers?customer_id={uuid}`
   **Then** `offers` ordenados por `score` decrescente (maior score primeiro)

3. **Score determinístico** (R4 / FR-06)
   **Given** mesmos customer_id e produtos no banco
   **When** chamada 3× seguidas
   **Then** responses byte-idênticos

4. **Tenant isolation — customer** (NFR-02)
   **Given** customer_id de outro tenant
   **When** `GET /v1/offers?customer_id={uuid}`
   **Then** 404 sem vazar dados do outro tenant

5. **Nenhum produto elegível** (FR-05)
   **Given** cliente não elegível para nenhum produto
   **When** `GET /v1/offers?customer_id={uuid}`
   **Then** 200 OK com `offers: []`, `eligible_count: 0`

6. **Contrato do response** (NFR-02)
   **Given** avaliação 200 OK
   **Then** response contém: `customer_id`, `total_products`, `eligible_count`, `coverage_ratio`, `offers`
   **And** cada offer: `product_id`, `product_name`, `product_tipo`, `eligible`, `score`, `criteria`

7. **Métricas de cobertura** (R4 / FR-15)
   **Given** avaliação com N produtos (M elegíveis)
   **Then** `total_products=N`, `eligible_count=M`, `coverage_ratio=M/N`

8. **Sem tenant** (NFR-02)
   **Given** requisição sem cabeçalho `X-Tenant-Id`
   **When** `get_tenant_id()` falha
   **Then** 401 Unauthorized

## Constraints

- `tenant_id` nunca do request — apenas de `get_tenant_id()` (AGENTS.md)
- Recomendação DETERMINÍSTICA e LLM-INDEPENDENT (AGENTS.md)
- Reutilizar `engine.evaluate()` de `src/finoffer/modules/eligibility/engine.py`
- Sem tabela nova, sem migration
- `renda_mensal` (Decimal) → `float` antes de passar ao engine (já tratado pelo engine)
- Score clampado em [0.0, 1.0]

## Boundaries

- Sem persistência de resultado — stateless
- Sem paginação externa no MVP
- Não modifica Customer nem Product
- AI Assistant não entra aqui

## References

- epic — `epic-recommendation.md`
- prd — `prd-epic-recommendation/prd-epic-recommendation.md` (FR-05, FR-06, FR-15)
- engine — `src/finoffer/modules/eligibility/engine.py`

## Notes

- `ranker.py`: função pura `rank_offers(customer, products, results) -> list[OfferItem]` que calcula score e ordena.
- `service.py`: busca Customer por `(id, tenant_id)`, busca todos os Products do tenant, chama `engine.evaluate()` para cada, chama `ranker.rank_offers()`.
- `router.py`: valida `customer_id` como UUID query param, chama service, devolve `RecommendationResponse`.
- Algoritmo de score: média ponderada das margens (pesos: score=0.4, renda=0.3, segmento=0.2, historico=0.1).
- O scaffolding já existe como TODOs — substituir sem criar novos arquivos além de `ranker.py`.
