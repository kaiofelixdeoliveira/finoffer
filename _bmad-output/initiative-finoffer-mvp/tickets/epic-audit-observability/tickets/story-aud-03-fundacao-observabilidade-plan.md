---
title: 'AUD-03 — Fundação de observabilidade (OpenTelemetry)'
type: feature
ticket: 3
created: '2026-12-09'
status: built
baseline_revision: 'a383f92'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
---

## Intent

**Problem:** O `setup_telemetry` existente nunca produzia spans: instrumentava depois de o app e o engine existirem, o worker não o chamava, e não havia correlação de requisição nos logs.

**Approach:** Instrumentar o app e o engine existentes de forma explícita, adicionar `request_id` (RFC-003 §7.1, PRD R8), logs estruturados com `trace_id`, `tenant_id` e `request_id`, e spans manuais no worker e no publisher. Tudo atrás de `otel_enabled`.

## Code Map

- `src/finoffer/shared/telemetry.py` — reescrito: `instrument_app(app)` e `instrument(engine=...)`, provider explícito, falha de setup engolida e registrada
- `src/finoffer/shared/request_context.py` — `sanitize_request_id`, `RequestIdMiddleware`, `current_request_id`
- `src/finoffer/shared/structured_logging.py` — `configure_logging`, processador `add_trace_context`
- `src/finoffer/main.py`, `src/finoffer/dependencies.py` — middleware, instrumentação, `tenant_id` no contexto de log
- `src/finoffer/worker.py`, `src/finoffer/shared/outbox_publisher.py` — spans e contexto de log
- `src/finoffer/modules/application_workflow/service.py` — grava `request_id` no payload do Outbox
- `pyproject.toml`, `uv.lock` — família OpenTelemetry atualizada
- `tests/shared/test_observability.py` — 23 testes

## Implementation Notes

- **Defeito do código anterior:** `FastAPIInstrumentor().instrument()` global só afeta apps criados depois, e o `lifespan` roda com o app já criado; o mesmo vale para o engine do SQLAlchemy. Reproduzido: app existente, chamada antiga, zero spans; `instrument_app(app)`, três spans.
- **Dependência:** com `sqlalchemy 2.1.9` instalado, `opentelemetry-instrumentation-sqlalchemy 0.66b2` se recusava a instrumentar (suportava `< 2.1.0`). A 0.67b1 suporta `< 2.2.0`. A família OpenTelemetry é fixada em conjunto, então os 12 pacotes subiram juntos (`1.45.2 -> 1.46.1`, `0.66b2 -> 0.67b1`), e nenhum outro pacote mudou no lock.
- **`request_id`:** UUID canônico gerado na entrada ou aceito de `X-Request-Id` apenas se for UUID; qualquer outro valor é substituído. É devolvido no cabeçalho da resposta e gravado no payload do Outbox. O worker o descarta se não for um UUID canônico.
- `request_id` é distinto de `correlation_id` (chave de idempotência do Outbox), conforme o PRD.
- O middleware de `request_id` é ASGI puro e limpa `request_id` e `tenant_id` ao fim da requisição, para nada vazar para a próxima.
- A instrumentação do FastAPI é adicionada depois do middleware, para ser a camada externa e a span do servidor estar ativa quando o `request_id` é anexado.
- `configure_logging()` passa a renderizar JSON no API e no worker.
- Com a flag desligada nada é instrumentado. Falha ao criar o exporter é logada e não impede o startup.
