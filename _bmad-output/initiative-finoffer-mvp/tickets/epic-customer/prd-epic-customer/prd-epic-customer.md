---
title: "Epic PRD — Módulo Customer"
template: prd-epic
version: 1.1.0
status: draft
created: "2026-11-30"
updated: "2026-11-30"
sources:
  - docs/PRD.md
  - docs/PROJECT_CONTEXT.md
  - docs/ARCHITECTURE.md
  - src/finoffer/modules/customer/router.py
  - src/finoffer/shared/base.py
  - src/finoffer/dependencies.py
---

# Epic PRD — Módulo Customer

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

**Objetivo desta épica:** Implementar o módulo de gestão de clientes sintéticos do FinOffer — cadastro, consulta e isolamento por tenant — como base para elegibilidade, recomendação e application workflow.

**Requisitos do PRD que esta épica entrega:**

| ID | Requisito |
|---|---|
| FR-01 | Cadastrar e consultar clientes sintéticos |
| FR-17 | Isolar dados entre tenants (cliente pertence a um tenant) |

**Fora do escopo desta épica:**
- Autenticação de usuário final (ADR-010: tenant via `X-Tenant-Id` header)
- Regras de elegibilidade (módulo Eligibility)
- Recomendações e ofertas (módulos Recommendation e Offer Management)
- Processamento assíncrono de propostas (módulo Application Workflow)

**Invariantes que incidem com maior força:**
- **Isolamento de tenant (ADR-003 / NFR-07):** `tenant_id` sempre vem de `get_tenant_id()` em `dependencies.py` — nunca de parâmetros do cliente. Toda consulta filtra por `tenant_id`.
- **TenantBase:** todo modelo de domínio estende `TenantBase` (`src/finoffer/shared/base.py`), que fornece `id` (UUID), `tenant_id` (UUID indexado), `created_at` e `updated_at`.

**Key results desta épica:**

| KR | Passável | Bom | Excelente |
|---|---|---|---|
| Cobertura de testes de isolamento de tenant | Teste manual | Testes automatizados cobrindo criação e consulta com tenants distintos | Testes de integração com banco real verificando ausência de vazamento entre tenants |
| Completude do modelo de perfil | Apenas campos obrigatórios cadastrados | Atributos de perfil financeiro presentes e validados | Atributos compatíveis com contrato esperado por Eligibility e Recommendation |

---

## Jornadas e fluxos

### UJ-1 — Registrar cliente sintético

**Protagonista:** Operador de Tenant via API  
**Situação:** Precisa popular o sistema com dados sintéticos de clientes para testar elegibilidade e recomendações.

| # | Ação | Resposta do sistema |
|---|---|---|
| 1 | Envia `POST /v1/customers` com `X-Tenant-Id` e payload de perfil do cliente | Sistema valida o payload e extrai `tenant_id` do header |
| 2 | — | Sistema persiste o cliente com o `tenant_id` extraído do contexto autenticado |
| 3 | — | Retorna `201 Created` com o objeto do cliente criado, incluindo `id` gerado e `tenant_id` |

**Valor:** Operador tem um cliente persistido que pode ser usado em fluxos downstream (elegibilidade, proposta).

**Fluxo alternativo — payload inválido:**
- Sistema retorna `422 Unprocessable Entity` com detalhes de validação.

**Fluxo alternativo — `X-Tenant-Id` ausente:**
- Sistema retorna `401 Unauthorized` (comportamento de `get_tenant_id()`).

---

### UJ-2 — Consultar cliente por ID

**Protagonista:** Serviço downstream (Eligibility, Recommendation) ou operador via API  
**Situação:** Precisa obter os dados de perfil de um cliente específico para calcular elegibilidade ou gerar recomendações.

| # | Ação | Resposta do sistema |
|---|---|---|
| 1 | Envia `GET /v1/customers/{id}` com `X-Tenant-Id` | Sistema extrai `tenant_id` do header |
| 2 | — | Sistema consulta o cliente filtrando por `id` **e** `tenant_id` |
| 3 | — | Retorna `200 OK` com o perfil completo do cliente |

**Fluxo alternativo — cliente não pertence ao tenant:**
- Sistema retorna `404 Not Found` (sem vazar a existência do recurso em outro tenant).

**Fluxo alternativo — cliente não existe:**
- Sistema retorna `404 Not Found`.

---

### UJ-3 — Listar clientes do tenant

**Protagonista:** Operador de Tenant  
**Situação:** Precisa verificar quais clientes sintéticos existem no tenant para auditoria ou seleção de casos de teste.

| # | Ação | Resposta do sistema |
|---|---|---|
| 1 | Envia `GET /v1/customers` com `X-Tenant-Id` e parâmetros opcionais de paginação | Sistema extrai `tenant_id` |
| 2 | — | Sistema retorna lista paginada de clientes **apenas do tenant autenticado** |
| 3 | — | Retorna `200 OK` com `items`, `total`, `page`, `page_size` |

---

```mermaid
flowchart TD
    API["Operador / Serviço"] -->|POST /v1/customers| CREATE["Validar payload\n+ extrair tenant_id"]
    API -->|GET /v1/customers/:id| READ["Buscar por id\nFILTRADO por tenant_id"]
    API -->|GET /v1/customers| LIST["Listar\nFILTRADO por tenant_id"]

    CREATE -->|tenant_id inválido / ausente| E401["401 Unauthorized"]
    CREATE -->|payload inválido| E422["422 Unprocessable Entity"]
    CREATE -->|ok| DB[(PostgreSQL\nshared schema)]

    READ -->|não encontrado ou tenant errado| E404["404 Not Found"]
    READ -->|ok| DB

    LIST -->|ok| DB

    DB --> RESP["Resposta ao chamador"]
```

---

## Regras, casos extremos e modos de falha

| Caso | Comportamento |
|---|---|
| `X-Tenant-Id` ausente na requisição | `get_tenant_id()` lança exceção → `401 Unauthorized` |
| `X-Tenant-Id` não é UUID válido | `get_tenant_id()` lança exceção → `400 Bad Request` |
| `GET /customers/{id}` onde o cliente existe mas pertence a outro tenant | `404 Not Found` — sem revelar existência |
| `POST /customers` com `tenant_id` no body | Campo ignorado; `tenant_id` sempre vem do contexto |
| Dois requests simultâneos criando o mesmo cliente (idempotência) | [ASSUMPTION: sem controle de idempotência no MVP — criação resulta em dois registros distintos] |
| `email` ou campo único duplicado no mesmo tenant | [ASSUMPTION: sem constraint de unicidade de email no MVP — apenas `id` é chave primária] |
| Banco indisponível | FastAPI / SQLAlchemy retornam `500 Internal Server Error`; sem retry no MVP |
| Paginação com `page` além do total de registros | Retorna `items: []`, `total` correto |
| Payload com campos extras desconhecidos | Pydantic ignora por padrão (`extra = "ignore"`) [ASSUMPTION] |

---

## Requisitos

### Gestão de cliente

**FR-01 — Criar cliente:** Um operador pode criar um cliente sintético enviando um payload de perfil; o sistema persiste o cliente com o `tenant_id` do contexto autenticado e retorna o objeto criado com `id` gerado.

**FR-02 — Consultar cliente por ID:** Um operador ou serviço downstream pode obter o perfil completo de um cliente pelo `id`, desde que o cliente pertença ao tenant autenticado; clientes de outros tenants retornam `404`.

**FR-03 — Listar clientes do tenant:** Um operador pode listar todos os clientes do seu tenant com paginação (`page`, `page_size`); a lista nunca inclui clientes de outros tenants.

**FR-04 — Atributos de perfil financeiro:** Um cliente sintético possui atributos: `nome`, `cpf_hash` [ASSUMPTION: hash do CPF, não CPF em texto], `score_credito` (inteiro 0–1000), `renda_mensal` (decimal), `segmento` (enum: `varejo`, `premium`, `pme`), `historico_produtos` (lista de product_ids).

**FR-05 — Isolamento por tenant (FR-17 do PRD):** Toda operação de leitura ou escrita filtra por `tenant_id` extraído de `get_tenant_id()`; `tenant_id` nunca vem de parâmetros do cliente.

Links com jornadas:
- FR-01 → UJ-1 (beats 1–3)
- FR-02 → UJ-2 (beats 1–3)
- FR-03 → UJ-3 (beats 1–3)
- FR-04 → UJ-1 (beat 2), UJ-2 (beat 3)
- FR-05 → UJ-1 (beat 2), UJ-2 (beat 2), UJ-3 (beat 2)

---

## Instrumentação

**O que prova que esta épica atingiu a banda "Bom":**

| Medição | Onde ler | Por quem |
|---|---|---|
| Testes automatizados passando (criar, consultar por ID, listar, isolamento de tenant) | CI — `make test` | Dev / CI pipeline |
| Nenhum teste de isolamento de tenant falha com dois tenants distintos no mesmo banco | `tests/integration/` | Dev / CI pipeline |
| Atributos de perfil financeiro presentes na resposta de `GET /customers/{id}` | Schema de resposta validado por testes | Dev |

**Eventos a registrar (para Audit — FR-12):**
- [ASSUMPTION: módulo Audit não tem router registrado (AGENTS.md); customer emite eventos via shared audit service, não via HTTP] — fora do escopo desta épica; registrar como questão aberta.

---

## Costuras

| Contraparte | O que Customer precisa / oferece | Dono | Indisponibilidade |
|---|---|---|---|
| **Eligibility** | Oferece: `GET /v1/customers/{id}` com perfil completo (`score_credito`, `renda_mensal`, `segmento`) | Módulo Customer | Eligibility não consegue avaliar elegibilidade; retorna erro |
| **Recommendation** | Oferece: `GET /v1/customers/{id}` com `historico_produtos` e `segmento` | Módulo Customer | Recommendation não consegue gerar recomendação personalizada |
| **Application Workflow** | Oferece: validação de existência de cliente por ID no tenant | Módulo Customer | Workflow não consegue registrar proposta |
| **PostgreSQL** | Precisa: conexão async via asyncpg (URL `DATABASE_URL`) | Infra | `500 Internal Server Error`; sem retry no MVP |
| **dependencies.py** (`get_tenant_id`) | Precisa: tenant_id resolvido do header `X-Tenant-Id` | Shared | `401`/`400` conforme ADR-010 |

---

## Mapa de histórias

### CUST-01 — CRUD de cliente com perfil financeiro

**Resultado:** Um operador pode criar um cliente sintético com perfil financeiro completo (score, renda, segmento, histórico de produtos), consultá-lo por ID e listar clientes do tenant — com isolamento por tenant funcionando ponta a ponta.

**Jornadas entregues:** UJ-1 (completa), UJ-2 (completa), UJ-3 (completa)

**FRs cobertos:** FR-01, FR-02, FR-03, FR-04, FR-05

**Critério de aceite mínimo:**
- `POST /v1/customers` persiste com `tenant_id` do contexto e retorna perfil completo
- `GET /v1/customers/{id}` retorna `404` para cliente de outro tenant
- `GET /v1/customers` lista apenas clientes do tenant autenticado (paginação básica)
- Schema inclui `score_credito`, `renda_mensal`, `segmento`, `historico_produtos`
- Testes automatizados cobrindo criação, consulta e isolamento de tenant

---

### CUST-02 — Hardening: edge cases e integração com módulos downstream

**Resultado:** O módulo Customer está pronto para ser consumido por Eligibility, Recommendation e Application Workflow — contratos validados, casos de erro cobertos e testes de integração passando.

**Jornadas entregues:** UJ-2 (fluxos alternativos), UJ-3 (isolamento verificado com dois tenants no banco)

**FRs cobertos:** FR-02 (404 cross-tenant), FR-03 (paginação além do total), FR-05 (teste de integração)

**Critério de aceite mínimo:**
- Teste de integração com PostgreSQL real: dois tenants — zero vazamento entre eles
- Contrato de resposta documentado e acordado com Eligibility/Recommendation (OQ-1 fechada)
- `GET /customers/{id}` retorna `404` para id inexistente e para id de outro tenant

---

### Matriz de cobertura de FRs

| FR | CUST-01 | CUST-02 |
|---|---|---|
| FR-01 Criar cliente | ✅ | — |
| FR-02 Consultar por ID | ✅ | ✅ (edge cases) |
| FR-03 Listar clientes | ✅ | — |
| FR-04 Atributos de perfil | ✅ | — |
| FR-05 Isolamento por tenant | ✅ | ✅ (integração) |

**Cobertura: 100% dos FRs e medições de instrumentação cobertos.**

---

## Questões abertas

| ID | Questão | Dono | Necessário em | FRs bloqueados |
|---|---|---|---|---|
| OQ-1 | Contrato exato de `historico_produtos`: lista de `product_id` (UUID)? Ou lista de slugs de produto? O contrato deve ser acordado com Product Catalog antes de implementar CUST-02. | PM + Dev | Antes de CUST-02 | FR-04 |
| OQ-2 | Customer deve emitir evento de auditoria na criação? Módulo Audit não tem router (AGENTS.md). Como o evento chega ao Audit no MVP — chamada direta ao service, ou fila? | Dev + Arquiteto | Antes de CUST-01 (se obrigatório no MVP) | FR-12 (Audit) |
| OQ-3 | `cpf_hash` é necessário no MVP (dados sintéticos)? Ou basta `nome` e um identificador opaco? [ASSUMPTION: `cpf_hash` incluído como boa prática de lab] | PM | Antes de CUST-02 | FR-04 |
| OQ-4 | Atualização (`PATCH /customers/{id}`) é necessária no MVP? [ASSUMPTION: fora do escopo — dados sintéticos são imutáveis no lab] | PM | Antes de qualquer story de edição | — |

> **Epic Product Catalog:** Confirmar formato de `product_id` antes de OQ-1 ser fechada (OQ-1 bloqueia CUST-02).
