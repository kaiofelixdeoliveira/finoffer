# RFC-002 — Provider de LLM e Estratégia de Adapter para o Assistente de IA

**Status:** Em revisão  
**Data:** 2026-11-30  
**Autor:** FinOffer Engineering

---

## Contexto

O FinOffer inclui um assistente de IA (AI Assistant) implementado com LangGraph. O assistente utiliza um modelo de linguagem para responder perguntas sobre produtos financeiros e invocar tools controladas.

A escolha do provider de LLM impacta: custo por consulta, latência, qualidade das respostas, suporte a function calling, e portabilidade da solução.

O contexto do projeto define que a integração deve ser feita via **adapter**, isolando o domínio do provedor. Esta RFC define a estratégia concreta de implementação do adapter e escolha do provider inicial.

## Problema

- Qual provider de LLM adotar inicialmente?
- Como implementar o adapter para permitir troca sem acoplamento?
- Como avaliar custo e qualidade sistematicamente?

## Proposta

### Adapter de LLM

Implementar uma interface `LLMProvider` com métodos:

```python
class LLMProvider(Protocol):
    async def complete(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> LLMResponse: ...
```

O LangGraph agent usa apenas esta interface. Cada provider é uma implementação concreta:
- `AnthropicProvider`
- `OpenAIProvider` (reserva)
- `BedrockProvider` (reserva — AWS nativo)

A troca de provider é feita via configuração de ambiente — sem alteração de código de domínio.

### Provider Inicial Recomendado: Anthropic Claude

**Justificativas:**
- Suporte robusto a function calling (tool use)
- Excelente desempenho em seguir instruções restritas
- Modelos Haiku (baixo custo) e Sonnet (qualidade/custo) disponíveis
- SDK Python oficial e bem mantido (`anthropic`)
- Alinha com o ecossistema do projeto

**Modelo inicial recomendado:** `claude-haiku-5-5` para MVP (menor custo), com capacidade de migrar para `claude-sonnet-5-5` para melhor qualidade.

## Alternativas Consideradas

### A. OpenAI GPT-4o / GPT-4o-mini

| Aspecto | Avaliação |
|---|---|
| Function calling | Excelente |
| Custo | GPT-4o-mini: baixo |
| Latência | Adequada |
| Risco | Dependência de provedor externo fora da AWS |

Consideração: pode ser provider secundário no adapter para fallback.

### B. AWS Bedrock (Claude via Bedrock)

| Aspecto | Avaliação |
|---|---|
| Integração AWS | Nativa — IAM, VPC endpoint, sem tráfego externo |
| Custo | Similar ao direto, mas com fatura AWS unificada |
| Latência | Pode ser menor por estar na AWS |
| Complexidade | Configuração de IAM adicional |

Consideração: provider preferencial para ambiente de produção futuro.

### C. Modelo Open Source auto-hospedado (Llama, Mistral)

| Aspecto | Avaliação |
|---|---|
| Custo por consulta | Zero (após infraestrutura) |
| Custo de infraestrutura | Alto (GPU) |
| Qualidade | Inferior aos modelos frontier para seguir instruções complexas |
| Complexidade | Alta |

Rejeitado para MVP.

## Impactos

- Custo operacional variável por consulta ao assistente
- Latência do assistente depende do modelo e provider
- Necessita mecanismo de avaliação de qualidade e custo por consulta

## Riscos

| Risco | Mitigação |
|---|---|
| Custo alto de LLM em MVP | Usar modelo econômico (Haiku); limitar tools disponíveis; avaliar custo por sessão |
| Provider indisponível | Adapter permite fallback para provider alternativo |
| Respostas incorretas (hallucination) | Avaliação automatizada; restrição de tools; Eligibility nunca delega ao LLM |
| Prompt injection | Validação de inputs; tools com schemas estritos; monitoring |

## Custos

- Anthropic Claude Haiku: ~$0.25/1M tokens input, ~$1.25/1M tokens output
- Para MVP de desenvolvimento com carga baixa: custo mensal estimado < $10

## Perguntas Abertas

1. Usar Anthropic direto ou via AWS Bedrock para o MVP?
   - **Recomendação:** Anthropic direto para MVP (simplicidade); migrar para Bedrock antes de produção
2. Qual estratégia de avaliação automatizada das respostas? (LLM-as-judge, golden set?)
3. Como armazenar e versionar os prompts do sistema?
4. Incluir cache de respostas (semantic cache) para reduzir custo?

## Recomendação

Aprovar:
1. Interface `LLMProvider` como contrato de adapter
2. `AnthropicProvider` como implementação inicial (Haiku para MVP)
3. `BedrockProvider` como implementação reserva para produção futura
4. Avaliação de custo e qualidade desde o primeiro sprint de AI Assistant

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 9
- [PRD.md](../PRD.md) — FR-13, FR-14, FR-16
- [ADR-004](../adr/ADR-004-python-fastapi.md)
