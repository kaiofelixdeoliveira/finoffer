# RFC-001 — Critérios e Processo de Extração de Módulos para Microsserviços

**Status:** Em revisão  
**Data:** 2026-11-30  
**Autor:** FinOffer Engineering

---

## Contexto

O FinOffer inicia com arquitetura de monólito modular (ADR-001). Módulos possuem responsabilidades bem definidas e interfaces explícitas.

Microsserviços são uma possibilidade evolutiva, não uma obrigação arquitetural. O monólito modular pode permanecer como arquitetura definitiva caso continue atendendo aos requisitos do sistema. Nenhuma extração está planejada para o MVP.

Sem critérios formais, existe o risco de extrações prematuras (aumentando complexidade sem benefício) ou tardias (criando acoplamento que torna a extração custosa). Esta RFC define quando e como propor uma extração de forma justificada.

## Problema

- Quando é justificável extrair um módulo como microsserviço?
- Como evitar extração prematura por modismo ou preferência pessoal?
- Como garantir que a extração, quando necessária, seja feita de forma controlada?

## Proposta

### Princípio

Atingir um critério de extração **permite propor uma RFC de extração**, mas não garante sua aprovação automática. A análise deve sempre considerar o custo de distribuir o sistema em relação ao benefício esperado. Extração sem justificativa clara é rejeitada.

### Critérios de Extração

Uma extração somente pode ser proposta via RFC quando pelo menos um dos critérios abaixo for demonstrado com evidência concreta:

| Critério | Evidência Necessária |
|---|---|
| Escalabilidade independente | Módulo tem carga de CPU/memória/IO significativamente diferente e precisa escalar separadamente — comprovado por métricas de observabilidade |
| Ownership de dados | Módulo tem dados que não devem ser acessados diretamente por outros módulos (apenas via API/evento); acoplamento atual documentado |
| Isolamento operacional | Falha no módulo impacta o resto do sistema de forma inaceitável; incidentes documentados ou análise de blast radius |
| Deploy independente | Módulo tem ciclo de release diferente por equipe ou cadência; conflitos de deploy documentados |
| Limite de domínio claro | Módulo possui linguagem ubíqua, contratos e times distintos; mapeamento de domínio documentado |
| Requisito de confiabilidade | Módulo tem SLA diferenciado que justifica isolamento; requisito formal registrado |
| Gargalo comprovado | Módulo é gargalo mensurável do sistema com evidência de profiling ou traces |
| Custo operacional | Módulo tem perfil de custo (ex: inferência de LLM, processamento intensivo) que justifica escala e billing independentes |
| Acoplamento excessivo | Acoplamento do módulo com outros cria dívida técnica que impede evolução independente; análise de dependências documentada |

A RFC de extração deve demonstrar que o **benefício líquido** da extração — considerando ganhos de escala, isolamento ou velocidade de desenvolvimento — supera o custo de operar um serviço distribuído adicional.

### Custos da Distribuição

Toda proposta de extração deve reconhecer os custos introduzidos:

- Latência de rede entre serviços
- Novo pipeline de CI/CD e repositório (ou monorepo estruturado)
- Novo serviço ECS com configuração de rede, IAM e observabilidade
- Gestão de versão de contratos de API e eventos
- Testes de contrato (contract testing)
- Complexidade operacional adicional (logs distribuídos, tracing, alertas)

### Processo de Extração

1. **Evidência do problema** — métricas, incidentes ou análise documentada que justificam a proposta
2. **RFC de extração** — descreve o critério atingido, o benefício líquido esperado e o plano
3. **Análise de custo-benefício** — comparação explícita entre manter no monólito e extrair
4. **Contratos de API e eventos** — definição dos contratos públicos do novo serviço
5. **Ownership de dados** — estratégia de migração de dados e isolamento de schema
6. **Estratégia de migração** — Strangler Fig é a abordagem recomendada quando aplicável; outros padrões são aceitos com justificativa
7. **Plano de rollback** — como reverter caso a extração cause regressão
8. **Migração gradual** — feature flag ou roteamento progressivo de tráfego
9. **Testes de contrato** — validação da compatibilidade entre serviços antes do corte
10. **Descomissionamento** — remoção do módulo original após estabilização do novo serviço

#### Sobre Shadow Mode

Shadow mode é adequado para operações de **leitura e comparação de resultados** — o serviço novo recebe o mesmo tráfego de leitura que o original e os resultados são comparados sem efeito no estado do sistema.

Shadow mode **não é apropriado** para operações com efeitos colaterais, como criação de propostas, publicação de eventos SQS ou alterações de estado persistente. Duplicar essas operações pode gerar inconsistências de dados, cobranças duplicadas ou violações de idempotência.

#### Sobre Strangler Fig

Strangler Fig é a estratégia recomendada para extrações onde o módulo tem tráfego ativo e o corte abrupto é arriscado. Não é obrigatório em todos os casos — extrações de módulos sem tráfego de produção ou com contratos bem definidos podem usar abordagens mais diretas.

## Candidato Futuro: AI Assistant

O módulo `ai_assistant` é um candidato natural à extração futura, pelos seguintes fatores:

- Perfil de latência diferente dos demais módulos (inferência de LLM)
- Consumo variável de tokens e custo de inferência independente
- Possível necessidade de escalabilidade independente sob carga de consultas
- Dependência de providers ou modelos externos com ciclo de evolução distinto
- Perfil técnico que pode exigir runtime ou infraestrutura especializada

**Importante:** A utilização de um SLM ou provider externo via adapter não exige, por si só, a extração do módulo para um microsserviço. O adapter pattern permite trocar o modelo sem alteração de domínio dentro do monólito. A extração somente se justifica se um dos critérios acima for atingido com evidência.

Nenhuma decisão de extração do `ai_assistant` está tomada. Se e quando for proposta, deverá seguir o processo desta RFC.

## Alternativas Consideradas

**A. Sem critérios formais (extração por julgamento)**
- Risco de extração prematura ou baseada em preferência pessoal
- Rejeitado

**B. Critérios quantitativos rígidos (ex: > X req/s)**
- Difícil de calibrar sem dados de produção
- Pode ser usado como insumo, mas não como único critério
- Não adotado como único mecanismo

**C. Manter monólito permanentemente**
- Opção legítima caso os módulos permaneçam bem delimitados e os critérios nunca sejam atingidos
- Não rejeitado — o monólito modular pode ser a arquitetura definitiva do FinOffer

## Impactos

- Aumenta complexidade operacional (mais serviços, mais pipelines)
- Adiciona latência de rede entre serviços extraídos
- Requer gestão de versão de contratos
- Permite escala e deploy independentes quando necessário

## Riscos

| Risco | Mitigação |
|---|---|
| Extração prematura | Critério formal obrigatório; análise de custo-benefício na RFC |
| Shadow mode com efeitos colaterais | Restrito a operações de leitura por esta RFC |
| Strangler Fig inapropriado | Não obrigatório; abordagem alternativa aceita com justificativa |
| Drift de contratos | Testes de contrato obrigatórios antes do corte |
| Extração sem rollback | Plano de rollback obrigatório no processo |

## Plano de Migração

Nenhuma extração planejada para o MVP. Esta RFC define os critérios e o processo para quando isso for necessário.

## Perguntas Abertas

1. Para o AI Assistant: qual é o limiar de custo ou latência que justificaria propor a extração?
2. Usar comunicação síncrona (HTTP) ou assíncrona (eventos) entre serviços extraídos?
3. Adotar monorepo ou múltiplos repositórios ao extrair o primeiro serviço?
4. Qual ferramenta de contract testing adotar (Pact, Schemathesis)?

## Recomendação

Aprovar os critérios e o processo desta RFC como política oficial do FinOffer. Nenhuma extração deve ocorrer sem evidência de pelo menos um critério e análise de custo-benefício documentada.

## Referências

- [ADR-001](../adr/ADR-001-monolito-modular.md)
- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 1
