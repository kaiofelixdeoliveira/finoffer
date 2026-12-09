---
title: 'AUD-01 — Modelo e serviço de auditoria'
type: feature
ticket: 1
created: '2026-12-09'
status: built
baseline_revision: '488d7fa'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
---

## Intent

**Problem:** O módulo `audit` era um stub, sem modelo nem contrato de escrita.

**Approach:** `AuditEvent` (tabela `audit_events`, `TenantBase`) e um serviço append-only que usa a sessão do chamador e não faz commit, conforme o RFC-005 (aceito).

## Code Map

- `src/finoffer/modules/audit/models.py` — `AuditEvent`, `ActorType`
- `src/finoffer/modules/audit/service.py` — `record_audit_event`, `list_audit_events`
- `alembic/versions/20261209_2122_create_audit_events_table.py` — gerada com autogenerate
- `alembic/env.py` — importa o modelo de auditoria
- `tests/modules/audit/test_audit_service.py` — 8 testes

## Implementation Notes

- O serviço nunca faz commit, então o evento vive e morre com a transação do fato auditado. Uma falha de gravação falha a transação (RFC-005, decisão 1).
- Append-only por construção: não existe função de atualização nem de exclusão, e um teste garante a superfície pública do módulo.
- `list_audit_events` é interna e filtra por tenant. Não há router de auditoria (AGENTS.md), e um teste garante que nenhuma rota com "audit" é montada.
- `actor_id` fica nulo e reservado para o JWT do ADR-010.
- `details` não pode conter dados pessoais. O serviço não valida isso; os testes de AUD-02 e AUD-05 cobrem os eventos reais.
- Migration validada em Postgres real: upgrade, downgrade, upgrade e `alembic check` sem diferenças. UUIDs como `String(36)`, como nas migrations existentes.
