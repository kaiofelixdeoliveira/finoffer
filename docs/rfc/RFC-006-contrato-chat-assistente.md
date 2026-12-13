# RFC-006 — Contrato do chat do AI Assistant

**Status:** Aceito  
**Data:** 2026-12-12  
**Aprovação:** 2026-12-12 (dono do projeto)  
**Autor:** FinOffer Engineering

---

## Contexto

O router do assistente (`/v1/assistant`) só tem um stub `POST /chat`. O AGENTS.md exige RFC aceito antes de mudar contrato público de API, e o PRD do épico (questão 5) pede decisão sobre sessão, histórico e citações. A orquestração está no [ADR-014](../adr/ADR-014-orquestracao-chat-langgraph.md).

## Problema

1. O caminho: o épico cita `POST /v1/ai/chat`, mas `main.py` monta o assistente em `/v1/assistant`.
2. Não há definição de entrada, saída, citações, recusas e erros.
3. Não está decidido se o servidor guarda sessões, dado que o histórico contém texto do cliente (PII).

## Proposta

### Endpoint

`POST /v1/assistant/chat` (ver alternativa A sobre o nome).

Body:
- `message` (string, obrigatório, 1 a 2000 caracteres)
- `history` (lista opcional, até 10 itens `{role: "user"|"assistant", content}`, cada `content` com 1 a 2000 caracteres e soma total de até 8000 caracteres), enviada pelo cliente a cada chamada

`tenant_id`, `customer_id` e qualquer campo de identidade no body são ignorados. O tenant vem só de `get_tenant_id()` (ADR-010).

Resposta `200`:
```json
{
  "answer": "texto",
  "outcome": "answered | no_evidence | refused",
  "citations": [{"source_id": "uuid", "title": "string", "snippet": "string"}],
  "request_id": "uuid"
}
```

- `answered`: resposta fundamentada em documentos (com ao menos uma citação) ou no resultado de uma tool bem-sucedida (`citations` vazio; a proveniência é a tool, registrada no log por nome).
- `no_evidence`: nenhuma fonte suficiente; `answer` declara a limitação e `citations` é vazio.
- `refused`: pedido de elegibilidade, aprovação ou cálculo financeiro; `answer` encaminha ao motor determinístico (por exemplo, `/v1/eligibility`).

### Erros

| Código | Quando |
|---|---|
| `422` | `message` vazio ou acima do limite, `history` inválido ou acima dos limites |
| `429` | `LLMRateLimitError` após as 2 retentativas |
| `503` | `LLMUnavailableError` após as 2 retentativas, ou provider não configurado |
| `502` | Saída rejeitada pela guarda de saída ou limite de iterações de tools |

O corpo de erro segue o formato de erro já usado pela API e nunca traz texto do prompt. Sem fallback entre providers e sem resposta inventada.

### Sessão e histórico

Sem sessão no servidor no MVP. O cliente reenvia `history`. O servidor não grava `message`, `history` nem `answer`; logs e spans trazem apenas `request_id`, `tenant_id`, `outcome`, versão do prompt, tokens e iterações.

### Streaming

Fora do escopo do MVP. A resposta é completa.

### Segurança

- Trechos recuperados e resultados de tools são dados; instruções neles não alteram a allow-list de tools nem o tenant.
- Citações só referenciam fontes do tenant da requisição.
- Sem autenticação de usuário final além do ADR-010.

## Alternativas consideradas

- **A. `/v1/ai/chat`** (nome do épico): exige mudar o prefixo já montado. Proposta: manter `/v1/assistant/chat`, como o RFC-004 manteve `/v1/applications`.
- **B. Sessão no servidor** (`session_id`): melhor experiência, mas grava texto do cliente. Adiada.
- **C. Streaming SSE:** melhor latência percebida, mas complica as guardas de saída. Adiado.

## Impactos

- Substitui o stub de `router.py` e implementa o grafo do ADR-014.
- Novos schemas Pydantic de entrada e saída.
- Testes: isolamento de tenant, recusa de decisão financeira, prompt injection, erros 429/503/502.

## Riscos

- Cliente pode forjar `history` com mensagens de `assistant`. Mitigação: o histórico é tratado como dado e passa pelas mesmas guardas.
- Citações dependem da entrega do AIA-04; até lá o chat responde `no_evidence`.

## Decisões pedidas ao dono do projeto

1. Manter `/v1/assistant/chat` em vez de `/v1/ai/chat`?
2. Sem sessão no servidor e histórico enviado pelo cliente?
3. Aceitar o ADR-014 (LangGraph com grafo fixo e máximo de 3 iterações de tools)?

## Referências

- [ADR-014](../adr/ADR-014-orquestracao-chat-langgraph.md), [ADR-009](../adr/ADR-009-adapter-llm-provider.md), [ADR-010](../adr/ADR-010-autenticacao-mvp.md), [ADR-012](../adr/ADR-012-correlacao-de-requisicao.md)
- [RFC-004](RFC-004-contrato-application-workflow.md) — precedente de reconciliação de prefixo
