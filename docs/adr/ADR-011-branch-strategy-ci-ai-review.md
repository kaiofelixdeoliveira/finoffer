# ADR-011 — Estratégia de Branches, Pipeline de CI e Revisão por IA

**Status:** Aceito
**Data:** 2026-11-30
**Autores:** Time FinOffer

---

## Contexto

O projeto FinOffer cresceu além de um único branch `main`. Precisamos de um fluxo de integração que:

- Separe código em desenvolvimento ativo de código estável em produção
- Garanta qualidade via múltiplos gates automatizados antes de qualquer merge
- Inclua uma camada de revisão de código por IA para detectar issues de segurança, tenant isolation e correctness que análise estática convencional não cobre
- Exija que toda decisão arquitetural relevante gere um ADR ou RFC antes de ser implementada

---

## Decisão

### Estrutura de Branches

```
main       ← branch padrão; código aceito, CI verde, pronto para qualquer deploy
develop    ← integração contínua; PRs de features apontam aqui
homolog    ← espelho de pré-produção; promovido automaticamente de develop via workflow
stable     ← versão estável versionada; atualizada via release workflow com tag semver
```

**Fluxo:**

```
feature/* → develop → (CI verde) → homolog → (validação manual) → release workflow → stable + main
```

**Regras:**
- Nenhum commit direto em `main`, `homolog` ou `stable` — apenas via PR ou workflow automatizado
- `develop` aceita PRs de feature branches
- Promoção para `homolog` é automática quando o CI passa em `develop`
- Release corta tag semver (`v0.x.y`) de `homolog` ou `stable` via workflow manual

### Gates de CI (`.github/workflows/ci.yml`)

Todos os jobs devem passar antes do merge:

| Gate | Ferramenta | Falha bloqueia merge? |
|------|------------|----------------------|
| Lint | ruff check + format | Sim |
| Type check | mypy strict | Sim |
| Testes unitários | pytest (sem banco) | Sim |
| Testes de integração | pytest + PostgreSQL 16 + Redis 7 | Sim |
| Revisão por IA | Claude Haiku via API | Sim (findings critical/high) |
| Security scan | pip-audit + bandit | Sim |
| CI Passed (summary) | job de agregação | Gate final |

### Revisão por IA (`.github/scripts/ai_review.py`)

- Modelo: `claude-haiku-4-5` (referência de avaliação — ver ADR-009)
- Recebe o diff da PR, analisa correctness, segurança, tenant isolation e async correctness
- Posta comentário na PR com findings classificados por severidade (critical/high/medium/low)
- Falha o CI apenas em findings `critical` ou `high`
- Secret necessário: `ANTHROPIC_API_KEY` nos segredos do repositório
- Findings de style/formatting ignorados (já cobertos por ruff/mypy)

### Política de ADR/RFC Obrigatório

Toda decisão que se enquadre em qualquer critério abaixo **deve ter um ADR ou RFC registrado e aceito antes de ser implementada**:

**Requer ADR:**
- Escolha de tecnologia, biblioteca ou framework novo
- Mudança em padrão arquitetural (isolamento, autenticação, comunicação entre módulos)
- Alteração de schema de banco com impacto em múltiplos módulos
- Mudança em política de CI/CD, branch strategy ou processo de release
- Decisão que contradiga ou revise um ADR anterior

**Requer RFC:**
- Nova funcionalidade com impacto cross-módulo (observabilidade, analytics, eventos)
- Mudança de contrato de API pública
- Integração com serviço externo novo

**Implementações sem ADR/RFC são revertidas** na revisão da PR, independentemente de o CI ter passado.

Esta regra é registrada no AGENTS.md e verificada pelo gate de AI Review.

---

## Alternativas Consideradas

### Branch strategy com `release/*`
Branches de release (`release/0.2.x`) permitem hotfixes em paralelo. Rejeitado no MVP: equipe pequena, complexidade desnecessária. Pode ser adotado quando o projeto tiver múltiplas versões em produção simultâneas.

### Revisão por IA com GPT-4
Rejeitado: projeto usa Claude como referência de avaliação de LLM (ADR-009). Consistência no toolchain.

### Revisão por IA apenas em comentários sem bloquear CI
Rejeitado: findings de tenant isolation bypass e injeção de SQL são riscos reais que devem bloquear merge.

### Usar `production` como nome do branch estável
Rejeitado: `stable` reflete melhor a semântica — é o código de qualidade comprovada, não necessariamente o branch de deploy (deploy é responsabilidade de infra via ECS/Fargate, ver ADR-005).

---

## Consequências

**Positivas:**
- Fluxo previsível: feature → develop → homolog → stable → main
- Qualidade garantida por 6 gates independentes antes do merge
- Revisão de código por IA detecta bugs de tenant isolation que testes unitários podem não cobrir
- Histórico de decisões completo via ADRs/RFCs obrigatórios

**Negativas:**
- `ANTHROPIC_API_KEY` precisa ser configurado como secret no repositório GitHub
- Tempo de CI aumenta ~2-3 minutos com o gate de revisão por IA
- PRs que não geraram ADR/RFC serão bloqueadas na revisão — requer disciplina do time

---

## Referências

- ADR-006 — GitHub Actions e OIDC
- ADR-009 — Estratégia de adapter LLM e seleção de modelo
- `.github/workflows/ci.yml`
- `.github/workflows/promote-homolog.yml`
- `.github/workflows/release.yml`
- `.github/scripts/ai_review.py`
