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

Métricas OpenTelemetry: propostas solicitadas e processadas por resultado, latência de processamento, eventos de Outbox publicados e pendentes, e ofertas servidas. Sem PII nos rótulos; `tenant_id` como atributo conforme o RFC-003.

## Verify

Os contadores, o histograma e o gauge refletem as operações (reader em memória); sem PII nos rótulos; com `otel_enabled=false` registrar métrica é no-op; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Contadores** (FR-18): propostas solicitadas e processadas, então os contadores refletem os resultados.
2. **Latência**: processamento de uma proposta, então o histograma recebe um valor.
3. **Outbox**: eventos publicados e pendentes, então o contador e o gauge refletem o estado.
4. **Ofertas servidas**: `GET /v1/offers`, então o contador aumenta.
5. **Sem PII**: nenhum rótulo com dado pessoal.
6. **Flag desligada**: registrar métrica é no-op.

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
