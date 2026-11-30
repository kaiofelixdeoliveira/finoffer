---
id: 2
type: story
title: "Hardening e integração downstream"
parent: epic-customer
covers: ["R1", "R2"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/epic-customer.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/prd-epic-customer/prd-epic-customer.md
after: [1]
hitl: false
risk: low
refined: true
---

# CUST-02 — Hardening e integração downstream

## Description

Edge cases cobertos, contrato de resposta validado e testes de integração com dois tenants no banco comprovam zero vazamento entre tenants. Esta story assume CUST-01 merged — o scaffolding, migration e endpoints básicos já existem; o foco é cobertura de borda e validação do contrato downstream.

## Verify

Teste de integração com PostgreSQL real: dois tenants, zero vazamento; GET /{id} retorna 404 para id inexistente e para id de outro tenant; contrato de resposta acordado com Eligibility/Recommendation.

## Requirements

1. **Isolamento comprovado por integração** (R1 / FR-05)
   **Given** banco de dados PostgreSQL real com dois tenants (tenant-A e tenant-B) cada um com pelo menos um cliente
   **When** testes de integração em `tests/integration/test_customer_isolation.py` executam
   **Then** GET /v1/customers/{id_de_tenant_a} com X-Tenant-Id: tenant-B retorna 404
   **And** GET /v1/customers com X-Tenant-Id: tenant-B retorna apenas clientes do tenant-B
   **And** nenhum cliente do tenant-A aparece em nenhuma resposta do tenant-B

2. **404 para recurso inexistente** (R1 / FR-02)
   **Given** operador envia GET /v1/customers/{uuid-que-nao-existe} com X-Tenant-Id válido
   **When** query por id AND tenant_id não encontra registro
   **Then** sistema retorna 404 Not Found (indistinguível do 404 de cross-tenant)

3. **Contrato de resposta acordo downstream** (R1 / FR-04, R2)
   **Given** resposta de GET /v1/customers/{id}
   **When** módulos Eligibility e Recommendation consumiriam o endpoint
   **Then** resposta inclui campos: id (UUID), tenant_id, nome, cpf_hash, score_credito (int 0-1000), renda_mensal (Decimal), segmento (enum: varejo|premium|pme), historico_produtos (list[UUID])
   **And** ausência de campos extras não documentados (contrato mínimo estável)

4. **score_credito nos limites** (R1 / FR-01)
   **Given** operador envia POST /v1/customers com score_credito = 0 ou score_credito = 1000
   **When** validação Pydantic executa (valores nos limites do intervalo)
   **Then** sistema aceita e persiste corretamente (201)

5. **score_credito fora dos limites** (R1 / FR-01)
   **Given** operador envia POST /v1/customers com score_credito = -1 ou score_credito = 1001
   **When** validação Pydantic executa
   **Then** sistema retorna 422 com mensagem indicando o campo inválido

6. **historico_produtos vazio** (R1 / FR-01)
   **Given** operador envia POST /v1/customers com historico_produtos = []
   **When** payload é válido
   **Then** sistema persiste corretamente e GET retorna historico_produtos: []

7. **Paginação — limites** (R1 / FR-03)
   **Given** tenant com exatamente N clientes
   **When** GET /v1/customers?page=1&page_size=N retorna todos
   **Then** total = N, items tem N elementos
   **When** GET /v1/customers?page=2&page_size=N
   **Then** items = [], total = N (segunda página vazia)

8. **make test passa completo** (R2)
   **Given** suite completa incluindo testes de integração
   **When** make test executa com banco PostgreSQL disponível (make docker-up)
   **Then** todos os testes passam sem erros
   **And** make typecheck (mypy strict) passa sem erros

## Constraints

- tenant_id nunca vem do request body, query params ou cliente — apenas de get_tenant_id() (C1)
- Testes de integração exigem `make docker-up` antes (AGENTS.md)
- Alembic usa DATABASE_URL_SYNC (psycopg2), nunca postgresql+asyncpg (AGENTS.md)

## Boundaries

- Implementação de Eligibility ou Recommendation: fora do escopo
- Eventos de auditoria: fora do escopo (OQ-2 aberta — depende de decisão do módulo Audit)
- Autenticação de usuário final: fora do escopo (ADR-010)
- Deve não mudar: contrato de get_tenant_id() em src/finoffer/dependencies.py

## Open Questions

- OQ-1: Formato de historico_produtos (UUID vs slug) — fechar com Product Catalog antes de merge
  - Impacto: se for slug em vez de UUID, o campo muda de list[UUID] para list[str]
  - Bloqueador: não para CUST-02 em si, mas para validação downstream

## References

- parent — _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/epic-customer.md, Requirements R1, R2
- prd — _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/prd-epic-customer/prd-epic-customer.md (FR-01 a FR-05)
- after — story-cust-01-crud-cliente.md (id: 1)

## Notes

- Assumption: dois tenants suficientes para o teste de isolamento; UUIDs de tenant como strings curtas (ex: "tenant-a", "tenant-b") são aceitáveis no banco de teste
- Assumption: testes de integração em tests/integration/ usando pytest + asyncpg com banco real (make docker-up)
- Decisão: contrato de resposta mínimo é suficiente no MVP — Eligibility/Recommendation adaptam-se a adições futuras
