---
title: 'APP-03 — Worker: processar proposta'
type: feature
ticket: 3
created: '2026-12-09'
status: built
baseline_revision: 'abbfba9'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
---

## Intent

**Problem:** `process_message` do worker só registrava a mensagem, e o Outbox Publisher (APP-02) ainda não estava ligado ao processo.

**Approach:** Processador idempotente que usa o status da proposta como máquina de estados, decide com o engine de eligibility (RFC-004) e liga o publisher ao `main()` do worker, agora que existe consumidor real.

## Code Map

- `src/finoffer/modules/application_workflow/processor.py` — `process_proposal_message`, `ProcessOutcome`, `MalformedMessageError`
- `src/finoffer/worker.py` — `process_message` real; `main()` roda `poll_sqs` e `run_outbox_publisher` juntos
- `tests/modules/application_workflow/test_worker.py` — 15 testes
- `tests/integration/test_worker_pg.py` — dois workers concorrentes em Postgres real

## Implementation Notes

- **Claim (txn 1):** `PENDING | PROCESSING -> PROCESSING`, `UPDATE ... RETURNING` condicional, com commit. Por isso `PROCESSING` fica visível no `GET`.
- **Decisão (txn 2):** `PROCESSING -> APPROVED | REJECTED`, também condicional. Garante uma única transição final mesmo com dois workers.
- Redelivery após queda entre as duas transações encontra `PROCESSING` e retoma. Redelivery após o estado final não encontra linha e é descartada sem erro.
- O `tenant_id` vem da mensagem e filtra todas as consultas. Cliente e produto vêm da linha da proposta, não do payload da mensagem.
- Cliente ou produto ausente resulta em `REJECTED`.
- Mensagem malformada levanta `MalformedMessageError`: fica na fila para o SQS redirecionar à DLQ. Tipo de evento desconhecido é ignorado e descartado.
- Não emite `proposal_status_changed` no Outbox: não está nos requisitos da story, e publicá-lo na mesma fila faria o worker consumir o próprio evento. Fica para o trabalho de analytics.
- Auditoria das transições é do R8 (RFC-004). Hoje só há log estruturado.
