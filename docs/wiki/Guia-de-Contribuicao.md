# Guia de Contribuição

## Fluxo de branches

```
feature/minha-feature
        │
        ▼
    develop  ◄── integração contínua
        │  (CI verde)
        ▼
    homolog  ◄── pré-produção (promoção automática)
        │  (validação manual + aprovação)
        ▼
    stable   ◄── versão estável versionada (release workflow)
        │
        ▼
     main    ◄── branch padrão do repositório
```

**Regras:**
- Nunca commite diretamente em `main`, `homolog` ou `stable`
- PRs de features apontam para `develop`
- Promoção develop → homolog é automática após CI verde
- Release (homolog → stable → main) é manual via workflow

## Criando uma branch de feature

```bash
git checkout develop
git pull origin develop
git checkout -b feature/minha-feature
```

Nomeação: `feature/`, `fix/`, `docs/`, `chore/`

## Commits (Conventional Commits)

```
<tipo>(<escopo>): <descrição curta>

[corpo opcional]

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
```

Tipos: `feat`, `fix`, `docs`, `chore`, `ci`, `refactor`, `test`

Exemplos:
```
feat(customer): adicionar endpoint GET /v1/customers/{id}
fix(eligibility): corrigir isolamento de tenant na consulta
docs(adr): registrar ADR-012 para decisão X
```

## Antes de abrir uma PR

Checklist obrigatório:

```bash
make lint       # deve passar sem erros
make typecheck  # deve passar sem erros
make docker-up  # para testes de integração
make test       # incluindo integração
```

Verificações manuais:
- [ ] Nenhum `tenant_id` vem de request body, query params ou cliente
- [ ] Novo modelo de domínio estende `TenantBase`
- [ ] Decisão arquitetural tem ADR ou RFC registrado (ver política abaixo)
- [ ] Sem secrets hardcodados
- [ ] Migration gerada com `make db-revision` se houver mudança de schema

## Política de ADR/RFC Obrigatório

**Toda decisão arquitetural relevante precisa de um ADR ou RFC aceito antes de ser implementada.**

Requer **ADR** (`docs/adr/ADR-NNN-slug.md`):
- Escolha de tecnologia, biblioteca ou framework novo
- Mudança em padrão arquitetural (isolamento, autenticação, comunicação entre módulos)
- Alteração de schema com impacto multi-módulo
- Mudança em CI/CD ou processo de release
- Revisão de ADR anterior

Requer **RFC** (`docs/rfc/RFC-NNN-slug.md`):
- Nova funcionalidade com impacto cross-módulo
- Mudança de contrato de API pública
- Integração com serviço externo novo

PRs que implementam decisões sem ADR/RFC são revertidas, independentemente do CI.

## Gates de CI

Todos devem passar antes do merge:

| Gate | O que verifica |
|------|---------------|
| Lint (ruff) | Estilo e imports |
| Type check (mypy) | Tipos estáticos strict |
| Testes unitários | Lógica sem banco |
| Testes integração | PostgreSQL + Redis reais |
| AI Review (Claude Haiku) | Correctness, tenant isolation, segurança |
| Security scan | Vulnerabilidades de dependências + bandit |

O AI Review posta um comentário na PR com findings e bloqueia o merge apenas em findings `critical` ou `high`.

## Variáveis de secrets necessárias

Para o AI Review funcionar, o repositório precisa do secret:

```
ANTHROPIC_API_KEY = sk-ant-...
```

Configure em: GitHub → Settings → Secrets and variables → Actions.

## Revisão de código

- Pelo menos 1 aprovação humana para PRs em `develop`
- O AI Review não substitui a revisão humana — complementa
- Findings de AI Review `medium` e `low` são informativos, não bloqueiam

## Dúvidas

Abra uma issue ou consulte os [ADRs e RFCs](ADRs-e-RFCs) para entender o contexto das decisões.
