---
title: 'AUD-04 — Métricas operacionais e de negócio'
type: feature
ticket: 4
created: '2026-12-09'
status: built
baseline_revision: 'ca9452f'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
---

## Intent

**Problem:** A API e o worker não exportavam nenhuma métrica, nem operacional nem de negócio (FR-18, RFC-003 §7.2).

**Approach:** Instrumentos OpenTelemetry em `shared/metrics.py`, um `MeterProvider` criado por `setup_telemetry` só com `otel_enabled`, e gravação nos pontos de chamada. HTTP e pool do banco vêm das instrumentações, sem redefini-los.

## Code Map

- `src/finoffer/shared/metrics.py` — `AppMetrics`, `tenant_attributes`, `app_metrics`
- `src/finoffer/shared/telemetry.py` — `MeterProvider`, leitor OTLP periódico, `Telemetry` (providers de trace e de métricas com `shutdown()`)
- `src/finoffer/shared/outbox_publisher.py` — `outbox_lag`, contador de publicados e gauges
- `src/finoffer/worker.py` — contadores de mensagens e de propostas, histograma de duração
- `src/finoffer/modules/application_workflow/service.py` — propostas solicitadas
- `src/finoffer/modules/recommendation/service.py` — requisições e ofertas servidas
- `tests/shared/test_metrics.py` — 13 testes

## Implementation Notes

- **HTTP** (taxa, erros 4xx/5xx, latência): `http.server.duration` da instrumentação do FastAPI, com `meter_provider`. **Pool do banco:** `db.client.connection.count` por estado (`idle`/`used`) da instrumentação do SQLAlchemy 0.67b1, que é a fonte indicada no RFC-003 §7.2. Nenhum gauge próprio.
- **Métricas próprias:** `finoffer.proposals.requested`, `.proposals.processed`, `.proposals.processing.duration`, `.recommendations.requests`, `.offers.served`, `.worker.messages.processed`, `.worker.messages.failed`, `.outbox.events.published`, `.outbox.events.pending` e `.outbox.oldest_pending.age`.
- **`offers.served` soma as ofertas devolvidas**, então uma resposta vazia soma zero; as requisições são contadas à parte.
- **`messages.processed` conta toda mensagem tratada sem erro**, por `outcome` (inclui `DUPLICATE`, `NOT_FOUND` e `IGNORED`). **`proposals.processed` conta só `APPROVED` e `REJECTED`**, então uma duplicata não vira proposta nova.
- **Gauges do Outbox:** o callback do OpenTelemetry é síncrono e não pode consultar o banco. O publisher já consulta o banco a cada rodada, então calcula pendentes e idade do mais antigo ali e guarda o último valor, que o gauge reporta (RFC-003: "consulta periódica via Worker").
- **Rótulos:** só `outcome` e `tenant_id`. Nenhum dado pessoal, e um teste varre todos os rótulos.
- **Flag desligada:** `app_metrics` continua sendo o medidor no-op padrão do OpenTelemetry, então gravar é seguro e não faz nada.
- **`proposals.requested` é contada antes do commit da requisição.** Se o commit falhar depois, a contagem pode exceder as propostas persistidas. Aceito para o MVP, e o mesmo vale para as métricas de recomendação, que são só leitura.
- O leitor OTLP de métricas exporta a cada 60 s (padrão do SDK).
- Verificação inversa: contando requisições em vez de ofertas, sem contar falhas, sem atualizar o lag do Outbox, e contando duplicata como proposta, quatro testes diferentes falham.
