# RFC-002 — Provider de LLM e Estratégia de Adapter para o Assistente de IA

**Status:** Em revisão  
**Data:** 2026-11-30  
**Autor:** FinOffer Engineering

---

## Contexto

O FinOffer inclui um assistente de IA (AI Assistant) implementado com LangGraph. O assistente utiliza um modelo de linguagem para responder perguntas sobre produtos financeiros sintéticos e invocar tools controladas.

A escolha do provider de LLM impacta: custo por consulta, latência, qualidade das respostas em português, suporte a function calling e portabilidade da solução.

O domínio exige que a integração seja feita via **adapter**, isolando completamente o domínio do provedor. Esta RFC define a estratégia concreta de implementação do adapter, os critérios de seleção do provider inicial e o processo de aprovação baseado em benchmark.

**Escopo do Assistente de IA:**
O assistente responde perguntas sobre produtos financeiros sintéticos, gera respostas fundamentadas e solicita tools autorizadas. O assistente **não** decide elegibilidade, aprova propostas nem realiza cálculos financeiros — essas responsabilidades pertencem a componentes determinísticos do sistema.

## Problema

- Qual modelo/provider adotar inicialmente, considerando custo e qualidade?
- Como implementar o adapter para permitir troca sem acoplamento ao domínio?
- Como avaliar e aprovar o modelo de forma sistemática antes de colocá-lo em uso?

## Proposta

### Adapter de LLM

A interface `LLMProvider` é o único ponto de integração entre o LangGraph agent e qualquer provider concreto. Já implementada em `src/finoffer/modules/ai_assistant/providers/base.py`:

```python
class LLMProvider(Protocol):
    async def complete(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> LLMResponse: ...
```

O LangGraph agent usa exclusivamente esta interface. A implementação concreta é selecionada por configuração de ambiente — sem alteração de código de domínio, regras de negócio ou definição de tools.

Implementações previstas:
- `SLMProvider` — provider do modelo selecionado pelo benchmark (a definir)
- `AnthropicProvider` — referência de qualidade e custo
- `BedrockProvider` — reserva para ambiente AWS nativo (produção futura)

### Estratégia de Seleção: SLM como Candidato Inicial

O FinOffer adotará um **Small Language Model (SLM)** como candidato inicial para o Assistente de IA, condicionado à aprovação de um benchmark funcional, de qualidade e de custo.

A escolha de um SLM busca reduzir o custo por consulta e permitir experimentação controlada no MVP. O modelo será responsável por interpretar perguntas sobre produtos financeiros sintéticos, gerar respostas fundamentadas e invocar tools autorizadas.

**Claude Haiku** (`claude-haiku-5-5`) será utilizado como **modelo de referência** para comparação de qualidade e custo, não como provider obrigatório.

### Critérios de Seleção

A seleção do modelo será baseada em avaliação comparativa, considerando:

| Critério | Descrição |
|---|---|
| Qualidade em português | Coerência e precisão das respostas no domínio financeiro sintético |
| Precisão de tool use | Acurácia na seleção e invocação de tools com schemas corretos |
| Seguimento de instruções | Capacidade de seguir restrições e respeitar limites de segurança |
| Latência p50 / p95 | Tempo de resposta sob carga típica do MVP |
| Custo por consulta | Custo de inferência por sessão do assistente |
| Licença e condições de uso | Permissividade para uso em laboratório e portfolio |
| Requisitos de infraestrutura | Memória e compute necessários para inferência |

### Critério de Aprovação

O modelo inicial somente será aprovado após executar o conjunto de avaliação do FinOffer, que inclui:

- Perguntas respondíveis com base na documentação de produtos
- Perguntas sem evidência suficiente no catálogo (o modelo deve reconhecer limitação)
- Documentos conflitantes (o modelo deve identificar ambiguidade)
- Cenários de uso correto de tools
- Tentativas de prompt injection

A escolha do modelo será registrada em **ADR** após a conclusão do benchmark.

## Alternativas Consideradas

### A. SLM (candidato primário — a definir via benchmark)

| Aspecto | Avaliação |
|---|---|
| Custo por consulta | Potencialmente menor que modelos frontier |
| Qualidade em português | A validar no benchmark |
| Suporte a tool use | Variável por modelo — critério eliminatório |
| Infraestrutura | Pode requerer GPU para self-hosting ou API de terceiros |

Candidatos a avaliar: modelos compactos da Anthropic, OpenAI, Mistral, Google e outros com suporte a function calling e bom desempenho em português.

### B. Claude Haiku (modelo de referência)

| Aspecto | Avaliação |
|---|---|
| Function calling | Excelente |
| Qualidade em português | Alta |
| Custo | ~$0.25/1M tokens input, ~$1.25/1M tokens output |
| Latência | Adequada para MVP |
| Risco | Dependência de provider externo; custo variável |

Papel: referência de baseline de qualidade e custo para o benchmark. Pode ser aprovado como provider inicial caso nenhum SLM atinja paridade aceitável.

### C. AWS Bedrock (Claude via Bedrock)

| Aspecto | Avaliação |
|---|---|
| Integração AWS | Nativa — IAM, VPC endpoint |
| Custo | Similar ao direto, fatura AWS unificada |
| Latência | Potencialmente menor por estar na AWS |
| Complexidade de configuração | IAM adicional |

Consideração: provider preferencial para ambiente de produção futuro, independente do modelo escolhido no benchmark.

### D. Modelo Open Source auto-hospedado (Llama, Mistral)

| Aspecto | Avaliação |
|---|---|
| Custo por consulta | Zero após infraestrutura |
| Custo de infraestrutura | Alto (GPU) |
| Qualidade para tool use | A validar; historicamente inferior a modelos frontier |
| Complexidade operacional | Alta |

Pode participar do benchmark como candidato SLM se viabilidade operacional for demonstrada.

## Impactos

- Custo operacional variável por consulta ao assistente
- Latência do assistente depende do modelo e provider selecionado
- Necessidade de conjunto de avaliação antes de qualquer implementação concreta
- ADR obrigatório após benchmark para registrar a decisão com evidência

## Riscos

| Risco | Mitigação |
|---|---|
| Nenhum SLM passa no benchmark | Haiku aprovado como fallback; baseline já estabelecido |
| Custo alto em MVP | Modelo econômico; limitar tools disponíveis; avaliar custo por sessão |
| Provider indisponível | Adapter permite troca sem alteração de domínio |
| Respostas incorretas (hallucination) | Avaliação automatizada; tools com schemas estritos; Eligibility nunca delega ao LLM |
| Prompt injection | Validação de inputs; monitoring; conjunto de avaliação inclui casos de injeção |

## Perguntas Abertas

1. Qual SLM será avaliado primeiro no benchmark?
2. Qual estratégia de avaliação automatizada das respostas? (LLM-as-judge, golden set, rubrica manual?)
3. Como armazenar e versionar os prompts do sistema?
4. Incluir cache de respostas (semantic cache) para reduzir custo?
5. Para provider self-hosted: qual infraestrutura mínima aceitável para o MVP?

## Recomendação

Aprovar a **estratégia** desta RFC:

1. Interface `LLMProvider` como único contrato de adapter — já implementada
2. Seleção do provider concreto condicionada ao benchmark do FinOffer
3. Claude Haiku como modelo de referência e fallback aprovado caso nenhum SLM atinja paridade
4. ADR obrigatório após benchmark com evidência de qualidade e custo
5. `BedrockProvider` como implementação reserva para produção futura (qualquer modelo aprovado)

A implementação de qualquer `*Provider` concreto somente inicia após aprovação do ADR resultante do benchmark.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 9
- [PRD.md](../PRD.md) — FR-13, FR-14, FR-16
- [ADR-004](../adr/ADR-004-python-fastapi.md)
- `src/finoffer/modules/ai_assistant/providers/base.py` — interface `LLMProvider`
