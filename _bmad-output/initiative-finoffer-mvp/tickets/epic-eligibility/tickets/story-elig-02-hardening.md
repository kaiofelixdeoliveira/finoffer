---
id: 2
type: story
title: "Hardening: testes de contrato, tenant isolation e determinismo"
parent: epic-eligibility
covers: ["R3"]
sources:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/epic-eligibility.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/prd-epic-eligibility/prd-epic-eligibility.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-eligibility/tickets/story-elig-01-engine-endpoint.md
after: [1]
hitl: false
risk: low
refined: true
unknown: ""
---

# ELIG-02 — Hardening: testes de contrato, tenant isolation e determinismo

## Description

Complementa ELIG-01 com testes que verificam invariantes críticos: (1) isolamento de tenant de ponta a ponta via HTTP (não apenas unit), (2) determinismo — mesmas entradas, execuções separadas, resultado idêntico, (3) contrato da API — schema do response exato, (4) cobertura de edge cases das regras de elegibilidade.

Pode incluir testes de integração leves (SQLite in-memory + TestClient, sem Docker).

## Verify

Testes de integração HTTP cobrem tenant isolation (200 vs 404 por tenant); propriedade de determinismo verificada programaticamente; contrato do response (`eligible`, `criteria[].rule/passed/detail`) verificado com assertions rígidas; edge cases cobertos (todos os critérios como None, `historico_excluido` vazia, `segmentos_permitidos` vazia); `make test`, `make lint`, `make typecheck` passam.

## Requirements

1. **Tenant isolation via HTTP** (NFR-02)
   **Given** dois tenants com clientes e produtos distintos
   **When** tenant-A tenta avaliar com `customer_id` do tenant-B (via TestClient HTTP)
   **Then** sistema retorna 404 sem vazar dados do tenant-B
   **And** tenant-A avaliando seus próprios recursos retorna 200

2. **Determinismo programático** (NFR-01)
   **Given** `customer_id` e `product_id` válidos do mesmo tenant
   **When** `POST /v1/eligibility/evaluate` executado 3× seguidas com os mesmos inputs
   **Then** todos os 3 responses são byte-idênticos (mesmos `eligible`, mesmos `criteria`, mesma `detail`)

3. **Contrato do response** (NFR-02)
   **Given** avaliação bem-sucedida
   **When** response analisado
   **Then** contém exatamente os campos: `eligible` (bool), `customer_id` (uuid), `product_id` (uuid), `criteria` (list)
   **And** cada item de `criteria` contém: `rule` (str), `passed` (bool), `detail` (str)
   **And** `criteria` contém exatamente 4 itens (um por regra): `score_minimo`, `renda_minima`, `segmentos_permitidos`, `historico_excluido`

4. **Edge case: todos os critérios None** (NFR-02)
   **Given** produto com `eligibility_rules: {}` (todos None)
   **When** avaliado com qualquer cliente
   **Then** `eligible: true`, todos os 4 critérios com `passed: true`

5. **Edge case: listas vazias** (NFR-02)
   **Given** produto com `segmentos_permitidos: []` ou `historico_excluido: []`
   **When** avaliado
   **Then** `segmentos_permitidos: []` → qualquer segmento falha (lista vazia não é None)
   **And** `historico_excluido: []` → nenhum produto incompatível → `passed: true`

6. **Edge case: score exatamente no limite** (NFR-02)
   **Given** produto com `score_minimo: 500` e cliente com `score_credito: 500`
   **When** avaliado
   **Then** `passed: true` (limite é inclusivo: `>=`)

7. **Typecheck mypy strict** (NFR-03)
   **Given** módulo eligibility implementado
   **When** `make typecheck` executa
   **Then** zero erros mypy em `src/finoffer/modules/eligibility/`

8. **Sem I/O externo nas funções de rules.py** (NFR-01)
   **Given** `rules.py` importado isoladamente
   **When** qualquer função de avaliação chamada com inputs válidos
   **Then** sem chamadas a banco, rede, cache ou LLM (verificável por inspeção estática / mocking total)

## Constraints

- Testes de integração HTTP usam `TestClient` + SQLite in-memory (mesmo padrão de CUST-02 / PROD-02)
- Nenhum teste chama LLM real
- Determinismo verificado sem mocks adicionais — o engine não tem estado

## References

- story anterior — `story-elig-01-engine-endpoint.md`
- epic — `epic-eligibility.md`
- prd — `prd-epic-eligibility.md` (NFR-01, NFR-02, NFR-03)

## Notes

- Edge case `segmentos_permitidos: []`: semanticamente "nenhum segmento aceito" → `passed: false` para qualquer segmento. Distinto de `None` ("sem restrição").
- Usar `TEST_TENANT_ID` e `OTHER_TENANT_ID` já definidos em `tests/conftest.py`.
- Determinismo test: chamar o endpoint 3× em sequência no mesmo test, comparar responses com `==`.
