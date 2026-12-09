---
type: epic
id: 3
title: "Eligibility"
parent: initiative-finoffer-mvp
covers: ["R3"]
after: []
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - docs/ARCHITECTURE.md
companions:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/prd-epic-eligibility/prd-epic-eligibility.md
refined: false
status: done
risk: medium
---

# Epic: Eligibility

## Description

Motor de avaliação de elegibilidade determinístico: dado um cliente e um produto, determina se o cliente é elegível com base nas regras estruturadas (`eligibility_rules`) do produto. A avaliação é feita inteiramente em processo, sem envolvimento de LLM, e o resultado é reproduzível — mesmas entradas sempre produzem o mesmo resultado.

Inclui: modelo de resultado de elegibilidade (ORM + schemas), engine de regras, serviço de orquestração, endpoint REST e testes de isolamento de tenant.

## Outcome

Operador envia `POST /v1/eligibility/evaluate` com `customer_id` e `product_id`; o sistema retorna `eligible: true/false` com os critérios que passaram e os que falharam, isolado por tenant, de forma determinística.

## Requirements

- **R3 (FR-04):** Avaliação determinística de elegibilidade — independente de LLM. Mesmas entradas produzem sempre o mesmo resultado. Nenhum side-effect externo durante a avaliação.
- Isolamento de tenant: cliente e produto do mesmo tenant; retorna 404 se pertencerem a tenants distintos.
- Resultado estruturado: `eligible` (bool) + `criteria` (lista dos critérios avaliados com status pass/fail).
- Regras avaliadas: `score_minimo`, `renda_minima`, `segmentos_permitidos`, `historico_excluido`.
- Regra ausente = sem restrição para aquele critério (todos passam por default).

## Constraints

- **C-DETERM:** Elegibilidade é DETERMINÍSTICA e LLM-INDEPENDENT — side effects ou non-determinismo em `src/finoffer/modules/eligibility/` são defeitos (AGENTS.md).
- **C-AI:** O módulo AI Assistant NÃO decide elegibilidade — responsabilidade exclusiva deste módulo.
- **C-TENANT:** `tenant_id` apenas de `get_tenant_id()`, jamais do corpo da requisição.
- **C-BASE:** Todos os modelos de domínio estendem `TenantBase`.
- **C-ALEMBIC:** Alembic usa `DATABASE_URL_SYNC` (psycopg2), nunca `postgresql+asyncpg://`.

## Done when

- `POST /v1/eligibility/evaluate` retorna resultado correto para todos os critérios de `EligibilityRules`.
- Testes automatizados cobrem: avaliação positiva, negativa por cada critério, tenant isolation, regra ausente = sem restrição.
- `make test`, `make lint`, `make typecheck` passam sem erros.
- PR aberto em `develop` com CI verde.

## Boundaries

- Não persiste o resultado da avaliação — stateless por design (persistência de resultados = Recommendation ou Application Workflow).
- Não rankeia ou sugere produtos — Recommendation (R4).
- Não avalia LLM fit — AI Assistant (R7).
- Não modifica `eligibility_rules` — Product Catalog (R2).
- Não modifica dados do cliente — Customer (R1).

## References

- [initiative-finoffer-mvp.md](_bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md) — R3, FR-04
- [epic-product-catalog.md](../epic-product-catalog/epic-product-catalog.md) — `EligibilityRules` schema (OQ-1 fechada)
- [AGENTS.md](/home/user/AGENTS.md) — restrição determinismo eligibility

## Notes

- `EligibilityRules` já está definido e aceito em `src/finoffer/modules/product_catalog/schemas.py` — sem breaking change.
- O scaffolding (`engine.py`, `rules.py`, `schemas.py`, `models.py`) já existe como stubs em `src/finoffer/modules/eligibility/`.
- O router já está registrado em `main.py` (`/v1/eligibility`).
- AUDIT-INC-03: `renda_mensal` é `Decimal` no Customer mas `renda_minima` é `float` em `EligibilityRules` — o engine deve converter explicitamente para evitar erros de comparação.
