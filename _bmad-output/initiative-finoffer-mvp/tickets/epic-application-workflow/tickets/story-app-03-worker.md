---
id: 3
type: story
title: "Worker: processar proposta"
parent: epic-application-workflow
covers: ["R6"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/epic-application-workflow.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/prd-epic-application-workflow/prd-epic-application-workflow.md
  - docs/rfc/RFC-004-contrato-application-workflow.md
after: [1, 2]
hitl: false
risk: high
refined: true
unknown: ""
---

# APP-03 — Worker: processar proposta

## Description

Implementa `process_message` em `worker.py`: idempotência por `correlation_id`, transição `PENDING → PROCESSING`, reavaliação de elegibilidade com o engine e transição para `APPROVED` ou `REJECTED`.

## Verify

Elegível vira `APPROVED`, não elegível vira `REJECTED`; mensagem duplicada é descartada sem erro; estado final não é alterado; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Aprovar** (FR-10): proposta elegível, então `APPROVED`.
2. **Rejeitar**: proposta não elegível, então `REJECTED`.
3. **Idempotência**: mesma mensagem duas vezes, então um resultado e nenhum erro.
4. **Estado final**: proposta já `APPROVED`, então mensagem descartada sem alterar o estado.
5. **Tenant**: o worker só lê e grava dados do `tenant_id` da mensagem.
6. **Falha**: erro de processamento deixa a mensagem na fila para retry e DLQ.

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
