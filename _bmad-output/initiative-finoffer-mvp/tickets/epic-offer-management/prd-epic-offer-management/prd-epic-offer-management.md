---
type: prd-epic
status: draft
id: epic-offer-management
title: "PRD — Epic Offer Management"
parent: epic-offer-management
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-offer-management/epic-offer-management.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-recommendation/prd-epic-recommendation/prd-epic-recommendation.md
  - docs/rfc/RFC-003-observabilidade-e-analytics-produto.md
  - src/finoffer/modules/offer_management/
  - src/finoffer/dependencies.py
  - src/finoffer/shared/base.py
created: 2026-12-07
---

# PRD — Epic Offer Management

## Visão geral

O módulo Offer Management registra duas interações do cliente com ofertas: **impressão** (a oferta foi exibida) e **clique** (o cliente selecionou a oferta). Esses registros são a base das métricas de engajamento do RFC-003 (CTR por produto, taxa de visualização por recomendação).

**Por que agora:** o épico de Recommendation (R4) está completo e entrega os `product_id` e a ordem de exibição que este módulo precisa registrar. O RFC-003, que define o formato dos eventos, foi aceito em 2026-12-07.

---

## Contexto técnico

### Dependências já implementadas

**Produto** (`src/finoffer/modules/product_catalog/models.py`): entidade `Product` estendendo `TenantBase`, com `id` UUID.

**Cliente** (`src/finoffer/modules/customer/models.py`): entidade `Customer` estendendo `TenantBase`, com `id` UUID.

**Tenant** (`src/finoffer/dependencies.py`): `TenantId` derivado de `get_tenant_id()`.

**Base** (`src/finoffer/shared/base.py`): `TenantBase` fornece `id`, `tenant_id` e timestamps.

### Scaffolding existente

- `src/finoffer/modules/offer_management/router.py`: stubs `POST /impressions` e `POST /clicks`, montados em `/v1/interactions`.
- `models.py`, `service.py`, `schemas.py`: vazios (`# to be implemented`).

### Formato de evento (RFC-003)

Os eventos seguem o envelope `data` do RFC-003:

```json
{
  "offer_id": "uuid",
  "product_id": "uuid",
  "recommendation_id": "uuid",
  "position": 1,
  "channel": "api"
}
```

---

## Requisitos funcionais

### FR-01 — Registrar impressão de oferta (FR-07)

**Endpoint:** `POST /v1/interactions/impressions`

**Input (body):**
- `customer_id` (UUID, obrigatório)
- `product_id` (UUID, obrigatório)
- `recommendation_id` (UUID, opcional)
- `position` (inteiro ≥ 1, obrigatório)
- `channel` (string, opcional, padrão `"api"`)

**Output (202 Accepted):** `{ "id": "uuid", "event_type": "offer_viewed" }`

**Regras:**
- `tenant_id` vem exclusivamente de `get_tenant_id()`. Qualquer `tenant_id` no body é ignorado.
- `customer_id` ou `product_id` inexistente no tenant → 404.
- `position` < 1 ou UUID malformado → 422.

### FR-02 — Registrar clique em oferta (FR-08)

**Endpoint:** `POST /v1/interactions/clicks`

**Input e output:** iguais a FR-01, com `event_type: "offer_clicked"`.

**Regras:** mesmas de FR-01.

### FR-03 — Persistência do evento

- Tabela `offer_events`, modelo estendendo `TenantBase`.
- Colunas: `customer_id`, `product_id`, `recommendation_id` (nullable), `event_type` (`offer_viewed` | `offer_clicked`), `position`, `channel`.
- Índice composto em `(tenant_id, product_id, event_type)` para as consultas de CTR previstas no RFC-003.
- Migration nova em `alembic/versions/`, gerada com Alembic (não editada à mão).

---

## Requisitos não-funcionais

| ID | Requisito |
|----|-----------|
| NFR-01 | Isolamento: todo evento e toda verificação de referência filtram por `tenant_id` |
| NFR-02 | Sem efeito colateral sobre elegibilidade ou recomendação |
| NFR-03 | Mypy strict: zero erros em `src/finoffer/modules/offer_management/` |

---

## Critérios de aceitação (Given/When/Then)

### OFF-01 — Eventos de impressão e clique

1. **Impressão registrada**
   - Given cliente e produto do tenant
   - When `POST /v1/interactions/impressions` com `position=1`
   - Then 202, evento `offer_viewed` gravado com `tenant_id` do cabeçalho

2. **Clique registrado**
   - Given cliente e produto do tenant
   - When `POST /v1/interactions/clicks`
   - Then 202, evento `offer_clicked` gravado

3. **Tenant isolation na referência**
   - Given produto de outro tenant
   - When `POST /v1/interactions/impressions` com esse `product_id`
   - Then 404, nenhum evento gravado

4. **Validação**
   - Given `position=0` ou `product_id` malformado
   - Then 422

### OFF-02 — Hardening

5. **`tenant_id` do body ignorado**
   - Given body com `tenant_id` de outro tenant
   - When registrar impressão
   - Then evento gravado com o tenant do cabeçalho

6. **Sem efeito sobre recomendação**
   - Given eventos registrados
   - When `GET /v1/offers` é chamado para o mesmo cliente
   - Then resposta idêntica à anterior ao registro

---

## Boundaries

- Sem exportação para S3 ou SQS neste épico. A exportação de eventos para analytics é uma story posterior.
- Sem endpoint de leitura de eventos.
- Sem cálculo de CTR.
- `recommendation_id` não é validado contra tabela, porque recomendações não são persistidas (R4 é stateless).

## Questões em aberto

- **Exportação para analytics:** quando o pipeline de S3/SQS do RFC-003 for implementado, os eventos desta tabela passarão a ser exportados. Não bloqueia R5.
- **Deduplicação de cliques:** o MVP aceita cliques repetidos e registra cada um. Definir deduplicação fica para depois.
