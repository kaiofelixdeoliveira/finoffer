---
type: initiative
title: FinOffer MVP
parent: none
sources:
  - docs/PRD.md
  - docs/ARCHITECTURE.md
companions:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/prd-epic-customer/prd-epic-customer.md
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/prd-epic-product-catalog/prd-epic-product-catalog.md
risk: medium
---

# FinOffer MVP

## Description

Plataforma financeira fictícia para laboratório de engenharia: clientes sintéticos consultam ofertas personalizadas, recebem recomendações baseadas em perfil, verificam elegibilidade e solicitam propostas via API ou assistente de IA. Multitenancy com isolamento por tenant em shared schema.

## Outcome

Um laboratório funcional de engenharia distribuída e IA: fluxo completo desde cadastro de cliente até proposta processada assincronamente, com assistente de IA que explica mas não decide.

## Requirements

- R1 (FR-01, FR-17): Gestão de clientes sintéticos com perfil financeiro e isolamento por tenant
- R2 (FR-02, FR-03): Catálogo de produtos financeiros com regras de elegibilidade estruturadas
- R3 (FR-04): Avaliação determinística de elegibilidade — independente de LLM
- R4 (FR-05, FR-06, FR-15): Recomendação e ranking de ofertas com métricas de qualidade
- R5 (FR-07, FR-08): Registro de impressões e cliques em ofertas
- R6 (FR-09, FR-10, FR-11): Solicitação e processamento assíncrono de propostas via Outbox+SQS
- R7 (FR-13, FR-14, FR-16): Assistente de IA com RAG e ferramentas controladas — sem decisões financeiras
- R8 (FR-12, FR-18): Eventos de auditoria e métricas operacionais
- R9 (RFC-003, objetivos 2 a 5): Pipeline de eventos de negócio para Product Analytics — Outbox, SQS, S3 e Athena com isolamento por tenant, sem recurso AWS sem aprovação

## Constraints

- C1 (INV-01): `tenant_id` sempre via `get_tenant_id()` — nunca de parâmetros do cliente (ADR-003, ADR-010)
- C2 (INV-02): Elegibilidade é determinística e independente de LLM (AGENTS.md)
- C3 (INV-03): AI Assistant não decide elegibilidade nem aprova propostas (AGENTS.md)
- C4 (INV-04): Nenhum provider LLM concreto até avaliação técnica completa e ADR registrado (ADR-009)

## Done when

- Fluxo completo funcionando: cliente → produto → elegibilidade → recomendação → proposta processada
- Worker assíncrono processa proposta via SQS sem perda de mensagens
- AI Assistant responde com evidências dos módulos determinísticos
- Cobertura de testes automatizados em todos os módulos críticos
- Deploy em ECS Fargate com CI/CD e Terraform

## Boundaries

- Não conecta a sistemas bancários reais
- Não processa dados financeiros reais
- Não tem intenção comercial
- Touch point: PostgreSQL — shared schema multitenancy; owner: infra
- Touch point: SQS — transporte Outbox + proposta + analytics; owner: infra
- Touch point: S3 — RAG docs + analytics events; owner: infra

## References

- prd — docs/PRD.md
- architecture — docs/ARCHITECTURE.md
- prd — _bmad-output/initiative-finoffer-mvp/tickets/epic-customer/prd-epic-customer/prd-epic-customer.md (R1)
- prd — _bmad-output/initiative-finoffer-mvp/tickets/epic-product-catalog/prd-epic-product-catalog/prd-epic-product-catalog.md (R2)

## Notes

- Decision: Epic PRDs criados para Customer (R1) e Product Catalog (R2) em 2026-11-30; demais epics serão criados na sequência de implementação
- Open question: Sequência de épicas para R3–R8 não definida ainda — a ser acordada antes de cada epic's inception
