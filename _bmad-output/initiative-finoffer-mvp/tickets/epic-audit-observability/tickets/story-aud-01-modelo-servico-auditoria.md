---
id: 1
type: story
title: "Modelo e serviço de auditoria"
parent: epic-audit-observability
covers: ["R8"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/epic-audit-observability.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/prd-epic-audit-observability/prd-epic-audit-observability.md
  - docs/rfc/RFC-005-eventos-de-auditoria.md
after: []
hitl: false
risk: medium
refined: true
unknown: ""
---

# AUD-01 — Modelo e serviço de auditoria

## Description

Modelo `AuditEvent` (tabela `audit_events`, `TenantBase`), migration gerada com Alembic e `record_audit_event`, que usa a sessão do chamador e não faz commit. O serviço não expõe atualização nem exclusão e tem uma função interna de leitura filtrada por tenant.

## Verify

O evento é gravado com tenant, ator, ação, recurso e `correlation_id`; um rollback do chamador não deixa evento; não existe atualização nem exclusão; a leitura filtra por tenant; nenhuma rota de auditoria é montada; a migration é validada num Postgres real; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Gravar** (FR-12): sessão e tenant, `record_audit_event`, então uma linha com ator, ação, recurso, `correlation_id` e `occurred_at`.
2. **Mesma transação**: rollback do chamador, então nenhum evento persiste.
3. **Append-only**: o módulo não tem função de atualização nem de exclusão.
4. **Leitura por tenant**: eventos de dois tenants, então cada tenant lê só os seus.
5. **Sem router**: `main.py` não monta nenhuma rota de auditoria.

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
