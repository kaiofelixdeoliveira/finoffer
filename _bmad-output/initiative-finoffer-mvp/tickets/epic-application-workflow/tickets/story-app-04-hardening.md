---
id: 4
type: story
title: "Hardening: tenant isolation, fluxo completo e transições"
parent: epic-application-workflow
covers: ["R6"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/epic-application-workflow.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/prd-epic-application-workflow/prd-epic-application-workflow.md
  - docs/rfc/RFC-004-contrato-application-workflow.md
after: [3]
hitl: false
risk: medium
refined: true
unknown: ""
---

# APP-04 — Hardening: tenant isolation, fluxo completo e transições

## Description

Testes que fecham as invariantes de R6 ponta a ponta. Nenhuma mudança de produção esperada, salvo correção de defeito encontrado pelos testes.

## Verify

Testes cobrem tenant isolation em API, publisher e worker, o fluxo completo e as transições inválidas; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Tenant isolation** em API, publisher e worker.
2. **Fluxo completo**: do `PENDING` ao estado final, com mock de SQS.
3. **Transições inválidas** rejeitadas e registradas.
4. **`tenant_id` do body ignorado** em `POST /v1/applications`.
5. **Sem efeito sobre recomendação**: criar propostas não altera `GET /v1/offers`.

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
