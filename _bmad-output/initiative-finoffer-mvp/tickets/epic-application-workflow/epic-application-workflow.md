---
type: epic
id: 6
title: "Application Workflow"
parent: initiative-finoffer-mvp
covers: ["R6"]
after: [3, 4]
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - docs/PRD.md
  - docs/adr/ADR-007-outbox-pattern.md
  - docs/rfc/RFC-004-contrato-application-workflow.md
companions:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/prd-epic-application-workflow/prd-epic-application-workflow.md
refined: true
status: planned
risk: high
---

# Epic: Application Workflow

## Description

Solicitação e processamento assíncrono de propostas. O cliente solicita uma proposta para um produto, a API grava a solicitação e um evento de Outbox na mesma transação, um publisher envia o evento ao SQS, e o worker processa a mensagem de forma idempotente e atualiza o status. O status pode ser consultado a qualquer momento.

## Outcome

`POST /v1/applications` responde 202 com a proposta em `PENDING`; pouco depois o worker leva o status a `APPROVED` ou `REJECTED`, sem perda nem duplicação de mensagens, e `GET /v1/applications/{id}` mostra o estado atual, isolado por tenant.

## Requirements

- **R6 (FR-09):** Solicitar proposta — `POST /v1/applications`.
- **R6 (FR-10):** Processar proposta de forma assíncrona via Outbox + SQS + worker.
- **R6 (FR-11):** Consultar status de proposta — `GET /v1/applications/{id}`.

## Constraints

- **C-RFC:** Nenhuma story de implementação começa antes de o RFC-004 estar **Aceito** (AGENTS.md: contrato público novo exige RFC).
- **C-TENANT:** `tenant_id` apenas de `get_tenant_id()`, jamais do corpo da requisição.
- **C-BASE:** `Application` e `OutboxEvent` estendem `TenantBase`.
- **C-ATOMIC:** A proposta e o evento de Outbox são gravados na mesma transação (ADR-007).
- **C-IDEMP:** O worker é idempotente por `correlation_id` (ADR-007, NFR-04).
- **C-DETERM:** A decisão `APPROVED`/`REJECTED` é determinística e usa o engine de eligibility. O AI Assistant não participa (AGENTS.md).
- **C-AWS:** Nenhum recurso AWS é criado e nenhum `terraform apply` é executado sem aprovação do dono do projeto. Os testes usam mock ou endpoint local, não AWS real.
- **C-MIGRATION:** Migrations geradas com Alembic (URL sync), sem edição manual.

## Done when

- RFC-004 aceito antes da primeira story de implementação.
- `POST /v1/applications` e `GET /v1/applications/{id}` funcionam e respeitam o isolamento por tenant.
- Publisher e worker processam uma proposta do `PENDING` ao estado final, com duplicata descartada.
- Testes automatizados cobrem criação, atomicidade, idempotência, transições e tenant isolation.
- `make test`, `make lint`, `make typecheck` passam, e as migrations foram validadas num Postgres real.
- PRs abertos em `develop` com CI verde.

## Boundaries

- Não cria infraestrutura AWS (fila, DLQ, Terraform). Isso depende de aprovação separada.
- Não implementa auditoria de transições. Isso é do R8, salvo decisão contrária no RFC-004.
- Não adiciona router ao módulo `audit`.
- Não usa LLM em nenhum ponto do fluxo.
- Não exporta eventos de analytics para S3.

## References

- [initiative-finoffer-mvp.md](_bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md) — R6, FR-09, FR-10, FR-11
- [ADR-007](docs/adr/ADR-007-outbox-pattern.md) — Outbox Pattern
- [RFC-004](docs/rfc/RFC-004-contrato-application-workflow.md) — contrato (Em revisão)
- [RFC-003](docs/rfc/RFC-003-observabilidade-e-analytics-produto.md) — eventos `proposal_submitted` e `proposal_status_changed`
- [epic-eligibility.md](_bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/epic-eligibility.md) — engine usado pelo worker

## Notes

- Scaffolding em `src/finoffer/modules/application_workflow/` (router com TODOs, demais arquivos vazios), montado em `/v1/applications`. O worker está em `src/finoffer/worker.py`, com `process_message` ainda como TODO.
- `config.py` já tem `sqs_proposal_queue_url`, `sqs_dlq_url`, `outbox_poll_interval_seconds` e `outbox_batch_size`.
- Este é o épico de maior risco até agora: mexe em transação, mensageria e processo assíncrono.
