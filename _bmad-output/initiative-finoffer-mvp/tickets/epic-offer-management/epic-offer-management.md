---
type: epic
id: 5
title: "Offer Management"
parent: initiative-finoffer-mvp
covers: ["R5"]
after: [4]
sources:
  - _bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md
  - docs/PRD.md
  - docs/rfc/RFC-003-observabilidade-e-analytics-produto.md
companions:
  - _bmad-output/initiative-finoffer-mvp/tickets/epic-offer-management/prd-epic-offer-management/prd-epic-offer-management.md
refined: true
status: planned
risk: medium
---

# Epic: Offer Management

## Description

Registro de interações do cliente com ofertas: impressão (oferta exibida) e clique (oferta selecionada). Os eventos são gravados de forma tenant-isolada, com referência ao cliente, ao produto e à posição da oferta na lista, e ficam disponíveis como base para as métricas de engajamento (CTR) definidas no RFC-003.

## Outcome

Cada exibição e clique de oferta fica registrado com `tenant_id` derivado do contexto autenticado, pronto para ser exportado ao pipeline de analytics. A API responde rapidamente e não expõe dados de outro tenant.

## Requirements

- **R5 (FR-07):** Registrar impressão de oferta — `POST /v1/interactions/impressions`.
- **R5 (FR-08):** Registrar clique em oferta — `POST /v1/interactions/clicks`.

## Constraints

- **C-TENANT:** `tenant_id` apenas de `get_tenant_id()`, jamais do corpo da requisição.
- **C-BASE:** O modelo de evento estende `TenantBase`.
- **C-REF:** Cliente e produto informados devem existir no tenant do chamador; caso contrário, 404 sem vazar dados de outro tenant.
- **C-NODET:** Registrar eventos não altera elegibilidade nem recomendação. O módulo não chama o engine de eligibility.
- **C-ANALYTICS:** O formato do evento segue `offer_viewed` e `offer_clicked` do RFC-003 (campos `offer_id`, `product_id`, `recommendation_id`, `position`, `channel`).

## Done when

- `POST /v1/interactions/impressions` e `POST /v1/interactions/clicks` gravam o evento e respondem 202.
- Cliente ou produto de outro tenant retorna 404.
- Payload inválido (posição negativa, UUID malformado) retorna 422.
- Testes automatizados cobrem: gravação de impressão e clique, tenant isolation, validação.
- `make test`, `make lint`, `make typecheck` passam.
- PR aberto em `develop` com CI verde.

## Boundaries

- Não exporta eventos para S3 nem publica em SQS. A exportação para analytics fica para uma story posterior, ligada ao RFC-003.
- Não calcula CTR. Métricas agregadas ficam fora deste épico.
- Não persiste recomendações. `recommendation_id` é um identificador informativo enviado pelo cliente, não validado contra tabela.
- Não expõe endpoint de leitura dos eventos.

## References

- [initiative-finoffer-mvp.md](_bmad-output/initiative-finoffer-mvp/initiative-finoffer-mvp.md) — R5, FR-07, FR-08
- [RFC-003](docs/rfc/RFC-003-observabilidade-e-analytics-produto.md) — eventos `offer_viewed` e `offer_clicked` (aceito)
- [epic-recommendation.md](_bmad-output/initiative-finoffer-mvp/tickets/epic-recommendation/epic-recommendation.md) — origem dos `product_id` e `recommendation_id`
- [AGENTS.md](/home/user/AGENTS.md) — restrições de tenant e separação de responsabilidades

## Notes

- Scaffolding existente em `src/finoffer/modules/offer_management/` (`router.py` com stubs de `/impressions` e `/clicks`, `models.py` e `service.py` vazios). Montado em `/v1/interactions`.
- Requer migration nova (`offer_events`), gerada com Alembic. Não é alteração de schema com impacto multi-módulo, então não exige ADR.
