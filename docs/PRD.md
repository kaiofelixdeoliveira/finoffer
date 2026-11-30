# PRD — FinOffer

**Status:** Draft  
**Versão:** 0.1  
**Data:** 2026-11-30

---

## 1. Visão do Produto

O FinOffer é uma plataforma financeira fictícia que simula a disponibilização de ofertas de produtos financeiros personalizadas. Clientes podem consultar produtos, receber recomendações baseadas em seu perfil, verificar elegibilidade e solicitar propostas.

O projeto é um laboratório de engenharia — não conecta a sistemas bancários reais, não processa dados financeiros reais e não tem intenção comercial.

---

## 2. Personas

### Cliente Sintético
Perfil gerado sinteticamente com atributos como score de crédito, renda, histórico de produtos e segmento. Consulta ofertas e solicita propostas via API ou assistente de IA.

### Operador de Tenant
Configura produtos, regras de elegibilidade e parâmetros de recomendação por tenant. Acessa métricas operacionais.

---

## 3. Requisitos Funcionais

### Domínio: Customer

| ID | Requisito |
|---|---|
| FR-01 | Cadastrar e consultar clientes sintéticos |
| FR-17 | Isolar dados entre tenants (cliente pertence a um tenant) |

### Domínio: Product Catalog

| ID | Requisito |
|---|---|
| FR-02 | Cadastrar e consultar produtos financeiros |
| FR-03 | Consultar regras de elegibilidade de um produto |

### Domínio: Eligibility

| ID | Requisito |
|---|---|
| FR-04 | Avaliar elegibilidade de um cliente para um produto |

**Restrição:** Avaliação deve ser determinística, independente de LLM, reproduzível e auditável.

### Domínio: Recommendation

| ID | Requisito |
|---|---|
| FR-05 | Consultar ofertas disponíveis para um cliente |
| FR-06 | Recomendar e ordenar ofertas |
| FR-15 | Avaliar qualidade das recomendações |

### Domínio: Offer Management

| ID | Requisito |
|---|---|
| FR-07 | Registrar impressão de oferta |
| FR-08 | Registrar clique em oferta |

### Domínio: Application Workflow

| ID | Requisito |
|---|---|
| FR-09 | Solicitar proposta |
| FR-10 | Processar proposta de forma assíncrona |
| FR-11 | Consultar status de proposta |

### Domínio: AI Assistant

| ID | Requisito |
|---|---|
| FR-13 | Consultar documentação de produtos por linguagem natural (RAG) |
| FR-14 | Utilizar ferramentas controladas pelo assistente |
| FR-16 | Avaliar qualidade das respostas do assistente |

**Restrição:** O assistente não toma decisões financeiras finais. Elegibilidade é calculada pelo componente determinístico.

### Domínio: Audit

| ID | Requisito |
|---|---|
| FR-12 | Registrar eventos de auditoria |
| FR-18 | Expor métricas operacionais e de negócio |

---

## 4. Requisitos Não Funcionais

| ID | Requisito | Meta |
|---|---|---|
| NFR-01 | Latência de consulta de ofertas (sem LLM) | P95 ≤ 200 ms em ambiente de teste controlado |
| NFR-02 | Elegibilidade determinística | Resultado idêntico para mesmos inputs |
| NFR-03 | Cobertura de testes em operações críticas | Testes automatizados obrigatórios |
| NFR-04 | Idempotência de eventos assíncronos | Reprocessamento seguro sem efeitos duplicados |
| NFR-05 | Observabilidade básica | Logs estruturados, métricas, tracing |
| NFR-06 | Autenticação e autorização | Adequadas ao ambiente de desenvolvimento |
| NFR-07 | Isolamento de dados por tenant | Consultas sempre filtradas por tenant_id |
| NFR-08 | Deploy automatizado | Pipeline de CI/CD funcional |
| NFR-09 | Infraestrutura reproduzível | Terraform para todos os recursos AWS |
| NFR-10 | Controle de custos | Custo considerado em cada decisão de infraestrutura |

**Nota:** As metas de desempenho (NFR-01) devem ser medidas com carga sintética e documentadas com as condições do teste.

---

## 5. Fluxos Principais

### 5.1 Fluxo de Recomendação

```
Cliente → BFF → Recommendation → Product Catalog → Eligibility → Ranking → Resposta
```

1. Cliente solicita ofertas disponíveis
2. BFF encaminha ao módulo Recommendation
3. Recommendation consulta catálogo de produtos ativos
4. Para cada produto, Eligibility avalia se o cliente é elegível
5. Produtos elegíveis são rankeados
6. Resposta retorna lista ordenada de ofertas

### 5.2 Fluxo de Solicitação de Proposta

```
Cliente → API → PostgreSQL + Outbox → SQS → Worker → Atualização de Status
```

1. Cliente solicita proposta para uma oferta
2. API persiste a solicitação e registra evento no Outbox (transação local)
3. Outbox publica mensagem no SQS
4. Worker consome mensagem do SQS (idempotente)
5. Worker processa a proposta e atualiza o status
6. Auditoria registra cada transição de estado
7. Cliente pode consultar o status da proposta

### 5.3 Fluxo do Assistente de IA

```
Cliente → Assistente → RAG / Tools → Resposta
```

1. Cliente faz pergunta em linguagem natural
2. Assistente recupera documentação relevante via RAG
3. Assistente pode invocar tools controladas (consultar catálogo, verificar elegibilidade já calculada)
4. Resposta é gerada e avaliada
5. Assistente não executa solicitações financeiras diretamente

---

## 6. Escopo do MVP

### Incluído

- Clientes sintéticos
- Catálogo de produtos financeiros fictícios
- Avaliação de elegibilidade determinística
- Recomendação e ranking básico
- Impressão e clique em oferta
- Solicitação e processamento assíncrono de proposta
- Consulta de status de proposta
- Assistente de IA com RAG e tools
- Auditoria de eventos
- Métricas operacionais e de negócio
- Multitenancy via tenant_id
- Observabilidade básica
- Pipeline de CI
- Infraestrutura AWS como código

### Fora do Escopo

- Integração com sistemas bancários reais
- Dados financeiros ou pessoais reais
- Interface web ou mobile (somente APIs REST)
- Autenticação de usuários finais (escopo simplificado para MVP)
- Ambientes de staging e produção (somente desenvolvimento)
- SLAs de produção
- Gestão de fraude

---

## 7. Métricas de Sucesso

| Métrica | Meta |
|---|---|
| Fluxo de recomendação end-to-end funcionando | Sim |
| Elegibilidade com testes automatizados | Sim |
| Proposta processada de forma assíncrona | Sim |
| Outbox e idempotência validados | Sim |
| Assistente responde perguntas sobre produtos | Sim |
| Pipeline de CI executando | Sim |
| Deploy documentado na AWS | Sim |
