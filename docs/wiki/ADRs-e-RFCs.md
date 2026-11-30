# Índice de ADRs e RFCs

Toda decisão arquitetural relevante tem um documento registrado. Implementações sem ADR/RFC aceito são revertidas na revisão da PR — ver [Guia de Contribuição](Guia-de-Contribuicao).

## ADRs (Architecture Decision Records)

| # | Título | Status | Data |
|---|--------|--------|------|
| [ADR-001](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-001-monolito-modular.md) | Monólito modular | Aceito | — |
| [ADR-002](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-002-postgresql.md) | PostgreSQL como banco principal | Aceito | — |
| [ADR-003](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-003-multitenancy.md) | Estratégia de multi-tenancy (shared schema) | Aceito | — |
| [ADR-004](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-004-python-fastapi.md) | Python 3.12 / FastAPI async | Aceito | — |
| [ADR-005](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-005-aws-ecs-fargate.md) | AWS ECS Fargate para infra | Aceito | — |
| [ADR-006](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-006-github-actions-oidc.md) | GitHub Actions com OIDC | Aceito | — |
| [ADR-007](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-007-outbox-pattern.md) | Outbox pattern para SQS | Aceito | — |
| [ADR-008](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-008-politica-extracao-modulos.md) | Política de extração de módulos | Aceito | — |
| [ADR-009](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-009-adapter-llm-provider.md) | Estratégia de adapter LLM e seleção de modelo | Aceito | — |
| [ADR-010](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-010-autenticacao-mvp.md) | Autenticação no MVP (X-Tenant-Id header) | Aceito | — |
| [ADR-011](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/adr/ADR-011-branch-strategy-ci-ai-review.md) | Branch strategy, CI e revisão por IA | Aceito | 2026-11-30 |

## RFCs (Request for Comments)

| # | Título | Status | Data |
|---|--------|--------|------|
| [RFC-001](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/rfc/) | — | — | — |
| [RFC-002](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/rfc/) | — | — | — |
| [RFC-003](https://github.com/kaiofelixdeoliveira/finoffer/blob/main/docs/rfc/RFC-003-observabilidade-e-analytics-produto.md) | Observabilidade operacional e analytics de produto | Em revisão | 2026-11-30 |

## Quando criar um novo documento

**Requer ADR:**
- Escolha de nova tecnologia, biblioteca ou framework
- Mudança em padrão arquitetural
- Alteração de schema com impacto multi-módulo
- Mudança em CI/CD ou processo de release
- Revisão de ADR anterior

**Requer RFC:**
- Nova funcionalidade com impacto cross-módulo
- Mudança de contrato de API pública
- Integração com serviço externo novo

## Como criar um ADR

```bash
# Nomeação: ADR-NNN-slug-em-kebab-case.md
# Pasta: docs/adr/
# Idioma: português
# Status inicial: Em discussão → Aceito ou Rejeitado
```

Estrutura mínima:
```markdown
# ADR-NNN — Título

**Status:** Em discussão
**Data:** YYYY-MM-DD

## Contexto
## Decisão
## Alternativas Consideradas
## Consequências
```

## Como criar uma RFC

```bash
# Nomeação: RFC-NNN-slug-em-kebab-case.md
# Pasta: docs/rfc/
# Idioma: português
# Status: Em revisão → Aprovada ou Rejeitada (nunca marcar como Aprovada sem autorização explícita)
```
