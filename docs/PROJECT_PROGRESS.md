# PROJECT_PROGRESS — FinOffer

**Última atualização:** 2026-11-30

---

## Estado Atual

**Fase:** Pronto para implementação  
**Definição arquitetural concluída. Scaffolding do projeto criado. Nenhuma funcionalidade de domínio implementada.**

---

## Marcos

| Marco | Status | Data |
|---|---|---|
| Contexto do projeto definido | ✅ Concluído | 2026-11-30 |
| PRD inicial elaborado | ✅ Concluído | 2026-11-30 |
| Arquitetura inicial documentada | ✅ Concluído | 2026-11-30 |
| ADRs iniciais registrados (ADR-001 a ADR-007) | ✅ Concluído | 2026-11-30 |
| RFC-001 aprovada — política de extração de módulos | ✅ Concluído | 2026-11-30 |
| RFC-002 aprovada — estratégia de adapter LLM | ✅ Concluído | 2026-11-30 |
| ADR-008 registrado — política de extração de módulos | ✅ Concluído | 2026-11-30 |
| ADR-009 registrado — adapter LLM e seleção de modelo | ✅ Concluído | 2026-11-30 |
| ADR-010 registrado — estratégia de autenticação para o MVP | ✅ Concluído | 2026-11-30 |
| Epic PRD Customer criado (CUST-01, CUST-02) | ✅ Concluído | 2026-11-30 |
| Epic PRD Product Catalog criado (PROD-01, PROD-02) | ✅ Concluído | 2026-11-30 |
| RFC-003 criada — observabilidade e analytics de produto | ✅ Em revisão | 2026-11-30 |
| Repositório GitHub criado | ✅ Concluído | 2026-11-30 |
| Estrutura do projeto Python criada (scaffolding) | ✅ Concluído | 2026-11-30 |
| Interface `LLMProvider` criada (`providers/base.py`) | ✅ Concluído | 2026-11-30 |
| Pipeline de CI configurado | ⏳ Pendente | — |
| Módulo Customer implementado | ⏳ Pendente | — |
| Módulo Product Catalog implementado | ⏳ Pendente | — |
| Módulo Eligibility implementado | ⏳ Pendente | — |
| Módulo Recommendation implementado | ⏳ Pendente | — |
| Módulo Offer Management implementado | ⏳ Pendente | — |
| Application Workflow + Outbox implementado | ⏳ Pendente | — |
| Worker assíncrono implementado | ⏳ Pendente | — |
| Golden set sintético construído | ⏳ Pendente | — |
| Avaliação técnica de modelo (SLM vs Haiku) executada | ⏳ Pendente | — |
| ADR de seleção de modelo registrado | ⏳ Pendente | — |
| AI Assistant implementado | ⏳ Pendente | — |
| Módulo Audit implementado | ⏳ Pendente | — |
| Testes de integração de multitenancy | ⏳ Pendente | — |
| Observabilidade básica configurada | ⏳ Pendente | — |
| Infraestrutura Terraform criada | ⏳ Pendente | — |
| Deploy em AWS ECS Fargate | ⏳ Pendente | — |

---

## Decisões Abertas

| # | Decisão | Referência | Urgência |
|---|---|---|---|
| 1 | Estratégia de seeding de dados sintéticos | — | Média |
| 2 | Escolha do modelo concreto (SLM ou Haiku) | ADR-009 — requer avaliação técnica | Média (bloqueia AI Assistant) |

---

## Próximas Etapas Recomendadas

1. **Configurar pipeline de CI** — lint, typecheck e testes desde o início; pré-requisito para merges
2. **Implementar Customer e Product Catalog** — módulos base sem dependências externas
3. **Implementar Eligibility** — determinístico, sem LLM; depende de Product Catalog
4. **Implementar Recommendation e Offer Management** — dependem dos módulos anteriores
5. **Implementar Application Workflow + Worker** — Outbox Pattern (ADR-007); depende de todos os módulos
6. **Construir golden set e executar avaliação de modelo** — destrava implementação do AI Assistant

---

## Log de Atividades

| Data | Atividade |
|---|---|
| 2026-11-30 | Documentação inicial criada: PROJECT_CONTEXT, PRD, ARCHITECTURE, ADRs 001–007, RFCs 001–002 |
| 2026-11-30 | RFC-001 e RFC-002 aprovadas; ADR-008 e ADR-009 registrados |
| 2026-11-30 | AGENTS.md criado e atualizado com políticas e decisões arquiteturais |
| 2026-11-30 | ADR-010 registrado — estratégia de autenticação para o MVP (decisão de alta urgência fechada) |
| 2026-11-30 | Epic PRDs criados: Customer (CUST-01/02) e Product Catalog (PROD-01/02) |
| 2026-11-30 | RFC-003 criada — observabilidade operacional e analytics de produto (Em revisão) |
