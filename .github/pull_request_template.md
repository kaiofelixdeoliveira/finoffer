## Descrição

<!-- O que esta PR faz? Qual problema resolve ou qual feature adiciona? -->

## Ticket

<!-- Ref do ticket (ex: CUST-01 / ref 1.1) ou link para a issue -->

## Tipo de mudança

- [ ] Bug fix
- [ ] Nova feature
- [ ] Refactoring (sem mudança de comportamento)
- [ ] Docs / tickets
- [ ] CI / infra

## Checklist

- [ ] `make lint` passou sem erros
- [ ] `make typecheck` passou sem erros
- [ ] `make test` passou (incluindo `make docker-up` para testes de integração)
- [ ] Nenhum `tenant_id` vem de request body, query params ou cliente
- [ ] Todo novo modelo de domínio estende `TenantBase`
- [ ] Sem secrets hardcodados no código
- [ ] Migrations geradas com `make db-revision` (se houver mudança de schema)

## Como testar

<!-- Passos para reproduzir / verificar manualmente -->
