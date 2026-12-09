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

**Problem:** O `setup_telemetry` existente nunca produzia spans: instrumentava depois de o app e o engine existirem, o worker não o chamava, e os logs não tinham contexto de requisição nem de trace.

**Approach:** Instrumentar o app e o engine existentes de forma explícita, logs estruturados com `trace_id`, `span_id` e `tenant_id`, e spans manuais no worker e no publisher. Tudo atrás de `otel_enabled`.

## Code Map

- `src/finoffer/shared/telemetry.py` — reescrito: `instrument_app(app)` e `instrument(engine=...)`, provider explícito, falha de setup engolida e registrada
- `src/finoffer/shared/request_context.py` — `RequestContextMiddleware` (isola o contexto de log entre requisições; não emite identificador)
- `src/finoffer/shared/structured_logging.py` — `configure_logging`, processador `add_trace_context`
- `src/finoffer/main.py`, `src/finoffer/dependencies.py` — middleware, instrumentação, `tenant_id` no contexto de log
- `src/finoffer/worker.py`, `src/finoffer/shared/outbox_publisher.py` — spans, contexto de log e falhas registradas dentro da span
- `pyproject.toml`, `uv.lock` — família OpenTelemetry atualizada
- `docs/adr/ADR-012-correlacao-de-requisicao.md` — decisão pendente (Proposto)
- `tests/shared/test_observability.py` — 18 testes

## Implementation Notes

- **Defeito do código anterior:** `FastAPIInstrumentor().instrument()` global só afeta apps criados depois, e o `lifespan` roda com o app já criado; o mesmo vale para o engine do SQLAlchemy. Reproduzido: app existente com a chamada antiga, zero spans; com `instrument_app(app)`, três.
- **Dependência:** com `sqlalchemy 2.1.9`, `opentelemetry-instrumentation-sqlalchemy 0.66b2` se recusava a instrumentar (suportava `< 2.1.0`). A 0.67b1 suporta `< 2.2.0`. A família OpenTelemetry é fixada em conjunto, então os 12 pacotes subiram juntos (`1.45.2 -> 1.46.1`, `0.66b2 -> 0.67b1`). Nenhum outro pacote mudou no lock e nenhuma biblioteca nova foi adicionada.
- **Nenhum identificador de requisição é emitido, por política.** O RFC-003 §7.1 chama de `correlation_id` o id gerado na entrada HTTP, e o ADR-007 e o RFC-004 já usam `correlation_id` como chave de idempotência do Outbox. Dois documentos aceitos em conflito só se resolvem com uma decisão registrada, e o AGENTS.md exige ADR ou RFC aceito antes de implementar. Emitir um `request_id` próprio seria divergir do RFC-003, e emitir `correlation_id` aumentaria a ambiguidade. Uma versão anterior emitia `request_id` e o review apontou isso duas vezes.
- **Adiado até o ADR-012 ser aceito:** gerar o `request_id`, propagá-lo ao worker pelo payload do Outbox, aceitar o `X-Request-Id` do cliente e devolvê-lo na resposta. Testes afirmam a ausência desse comportamento, para ficar explícito.
- Como nenhum valor do cliente chega à telemetria, não há risco de dado pessoal pelo cabeçalho.
- **Identificadores da mensagem validados:** o worker só liga `tenant_id` e `correlation_id` a logs e spans se forem UUIDs; valores inválidos são omitidos.
- **Exceções formatadas:** `format_exc_info` entra na cadeia de processadores, então `logger.exception` sai com o traceback no JSON.
- O middleware é ASGI puro e limpa o contexto de log no início e no fim da requisição, para nada vazar para a próxima.
- A instrumentação do FastAPI é adicionada depois do middleware, para ser a camada externa e a span do servidor estar ativa durante toda a requisição.
- Falhas do worker e do publisher são registradas **dentro** da span, para o log carregar `trace_id`, `span_id` e o contexto da mensagem. O poller só registra que a mensagem fica na fila.
- `configure_logging()` passa a renderizar JSON na API e no worker.
- Com a flag desligada nada é instrumentado. Falha ao criar o exporter é logada e não impede o startup.
- Verificação inversa: sem o log de falha dentro do escopo do worker, sem o status de erro na span do publisher, com id cru no bind do worker, e sem `format_exc_info`, os testes correspondentes falham.
