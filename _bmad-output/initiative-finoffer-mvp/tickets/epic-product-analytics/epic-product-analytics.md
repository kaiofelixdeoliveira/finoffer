---
type: epic
id: 9
title: "Product Analytics"
parent: initiative-finoffer-mvp
covers: ["R9"]
after:
  - 5
  - 7
sources:
  - docs/rfc/RFC-003-observabilidade-e-analytics-produto.md
  - docs/rfc/RFC-005-eventos-de-auditoria.md
  - docs/adr/ADR-007-outbox-pattern.md
  - docs/ARCHITECTURE.md
refined: false
status: draft
risk: medium
---

# Epic: Product Analytics

## Description

Pipeline de eventos de negócio para análise de produto, conforme RFC-003 (objetivos 2 a 5). Eventos versionados saem do Outbox, passam por SQS e chegam ao S3, onde ficam disponíveis para consulta SQL no Athena com isolamento por tenant.

O objetivo 1 do RFC-003 (OpenTelemetry na API e no worker) já foi entregue pelo R8 (Audit & Observability) e não entra neste épico.

Este épico escreve código e documentação. Nenhum recurso AWS é criado e nenhum `terraform apply` é executado sem aprovação explícita do dono do projeto (AGENTS.md).

## Outcome

Product Analytics consegue medir conversão de oferta para proposta e engajamento com ofertas, por tenant, sem consultar o PostgreSQL transacional.

## Requirements

- **R9 (RFC-003, objetivo 2):** Publicar eventos de negócio versionados via Outbox → SQS → S3, reutilizando a infraestrutura do Application Workflow.
- **R9 (RFC-003, objetivo 3):** Disponibilizar os eventos no Athena para consultas SQL, com isolamento por tenant.
- **R9 (RFC-003, objetivo 4):** Definir dashboards operacionais e alertas críticos para CloudWatch, como especificação versionada.
- **R9 (RFC-003, objetivo 5):** Governança mínima: IAM de menor privilégio, pseudonimização de identificadores e controle de custo do Athena.

## Constraints

- **C-NOAWS:** Nenhum recurso AWS criado e nenhum `terraform apply` sem aprovação explícita (AGENTS.md, RFC-003 §4).
- **C-TENANT:** `tenant_id` sempre vem de `get_tenant_id()`. Partições e prefixos do S3 incluem o tenant.
- **C-PII:** Eventos não carregam dados pessoais em claro. Identificadores são pseudonimizados antes de sair do domínio.
- **C-EVENTS:** Eventos são versionados e seguem o formato do RFC-003. Mudança de formato exige nova versão do evento.
- **C-OUTBOX:** A publicação usa o Outbox existente (ADR-007), sem caminho paralelo de escrita direta.

## Done when

- Evento de negócio de oferta (impressão, clique) e de proposta sai do Outbox com versão e tenant, coberto por teste de integração.
- Especificação de partição S3 e de tabela Athena versionada em `docs/`, com teste de isolamento por tenant.
- Dashboards e alertas do RFC-003 especificados como arquivo versionado, sem recurso criado.
- Checklist de governança do RFC-003 §5 respondido em documento, com cada item marcado como implementado ou pendente.

## Open questions

1. Aprovar a criação do requisito **R9** em `initiative-finoffer-mvp.md`. Hoje esse ID não existe no inventário da iniciativa.
2. Quando o recurso AWS for permitido, qual conta e região usar? Até lá, o épico fica em código e especificação.
