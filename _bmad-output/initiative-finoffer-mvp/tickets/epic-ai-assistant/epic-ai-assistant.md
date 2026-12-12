---
type: epic
id: 8
title: "AI Assistant"
parent: initiative-finoffer-mvp
covers: ["R7"]
after: [7]
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - docs/PRD.md
  - docs/adr/ADR-009-adapter-llm-provider.md
  - docs/rfc/RFC-002-provider-llm-adapter.md
companions:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-ai-assistant/prd-epic-ai-assistant/prd-epic-ai-assistant.md
refined: false
status: draft
risk: high
---

# Epic: AI Assistant

## Description

Assistente de IA que **explica, mas não decide**. Responde em linguagem natural sobre a documentação de produtos do tenant (RAG, FR-13), usa ferramentas controladas que delegam aos serviços determinísticos existentes (FR-14) e tem a qualidade das respostas medida por um golden set versionado (FR-16).

## Outcome

Um cliente do tenant pergunta sobre produtos e recebe resposta fundamentada na documentação do próprio tenant, com recusa explícita quando não há evidência e quando a pergunta pede decisão de elegibilidade, aprovação ou cálculo financeiro. A qualidade é medida e reproduzível. Toda chamada ao LLM passa pela interface `LLMProvider`.

## Requirements

- **R7 (FR-13):** Consultar documentação de produtos por linguagem natural (RAG), isolada por tenant.
- **R7 (FR-14):** Utilizar ferramentas controladas, com schemas estritos, sobre os serviços determinísticos.
- **R7 (FR-16):** Avaliar a qualidade das respostas com golden set sintético versionado (ADR-009).

## Constraints

- **C-NOPROVIDER:** Nenhum provider LLM concreto (nem SDK Anthropic/Bedrock no domínio) antes da avaliação técnica concluída e de um ADR de seleção **Aceito** (ADR-009, AGENTS.md). Até lá: interface `LLMProvider`, tipos, erros e mocks.
- **C-GATE:** As stories que dependem de decisão arquitetural nova (vector store, orquestração, contrato público do chat) só começam com o ADR/RFC correspondente **Aceito** (ADR-011).
- **C-NODECIDE:** O assistente não decide elegibilidade, não aprova propostas e não faz cálculos financeiros (INV-03).
- **C-TENANT:** `tenant_id` só de `get_tenant_id()`; índice e recuperação do RAG isolados por tenant.
- **C-TOOLS:** Tools com schema estrito; as com efeito colateral exigem idempotência; nunca recebem `tenant_id` do modelo.
- **C-RETRY:** Retries só para `LLMRateLimitError` e `LLMUnavailableError`, no máximo 2, com backoff e jitter. Sem fallback entre providers.
- **C-PII:** Sem dados pessoais do cliente em prompts persistidos, logs, spans e métricas.
- **C-AWS:** Nenhum recurso AWS e nenhum `terraform apply`.
- **C-NOAUDITROUTER:** O módulo `audit` continua sem router.

## Done when

- `LLMProvider` com tipos, erros normalizados e mock determinístico, sem SDK de provider no domínio.
- Golden set versionado e harness de avaliação rodando offline com o mock.
- ADR de seleção do modelo registrado e Aceito **por decisão do dono do projeto** antes de qualquer provider concreto.
- RAG, tools e chat implementados sobre as decisões aceitas, com testes de isolamento de tenant, recusa de decisão financeira e prompt injection.
- `make test`, `make lint`, `make typecheck` verdes; PRs em `develop` com CI verde.

## Boundaries

- Sem provider concreto antes do ADR; sem fallback entre providers; sem `BedrockProvider` (reservado).
- Sem decisão de elegibilidade, aprovação ou cálculo pelo assistente.
- Sem infraestrutura AWS, sem autenticação de usuário final além do ADR-010.
- Sem cache semântico e sem self-hosting no MVP (perguntas abertas da RFC-002).

## References

- [ADR-009](docs/adr/ADR-009-adapter-llm-provider.md), [RFC-002](docs/rfc/RFC-002-provider-llm-adapter.md)
- [ADR-012](docs/adr/ADR-012-correlacao-de-requisicao.md) — `request_id` nos logs e spans do assistente
- [RFC-005](docs/rfc/RFC-005-eventos-de-auditoria.md) — auditoria, se tools tiverem efeito colateral
