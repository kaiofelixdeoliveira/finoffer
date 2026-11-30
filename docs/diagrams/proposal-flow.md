# Diagrama: Fluxo de Solicitação de Proposta

## Descrição

Fluxo assíncrono de solicitação, processamento e atualização de status de proposta.

## Diagrama (Mermaid)

```mermaid
sequenceDiagram
    participant C as Cliente
    participant API as API (App Workflow)
    participant DB as PostgreSQL
    participant OB as Outbox Publisher
    participant SQS as Amazon SQS
    participant W as Worker
    participant AUD as Audit

    C->>API: POST /applications {offer_id, customer_id}
    
    API->>DB: BEGIN TRANSACTION
    API->>DB: INSERT application (status=PENDING)
    API->>DB: INSERT outbox_event (status=PENDING)
    API->>DB: COMMIT
    API-->>C: 202 Accepted {application_id, status=PENDING}

    loop Outbox Publisher (polling)
        OB->>DB: SELECT outbox_events WHERE status=PENDING
        OB->>SQS: SendMessage(event)
        OB->>DB: UPDATE outbox_event status=PUBLISHED
    end

    SQS->>W: ReceiveMessage
    W->>DB: CHECK idempotency (correlation_id already processed?)
    
    alt Já processado
        W->>SQS: DeleteMessage (descarta)
    else Novo
        W->>DB: UPDATE application (status=PROCESSING)
        W->>W: Executar lógica de proposta
        W->>DB: UPDATE application (status=APPROVED | REJECTED)
        W->>AUD: registro_evento(application_id, status, tenant_id)
        W->>SQS: DeleteMessage
    end

    C->>API: GET /applications/{id}
    API->>DB: SELECT application WHERE id=X AND tenant_id=Y
    API-->>C: 200 OK {status=APPROVED}
```

## Fluxo de Erro

```mermaid
flowchart TD
    SQS --> W[Worker]
    W --> |Sucesso| DEL[DeleteMessage]
    W --> |Falha temporária| VIS[Visibility Timeout]
    VIS --> |Retry automático| W
    VIS --> |Max retries atingido| DLQ[Dead Letter Queue]
    DLQ --> |Alerta| CW[CloudWatch Alarm]
    CW --> |Investigação| OPS[Operador]
```

## Notas

- Outbox garante atomicidade entre persistência e publicação (ADR-007)
- Worker é idempotente via `correlation_id`
- DLQ captura falhas permanentes
- Auditoria registra cada transição de estado com `tenant_id` e `correlation_id`
- Referência: [PRD.md](../PRD.md) · Fluxo 5.2 | [ADR-007](../adr/ADR-007-outbox-pattern.md)
