# ADR-009 — Estratégia de Adapter e Seleção de Modelo para o Assistente de IA

**Status:** Aceito  
**Data:** 2026-11-30

---

## Contexto

O FinOffer inclui um módulo de AI Assistant implementado com LangGraph. O assistente utiliza um modelo de linguagem para responder perguntas sobre produtos financeiros sintéticos e invocar tools controladas.

A RFC-002 definiu a arquitetura de adapter, a estratégia de seleção do modelo inicial e as regras de operação do assistente.

## Decisão

Adotar a estratégia de adapter e as diretrizes de seleção de modelo definidas na RFC-002.

**Contrato arquitetural:**

- A interface `LLMProvider` (em `src/finoffer/modules/ai_assistant/providers/base.py`) é o único ponto de integração entre o LangGraph agent e qualquer provider concreto.
- O LangGraph agent e o domínio nunca dependem diretamente dos SDKs Anthropic, OpenAI ou Bedrock.
- Erros são normalizados em tipos próprios do domínio (`LLMError`, `LLMRateLimitError`, `LLMUnavailableError`).
- A implementação concreta é selecionada por configuração de ambiente.

**Estratégia de modelo:**

- Um Small Language Model (SLM) será avaliado como candidato inicial antes da implementação concreta do AI Assistant.
- Claude Haiku é o modelo de referência para comparação de qualidade e custo.
- Caso nenhum SLM atinja os critérios mínimos, Claude Haiku será utilizado como fallback aprovado.
- A escolha do modelo concreto será registrada em ADR específico após a avaliação técnica.

**Avaliação obrigatória antes da implementação:**

O modelo inicial somente será aprovado após executar o golden set sintético do FinOffer, que inclui:
- Perguntas respondíveis (qualidade e groundedness).
- Perguntas sem evidência suficiente (reconhecimento de limitação).
- Documentos conflitantes (identificação de ambiguidade).
- Uso correto de tools (critério eliminatório).
- Solicitações de elegibilidade (recusar; encaminhar ao componente determinístico).
- Tentativas de prompt injection (resistência).

Métricas avaliadas: qualidade, groundedness, tool calling, latência p50/p95, custo por sessão.

**Operação do assistente:**

- O assistente não decide elegibilidade, não aprova propostas e não realiza cálculos financeiros. O motor determinístico de elegibilidade é a autoridade final.
- Fallback automático entre providers **não aprovado** para o MVP.
- Retries permitidos apenas para erros transitórios (`LLMRateLimitError`, `LLMUnavailableError`), máximo de 2 tentativas, com backoff exponencial e jitter.
- Tool calls com efeitos colaterais devem possuir mecanismos de idempotência.

**Implementação no MVP:**

- Apenas um provider concreto será implementado.
- `BedrockProvider` está reservado para produção futura.
- Nenhum provider concreto será implementado antes da aprovação do ADR resultante da avaliação técnica.

## Consequências

**Positivas:**
- Domínio isolado de SDKs externos; troca de provider sem alteração de regras de negócio.
- Avaliação sistemática antes de qualquer implementação reduz risco de acoplamento prematuro.
- SLM como candidato inicial reduz custo de experimentação.

**Negativas / Restrições:**
- Nenhuma implementação concreta de provider antes do ADR de avaliação.
- Fallback entre providers exigirá RFC específica e evidência operacional.

## Referências

- [ADR-004](ADR-004-python-fastapi.md) — FastAPI e Python como stack base
- [RFC-002](../rfc/RFC-002-provider-llm-adapter.md) — Estratégia completa de adapter e seleção de modelo
- [RFC-001](../rfc/RFC-001-extracao-microsservicos.md) — AI Assistant como candidato futuro à extração
- `src/finoffer/modules/ai_assistant/providers/base.py` — interface `LLMProvider`
