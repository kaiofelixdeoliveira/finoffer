---
title: 'APP-01 — Solicitar proposta e consultar status'
type: feature
ticket: 1
created: '2026-12-09'
status: built
baseline_revision: '4e75e80'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
---

## Intent

**Problem:** O módulo Application Workflow era um stub. Não havia modelo, transação com Outbox nem endpoints.

**Approach:** Modelos `Application` e `OutboxEvent` (infraestrutura compartilhada em `shared/outbox.py`), migration gerada com Alembic, service que valida cliente e produto no tenant e grava os dois registros na mesma transação, e os endpoints `POST /v1/applications` e `GET /v1/applications/{id}`, conforme o RFC-004 (aceito).

## Code Map

- `src/finoffer/shared/outbox.py` — `OutboxEvent`, `OutboxStatus`
- `src/finoffer/modules/application_workflow/{models,schemas,service,router}.py`
- `alembic/versions/20261209_0220_create_applications_and_outbox_events.py` — gerada com autogenerate
- `alembic/env.py` — passa a importar todos os modelos; comparador trata `VARCHAR(36)` como equivalente a `Uuid`
- `tests/modules/application_workflow/test_application.py` — 10 testes

## Implementation Notes

- `alembic/env.py` não importava nenhum modelo, então o autogenerate geraria `DROP TABLE` para todas as tabelas. Corrigido neste PR.
- Os UUIDs da migration usam `String(36)`, como as migrations existentes, em vez do `Uuid(native_uuid=False)` que o autogenerate emite (seria `CHAR(32)`).
- O payload do evento `proposal_submitted` omite `offer_id` do RFC-003, porque o contrato não tem esse campo.
- Validado em Postgres real: upgrade, downgrade, upgrade e `alembic check` sem diferenças; 13 testes de integração passam.
