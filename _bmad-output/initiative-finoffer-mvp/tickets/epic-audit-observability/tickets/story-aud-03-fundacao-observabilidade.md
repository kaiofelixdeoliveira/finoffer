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

Inicialização do OpenTelemetry atrás de `otel_enabled`: auto-instrumentação de FastAPI e SQLAlchemy, exportação OTLP, processador do `structlog` que adiciona `trace_id`, `tenant_id` e `request_id`, e spans manuais por mensagem do worker e por rodada do publisher.

## Verify

Com `otel_enabled=false`, nada é instrumentado e o app inicia; com `true`, FastAPI e SQLAlchemy geram spans (exporter em memória); os logs trazem `trace_id`, `tenant_id` e `request_id`, e falhas do worker e do publisher são registradas dentro da span, com contexto; collector indisponível não impede o startup; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Flag desligada** (FR-18): `otel_enabled=false`, então nada é instrumentado e o app inicia.
2. **Flag ligada**: `otel_enabled=true`, então FastAPI e SQLAlchemy geram spans.
3. **Logs correlacionados**: um log da API carrega `trace_id`, `tenant_id` e `request_id`.
4. **`request_id` gerado no servidor**: o cabeçalho `X-Request-Id` do cliente (texto livre ou UUID) é ignorado e não aparece em logs nem em spans.
5. **Spans manuais**: um span por mensagem do worker e um por rodada do publisher, com `batch_size` e `published_count`.
6. **Falhas com contexto**: uma mensagem do worker ou uma rodada do publisher que falha é registrada dentro da span, com `trace_id` e `span_id`, e a span fica marcada como erro.
7. **Resiliência**: collector indisponível não impede o startup nem derruba requisições.

> Fora desta story, até o ADR-012 ser aceito: propagar o `request_id` ao worker pelo payload do Outbox, aceitar o `X-Request-Id` do cliente e devolvê-lo na resposta.

## Constraints

- Segue o RFC-003 (aceito); não depende do RFC-005.
- A propagação do `request_id` ao worker depende do ADR-012 (Proposto) e não faz parte desta story.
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
