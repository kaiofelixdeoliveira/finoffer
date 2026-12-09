---
id: 1
type: story
title: "Solicitar proposta e consultar status"
parent: epic-application-workflow
covers: ["R6"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/epic-application-workflow.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/prd-epic-application-workflow/prd-epic-application-workflow.md
  - docs/rfc/RFC-004-contrato-application-workflow.md
after: []
hitl: false
risk: high
refined: true
unknown: ""
---

# APP-01 — Solicitar proposta e consultar status

## Description

Modelos `Application` e `OutboxEvent`, migration, service, schemas e endpoints `POST /v1/applications` e `GET /v1/applications/{id}`. A proposta e o evento `proposal_submitted` são gravados na mesma transação.

## Verify

`POST` responde 202 com `PENDING` e deixa um evento de Outbox pendente; falha ao gravar o evento não deixa proposta; cross-tenant retorna 404; `GET` mostra o status; migrations validadas num Postgres real; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Solicitar** (FR-09): cliente e produto do tenant, `POST`, então `202`, `PENDING` e evento de Outbox pendente.
2. **Atomicidade**: falha ao gravar o evento, então nenhuma proposta gravada.
3. **Cross-tenant**: produto ou cliente de outro tenant, então `404` e nada gravado.
4. **Consultar** (FR-11): proposta do tenant, `GET`, então `200` com o status.
5. **Validação**: UUID malformado, então `422`.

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
