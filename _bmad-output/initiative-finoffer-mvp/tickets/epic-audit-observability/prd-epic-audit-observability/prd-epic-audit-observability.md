---
type: prd-epic
status: draft
id: epic-audit-observability
title: "PRD — Epic Audit & Observability"
parent: epic-audit-observability
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/epic-audit-observability.md
  - docs/PRD.md
  - docs/ARCHITECTURE.md
  - docs/rfc/RFC-005-eventos-de-auditoria.md
  - docs/rfc/RFC-003-observabilidade-e-analytics-produto.md
  - src/finoffer/modules/audit/
  - src/finoffer/config.py
created: 2026-12-09
---

# PRD — Epic Audit & Observability

## Visão geral

Este épico responde duas perguntas: **o que aconteceu com esta proposta, e quando?** (auditoria) e **o sistema está saudável e o negócio está andando?** (métricas). A primeira é uma trilha imutável e isolada por tenant. A segunda é telemetria OpenTelemetry da API e do worker.

**Por que agora:** o ciclo da proposta (R6) está concluído e deixou a auditoria das transições para este épico (RFC-004). A observabilidade foi desenhada no RFC-003, que foi aceito, e as bibliotecas já estão no projeto.

**Pré-requisito:** o contrato da auditoria está no RFC-005, **Aceito** em 2026-12-09. Este PRD segue o RFC-005 como aceito.

---

## Contexto técnico

### Já existe

- **`config.py`:** `otel_enabled` (padrão `False`), `otel_service_name`, `otel_exporter_otlp_endpoint`.
- **`pyproject.toml`:** `opentelemetry-sdk`, instrumentação de FastAPI e SQLAlchemy, exportador OTLP gRPC, `structlog`.
- **Logs estruturados:** `structlog` já é usado no worker e no processador de propostas.
- **Transições auditáveis:** `application_workflow/service.py` (criação) e `application_workflow/processor.py` (claim e decisão).
- **`correlation_id`:** é o `id` da linha de Outbox (ADR-007, RFC-004, RFC-005). É a chave de idempotência do worker e viaja na mensagem SQS. **Não é** o identificador de requisição do RFC-003 (ver FR-03).

### Não existe

- Modelo, serviço e migration de auditoria (o módulo `audit` é um stub, sem router).
- Inicialização do OpenTelemetry, processador de logs com `trace_id` e métricas.

---

## Requisitos funcionais

### FR-01 — Registrar evento de auditoria (FR-12)

Modelo `AuditEvent` (tabela `audit_events`, `TenantBase`) com `occurred_at`, `actor_type`, `actor_id` (nulo no MVP), `action`, `resource_type`, `resource_id`, `correlation_id` e `details`.

`record_audit_event(session, ...)` usa a sessão do chamador e não faz commit. Falha na gravação falha a transação. Não há atualização nem exclusão.

### FR-02 — Auditar o ciclo de vida da proposta (FR-12)

| Ação | Quem grava | Quando |
|---|---|---|
| `application.created` | API | Mesma transação de `POST /v1/applications` |
| `application.processing` | Worker | No claim |
| `application.approved` / `application.rejected` | Worker | Na decisão |

`details` só traz identificadores e status. Duplicata e estado final não geram evento de transição.

### FR-03 — Fundação de observabilidade (FR-18)

Com `otel_enabled=true`: auto-instrumentação de FastAPI e SQLAlchemy, exportação OTLP, span manual por mensagem do worker e por rodada do publisher (`batch_size`, `published_count`). Com a flag desligada, nada é ativado. Collector indisponível não impede o startup.

**Correlação.** Cada requisição HTTP recebe um `request_id` **gerado no servidor** (RFC-003 §7.1), ligado ao contexto do `structlog` e ao atributo da span do servidor. O `request_id` é distinto do `correlation_id`, que é a chave de idempotência do Outbox (ADR-007, RFC-004, RFC-005).

Os logs da API trazem `trace_id`, `span_id`, `tenant_id` e `request_id`. Os do worker trazem `trace_id`, `span_id`, `tenant_id` e o `correlation_id` da mensagem.

**Adiado até o ADR-012 ser aceito** (o RFC-003 chama o identificador de `correlation_id`, o que conflita com os documentos aceitos do Outbox): propagar o `request_id` ao worker pelo payload do Outbox, aceitar o `X-Request-Id` enviado pelo cliente e devolvê-lo na resposta. Até lá, nenhum valor enviado pelo cliente chega a logs, spans ou eventos.

Falhas são registradas **dentro** da span em que ocorrem (mensagem do worker e rodada do publisher), para o log carregar o contexto, e a span é marcada como erro.

### FR-04 — Métricas operacionais e de negócio (FR-18)

**Operacionais** (RFC-003 §7.2, dashboards de API e de Worker):

| Métrica | Tipo | Origem |
|---|---|---|
| Requisições por segundo, taxa de erros 4xx/5xx e latência p50/p95/p99 | Counter e Histogram | Auto-instrumentação do FastAPI, com `MeterProvider` configurado |
| Conexões abertas no pool do banco | Observable gauge | Pool do engine SQLAlchemy |
| Mensagens processadas | Counter | Worker |
| Mensagens com falha | Counter | Worker |
| Eventos de Outbox publicados | Counter | Publisher |
| Eventos de Outbox pendentes | Observable gauge | Publisher |
| Atraso do Outbox (idade do evento pendente mais antigo, em segundos) | Observable gauge | Publisher |

**De negócio:**

| Métrica | Tipo | Origem |
|---|---|---|
| Propostas solicitadas | Counter | API |
| Propostas processadas, por resultado | Counter | Worker |
| Latência de processamento da proposta | Histogram | Worker |
| Requisições de recomendação | Counter | Recommendation |
| Ofertas servidas (soma do número de ofertas devolvidas) | Counter | Recommendation |

`ofertas servidas` aumenta pelo **número de ofertas devolvidas** em cada resposta, então uma resposta vazia soma zero. As requisições de recomendação são contadas à parte.

Sem PII em nenhum rótulo. `tenant_id` como atributo, conforme o RFC-003 §9.

**Fora deste épico (infraestrutura):** backlog, idade da mensagem mais antiga e DLQ do SQS (métricas nativas do CloudWatch), disponibilidade/uptime (Synthetics ou health check), dashboard do AI Assistant (R7), e os próprios dashboards e alarmes do CloudWatch.

---

## Requisitos não-funcionais

| ID | Requisito |
|----|-----------|
| NFR-01 | Atomicidade: o evento de auditoria e a transição nunca existem um sem o outro |
| NFR-02 | Isolamento: toda leitura de auditoria filtra por `tenant_id` |
| NFR-03 | Imutabilidade: o serviço de auditoria não expõe atualização nem exclusão |
| NFR-04 | Privacidade: sem dados pessoais em auditoria, spans, métricas e logs |
| NFR-05 | Custo zero com a flag desligada: sem instrumentação e sem dependência de collector |
| NFR-06 | Mypy strict em `src/finoffer/modules/audit/` e no código de telemetria |

---

## Critérios de aceitação (Given/When/Then)

### AUD-01 — Modelo e serviço

1. **Gravar:** Given sessão e tenant, When `record_audit_event`, Then uma linha com tenant, ator, ação, recurso, `correlation_id` e `occurred_at`.
2. **Mesma transação:** Given rollback do chamador, Then nenhum evento persiste.
3. **Append-only:** Given o módulo, Then não existe função de atualização nem de exclusão.
4. **Leitura interna por tenant:** Given eventos de dois tenants, Then cada tenant lê só os seus.
5. **Sem router:** Given `main.py`, Then nenhuma rota de auditoria é montada.

### AUD-02 — Ciclo de vida da proposta

6. **Criação:** Given `POST /v1/applications`, Then `application.created` na mesma transação.
7. **Worker:** Given uma proposta, Then `application.processing` e depois `application.approved` ou `application.rejected`.
8. **Duplicata:** Given a mesma mensagem duas vezes, Then nenhum evento de transição extra.
9. **Atomicidade:** Given falha ao gravar a auditoria, Then a transição não persiste.
10. **Sem PII:** Given os `details`, Then só identificadores e status.

### AUD-03 — Fundação de observabilidade

11. **Flag desligada:** Given `otel_enabled=false`, Then nada é instrumentado e o app inicia.
12. **Flag ligada:** Given `otel_enabled=true`, Then FastAPI e SQLAlchemy geram spans (exporter em memória).
13. **Logs correlacionados:** Given um log da API, Then `trace_id`, `tenant_id` e `request_id` presentes.
14. **Spans manuais:** Given o worker e o publisher, Then um span por mensagem e por rodada.
15. **`request_id` gerado no servidor:** Given o cabeçalho `X-Request-Id` com texto livre ou com um UUID, Then o valor é ignorado, o `request_id` é gerado pelo servidor e o valor do cliente não aparece em logs nem em spans.
16. **Falhas com contexto:** Given uma mensagem do worker ou uma rodada do publisher que falha, Then o log de erro sai dentro da span, com `trace_id` e `span_id`, e a span fica marcada como erro.

### AUD-04 — Métricas

17. **HTTP:** Given requisições com sucesso, 4xx e 5xx, Then as métricas do FastAPI registram taxa, erros e latência (reader em memória).
18. **Worker:** Given mensagens processadas e uma com falha, Then os contadores de processadas e de falha refletem os valores.
19. **Contadores de negócio:** Given propostas solicitadas e processadas, Then os contadores refletem os resultados.
20. **Latência e Outbox:** Given o processamento, Then o histograma, o gauge de pendentes e o de atraso têm valores.
21. **Pool do banco:** Given um engine com pool, Then o gauge de conexões abertas reflete o pool.
22. **Ofertas:** Given `GET /v1/offers` com 3 ofertas e outro com 0, Then `ofertas servidas` soma 3 e as requisições de recomendação somam 2.
23. **Flag desligada:** Given `otel_enabled=false`, Then registrar métricas é no-op.

### AUD-05 — Hardening

24. **Tenant isolation** na trilha de auditoria.
25. **Trilha completa:** Given uma proposta aprovada, Then `created`, `processing` e `approved` nessa ordem.
26. **Sem PII** em `details`, atributos de span e rótulos de métrica.
27. **Router ausente:** Given `main.py`, Then `/v1/audit` não existe.

---

## Boundaries

- Sem router de auditoria.
- Sem infraestrutura AWS (sidecar OTEL, dashboards, alarmes, Terraform).
- Sem métricas nativas do SQS (backlog, idade da mensagem, DLQ), uptime e dashboards ou alarmes do CloudWatch.
- Sem pipeline analítico S3/Athena, que o RFC-003 chama de Fase 2 e que hoje não tem épico.
- Sem auditoria de módulos além do ciclo de proposta.

## Questões em aberto

Nenhuma. As quatro perguntas do RFC-005 foram resolvidas na aceitação: auditoria obrigatória, ator por componente, escopo só no ciclo de proposta e ausência de router.
