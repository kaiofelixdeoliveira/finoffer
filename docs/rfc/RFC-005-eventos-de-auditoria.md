# RFC-005 — Eventos de Auditoria

**Status:** Aceito  
**Data:** 2026-12-09  
**Aprovação:** 2026-12-09  
**Autor:** FinOffer Engineering  
**Revisores:** —

---

## Contexto

O requisito R8 inclui FR-12 (registrar eventos de auditoria). A arquitetura descreve o módulo Audit como transversal: identifica tenant, correlation ID, ator, ação e timestamp, e é consumido pelos demais módulos. O PRD (fluxo 5.2, passo 6) pede que a auditoria registre cada transição de estado da proposta.

O RFC-004 (aceito) deixou a auditoria das transições de proposta para o épico de R8. Hoje o módulo `audit` é só um stub e não tem router registrado. O AGENTS.md proíbe adicionar um router sem tarefa explícita.

Esta RFC trata só de FR-12. As métricas operacionais e de negócio (FR-18) já têm desenho aceito no RFC-003.

## Problema

1. Não existe modelo nem contrato de escrita para eventos de auditoria.
2. O ADR-010 define apenas o contexto de tenant (`X-Tenant-Id`), sem identidade de usuário. "Ator" precisa de uma definição para o MVP.
3. Não está definido o que é auditado, em que transação o evento é gravado, nem o que ele pode conter (evitar dados pessoais).
4. Não está definido como a auditoria é consultada, dado que não pode haver router sem tarefa explícita.

## Proposta

### Modelo

Tabela `audit_events`, modelo `AuditEvent` estendendo `TenantBase`:

| Campo | Descrição |
|---|---|
| `tenant_id` | Do `TenantBase`, nunca de entrada do cliente |
| `occurred_at` | Momento do fato auditado |
| `actor_type` | `api`, `worker` ou `system` |
| `actor_id` | Opcional, reservado para o JWT do ADR-010 em produção; nulo no MVP |
| `action` | Texto no formato `recurso.verbo`, por exemplo `application.created` |
| `resource_type` | Por exemplo `application` |
| `resource_id` | UUID do recurso |
| `correlation_id` | Opcional; o mesmo `correlation_id` do Outbox (ADR-007, RFC-004) |
| `details` | JSON com metadados do fato, sem dados pessoais |

O registro é **append-only**: o serviço não expõe atualização nem exclusão.

### Escrita

`audit.service.record_audit_event(session, ...)` usa a **sessão do chamador**, na mesma transação do fato auditado, como o Outbox. Não faz commit próprio. Se a gravação falhar, a transação inteira falha: a auditoria é obrigatória.

### O que é auditado no MVP

Só o ciclo de vida da proposta, que cumpre o passo 6 do fluxo 5.2 do PRD:

| Ação | Quem grava | Quando |
|---|---|---|
| `application.created` | API | Na mesma transação de `POST /v1/applications` |
| `application.processing` | Worker | No claim (`PENDING -> PROCESSING`) |
| `application.approved` / `application.rejected` | Worker | Na decisão (`PROCESSING -> estado final`) |

Duplicatas e mensagens descartadas não geram evento de transição, porque nenhuma transição aconteceu.

### Ator no MVP

Não há identidade de usuário (ADR-010). O ator é o componente: `api` ou `worker`. `actor_id` fica nulo e reservado para quando `get_tenant_id()` passar a ler um JWT.

### Privacidade

`details` carrega apenas identificadores e status (por exemplo `{"from": "PENDING", "to": "PROCESSING"}`). Nunca CPF, nome, renda, score ou qualquer atributo do cliente. Os testes verificam isso.

### Consulta

**Sem router no MVP**, em respeito ao AGENTS.md. O serviço expõe uma função interna de leitura filtrada por tenant, usada pelos testes e por um futuro router. A consulta operacional é feita por SQL. Criar um router somente leitura exige uma tarefa explícita à parte.

### Relação com analytics e Outbox

Auditoria e analytics são coisas distintas. `audit_events` não é exportada para S3 e não passa pelo Outbox. O RFC-003 continua responsável pelos eventos de produto.

## Alternativas Consideradas

### A. Reaproveitar `outbox_events` como trilha
O Outbox é transitório e exige limpeza periódica (ADR-007), e seus eventos têm outro propósito. Rejeitada.

### B. Apenas logs estruturados
Barato, mas não é imutável, não é consultável por tenant e depende da retenção do CloudWatch. Insuficiente para auditoria. Rejeitada como solução única; os logs continuam existindo por outro motivo (RFC-003).

### C. Event sourcing
Tornaria a auditoria o estado de verdade do domínio, uma mudança de arquitetura desproporcional ao MVP. Rejeitada.

### D. Auditoria em processo ou serviço separado
Adiciona um serviço e uma publicação assíncrona, com risco de perder eventos. Rejeitada para o MVP.

## Impactos

- Nova tabela `audit_events`, com migration gerada por Alembic.
- O módulo `application_workflow` passa a depender do módulo `audit` (`service.py` e `processor.py`). A direção de dependência segue a arquitetura: `audit` não depende de nenhum módulo de domínio.
- A API e o worker passam a gravar uma linha de auditoria por transição, dentro da mesma transação.

## Riscos

- Auditoria obrigatória significa que uma falha ao gravá-la desfaz a transição. É intencional, mas torna o banco um ponto único de falha também para a trilha.
- O claim e a decisão do worker são transações separadas (RFC-004), então cada uma grava seu próprio evento. Uma queda entre as duas deixa `application.processing` sem o evento final até a retomada.
- Sem router, a trilha só pode ser lida por SQL até alguém autorizar uma API.

## Decisões da Aceitação

As perguntas abertas foram resolvidas com a recomendação deste RFC:

1. **Auditoria obrigatória:** sim. Uma falha ao gravar o evento desfaz a transição.
2. **Ator:** por componente (`api`, `worker`, `system`). `actor_id` fica nulo e reservado para o JWT do ADR-010.
3. **Escopo do MVP:** apenas o ciclo de vida da proposta.
4. **Router:** não haverá router de auditoria neste épico. Criá-lo exige uma tarefa explícita à parte (AGENTS.md).

## Recomendação

Aceitar o contrato acima com as decisões da seção anterior. A implementação das stories de auditoria pode começar.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — módulo Audit e fluxo da proposta
- [PRD.md](../PRD.md) — FR-12 e fluxo 5.2
- [ADR-007](../adr/ADR-007-outbox-pattern.md) — Outbox e correlation_id
- [ADR-010](../adr/ADR-010-autenticacao-mvp.md) — contexto de tenant sem identidade de usuário
- [RFC-004](RFC-004-contrato-application-workflow.md) — decisão 4: auditoria das transições fica no R8
- [RFC-003](RFC-003-observabilidade-e-analytics-produto.md) — métricas e analytics
