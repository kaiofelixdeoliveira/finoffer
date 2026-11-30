#!/usr/bin/env bash
# Configura branch protection rules para o repositório FinOffer.
# Execute na sua máquina local com: bash .github/scripts/setup-branch-protection.sh
#
# Pré-requisito: gh CLI autenticado com conta que tem admin no repositório
#   gh auth login
#   gh auth status  (deve mostrar seu usuário)

set -euo pipefail

REPO="kaiofelixdeoliveira/finoffer"

echo "==> Configurando branch protection rules para $REPO"
echo ""

# ── develop ──────────────────────────────────────────────────────────────────
# PRs obrigatórias, CI Passed requerido, 1 aprovação humana
echo "--> develop"
gh api -X PUT "repos/$REPO/branches/develop/protection" \
  --input - <<'EOF'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["CI Passed"]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": false,
    "required_approving_review_count": 1
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "block_creations": false,
  "required_conversation_resolution": true,
  "required_linear_history": false
}
EOF
echo "    OK: develop protegido"

# ── homolog ───────────────────────────────────────────────────────────────────
# Apenas via workflow (promote-homolog.yml) ou PR; CI Passed requerido; sem push direto
echo "--> homolog"
gh api -X PUT "repos/$REPO/branches/homolog/protection" \
  --input - <<'EOF'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["CI Passed"]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": false,
    "required_approving_review_count": 1
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "block_creations": false,
  "required_conversation_resolution": true,
  "required_linear_history": false
}
EOF
echo "    OK: homolog protegido"

# ── stable ────────────────────────────────────────────────────────────────────
# Apenas via release workflow; CI Passed requerido; sem push direto; sem deleção
echo "--> stable"
gh api -X PUT "repos/$REPO/branches/stable/protection" \
  --input - <<'EOF'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["CI Passed"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": false,
    "required_approving_review_count": 1
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "block_creations": false,
  "required_conversation_resolution": true,
  "required_linear_history": true
}
EOF
echo "    OK: stable protegido"

# ── main ──────────────────────────────────────────────────────────────────────
# Branch padrão; CI Passed requerido; sem push direto; histórico linear
echo "--> main"
gh api -X PUT "repos/$REPO/branches/main/protection" \
  --input - <<'EOF'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["CI Passed"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": false,
    "required_approving_review_count": 1
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "block_creations": false,
  "required_conversation_resolution": true,
  "required_linear_history": true
}
EOF
echo "    OK: main protegido"

echo ""
echo "==> Branch protection rules configuradas com sucesso!"
echo ""
echo "Resumo:"
echo "  develop  — PR obrigatória, 1 aprovação, CI Passed"
echo "  homolog  — PR obrigatória, 1 aprovação, CI Passed"
echo "  stable   — PR obrigatória, 1 aprovação, CI Passed, enforce_admins, histórico linear"
echo "  main     — PR obrigatória, 1 aprovação, CI Passed, enforce_admins, histórico linear"
echo ""
echo "Verifique em: https://github.com/$REPO/settings/branches"
