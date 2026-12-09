---
id: 2
type: story
title: "Outbox Publisher"
parent: epic-application-workflow
covers: ["R6"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/epic-application-workflow.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/prd-epic-application-workflow/prd-epic-application-workflow.md
  - docs/rfc/RFC-004-contrato-application-workflow.md
after: [1]
hitl: false
risk: high
refined: true
unknown: ""
---

# APP-02 — Outbox Publisher

## Description

Publisher que lê eventos `PENDING` do Outbox em lotes, publica no SQS e marca como `PUBLISHED`. Roda como loop no processo do worker, conforme proposta do RFC-004.

## Verify

Evento pendente é publicado e marcado `PUBLISHED`; falha do SQS deixa o evento `PENDING`; o lote respeita `outbox_batch_size`; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Publicar** (FR-10): evento `PENDING`, publisher roda, então mensagem enviada (mock) e evento `PUBLISHED`.
2. **Falha**: SQS recusa, então evento continua `PENDING`.
3. **Lote**: mais eventos que `outbox_batch_size`, então só o tamanho do lote por rodada.
4. **Sem fila configurada**: `sqs_proposal_queue_url` vazio, então o publisher não faz nada e não falha.

## Constraints

- Bloqueada até o RFC-004 estar **Aceito**.
- `tenant_id` apenas de `get_tenant_id()`, nunca do body.
- Modelos estendem `TenantBase`; migrations geradas com Alembic (URL sync), sem edição manual.
- Sem AWS real e sem `terraform apply`; testes usam mock ou endpoint local.
- Sem LLM.

## References

- epic — `epic-application-workflow.md`
- prd — `prd-epic-application-workflow/prd-epic-application-workflow.md`
- RFC-004 — `docs/rfc/RFC-004-contrato-application-workflow.md`
- ADR-007 — `docs/adr/ADR-007-outbox-pattern.md`
