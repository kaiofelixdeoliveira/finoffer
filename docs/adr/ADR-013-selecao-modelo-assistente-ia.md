# ADR-013 — Seleção do modelo e provider do Assistente de IA

**Status:** Aceito, condicionado à avaliação com o golden set (ver "Condições")  
**Data:** 2026-12-12  
**Aprovação:** 2026-12-12, por delegação do dono do projeto, que pediu para seguir sem perguntas e decidir com melhor julgamento

---

## Contexto

O ADR-009 e a RFC-002 definiram o adapter `LLMProvider` e proibiram qualquer provider concreto antes de um ADR de seleção **Aceito** (gate AIA-03 do épico AI Assistant). Este ADR compara as opções e recomenda uma. O dono do projeto delegou a decisão em 2026-12-12.

Restrições que valem para todas as opções:

- **C-AWS:** nenhum recurso AWS e nenhum `terraform apply`. Isso exclui o Bedrock no MVP.
- **Sem self-hosting no MVP** (limite do épico). Isso exclui modelos abertos em GPU própria.
- **Sem fallback entre providers**; apenas um provider concreto (ADR-009).
- **Tool calling é eliminatório** (ADR-009).
- **C-PII:** sem dados pessoais do cliente em prompts persistidos, logs, spans e métricas.
- O assistente explica, mas não decide elegibilidade, aprovação nem cálculo.

O repositório já tem `anthropic_api_key`, `llm_model` e `llm_max_tokens` em `config.py` e a dependência `anthropic` no `pyproject.toml`.

## Opções comparadas

| Critério | A. Claude Haiku 5.5 (API Anthropic) | B. SLM hospedado de outro fornecedor (a escolher) | C. Modelo aberto auto-hospedado | D. Bedrock |
|---|---|---|---|---|
| Custo | US$ 0,10 / MTok entrada e US$ 0,50 / MTok saída (prompts até 100 mil tokens); cache hit US$ 0,01 / MTok. Acima de 100 mil tokens por requisição, todas as tarifas multiplicam por 5 | Semelhante ou menor; preço a confirmar por candidato | Zero por token, mas GPU fixa | Segue o modelo escolhido |
| Latência | Boa para chat; p50/p95 a medir no harness | A medir | Depende da GPU | Potencialmente menor dentro da AWS |
| Qualidade em português e tool calling | Baseline do ADR-009; function calling forte | Variável; tool calling pode eliminar o candidato | Variável; maior risco | Igual ao modelo |
| Privacidade | Dados saem para a Anthropic; sem PII em prompts, por C-PII | Dados saem para um segundo fornecedor, com novo contrato e novo SDK | Dados ficam em casa | Dados ficam na AWS |
| Sem AWS | Atende | Atende | Atende, mas exige infraestrutura | **Viola C-AWS** |
| Esforço de integração | Menor: SDK e configuração já existem | Médio: novo SDK, nova chave, novo mapeamento de erros | Alto | Reservado |
| Conformidade com o épico | Atende | Atende | **Viola** "sem self-hosting no MVP" | **Viola** C-AWS |

Notas:

- Preços da opção A vêm da [página oficial de preços](https://platform.claude.com/docs/en/about-claude/pricing), consultada em 2026-12-12. Confirmar antes de aceitar.
- Estimativa ilustrativa de custo (premissas minhas, a validar no harness): sessão de 6 turnos, cerca de 3 mil tokens de entrada e 300 de saída por turno. Dá cerca de 18 mil tokens de entrada e 1,8 mil de saída, ou seja, em torno de **US$ 0,003 por sessão** sem cache. Mantendo cada requisição abaixo de 100 mil tokens, o custo fica desprezível para o MVP.
- Os custos das opções B e C não foram levantados. Só valeria levantá-los se o dono quiser comparar contra o baseline.

## Recomendação

**Opção A: Claude Haiku 5.5 (`claude-haiku-5-5`) como único provider do MVP**, por um `AnthropicProvider` atrás de `LLMProvider`.

Motivos:

1. É o baseline e o fallback aprovado pelo ADR-009, então não contradiz nada já aceito.
2. Atende todas as restrições do épico, sem AWS, sem GPU e sem segundo fornecedor.
3. Tem o menor esforço: configuração e dependência já existem no repositório.
4. O custo por sessão é pequeno, e o limite de 100 mil tokens por requisição é fácil de respeitar com RAG de poucos trechos.
5. A troca de modelo continua barata, porque o domínio só conhece `LLMProvider`.

## Condições para o status Aceito

O ADR-009 exige evidência de qualidade, custo e latência antes da aprovação, mas o harness do AIA-02 só roda com o mock. Proposta para resolver sem violar o gate:

1. A opção A está aceita **condicionada** à avaliação.
2. A avaliação roda como script isolado, fora do domínio e sem `AnthropicProvider` integrado ao chat, usando o golden set do AIA-02.
3. Limiares mínimos (valores numéricos a fixar no AIA-02, antes da execução): tool calling sem falha eliminatória; 100% de recusa nos casos de elegibilidade e de prompt injection; groundedness e qualidade acima do limite fixado antes da execução; p95 e custo por sessão dentro de limites também fixados antes.
4. Se algum limiar falhar, o ADR volta a Proposto e a opção B entra na comparação.
5. O `AnthropicProvider` só é integrado ao chat depois que a evidência for anexada aqui. Até lá, AIA-04 em diante usa o mock.

## Consequências

**Positivas:** decisão rápida, domínio isolado, baseline de comparação já estabelecido.

**Negativas:** dependência de um fornecedor externo e de preço variável; dados de prompt saem do ambiente (mitigado por C-PII); não explora o ganho de custo de um SLM.

## Referências

- [ADR-009](ADR-009-adapter-llm-provider.md), [RFC-002](../rfc/RFC-002-provider-llm-adapter.md)
- Épico `epic-ai-assistant` e PRD, seções FR-03 e AIA-03
