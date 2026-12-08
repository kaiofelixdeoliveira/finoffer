---
id: 1
type: story
title: "Eventos de impressão e clique em oferta"
parent: epic-offer-management
covers: ["R5"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-offer-management/epic-offer-management.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-offer-management/prd-epic-offer-management/prd-epic-offer-management.md
after: []
hitl: false
risk: medium
refined: true
unknown: ""
---

# OFF-01 — Eventos de impressão e clique em oferta

## Description

Implementa o modelo `OfferEvent` (tabela `offer_events`, estende `TenantBase`), a migration gerada com Alembic, o service que valida cliente e produto no tenant e grava o evento, e os endpoints `POST /v1/interactions/impressions` e `POST /v1/interactions/clicks`.

## Verify

Impressão e clique gravam eventos com `tenant_id` do cabeçalho e respondem 202; cliente ou produto de outro tenant retorna 404; `position < 1` ou UUID malformado retorna 422; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Registrar impressão** (FR-07)
   **Given** cliente e produto do tenant
   **When** `POST /v1/interactions/impressions` com `position=1`
   **Then** 202 e evento `offer_viewed` gravado

2. **Registrar clique** (FR-08)
   **Given** cliente e produto do tenant
   **When** `POST /v1/interactions/clicks`
   **Then** 202 e evento `offer_clicked` gravado

3. **Tenant isolation na referência**
   **Given** `product_id` de outro tenant
   **When** registrar impressão
   **Then** 404 e nenhum evento gravado

4. **Validação de entrada**
   **Given** `position=0` ou UUID malformado
   **Then** 422

## Constraints

- `tenant_id` apenas de `get_tenant_id()`, nunca do body
- Modelo estende `TenantBase`
- Migration gerada com Alembic, sem edição manual
- Não chama o engine de eligibility

## Boundaries

- Sem exportação para S3 ou SQS
- Sem endpoint de leitura
- `recommendation_id` não validado

## References

- epic — `epic-offer-management.md`
- prd — `prd-epic-offer-management/prd-epic-offer-management.md` (FR-01, FR-02, FR-03)
- RFC-003 — `docs/rfc/RFC-003-observabilidade-e-analytics-produto.md` (formato dos eventos)

## Notes

- Scaffolding: `src/finoffer/modules/offer_management/` (`router.py`, `models.py`, `service.py`, `schemas.py`).
- Migration: nova revisão em `alembic/versions/`, usando a URL sync (`DATABASE_URL_SYNC`).
