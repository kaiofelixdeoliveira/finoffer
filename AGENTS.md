<!-- bmad:context -->
<!-- Verified 2026-11-30 against ad40eec. Managed by bmad-project-context; edits inside this block are replaced on refresh. Keep anything you want preserved outside the markers. -->

## FinOffer

Fictional financial-offers platform — practical lab for distributed systems, AWS, and AI engineering. Python 3.12 / FastAPI async / SQLAlchemy 2 async / PostgreSQL 16 / Redis / SQS worker. Planning docs in `docs/`, ADRs in `docs/adr/`, RFCs in `docs/rfc/`, tickets in `_bmad-output/`.

## Policy

- Never commit directly to `main`, `homolog`, or `stable`; PRs only via `develop`, CI must pass before merge. Follow Conventional Commits.
- **Every architectural decision must have an accepted ADR or RFC before implementation.** Technology choices, new libraries, cross-module contracts, CI/CD changes, and schema changes with multi-module impact require an ADR. New cross-module features, public API contract changes, and new external service integrations require an RFC. PRs implementing decisions without a registered ADR/RFC are reverted regardless of CI status. See ADR-011.
- Never modify `_bmad/`, applied migrations under `alembic/versions/`, or accepted ADRs without explicit task authorization.
- Never run `terraform apply` or create AWS resources without explicit approval from the project owner.
- No concrete LLM provider implementation until the technical evaluation is complete and an ADR is registered. Use only the `LLMProvider` interface (`src/finoffer/modules/ai_assistant/providers/base.py`). Mocks, interface extensions, and TODOs are allowed when requested. Claude Haiku is the reference model for comparison; the provider decision process is recorded in ADR-009.
- Never commit `.env`; it is untracked by design. Local config: `.env.example`. Runtime secrets: AWS Secrets Manager and IAM roles. CI/CD auth: GitHub Actions OIDC.
- **English** for code identifiers, comments, docstrings, commits, and technical logs. **Portuguese** for product docs, ADRs, RFCs, and planning documents, unless the document establishes another convention.

## Where things are

- API entry point: `src/finoffer/main.py` — registers module routers at `/v1/*`
- Worker entry point: `src/finoffer/worker.py` — SQS polling loop for async proposal processing
- Domain modules: `src/finoffer/modules/{customer,product_catalog,eligibility,recommendation,offer_management,application_workflow,ai_assistant,audit}/`
- Shared base models and `TenantBase`: `src/finoffer/shared/base.py`
- Dependency injection (tenant context, DB session): `src/finoffer/dependencies.py`
- Configuration (pydantic-settings, reads `.env`): `src/finoffer/config.py`
- Applied migrations: `alembic/versions/` — generated, never hand-edited
- Architecture decisions: `docs/adr/` — ADR-008 (module extraction policy), ADR-009 (LLM adapter strategy and model selection)

## Running and verifying

- `Makefile` is the dev entry point for all tasks (`make test`, `make lint`, `make typecheck`, `make migrate`).
- Integration tests (`tests/integration/`) need `make docker-up` first — they fail confusingly without it.
- `make typecheck` (mypy strict) is separate from `make test`; run both before submitting a PR.
- Alembic uses the **sync** psycopg2 URL (`DATABASE_URL_SYNC`), not the async asyncpg URL — never pass `postgresql+asyncpg://` to Alembic.

## Conventions that differ from defaults

- `tenant_id` must always come from `get_tenant_id()` in `dependencies.py` — **never from request body, query params, or any client-supplied field**. All domain models extend `TenantBase`.
- Every new domain model extends `TenantBase` (not bare `Base`) unless explicitly tenant-agnostic.
- Eligibility evaluation is deterministic and LLM-independent — side effects or non-determinism in `src/finoffer/modules/eligibility/` are defects.
- The AI assistant (`src/finoffer/modules/ai_assistant/`) does not decide eligibility, approve proposals, or perform financial calculations — those responsibilities belong to deterministic components.
- The `audit` module has no registered router in `main.py`; do not add one without an explicit task.

## Known pitfalls

- Using the async URL (`postgresql+asyncpg://`) in Alembic breaks migrations — use the psycopg2 sync URL.
- `tenant_id` from client input bypasses the shared-schema isolation model; always use the `TenantId` annotated dependency.

<!-- /bmad:context -->
