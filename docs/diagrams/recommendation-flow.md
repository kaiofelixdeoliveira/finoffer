# Diagrama: Fluxo de Recomendação

## Descrição

Fluxo de consulta e recomendação de ofertas financeiras personalizadas.

## Diagrama (Mermaid)

```mermaid
sequenceDiagram
    participant C as Cliente
    participant BFF as BFF / API
    participant REC as Recommendation
    participant CAT as Product Catalog
    participant ELG as Eligibility
    participant CUS as Customer

    C->>BFF: GET /offers?customer_id=X
    BFF->>REC: get_offers(customer_id, tenant_id)

    REC->>CUS: get_customer_profile(customer_id)
    CUS-->>REC: CustomerProfile

    REC->>CAT: list_active_products(tenant_id)
    CAT-->>REC: [Product, ...]

    loop Para cada produto
        REC->>ELG: check_eligibility(customer, product)
        ELG-->>REC: EligibilityResult {eligible, reasons}
    end

    REC->>REC: rank_eligible_products()

    REC-->>BFF: [RankedOffer, ...]
    BFF-->>C: 200 OK [offers]
```

## Notas

- A elegibilidade é determinística e independente de LLM
- O ranking inicial usa popularidade ou conteúdo
- Todos os passos são filtrados por `tenant_id`
- Meta de desempenho: P95 ≤ 200 ms (NFR-01)
- Referência: [PRD.md](../PRD.md) · Fluxo 5.1 | [ARCHITECTURE.md](../ARCHITECTURE.md) · Seção 4
