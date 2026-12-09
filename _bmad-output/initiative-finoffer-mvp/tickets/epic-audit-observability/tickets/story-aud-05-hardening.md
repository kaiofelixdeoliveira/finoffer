---
id: 5
type: story
title: "Hardening: tenant isolation, trilha completa e ausência de PII"
parent: epic-audit-observability
covers: ["R8"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/epic-audit-observability.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/prd-epic-audit-observability/prd-epic-audit-observability.md
  - docs/rfc/RFC-005-eventos-de-auditoria.md
after: [2, 4]
hitl: false
risk: medium
refined: true
unknown: ""
---

# AUD-05 — Hardening: tenant isolation, trilha completa e ausência de PII

## Description

Testes que fecham as invariantes do épico. Nenhuma mudança de produção esperada, salvo correção de defeito encontrado pelos testes.

## Verify

Testes cobrem isolamento de tenant, trilha completa, ausência de PII, router ausente e flag desligada; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Tenant isolation** na trilha de auditoria.
2. **Trilha completa**: proposta aprovada, então `created`, `processing` e `approved` nessa ordem.
3. **Sem PII** em `details`, atributos de span e rótulos de métrica.
4. **Router ausente**: `main.py` não monta `/v1/audit`.
5. **Flag desligada**: a suíte passa sem instrumentação e sem collector.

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
