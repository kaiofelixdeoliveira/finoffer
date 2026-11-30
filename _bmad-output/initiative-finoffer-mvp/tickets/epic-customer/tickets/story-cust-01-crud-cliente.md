---
id: 1
type: story
title: "CRUD de cliente com perfil financeiro"
parent: epic-customer
covers: ["R1", "R2"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/epic-customer.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/prd-epic-customer/prd-epic-customer.md
after: []
hitl: false
risk: low
refined: true
---

# CUST-01 — CRUD de cliente com perfil financeiro

## Description

Operador cria clientes sintéticos com perfil financeiro completo, consulta por ID e lista por tenant — com isolamento por tenant funcionando ponta a ponta. Inclui scaffolding do módulo (model, schema, service, router, migration) e testes automatizados cobrindo criação, consulta e isolamento.

## Verify

POST cria com tenant_id do contexto; GET /{id} retorna 404 para outro tenant; GET / lista só o tenant autenticado; schema inclui score_credito, renda_mensal, segmento, historico_produtos; testes automatizados passam.

## Requirements

1. **Criar cliente** (R1 / FR-01)
   **Given** operador envia POST /v1/customers com X-Tenant-Id válido e payload com nome, cpf_hash, score_credito (0-1000), renda_mensal, segmento (varejo|premium|pme), historico_produtos (lista de UUIDs)
   **When** payload é válido e X-Tenant-Id está presente
   **Then** sistema persiste o cliente com tenant_id do contexto autenticado (nunca do payload) e retorna 201 Created com objeto completo incluindo id gerado
   **And** campo tenant_id no body é ignorado silenciosamente se presente

2. **Rejeitar tenant ausente** (R1 / FR-05)
   **Given** operador envia POST /v1/customers sem cabeçalho X-Tenant-Id
   **When** get_tenant_id() falha por ausência do header
   **Then** sistema retorna 401 Unauthorized

3. **Rejeitar payload inválido** (R1 / FR-01)
   **Given** operador envia POST /v1/customers com score_credito fora de 0-1000 ou campo obrigatório ausente
   **When** validação Pydantic falha
   **Then** sistema retorna 422 Unprocessable Entity com detalhes de validação

4. **Consultar cliente por ID** (R1 / FR-02)
   **Given** operador envia GET /v1/customers/{id} com X-Tenant-Id do tenant dono do cliente
   **When** cliente existe e pertence ao tenant autenticado
   **Then** sistema retorna 200 OK com perfil completo incluindo score_credito, renda_mensal, segmento, historico_produtos

5. **Isolamento na consulta por ID** (R1 / FR-02, FR-05)
   **Given** operador envia GET /v1/customers/{id} com X-Tenant-Id de um tenant diferente do dono do cliente
   **When** query filtra por id AND tenant_id do contexto
   **Then** sistema retorna 404 Not Found sem revelar a existência do recurso em outro tenant

6. **Listar clientes do tenant** (R1 / FR-03, FR-05)
   **Given** operador envia GET /v1/customers com X-Tenant-Id
   **When** query filtra por tenant_id do contexto com paginação (page, page_size)
   **Then** sistema retorna 200 OK com items, total, page, page_size contendo apenas clientes do tenant autenticado

7. **Listagem além do total** (R1 / FR-03)
   **Given** operador envia GET /v1/customers?page=999 além do total de registros
   **When** paginação não encontra registros
   **Then** sistema retorna items: [], total correto

8. **Cobertura de testes** (R2 / instrumentation)
   **Given** suite de testes automatizados em tests/
   **When** make test executa
   **Then** testes cobrem criação, consulta por ID, listagem e isolamento de tenant (dois tenants distintos no mesmo banco, zero vazamento)

## Constraints

- tenant_id nunca vem do request body, query params ou cliente — apenas de get_tenant_id() (C1)
- Modelo Customer estende TenantBase de src/finoffer/shared/base.py (C2)
- Elegibilidade não é implementada aqui (C3)
- Alembic usa DATABASE_URL_SYNC (psycopg2), nunca postgresql+asyncpg (AGENTS.md)

## Boundaries

- Autenticação de usuário final: fora do escopo (ADR-010)
- PATCH /customers/{id}: fora do escopo MVP
- Eventos de auditoria: fora do escopo desta story (OQ-2 aberta)
- Deve não mudar: contrato de get_tenant_id() em src/finoffer/dependencies.py
- Deve não mudar: TenantBase em src/finoffer/shared/base.py

## References

- parent — _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/epic-customer.md, Requirements R1, R2
- prd — _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/prd-epic-customer/prd-epic-customer.md (FR-01 a FR-05, UJ-1 a UJ-3)

## Notes

- Assumption: sem controle de idempotência no MVP — criação simultânea resulta em dois registros distintos
- Assumption: sem constraint de unicidade de email no MVP — apenas id é chave primária
- Assumption: Pydantic extra = "ignore" — campos extras no payload são descartados silenciosamente
