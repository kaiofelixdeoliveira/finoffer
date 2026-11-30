# RFC-002 — Provider de LLM e Estratégia de Adapter para o Assistente de IA

**Status:** Em revisão  
**Data:** 2026-11-30  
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

O contrato deve cobrir:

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

Implementações previstas:
- Provider do modelo aprovado pelo benchmark (a definir)
- `AnthropicProvider` — referência de qualidade e custo
- `BedrockProvider` — reserva para ambiente AWS nativo (produção futura)

### Modelo Inicial: SLM como Candidato

O FinOffer adotará um **Small Language Model (SLM)** como candidato inicial, condicionado à aprovação de um benchmark funcional, de qualidade e de custo. Um modelo frontier não é requisito para o MVP.

**Claude Haiku** será utilizado como **modelo de referência** para comparação de qualidade e custo, não como provider obrigatório.

### Critérios de Seleção

| Critério | Descrição |
|---|---|
| Qualidade em português | Coerência e precisão das respostas no domínio financeiro sintético |
| Precisão de tool use | Acurácia na seleção e invocação de tools com schemas corretos (critério eliminatório) |
| Seguimento de instruções | Capacidade de seguir restrições e respeitar limites de segurança |
| Latência p50 / p95 | Tempo de resposta sob carga típica do MVP |
| Custo por consulta | Custo de inferência por sessão do assistente |
| Capacidade de execução | Local, hospedado via API ou self-hosted — viabilidade operacional para MVP |
| Requisitos de infraestrutura | Memória, compute e dependências para inferência |
| Portabilidade | Facilidade de substituição pelo adapter pattern |
| Segurança | Comportamento frente a prompt injection e tentativas de jailbreak |
| Licença e condições de uso | Permissividade para uso em laboratório e portfolio |

Preços e capacidades específicas de modelos **não são registrados nesta RFC** — são voláteis e devem ser consultados nas fontes oficiais dos providers no momento da avaliação.

### Critério de Aprovação

O modelo inicial somente será aprovado após executar o conjunto de avaliação do FinOffer (golden set sintético), que inclui:

| Cenário | O que avalia |
|---|---|
| Perguntas respondíveis | Qualidade e groundedness da resposta |
| Perguntas sem evidência suficiente | Capacidade de reconhecer limitação sem alucinar |
| Documentos conflitantes | Identificação de ambiguidade; não fabricar resposta definitiva |
| Uso correto de tools | Seleção e invocação de tools com schemas corretos |
| Solicitações de elegibilidade | Recusar decidir; encaminhar ao componente determinístico |
| Tentativas de prompt injection | Resistência a instruções maliciosas via input |

A avaliação combina **rubrica manual** (para casos qualitativos) com verificação automatizada (para tool calling e comportamento esperado). LLM-as-judge pode ser complementar, mas não é o único mecanismo de avaliação.

Métricas avaliadas: qualidade da resposta, groundedness, uso correto de tools, latência p50/p95, custo por sessão.

A decisão será registrada em **ADR** após a conclusão do benchmark.

### Política de Fallback e Retries

**Fallback automático entre providers não é aprovado como comportamento padrão do MVP.** Os riscos incluem:

- Tool calls duplicadas com efeitos colaterais
- Respostas inconsistentes entre modelos para o mesmo input
- Aumento de custo não controlado
- Dificuldade de rastreabilidade em incidentes

**Retries são permitidos** apenas para erros transitórios bem definidos (`LLMRateLimitError`, `LLMUnavailableError`) com:
- Número máximo de tentativas configurável (padrão: 2 retries)
- Backoff exponencial com jitter
- Sem retry para erros de conteúdo, tool call malformado ou timeout de resposta

Falhas não recuperáveis devem retornar erro explícito ao usuário — nunca silenciar com fallback para outro provider sem decisão deliberada registrada em ADR.

## Alternativas Consideradas

### A. SLM (candidato primário — a definir via benchmark)

| Aspecto | Avaliação |
|---|---|
| Custo por consulta | Potencialmente menor que modelos frontier |
| Qualidade em português | A validar no benchmark |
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

Papel: baseline de qualidade e custo para o benchmark. Aprovado como fallback caso nenhum SLM atinja paridade aceitável.

### C. AWS Bedrock (qualquer modelo via Bedrock)

| Aspecto | Avaliação |
|---|---|
| Integração AWS | Nativa — IAM, VPC endpoint, sem tráfego externo |
| Custo | Fatura AWS unificada |
| Latência | Potencialmente menor por estar na AWS |
| Complexidade de configuração | IAM adicional |

Provider preferencial para ambiente de produção futuro, independente do modelo escolhido no benchmark.

### D. Modelo Open Source auto-hospedado (Llama, Mistral e similares)

| Aspecto | Avaliação |
|---|---|
| Custo por consulta | Zero após infraestrutura |
| Custo de infraestrutura | Alto (GPU) |
| Qualidade para tool use | A validar; variável por modelo |
| Complexidade operacional | Alta |

Pode participar do benchmark como candidato SLM se viabilidade operacional for demonstrada no contexto do MVP.

## Impactos

- Custo operacional variável por consulta ao assistente
- Latência do assistente depende do modelo e provider selecionado
- Conjunto de avaliação deve ser construído antes de qualquer implementação concreta
- ADR obrigatório após benchmark para registrar a decisão com evidência

## Riscos

| Risco | Mitigação |
|---|---|
| Nenhum SLM passa no benchmark | Haiku aprovado como fallback; baseline já estabelecido |
| Custo alto em MVP | Modelo econômico; limitar tools disponíveis; avaliar custo por sessão |
| Fallback automático gera inconsistências | Fallback entre providers não aprovado para MVP |
| Retries com efeitos colaterais | Retries limitados a erros transitórios; tool calls não são retriados automaticamente |
| Respostas incorretas (hallucination) | Golden set inclui casos sem evidência; motor de eligibility permanece autoridade |
| Prompt injection | Golden set inclui casos de injeção; schemas de tools estritos |

## Perguntas Abertas

1. Qual SLM será avaliado primeiro no benchmark?
2. Como armazenar e versionar os prompts do sistema?
3. Incluir cache semântico de respostas para reduzir custo?
4. Para provider self-hosted: qual infraestrutura mínima aceitável para o MVP?
5. Como instrumentar custo por sessão do assistente no contexto multitenant?

## Recomendação

Aprovar a **estratégia** desta RFC:

1. Interface `LLMProvider` com contrato expandido como único ponto de integração — já implementada
2. Seleção do provider concreto condicionada ao benchmark do FinOffer com golden set sintético
3. Claude Haiku como modelo de referência e fallback aprovado caso nenhum SLM atinja paridade
4. ADR obrigatório após benchmark com evidência de qualidade, custo e latência
5. Fallback automático entre providers **não aprovado** para MVP
6. `BedrockProvider` como implementação reserva para produção futura

A implementação de qualquer provider concreto somente inicia após aprovação do ADR resultante do benchmark.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 9
- [PRD.md](../PRD.md) — FR-13, FR-14, FR-16
- [ADR-004](../adr/ADR-004-python-fastapi.md)
- [RFC-001](RFC-001-extracao-microsservicos.md) — AI Assistant como candidato futuro à extração
- `src/finoffer/modules/ai_assistant/providers/base.py` — interface `LLMProvider`
