# PROJECT_PROGRESS — FinOffer

**Última atualização:** 2026-11-30

---

## Estado Atual

**Fase:** Definição Arquitetural  
**Nenhuma funcionalidade implementada.**

---

## Marcos

| Marco | Status | Data |
|---|---|---|
| Contexto do projeto definido | ✅ Concluído | 2026-11-30 |
| PRD inicial elaborado | ✅ Concluído | 2026-11-30 |
| Arquitetura inicial documentada | ✅ Concluído | 2026-11-30 |
| ADRs iniciais registrados | ✅ Concluído | 2026-11-30 |
| RFCs iniciais abertas | ✅ Concluído | 2026-11-30 |
| Repositório GitHub criado | ⏳ Pendente | — |
| Estrutura do projeto Python criada | ⏳ Pendente | — |
| Módulo Customer implementado | ⏳ Pendente | — |
| Módulo Product Catalog implementado | ⏳ Pendente | — |
| Módulo Eligibility implementado | ⏳ Pendente | — |
| Módulo Recommendation implementado | ⏳ Pendente | — |
| Módulo Offer Management implementado | ⏳ Pendente | — |
| Application Workflow + Outbox implementado | ⏳ Pendente | — |
| Worker assíncrono implementado | ⏳ Pendente | — |
| AI Assistant implementado | ⏳ Pendente | — |
| Módulo Audit implementado | ⏳ Pendente | — |
| Pipeline de CI configurado | ⏳ Pendente | — |
| Infraestrutura Terraform criada | ⏳ Pendente | — |
| Deploy em AWS ECS Fargate | ⏳ Pendente | — |
| Observabilidade básica configurada | ⏳ Pendente | — |
| Testes de integração de multitenancy | ⏳ Pendente | — |
| Avaliação de qualidade do assistente | ⏳ Pendente | — |

---

## Decisões Abertas

| # | Decisão | RFC | Urgência |
|---|---|---|---|
| 1 | Critérios de extração para microsserviços | [RFC-001](rfc/RFC-001-extracao-microsservicos.md) | Baixa (não bloqueia MVP) |
| 2 | Provider de LLM e estratégia de adapter | [RFC-002](rfc/RFC-002-provider-llm-adapter.md) | Média (bloqueia AI Assistant) |
| 3 | Estrutura do projeto Python (layout de pastas, dependências) | — | Alta (próxima etapa) |
| 4 | Estratégia de autenticação para o MVP | — | Alta (bloqueia multitenancy) |
| 5 | Estratégia de seeding de dados sintéticos | — | Média |

---

## Próximas Etapas Recomendadas

1. **Criar repositório `finoffer` no GitHub** com a estrutura de documentação
2. **Aprovar RFC-002** (escolha do provider LLM) — bloqueia o AI Assistant
3. **Iniciar estrutura do projeto Python** — layout de pastas, dependências, configuração
4. **Implementar módulos base** — Customer e Product Catalog primeiro (sem dependências)
5. **Configurar pipeline de CI** — lint, type check, testes desde o início

---

## Log de Atividades

| Data | Atividade |
|---|---|
| 2026-11-30 | Documentação inicial criada: PROJECT_CONTEXT, PRD, ARCHITECTURE, ADRs, RFCs |
