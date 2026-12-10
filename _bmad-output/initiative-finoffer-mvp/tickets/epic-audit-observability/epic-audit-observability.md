---
type: epic
id: 7
title: "Audit & Observability"
parent: initiative-finoffer-mvp
covers: ["R8"]
after: [6]
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - docs/PRD.md
  - docs/rfc/RFC-003-observabilidade-e-analytics-produto.md
  - docs/rfc/RFC-005-eventos-de-auditoria.md
companions:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/prd-epic-audit-observability/prd-epic-audit-observability.md
refined: true
status: done
risk: medium
---

# Epic: Audit & Observability

## Description

Dois entregáveis de R8. O primeiro é a **trilha de auditoria** (FR-12): cada transição do ciclo de vida da proposta é registrada, por tenant, com ator, ação, recurso e `correlation_id`, na mesma transação do fato. O segundo são as **métricas operacionais e de negócio** (FR-18): instrumentação OpenTelemetry da API e do worker, logs estruturados correlacionados e métricas exportadas por OTLP, conforme o RFC-003.

## Outcome

Para qualquer proposta, a sequência `application.created`, `application.processing` e `application.approved|rejected` está gravada e consultável por tenant. Com `otel_enabled=true`, a API e o worker emitem traces, métricas e logs correlacionados por `trace_id`, `span_id` e `tenant_id` (e, no worker, também o `correlation_id` da mensagem); com a flag desligada, nada muda.

## Requirements

- **R8 (FR-12):** Registrar eventos de auditoria, começando pelo ciclo de vida da proposta (RFC-005).
- **R8 (FR-18):** Expor métricas operacionais e de negócio por OpenTelemetry (RFC-003).

## Constraints

- **C-RFC:** As stories de auditoria (AUD-01, AUD-02 e AUD-05) só começam com o RFC-005 **Aceito**. As de observabilidade (AUD-03 e AUD-04) seguem o RFC-003, já aceito.
- **C-NOROUTER:** O módulo `audit` não ganha router. Isso exige tarefa explícita à parte (AGENTS.md).
- **C-TENANT:** `tenant_id` apenas de `get_tenant_id()`, jamais do corpo da requisição.
- **C-BASE:** `AuditEvent` estende `TenantBase`.
- **C-ATOMIC:** O evento de auditoria é gravado na mesma transação do fato auditado, e uma falha ao gravá-lo desfaz a transição.
- **C-APPENDONLY:** O serviço de auditoria não expõe atualização nem exclusão.
- **C-PII:** Nenhum CPF, nome, renda, score ou atributo do cliente em eventos de auditoria, atributos de span, rótulos de métrica ou logs.
- **C-AWS:** Nenhum recurso AWS é criado e nenhum `terraform apply` é executado. Sidecar OTEL, dashboards e alarmes do CloudWatch ficam fora.
- **C-FLAG:** Com `otel_enabled=false`, nenhuma instrumentação é ativada e o app não depende de collector.
- **C-MIGRATION:** Migrations geradas com Alembic (URL sync) e validadas num Postgres real.

## Done when

- RFC-005 aceito antes da primeira story de auditoria.
- O ciclo `application.created`, `application.processing` e `application.approved|rejected` é auditado, por tenant, com `correlation_id`.
- Com `otel_enabled=true`, API e worker emitem traces e métricas (verificados com exporters em memória), e os logs trazem `trace_id`, `span_id` e `tenant_id`, e os do worker também o `correlation_id` da mensagem.
- Testes cobrem isolamento de tenant, append-only, ausência de PII, atomicidade e a flag desligada.
- `make test`, `make lint`, `make typecheck` passam e a migration foi validada num Postgres real.
- PRs abertos em `develop` com CI verde.

## Boundaries

- Sem router de auditoria nem API de consulta.
- Sem infraestrutura AWS: sidecar OTEL, dashboards, alarmes, filas e Terraform.
- Sem pipeline analítico (Outbox de analytics, fila, S3, Glue, Athena). O RFC-003 o descreve como Fase 2, e hoje **nenhum épico o cobre**.
- Sem auditoria de módulos além do ciclo de proposta (Customer, Catalog, Eligibility, Recommendation e Offer Management ficam de fora).
- Sem exportação de `audit_events` para analytics.

## References

- [initiative-finoffer-mvp.md](_bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md) — R8, FR-12, FR-18
- [RFC-005](docs/rfc/RFC-005-eventos-de-auditoria.md) — contrato de auditoria (Aceito)
- [RFC-003](docs/rfc/RFC-003-observabilidade-e-analytics-produto.md) — observabilidade (Aceito)
- [RFC-004](docs/rfc/RFC-004-contrato-application-workflow.md) — decisão 4: auditoria das transições é do R8
- [epic-application-workflow.md](_bmad-output/initiative-finoffer-mvp/tickets/epic-application-workflow/epic-application-workflow.md) — transições a auditar

## Notes

- Scaffolding: `src/finoffer/modules/audit/` (`models.py`, `schemas.py`, `service.py` vazios, sem router).
- `config.py` já tem `otel_enabled`, `otel_service_name` e `otel_exporter_otlp_endpoint`. As bibliotecas do OpenTelemetry já estão no `pyproject.toml`.
- A auditoria é gravada em duas transações no worker (claim e decisão, RFC-004), então cada uma grava seu evento.
- **Nenhum identificador de requisição é emitido por este épico.** O RFC-003 §7.1 chama de `correlation_id` o id gerado na entrada HTTP, nome que ADR-007, RFC-004 e RFC-005 já usam para a chave de idempotência do Outbox. Gerar um `request_id`, propagá-lo ao worker, aceitar o `X-Request-Id` do cliente e devolvê-lo na resposta foram decididos no **ADR-012 (Aceito em 2026-12-10)**, mas **não são implementados por este épico**: ficam para um follow-up de implementação.
- As métricas operacionais seguem o RFC-003 §7.2. Backlog e DLQ do SQS, uptime e os dashboards e alarmes do CloudWatch são infraestrutura e ficam fora.
