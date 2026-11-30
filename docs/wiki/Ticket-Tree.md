# Ticket Tree e Fluxo de Desenvolvimento

O FinOffer usa o BMad Method para organizar o trabalho em um ticket tree hierárquico.

## Estrutura

```
_bmad-output/initiative-finoffer-mvp/
├── initiative-finoffer-mvp.md       ← spec da iniciativa (R1-R8, C1-C4)
└── tickets/
    ├── tickets.toml                 ← ordem dos epics
    ├── epic-customer/
    │   ├── epic-customer.md         ← envelope do epic
    │   ├── prd-epic-customer/       ← PRD detalhado
    │   └── tickets/
    │       ├── tickets.toml         ← stories do epic
    │       ├── story-cust-01-*.md   ← Refined Story (pronta para build)
    │       └── story-cust-02-*.md
    └── epic-product-catalog/
        ├── epic-product-catalog.md
        ├── prd-epic-product-catalog/
        └── tickets/
            ├── tickets.toml
            ├── story-prod-01-*.md   ← BLOQUEADA (OQ-1 schema eligibility_rules)
            └── story-prod-02-*.md
```

## Estado atual (2026-11-30)

| Ref | Story | Estado | Pronto para build? |
|-----|-------|--------|-------------------|
| 1.1 | CUST-01 — CRUD de cliente com perfil financeiro | backlog | **Sim** |
| 1.2 | CUST-02 — Hardening e integração downstream | backlog | Não (after: 1.1) |
| 2.1 | PROD-01 — CRUD de produto com regras de elegibilidade | backlog | Não (bloqueado OQ-1 + gated by epic-customer) |
| 2.2 | PROD-02 — Hardening e integração downstream | backlog | Não (after: 2.1) |

**Bloqueador ativo:** OQ-1 — schema de `eligibility_rules` precisa ser acordado com o módulo Eligibility antes de PROD-01 poder ser implementado.

## Como verificar o estado

```bash
uv run _bmad/method/scripts/tickets.py --project-root . status
```

## Fluxo de uma story

```
Refined Story (refined: true)
        │
        ▼
   bmad-build <ref>          ← implementação guiada pelo AI Dev (Amelia)
        │
        ▼
   feature branch → PR → develop
        │  (CI verde)
        ▼
   story marcada como done
```

## Próximo passo

```bash
# Iniciar implementação de CUST-01 (ref 1.1):
# /bmad-agent-dev ou /bmad-build 1.1
```

## Agentes BMad disponíveis

| Agente | Papel | Uso |
|--------|-------|-----|
| `bmad-agent-pm` (John) | Product Manager | Criar/atualizar PRDs |
| `bmad-agent-po` (Sofia) | Product Owner | Fatiar epics em stories |
| `bmad-agent-dev` (Amelia) | Dev Engineer | Implementar stories |
| `bmad-agent-architect` (Winston) | Arquiteto | Decisões técnicas e ADRs |
