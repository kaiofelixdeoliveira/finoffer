---
title: 'APP-02 — Outbox Publisher'
type: feature
ticket: 2
created: '2026-12-09'
status: built
baseline_revision: 'bee95cb'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
---

## Intent

**Problem:** O evento de Outbox gravado pelo APP-01 não chegava ao SQS.

**Approach:** Publisher genérico em `shared/outbox_publisher.py` que lê eventos `PENDING` em lotes, publica no SQS e marca `PUBLISHED`. Roda como loop dentro do processo do worker (RFC-004).

## Code Map

- `src/finoffer/shared/outbox_publisher.py` — `publish_pending`, `run_outbox_publisher`, `build_message_body`
- `src/finoffer/worker.py` — roda o publisher junto com `poll_sqs`; chamadas do boto3 vão para `asyncio.to_thread`
- `tests/shared/test_outbox_publisher.py` — 8 testes com SQS falso
- `tests/integration/test_outbox_publisher_pg.py` — concorrência em Postgres real

## Implementation Notes

- Entrega at-least-once: uma queda entre o envio e o commit reenvia o evento, e o worker deduplica por `correlation_id` (APP-03).
- Corpo da mensagem SQS: `correlation_id` (id da linha de Outbox), `tenant_id`, `aggregate`, `event_type`, `payload`. O APP-03 consome esse formato.
- `FOR UPDATE SKIP LOCKED` evita que dois publishers enviem o mesmo evento. O teste de integração falha sem ele (10 envios em vez de 5).
- O `poll_sqs` chamava o boto3 de forma bloqueante, com long poll de 20 s, o que travaria o publisher no mesmo loop de eventos.
- Falha de envio deixa o evento `PENDING` e não interrompe o resto do lote.
