# System Architecture

## Context

EduSekai is a multi-school SaaS MIS/ERP. Each HTTP request to Django is routed by hostname through `django_tenants.middleware.main.TenantMainMiddleware` (configured in `backend/config/settings.py`). Shared account, domain, organization and platform billing/payment records use the public schema; school-facing business data and tenant RBAC use the selected school schema. `Organization` is a `TenantMixin` model with UUID primary key; `Domain` is the `DomainMixin` model (`backend/organizations/models.py`).

```mermaid
flowchart TB
  subgraph Web
    Marketing[frontend Next.js :3000]
    School[tenant_frontend Next.js :3555]
  end
  Marketing --> Edge[Nginx :80/:443]
  School --> Edge
  Edge -->|/api, /admin| API[Gunicorn Django :8000]
  Edge -->|/, /_next/static| School
  API -->|public schema| Public[(PostgreSQL public)]
  API -->|tenant selected from Host| Tenant[(PostgreSQL tenant schemas)]
  API --> Cache[(Redis cache DB configured by REDIS_CACHE_URL)]
  API -->|task enqueue| Broker[(Redis Celery broker)]
  Scheduler[Celery Beat] --> Broker
  Broker --> Worker[Celery worker]
  Worker --> Public
  Worker --> Tenant
  Worker --> Integrations[Email / WhatsApp / Web Push / payment gateways]
  Edge --> Static[static/media volumes]
```

## Main boundaries and coupling

1. **Identity/platform boundary:** `accounts.User` is global; tenant `Profile.user_id` and `roles.UserRole.user_id` are UUID-based references, not cross-schema database FKs. Login backend and authentication helpers bridge them. Cleanup commands `accounts/management/commands/audit_orphans.py` and `audit_unlinked.py` exist because the database cannot enforce those relationships.
2. **Tenant domain boundary:** domain apps share the current schema implicitly through Django's connection/search path. This is a strong isolation boundary when tenant middleware/host mapping is correct, but it means service code that switches schemas or loops tenants needs careful restoration and transaction discipline.
3. **Platform subscription enforcement:** `billing.enforcement.SubscriptionWriteGuard` is global middleware that intercepts API write methods and can return 402 before view permissions. Billing/auth/health are excluded. It couples all write APIs to subscription status.
4. **Frontend API boundary:** both Next apps call Django with Axios and credentials. The tenant frontend selects same-origin `/api` for production or school-subdomain port 8000 in local development (`tenant_frontend/src/lib/apiBase.ts`). Nginx forwards the host so Django can pick the tenant.
5. **Background work:** Django settings configure Celery discovery. Worker, Beat, Redis, web app and DB are all required for scheduled reminders, outbox recovery, reconciliations and asynchronous delivery.

## Request sequence

```mermaid
sequenceDiagram
  participant B as Browser
  participant N as Nginx / Next
  participant D as Django API
  participant T as Tenant middleware
  participant P as PostgreSQL
  B->>N: HTTPS host school.example/api/...
  N->>D: Forward request + Host + X-Forwarded-Proto
  D->>T: TenantMainMiddleware resolves Domain
  T->>P: Activate public or tenant schema
  D->>D: JWT cookie auth, tenant membership, endpoint permission
  D->>P: ORM operation in active schema
  D-->>B: JSON, file response or error
```

## Configuration sources

`backend/config/settings.py` is the runtime authority. `.env.production.example` lists deployment knobs. Production Compose adds DB/Redis host overrides and expected DB identity. `NEXT_PUBLIC_API_SAME_ORIGIN` is a frontend build arg; `NEXT_PUBLIC_TURNSTILE_SITE_KEY` is also compiled into the tenant frontend. Backend settings include mandatory production encryption/integrity keys, PostgreSQL, CORS, cookie/JWT lifetimes, email, CAPTCHA, WhatsApp, Redis, Celery, Sentry and TLS settings. Actual environment values are intentionally not reproduced.

## Runtime caveat

Root `docker-compose.prod.yml` is the production topology. `backend/docker-compose.yml`, `backend/docker-compose.prod.yml`, `frontend/docker-compose.yml`, and `tenant_frontend/docker-compose.yml` also exist and should be reconciled operationally before assuming they all describe the same release. The README and deployment guide are human-maintained and not proof that a live host matches them.
