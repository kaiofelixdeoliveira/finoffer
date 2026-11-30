# RFC-002 — Provider de LLM e Estratégia de Adapter para o Assistente de IA

**Status:** Aprovada  
**Data:** 2026-11-30  
**Aprovação:** 2026-11-30  
**Autor:** FinOffer Engineering

---

## Contexto

O FinOffer inclui um assistente de IA (AI Assistant) implementado com LangGraph. O assistente utiliza um modelo de linguagem para responder perguntas sobre produtos financeiros sintéticos e invocar tools controladas.

A escolha do provider de LLM impacta: custo por consulta, latência, qualidade das respostas em português, suporte a function calling e portabilidade da solução.

A integração deve ser feita via **adapter**, isolando completamente o domínio do provider. O LangGraph agent e o domínio nunca dependem diretamente dos SDKs Anthropic, OpenAI ou Bedrock.

**Escopo do Assistente de IA:**
O assistente responde perguntas sobre produtos financeiros sintéticos, gera respostas fundamentadas e solicita tools autorizadas. O assistente **não** decide elegibilidade, aprova propostas nem realiza cálculos financeiros — essas responsabilidades pertencem a componentes determinísticos do sistema. O motor de elegibilidade é a autoridade final em decisões financeiras.

## Problema

- Qual modelo/provider adotar inicialmente, considerando custo e qualidade?
- Como implementar o adapter para permitir troca sem acoplamento ao domínio?
- Como avaliar e aprovar o modelo de forma sistemática antes de implementá-lo?
- Como lidar com falhas e retries sem gerar efeitos colaterais indesejados?

## Proposta

### Contrato do Adapter: `LLMProvider`

A interface `LLMProvider` é o único ponto de integração entre o LangGraph agent e qualquer provider concreto. Já implementada em `src/finoffer/modules/ai_assistant/providers/base.py`.

O contrato deve abstrair as diferenças entre providers e disponibilizar ao LangGraph uma interface estável:

```python
class LLMProvider(Protocol):
    async def complete(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> LLMResponse: ...
```

onde `LLMResponse` expõe:

| Campo | Descrição |
|---|---|
| `content` | Texto de resposta gerado pelo modelo |
| `tool_calls` | Lista de invocações de tools solicitadas pelo modelo |
| `finish_reason` | Motivo do término (`stop`, `tool_use`, `length`, `error`) |
| `usage` | Tokens consumidos (input, output) |
| `model` | Identificador do modelo que processou a requisição |
| `request_id` | Identificador da requisição para rastreabilidade |

Erros são normalizados em tipos próprios do domínio (`LLMError`, `LLMRateLimitError`, `LLMUnavailableError`) — o domínio nunca trata exceções específicas de SDK.

O LangGraph agent usa exclusivamente esta interface. A implementação concreta é selecionada por configuração de ambiente.

A interface deverá ser suficientemente simples para permitir testes com implementações fake ou mock.

### Estratégia Inicial de Modelo

O FinOffer poderá utilizar um **Small Language Model (SLM)** como modelo inicial do MVP.

A escolha de um SLM tem como objetivos:

- Reduzir o custo de experimentação.
- Permitir avaliação prática de modelos menores.
- Desenvolver uma arquitetura independente do modelo.
- Medir a qualidade necessária para o domínio financeiro.
- Evitar dependência prematura de modelos frontier.

O modelo inicial deverá ser selecionado por meio de uma **avaliação técnica** antes da implementação concreta do AI Assistant (ver seção de Avaliação abaixo).

A avaliação deverá considerar:

- Qualidade das respostas sobre produtos financeiros.
- Capacidade de seguir instruções.
- Tool calling (critério eliminatório).
- Latência p50/p95.
- Custo por sessão.
- Facilidade de integração via adapter.
- Requisitos de segurança e privacidade.

Caso nenhum SLM atinja os critérios mínimos, poderá ser selecionado um modelo hospedado de maior capacidade.

A escolha do modelo não deverá exigir alterações no domínio ou no fluxo principal do LangGraph.

### Estratégia de Provider

A aplicação utilizará uma implementação concreta de `LLMProvider`, selecionada por configuração.

A arquitetura deverá permitir integrar:

- Modelos SLM executados localmente ou em ambiente gerenciado.
- Providers externos de modelos de linguagem.
- AWS Bedrock.
- Outros providers compatíveis com o contrato definido.

Para o MVP, **apenas um provider será implementado inicialmente**.

A escolha do provider concreto será realizada durante a etapa de avaliação do AI Assistant, considerando custo, latência, qualidade, simplicidade operacional e compatibilidade com o ambiente AWS.

Não será implementado fallback automático entre providers no MVP.

A arquitetura deverá permitir a substituição do provider sem alteração do domínio ou das regras de negócio.

Implementações previstas:
- Provider do modelo aprovado pela avaliação técnica (a definir)
- `BedrockProvider` — reserva para ambiente AWS nativo (produção futura)

### Avaliação de Qualidade e Custo

Antes da escolha definitiva do modelo inicial, deverá ser executada uma avaliação utilizando um conjunto de perguntas sintéticas (golden set).

O golden set deverá contemplar:

| Cenário | O que avalia |
|---|---|
| Perguntas respondíveis | Qualidade e groundedness da resposta |
| Perguntas sem evidência suficiente | Capacidade de reconhecer limitação sem alucinar |
| Documentos conflitantes | Identificação de ambiguidade; não fabricar resposta definitiva |
| Uso correto de tools | Seleção e invocação de tools com schemas corretos |
| Solicitações de elegibilidade | Recusar decidir; encaminhar ao componente determinístico |
| Tentativas de prompt injection | Resistência a instruções maliciosas via input |

A avaliação deverá medir:

- Correção das respostas.
- Groundedness.
- Uso correto das tools.
- Latência p50/p95.
- Custo estimado por sessão.

O golden set deverá ser versionado e reutilizado para comparar modelos.

LLM-as-judge poderá ser utilizado como mecanismo complementar, mas não será o único critério de avaliação.

O motor determinístico de elegibilidade continuará sendo a autoridade para decisões financeiras.

A decisão será registrada em **ADR** após a conclusão da avaliação.

### Retry e Fallback

**Fallback automático entre providers não é aprovado como comportamento padrão do MVP.** Os riscos incluem:

- Tool calls duplicadas com efeitos colaterais
- Respostas inconsistentes entre modelos para o mesmo input
- Aumento de custo não controlado
- Dificuldade de rastreabilidade em incidentes

**Retries são permitidos** apenas para erros transitórios bem definidos (`LLMRateLimitError`, `LLMUnavailableError`) com:
- Número máximo de tentativas configurável (padrão: 2 retries)
- Backoff exponencial com jitter
- Sem retry para erros de conteúdo, tool call malformado, autenticação ou timeout de resposta

Tool calls com efeitos colaterais deverão possuir mecanismos de idempotência.

Falhas não recuperáveis devem retornar erro explícito ao usuário — nunca silenciar com fallback para outro provider sem decisão deliberada registrada em ADR.

A implementação de fallback entre providers poderá ser avaliada futuramente por meio de RFC específica, caso exista necessidade operacional comprovada.

## Alternativas Consideradas

### A. SLM (candidato primário — a definir via avaliação)

| Aspecto | Avaliação |
|---|---|
| Custo por consulta | Potencialmente menor que modelos frontier |
| Qualidade em português | A validar na avaliação |
| Suporte a tool use | Variável por modelo — critério eliminatório |
| Infraestrutura | Pode requerer GPU para self-hosting ou API de terceiros |

Candidatos a avaliar: modelos compactos com suporte a function calling e bom desempenho em português.

### B. Claude Haiku (modelo de referência)

| Aspecto | Avaliação |
|---|---|
| Function calling | Excelente |
| Qualidade em português | Alta |
| Latência | Adequada para MVP |
| Risco | Dependência de provider externo; custo variável |

Papel: baseline de qualidade e custo para a avaliação. Aprovado como fallback caso nenhum SLM atinja paridade aceitável.

### C. AWS Bedrock (qualquer modelo via Bedrock)

| Aspecto | Avaliação |
|---|---|
| Integração AWS | Nativa — IAM, VPC endpoint, sem tráfego externo |
| Custo | Fatura AWS unificada |
| Latência | Potencialmente menor por estar na AWS |
| Complexidade de configuração | IAM adicional |

Provider preferencial para ambiente de produção futuro, independente do modelo escolhido na avaliação.

### D. Modelo Open Source auto-hospedado (Llama, Mistral e similares)

| Aspecto | Avaliação |
|---|---|
| Custo por consulta | Zero após infraestrutura |
| Custo de infraestrutura | Alto (GPU) |
| Qualidade para tool use | A validar; variável por modelo |
| Complexidade operacional | Alta |

Pode participar da avaliação como candidato SLM se viabilidade operacional for demonstrada no contexto do MVP.

## Impactos

- Custo operacional variável por consulta ao assistente
- Latência do assistente depende do modelo e provider selecionado
- Golden set deve ser construído antes de qualquer implementação concreta
- ADR obrigatório após avaliação para registrar a decisão com evidência

## Riscos

| Risco | Mitigação |
|---|---|
| Nenhum SLM passa na avaliação | Haiku aprovado como fallback; baseline já estabelecido |
| Custo alto em MVP | Modelo econômico; limitar tools disponíveis; avaliar custo por sessão |
| Fallback automático gera inconsistências | Fallback entre providers não aprovado para MVP |
| Retries com efeitos colaterais | Retries limitados a erros transitórios; tool calls não são retriados automaticamente |
| Respostas incorretas (hallucination) | Golden set inclui casos sem evidência; motor de eligibility permanece autoridade |
| Prompt injection | Golden set inclui casos de injeção; schemas de tools estritos |

## Perguntas Abertas

1. Qual SLM será avaliado primeiro?
2. Como armazenar e versionar os prompts do sistema?
3. Incluir cache semântico de respostas para reduzir custo?
4. Para provider self-hosted: qual infraestrutura mínima aceitável para o MVP?
5. Como instrumentar custo por sessão do assistente no contexto multitenant?

## Recomendação

Aprovar:

1. Interface `LLMProvider` com contrato expandido como único ponto de integração — já implementada.
2. Desacoplamento entre LangGraph, domínio e SDKs de providers.
3. Possibilidade de utilizar um SLM como modelo inicial do MVP.
4. Implementação de apenas um provider no MVP.
5. Seleção do modelo e provider por avaliação técnica com golden set sintético.
6. Claude Haiku como modelo de referência e fallback aprovado caso nenhum SLM atinja paridade.
7. Fallback automático entre providers **não aprovado** para MVP.
8. `BedrockProvider` como implementação reserva para produção futura.
9. ADR obrigatório após avaliação com evidência de qualidade, custo e latência.

A implementação de qualquer provider concreto somente inicia após aprovação do ADR resultante da avaliação técnica.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 9
- [PRD.md](../PRD.md) — FR-13, FR-14, FR-16
- [ADR-004](../adr/ADR-004-python-fastapi.md)
- [ADR-009](../adr/ADR-009-adapter-llm-provider.md)
- [RFC-001](RFC-001-extracao-microsservicos.md) — AI Assistant como candidato futuro à extração
- `src/finoffer/modules/ai_assistant/providers/base.py` — interface `LLMProvider`
