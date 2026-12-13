# ADR-014 — Vector store e modelo de embeddings para o RAG do Assistente de IA

**Status:** Aceito  
**Aprovação:** 2026-12-12, pelo dono do projeto (pedido explícito para aceitar)  
**Data:** 2026-12-12

---

## Contexto

O épico AI Assistant (R7, FR-13) exige recuperação de trechos da documentação de produtos, isolada por tenant, para que o assistente responda com base em evidência. Hoje não há índice, embeddings nem armazenamento vetorial.

Restrições: PostgreSQL é o banco principal (ADR-002); isolamento por tenant em shared schema (ADR-003); nenhum recurso AWS e nenhum `terraform apply` (C-AWS); sem self-hosting no MVP; `tenant_id` sempre de `get_tenant_id()`.

## Opções

| Critério | A. pgvector no PostgreSQL existente | B. Vector store gerenciado externo | C. Busca textual sem embeddings (full-text do PostgreSQL) |
|---|---|---|---|
| Isolamento por tenant | Coluna `tenant_id` + filtro obrigatório, mesmo padrão do resto do banco | Depende do fornecedor; exige namespace por tenant | Mesmo padrão de coluna |
| Infra nova | Extensão `vector` no Postgres 16 local e no RDS futuro | Novo serviço e nova conta | Nenhuma |
| Qualidade semântica | Boa com embeddings | Boa | Baixa para perguntas parafraseadas |
| Custo e dependências | Extensão + provider de embeddings (a definir) | Assinatura + provider de embeddings | Nenhum |
| Conformidade C-AWS | Atende (a extensão roda no Postgres já planejado) | Atende se não for AWS; viola se for OpenSearch/Bedrock KB | Atende |

## Decisão proposta

Opção **A: pgvector**, com coluna `tenant_id` obrigatória e índice filtrado por tenant. A comparação com a opção C (full-text) não é pré-requisito desta decisão; fica como tarefa de avaliação da AIA-04, e o resultado pode revisar este ADR por nova revisão.

**Pendente, fora deste rascunho:** o modelo de embeddings. Ele usa provider, e por ADR-009 não há provider concreto até o ADR de seleção (ADR-013) ser aceito com evidência. Até lá, o RAG roda com embeddings mock determinísticos.

## Consequências

- Migração Alembic para `vector` e tabela de trechos, com `TenantBase`.
- Dimensão do vetor depende do modelo de embeddings, a definir depois.
- Sem ADR aceito, AIA-04 não começa.

## Perguntas em aberto

1. Qual modelo de embeddings, e ele entra no ADR-013 ou em ADR próprio?
2. Chunking e versionamento da documentação: quem publica e como um documento é reindexado?
3. Aceitável ter a extensão `vector` no Postgres do RDS de produção?
