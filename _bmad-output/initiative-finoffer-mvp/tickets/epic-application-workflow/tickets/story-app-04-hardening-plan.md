---
title: 'APP-04 — Hardening: tenant isolation, fluxo completo e transições'
type: feature
ticket: 4
created: '2026-12-09'
status: built
baseline_revision: '9d98c66'
route: oneshot
route_source: auto
risk: medium
review: quick
review_source: pinned
---

## Intent

**Problem:** APP-01 a APP-03 testam cada peça isolada. Faltava provar as invariantes do fluxo inteiro, da API ao worker.

**Approach:** Testes de hardening em `test_application_hardening.py`. Sem mudança em código de produção.

## Code Map

- `tests/modules/application_workflow/test_application_hardening.py` — 9 testes

## Implementation Notes

- O pipeline de teste liga API, `publish_pending` (SQS falso) e `process_message` com o corpo real da mensagem publicada.
- Cobre: fluxo completo até `APPROVED` e `REJECTED`; evento publicado não é reenviado; isolamento de tenant em API, publisher e worker; cada mensagem carrega seu tenant; transição a partir de estado final rejeitada e registrada em log; redelivery não reaprova proposta rejeitada; `tenant_id` do body ignorado; criar propostas não altera `GET /v1/offers`.
- Verificação inversa: quebrando a máquina de estados do processador, os dois testes de transição falham.
