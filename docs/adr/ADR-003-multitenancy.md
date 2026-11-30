# ADR-003 — Estratégia de Multitenancy: Shared Database + Shared Schema + tenant_id

**Status:** Aceito  
**Data:** 2026-11-30

---

## Contexto

O FinOffer suporta múltiplos tenants. É necessário definir como os dados de cada tenant serão isolados no PostgreSQL.

## Decisão

Adotar **shared database + shared schema + tenant_id** como estratégia inicial de multitenancy.

Todas as tabelas incluem coluna `tenant_id` (UUID, NOT NULL). O tenant é derivado do contexto autenticado — nunca confiado em parâmetros enviados pelo cliente.

Garantias implementadas:
- Row Level Security (RLS) no PostgreSQL como camada adicional de proteção
- Middleware na aplicação injeta `tenant_id` em todas as queries
- Chaves de cache incluem `tenant_id`
- Testes automatizados validam isolamento entre tenants
- Auditoria identifica `tenant_id` em cada evento

## Alternativas Consideradas

| Estratégia | Prós | Contras | Decisão |
|---|---|---|---|
| Shared DB + Shared Schema + tenant_id | Simples, baixo custo, fácil de operar | Risco de vazamento se filtros falharem | **Escolhido** |
| Shared DB + Schema por tenant | Isolamento mais forte, sem risco de cross-tenant | Gestão complexa de migrations, overhead de conexões | Rejeitado para MVP |
| DB por tenant | Isolamento total | Custo alto, complexidade operacional elevada | Rejeitado para MVP |

## Consequências Positivas

- Menor custo de infraestrutura (único banco)
- Operação simplificada (uma instância RDS)
- Migrações executadas uma vez para todos os tenants
- Mais fácil de desenvolver e testar

## Consequências Negativas

- Risco de vazamento de dados entre tenants se filtros falharem (mitigado por RLS)
- Degradação de desempenho se um tenant gerar carga excessiva (noisy neighbor)
- Necessita disciplina rigorosa no código de aplicação

## Critérios para Revisão

Revisar se houver: requisitos regulatórios de isolamento físico, tenant com volume significativamente maior que os demais, ou necessidade de customização de schema por tenant.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 8
- [ADR-002](ADR-002-postgresql.md)
