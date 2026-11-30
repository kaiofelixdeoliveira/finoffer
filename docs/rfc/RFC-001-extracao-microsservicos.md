# RFC-001 — Critérios e Processo de Extração de Módulos para Microsserviços

**Status:** Em revisão  
**Data:** 2026-11-30  
**Autor:** FinOffer Engineering

---

## Contexto

O FinOffer inicia com arquitetura de monólito modular (ADR-001). Módulos possuem responsabilidades bem definidas e interfaces explícitas. À medida que o sistema evolui, pode ser necessário extrair módulos como serviços independentes.

Sem critérios formais, existe o risco de extrações prematuras (aumentando complexidade sem benefício) ou tardias (criando acoplamento que torna a extração custosa).

## Problema

- Quando justifica extrair um módulo como microsserviço?
- Como evitar extração prematura por modismo?
- Como garantir que a extração seja feita de forma controlada?

## Proposta

Definir um **checklist formal de justificativa** antes de qualquer extração. Uma extração somente pode ser proposta via RFC quando pelo menos um dos critérios abaixo for demonstrado com evidência:

### Critérios de Extração

| Critério | Evidência Necessária |
|---|---|
| Escalabilidade independente | Módulo tem carga de CPU/memória/IO significativamente diferente dos demais e precisa escalar separadamente |
| Ownership de dados | Módulo tem dados que não devem ser acessados diretamente por outros módulos (apenas via API/evento) |
| Isolamento operacional | Falha no módulo não deve afetar o resto do sistema |
| Deploy independente | Módulo tem ciclo de release diferente (equipe, cadência) |
| Limite de domínio claro | Módulo possui linguagem ubíqua, contratos e times distintos |
| Requisito de confiabilidade | Módulo tem SLA diferenciado que justifica isolamento |

### Processo de Extração

1. Abrir RFC com evidência do critério atingido
2. RFC deve documentar: plano de migração de dados, contratos de API/evento, estratégia de rollback
3. RFC aprovada por revisão
4. Implementar strangler fig ou proxy antes da extração
5. Extração em shadow mode (serviço novo recebe tráfego paralelo)
6. Migração gradual com feature flag
7. Descomissionamento do módulo original

## Alternativas Consideradas

**A. Sem critérios formais (extração por julgamento)**
- Risco de extração prematura ou baseada em preferência pessoal
- Rejeitado

**B. Critérios quantitativos rígidos (ex: > X req/s)**
- Difícil de calibrar sem dados de produção
- Pode ser usado como insumo, mas não como único critério

**C. Manter monólito para sempre**
- Pode ser válido se os módulos permanecerem bem delimitados
- Não rejeitado — é uma opção legítima para o MVP

## Impactos

- Aumenta complexidade operacional (mais serviços, mais pipelines)
- Adiciona latência de rede entre serviços extraídos
- Requer gestão de versão de contratos (compatibilidade)
- Permite escala e deploy independentes quando necessário

## Riscos

- Extração prematura aumenta custo sem benefício
- Extração sem strangler fig pode causar indisponibilidade
- Drift de contratos entre serviços sem versionamento

## Custos

A extração de cada módulo exige:
- Novo repositório (ou monorepo estruturado)
- Novo pipeline de CI/CD
- Novo serviço ECS
- Gestão de comunicação inter-serviço (HTTP ou eventos)
- Testes de contrato (contract testing)

## Plano de Migração

Nenhuma extração planejada para o MVP. Esta RFC define os critérios para quando isso for necessário.

## Perguntas Abertas

1. Qual módulo tem maior probabilidade de ser o primeiro a ser extraído? (Candidato: AI Assistant, por ter requisitos de modelo e custo distintos)
2. Usar comunicação síncrona (HTTP) ou assíncrona (eventos) entre serviços extraídos?
3. Adotar monorepo ou múltiplos repositórios ao extrair?

## Recomendação

Aprovar os critérios desta RFC como política oficial. Nenhuma extração deve ocorrer no MVP sem evidência de pelo menos um critério.

## Referências

- [ADR-001](../adr/ADR-001-monolito-modular.md)
- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 1
