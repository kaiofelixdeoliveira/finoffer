---
id: 2
type: story
title: "Hardening e integração downstream"
parent: epic-product-catalog
covers: ["R1", "R2"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/epic-product-catalog.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/prd-epic-product-catalog/prd-epic-product-catalog.md
after: [1]
hitl: false
risk: low
refined: true
---

# PROD-02 — Hardening e integração downstream

## Description

Edge cases cobertos, `eligibility_rules` testado ponta a ponta e testes de integração com dois tenants comprovam zero vazamento. Esta story assume PROD-01 merged e OQ-1 (schema de eligibility_rules) já fechada. Foco: cobertura de borda, contrato downstream estável, e integração comprovada com PostgreSQL real.

## Verify

Teste de integração com PostgreSQL real: dois tenants, zero vazamento; Eligibility consome eligibility_rules sem transformação adicional; GET /{id} retorna 404 para id inexistente e para id de outro tenant.

## Requirements

1. **Isolamento comprovado por integração** (R1 / FR-05)
   **Given** banco PostgreSQL real com dois tenants (tenant-A e tenant-B) com produtos distintos
   **When** testes de integração em `tests/integration/test_product_isolation.py` executam
   **Then** GET /v1/products/{id_de_tenant_a} com X-Tenant-Id: tenant-B retorna 404
   **And** GET /v1/products com X-Tenant-Id: tenant-B retorna apenas produtos do tenant-B
   **And** nenhum produto do tenant-A aparece em nenhuma resposta do tenant-B

2. **404 para recurso inexistente** (R1 / FR-02)
   **Given** operador envia GET /v1/products/{uuid-que-nao-existe} com X-Tenant-Id válido
   **When** query por id AND tenant_id não encontra registro
   **Then** sistema retorna 404 Not Found (indistinguível do 404 de cross-tenant)

3. **eligibility_rules persiste completo e retorna idêntico** (R1 / FR-04)
   **Given** produto criado com eligibility_rules contendo todos os campos (schema OQ-1 fechado)
   **When** GET /v1/products/{id}
   **Then** eligibility_rules retornado é byte-a-byte idêntico ao enviado no POST (sem transformação, sem campos adicionados ou removidos)

4. **eligibility_rules com apenas campos opcionais presentes** (R1 / FR-04)
   **Given** operador envia POST /v1/products com eligibility_rules parcial (ex: apenas score_minimo)
   **When** validação Pydantic executa
   **Then** sistema aceita (201) e persiste somente os campos fornecidos
   **And** GET retorna eligibility_rules com apenas os campos enviados

5. **Contrato downstream estável** (R1 / FR-04, R2)
   **Given** resposta de GET /v1/products/{id}
   **When** módulo Eligibility consumiria o endpoint para avaliar um cliente
   **Then** resposta contém: id (UUID), tenant_id, nome, slug, tipo, descricao, eligibility_rules (objeto JSON completo conforme OQ-1)
   **And** ausência de campos extras não documentados

6. **slug único por tenant — 409 comprovado** (R1 / FR-06)
   **Given** dois produtos no mesmo tenant com mesmo slug
   **When** segundo POST tenta criar
   **Then** 409 Conflict (não 500, não 422)

7. **slug único por tenant — tenants distintos OK** (R1 / FR-06)
   **Given** dois tenants criando produto com mesmo slug via integração
   **When** ambos os POSTs executam
   **Then** ambos retornam 201 sem conflito

8. **Paginação — limites** (R1 / FR-03)
   **Given** tenant com exatamente N produtos
   **When** GET /v1/products?page=1&page_size=N retorna todos
   **Then** total = N, items tem N elementos
   **When** GET /v1/products?page=2&page_size=N
   **Then** items = [], total = N (segunda página vazia)

9. **make test passa completo** (R2)
   **Given** suite completa incluindo testes de integração
   **When** make test executa com banco PostgreSQL disponível (make docker-up)
   **Then** todos os testes passam sem erros
   **And** make typecheck (mypy strict) passa sem erros

## Constraints

- tenant_id nunca vem do request body — apenas de get_tenant_id() (C1)
- Alembic usa DATABASE_URL_SYNC (psycopg2), nunca postgresql+asyncpg (AGENTS.md)
- Testes de integração exigem `make docker-up` antes (AGENTS.md)

## Boundaries

- Avaliação de elegibilidade: fora do escopo — Product Catalog apenas persiste
- Autenticação de usuário final: fora do escopo (ADR-010)
- Eventos de auditoria: fora do escopo
- Deve não mudar: contrato de get_tenant_id() em src/finoffer/dependencies.py

## References

- parent — _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/epic-product-catalog.md, Requirements R1, R2
- prd — _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/prd-epic-product-catalog/prd-epic-product-catalog.md (FR-01 a FR-06)
- after — story-prod-01-crud-produto.md (id: 1)

## Notes

- Assumption: OQ-1 fechada antes desta story iniciar (bloqueador de PROD-01 já resolvido)
- Assumption: dois tenants suficientes para teste de isolamento (mesmo padrão de CUST-02)
- Assumption: eligibility_rules como JSONB — PostgreSQL não adiciona campos extras ao persistir
