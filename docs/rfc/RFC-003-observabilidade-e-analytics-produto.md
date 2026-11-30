# RFC-003 — Observabilidade Operacional e Analytics de Produto

**Status:** Em revisão  
**Data:** 2026-11-30  
**Autores:** Time de Engenharia FinOffer  
**Revisores:** —

---

## 1. Contexto

O FinOffer é um monólito modular Python/FastAPI com worker assíncrono SQS, implantado em AWS ECS Fargate. A arquitetura prevê OpenTelemetry, CloudWatch e S3 desde sua concepção (ver `docs/ARCHITECTURE.md`, seção 10, e `src/finoffer/config.py`).

**Estado atual do código:**

| Componente | Status |
|---|---|
| `config.py` — `otel_enabled`, `otel_service_name`, `otel_exporter_otlp_endpoint` | ✅ Implementado (desabilitado por padrão) |
| `worker.py` — structlog, polling SQS, long polling | ✅ Implementado (lógica de negócio = TODO) |
| Módulos de domínio (Customer, Product Catalog, etc.) | ⏳ Scaffolding apenas — sem lógica |
| Outbox Pattern (ADR-007) | ⏳ Planejado — não implementado |
| Módulo Audit | ⏳ Scaffolding vazio — sem router registrado |
| Terraform / IaC | ❌ Não existe nenhum arquivo |
| Instrumentação OTEL na API | ❌ Não implementado |

**Divergências documentação vs código:**
- `ARCHITECTURE.md` lista OpenTelemetry como tecnologia — correto, mas `otel_enabled=False` em produção (nenhum dado é coletado ainda).
- S3 aparece na arquitetura apenas para RAG (AI Assistant). Esta RFC propõe reutilizá-lo também para analytics de produto.
- O worker SQS existe e faz polling, mas não processa nenhuma lógica real — a instrumentação de observabilidade será adicionada junto com a lógica de negócio.

---

## 2. Problema

Sem observabilidade operacional:
- Não é possível detectar degradação de latência, aumento de erros ou acúmulo de mensagens no Worker antes que se tornem incidentes.
- Não há visibilidade sobre saúde das dependências (PostgreSQL, SQS, LLM provider).

Sem analytics de produto:
- Não é possível medir conversão de recomendação para proposta nem engajamento com ofertas.
- Product Analytics depende de queries operacionais no PostgreSQL, que concorrem com tráfego transacional e expõem dados de múltiplos tenants.

---

## 3. Objetivos

1. Instrumentar a API e o Worker com OpenTelemetry (logs, métricas, traces) desde o primeiro módulo implementado.
2. Publicar eventos de negócio versionados via Outbox → SQS → S3, utilizando a mesma infraestrutura já planejada para o Application Workflow.
3. Disponibilizar os eventos no Amazon Athena para consultas SQL por Product Analytics, com isolamento por tenant.
4. Definir dashboards operacionais e alertas críticos para CloudWatch.
5. Estabelecer governança mínima: IAM de menor privilégio, pseudonimização, controle de custos de Athena.

---

## 4. Não objetivos

- Não implementar infraestrutura AWS neste momento (zero `terraform apply`).
- Não criar recursos cloud reais.
- Não modificar código de produção existente — esta RFC é proposta de arquitetura.
- Não implementar Data Lake Bronze/Silver/Gold, AWS Glue ETL, dbt, Amazon QuickSight, Kinesis, CDC ou streaming analytics no MVP.
- Não definir thresholds definitivos de alertas antes de observar comportamento real.

---

## 5. Arquitetura Proposta

### 5.1 Visão Geral

A proposta separa explicitamente dois planos:

```
┌──────────────────────────────────────────────────────────────────┐
│                    FinOffer API + Worker                          │
│                                                                  │
│  OpenTelemetry SDK (Python)                                      │
│    ├── Logs estruturados (structlog + OTEL)                      │
│    ├── Métricas (counters, histogramas)                          │
│    └── Traces (spans por request, task SQS)                      │
└───────────────────────────┬──────────────────────────────────────┘
                            │ OTLP (gRPC/HTTP)
                            ▼
              ┌──────────────────────────────┐
              │  AWS CloudWatch OTEL Receiver │
              │  (agent no ECS sidecar)       │
              └──────────────────────────────┘
                            │
              ┌─────────────┴─────────────────────┐
              │                                   │
              ▼                                   ▼
  CloudWatch Logs (logs)         CloudWatch Metrics (métricas)
  CloudWatch Traces (traces)     CloudWatch Alarms + Dashboards
                                 SNS (notificações críticas)

─ ─ ─ ─ ─ ─ ─ ─ ─ PLANO DE ANALYTICS ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─

  Domain Event (ex: offer_clicked)
         │
         ▼
  PostgreSQL (Outbox — mesmo mecanismo do Application Workflow)
         │
         ▼
  Outbox Publisher → SQS (fila analytics-events — separada da fila de propostas)
         │
         ▼
  Analytics Worker (pode ser o mesmo processo do Worker, roteado por tipo)
    ├── Validação de schema (Pydantic)
    ├── Deduplicação por event_id
    └── Batch flush → S3 (JSONL.gz)
         │
         ▼
  S3: s3://finoffer-analytics/{tenant_id}/event_type={type}/year={YYYY}/month={MM}/day={DD}/
         │
         ▼
  AWS Glue Data Catalog (crawler ou registro manual de schema)
         │
         ▼
  Amazon Athena (consultas SQL por Product Analytics)
```

### 5.2 Decisão de Transporte

**Por que reutilizar o Outbox + SQS em vez de escrever direto no S3:**

| Critério | Outbox → SQS → S3 | Escrita direta no S3 |
|---|---|---|
| Consistência com transação de domínio | ✅ Garantida pelo Outbox | ❌ Eventual, pode perder eventos |
| Complexidade | Média (reutiliza infraestrutura ADR-007) | Baixa (mas sem garantia) |
| Deduplicação | ✅ event_id na SQS + Worker | Manual ou ausente |
| Adequação ao MVP | ✅ Sim — mesma fila, mesmo padrão | Aceitável só para eventos não-transacionais |

**Recomendação:** Usar Outbox + SQS para eventos transacionais (`proposal_submitted`, `proposal_status_changed`). Para eventos de UI/engajamento (`offer_clicked`, `offer_viewed`, `recommendation_served`), pode-se aceitar escrita direta no S3 via Worker, pois não há transação de banco associada — com deduplicação por `event_id` no Analytics Worker.

**Por que não Kinesis Firehose:** Para o volume de um laboratório com dados sintéticos, Firehose adiciona custo fixo e complexidade operacional sem benefício proporcional. SQS + Worker batch flush já garante entrega confiável com latência aceitável para analytics (minutos, não segundos).

---

## 6. Eventos de Produto

### 6.1 Envelope Comum

```json
{
  "event_id": "uuid-v4",
  "event_type": "offer_clicked",
  "schema_version": 1,
  "occurred_at": "2026-11-30T12:00:00Z",
  "tenant_id": "uuid-do-tenant",
  "customer_id": "uuid-pseudonimizado",
  "correlation_id": "uuid-da-requisicao-origem",
  "source": "finoffer-api",
  "data": {}
}
```

**Regras do envelope:**
- `event_id`: UUID v4 gerado na origem — chave de deduplicação.
- `customer_id`: UUID do cliente — pseudônimo, nunca nome, CPF ou e-mail.
- `tenant_id`: UUID do tenant — extraído do contexto autenticado (`get_tenant_id()`), nunca de parâmetros.
- `schema_version`: inteiro — incrementado quando campos obrigatórios mudam ou campos são removidos.
- `source`: nome do serviço de origem (`finoffer-api`, `finoffer-worker`).
- Nenhum campo de `data` deve conter: prompts completos, chaves de API, CPF/nome real, dados sensíveis do cliente.

### 6.2 Catálogo de Eventos

#### `recommendation_served`

| Campo | Valor |
|---|---|
| **Quando** | Ao retornar a lista de recomendações para um cliente |
| **Origem** | `finoffer-api` → módulo Recommendation |
| **Fonte de disparo** | Resposta de `GET /v1/recommendations` |

```json
{
  "data": {
    "recommendation_id": "uuid",
    "product_ids": ["uuid-1", "uuid-2"],
    "count": 2,
    "strategy": "content-based",
    "latency_ms": 87
  }
}
```

**Finalidade analítica:** Volume de recomendações servidas por tenant/dia; estratégia de ranking mais usada; latência de recomendação.

---

#### `offer_viewed`

| Campo | Valor |
|---|---|
| **Quando** | Ao registrar impressão de oferta (oferta renderizada para o cliente) |
| **Origem** | `finoffer-api` → módulo Offer Management |
| **Fonte de disparo** | `POST /v1/offer-impressions` ou equivalente |

```json
{
  "data": {
    "offer_id": "uuid",
    "product_id": "uuid",
    "recommendation_id": "uuid",
    "position": 1,
    "channel": "api"
  }
}
```

**Finalidade analítica:** Impressões por produto; posição média de exibição; taxa de visualização por recomendação.

---

#### `offer_clicked`

| Campo | Valor |
|---|---|
| **Quando** | Ao registrar clique/seleção de oferta pelo cliente |
| **Origem** | `finoffer-api` → módulo Offer Management |
| **Fonte de disparo** | `POST /v1/offer-clicks` ou equivalente |

```json
{
  "data": {
    "offer_id": "uuid",
    "product_id": "uuid",
    "recommendation_id": "uuid",
    "position": 1,
    "channel": "api"
  }
}
```

**Finalidade analítica:** CTR (click-through rate) por produto; produtos com maior engajamento.

---

#### `proposal_submitted`

| Campo | Valor |
|---|---|
| **Quando** | Ao persistir solicitação de proposta com sucesso (dentro da transação de domínio) |
| **Origem** | `finoffer-api` → módulo Application Workflow |
| **Fonte de disparo** | `POST /v1/proposals` — evento Outbox, transacional |

```json
{
  "data": {
    "proposal_id": "uuid",
    "product_id": "uuid",
    "offer_id": "uuid",
    "recommendation_id": "uuid",
    "initial_status": "PENDING"
  }
}
```

**Finalidade analítica:** Taxa de conversão recomendação → proposta; produtos mais solicitados.

---

#### `proposal_status_changed`

| Campo | Valor |
|---|---|
| **Quando** | Ao atualizar status de proposta no Worker (APPROVED, REJECTED) |
| **Origem** | `finoffer-worker` → módulo Application Workflow |
| **Fonte de disparo** | Processamento de mensagem SQS — evento Outbox, transacional |

```json
{
  "data": {
    "proposal_id": "uuid",
    "product_id": "uuid",
    "previous_status": "PENDING",
    "new_status": "APPROVED",
    "processing_latency_ms": 320
  }
}
```

**Finalidade analítica:** Taxa de aprovação por produto; latência de processamento do Worker; acumulação de propostas pendentes.

---

#### `assistant_interaction_completed`

| Campo | Valor |
|---|---|
| **Quando** | Ao concluir uma interação com o AI Assistant (sucesso ou erro) |
| **Origem** | `finoffer-api` → módulo AI Assistant |
| **Fonte de disparo** | Término de execução do LangGraph |

```json
{
  "data": {
    "interaction_id": "uuid",
    "tool_calls": ["get_product", "check_eligibility"],
    "tools_succeeded": true,
    "has_evidence": true,
    "latency_ms": 1240,
    "input_tokens": 450,
    "output_tokens": 180,
    "model": "claude-haiku-5-5"
  }
}
```

**Nota:** `input_tokens` e `output_tokens` são contagens de tokens — não o conteúdo dos prompts. Nunca armazenar prompts ou respostas completas em eventos.

**Finalidade analítica:** Uso do assistente por tenant; taxa de sucesso de tools; latência e custo estimado por interação.

---

## 7. Observabilidade Operacional

### 7.1 Instrumentação com OpenTelemetry

**Estratégia:** OpenTelemetry Python SDK auto-instrumentando FastAPI e SQLAlchemy, com exportação via OTLP para o AWS CloudWatch OTEL receiver (como sidecar no ECS Fargate).

`config.py` já possui:
```python
otel_service_name: str = "finoffer"
otel_exporter_otlp_endpoint: str = "http://localhost:4317"
otel_enabled: bool = False
```

Ao habilitar `otel_enabled=True` em produção, a instrumentação será ativada. O endpoint aponta para o sidecar OTEL collector.

**O que instrumentar:**

| Componente | Instrumentação |
|---|---|
| FastAPI | Auto-instrumentação OTEL (opentelemetry-instrumentation-fastapi) |
| SQLAlchemy | Auto-instrumentação OTEL (opentelemetry-instrumentation-sqlalchemy) |
| SQS Worker | Span manual por mensagem processada |
| LLM Provider | Span manual com `input_tokens`, `output_tokens`, `model`, `latency_ms` |
| Outbox Publisher | Span manual com `batch_size`, `published_count` |

**Logs estruturados:** structlog já está em uso no worker. Padrão a adotar na API:
```python
logger.info("recommendation_served",
    tenant_id=str(tenant_id),
    recommendation_id=str(rec_id),
    count=len(products),
    latency_ms=elapsed,
    trace_id=get_current_span().get_span_context().trace_id
)
```

**Correlação:** `correlation_id` (UUID) deve ser propagado em todos os logs, traces e eventos — gerado na entrada da requisição HTTP e passado para workers via atributo da mensagem SQS.

### 7.2 Dashboards CloudWatch

#### Dashboard: API / BFF

| Métrica | Fonte |
|---|---|
| Requisições por segundo | OTEL Counter → CloudWatch Metric |
| Taxa de erros (4xx/5xx) | OTEL + FastAPI middleware |
| Latência p50 / p95 / p99 | OTEL Histogram |
| Disponibilidade (% uptime) | CloudWatch Synthetics ou Health Check |
| Conexões abertas no DB pool | SQLAlchemy instrumentation |

#### Dashboard: Worker / Mensageria

| Métrica | Fonte |
|---|---|
| Mensagens processadas/min | OTEL Counter no Worker |
| Mensagens com falha | OTEL Counter |
| Backlog SQS (ApproximateNumberOfMessages) | CloudWatch SQS metric nativa |
| Idade da mensagem mais antiga | CloudWatch SQS metric nativa |
| Mensagens na DLQ | CloudWatch SQS metric nativa |
| Atraso do Outbox (tempo na tabela outbox) | Consulta periódica via Worker |

#### Dashboard: AI Assistant

| Métrica | Fonte |
|---|---|
| Requisições ao LLM provider | OTEL Counter |
| Latência de resposta (p50/p95) | OTEL Histogram |
| Taxa de erro do provider | OTEL Counter |
| Tokens de entrada e saída (totais) | OTEL Counter |
| Custo estimado | Calculado a partir de tokens (não nativo) |
| Taxa de sucesso de tools | OTEL Counter por tool_name |
| Interações sem evidência (flag `has_evidence=false`) | OTEL Counter |

### 7.3 Alertas Críticos

| Alerta | Condição sugerida | Severidade | Ação |
|---|---|---|---|
| API indisponível | Health check falhando por > 2 min | Crítico | SNS → notificação |
| Aumento de erros 5xx | Taxa > X% por 5 min [*] | Alto | SNS → notificação |
| Latência acima do SLO | p95 > 500 ms por 10 min [*] | Alto | SNS → notificação |
| Backlog excessivo do Worker | ApproximateNumberOfMessages > Y [*] | Médio | SNS → notificação |
| Mensagens na DLQ | Count > 0 | Alto | SNS → notificação |
| Outbox acumulado | Registros pendentes > Z por > 10 min [*] | Alto | SNS → notificação |
| Falha de conexão com PostgreSQL | Erros de conexão > 3 em 1 min | Crítico | SNS → notificação |
| Falhas recorrentes do LLM provider | Taxa de erro > 20% em 5 min | Médio | SNS → notificação |

> **[*] Thresholds marcados com asterisco são provisórios.** Devem ser calibrados após observar o comportamento real do MVP em operação. Valores iniciais apenas para habilitar o alerta — não representam SLOs definitivos.

---

## 8. Pipeline Analítico

### 8.1 Fluxo Detalhado

```
API / Worker
     │ (domain event emitido via Outbox ou diretamente)
     ▼
PostgreSQL — tabela outbox_analytics_events
(mesmo mecanismo do ADR-007, fila separada)
     │
     ▼
Outbox Publisher (componente de infraestrutura)
     │
     ▼
SQS — finoffer-analytics-events
(separado da fila finoffer-proposals)
     │
     ▼
Analytics Worker (pode ser o mesmo processo do Worker, roteado por tipo)
  ├── Validar envelope e schema (Pydantic)
  ├── Deduplica por event_id (bloom filter in-memory ou DynamoDB para o MVP)
  ├── Acumula batch (N eventos ou T segundos, o que vier primeiro)
  └── Flush → S3 como JSONL.gz
     │
     ▼
S3: s3://finoffer-analytics/
  tenant_id={uuid}/
    event_type={type}/
      year={YYYY}/month={MM}/day={DD}/
        {timestamp}-{uuid}.jsonl.gz
     │
     ▼
AWS Glue Data Catalog
(crawler agendado ou registro manual de schema)
     │
     ▼
Amazon Athena (consultas SQL)
     │
     ▼
Product Analytics
```

### 8.2 Formato e Particionamento S3

**Formato MVP:** JSONL (JSON Lines) comprimido com gzip.
- Um evento por linha.
- Sem header.
- Leitura eficiente no Athena com `ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'`.

**Particionamento:** `tenant_id/event_type/year/month/day/`
- Permite queries filtradas por tenant sem ler dados de outros tenants (isolamento analítico).
- Athena cobra por dados escaneados — particionamento por data é essencial para controle de custo.

**Evolução futura:** Converter para Parquet com Glue ETL quando o volume justificar. Não no MVP.

**Retenção:** 90 dias de dados brutos (JSONL.gz) — suficiente para o laboratório. S3 Lifecycle rule para expiração automática.

### 8.3 Deduplicação

- `event_id` (UUID) é a chave de deduplicação.
- **MVP simples:** verificação por event_id em memória (bloom filter no Analytics Worker, resetado periodicamente). Aceitável para laboratório com baixo volume e reprocessamento eventual.
- **Alternativa mais robusta:** DynamoDB com TTL de 48h para deduplicação persistente — avaliado se reprocessamento frequente se tornar necessário.

### 8.4 Dead Letter Queue

- SQS DLQ para `finoffer-analytics-events` com política de maxReceiveCount=3.
- Eventos na DLQ são alertados via CloudWatch Alarm (item nos alertas críticos).
- Reprocessamento manual: mover mensagens da DLQ de volta para a fila principal após diagnóstico.

### 8.5 Idempotência no Analytics Worker

- O Analytics Worker deve ser idempotente: reprocessar a mesma mensagem não deve criar evento duplicado no S3.
- Garantia: verificação de `event_id` antes de escrever no batch. Arquivos S3 têm nome determinístico apenas se quisermos evitar re-upload — para MVP, aceitar múltiplos arquivos com deduplicação na query Athena via `SELECT DISTINCT event_id`.

### 8.6 Controle de Custos do Athena

- Athena cobra por dado escaneado ($5/TB).
- Mitigações obrigatórias:
  1. **Particionamento** por `tenant_id/event_type/year/month/day` — a maior alavanca.
  2. **Compressão gzip** — reduz dados escaneados em ~80%.
  3. **Formato Parquet no futuro** — quando o custo de JSONL.gz justificar a migração.
  4. **Workgroup Athena com limite de scan por query** — ex: 1 GB por query para o MVP.
  5. **Não usar Athena para queries operacionais** — apenas analytics; o PostgreSQL atende queries operacionais.

---

## 9. Segurança e Governança

### 9.1 IAM — Princípio de Menor Privilégio

| Principal | Permissões necessárias |
|---|---|
| ECS Task Role (API + Worker) | `s3:PutObject` no bucket `finoffer-analytics` (prefixo específico por tenant) |
| Analytics Worker | `sqs:ReceiveMessage`, `sqs:DeleteMessage`, `sqs:ChangeMessageVisibility` na fila analytics |
| Athena (via IAM role de analista) | `s3:GetObject`, `s3:ListBucket` no bucket analytics; `glue:GetTable`, `glue:GetDatabase` |
| Glue Crawler | `s3:GetObject`, `s3:ListBucket`; `glue:CreateTable`, `glue:UpdateTable` |

### 9.2 Isolamento Multi-Tenant no Analytics

**Problema:** Consultas Athena por padrão podem escanear dados de todos os tenants.

**Solução no MVP:**
- Particionamento por `tenant_id` no S3 — queries bem escritas filtram por tenant automaticamente.
- **Sem row-level security no Athena (MVP):** para laboratório com um único analista, aceitar que o analista vê todos os tenants.
- **Para produção futura:** Athena com Lake Formation para row-level ou cell-level security — fora do escopo desta RFC.

**Dados sensíveis:**
- `customer_id` em eventos = UUID pseudonimizado do cliente. Nunca nome, CPF, e-mail.
- Nenhum campo de `data` deve conter conteúdo de prompt, resposta LLM completa, ou chave de API.
- Logs OTEL: `tenant_id` aparece como atributo de span — aceitável para operação. CPF/nome nunca nos logs.

### 9.3 Separação de Dados Operacionais e Analíticos

- PostgreSQL: dados operacionais e transacionais.
- S3 + Athena: eventos de negócio somente para leitura analítica.
- Sem queries diretas de Product Analytics no PostgreSQL de produção — risco de degradação e vazamento cross-tenant.

### 9.4 Retenção e Exclusão

- S3 Lifecycle: 90 dias para dados brutos analytics (configurável).
- Eventos não contêm dados pessoais reais (laboratório com dados sintéticos) — sem necessidade de exclusão por LGPD no MVP.
- **Para produção futura:** precisará de mecanismo de exclusão por `customer_id` nos arquivos S3.

---

## 10. Plano de Implementação Incremental

### Fase 1 — Fundação de Observabilidade (junto com Customer/Product Catalog)

**Must Have:**
- [ ] Habilitar OpenTelemetry SDK Python na API (auto-instrumentação FastAPI + SQLAlchemy)
- [ ] Configurar sidecar OTEL collector no ECS Task Definition
- [ ] Logs estruturados com `trace_id` e `tenant_id` em todos os módulos
- [ ] `correlation_id` propagado de HTTP → logs → SQS → Worker
- [ ] Dashboard operacional API (latência, erros, throughput)
- [ ] Dashboard Worker (backlog SQS, mensagens processadas, DLQ)
- [ ] Alertas críticos: API indisponível, DLQ, 5xx excessivo

**Should Have:**
- [ ] Métricas de Outbox (atraso, batch size)

### Fase 2 — Eventos de Produto (junto com Offer Management e Application Workflow)

**Must Have:**
- [ ] Tabela `outbox_analytics_events` no banco (mesmo mecanismo ADR-007)
- [ ] Fila SQS `finoffer-analytics-events` (separada das propostas)
- [ ] Analytics Worker: validação, deduplicação, batch flush S3
- [ ] Schema S3 com particionamento `tenant_id/event_type/year/month/day`
- [ ] Glue Data Catalog — schema manual para os 3 primeiros eventos
- [ ] Athena — consulta de validação básica
- [ ] Eventos: `proposal_submitted`, `proposal_status_changed`, `offer_clicked`

**Should Have:**
- [ ] Eventos: `recommendation_served`, `offer_viewed`
- [ ] Glue Crawler agendado para novos eventos
- [ ] Workgroup Athena com limite de scan por query

### Fase 3 — Analytics Completo (junto com AI Assistant)

**Could Have:**
- [ ] Evento `assistant_interaction_completed`
- [ ] Dashboard AI Assistant (tokens, latência, custo estimado)
- [ ] Alerta LLM provider — falhas recorrentes
- [ ] Conversão JSONL → Parquet (se volume justificar)

**Out of Scope (MVP):**
- Kinesis Firehose
- Glue ETL complexo
- dbt
- Amazon QuickSight
- CDC
- Streaming analytics
- Lake Formation com row-level security
- Plataforma de governança de dados

---

## 11. Critérios de Aceite

A proposta permite responder:

| Pergunta | Resposta |
|---|---|
| Como instrumentar a API e o Worker? | OTEL Python SDK auto-instrumentação; sidecar OTEL collector no ECS |
| Como identificar uma requisição em logs e traces? | `correlation_id` propagado HTTP → logs → SQS → Worker; `trace_id` em cada log |
| Como detectar falhas operacionais? | CloudWatch Alarms nos thresholds definidos na seção 7.3 |
| Como Product Analytics recebe eventos? | Athena sobre S3 particionado por tenant/event_type/data |
| Como garantir que eventos transacionais não sejam perdidos? | Outbox Pattern (ADR-007) — evento só sai do banco após commit da transação de domínio |
| Como consultar os eventos no Athena? | `SELECT * FROM analytics.events WHERE tenant_id = 'X' AND event_type = 'offer_clicked' AND year = '2026' AND month = '11'` |
| Como evitar duplicidade? | `event_id` UUID único por evento; Analytics Worker verifica antes do flush |
| Como controlar custos no Athena? | Particionamento + compressão + workgroup com limite de scan |
| Como evoluir o pipeline? | JSONL → Parquet é uma mudança no Analytics Worker + Glue Crawler; sem reescrever a arquitetura |

---

## 12. Riscos

| Risco | Probabilidade | Impacto | Mitigação |
|---|---|---|---|
| Overhead de OTEL degradar latência da API | Baixa | Médio | Sampling configurável; benchmark antes de habilitar em prod |
| Eventos analíticos atrasando transações de domínio | Baixa | Alto | Outbox é assíncrono — a transação de domínio não espera o evento ser publicado |
| Custo S3+Athena crescendo além do esperado | Baixa (laboratório) | Baixo | Lifecycle rules 90 dias; workgroup com limite de scan |
| Analytics Worker concorrendo com Proposal Worker por recursos | Média | Médio | Workers separados ou roteamento por tipo de mensagem com filas separadas |
| Schema de eventos quebrando após mudança de domínio | Média | Médio | `schema_version` no envelope; versionamento explícito |
| Dados sensíveis vazando em eventos | Baixa (laboratório) | Alto | Revisão de código obrigatória antes de adicionar campos a eventos |

---

## 13. Questões em Aberto

| # | Questão | Necessário em | Bloqueia |
|---|---|---|---|
| OQ-1 | O Analytics Worker será um processo separado ou integrado ao Worker de propostas (roteamento por tipo)? | Fase 2 | Pipeline analítico |
| OQ-2 | Deduplicação: bloom filter in-memory ou DynamoDB com TTL? | Fase 2 | Confiabilidade de deduplicação |
| OQ-3 | Acesso ao Athena: quem pode consultar quais dados? IAM individual ou role compartilhada de analista? | Fase 2 | Controle de acesso analítico |
| OQ-4 | Thresholds de alertas: definir após primeiras semanas de operação do MVP | Fase 1 | Calibração dos alertas |
| OQ-5 | OTEL collector: sidecar no ECS Task ou agente standalone? Impacto no custo do Fargate (vCPU/memória do sidecar) | Fase 1 | Configuração do ECS |

---

## 14. Recomendação Final

**Adotar a arquitetura proposta nesta RFC para o MVP.**

Razões:
1. **Reutilização de infraestrutura:** Outbox + SQS já planejados (ADR-007) — o pipeline analítico adiciona apenas uma fila SQS e um S3 bucket, sem nova infraestrutura fundamentalmente diferente.
2. **OpenTelemetry já configurado:** `config.py` tem `otel_enabled` — habilitar é uma linha; a instrumentação é o trabalho real.
3. **S3 + Athena é o mínimo viável para analytics SQL:** sem servidor, pay-per-query, sem gestão de cluster. Para laboratório, o custo será negligenciável.
4. **Incrementalidade:** Fase 1 pode ser entregue junto com Customer/Product Catalog; Fase 2 junto com Offer Management; Fase 3 junto com AI Assistant. Sem bloquear nenhum módulo de domínio.

**O que esta RFC não decide (requer aprovação separada):**
- Thresholds definitivos de alertas (pós-observação).
- Arquitetura do Analytics Worker (separado vs integrado ao Proposal Worker).
- Mecanismo de deduplicação persistente (bloom filter vs DynamoDB).

---

## 15. Alternativas Consideradas

### Kinesis Data Firehose

**Rejeitado para o MVP.** Para volumes de laboratório (dezenas a centenas de eventos/dia), Firehose adiciona custo fixo e complexidade operacional sem benefício proporcional. Kinesis Firehose tem um custo mínimo de ~$0.029/GB — para laboratório, o custo seria desprezível, mas a complexidade de configuração e debugging não justifica. SQS + Worker batch flush atinge o mesmo resultado.

**Reconsiderar se:** volume de eventos ultrapassar 100k/dia ou se a latência de analytics precisar cair para segundos (Firehose entrega para S3 em 60s ou 1MB de buffer).

### Amazon QuickSight

**Fora do escopo.** Para o MVP, Athena + SQL é suficiente para Product Analytics. QuickSight adiciona custo por usuário e complexidade de setup sem benefício demonstrável para um laboratório.

### CDC (Change Data Capture) sobre PostgreSQL

**Rejeitado.** CDC com Debezium/DMS capturaria mudanças direto do PostgreSQL sem depender do Outbox. Porém, adiciona complexidade operacional significativa (connector Kafka/DMS, schema registry) e cria acoplamento direto ao banco operacional. O Outbox Pattern (ADR-007) já resolve o problema de forma mais simples e alinhada com a arquitetura existente.

---

*RFC-003 — Em revisão. Decisões pendentes de aprovação listadas na seção 13.*
