---
id: 2
type: story
title: "Hardening: tenant isolation, validação e independência de recomendação"
parent: epic-offer-management
covers: ["R5"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-offer-management/epic-offer-management.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-offer-management/prd-epic-offer-management/prd-epic-offer-management.md
after: [1]
hitl: false
risk: low
refined: true
unknown: ""
---

# OFF-02 — Hardening: tenant isolation, validação e independência de recomendação

## Description

Testes HTTP que fecham as invariantes de R5: `tenant_id` do body é ignorado, validação de entrada retorna 422, cross-tenant retorna 404 sem gravar nada, e o registro de eventos não altera a resposta de `GET /v1/offers`.

Nenhuma mudança de produção esperada, salvo correção de defeito encontrado pelos testes.

## Verify

Testes HTTP cobrem as seis invariantes; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **`tenant_id` do body ignorado**
   **Given** body com `tenant_id` de outro tenant
   **When** registrar impressão
   **Then** evento gravado com o tenant do cabeçalho

2. **Cross-tenant sem gravação**
   **Given** `customer_id` de outro tenant
   **When** registrar clique
   **Then** 404 e contagem de eventos inalterada

3. **Validação de posição**
   **Given** `position` negativa ou zero
   **Then** 422

4. **Validação de UUID**
   **Given** `product_id` malformado
   **Then** 422

5. **Canal padrão**
   **Given** body sem `channel`
   **Then** evento gravado com `channel="api"`

6. **Sem efeito sobre recomendação**
   **Given** eventos registrados para um cliente
   **When** `GET /v1/offers?customer_id={uuid}` é chamado
   **Then** resposta idêntica à obtida antes do registro

## Constraints

- Testes HTTP usam `AsyncClient` e SQLite in-memory, como em `tests/conftest.py`
- Sem LLM

## Boundaries

- Sem alteração de contrato público além dos já definidos em OFF-01

## References

- story anterior — `story-off-01-eventos-oferta.md`
- epic — `epic-offer-management.md`
- prd — `prd-epic-offer-management/prd-epic-offer-management.md` (NFR-01, NFR-02)

## Notes

- Depende de OFF-01 (endpoints e modelo).
