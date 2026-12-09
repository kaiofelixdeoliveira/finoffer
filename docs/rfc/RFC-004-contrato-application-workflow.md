# RFC-004 — Contrato de Solicitação e Processamento Assíncrono de Propostas

**Status:** Aceito  
**Data:** 2026-12-09  
**Aprovação:** 2026-12-09  
**Autor:** FinOffer Engineering  
**Revisores:** —

---

## Contexto

O requisito R6 (FR-09, FR-10, FR-11) exige que um cliente solicite uma proposta para uma oferta, que o processamento seja assíncrono e que o status possa ser consultado. O ADR-007 (aceito) já decide o mecanismo de entrega: Outbox Pattern, com publicação no SQS e idempotência no worker via `correlation_id`.

O que ainda não está decidido é o **contrato público** do módulo Application Workflow e a regra que o worker usa para decidir o resultado. O AGENTS.md exige RFC aceito antes de implementar mudança de contrato público de API, e o router de `/v1/applications` hoje é só um stub.

## Problema

1. Não há contrato definido para `POST /v1/applications` e `GET /v1/applications/{id}`.
2. O RFC-003 cita `POST /v1/proposals` e `proposal_id`, enquanto o código monta o router em `/v1/applications`. Os dois nomes precisam ser reconciliados.
3. O PRD diz que o worker "processa a proposta e atualiza o status", mas não diz **como decide** entre `APPROVED` e `REJECTED`.
4. Não está definido quem roda o Outbox Publisher.

## Proposta

### Contrato da API

**`POST /v1/applications`**

Body:
- `customer_id` (UUID, obrigatório)
- `product_id` (UUID, obrigatório)
- `recommendation_id` (UUID, opcional, informativo)

Resposta `202 Accepted`: `{ "id": "uuid", "status": "PENDING" }`.

Regras:
- `tenant_id` vem só de `get_tenant_id()`. Qualquer `tenant_id` no body é ignorado.
- `customer_id` ou `product_id` inexistente no tenant: `404`.
- UUID malformado: `422`.
- A criação da proposta e do evento de Outbox ocorrem **na mesma transação** (ADR-007).

**`GET /v1/applications/{application_id}`**

Resposta `200`: `id`, `customer_id`, `product_id`, `status`, `created_at`, `updated_at`.
Proposta de outro tenant ou inexistente: `404`.

### Ciclo de vida do status

```
PENDING → PROCESSING → APPROVED
                    └→ REJECTED
```

- `PENDING`: criada pela API, aguardando o worker.
- `PROCESSING`: worker assumiu a mensagem.
- `APPROVED` / `REJECTED`: resultado final. Estados finais não voltam atrás.
- Transição inválida (por exemplo, `APPROVED` para `PROCESSING`) é rejeitada e registrada.

### Regra de decisão do worker (decisão a confirmar)

O worker **reavalia a elegibilidade** do cliente para o produto com `eligibility.engine.evaluate()` no momento do processamento:

- elegível: `APPROVED`
- não elegível: `REJECTED`

Isso mantém a decisão **determinística e independente de LLM** (INV-02, INV-03). O AI Assistant não participa. A reavaliação existe porque o perfil do cliente ou as regras do produto podem ter mudado entre a solicitação e o processamento.

### Outbox Publisher

Proposta para o MVP: o publisher roda como **loop adicional dentro do processo do worker**, usando `outbox_poll_interval_seconds` e `outbox_batch_size` que já existem em `config.py`. Isso evita um terceiro processo e um terceiro serviço ECS.

### Idempotência

- O evento de Outbox carrega o `correlation_id`.
- O worker registra os `correlation_id` já processados e descarta duplicatas sem erro (ADR-007).
- Mensagens que falham repetidamente vão para a DLQ (`sqs_dlq_url`).

### Eventos de analytics

Os eventos `proposal_submitted` e `proposal_status_changed` seguem o formato do RFC-003. Neste RFC, `proposal_id` é o `id` da aplicação. A exportação para S3 não faz parte deste RFC.

## Alternativas Consideradas

### A. Aprovação sempre automática (sem reavaliar elegibilidade)
Mais simples, mas o resultado não depende de nenhuma regra e a "decisão" do worker seria artificial. Rejeitada como padrão.

### B. Aprovação manual por operador
Mais próxima de um fluxo bancário real, mas exige endpoint e papel de operador, e a autenticação do MVP (ADR-010) não distingue papéis. Fora do escopo do MVP.

### C. Publisher como serviço separado
Isola falhas, mas adiciona um serviço ECS e custo. Rejeitada para o MVP (NFR-10, controle de custos).

### D. Nome `/v1/proposals`
Segue o RFC-003 ao pé da letra, mas obriga mudar o prefixo já montado em `main.py`. Proposta: manter `/v1/applications` e tratar `proposal_id` nos eventos como o id da aplicação.

## Impactos

- Novas tabelas: `applications` e `outbox_events` (ambas `TenantBase`), com migrations geradas por Alembic.
- Mudança no `worker.py`, que hoje só registra a mensagem.
- Contrato público novo em `/v1/applications`.
- `outbox_events` é infraestrutura compartilhada: futuros eventos de auditoria e analytics podem reutilizá-la.

## Riscos

- Publisher dentro do worker acopla os dois: se o worker cair, a publicação para. Mitigação: o Outbox é durável, então os eventos pendentes são publicados na retomada.
- Reavaliar elegibilidade pode rejeitar uma proposta que o cliente via como elegível. Mitigação: o resultado é explicável pelos critérios do engine.
- Testar SQS sem AWS real exige LocalStack ou mock do cliente `boto3`.

## Decisões da Aceitação

As perguntas abertas foram resolvidas com a recomendação deste RFC:

1. **Regra de decisão do worker:** o worker reavalia a elegibilidade com `eligibility.engine.evaluate()`. Elegível vira `APPROVED`; não elegível vira `REJECTED`.
2. **Nome do recurso:** mantém-se `/v1/applications`. O `proposal_id` dos eventos do RFC-003 é o `id` da aplicação.
3. **Outbox Publisher:** roda como loop dentro do processo do worker no MVP.
4. **Auditoria das transições:** fica fora de R6 e é tratada pelo épico de auditoria (R8). Esta decisão segue a fronteira já registrada no epic Application Workflow, porque o RFC não trazia uma recomendação explícita para esta pergunta. O módulo `audit` continua sem router registrado.

## Recomendação

Aceitar o contrato acima com as decisões da seção anterior. A implementação das stories de R6 pode começar.

## Referências

- [ADR-007](../adr/ADR-007-outbox-pattern.md) — Outbox Pattern
- [RFC-003](RFC-003-observabilidade-e-analytics-produto.md) — eventos `proposal_submitted` e `proposal_status_changed`
- [PRD.md](../PRD.md) — FR-09, FR-10, FR-11 e fluxo 5.2
- [ARCHITECTURE.md](../ARCHITECTURE.md) — seção 5
