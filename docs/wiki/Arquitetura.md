# Arquitetura

## Visão geral

FinOffer é um monólito modular — todos os módulos no mesmo processo Python, com fronteiras bem definidas por namespace e sem chamadas cruzadas diretas entre módulos.

```
┌─────────────────────────────────────────────────────┐
│                   FastAPI App                        │
│  /v1/customers  /v1/products  /v1/eligibility  ...  │
├──────────┬──────────┬────────────┬──────────────────┤
│ customer │ product_ │eligibility │recommendation    │
│  module  │ catalog  │  module    │   module         │
├──────────┴──────────┴────────────┴──────────────────┤
│              Shared: TenantBase, dependencies        │
├─────────────────────────────────────────────────────┤
│         PostgreSQL 16 (async via asyncpg)            │
│         Redis 7 (cache e rate limiting)              │
└─────────────────────────────────────────────────────┘
         │
         ▼ Outbox Pattern (ADR-007)
┌─────────────────┐    ┌────────────────────┐
│   SQS Worker    │    │  SQS Analytics     │
│ (proposals)     │    │ (eventos produto)  │
└─────────────────┘    └────────────────────┘
```

## Módulos de domínio

| Módulo | Path | Responsabilidade |
|--------|------|-----------------|
| `customer` | `src/finoffer/modules/customer/` | CRUD de clientes sintéticos com perfil financeiro |
| `product_catalog` | `src/finoffer/modules/product_catalog/` | Catálogo de produtos com regras de elegibilidade |
| `eligibility` | `src/finoffer/modules/eligibility/` | Avaliação determinística de elegibilidade |
| `recommendation` | `src/finoffer/modules/recommendation/` | Ranking de ofertas por perfil |
| `offer_management` | `src/finoffer/modules/offer_management/` | Gestão de ofertas geradas |
| `application_workflow` | `src/finoffer/modules/application_workflow/` | Fluxo de proposta (SQS worker) |
| `ai_assistant` | `src/finoffer/modules/ai_assistant/` | Assistente IA com interface LLMProvider |
| `audit` | `src/finoffer/modules/audit/` | Auditoria (sem router registrado) |

## Princípios arquiteturais

### Multi-tenancy (ADR-003)
- Schema compartilhado (shared schema) com `tenant_id` em toda tabela
- `tenant_id` sempre de `get_tenant_id()` em `dependencies.py` — nunca de request body
- Todo modelo de domínio estende `TenantBase` (`src/finoffer/shared/base.py`)

### Separação de responsabilidades
- **Eligibility:** determinístico, sem LLM, sem efeitos colaterais (ADR-009)
- **AI Assistant:** não decide elegibilidade, não aprova propostas, não faz cálculos financeiros
- **Audit:** sem router registrado — não adicionar sem task explícita

### Outbox Pattern (ADR-007)
Eventos assíncronos (proposals, analytics) são publicados via SQS com pattern outbox — garante at-least-once delivery sem perda em falhas de rede.

### LLM Provider (ADR-009)
Interface `LLMProvider` em `src/finoffer/modules/ai_assistant/providers/base.py`. Nenhum provider concreto implementado até a avaliação técnica ser concluída. Claude Haiku é o modelo de referência.

## Entry points

| Entry point | Path | Descrição |
|-------------|------|-----------|
| API | `src/finoffer/main.py` | Registra routers em `/v1/*` |
| Worker | `src/finoffer/worker.py` | Loop de polling SQS para propostas |
| Config | `src/finoffer/config.py` | Pydantic-settings, lê `.env` |
| DI | `src/finoffer/dependencies.py` | `get_tenant_id()`, sessão DB |

## Infra (AWS)

Detalhes em ADR-005. Resumo:
- ECS Fargate (API + Worker como tasks separadas)
- ECR (imagens Docker)
- RDS PostgreSQL 16
- ElastiCache Redis 7
- SQS para filas de proposals e analytics
- Secrets Manager para segredos em runtime
- GitHub Actions OIDC para CI/CD sem credenciais estáticas (ADR-006)

> Nenhuma infra AWS é criada ou modificada sem aprovação explícita do owner do projeto.
