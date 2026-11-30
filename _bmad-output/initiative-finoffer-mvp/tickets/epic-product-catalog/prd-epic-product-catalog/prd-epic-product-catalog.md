---
title: "Epic PRD — Módulo Product Catalog"
template: prd-epic
version: 1.1.0
status: draft
created: "2026-11-30"
updated: "2026-11-30"
sources:
  - docs/PRD.md
  - docs/PROJECT_CONTEXT.md
  - docs/ARCHITECTURE.md
  - src/finoffer/modules/product_catalog/router.py
  - src/finoffer/shared/base.py
---

# Epic PRD — Módulo Product Catalog

## Table of Contents

- [Contexto](#contexto)
- [Jornadas e fluxos](#jornadas-e-fluxos)
- [Regras, casos extremos e modos de falha](#regras-casos-extremos-e-modos-de-falha)
- [Requisitos](#requisitos)
- [Instrumentação](#instrumentação)
- [Costuras](#costuras)
- [Mapa de histórias](#mapa-de-histórias)
- [Questões abertas](#questões-abertas)

---

## Contexto

**Objetivo desta épica:** Implementar o catálogo de produtos financeiros sintéticos do FinOffer — cadastro, consulta e exposição de regras de elegibilidade — como contrato base para Eligibility, Recommendation e AI Assistant.

**Requisitos do PRD que esta épica entrega:**

| ID | Requisito |
|---|---|
| FR-02 | Cadastrar e consultar produtos financeiros |
| FR-03 | Consultar regras de elegibilidade de um produto |

**Fora do escopo desta épica:**
- Avaliação de elegibilidade (módulo Eligibility consome as regras, não as avalia aqui)
- Recomendação e ranking de produtos (módulo Recommendation)
- Documentação de produto para RAG (módulo AI Assistant)
- Configuração de tenant (sem UI de administração no MVP)

**Invariantes que incidem com maior força:**
- **Isolamento de tenant (ADR-003 / NFR-07):** `tenant_id` sempre vem de `get_tenant_id()` — nunca de parâmetros do cliente. Produtos pertencem a um tenant.
- **Elegibilidade determinística (PRD FR-04 / AGENTS.md):** As regras de elegibilidade são dados — estruturas persistidas que o módulo Eligibility interpreta de forma determinística. Product Catalog não avalia elegibilidade.

**Key results desta épica:**

| KR | Passável | Bom | Excelente |
|---|---|---|---|
| Contrato de regras de elegibilidade | Regras retornam como JSON livre | Regras seguem schema tipado e validado | Schema acordado com Eligibility antes de PROD-01 ser mesclado |
| Cobertura de testes | Teste manual de criação e consulta | Testes automatizados cobrindo CRUD e isolamento | Testes de integração com banco real |

---

## Jornadas e fluxos

### UJ-1 — Registrar produto financeiro sintético

**Protagonista:** Operador de Tenant via API  
**Situação:** Precisa popular o catálogo com produtos financeiros fictícios para habilitar recomendações e testes de elegibilidade.

| # | Ação | Resposta do sistema |
|---|---|---|
| 1 | Envia `POST /v1/products` com `X-Tenant-Id` e payload de produto | Sistema valida o payload e extrai `tenant_id` do header |
| 2 | — | Sistema persiste o produto com `tenant_id` do contexto e as regras de elegibilidade estruturadas |
| 3 | — | Retorna `201 Created` com o produto criado, incluindo `id` gerado |

**Fluxo alternativo — `X-Tenant-Id` ausente:** `401 Unauthorized`.  
**Fluxo alternativo — payload inválido:** `422 Unprocessable Entity`.

---

### UJ-2 — Consultar produto por ID e suas regras de elegibilidade

**Protagonista:** Módulo Eligibility ou Operador via API  
**Situação:** Eligibility precisa das regras do produto para avaliar se um cliente é elegível.

| # | Ação | Resposta do sistema |
|---|---|---|
| 1 | Envia `GET /v1/products/{id}` com `X-Tenant-Id` | Sistema extrai `tenant_id` |
| 2 | — | Sistema consulta o produto filtrando por `id` **e** `tenant_id` |
| 3 | — | Retorna `200 OK` com dados do produto **incluindo** `eligibility_rules` estruturado |

**Fluxo alternativo — produto de outro tenant:** `404 Not Found`.

---

### UJ-3 — Listar produtos do tenant

**Protagonista:** Módulo Recommendation ou Operador  
**Situação:** Recommendation precisa do catálogo de produtos disponíveis para gerar ofertas.

| # | Ação | Resposta do sistema |
|---|---|---|
| 1 | Envia `GET /v1/products` com `X-Tenant-Id` e filtros opcionais | Sistema extrai `tenant_id` |
| 2 | — | Sistema retorna lista paginada de produtos **apenas do tenant autenticado** |

---

```mermaid
flowchart TD
    API["Operador / Eligibility / Recommendation"] -->|POST /v1/products| CREATE["Validar + extrair tenant_id\n+ persistir produto + regras"]
    API -->|GET /v1/products/:id| READ["Buscar por id\nFILTRADO por tenant_id\n+ eligibility_rules"]
    API -->|GET /v1/products| LIST["Listar\nFILTRADO por tenant_id"]

    CREATE -->|tenant ausente/inválido| E401["401 / 400"]
    CREATE -->|payload inválido| E422["422"]
    CREATE -->|ok| DB[(PostgreSQL)]

    READ -->|não encontrado ou outro tenant| E404["404"]
    READ -->|ok| DB

    LIST -->|ok| DB
    DB --> RESP["Resposta ao chamador"]
```

---

## Regras, casos extremos e modos de falha

| Caso | Comportamento |
|---|---|
| `X-Tenant-Id` ausente | `401 Unauthorized` |
| `GET /products/{id}` para produto de outro tenant | `404 Not Found` — sem revelar existência |
| `POST /products` com `tenant_id` no body | Campo ignorado; `tenant_id` sempre do contexto |
| `eligibility_rules` vazio ou nulo | [ASSUMPTION: produto com regras vazias é válido — significa "sem restrições"] |
| Produto com mesmo `slug` duplicado no tenant | [ASSUMPTION: `slug` é único por tenant — constraint de banco] |
| Regras de elegibilidade com schema inválido | `422 Unprocessable Entity` — validação Pydantic na entrada |
| Banco indisponível | `500 Internal Server Error` |
| Listagem com `page` além do total | `items: []`, `total` correto |

---

## Requisitos

### Catálogo de produtos

**FR-01 — Criar produto:** Um operador pode criar um produto financeiro sintético com `nome`, `slug` (único no tenant), `tipo` (enum), `descricao`, e `eligibility_rules`; o sistema persiste com `tenant_id` do contexto e retorna o produto criado.

**FR-02 — Consultar produto por ID:** Um operador ou serviço downstream pode obter o produto pelo `id`, incluindo `eligibility_rules`; produtos de outros tenants retornam `404`.

**FR-03 — Listar produtos do tenant:** Um operador ou Recommendation pode listar todos os produtos do tenant com paginação; a lista nunca inclui produtos de outros tenants.

**FR-04 — Regras de elegibilidade estruturadas (FR-03 do PRD):** Cada produto tem `eligibility_rules` como estrutura JSON tipada com critérios como `score_minimo`, `renda_minima`, `segmentos_permitidos` (lista de enum) e `historico_excluido` (lista de product_ids). Schema acordado com módulo Eligibility.

**FR-05 — Tipos de produto:** Campo `tipo` é enum: `emprestimo_pessoal`, `credito_consignado`, `cartao_credito`, `financiamento`, `investimento`.

**FR-06 — Isolamento por tenant:** Toda operação filtra por `tenant_id` do contexto; `tenant_id` nunca vem de parâmetros do cliente.

Links com jornadas:
- FR-01 → UJ-1 (beats 1–3)
- FR-02 → UJ-2 (beats 1–3)
- FR-03 → UJ-3 (beats 1–3) [FR-03 do PRD mapeado aqui]
- FR-04 → UJ-2 (beat 3)
- FR-05 → UJ-1 (beat 2)
- FR-06 → UJ-1 (beat 2), UJ-2 (beat 2), UJ-3 (beat 2)

---

## Instrumentação

| Medição | Onde ler | Por quem |
|---|---|---|
| Testes automatizados passando (criar, consultar, listar, isolamento) | CI — `make test` | Dev / CI |
| Schema de `eligibility_rules` validado e acordado com Eligibility | Contrato de código (Pydantic) | Dev |
| Nenhum teste de isolamento de tenant falha com dois tenants no banco | `tests/integration/` | Dev / CI |

---

## Costuras

| Contraparte | O que Product Catalog oferece / precisa | Dono | Indisponibilidade |
|---|---|---|---|
| **Eligibility** | Oferece: `GET /v1/products/{id}` com `eligibility_rules` estruturado | Product Catalog | Eligibility não consegue avaliar elegibilidade |
| **Recommendation** | Oferece: `GET /v1/products` com catálogo paginado por tenant | Product Catalog | Recommendation não consegue gerar ofertas |
| **Customer** | Precisa: formato de `product_id` para `historico_produtos` do cliente (OQ-1 do Customer) | Customer | Dependência de contrato, não de runtime |
| **AI Assistant** | Oferece: `descricao` e metadados do produto para indexação RAG | Product Catalog | AI Assistant sem dados de produto para RAG |
| **PostgreSQL** | Precisa: conexão async via asyncpg | Infra | `500 Internal Server Error` |

---

## Mapa de histórias

### PROD-01 — CRUD de produto com regras de elegibilidade

**Resultado:** Um operador pode criar um produto financeiro sintético com regras de elegibilidade estruturadas, consultá-lo por ID e listar produtos do tenant — com isolamento por tenant e contrato acordado com Eligibility.

**Jornadas entregues:** UJ-1 (completa), UJ-2 (completa), UJ-3 (completa)

**FRs cobertos:** FR-01, FR-02, FR-03, FR-04, FR-05, FR-06

**Critério de aceite mínimo:**
- `POST /v1/products` persiste com `tenant_id` do contexto e `eligibility_rules` validado
- `GET /v1/products/{id}` retorna `404` para produto de outro tenant
- `GET /v1/products` lista apenas produtos do tenant (paginação básica)
- Schema de `eligibility_rules` revisado e acordado com quem implementar Eligibility (OQ-1 fechada)
- Testes automatizados cobrindo criação, consulta e isolamento

---

### PROD-02 — Hardening e integração com módulos downstream

**Resultado:** Product Catalog está pronto para ser consumido por Eligibility, Recommendation e AI Assistant — edge cases cobertos, contrato de `eligibility_rules` testado ponta a ponta.

**Jornadas entregues:** UJ-2 (fluxos alternativos), UJ-3 (isolamento com dois tenants no banco)

**FRs cobertos:** FR-02 (404 cross-tenant), FR-03 (paginação além do total), FR-06 (integração)

**Critério de aceite mínimo:**
- Teste de integração com PostgreSQL real: dois tenants — zero vazamento entre eles
- Eligibility consegue consumir `eligibility_rules` sem transformação adicional
- `GET /products/{id}` retorna `404` para id inexistente e para id de outro tenant

---

### Matriz de cobertura de FRs

| FR | PROD-01 | PROD-02 |
|---|---|---|
| FR-01 Criar produto | ✅ | — |
| FR-02 Consultar por ID | ✅ | ✅ (edge cases) |
| FR-03 Listar produtos | ✅ | — |
| FR-04 Regras de elegibilidade | ✅ | — |
| FR-05 Tipos de produto | ✅ | — |
| FR-06 Isolamento por tenant | ✅ | ✅ (integração) |

**Cobertura: 100% dos FRs e medições de instrumentação cobertos.**

---

## Questões abertas

| ID | Questão | Dono | Necessário em | FRs bloqueados |
|---|---|---|---|---|
| OQ-1 | Schema exato de `eligibility_rules`: quais campos, tipos e ranges? Ex: `score_minimo` (int), `renda_minima` (decimal), `segmentos_permitidos` (lista de enum). Deve ser acordado com quem implementar Eligibility antes de PROD-01 ser mesclado. | Dev + PM | Antes de PROD-01 | FR-04 |
| OQ-2 | Formato de `product_id` nos campos de referência cruzada (ex: `historico_excluido`, `historico_produtos` do Customer): UUID ou slug? Fechar com Customer (OQ-1 do Customer) | Dev | Antes de PROD-01 | FR-04, Customer FR-04 |
| OQ-3 | `descricao` do produto para RAG: texto livre ou formato estruturado (ex: markdown com seções fixas)? [ASSUMPTION: texto livre no MVP; AI Assistant extrai o que precisar] | PM + Dev | Antes de AI Assistant | — (não bloqueia MVP) |
| OQ-4 | Atualização de produto (`PATCH /products/{id}`) é necessária no MVP? [ASSUMPTION: fora do escopo — dados sintéticos são imutáveis no lab] | PM | — | — |
