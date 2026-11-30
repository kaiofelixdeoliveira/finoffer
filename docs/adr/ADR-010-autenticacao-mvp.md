---
title: "ADR-010 — Estratégia de Autenticação para o MVP"
template: decision-record
version: 1.3.0
category: decisions
status: final
created: "2026-11-30"
updated: "2026-11-30"
sources:
  - src/finoffer/dependencies.py
  - docs/ARCHITECTURE.md
  - docs/PRD.md
  - docs/adr/ADR-003-multitenancy.md
---

# ADR-010 — Estratégia de Autenticação para o MVP

## Status

Aceito — 2026-11-30. Decisão do time de engenharia do FinOffer.

## Contexto

O FinOffer é um laboratório fictício sem usuários reais, dados financeiros reais ou exposição pública. Ainda assim, o modelo de multitenancy (ADR-003) exige que toda requisição carregue um contexto de tenant válido — o `tenant_id` nunca pode vir de parâmetros do cliente.

A função `get_tenant_id()` em `src/finoffer/dependencies.py` já é o único ponto de resolução do tenant em toda a aplicação. O NFR-06 do PRD define autenticação "adequada ao ambiente de desenvolvimento" para o MVP.

Duas forças em tensão:
- **Simplicidade de desenvolvimento**: nenhum provedor de identidade externo, nenhum token a gerenciar durante a construção dos módulos de domínio.
- **Fronteira limpa para produção**: a migração para JWT real não deve exigir mudanças nos módulos de domínio, apenas na implementação interna de `get_tenant_id()`.

## Decision drivers

1. Não bloquear a implementação dos módulos de domínio por dependência de infraestrutura de identidade.
2. Garantir que `tenant_id` nunca venha de parâmetros do cliente — invariante do ADR-003.
3. Manter a migração para produção confinada a um único ponto de mudança.
4. Não introduzir complexidade operacional (Identity Provider, chaves de assinatura, JWKS) antes que haja necessidade real.

## Options considered

| Opção | Prós | Contras |
|---|---|---|
| **A. Sem autenticação (trust-all)** | Zero fricção no desenvolvimento | Nenhuma barreira entre tenants; viola ADR-003 desde o início |
| **B. `X-Tenant-Id` header sem assinatura** (escolhida) | Simples; isola tenants sem infra externa; ponto único de mudança | Sem verificação de identidade; adequado apenas para laboratório |
| **C. JWT completo desde o MVP** | Produção-ready desde o início | Requer Identity Provider ou biblioteca de verificação; bloqueia início do desenvolvimento de domínio |
| **D. API Key por tenant** | Mais seguro que header simples | Gestão de chaves; adiciona complexidade sem benefício real para laboratório |

A opção A viola o invariante central de multitenancy e foi descartada. A opção C é válida, mas antecipa complexidade operacional que o MVP não justifica. A opção D adiciona gestão sem benefício proporcional para um laboratório sem exposição.

## Decision

**Adotar `X-Tenant-Id` header HTTP para o MVP, sem verificação de assinatura.**

`get_tenant_id()` em `src/finoffer/dependencies.py` extrai e valida o UUID do header `X-Tenant-Id`. Requisições sem o header retornam `401 Unauthorized`. Requisições com UUID inválido retornam `400 Bad Request`.

Quando o ambiente evoluir para produção, `get_tenant_id()` passará a extrair o `tenant_id` do claim do JWT verificado — sem qualquer mudança na assinatura da função nem nos módulos de domínio que dependem de `TenantId`.

## Consequences

**Facilita:**
- Desenvolvimento de todos os módulos de domínio sem dependência de infraestrutura de identidade.
- Testes de integração com `tenant_id` explícito e determinístico via header.
- Migração futura para JWT confinada a `get_tenant_id()` — zero impacto nos módulos de domínio.

**Restringe:**
- Esta estratégia é **adequada apenas para laboratório/desenvolvimento**. Não deve ser usada em ambiente com dados reais ou exposição externa.
- Não há verificação de que o caller tem permissão para operar sob o tenant informado — qualquer valor de UUID é aceito.
- Testes de integração devem sempre passar `X-Tenant-Id` explicitamente; a ausência do header deve ser testada como caso de erro.

**Trabalho criado:**
- Ao evoluir para produção: implementar verificação JWT em `get_tenant_id()` e registrar ADR de autenticação de produção.
- Documentar no `.env.example` como gerar UUIDs de tenant para testes locais.

## Confirmation

A decisão se mantém enquanto:
1. O FinOffer operar exclusivamente como laboratório sem dados reais.
2. Nenhum endpoint for exposto publicamente.

A revisão deve ocorrer antes de qualquer deploy em ambiente com tráfego externo ou dados sensíveis.

## Links

- [ADR-003](ADR-003-multitenancy.md) — Shared schema + tenant_id: invariante que esta decisão preserva
- [PRD.md](../PRD.md) — NFR-06: "Autenticação e autorização adequadas ao ambiente de desenvolvimento"
- `src/finoffer/dependencies.py` — implementação de `get_tenant_id()` e `TenantId`
