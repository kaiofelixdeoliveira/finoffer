# ADR-013 — Vector store e embeddings para o RAG por tenant

**Status:** Aceito
**Data:** 2026-12-12
**Aprovação:** 2026-12-12 (dono do projeto delegou a decisão)
**Story:** AIA-04 (R7 — AI Assistant)

---

## Contexto

O AIA-04 entrega a recuperação (RAG, FR-13) sobre a documentação de produtos do tenant. A PRD do épico (questão aberta 3) exige um ADR para o vector store e para o modelo de embeddings antes da implementação (ADR-011). Restrições já aceitas:

- **ADR-002 / ADR-003:** PostgreSQL 16, shared database + shared schema + `tenant_id`; `tenant_id` só de `get_tenant_id()`.
- **ADR-009 / AGENTS.md:** nenhum provider LLM concreto antes de ADR de seleção (AIA-03). Embeddings são chamadas a um modelo externo, portanto seguem a mesma regra.
- **Épico:** sem recurso AWS, sem PII em prompts persistidos, logs, spans e métricas, sem cache semântico.
- O CI e o `docker-compose` usam `postgres:16` sem a extensão `pgvector`.

## Decisão

1. **Vector store: `pgvector` no PostgreSQL existente**, em tabela própria `knowledge_chunks` (módulo `ai_assistant`), estendendo `TenantBase`. Sem serviço novo (OpenSearch, Qdrant, Pinecone).
2. **Isolamento por tenant em duas camadas:** (a) toda consulta do repositório recebe `tenant_id` obrigatório e o aplica no `WHERE` **antes** da busca por similaridade; (b) teste de integração com dois tenants prova que o tenant A nunca recupera nem cita fontes do B. O RLS citado no ADR-003 ainda não existe no código e **não** é pré-requisito deste ADR.
3. **Embeddings atrás de uma interface própria** `EmbeddingProvider` (Protocol, `embed(texts) -> list[list[float]]`), separada de `LLMProvider`. O MVP implementa apenas um `HashEmbeddingProvider` **determinístico e local** (sem SDK, sem rede), usado em testes e em desenvolvimento. **Nenhum modelo de embeddings concreto é escolhido aqui**: a escolha segue o processo do AIA-03 (avaliação + ADR próprio).
4. **Dimensão fixa em 384** na coluna `vector(384)`, distância cosseno e **busca exata**, sem índice ANN (HNSW/IVFFlat) no MVP: com índice compartilhado entre tenants o pgvector aplica o filtro de `tenant_id` depois da varredura aproximada e pode devolver menos que top-k ou nada. A busca usa o índice B-tree de `tenant_id` e ordena exatamente por distância; o corpus por tenant é pequeno. Índice ANN só com particionamento por tenant ou varredura iterativa, em novo ADR. A tabela registra `embedding_model` por chunk; trocar de modelo/dimensão exige migração e reindexação (aceito como custo).
5. **Ingestão:** documentos de produto em texto/Markdown por tenant, divididos em chunks de ~800 caracteres com sobreposição de 100, preservando `document_id`, `source` (título/slug) e posição para citação. Reingestão do mesmo `document_id` substitui seus chunks (idempotente). Só documentação de produto; ingestão não aceita dados de cliente.
6. **Recuperação:** top-k (padrão 4) com **limiar mínimo de similaridade** configurável; abaixo dele a resposta é "sem informação suficiente" (nenhuma fonte citada). Cada resultado devolve `document_id`, `source` e trecho.
7. **Sem PII:** a pergunta do cliente não é persistida nem logada; logs e spans do RAG registram apenas `tenant_id`, `request_id` (ADR-012), contagens e latências.
8. **Infra de dev/CI:** trocar a imagem do Postgres para `pgvector/pgvector:pg16` no `docker-compose.yml` e no workflow de CI, e criar a extensão por migração Alembic nova. Esta mudança de CI é coberta por este ADR.

## Alternativas Consideradas

| Alternativa | Prós | Contras | Decisão |
|---|---|---|---|
| **A. pgvector no PostgreSQL** | Sem serviço novo; transação e `tenant_id` no mesmo banco (ADR-002/003); suportado no RDS; custo zero | Escala limitada vs. engine dedicada; exige imagem com a extensão | **Recomendada** |
| B. OpenSearch / Qdrant | Escala e filtros avançados | Novo serviço, custo e operação; AWS fora do escopo; isolamento extra a provar | Rejeitada para o MVP |
| C. Pinecone ou vector store SaaS | Gerenciado | Dado de tenant sai da plataforma; contrato externo; sem rede liberada | Rejeitada |
| D. FAISS/índice em memória por tenant | Simples, sem extensão | Perde estado no restart; difícil de operar no worker/ECS | Rejeitada |
| E. Embeddings via API de provider já agora | Qualidade real | Viola ADR-009 (provider concreto antes da avaliação) | Rejeitada; fica para ADR do AIA-03 |

## Consequências

**Positivas:** isolamento no mesmo modelo de dados já adotado; testes de isolamento diretos; troca futura do modelo de embeddings sem tocar o domínio.

**Negativas / riscos:** o `HashEmbeddingProvider` não tem qualidade semântica real (serve ao contrato e aos testes; a qualidade só é medida após o ADR de modelo); troca de dimensão exige reindexação; a imagem do Postgres muda em dev e CI; busca vetorial compartilhada exige que o filtro de `tenant_id` nunca seja omitido (mitigado por assinatura obrigatória e teste).

## Fora de escopo

Provider concreto de embeddings, geração de resposta (AIA-06), tools (AIA-05), cache semântico, RLS, recurso AWS.

## Referências

[ADR-002](ADR-002-postgresql.md), [ADR-003](ADR-003-multitenancy.md), [ADR-009](ADR-009-adapter-llm-provider.md), [ADR-011](ADR-011-branch-strategy-ci-ai-review.md), [ADR-012](ADR-012-correlacao-de-requisicao.md), [RFC-002](../rfc/RFC-002-provider-llm-adapter.md), PRD do épico AI Assistant (FR-04, questão 3).
