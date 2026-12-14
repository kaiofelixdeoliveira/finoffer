# ADR-016 — Catálogo de tools do Assistente de IA (somente leitura)

**Status:** Aceito  
**Data:** 2026-12-13  
**Aprovação:** 2026-12-14, pelo dono do projeto (pedido explícito para aceitar)  

---

## Contexto

O AIA-05 (FR-14) exige que o assistente use ferramentas controladas. As tools chamam serviços de outros módulos (recomendação, elegibilidade, workflow de propostas). AGENTS.md exige ADR aceito para contratos entre módulos, e o ADR-015 cobre só a orquestração, não o catálogo de tools.

## Decisão proposta

1. **Somente leitura no MVP.** Nenhuma tool com efeito colateral (criar proposta, alterar cliente, registrar interação). Isso dispensa idempotência e auditoria nesta fase.
2. **Três tools, cada uma chamando um serviço determinístico existente:**
   - `list_offers(customer_id)` → `recommendation.service.get_offers`
   - `check_eligibility(customer_id, product_id)` → `eligibility.service.evaluate_eligibility`. O assistente apresenta o resultado do motor; não recalcula nem decide.
   - `get_application_status(application_id)` → `application_workflow.service.get_application`, devolvendo só o status.
3. **`tenant_id` nunca vem do modelo.** Ele é injetado pelo runtime a partir de `get_tenant_id()`. Argumentos com `tenant_id` são rejeitados pelo schema.
4. **Schemas estritos** (`additionalProperties: false`), com UUIDs obrigatórios. Respostas sem PII além do necessário para a pergunta (sem CPF, renda ou score bruto).
5. **Limite de iterações** no loop do ADR-015 (sugestão: 4 chamadas por pergunta).

## Consequências

- O assistente passa a depender de três funções de serviço de outros módulos. Mudança nessas assinaturas exige revisão deste ADR.
- Tools de escrita ficam fora. Qualquer tool com efeito colateral exige ADR próprio, idempotência e registro em auditoria (RFC-005).

## Perguntas em aberto

1. `check_eligibility` deve devolver o motivo de recusa ou só o resultado? Sugiro devolver o motivo já produzido pelo motor, sem reinterpretação.
2. A lista de ofertas deve ser limitada em quantidade para o contexto do LLM? Sugiro top 5.
