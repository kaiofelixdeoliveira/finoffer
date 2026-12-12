# ADR-014 — Orquestração do chat do AI Assistant com LangGraph

**Status:** Aceito  
**Data:** 2026-12-12  
**Aprovação:** 2026-12-12 (dono do projeto)

---

## Contexto

O PRD do épico AI Assistant (questão em aberto 4) pergunta se o LangGraph permanece como orquestrador do chat. O ADR-009 e a RFC-002 já citam o LangGraph e `pyproject.toml` já o declara, mas nenhum ADR decide o formato do grafo, os limites do laço de tools e como RAG (AIA-04) e tools (AIA-05) se encaixam. A story AIA-06 (chat) depende dessa decisão (C-GATE, ADR-011).

Restrições herdadas: o assistente explica, mas não decide (INV-03); toda chamada ao LLM passa por `LLMProvider` (ADR-009); retry só para `LLMRateLimitError` e `LLMUnavailableError`, máximo 2, sem fallback entre providers; `tenant_id` só de `get_tenant_id()`; sem PII em prompts persistidos, logs, spans e métricas; sem AWS.

## Decisão

1. **LangGraph permanece** como orquestrador, usado só dentro do módulo `ai_assistant`. O router depende de uma porta `ChatOrchestrator.run(request, ctx) -> ChatResult`, não do LangGraph, para que testes e uma eventual troca de framework não toquem a API.
2. **Grafo mínimo e determinístico no desenho**, com estes nós:
   - `guard_input`: valida tamanho e formato da pergunta; marca pedidos de decisão financeira para recusa.
   - `retrieve`: chama a porta `Retriever` (AIA-04) com o `tenant_id` do contexto. Sem evidência e sem tools registradas, o fluxo segue para a resposta de limitação, sem chamar o modelo; havendo tools, o modelo ainda pode responder com resultados de tools.
   - `model`: chama `LLMProvider.complete` com a política de retry do AIA-01.
   - `tools`: executa só tools da allow-list registrada, via porta `ToolRegistry` (AIA-05). Máximo de **3 iterações** modelo↔tools por requisição; ao exceder, devolve erro explícito.
   - `guard_output`: exige citações quando houve recuperação e rejeita saída que afirme decisão de elegibilidade, aprovação ou cálculo feita pelo modelo; resultados do motor determinístico obtidos por tools podem ser apresentados.
3. **Segurança no código, não no prompt.** A allow-list de tools, o `tenant_id` e o limite de iterações são aplicados pelo nó `tools`. O `tenant_id` é injetado a partir de `get_tenant_id()` e nunca aceito como argumento do modelo. Trechos recuperados e resultados de tools entram no prompt como **dados delimitados**, nunca como instruções do sistema.
4. **Sem estado persistido no servidor.** O estado do grafo vive só durante a requisição. Sem checkpointer, sem memória de longo prazo no MVP: o histórico, se houver, vem do cliente (ver RFC-006) e não é gravado.
5. **Prompts versionados no repositório**, em `src/finoffer/modules/ai_assistant/prompts/` (arquivos de texto com versão no nome), e a versão usada vai no log e na span.
6. **Portas com implementação nula** enquanto AIA-04 e AIA-05 não existirem: `Retriever` sem fontes e `ToolRegistry` vazio. O chat funciona e é testado com o `MockLLMProvider`.
7. **Observabilidade.** Logs e spans com `request_id` (ADR-012), `tenant_id`, versão do prompt, contagem de tokens e iterações. Nunca o texto da pergunta ou da resposta.
8. **Falha do LLM** devolve erro explícito (RFC-006), nunca resposta inventada. Sem fallback entre providers.

## Alternativas consideradas

- **Laço próprio sem LangGraph:** menos dependência, mas o ADR-009 e o PRD já assumem LangGraph, e o grafo explícito facilita testar cada nó. Rejeitada.
- **Agente ReAct pré-pronto do LangGraph:** menos código, mas o controle da allow-list, dos limites e das guardas fica menos explícito. Rejeitada.
- **Checkpointer com Postgres:** habilita conversas persistentes, mas grava texto do cliente (PII). Adiada para depois do MVP.

## Consequências

**Positivas:** nós pequenos e testáveis isoladamente; testes de prompt injection e de isolamento de tenant atuam em pontos claros; AIA-04 e AIA-05 plugam sem mudar o grafo.

**Negativas:** o grafo fixo limita fluxos mais autônomos; versões do LangGraph podem mudar a API, mitigado pela porta `ChatOrchestrator`.

## Referências

- [ADR-009](ADR-009-adapter-llm-provider.md), [RFC-002](../rfc/RFC-002-provider-llm-adapter.md)
- [ADR-012](ADR-012-correlacao-de-requisicao.md) — `request_id`
- [RFC-006](../rfc/RFC-006-contrato-chat-assistente.md) — contrato do chat
