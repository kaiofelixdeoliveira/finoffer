# RFC-007 — Contrato do endpoint GET /v1/offers

**Status:** Proposta  
**Data:** 2026-12-28  
**Autores:** Time de Engenharia FinOffer (rascunho gerado a partir do código existente)  
**Revisores:** —

> Esta RFC documenta um contrato que já está em produção no código (merge sem RFC prévia). Ela descreve o comportamento atual e registra as lacunas encontradas. Não muda o comportamento. Só deve virar "Aceita" depois de revisão humana, e as questões da seção 9 precisam de decisão.

---

## 1. Contexto

`GET /v1/offers` retorna as ofertas elegíveis de um cliente, ordenadas por score. É o caminho de recomendação previsto em FR-05 e FR-06 e no fluxo da seção 4 de `docs/ARCHITECTURE.md`. O módulo `recommendation` já o implementa (`src/finoffer/modules/recommendation/`), e ele é reutilizado pelo assistente de IA como tool `list_offers` (ADR-016).

O endpoint é uma API pública do monólito, por isso a mudança de contrato exige RFC (ADR-011 / AGENTS.md).

## 2. Problema

Hoje o contrato existe apenas no código e nos testes (`tests/modules/recommendation/`). Consumidores externos e o assistente dependem de campos e regras que não estão documentados em um lugar único. Duas regras não estão definidas: a ordem de empates e a forma como os produtos inelegíveis são tratados.

## 3. Objetivos

1. Documentar o contrato atual (requisição, resposta, erros e regras de ordenação).
2. Explicitar as garantias que os consumidores podem contar.
3. Registrar as lacunas, para decisão separada.

## 4. Não objetivos

- Não altera o endpoint, o schema ou a ordenação.
- Não define paginação. Ela não existe hoje e fica como questão aberta.
- Não define autenticação além do header de tenant já usado no MVP (ADR-010).

## 5. Contrato

### 5.1 Requisição

`GET /v1/offers?customer_id={uuid}`

| Parte | Origem | Obrigatório | Regra |
|---|---|---|---|
| `customer_id` | query string | sim | UUID válido. Inválido retorna 422. |
| `X-Tenant-Id` | header | sim | Vem de `get_tenant_id()` (AGENTS.md). Nunca de query nem de body. |

### 5.2 Resposta 200

```json
{
  "customer_id": "uuid",
  "total_products": 3,
  "eligible_count": 1,
  "coverage_ratio": 0.333,
  "offers": [
    {
      "product_id": "uuid",
      "product_name": "string",
      "product_tipo": "string",
      "eligible": true,
      "score": 0.0,
      "criteria": [ { "rule": "string", "passed": true, "detail": "..." } ]
    }
  ]
}
```

| Campo | Significado |
|---|---|
| `total_products` | Número de produtos do tenant, elegíveis ou não. |
| `eligible_count` | Número de itens em `offers`. |
| `coverage_ratio` | `eligible_count / total_products`, ou `0.0` quando não há produtos. |
| `offers[].eligible` | Sempre `true` nesta versão (ver 5.4). |
| `offers[].score` | Score do ranker (seção 5.3). |
| `offers[].criteria` | Resultado de cada critério do motor de elegibilidade. Inclui o `detail` do motor. |

### 5.3 Regras de ordenação e score

- Apenas ofertas elegíveis entram em `offers`.
- A lista é ordenada por `score` decrescente (`ranker.rank_offers`).
- O score é determinístico: a mesma entrada produz o mesmo valor (`ranker.compute_score`, que usa `score_credito` e `renda_mensal` do cliente e as regras do produto).

### 5.4 Produtos inelegíveis

Produtos inelegíveis **não aparecem em `offers`**. Eles contam apenas em `total_products`. Por isso `offers[].eligible` é sempre `true`. O campo existe para o consumidor e para o formato compartilhado com o assistente, não como sinal de filtragem.

### 5.5 Erros

| Status | Quando | Corpo |
|---|---|---|
| 401 | Header `X-Tenant-Id` ausente | `{"detail": "Tenant context required"}` |
| 400 | `X-Tenant-Id` com formato inválido | `{"detail": "Invalid tenant ID format"}` |
| 404 | Cliente não existe no tenant | `{"detail": "Customer not found"}` |
| 422 | `customer_id` ausente ou inválido | Erro de validação do FastAPI |

O cliente de outro tenant retorna 404, não 403. Isso evita revelar a existência de identificadores entre tenants.

### 5.6 Observabilidade

- `recommendation_requests` é incrementado a cada requisição atendida.
- `offers_served` soma os itens retornados. Resposta vazia soma zero.
- Ambos carregam o atributo de tenant (`tenant_attributes`).

## 6. Garantias para consumidores

1. Todas as ofertas retornadas são elegíveis pelo motor determinístico (ADR-009 / AGENTS.md: elegibilidade não depende de LLM).
2. A ordenação é por score decrescente.
3. Nenhum dado de outro tenant é retornado, nem como contagem.

## 7. Lacunas encontradas

1. **Empates de score sem critério de desempate.** `items.sort` é estável, mas a ordem de entrada vem de `select(Product)` sem `ORDER BY`. Duas chamadas podem trazer ofertas com mesmo score em ordem diferente. O assistente depende dessa ordem ao aplicar o limite de 5 ofertas (ADR-016).
2. **`criteria[].detail` é exposto na API pública.** O ADR-016 proíbe que o `detail` do motor chegue ao modelo, mas o endpoint público o retorna. Os dois consumidores têm regras diferentes e isso precisa ser decidido.
3. **Sem paginação.** Com muitos produtos por tenant, a resposta cresce sem limite.
4. **`eligible` é constante.** O campo não transmite informação. Pode ser mantido por compatibilidade ou removido em versão futura.

## 8. Compatibilidade

Esta RFC não altera o contrato. Qualquer mudança nos itens da seção 7 é breaking para consumidores externos e exige versão nova do endpoint ou campo aditivo, a ser decidido em RFC própria.

## 9. Questões em aberto

1. Qual critério de desempate usar? Sugestão: `score` decrescente, depois `product_id` crescente. Precisa de decisão.
2. O `detail` dos critérios deve continuar na API pública? Se não, quais consumidores precisam dele?
3. Paginação entra no MVP ou fica para depois?
4. `eligible` deve ser removido ou mantido?

## 10. Referências

- `src/finoffer/modules/recommendation/router.py`, `service.py`, `ranker.py`, `schemas.py`
- `tests/modules/recommendation/test_recommendation.py`, `test_rec02_hardening.py`
- ADR-003 (multitenancy), ADR-009 (adapter LLM), ADR-010 (autenticação MVP), ADR-016 (catálogo de tools)
