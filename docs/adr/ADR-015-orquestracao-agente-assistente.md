# ADR-015 — Orquestração do agente do Assistente de IA

**Status:** Aceito  
**Aprovação:** 2026-12-12, pelo dono do projeto (pedido explícito para aceitar)  
**Data:** 2026-12-12

---

## Contexto

O RFC-002 e o ADR-009 falam em "LangGraph agent", e `pyproject.toml` já declara `langgraph>=0.2`. O AIA-05 e o AIA-06 precisam decidir como o agente seleciona tools, recebe o resultado e decide quando parar. Nenhum código de orquestração existe ainda.

## Opções

| Critério | A. LangGraph | B. Loop manual sobre `LLMProvider` | C. SDK de agentes de um provider |
|---|---|---|---|
| Acoplamento | Mais uma dependência, mas o domínio só vê `LLMProvider` (ADR-009) | Sem dependência nova | Acopla ao provider, viola ADR-009 |
| Controle de fluxo auditável | Grafo explícito, testável com mock | Explícito, mas a gente implementa tudo | Opaco |
| Limite de iterações e idempotência | Configurável no grafo | Implementado por nós | Depende do SDK |
| Custo de manutenção | Atualizações do LangGraph | Código próprio | Depende do fornecedor |

## Decisão proposta

Opção **B, loop manual sobre `LLMProvider`**, com limite de iterações e registro das chamadas de tool. Motivo: o fluxo do MVP é curto (uma pergunta, poucas tools, sem estado longo), e o ADR-009 quer o domínio isolado de SDKs. Se o fluxo crescer, LangGraph pode ser reavaliado por um ADR novo. Remover a dependência `langgraph` do `pyproject.toml` só com este ADR aceito.

## Consequências

- Nenhuma dependência nova.
- Idempotência de tools com efeito colateral fica responsabilidade do nosso código (ADR-009).
- A dependência `langgraph` declarada hoje fica sem uso até decisão.

## Perguntas em aberto

1. Aceitar a remoção de `langgraph` do `pyproject.toml`?
2. Limite de iterações por pergunta: sugiro 4; confirmar.
