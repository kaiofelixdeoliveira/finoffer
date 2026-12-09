---
title: 'AUD-02 — Auditar o ciclo de vida da proposta'
type: feature
ticket: 2
created: '2026-12-09'
status: built
baseline_revision: '1823c87'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
---

## Intent

**Problem:** As transições da proposta não deixavam trilha (PRD, fluxo 5.2, passo 6; RFC-004, decisão 4).

**Approach:** Gravar um evento de auditoria na mesma transação de cada transição, com o serviço do AUD-01 (RFC-005).

## Code Map

- `src/finoffer/modules/application_workflow/service.py` — `application.created` (API)
- `src/finoffer/modules/application_workflow/processor.py` — `application.processing`, `application.approved` e `application.rejected` (worker)
- `tests/modules/application_workflow/test_application_audit.py` — 10 testes
- `tests/integration/test_worker_pg.py` — passa a verificar a trilha sob concorrência

## Implementation Notes

- Cada evento é gravado na transação da sua transição. Se a gravação falhar, a transição é desfeita: criação sem proposta, claim volta a `PENDING`, decisão volta a `PROCESSING`.
- O claim distingue o primeiro claim (`PENDING -> PROCESSING`, uma transição real, auditada) da retomada após queda (`PROCESSING -> PROCESSING`, não é transição, não gera evento). Antes, o claim aceitava os dois estados no mesmo `UPDATE`.
- Duplicata e estado final não geram evento, e uma mensagem de outro tenant não grava nada.
- `correlation_id` do evento é o `correlation_id` da mensagem (id da linha de Outbox). O `correlation_id` da mensagem agora é validado como UUID e uma mensagem com valor inválido é tratada como malformada.
- `details` só traz identificadores e status: `{"from","to"}` e, na criação, `customer_id` e `product_id`.
- Verificação inversa: engolindo a falha de auditoria no processador, os testes de claim e de decisão falham.
