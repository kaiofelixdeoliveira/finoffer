# ADR-007 — Outbox Pattern para Publicação Confiável de Eventos

**Status:** Aceito  
**Data:** 2026-11-30

---

## Contexto

O fluxo de solicitação de proposta exige que a criação da proposta e a publicação do evento no SQS sejam atômicas — ou ambas ocorrem, ou nenhuma. Sem garantia de atomicidade, é possível criar uma proposta sem publicar o evento (proposta nunca processada) ou publicar um evento sem criar a proposta (processamento de proposta inexistente).

## Decisão

Adotar o **Outbox Pattern** para garantir publicação confiável de eventos.

**Mecanismo:**
1. A API persiste a proposta e o evento de Outbox na **mesma transação** PostgreSQL
2. Um processo (Outbox Publisher) lê eventos pendentes do Outbox e publica no SQS
3. Após publicação confirmada, o evento é marcado como publicado
4. O Worker consome do SQS com idempotência garantida via `correlation_id`

```sql
-- Tabela outbox_events
CREATE TABLE outbox_events (
    id          UUID PRIMARY KEY,
    tenant_id   UUID NOT NULL,
    aggregate   VARCHAR(100) NOT NULL,
    event_type  VARCHAR(100) NOT NULL,
    payload     JSONB NOT NULL,
    status      VARCHAR(20) DEFAULT 'PENDING',
    created_at  TIMESTAMPTZ NOT NULL,
    published_at TIMESTAMPTZ
);
```

## Alternativas Consideradas

| Alternativa | Prós | Contras | Decisão |
|---|---|---|---|
| Outbox Pattern | Atomicidade garantida, desacoplamento | Complexidade adicional (publisher extra) | **Escolhido** |
| Publicação direta após commit | Simples | Risco de falha entre commit e publicação — inconsistência | Rejeitado |
| Transações distribuídas (2PC) | Atomicidade real | Complexidade extrema, dependência de suporte do broker | Rejeitado |
| CDC (Debezium) | Captura de mudanças nativa | Infraestrutura adicional (Kafka) desnecessária no MVP | Rejeitado para MVP |

## Consequências Positivas

- Atomicidade entre persistência e publicação sem transação distribuída
- Idempotência no worker via `correlation_id`
- Retry e DLQ no SQS para falhas de processamento
- Auditoria completa do ciclo de vida da proposta

## Consequências Negativas

- Latência adicional: proposta → Outbox → publisher → SQS → worker (eventual)
- Processo adicional (Outbox Publisher)
- Limpeza periódica da tabela de Outbox necessária

## Garantias de Idempotência no Worker

O worker verifica se o `correlation_id` já foi processado antes de executar. Se sim, descarta a mensagem sem erro. Isso permite reprocessamento seguro em caso de falha ou restart.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 5
- [PRD.md](../PRD.md) — FR-10
- NFR-04 (idempotência de eventos assíncronos)
