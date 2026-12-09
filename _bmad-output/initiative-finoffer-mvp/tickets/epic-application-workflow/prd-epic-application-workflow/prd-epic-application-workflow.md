---
type: prd-epic
status: draft
id: epic-application-workflow
title: "PRD — Epic Application Workflow"
parent: epic-application-workflow
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/epic-application-workflow.md
  - docs/PRD.md
  - docs/adr/ADR-007-outbox-pattern.md
  - docs/rfc/RFC-004-contrato-application-workflow.md
  - src/finoffer/worker.py
  - src/finoffer/config.py
  - src/finoffer/modules/application_workflow/
created: 2026-12-09
---

# PRD — Epic Application Workflow

## Visão geral

O módulo Application Workflow gerencia o ciclo de vida de uma solicitação de proposta: **cliente → API → PostgreSQL + Outbox → SQS → worker → status**. É o primeiro fluxo assíncrono do FinOffer e o único que depende de mensageria.

**Por que agora:** Customer, Product Catalog, Eligibility, Recommendation e Offer Management estão concluídos. O worker reutiliza o engine de eligibility para decidir o resultado, e a oferta recomendada (R4) é a origem natural da solicitação.

**Pré-requisito:** o contrato público está no RFC-004, que ainda está **Em revisão**. Este PRD segue o RFC-004 como proposto e muda se a revisão mudar o contrato.

---

## Contexto técnico

### Já existe

- **ADR-007 (aceito):** Outbox Pattern, tabela `outbox_events` (`id`, `tenant_id`, `aggregate`, `event_type`, `payload`, `status`, `created_at`, `published_at`), idempotência por `correlation_id`.
- **`worker.py`:** loop de polling SQS com long polling, shutdown por sinal e modo no-op sem fila configurada. `process_message` é um TODO.
- **`config.py`:** `sqs_proposal_queue_url`, `sqs_dlq_url`, `outbox_poll_interval_seconds`, `outbox_batch_size`, `aws_endpoint_url`.
- **Engine de eligibility:** `evaluate(customer, rules, customer_id, product_id)`, determinístico.
- **Router:** stub montado em `/v1/applications` com `POST ""` e `GET "/{application_id}"`.

### Não existe

- Modelos `Application` e `OutboxEvent`, migrations, service, schemas.
- Publisher do Outbox e lógica real do worker.
- Fila SQS e DLQ (infraestrutura AWS, fora deste épico).

---

## Requisitos funcionais

### FR-01 — Solicitar proposta (FR-09)

`POST /v1/applications` com `customer_id`, `product_id` e `recommendation_id` opcional. Resposta `202` com `{id, status: "PENDING"}`.

- Valida cliente e produto no tenant; ausente ou de outro tenant: `404`.
- Grava `Application` e `OutboxEvent` (`proposal_submitted`) na mesma transação.
- `tenant_id` do body é ignorado.

### FR-02 — Consultar status (FR-11)

`GET /v1/applications/{id}` com `id`, `customer_id`, `product_id`, `status`, `created_at`, `updated_at`. Outro tenant ou inexistente: `404`.

### FR-03 — Publicar eventos do Outbox (FR-10)

Um publisher lê eventos `PENDING` em lotes (`outbox_batch_size`), publica no SQS e marca como `PUBLISHED` com `published_at`. Falha de publicação deixa o evento `PENDING` para a próxima rodada. Roda a cada `outbox_poll_interval_seconds`.

### FR-04 — Processar proposta no worker (FR-10)

Para cada mensagem:
1. Extrai o `correlation_id` e descarta se já processado, sem erro.
2. Move a proposta para `PROCESSING`.
3. Reavalia a elegibilidade com `evaluate()`.
4. Move para `APPROVED` (elegível) ou `REJECTED`.
5. Só então a mensagem é removida da fila. Falha repetida vai para a DLQ.

### FR-05 — Ciclo de vida

`PENDING → PROCESSING → APPROVED | REJECTED`. Estados finais não retrocedem. Transição inválida é rejeitada e registrada em log.

---

## Requisitos não-funcionais

| ID | Requisito |
|----|-----------|
| NFR-01 | Atomicidade: proposta e evento de Outbox nunca existem um sem o outro |
| NFR-02 | Idempotência: a mesma mensagem processada duas vezes produz um único resultado |
| NFR-03 | Isolamento: toda leitura e escrita filtra por `tenant_id`, inclusive no worker |
| NFR-04 | Determinismo: o resultado depende só do estado do cliente e do produto, sem LLM |
| NFR-05 | Mypy strict em `src/finoffer/modules/application_workflow/` e `src/finoffer/worker.py` |

---

## Critérios de aceitação (Given/When/Then)

### APP-01 — Solicitar e consultar

1. **Solicitação aceita:** Given cliente e produto do tenant, When `POST /v1/applications`, Then `202`, status `PENDING`, e um `OutboxEvent` pendente gravado.
2. **Atomicidade:** Given falha ao gravar o evento de Outbox, Then nenhuma proposta fica gravada.
3. **Cross-tenant:** Given produto de outro tenant, Then `404` e nada gravado.
4. **Consulta:** Given proposta do tenant, When `GET /v1/applications/{id}`, Then `200` com o status atual.

### APP-02 — Publisher

5. **Publicação:** Given evento `PENDING`, When o publisher roda, Then a mensagem vai ao SQS (mock) e o evento fica `PUBLISHED`.
6. **Falha de publicação:** Given o SQS recusa a mensagem, Then o evento continua `PENDING`.

### APP-03 — Worker

7. **Aprovação:** Given proposta elegível, When o worker processa, Then `APPROVED`.
8. **Rejeição:** Given proposta não elegível, Then `REJECTED`.
9. **Idempotência:** Given a mesma mensagem duas vezes, Then um único resultado e nenhum erro.
10. **Estado final:** Given proposta já `APPROVED`, Then a mensagem é descartada sem alterar o estado.

### APP-04 — Hardening

11. **Tenant isolation ponta a ponta** em API, publisher e worker.
12. **Fluxo completo** do `PENDING` ao estado final, com mocks de SQS.
13. **Transições inválidas** rejeitadas.

---

## Boundaries

- Sem infraestrutura AWS real e sem `terraform apply`.
- Sem auditoria de transições (R8), salvo decisão no RFC-004.
- Sem exportação de analytics para S3.
- Sem LLM.

## Questões em aberto

As quatro perguntas do RFC-004 bloqueiam a implementação: regra de decisão do worker, nome `/v1/applications` versus `/v1/proposals`, publisher dentro do worker, e responsável pela auditoria das transições.
