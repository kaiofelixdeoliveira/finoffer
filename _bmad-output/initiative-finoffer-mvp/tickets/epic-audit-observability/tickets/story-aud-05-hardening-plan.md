---
title: 'AUD-05 — Hardening: tenant isolation, trilha completa e ausência de PII'
type: feature
ticket: 5
created: '2026-12-09'
status: built
baseline_revision: '61972b3'
route: oneshot
route_source: auto
risk: medium
review: quick
review_source: pinned
---

## Intent

**Problem:** AUD-01 a AUD-04 testam cada peça isoladamente. Faltava provar as invariantes do épico no fluxo inteiro, da API ao worker, com e sem telemetria.

**Approach:** Testes de hardening em `test_audit_hardening.py` e um teste de integração em Postgres real. Sem mudança em código de produção.

## Code Map

- `tests/modules/audit/test_audit_hardening.py` — 9 testes
- `tests/integration/test_audit_pg.py` — isolamento da auditoria em Postgres real

## Implementation Notes

- O pipeline de teste liga a API, `publish_pending` (SQS falso) e `process_message` com o corpo real da mensagem publicada.
- **Isolamento:** dois tenants fazem o fluxo completo; cada um lê só a própria trilha, e perguntar pelo id exato da proposta do outro devolve vazio.
- **Trilha completa:** `created`, `processing` e `approved` nessa ordem, atores `api` e `worker`, mesmo `correlation_id` da mensagem, `occurred_at` não decrescente.
- **Sem dado pessoal:** com a telemetria ligada (exporters em memória) na app real, o fluxo completo roda com um cliente de valores distintivos (nome, hash de CPF, renda). O teste varre auditoria, atributos e eventos de span, rótulos de métrica, logs e o corpo da mensagem SQS, e confere que a varredura não é vazia.
- **Sem router de auditoria:** `/v1/audit`, `/v1/audit/events`, `/v1/audit/{id}` e `/audit` devolvem 404, e nenhuma rota de auditoria está montada nem documentada no OpenAPI.
- **Flag desligada:** o fluxo inteiro funciona sem instrumentação e sem collector; criar um exporter OTLP falharia o teste.
- Verificação inversa: com um dado pessoal vazando na auditoria, sem o filtro de tenant na leitura e com uma rota `/v1/audit` montada, quatro testes diferentes falham.
