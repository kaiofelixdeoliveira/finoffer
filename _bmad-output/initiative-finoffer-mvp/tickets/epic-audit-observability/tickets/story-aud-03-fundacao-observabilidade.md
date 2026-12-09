---
id: 3
type: story
title: "Fundação de observabilidade (OpenTelemetry)"
parent: epic-audit-observability
covers: ["R8"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/epic-audit-observability.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/prd-epic-audit-observability/prd-epic-audit-observability.md
  - docs/rfc/RFC-003-observabilidade-e-analytics-produto.md
after: []
hitl: false
risk: medium
refined: true
unknown: ""
---

# AUD-03 — Fundação de observabilidade (OpenTelemetry)

## Description

Inicialização do OpenTelemetry atrás de `otel_enabled`: auto-instrumentação de FastAPI e SQLAlchemy, exportação OTLP, processador do `structlog` que adiciona `trace_id`, `tenant_id` e `correlation_id`, e spans manuais por mensagem do worker e por rodada do publisher.

## Verify

Com `otel_enabled=false`, nada é instrumentado e o app inicia; com `true`, FastAPI e SQLAlchemy geram spans (exporter em memória); os logs trazem `trace_id`, `tenant_id` e `correlation_id`; collector indisponível não impede o startup; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Flag desligada** (FR-18): `otel_enabled=false`, então nada é instrumentado e o app inicia.
2. **Flag ligada**: `otel_enabled=true`, então FastAPI e SQLAlchemy geram spans.
3. **Logs correlacionados**: um log carrega `trace_id`, `tenant_id` e `correlation_id`.
4. **Spans manuais**: um span por mensagem do worker e um por rodada do publisher, com `batch_size` e `published_count`.
5. **Resiliência**: collector indisponível não impede o startup nem derruba requisições.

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
