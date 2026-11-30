# ADR-002 — PostgreSQL como Banco de Dados Principal

**Status:** Aceito  
**Data:** 2026-11-30

---

## Contexto

O FinOffer precisa de um banco de dados relacional capaz de suportar transações ACID, multitenancy via tenant_id, Outbox pattern e evolução de schema via migrações.

## Decisão

Adotar **PostgreSQL 16** como banco de dados principal, gerenciado via **Amazon RDS for PostgreSQL**.

Migrações gerenciadas com **Alembic**. ORM via **SQLAlchemy**.

## Alternativas Consideradas

| Alternativa | Motivo de Rejeição |
|---|---|
| MySQL / Aurora MySQL | PostgreSQL tem suporte superior a JSON, tipos avançados e extensões úteis para auditoria e Outbox |
| DynamoDB | Modelo NoSQL aumenta complexidade para transações ACID e Outbox pattern; schema flexível não é necessário |
| SQLite | Não adequado para ambiente de produção AWS; sem suporte a conexões concorrentes robustas |

## Consequências Positivas

- Transações ACID garantem consistência do Outbox pattern
- Suporte nativo a JSON para campos de metadados
- RDS gerenciado reduz overhead operacional
- Amplo suporte do ecossistema Python (SQLAlchemy, Alembic)
- Familiar para a maioria dos engenheiros

## Consequências Negativas

- Custo de RDS é mais alto que soluções serverless
- Necessita gestão de connection pooling em ambiente containerizado (considerar PgBouncer ou RDS Proxy)

## Trade-offs

A escolha de RDS for PostgreSQL implica custo fixo de instância. Para o MVP em ambiente de desenvolvimento, uma instância `db.t3.micro` é suficiente. O custo deve ser monitorado.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 6
- [ADR-003](ADR-003-multitenancy.md)
