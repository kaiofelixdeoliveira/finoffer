# RFC-001 — Critérios e Processo de Extração de Módulos para Microsserviços

**Status:** Aprovada  
**Data:** 2026-11-30  
**Aprovação:** 2026-11-30  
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

A extração de um módulo para microsserviço poderá ser proposta quando pelo menos um dos critérios abaixo for demonstrado por evidências:

- **Escalabilidade independente** — módulo tem carga de CPU/memória/IO significativamente diferente e precisa escalar separadamente.
- **Ownership de dados** — módulo tem dados que não devem ser acessados diretamente por outros módulos (apenas via API/evento); acoplamento atual documentado.
- **Isolamento operacional** — falha no módulo impacta o resto do sistema de forma inaceitável; incidentes documentados ou análise de blast radius.
- **Deploy independente** — módulo tem ciclo de release diferente por equipe ou cadência; conflitos de deploy documentados.
- **Limite de domínio claro** — módulo possui linguagem ubíqua, contratos e times distintos; mapeamento de domínio documentado.
- **Requisito diferenciado de confiabilidade** — módulo tem SLA diferenciado que justifica isolamento; requisito formal registrado.
- **Gargalo de desempenho comprovado** — módulo é gargalo mensurável do sistema com evidência de profiling ou traces.
- **Benefício econômico ou operacional mensurável** — módulo tem perfil de custo (ex: inferência de LLM, processamento intensivo) que justifica escala e billing independentes.

A presença de um ou mais critérios permite iniciar uma RFC de extração, mas não implica aprovação automática.

Toda proposta deverá demonstrar:

1. O problema arquitetural ou operacional atual.
2. As evidências que justificam a extração.
3. Os benefícios esperados.
4. Os custos e a complexidade introduzidos.
5. As alternativas consideradas, incluindo manter o módulo no monólito.

A decisão deverá considerar o **benefício líquido** da extração, e não apenas a possibilidade técnica de separar o módulo.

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
6. **Estratégia de migração** — definida na RFC de extração do módulo (ver seção abaixo)
7. **Plano de rollback** — como reverter caso a extração cause regressão
8. **Migração gradual** — feature flag ou roteamento progressivo de tráfego
9. **Testes de contrato** — validação da compatibilidade entre serviços antes do corte
10. **Descomissionamento** — remoção do módulo original após estabilização do novo serviço

### Estratégia de Migração e Rollback

A extração deverá ocorrer de forma incremental, sempre que tecnicamente viável.

A estratégia poderá utilizar:

- **Strangler Fig** — recomendado para módulos com tráfego ativo onde o corte abrupto é arriscado; não obrigatório em todos os casos.
- Proxy ou camada de roteamento.
- Feature flags.
- Shadow mode para operações compatíveis.
- Migração gradual de tráfego.
- Testes de contrato.
- Monitoramento antes e depois da extração.

**Shadow mode:** adequado para operações de leitura e comparação de resultados. Não será permitido duplicar operações com efeitos colaterais, como criação de propostas, publicação de eventos SQS ou alterações de estado persistente — duplicar essas operações pode gerar inconsistências de dados, cobranças duplicadas ou violações de idempotência.

O plano de rollback deverá considerar:

- Compatibilidade de API e eventos.
- Compatibilidade dos dados.
- Possibilidade de retorno ao módulo original.
- Tratamento de mensagens pendentes.
- Consistência do estado durante a reversão.

A estratégia específica de migração deverá ser definida na RFC de extração de cada módulo.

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

- Aumenta complexidade operacional (mais serviços, mais pipelines) quando uma extração ocorre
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

Aprovar os critérios e o processo definidos nesta RFC como política arquitetural do FinOffer.

Nenhuma extração de módulo para microsserviço deverá ocorrer no MVP.

A extração futura deverá ser proposta por RFC específica, contendo evidências, análise de custo-benefício, contratos, ownership de dados, estratégia de migração e rollback.

A manutenção do monólito modular continuará sendo uma alternativa válida, desde que os módulos permaneçam bem delimitados e atendam aos requisitos funcionais e não funcionais.

O AI Assistant poderá ser considerado um candidato futuro à extração, mas sua separação não está aprovada nem planejada nesta RFC.

## Referências

- [ADR-001](../adr/ADR-001-monolito-modular.md)
- [ADR-008](../adr/ADR-008-politica-extracao-modulos.md)
- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 1
