---
id: 4
type: story
title: "Métricas operacionais e de negócio"
parent: epic-audit-observability
covers: ["R8"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/epic-audit-observability.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/prd-epic-audit-observability/prd-epic-audit-observability.md
  - docs/rfc/RFC-003-observabilidade-e-analytics-produto.md
after: [3]
hitl: false
risk: medium
refined: true
unknown: ""
---

# AUD-04 — Métricas operacionais e de negócio

## Description

Métricas OpenTelemetry. Operacionais (RFC-003 §7.2): taxa, erros e latência HTTP, conexões do pool do banco, mensagens do worker processadas e com falha, e Outbox publicado, pendente e atraso. De negócio: propostas solicitadas e processadas por resultado, latência de processamento, requisições de recomendação e ofertas servidas. Sem PII nos rótulos; `tenant_id` como atributo conforme o RFC-003.

## Verify

As métricas HTTP, do worker, do Outbox, do pool e de negócio refletem as operações (reader em memória); sem PII nos rótulos; com `otel_enabled=false` registrar métrica é no-op; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **HTTP** (FR-18): requisições com sucesso, 4xx e 5xx, então taxa, erros e latência são registrados.
2. **Worker**: mensagens processadas e uma com falha, então os contadores de processadas e de falha refletem os valores.
3. **Contadores de negócio**: propostas solicitadas e processadas por resultado, então os contadores refletem os resultados.
4. **Latência**: processamento de uma proposta, então o histograma recebe um valor.
5. **Outbox**: eventos publicados, pendentes e idade do mais antigo, então o contador e os gauges refletem o estado.
6. **Pool do banco**: engine com pool e uma conexão em uso, então a métrica de conexões por estado (instrumentação do SQLAlchemy) mostra uma conexão `used`.
7. **Ofertas servidas**: `GET /v1/offers` com 3 ofertas e outro com 0, então `ofertas servidas` soma 3 e as requisições de recomendação somam 2.
8. **Sem PII**: nenhum rótulo com dado pessoal.
9. **Flag desligada**: registrar métrica é no-op.

## Constraints

- Segue o RFC-003 (aceito); não depende do RFC-005.
- `tenant_id` apenas de `get_tenant_id()`, nunca do body.
- Sem router no módulo `audit` (AGENTS.md).
- Sem PII em eventos de auditoria, spans, rótulos de métrica e logs.
- Sem AWS real e sem `terraform apply`; testes usam exporters em memória.
- Sem LLM.
- Migrations (quando houver) geradas com Alembic e validadas num Postgres real.

## References

- epic — `epic-audit-observability.md`
- prd — `prd-epic-audit-observability/prd-epic-audit-observability.md`
- RFC-005 — `docs/rfc/RFC-005-eventos-de-auditoria.md`
- RFC-003 — `docs/rfc/RFC-003-observabilidade-e-analytics-produto.md`
