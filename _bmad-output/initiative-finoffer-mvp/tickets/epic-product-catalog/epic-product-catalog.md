---
type: epic
id: 2
title: Product Catalog
parent: initiative-finoffer-mvp
covers: ["R2"]
after: ["epic-customer"]
sources:
  - docs/PRD.md
  - docs/ARCHITECTURE.md
  - src/finoffer/shared/base.py
  - src/finoffer/modules/product_catalog/router.py
companions:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/prd-epic-product-catalog/prd-epic-product-catalog.md
refined: true
status: done
risk: low
---

# Product Catalog

## Description

Catálogo de produtos financeiros sintéticos com regras de elegibilidade estruturadas e isolamento por tenant. Contrato base consumido por Eligibility, Recommendation e AI Assistant.

## Outcome

Operador pode criar produtos financeiros sintéticos com regras de elegibilidade estruturadas, consultá-los por ID (incluindo as regras) e listar o catálogo por tenant — com schema de eligibility_rules acordado com Eligibility antes do merge.

## Requirements

- R1 (FR-01, FR-02, FR-03, FR-04, FR-05, FR-06): CRUD de produto com nome, slug (único por tenant), tipo (enum), descricao, eligibility_rules (score_minimo, renda_minima, segmentos_permitidos, historico_excluido) e isolamento por tenant via get_tenant_id()
- R2 (instrumentation): Testes automatizados cobrindo criação, consulta por ID, listagem e isolamento de tenant; schema de eligibility_rules revisado e acordado com Eligibility

## Constraints

- C1: tenant_id sempre de get_tenant_id() — nunca do request body ou query params (ADR-003, ADR-010)
- C2: Todo modelo estende TenantBase (src/finoffer/shared/base.py)
- C3: Product Catalog não avalia elegibilidade — apenas persiste as regras como dados

## Done when

- POST /v1/products persiste com tenant_id do contexto e eligibility_rules validado (201)
- GET /v1/products/{id} retorna 404 para produto de outro tenant
- GET /v1/products lista apenas produtos do tenant autenticado (paginação básica)
- Schema de eligibility_rules revisado e acordado com quem implementar Eligibility (OQ-1 fechada)
- Testes de integração com PostgreSQL real: dois tenants, zero vazamento

## Boundaries

- Avaliação de elegibilidade: módulo Eligibility consome as regras, não avalia aqui
- Recomendação e ranking: módulo Recommendation
- Documentação RAG: módulo AI Assistant
- Atualização (PATCH): fora do escopo MVP
- Touch point: Eligibility — consome eligibility_rules; owner: epic-eligibility
- Touch point: Recommendation — consome catálogo paginado; owner: epic-recommendation
- Touch point: AI Assistant — consome descricao para RAG; owner: epic-ai-assistant

## References

- parent — _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md, Requirements R2
- prd — _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/prd-epic-product-catalog/prd-epic-product-catalog.md

## Notes

- Open question: Schema exato de eligibility_rules — acordar com quem implementar Eligibility antes de PROD-01 ser mesclado (OQ-1 — BLOQUEADOR)
- Open question: product_id nos campos de referência cruzada: UUID ou slug? Fechar com Customer (OQ-2)
- Decision: descricao como texto livre no MVP; AI Assistant extrai o que precisar — 2026-11-30
- Decision: PATCH fora do escopo MVP; dados sintéticos imutáveis no lab — 2026-11-30
