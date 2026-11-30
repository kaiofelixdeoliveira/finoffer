# Diagrama: Dependências entre Módulos

## Descrição

Mapa de dependências entre os módulos de domínio do monólito modular.

## Diagrama (Mermaid)

```mermaid
graph TD
    CUS[Customer]
    CAT[Product Catalog]
    ELG[Eligibility]
    REC[Recommendation]
    OFF[Offer Management]
    APP[Application Workflow]
    AIA[AI Assistant]
    AUD[Audit]

    ELG --> CUS
    ELG --> CAT

    REC --> CUS
    REC --> CAT
    REC --> ELG

    OFF --> CUS
    OFF --> CAT

    APP --> CUS
    APP --> CAT
    APP --> ELG
    APP --> AUD

    AIA --> CAT
    AIA -.->|resultado já calculado| ELG

    REC -.->|opcional| AUD
    OFF -.->|opcional| AUD

    style CUS fill:#e8f5e9
    style CAT fill:#e8f5e9
    style AUD fill:#fff3e0
    style ELG fill:#e3f2fd
```

## Regras de Dependência

| Módulo | Pode depender de | Não pode depender de |
|---|---|---|
| Customer | — | Qualquer módulo |
| Product Catalog | — | Qualquer módulo |
| Eligibility | Customer, Product Catalog | Recommendation, App Workflow, AI Assistant |
| Recommendation | Customer, Product Catalog, Eligibility | App Workflow, AI Assistant |
| Offer Management | Customer, Product Catalog | Eligibility, Recommendation, App Workflow |
| Application Workflow | Customer, Product Catalog, Eligibility, Audit | Recommendation, Offer Management, AI Assistant |
| AI Assistant | Product Catalog, Eligibility (resultado) | App Workflow, Recommendation, Customer |
| Audit | — | Qualquer módulo |

## Notas

- Setas sólidas = dependência obrigatória
- Setas pontilhadas = dependência opcional/indireta
- Verde = módulos núcleo (sem dependências de domínio)
- Amarelo = módulo transversal (Audit)
- Azul = módulo de regra central (Eligibility)
