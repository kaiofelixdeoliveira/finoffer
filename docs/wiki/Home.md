# FinOffer — Wiki

Plataforma fictícia de ofertas financeiras — laboratório prático de sistemas distribuídos, AWS e engenharia de IA.

## Navegação rápida

| Área | Página |
|------|--------|
| Começar aqui | [Configuração do ambiente](Configuracao-do-Ambiente) |
| Contribuir | [Guia de contribuição](Guia-de-Contribuicao) |
| Arquitetura | [Visão geral da arquitetura](Arquitetura) |
| Branches e CI | [Branch strategy e pipeline](Branch-Strategy-e-CI) |
| Decisões | [Índice de ADRs e RFCs](ADRs-e-RFCs) |
| Tickets | [Ticket tree e fluxo de desenvolvimento](Ticket-Tree) |

## Stack

- **API:** Python 3.12 / FastAPI async
- **Banco:** PostgreSQL 16 (SQLAlchemy 2 async + asyncpg)
- **Cache/Filas:** Redis 7 / AWS SQS
- **Worker:** Python asyncio polling loop
- **Infra:** AWS ECS Fargate / ECR / Secrets Manager
- **CI/CD:** GitHub Actions com OIDC + revisão por IA (Claude Haiku)

## Repositório

- **GitHub:** https://github.com/kaiofelixdeoliveira/finoffer
- **Branch padrão:** `main`
- **Branches ativos:** `develop` (dev) · `homolog` (pré-prod) · `stable` (versão estável)
