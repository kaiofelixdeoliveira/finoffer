# RFC-006 — Contrato público do chat do Assistente de IA

**Status:** Aceita  
**Aprovação:** 2026-12-12, pelo dono do projeto (pedido explícito para aceitar)  
**Data:** 2026-12-12

---

## Contexto

O `POST /v1/assistant/chat` está registrado em `main.py` como placeholder (`router.py`). Mudança no contrato público exige RFC (AGENTS.md). Este RFC define o contrato mínimo para o AIA-06 e não cria nenhuma implementação.

## Proposta

**Requisição** (`POST /v1/assistant/chat`, header `X-Tenant-Id` via `get_tenant_id()`):

```json
{ "session_id": "uuid opcional", "message": "texto, máx. 2000 caracteres" }
```

`tenant_id` nunca vem do corpo (C-TENANT). O corpo com campo `tenant_id` é rejeitado pelo schema.

**Resposta** (200):

```json
{
  "session_id": "uuid",
  "answer": "texto",
  "citations": [{ "document_id": "uuid", "excerpt_id": "uuid" }],
  "limitations": ["no_evidence" | "eligibility_request" | "financial_decision"],
  "request_id": "uuid"
}
```

- `limitations` explicita recusa e encaminhamento ao motor determinístico (ADR-009).
- `request_id` segue ADR-012 e também vai no header `X-Request-Id`.
- Erros: 401 sem tenant, 422 de schema, 503 se o provider estiver indisponível (erro normalizado, sem fallback).

**Sessão:** no MVP, sem histórico persistido. `session_id` só agrupa turnos em memória do cliente. Persistência de histórico fica para RFC posterior.

## Impactos

- Nenhum provider concreto é chamado por este contrato até o ADR-013 ter evidência anexada.
- Documentação OpenAPI gerada pelo FastAPI reflete o schema.

## Perguntas em aberto

1. Histórico de sessão deve ser persistido no MVP ou fica para depois?
2. Limite de 2000 caracteres está bom?
3. Citações devem expor trecho de texto ou só IDs?
