---
id: 2
type: story
title: "Hardening: testes de contrato, tenant isolation e determinismo"
parent: epic-recommendation
covers: ["R4"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-recommendation/epic-recommendation.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-recommendation/prd-epic-recommendation/prd-epic-recommendation.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-recommendation/tickets/story-rec-01-engine-endpoint.md
after: [1]
hitl: false
risk: low
refined: true
unknown: ""
---

# REC-02 — Hardening: testes de contrato, tenant isolation e determinismo

## Description

Complementa REC-01 com testes de integração HTTP que verificam invariantes críticos: tenant isolation de ponta a ponta, determinismo programático (3× chamadas idênticas), contrato exato do response, edge cases do ranker (tenant sem produtos, score clamp), e ranker.py sem I/O externo.

Nenhuma mudança no código de produção — apenas testes.

## Verify

Testes de integração HTTP cobrem tenant isolation (200 vs 404 por tenant); determinismo verificado programaticamente; contrato do response verificado com assertions rígidas; edge cases cobertos; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Tenant isolation via HTTP** (NFR-02)
   **Given** dois tenants com clientes e produtos distintos
   **When** tenant-A tenta listar ofertas com `customer_id` do tenant-B
   **Then** 404 sem vazar dados do tenant-B
   **And** tenant-A consultando seu próprio cliente retorna 200

2. **Determinismo programático** (NFR-01)
   **Given** `customer_id` válido do mesmo tenant
   **When** `GET /v1/offers?customer_id={uuid}` executado 3× seguidas
   **Then** todos os 3 responses são byte-idênticos

3. **Contrato do response** (NFR-02)
   **Given** avaliação 200 OK
   **Then** contém exatamente: `customer_id`, `total_products`, `eligible_count`, `coverage_ratio`, `offers`
   **And** cada offer contém: `product_id`, `product_name`, `product_tipo`, `eligible`, `score`, `criteria`

4. **Edge case: sem produtos no tenant** (NFR-02)
   **Given** tenant sem produtos cadastrados
   **When** `GET /v1/offers?customer_id={uuid}`
   **Then** 200 OK, `offers: []`, `total_products: 0`, `eligible_count: 0`

5. **Edge case: score clamp** (NFR-01)
   **Given** produto com `score_minimo=0` e cliente com `score_credito=1000`
   **Then** score do offer está em [0.0, 1.0]

6. **ranker.py sem I/O externo** (NFR-01)
   **Given** `rank_offers()` chamada diretamente com inputs válidos
   **Then** retorna lista sem side effects

## Constraints

- Testes de integração HTTP usam `AsyncClient` + SQLite in-memory (mesmo padrão de `tests/conftest.py`)
- Nenhum teste chama LLM real
- Determinismo verificado sem mocks adicionais

## References

- story anterior — `story-rec-01-engine-endpoint.md`
- epic — `epic-recommendation.md`
- prd — `prd-epic-recommendation.md` (NFR-01, NFR-02)
