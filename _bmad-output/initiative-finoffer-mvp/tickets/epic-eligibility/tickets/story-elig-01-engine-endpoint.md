---
id: 1
type: story
title: "Engine de elegibilidade + endpoint REST"
parent: epic-eligibility
covers: ["R3"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/epic-eligibility.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/prd-epic-eligibility/prd-epic-eligibility.md
after: []
hitl: false
risk: low
refined: true
unknown: ""
---

# ELIG-01 — Engine de elegibilidade + endpoint REST

## Description

Implementa o módulo Eligibility completo: schemas de request/response, funções puras de avaliação por critério (`rules.py`), engine que agrega os critérios (`engine.py`), serviço que busca Customer + Product e chama o engine (`service.py`), e router que expõe `POST /v1/eligibility/evaluate`.

Stateless por design — sem escrita em banco, sem LLM, sem I/O externo.

## Verify

`POST /v1/eligibility/evaluate` com cliente elegível retorna `eligible: true` com todos os critérios passando; com cliente não-elegível retorna `eligible: false` com o critério correto como `passed: false`; `customer_id` de outro tenant retorna 404; `product_id` de outro tenant retorna 404; regra `None` = critério ausente = `passed: true`; `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Avaliar elegibilidade** (R3 / FR-01)
   **Given** operador envia `POST /v1/eligibility/evaluate` com `customer_id` e `product_id` válidos do mesmo tenant
   **When** cliente e produto existem no tenant e as regras do produto estão preenchidas
   **Then** sistema retorna 200 OK com `eligible: true/false` e lista `criteria` com status de cada regra

2. **Critério score_minimo** (R3 / FR-04)
   **Given** produto com `score_minimo: 500`
   **When** cliente tem `score_credito: 750`
   **Then** `criteria` inclui `{"rule": "score_minimo", "passed": true, "detail": "score 750 >= 500"}`
   **And** quando `score_credito: 400`, `passed: false`

3. **Critério renda_minima** (R3 / FR-04)
   **Given** produto com `renda_minima: 3000.00`
   **When** cliente tem `renda_mensal: Decimal("5000.00")`
   **Then** `criteria` inclui `passed: true`
   **And** engine converte `Decimal → float` antes da comparação (nunca `float → Decimal`)

4. **Critério segmentos_permitidos** (R3 / FR-04)
   **Given** produto com `segmentos_permitidos: ["varejo", "premium"]`
   **When** cliente tem `segmento: "premium"`
   **Then** `passed: true`
   **And** quando `segmento: "pme"`, `passed: false`

5. **Critério historico_excluido** (R3 / FR-04)
   **Given** produto com `historico_excluido: [uuid-A]`
   **When** cliente tem `historico_produtos: [uuid-A]`
   **Then** `passed: false`
   **And** quando `historico_produtos` não contém uuid-A, `passed: true`

6. **Regra None = sem restrição** (R3 / FR-04)
   **Given** produto com todos os campos de `eligibility_rules` como `None`
   **When** operador avalia qualquer cliente
   **Then** todos os critérios retornam `passed: true` e `eligible: true`

7. **Isolamento de tenant — customer** (R3 / FR-02)
   **Given** operador envia `customer_id` que pertence a outro tenant
   **When** query filtra por `customer_id AND tenant_id`
   **Then** sistema retorna 404 sem revelar existência do recurso

8. **Isolamento de tenant — product** (R3 / FR-02)
   **Given** operador envia `product_id` que pertence a outro tenant
   **When** query filtra por `product_id AND tenant_id`
   **Then** sistema retorna 404 sem revelar existência do recurso

9. **Tenant ausente** (R3 / FR-05)
   **Given** operador envia requisição sem cabeçalho `X-Tenant-Id`
   **When** `get_tenant_id()` falha
   **Then** sistema retorna 401 Unauthorized

10. **Input inválido** (R3 / FR-05)
    **Given** operador envia `customer_id` ou `product_id` que não é UUID válido
    **When** validação Pydantic falha
    **Then** sistema retorna 422 Unprocessable Entity

11. **Determinismo** (R3 / FR-03)
    **Given** mesmas entradas (`customer_id`, `product_id`, tenant)
    **When** avaliação executada múltiplas vezes
    **Then** resultado idêntico em todas as execuções; nenhum side effect externo

12. **Cobertura de testes** (R3 / NFR-02)
    **Given** suite de testes em `tests/unit/test_eligibility_*.py`
    **When** `make test` executa
    **Then** testes cobrem todos os critérios (pass + fail), tenant isolation, regra None

## Constraints

- `tenant_id` nunca do request body — apenas de `get_tenant_id()` (AGENTS.md)
- Elegibilidade DETERMINÍSTICA e LLM-INDEPENDENT (AGENTS.md)
- Sem escrita em banco durante avaliação — read-only
- `renda_mensal` (Decimal) → `float` antes de comparar com `renda_minima` (float)
- Alembic usa `DATABASE_URL_SYNC` (psycopg2) — `models.py` provavelmente vazio; se houver model, não usar `postgresql+asyncpg://`
- `extra = "ignore"` nos schemas Pydantic

## Boundaries

- Sem persistência de resultado — stateless
- Sem tabela `eligibility_results` nesta story
- Não modifica Customer nem Product
- AI Assistant não entra aqui

## References

- epic — `_bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/epic-eligibility.md`
- prd — `_bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/prd-epic-eligibility/prd-epic-eligibility.md` (FR-01 a FR-05)

## Notes

- `rules.py`: uma função pura por critério (`evaluate_score`, `evaluate_renda`, `evaluate_segmento`, `evaluate_historico`). Cada retorna `CriterionResult(rule, passed, detail)`.
- `engine.py`: recebe `Customer` + `EligibilityRules`, chama cada função de `rules.py`, agrega em `EligibilityResult`.
- `service.py`: busca Customer e Product com queries async SQLAlchemy filtradas por `tenant_id`, extrai `EligibilityRules` do JSON do produto, chama engine.
- `router.py`: valida `EvaluateRequest`, chama service, devolve `EvaluationResponse`.
- `models.py`: pode ficar vazio (nenhum ORM novo necessário) ou conter apenas enums.
- O scaffolding já existe como TODOs — substituir sem criar novos arquivos.
