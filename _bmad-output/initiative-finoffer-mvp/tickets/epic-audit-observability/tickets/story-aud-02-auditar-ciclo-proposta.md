---
id: 2
type: story
title: "Auditar o ciclo de vida da proposta"
parent: epic-audit-observability
covers: ["R8"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/epic-audit-observability.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/prd-epic-audit-observability/prd-epic-audit-observability.md
  - docs/rfc/RFC-005-eventos-de-auditoria.md
after: [1]
hitl: false
risk: high
refined: true
unknown: ""
---

# AUD-02 — Auditar o ciclo de vida da proposta

## Description

Grava `application.created` na mesma transação de `POST /v1/applications` e `application.processing`, `application.approved` e `application.rejected` nas transições do worker, na mesma transação de cada uma. Altera `service.py` e `processor.py` do Application Workflow.

## Verify

Cada transição grava seu evento, com `correlation_id` da mensagem; duplicata e estado final não geram evento; falha ao gravar a auditoria desfaz a transição; `details` só tem identificadores e status; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Criação**: `POST /v1/applications`, então `application.created` na mesma transação.
2. **Worker**: proposta processada, então `application.processing` e depois `application.approved` ou `application.rejected`.
3. **Duplicata**: a mesma mensagem duas vezes, então nenhum evento de transição extra.
4. **Atomicidade**: falha ao gravar a auditoria, então a transição não persiste.
5. **Sem PII**: `details` só com identificadores e status.
6. **Tenant**: o evento carrega o `tenant_id` da proposta.

## Constraints

- Bloqueada até o RFC-005 estar **Aceito**.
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
