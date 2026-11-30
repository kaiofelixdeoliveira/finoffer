---
id: 1
type: story
title: "CRUD de produto com regras de elegibilidade"
parent: epic-product-catalog
covers: ["R1", "R2"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/epic-product-catalog.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/prd-epic-product-catalog/prd-epic-product-catalog.md
after: []
hitl: false
risk: low
refined: true
unknown: "Schema exato de eligibility_rules não acordado com Eligibility ainda — fechar OQ-1 antes de implementar"
---

# PROD-01 — CRUD de produto com regras de elegibilidade

> **BLOQUEADOR (OQ-1):** Schema de `eligibility_rules` deve ser acordado com quem implementar o módulo Eligibility antes do merge desta story. Ver Open Questions abaixo.

## Description

Operador cria produtos financeiros sintéticos com `eligibility_rules` estruturado, consulta por ID (incluindo as regras completas) e lista o catálogo por tenant. Inclui scaffolding do módulo (model, schema, service, router, migration) e schema de `eligibility_rules` revisado e acordado com Eligibility.

## Verify

POST cria com tenant_id do contexto e eligibility_rules validado; GET /{id} retorna 404 para outro tenant; GET / lista só o tenant autenticado; schema de eligibility_rules acordado com Eligibility (OQ-1 fechada); testes automatizados passam.

## Requirements

1. **Criar produto** (R1 / FR-01)
   **Given** operador envia POST /v1/products com X-Tenant-Id válido e payload com nome, slug (string URL-friendly), tipo (enum), descricao (texto livre), eligibility_rules (ver schema em OQ-1)
   **When** payload é válido e X-Tenant-Id está presente
   **Then** sistema persiste o produto com tenant_id do contexto autenticado (nunca do payload) e retorna 201 Created com objeto completo incluindo id gerado
   **And** campo tenant_id no body é ignorado silenciosamente se presente

2. **slug único por tenant** (R1 / FR-01, FR-06)
   **Given** operador envia POST /v1/products com slug já existente no mesmo tenant
   **When** constraint unique(tenant_id, slug) é violada
   **Then** sistema retorna 409 Conflict

3. **slug de tenants diferentes pode repetir** (R1 / FR-06)
   **Given** dois tenants com um produto de mesmo slug
   **When** GET /v1/products com X-Tenant-Id de cada tenant
   **Then** cada tenant vê apenas seu próprio produto com aquele slug (isolamento preservado)

4. **Rejeitar tenant ausente** (R1 / FR-05)
   **Given** operador envia POST /v1/products sem cabeçalho X-Tenant-Id
   **When** get_tenant_id() falha
   **Then** sistema retorna 401 Unauthorized

5. **eligibility_rules validado** (R1 / FR-04)
   **Given** operador envia POST /v1/products com eligibility_rules válido (schema OQ-1 fechado)
   **When** validação Pydantic executa
   **Then** sistema persiste as regras como JSONB sem transformação
   **And** GET /v1/products/{id} retorna eligibility_rules completo e idêntico ao enviado

6. **eligibility_rules com campo inválido** (R1 / FR-04)
   **Given** operador envia POST /v1/products com eligibility_rules faltando campo obrigatório ou com tipo inválido
   **When** validação Pydantic falha
   **Then** sistema retorna 422 com detalhe do campo inválido

7. **Consultar produto por ID** (R1 / FR-02)
   **Given** operador envia GET /v1/products/{id} com X-Tenant-Id do tenant dono do produto
   **When** produto existe e pertence ao tenant autenticado
   **Then** sistema retorna 200 OK com todos os campos incluindo eligibility_rules completo

8. **Isolamento na consulta por ID** (R1 / FR-02, FR-05)
   **Given** operador envia GET /v1/products/{id} com X-Tenant-Id de um tenant diferente do dono
   **When** query filtra por id AND tenant_id do contexto
   **Then** sistema retorna 404 Not Found sem revelar a existência do recurso em outro tenant

9. **Listar produtos do tenant** (R1 / FR-03, FR-05)
   **Given** operador envia GET /v1/products com X-Tenant-Id
   **When** query filtra por tenant_id do contexto com paginação (page, page_size)
   **Then** sistema retorna 200 OK com items, total, page, page_size contendo apenas produtos do tenant autenticado

10. **Cobertura de testes** (R2)
    **Given** suite de testes automatizados em tests/
    **When** make test executa
    **Then** testes cobrem criação, consulta por ID, listagem, isolamento de tenant e validação de eligibility_rules

## Constraints

- tenant_id nunca vem do request body — apenas de get_tenant_id() (C1)
- Modelo Product estende TenantBase (C2)
- Product Catalog não avalia elegibilidade — apenas persiste as regras como dados (C3)
- Alembic usa DATABASE_URL_SYNC (psycopg2), nunca postgresql+asyncpg (AGENTS.md)

## Boundaries

- Avaliação de elegibilidade: módulo Eligibility consome eligibility_rules, não este módulo
- PATCH /products/{id}: fora do escopo MVP
- Recomendação e ranking: módulo Recommendation
- Documentação RAG: módulo AI Assistant
- Deve não mudar: contrato de get_tenant_id() em src/finoffer/dependencies.py

## Open Questions

- **OQ-1 (BLOQUEADOR):** Schema exato de `eligibility_rules` — acordar com quem implementar Eligibility antes de PROD-01 ser mergeado
  - Proposta de schema base (a confirmar):
    ```json
    {
      "score_minimo": 500,
      "renda_minima": 3000.00,
      "segmentos_permitidos": ["varejo", "premium"],
      "historico_excluido": ["uuid-produto-conflitante"]
    }
    ```
  - Todos os campos opcionais (ausência = sem restrição para aquele critério)
  - Decisão: quem implementar Eligibility deve validar este schema antes de PROD-01 ser mergeado

- **OQ-2:** product_id nos campos de referência cruzada (ex: historico_excluido): UUID ou slug?
  - Impacto: se slug, field muda de list[UUID] para list[str] e requer constraint de unicidade por tenant

## References

- parent — _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/epic-product-catalog.md, Requirements R1, R2
- prd — _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/prd-epic-product-catalog/prd-epic-product-catalog.md (FR-01 a FR-06)

## Notes

- Assumption: eligibility_rules armazenado como JSONB no PostgreSQL — flexível e sem migration para adicionar campos
- Assumption: tipo de produto como enum (ex: credito_pessoal|credito_consignado|cartao|investimento); valores finais dependem do PRD
- Assumption: Pydantic extra = "ignore" — campos extras no payload descartados silenciosamente
- Decisão: descricao como texto livre no MVP — AI Assistant extrai o que precisar para RAG
