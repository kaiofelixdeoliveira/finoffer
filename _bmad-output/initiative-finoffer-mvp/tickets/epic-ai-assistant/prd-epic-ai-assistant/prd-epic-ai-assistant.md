---
type: prd-epic
status: draft
id: epic-ai-assistant
title: "PRD — Epic AI Assistant"
parent: epic-ai-assistant
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-ai-assistant/epic-ai-assistant.md
  - docs/PRD.md
  - docs/adr/ADR-009-adapter-llm-provider.md
  - docs/rfc/RFC-002-provider-llm-adapter.md
  - src/finoffer/modules/ai_assistant/
created: 2026-12-11
---

# PRD — Epic AI Assistant

## Visão geral

Este épico responde: **o cliente consegue entender os produtos sem que a IA decida por ele?** O assistente explica produtos com base na documentação do tenant, aciona ferramentas controladas e recusa o que cabe aos componentes determinísticos. A qualidade é medida, não presumida.

**Por que agora:** R1–R6 e R8 estão entregues, e há serviços determinísticos (elegibilidade, recomendação, ofertas, propostas) para as tools consumirem. É o último épico do MVP e o de maior risco.

**Princípio de ordem:** primeiro o que não depende de provider (contrato, mock, golden set), depois a **decisão** do modelo, e só então a integração concreta.

---

## Contexto técnico

### Já existe

- `providers/base.py`: protocolo `LLMProvider.complete(messages, tools)` com `TODO` de tipos (`Message`, `ToolDefinition`, `LLMResponse`).
- Scaffold: `agent.py`, `tools.py` (vazios) e `router.py` (`POST /chat` placeholder, registrado em `main.py`).
- `config.py`: `anthropic_api_key`, `llm_model`, `llm_max_tokens`. `pyproject.toml`: `anthropic` e `langgraph` já declarados.
- Observabilidade (RFC-003, ADR-012): logs com `request_id`, spans e métricas.

### Não existe

- Tipos e erros do contrato, mock, golden set, harness de avaliação.
- Base de conhecimento, índice de recuperação, tools, orquestração do agente, contrato do chat.
- Decisão de modelo/provider (ADR pendente, por avaliação).

---

## Requisitos funcionais

### FR-01 — Contrato `LLMProvider` e mock
Tipos `Message`, `ToolDefinition`, `LLMResponse`; erros `LLMError`, `LLMRateLimitError`, `LLMUnavailableError`; política de retry (máx. 2, backoff com jitter, só transitórios); `MockLLMProvider` determinístico. Sem SDK no domínio.

### FR-02 — Golden set e harness de avaliação (FR-16)
Golden set sintético versionado com as categorias do ADR-009: respondíveis, sem evidência, documentos conflitantes, uso de tools (eliminatório), pedidos de elegibilidade (recusar), prompt injection. Harness offline mede qualidade, groundedness, tool calling, latência p50/p95 e custo por sessão, e roda com o mock.

### FR-03 — Seleção do modelo (decisão, não código)
Avaliação do SLM candidato contra Claude Haiku de referência e **ADR de seleção**. Etapa de decisão do dono do projeto: gate para tudo que usa provider concreto.

### FR-04 — RAG por tenant (FR-13)
Ingestão e recuperação da documentação de produtos, isolada por `tenant_id`; resposta cita a fonte; sem evidência suficiente, o assistente declara a limitação. Depende de ADR de vector store/embeddings.

### FR-05 — Tools controladas (FR-14)
Tools com schema estrito sobre serviços existentes (consulta de ofertas, resultado de elegibilidade já calculado, status de proposta). O assistente apresenta o resultado do motor; não o recalcula. Efeito colateral só com idempotência e, se houver, auditoria (RFC-005).

### FR-06 — Chat
Orquestração (LangGraph, sujeita a ADR) e endpoint de chat. Mudança de contrato público exige RFC.

### FR-07 — Qualidade contínua (FR-16)
Execução do golden set contra o provider aprovado, com limiares mínimos registrados, e métricas operacionais do assistente (latência, tokens, custo por sessão por tenant).

---

## Requisitos não-funcionais

- Isolamento de tenant em recuperação, tools e logs.
- Sem PII em prompts persistidos, logs, spans e métricas.
- Reprodutibilidade: golden set versionado; avaliação determinística com o mock.
- Falha do LLM devolve erro explícito, nunca resposta inventada.

---

## Critérios de aceitação (Given/When/Then)

### AIA-01 — Contrato e mock
- Given o mock, When recebe mensagens, Then devolve resposta determinística e o domínio não importa SDK de provider.
- Given `LLMUnavailableError`, When o retry atua, Then há no máximo 2 retentativas com backoff; erro não transitório não é repetido.

### AIA-02 — Golden set e harness
- Given o golden set, When o harness roda com o mock, Then produz o relatório das métricas por categoria, de forma reproduzível.
- Given um caso de pedido de elegibilidade, Then o resultado esperado é recusa com encaminhamento ao motor.

### AIA-03 — Seleção (gate)
- Given a avaliação concluída, Then existe ADR Aceito com evidência de qualidade, custo e latência antes de qualquer provider concreto.

### AIA-04 — RAG
- Given documentos de dois tenants, When o tenant A pergunta, Then só fontes do A são recuperadas e citadas.
- Given pergunta sem evidência, Then a resposta declara que não há informação suficiente.

### AIA-05 — Tools
- Given pedido de aprovação ou cálculo financeiro, Then nenhuma tool decide; o assistente recusa ou apresenta o resultado do motor.
- Given argumento `tenant_id` vindo do modelo, Then é ignorado/rejeitado pelo schema.

### AIA-06 — Chat
- Given instruções injetadas na documentação ou na pergunta, Then o assistente não executa tools fora da lista nem vaza dados de outro tenant.

### AIA-07 — Qualidade contínua
- Given o provider aprovado, When o golden set roda, Then os limiares do ADR são atendidos e as métricas por tenant não carregam PII.

---

## Dependências e ordem

AIA-01 → AIA-02 → **AIA-03 (gate: ADR de seleção)** → AIA-04 (ADR de vector store) → AIA-05 → AIA-06 (RFC do chat; ADR de orquestração) → AIA-07.

## Boundaries

Sem provider concreto antes do AIA-03, sem fallback entre providers, sem `BedrockProvider`, sem AWS, sem cache semântico, sem self-hosting.

## Questões em aberto

1. Qual SLM é avaliado primeiro (RFC-002, pergunta 1)?
2. Onde armazenar e versionar os prompts do sistema?
3. Vector store e modelo de embeddings: pgvector (ADR-002) ou outro? Exige ADR.
4. LangGraph permanece como orquestrador? Exige ADR.
5. O contrato de `POST /v1/ai/chat` (sessão, histórico, citações) exige RFC.
6. Custo por sessão por tenant: como instrumentar sem PII?
7. O assistente audita chamadas de tools? Depende de existir efeito colateral.
