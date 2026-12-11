# ADR-012 — Correlação de requisição (`request_id`) e propagação ao worker

**Status:** Aceito  
**Data:** 2026-12-09  
**Aprovação:** 2026-12-10

---

## Contexto

Dois documentos aceitos usam o nome `correlation_id` para coisas diferentes:

- **RFC-003 §7.1:** `correlation_id` é um UUID **gerado na entrada da requisição HTTP** e propagado por logs, traces e eventos, inclusive "para workers via atributo da mensagem SQS".
- **ADR-007, RFC-004 e RFC-005:** `correlation_id` é o **id da linha de Outbox**, a chave de idempotência do worker.

No Application Workflow (R6) o segundo significado já está implementado. Não é possível usar o mesmo nome para os dois sem quebrar a idempotência ou a correlação de requisição.

Na época em que o ADR foi escrito, o AUD-03 **não emitia nenhum identificador de requisição**: emitir um `request_id` próprio seria divergir do nome que o RFC-003 usa, e emitir `correlation_id` aumentaria a ambiguidade. A geração do id, a propagação ao worker e o tratamento do cabeçalho do cliente dependiam desta decisão e foram implementados depois dela (seção Implementação).

## Decisão

1. **Dois identificadores distintos.** `correlation_id` continua sendo a chave de idempotência (id da linha de Outbox). `request_id` é o identificador de correlação de requisição do RFC-003 §7.1.
2. **Gerar um `request_id` no servidor** na entrada HTTP e ligá-lo aos logs e à span do servidor.
3. **Propagação ao worker pelo payload do evento de Outbox**, no campo `request_id`. O worker o coloca nos logs e nas spans da mensagem, ao lado do `correlation_id`.
4. **Cabeçalho `X-Request-Id`.** A API aceita o valor enviado pelo cliente **somente se for um UUID canônico**; qualquer outro valor é descartado e substituído por um UUID gerado. O valor adotado é devolvido no cabeçalho `X-Request-Id` da resposta.

A regra do item 4 existe porque um valor livre enviado pelo cliente e gravado em logs, spans e eventos permitiria colocar dado pessoal (um CPF, um nome) na telemetria.

## Alternativas Consideradas

| Alternativa | Prós | Contras | Decisão |
|---|---|---|---|
| **A. Dois identificadores, propagação pelo payload** | Preserva a idempotência; reaproveita o Outbox | Nome diferente do RFC-003 | **Escolhida** |
| B. Reusar `correlation_id` para as duas coisas | Segue o RFC-003 ao pé da letra | Quebra a idempotência do worker (RFC-004) | Rejeitada |
| C. Propagar por atributo de mensagem SQS | É o que o RFC-003 cita | O publisher envia só o corpo; exige mudar o publisher e a mensagem | Rejeitada para o MVP |
| D. Não propagar ao worker | Nenhuma mudança de contrato | Sem correlação entre a requisição e o processamento assíncrono | Estado até a implementação |
| E. Ignorar sempre o `X-Request-Id` do cliente | Elimina o risco de dado pessoal | Perde a correlação com o sistema do cliente | Rejeitada (o item 4 trata o risco) |

## Decisões da Aceitação

A decisão foi aceita como recomendada, com os quatro itens:

1. Dois identificadores distintos: `correlation_id` (chave de idempotência do Outbox) e `request_id` (correlação de requisição).
2. O servidor gera um `request_id` na entrada HTTP e o liga aos logs e à span do servidor.
3. O `request_id` é propagado ao worker no payload do evento de Outbox.
4. O `X-Request-Id` do cliente só é aceito se for um UUID canônico, qualquer outro valor é substituído por um UUID gerado, e o valor adotado é devolvido no cabeçalho `X-Request-Id` da resposta.

## Consequências

- A API passa a gerar e emitir `request_id` em logs e spans.
- O payload do evento `proposal_submitted` ganha o campo `request_id`, uma mudança de contrato entre a API e o worker.
- A API passa a devolver `X-Request-Id`, uma mudança pequena no contrato público.
- O RFC-003 §7.1 continua válido na intenção. O nome do campo fica `request_id`, e `correlation_id` permanece reservado à idempotência.

## Implementação

Implementada no follow-up do ADR (depois do fechamento do épico de R8):

- `RequestContextMiddleware` gera o `request_id` ou adota o `X-Request-Id` do cliente apenas se for um UUID canônico (normalizado em minúsculas), liga o id aos logs e à span do servidor e o devolve no cabeçalho da resposta.
- `application_workflow/service.py` grava o `request_id` no payload do evento `proposal_submitted`. O `correlation_id` continua sendo o id da linha de Outbox.
- O worker lê o `request_id` do payload e o liga a logs e spans **somente se for um UUID canônico**, como já faz com `tenant_id` e `correlation_id`. Mensagens antigas, sem o campo, continuam sendo processadas.
- As respostas 500 não tratadas também devolvem o cabeçalho. O Starlette as cria em `ServerErrorMiddleware`, por fora de qualquer middleware da aplicação, então um `exception_handler(Exception)` reaproveita o id guardado no `scope` e mantém o corpo padrão `Internal Server Error`.

## Referências

- [RFC-003](../rfc/RFC-003-observabilidade-e-analytics-produto.md) — §7.1, correlação
- [ADR-007](ADR-007-outbox-pattern.md) — Outbox e `correlation_id`
- [RFC-004](../rfc/RFC-004-contrato-application-workflow.md) — idempotência do worker
- [RFC-005](../rfc/RFC-005-eventos-de-auditoria.md) — `correlation_id` nos eventos de auditoria
- `_bmad-output/initiative-finoffer-mvp/tickets/epic-audit-observability/` — épico de R8
