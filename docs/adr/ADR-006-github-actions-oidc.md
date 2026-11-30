# ADR-006 — GitHub Actions com OIDC para CI/CD e Deploy na AWS

**Status:** Aceito  
**Data:** 2026-11-30

---

## Contexto

O FinOffer precisa de um pipeline de CI/CD que automatize testes, build de containers e deploy na AWS sem expor credenciais de longa duração.

## Decisão

Adotar **GitHub Actions** com **AWS OIDC (OpenID Connect)** para autenticação sem credenciais estáticas.

Fluxo:
```
GitHub Actions → AWS OIDC → Assume IAM Role → ECR push → ECS deploy
```

O IAM Role assume permissões mínimas necessárias (least privilege), escoped para o repositório e branch.

## Alternativas Consideradas

| Alternativa | Prós | Contras | Decisão |
|---|---|---|---|
| GitHub Actions + OIDC | Sem credenciais de longa duração, nativo GitHub | Configuração inicial de OIDC/IAM | **Escolhido** |
| GitHub Actions + AWS Access Keys (Secrets) | Simples de configurar | Credenciais de longa duração — risco de segurança | Rejeitado |
| GitLab CI | Flexível | Não é o repositório principal do projeto | Rejeitado |
| AWS CodePipeline | Integração nativa AWS | Mais complexo, fora do ecossistema GitHub | Rejeitado |

## Consequências Positivas

- Sem credenciais de longa duração armazenadas no GitHub
- Token de curta duração gerado por cada execução do workflow
- IAM Role com permissões mínimas e escopo de repositório
- Auditoria nativa via CloudTrail

## Consequências Negativas

- Configuração inicial de OIDC provider e IAM Role é mais elaborada
- Necessita Terraform para provisionar o OIDC provider e as roles

## Estágios do Pipeline

**CI (todos os PRs e branches):**
- Lint (ruff / flake8)
- Type check (mypy)
- Testes automatizados (pytest)
- Build da imagem Docker

**CD (branch main):**
- Autenticação via OIDC
- Push da imagem para ECR
- Atualização da task definition do ECS
- Deploy no ECS Fargate

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 7
- NFR-08 (deploy automatizado)
