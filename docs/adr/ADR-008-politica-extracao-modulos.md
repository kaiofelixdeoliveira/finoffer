# ADR-008 — Política de Evolução e Extração de Módulos para Microsserviços

**Status:** Aceito  
**Data:** 2026-11-30

---

## Contexto

O FinOffer adota monólito modular como arquitetura inicial (ADR-001). Com o crescimento do sistema, pode surgir a necessidade de extrair módulos para microsserviços. Sem uma política formal, existe o risco de extrações prematuras — motivadas por modismo ou preferência pessoal — ou tardias — após acoplamento que torna a extração custosa.

A RFC-001 definiu os critérios e o processo para propor extrações de forma justificada.

## Decisão

Adotar os critérios e o processo definidos na RFC-001 como política arquitetural oficial do FinOffer.

**Princípios:**

1. O monólito modular é a arquitetura padrão do FinOffer. Microsserviços são uma possibilidade evolutiva, não uma obrigação.
2. Nenhuma extração de módulo ocorrerá no MVP.
3. Toda proposta de extração exige RFC específica com evidência de pelo menos um critério atingido.
4. A análise de benefício líquido é obrigatória — a viabilidade técnica de separar um módulo não justifica a extração por si só.

**Critérios que autorizam propor uma RFC de extração:**

- Escalabilidade independente comprovada por métricas.
- Ownership de dados com acoplamento documentado.
- Isolamento operacional com incidentes ou análise de blast radius.
- Deploy independente com conflitos documentados.
- Limite de domínio claro com mapeamento documentado.
- Requisito diferenciado de confiabilidade com SLA formal.
- Gargalo de desempenho comprovado por profiling ou traces.
- Benefício econômico ou operacional mensurável.

**Processo obrigatório para cada extração:**

1. Evidência do problema.
2. RFC de extração com critério atingido e benefício líquido esperado.
3. Análise de custo-benefício.
4. Contratos de API e eventos.
5. Ownership e migração de dados.
6. Estratégia de migração (Strangler Fig recomendado quando aplicável; não obrigatório).
7. Plano de rollback.
8. Migração gradual com feature flag ou roteamento progressivo.
9. Testes de contrato.
10. Descomissionamento do módulo original.

**Shadow mode:** permitido apenas para operações de leitura. Operações com efeitos colaterais (criação de propostas, publicação de eventos SQS, alterações de estado persistente) não podem ser duplicadas via shadow mode.

## Consequências

**Positivas:**
- Extrações justificadas por evidência, não por preferência.
- Processo controlado reduz risco de regressão.
- Monólito permanece opção legítima enquanto atender aos requisitos.

**Negativas / Restrições:**
- Custo de documentação e análise para cada proposta de extração.
- Nenhuma extração no MVP, independentemente da motivação técnica.

## Referências

- [ADR-001](ADR-001-monolito-modular.md) — Monólito modular como arquitetura inicial
- [RFC-001](../rfc/RFC-001-extracao-microsservicos.md) — Critérios e processo de extração
