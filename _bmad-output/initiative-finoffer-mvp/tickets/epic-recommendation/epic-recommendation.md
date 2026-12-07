---
type: epic
id: 4
title: "Recommendation"
parent: initiative-finoffer-mvp
covers: ["R4"]
after: []
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - docs/ARCHITECTURE.md
companions:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-recommendation/prd-epic-recommendation/prd-epic-recommendation.md
refined: true
status: done
risk: medium
---

# Epic: Recommendation

## Description

Motor de recomendação de ofertas: dado um cliente, consulta todos os produtos do tenant, avalia elegibilidade de cada um usando o engine de eligibility (R3), e retorna uma lista ordenada das ofertas disponíveis com score de adequação ao perfil do cliente.

Inclui: endpoint REST para listar ofertas disponíveis, algoritmo de ranking determinístico baseado no perfil financeiro, e métricas de qualidade das recomendações.

## Outcome

Operador envia `GET /v1/offers?customer_id={uuid}` e recebe lista de produtos elegíveis ordenados por relevância para aquele cliente, isolado por tenant, de forma determinística.

## Requirements

- **R4 (FR-05):** Consultar ofertas disponíveis para um cliente — lista de produtos elegíveis do tenant.
- **R4 (FR-06):** Recomendar e ordenar ofertas — ranking determinístico baseado em perfil financeiro (score, renda, segmento).
- **R4 (FR-15):** Avaliar qualidade das recomendações — métricas de cobertura e precisão da lista gerada.

## Constraints

- **C-DETERM:** Recomendação DETERMINÍSTICA — mesmas entradas produzem sempre o mesmo resultado. Nenhum LLM na geração da lista.
- **C-ELIGIB:** O motor de elegibilidade (R3) é o único árbitro de elegibilidade — não reimplementar regras aqui.
- **C-TENANT:** `tenant_id` apenas de `get_tenant_id()`, jamais do corpo da requisição.
- **C-BASE:** Todos os modelos de domínio estendem `TenantBase`.
- **C-STATELESS:** Sem tabela `recommendation_results` no MVP — stateless, resultado calculado na hora.

## Done when

- `GET /v1/offers?customer_id={uuid}` retorna lista de produtos elegíveis ordenados por score.
- Testes automatizados cobrem: listagem com múltiplos produtos, ranking correto, tenant isolation, cliente sem produtos elegíveis.
- `make test`, `make lint`, `make typecheck` passam sem erros.
- PR aberto em `develop` com CI verde.

## Boundaries

- Não persiste o resultado da recomendação — stateless por design.
- Não avalia elegibilidade — delega ao engine de Eligibility (R3).
- Não exibe detalhes do produto — Product Catalog (R2) é a fonte.
- Não toma decisões via LLM — AI Assistant (R7) pode usar este endpoint como ferramenta.
- Não registra impressões/cliques — Offer Management (R5).

## References

- [initiative-finoffer-mvp.md](_bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md) — R4, FR-05, FR-06, FR-15
- [epic-eligibility.md](../epic-eligibility/epic-eligibility.md) — engine de eligibility (C-ELIGIB)
- [epic-product-catalog.md](../epic-product-catalog/epic-product-catalog.md) — `EligibilityRules` schema
- [AGENTS.md](/home/user/AGENTS.md) — restrições determinismo e multitenancy

## Notes

- O scaffolding (`models.py`, `schemas.py`, `service.py`, `router.py`) existe como stubs em `src/finoffer/modules/recommendation/`.
- O router já está registrado em `main.py` em `/v1/offers`.
- O engine de eligibility está em `src/finoffer/modules/eligibility/engine.py` — importar e reutilizar.
- Ranking: score de adequação calculado como função determinística dos critérios passados (ex: margem de renda, margem de score, segmento exato).
