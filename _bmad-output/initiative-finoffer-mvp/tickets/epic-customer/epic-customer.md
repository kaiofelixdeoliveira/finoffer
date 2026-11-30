---
type: epic
id: 1
title: Customer
parent: initiative-finoffer-mvp
covers: ["R1"]
sources:
  - docs/PRD.md
  - docs/ARCHITECTURE.md
  - src/finoffer/shared/base.py
  - src/finoffer/dependencies.py
  - src/finoffer/modules/customer/router.py
companions:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/prd-epic-customer/prd-epic-customer.md
refined: true
risk: low
status: done
---

# Customer

## Description

Gestão de clientes sintéticos com perfil financeiro completo e isolamento por tenant. Base consumida por Eligibility, Recommendation e Application Workflow via `GET /v1/customers/{id}`.

## Outcome

Operador pode criar clientes sintéticos com perfil financeiro, consultá-los por ID e listar por tenant — com isolamento por tenant funcionando ponta a ponta e contrato acordado com módulos downstream.

## Requirements

- R1 (FR-01, FR-02, FR-03, FR-04, FR-05): CRUD de cliente com perfil financeiro (nome, cpf_hash, score_credito 0-1000, renda_mensal, segmento enum, historico_produtos) e isolamento por tenant via get_tenant_id()
- R2 (instrumentation): Testes automatizados cobrindo criação, consulta por ID, listagem e isolamento de tenant com dois tenants distintos no mesmo banco

## Constraints

- C1: tenant_id sempre de get_tenant_id() — nunca do request body ou query params (ADR-003, ADR-010, AGENTS.md)
- C2: Todo modelo estende TenantBase (src/finoffer/shared/base.py)
- C3: Elegibilidade não é responsabilidade deste epic — apenas expõe o perfil

## Done when

- POST /v1/customers persiste com tenant_id do contexto e retorna perfil completo (201)
- GET /v1/customers/{id} retorna 404 para cliente de outro tenant
- GET /v1/customers lista apenas clientes do tenant autenticado (paginação básica)
- Testes de integração com PostgreSQL real: dois tenants, zero vazamento

## Boundaries

- Autenticação de usuário final: fora do escopo (ADR-010: tenant via X-Tenant-Id header)
- Elegibilidade, recomendação, propostas: módulos downstream consomem GET /v1/customers/{id}
- Atualização (PATCH): fora do escopo MVP
- Touch point: Eligibility — consome score_credito, renda_mensal, segmento; owner: epic-eligibility
- Touch point: Recommendation — consome historico_produtos, segmento; owner: epic-recommendation
- Touch point: Application Workflow — valida existência do cliente; owner: epic-application-workflow

## References

- parent — _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md, Requirements R1
- prd — _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/prd-epic-customer/prd-epic-customer.md

## Notes

- Open question: Formato de historico_produtos (UUID ou slug) — fechar com Product Catalog antes de CUST-02 (OQ-1)
- Open question: Cliente deve emitir evento de auditoria na criação? Módulo Audit sem router (OQ-2)
- Decision: cpf_hash incluído como boa prática de lab mesmo sem dados reais — 2026-11-30
- Decision: PATCH fora do escopo MVP; dados sintéticos imutáveis no lab — 2026-11-30
