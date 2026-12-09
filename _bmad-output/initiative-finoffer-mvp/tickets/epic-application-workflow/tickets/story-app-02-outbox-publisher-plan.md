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

**Approach:** Publisher genérico em `shared/outbox_publisher.py` que lê eventos `PENDING` em lotes, publica no SQS e marca `PUBLISHED`. O loop roda dentro do processo do worker (RFC-004), mas é ligado ao `main()` só no APP-03, junto com o consumidor.

## Code Map

- `src/finoffer/shared/outbox_publisher.py` — `publish_pending`, `run_outbox_publisher`, `build_message_body`
- `src/finoffer/worker.py` — chamadas do boto3 do `poll_sqs` vão para `asyncio.to_thread`. O publisher NÃO é iniciado aqui
- `src/finoffer/config.py` — `outbox_batch_size` e `outbox_poll_interval_seconds` exigem valor >= 1
- `tests/shared/test_outbox_publisher.py` — 8 testes com SQS falso
- `tests/integration/test_outbox_publisher_pg.py` — concorrência em Postgres real

## Implementation Notes

- Entrega at-least-once: uma queda entre o envio e o commit reenvia o evento, e o worker deduplica por `correlation_id` (APP-03).
- Corpo da mensagem SQS: `correlation_id` (id da linha de Outbox), `tenant_id`, `aggregate`, `event_type`, `payload`. O APP-03 consome esse formato.
- `FOR UPDATE SKIP LOCKED` evita que dois publishers enviem o mesmo evento. O teste de integração falha sem ele (10 envios em vez de 5).
- O `poll_sqs` chamava o boto3 de forma bloqueante, com long poll de 20 s, o que travaria o publisher no mesmo loop de eventos.
- Falha de envio deixa o evento `PENDING` e não interrompe o resto do lote.
- **O publisher não é ligado ao `main()` neste PR.** `process_message` ainda só registra a mensagem e o `poll_sqs` a apaga; com a fila configurada, cada proposta ficaria `PENDING` sem mensagem para reprocessar. A ligação acontece no APP-03, junto com o consumidor real.
- Batch size ou intervalo menor que 1 é rejeitado na configuração (falha no startup) e por `publish_pending`.
