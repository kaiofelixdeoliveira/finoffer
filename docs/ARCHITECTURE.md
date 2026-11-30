# ARCHITECTURE — FinOffer

**Status:** Draft  
**Versão:** 0.1  
**Data:** 2026-11-30

---

## 1. Estilo Arquitetural

O FinOffer adota **monólito modular com worker assíncrono separado** como estilo arquitetural inicial.

**Justificativa:** Equilibra simplicidade de desenvolvimento, velocidade de iteração e capacidade de demonstrar conceitos de sistemas distribuídos sem a complexidade operacional prematura de microsserviços.

**Decisão registrada em:** [ADR-001](adr/ADR-001-monolito-modular.md)

### Quando considerar extração para microsserviços

A extração de módulos para serviços independentes ocorrerá apenas quando houver justificativa baseada em:
- Escalabilidade independente
- Ownership de dados distintos
- Isolamento operacional necessário
- Necessidade de deploy independente
- Limites de domínio evidentes
- Requisitos de confiabilidade específicos

**RFC em aberto:** [RFC-001](rfc/RFC-001-extracao-microsservicos.md)

---

## 2. Componentes Principais

```
┌─────────────────────────────────────────────────────────────┐
│                     Monólito Modular                        │
│                                                             │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────────┐    │
│  │ Customer │  │Product Catalog│  │   Eligibility     │    │
│  └──────────┘  └──────────────┘  └───────────────────┘    │
│                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────────┐   │
│  │Recommendation│  │Offer Mgmt    │  │App. Workflow   │   │
│  └──────────────┘  └──────────────┘  └────────────────┘   │
│                                                             │
│  ┌──────────────┐  ┌──────────────┐                        │
│  │ AI Assistant │  │    Audit     │                        │
│  └──────────────┘  └──────────────┘                        │
└─────────────────────────────────────────────────────────────┘
            │                              │
     HTTP (REST)                        SQS
            │                              │
     ┌──────────────┐           ┌─────────────────┐
     │  Clients /   │           │  Async Worker   │
     │     BFF      │           │  (Proposal Proc)│
     └──────────────┘           └─────────────────┘
```

---

## 3. Módulos de Domínio

### Customer
- Gerencia perfis de clientes sintéticos
- Atributos: score de crédito, renda, segmento, histórico
- Responsável pelo contexto de identidade do cliente
- **Dependências:** nenhuma dependência de domínio (núcleo)

### Product Catalog
- Mantém catálogo de produtos financeiros fictícios
- Inclui estrutura, regras de elegibilidade e documentação sintética
- Configurável por tenant
- **Dependências:** nenhuma dependência de domínio

### Eligibility
- Avalia se um cliente é elegível para um produto
- **Determinístico e independente de LLM**
- Resultado auditável e reproduzível
- **Dependências:** Customer, Product Catalog

### Recommendation
- Seleciona e ordena ofertas para um cliente
- Orquestra: Catalog → Eligibility → Ranking
- Estratégia inicial: popularidade ou conteúdo
- **Dependências:** Customer, Product Catalog, Eligibility

### Offer Management
- Registra eventos de interação: impressão, clique
- Suporte a análise de engajamento
- **Dependências:** Customer, Product Catalog

### Application Workflow
- Gerencia o ciclo de vida de uma solicitação de proposta
- Implementa Outbox pattern para publicação confiável
- Publica eventos para o Worker via SQS
- **Dependências:** Customer, Product Catalog, Eligibility, Audit

### AI Assistant
- Assistente de linguagem natural sobre produtos financeiros
- Implementado com LangGraph
- Capacidades: RAG sobre documentação, tools controladas
- **Não toma decisões financeiras finais**
- **Dependências:** Product Catalog, Eligibility (resultado já calculado)

### Audit
- Registra eventos de auditoria do sistema
- Identifica tenant, correlation ID, ator, ação, timestamp
- Consumido transversalmente pelos demais módulos
- **Dependências:** nenhuma dependência de domínio

---

## 4. Fluxo de Recomendação

```
Cliente
  │
  ▼
Recommendation
  │
  ├──► Product Catalog  (consulta produtos ativos do tenant)
  │
  ├──► Eligibility      (avalia elegibilidade para cada produto)
  │         │
  │         └──► Customer (perfil do cliente)
  │
  └──► Ranking          (ordena produtos elegíveis)
         │
         ▼
      Resposta ao cliente
```

**Restrição de desempenho:** P95 ≤ 200 ms (NFR-01) em ambiente de teste controlado.

---

## 5. Fluxo de Solicitação de Proposta

```
Cliente
  │
  ▼
API (Application Workflow)
  │
  ▼
PostgreSQL  ◄──── Transação local
  │  │
  │  └── Outbox table (evento pendente)
  │
  ▼
Outbox Publisher
  │
  ▼
SQS (fila de propostas)
  │
  ▼
Worker Assíncrono
  │
  ├── Idempotência (deduplicação por correlation_id)
  ├── Retry automático
  ├── DLQ para falhas permanentes
  │
  └── Atualiza status da proposta no PostgreSQL
         │
         └── Registra evento no Audit
```

---

## 6. Stack Tecnológica

### Aplicação

| Tecnologia | Uso |
|---|---|
| Python 3.12+ | Linguagem principal |
| FastAPI | Framework HTTP / API REST |
| SQLAlchemy + Alembic | ORM e migrações |
| PostgreSQL 16 | Banco de dados principal |
| Redis / Valkey | Cache (quando necessário) |
| LangGraph | Orquestração do assistente de IA |
| scikit-learn | Modelos de ranking/recomendação |
| Pytest | Testes automatizados |
| Pydantic v2 | Validação e schemas |
| OpenTelemetry | Instrumentação de observabilidade |

### Infraestrutura AWS

| Serviço | Uso |
|---|---|
| ECS Fargate | Execução dos containers (app + worker) |
| RDS for PostgreSQL | Banco de dados gerenciado |
| SQS | Fila de mensagens para processamento assíncrono |
| ECR | Registro de containers |
| ElastiCache | Cache Redis/Valkey (quando necessário) |
| Secrets Manager | Gerenciamento de segredos |
| CloudWatch | Logs, métricas e alertas |
| S3 | Armazenamento de documentação sintética (RAG) |

### Engenharia de Plataforma

| Tecnologia | Uso |
|---|---|
| GitHub | Repositório, PRs, issues |
| GitHub Actions | CI/CD pipeline |
| Terraform | Infrastructure as Code |
| Docker | Containerização |
| AWS OIDC | Autenticação sem credenciais de longa duração |

---

## 7. Pipeline de Deploy

```
GitHub Actions
  │
  ├── CI: lint, type check, testes
  │
  └── CD (branch main):
        │
        ├── OIDC → AWS
        ├── Build Docker image
        ├── Push → ECR
        └── Deploy → ECS Fargate
```

---

## 8. Banco de Dados e Multitenancy

### Estratégia Inicial

**Shared database + shared schema + tenant_id**

Todas as tabelas incluem coluna `tenant_id`. O tenant é derivado do contexto autenticado — nunca confiado em parâmetros do cliente.

| Estratégia | Trade-offs |
|---|---|
| Shared DB + Shared Schema + tenant_id | Simples de operar, menor custo, risco de vazamento entre tenants se filtros falharem |
| Shared DB + Schema por tenant | Isolamento mais forte, gestão de schemas complexa |
| DB por tenant | Isolamento total, custo alto, complexidade operacional |

**Decisão registrada em:** [ADR-003](adr/ADR-003-multitenancy.md)

### Garantias de Isolamento

- Consultas sempre filtradas por `tenant_id`
- Chaves de cache incluem `tenant_id`
- Testes automatizados de isolamento entre tenants
- Auditoria identifica tenant em cada evento
- Configuração de produtos e regras por tenant

---

## 9. Engenharia de IA

### Arquitetura do Assistente

```
Cliente
  │
  ▼
AI Assistant (LangGraph)
  │
  ├── RAG ──► S3 (documentação sintética)
  │       └──► Embeddings / Vector Index
  │
  └── Tools ──► Product Catalog (consulta)
            └──► Eligibility (resultado já calculado)
```

### Provider de LLM

Integração via **adapter**, isolando o domínio do provedor. Permite substituir o modelo sem acoplamento.

**RFC em aberto:** [RFC-002](rfc/RFC-002-provider-llm-adapter.md)

### Métricas de Qualidade do Assistente

- Correção das respostas
- Uso correto das ferramentas
- Respostas sem evidência (hallucination detection)
- Latência de resposta
- Custo por consulta
- Robustez contra instruções maliciosas (prompt injection)

---

## 10. Observabilidade

### Três Pilares

| Pilar | Implementação |
|---|---|
| Logs | Logs estruturados (JSON) + CloudWatch Logs |
| Métricas | OpenTelemetry → CloudWatch Metrics |
| Tracing | OpenTelemetry Tracing + Correlation ID em todos os eventos |

### Métricas de Negócio Mínimas

- Ofertas consultadas por tenant
- Taxa de elegibilidade por produto
- Taxa de conversão de oferta para proposta
- Propostas processadas / com erro / em DLQ
- Latência de resposta do assistente

---

## 11. Decisões Arquiteturais

| ADR | Decisão | Status |
|---|---|---|
| [ADR-001](adr/ADR-001-monolito-modular.md) | Monólito modular como estilo inicial | Aceito |
| [ADR-002](adr/ADR-002-postgresql.md) | PostgreSQL como banco principal | Aceito |
| [ADR-003](adr/ADR-003-multitenancy.md) | Shared schema + tenant_id | Aceito |
| [ADR-004](adr/ADR-004-python-fastapi.md) | Python + FastAPI como stack | Aceito |
| [ADR-005](adr/ADR-005-aws-ecs-fargate.md) | AWS ECS Fargate como plataforma | Aceito |
| [ADR-006](adr/ADR-006-github-actions-oidc.md) | GitHub Actions + OIDC para CI/CD | Aceito |
| [ADR-007](adr/ADR-007-outbox-pattern.md) | Outbox Pattern para eventos | Aceito |

## 12. RFCs em Aberto

| RFC | Assunto | Status |
|---|---|---|
| [RFC-001](rfc/RFC-001-extracao-microsservicos.md) | Critérios de extração para microsserviços | Em revisão |
| [RFC-002](rfc/RFC-002-provider-llm-adapter.md) | Provider de LLM e estratégia de adapter | Em revisão |
