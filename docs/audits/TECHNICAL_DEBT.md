# Technical Debt and Improvement Plan

## Architecture risks

- **Large modular monolith:** dozens of Django apps operate through one settings module, database connection/tenant context, deployment unit and Redis. Cross-app imports and shared middleware mean local changes can have system-wide effects. Improve with explicit service boundaries and dependency rules before considering service extraction.
- **Tenant soft links:** global user to tenant profile/role references are UUID fields rather than database foreign keys. This is appropriate for schema separation but requires reconciliation, cleanup, and careful provisioning transactions. Add periodic orphan metrics and lifecycle invariants.
- **Domain logic is distributed:** important workflows are split between views, serializers, services, signals and tasks. Document transaction boundaries and state machines; centralize only duplicated rules after tests establish behavior.
- **Two independently versioned frontends duplicate packages and design primitives.** Define shared API contracts/tokens or publish a small internal package if maintenance burden is material.
- **API contract drift risk:** a static `backend/openapi.yaml` sits alongside runtime `drf-spectacular` config and many router actions. Add a documented schema generation/review process and keep frontend types aligned.
- **Documentation drift:** root README and deploy guide include setup/production claims that differ from current Compose details (e.g., migration/seeding language and platform frontend deployment). Reconcile operational docs to executable artifacts.

## Reliability and security priorities

1. Make CSRF behavior explicit and tested for JWT cookie authentication on all unsafe API methods.
2. Review and constrain public `verify-account` data disclosure; remove public password-validity response if no longer essential.
3. Retire legacy plaintext decryption fallback after a data inventory and migration plan.
4. Centralize private upload storage and authorization, then enforce by path/storage class.
5. Verify proxy trust (`NUM_PROXIES`, forwarded header overwrite) and production TLS/certificate configuration.
6. Define idempotency and task retry/dead-letter behavior for payment callbacks, outbox delivery and cross-tenant scans.
7. Build explicit backup/restore and schema migration runbooks for PostgreSQL plus media; validate in a non-production restore drill.

## Performance and maintainability priorities

- Capture endpoint query counts and p95 latency; tune high-traffic list/report APIs with eager loading and pagination.
- Review indexes against real filters and PostgreSQL query plans.
- Bound bulk import/export/report generation; stream or queue memory-heavy work.
- Set Gunicorn and Celery concurrency from actual VPS/DB connection budgets.
- Add queue/task duration, retry and per-tenant failure monitoring; ensure one Beat instance.
- Track React Query key invalidation, logout/tenant switch cache clearing and duplicate fetches.
- Establish lint/type/test checks and CI status as release gates; inspect `.github/workflows/` rather than inferring they run successfully.

## Product/configuration alignment

- Clarify product branding/naming: source and docs use EduSekai and School Sansar, while project context uses South Point School.
- Clarify production public-site hosting: the root production Compose stack contains tenant frontend but not the separate platform `frontend`.
- Clarify whether production is Compose-only or systemd-managed; repository has no systemd unit.
- Consolidate environment variable reference generated from settings and frontend build args; ensure `.env.production.example`, Compose and settings agree.
- Use one source of truth for schema/API capability documentation and actual deployment topology.

## Limits

These are architecture-level actions based on source review, not implementation instructions or a prioritized production backlog. No source code was changed and no fixes were made in this analysis.
