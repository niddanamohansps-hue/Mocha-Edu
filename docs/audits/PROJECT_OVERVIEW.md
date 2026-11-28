# Project Overview

## Verified identity and scope

The checked-in source identifies the product as **EduSekai / School Sansar**, a multi-tenant school ERP/SaaS, not a South Point School specific MIS. This report follows the repository implementation. The root `README.md` describes a public SaaS site plus a tenant school dashboard; the production Compose stack uses the School Sansar service/container names. No separate recruitment panelist app, standalone password-management app, or independently deployed admin dashboard was found in the tracked application structure. Recruitment exists inside the tenant dashboard and backend.

The repository has three application roots:

| Root | Role | Runtime |
|---|---|---|
| `backend/` | Django REST API, shared identity/organization/subscription data, tenant school domain apps | Django 5.2, DRF, PostgreSQL schemas, Redis, Celery |
| `frontend/` | Platform marketing, signup/onboarding, platform payment handoff | Next.js App Router, React 19, port 3000 in dev |
| `tenant_frontend/` | School tenant dashboard, public admissions/careers/payment pages and authenticated operations | Next.js App Router, React 19, port 3555 in dev |

The important architectural distinction is **schema multi-tenancy**. Shared apps (`accounts`, `organizations`, platform `payments`, `billing`) live in PostgreSQL `public`; operational apps are installed in each school schema. Django tenant middleware selects a tenant from the request host. Tenant profile/user and global account relationships cross schema boundaries through UUID soft links, while school operational records normally use ordinary Django foreign keys inside the tenant schema.

## Major capabilities found

Identity and tenant roles; school/student/staff/family management; admissions; academic years, programs, levels, sections and subjects; attendance; timetable; coursework/homework; exams and question papers; fees, online fee gateway integration, receipts and follow-ups; platform subscriptions and signup payment; notifications/email/WhatsApp/push; announcements; certificates/ID cards; inventory/assets; payroll; transport; library; health; hostel; front office; PTM; expenses; recruitment; system health and audit logging.

## Request and runtime shape

```mermaid
flowchart LR
  Browser --> PublicNext[frontend: platform site]
  Browser --> TenantNext[tenant_frontend: school dashboard]
  PublicNext -->|/api, cookies| Nginx
  TenantNext -->|same-origin /api or school host API| Nginx
  Nginx --> Django[Gunicorn / Django]
  Django -->|host selects schema| PG[(PostgreSQL public + school schemas)]
  Django --> Redis[(Redis cache / broker / results)]
  Redis --> Worker[Celery worker]
  Beat[Celery Beat] --> Redis
  Worker --> Django
  Nginx -->|static, public media, private X-Accel| Volumes[(static/media volumes)]
```

The production topology above is specified by root `docker-compose.prod.yml`, `deploy/nginx/*`, `backend/config/settings.py`, and `backend/config/celery.py`. The checked-in deployment is Docker Compose based; I did not find a systemd unit or a separate Ubuntu/Gunicorn/Nginx host deployment manifest. `backend/gunicorn.conf.py` configures Gunicorn. `backend/Dockerfile` and both frontend Dockerfiles build containers.

## Authentication at a glance

`accounts.User` is global and uses Django password hashing. Tenant requests authenticate from HttpOnly `access_token` JWT cookies; refresh JWTs are also HttpOnly cookies. Login resolves tenant-local username/profile identity against the public user. Membership is checked against the current tenant through `Profile` or `UserRole`, with platform superuser exception. Authorization is permission-codename RBAC in tenant schemas (`roles.permissions.HasPermission`). See [AUTHENTICATION_FLOW.md](AUTHENTICATION_FLOW.md).

## Limits of this discovery

The repository inventory includes 1,158 paths from `rg --files` under the selected exclusions; that includes generated/local artifacts and an embedded `backend/.venv` in addition to source. Binary media cannot be meaningfully reviewed as source. The full app and route inventories were enumerated, and core settings, routing, authentication, deployment, model declarations, frontend API clients, and representative business code were inspected. The breadth of domain view/service implementations is documented by module and route family; this is not a claim that every line of every test, migration, generated asset, or vendored package was manually audited. No database connection, migrations, application startup, tests, deployment commands, or external provider calls were made.

### Coverage ledger

- [x] Enumerated repository paths, top-level roots, Django app names, frontend route/component/hook/type trees, config manifests and explicit URL route declarations.
- [x] Read core Django settings, root/public URL configuration, authentication and tenant membership helpers, RBAC permission checker, subscription guard, cookie/crypto/Sentry helpers, Celery setup, Docker/Gunicorn/entrypoint and Nginx deployment files.
- [x] Enumerated model class declarations across first-party Django apps and reviewed frontend package manifests/API clients/proxies/providers at architectural level.
- [x] Created all requested architecture/workflow/security/performance/deployment reports with source-grounded module maps.
- [ ] Deep-read every endpoint implementation and serializer in all domain apps; inspect each object-level authorization/queryset and transaction boundary.
- [ ] Deep-read all migrations and tests; compare generated OpenAPI with current runtime routes.
- [ ] Inspect live DB schema/data, production environment, provider dashboards, DNS/TLS, Nginx overrides and service process state (not accessible from repository review).

The unchecked source-review items are a deliberate accuracy boundary: conclusions above do not assert those files were inspected line by line. The highest priority follow-on phase is endpoint-level authorization/IDOR and transaction review in students/admissions, fees/payments, exams/marks, recruitment and file-download paths.

## Documentation map

See [COMPLETE_FOLDER_STRUCTURE.md](COMPLETE_FOLDER_STRUCTURE.md), [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md), [BACKEND_ARCHITECTURE.md](BACKEND_ARCHITECTURE.md), [FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md), [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md), [API_DOCUMENTATION.md](API_DOCUMENTATION.md), [AUTHENTICATION_FLOW.md](AUTHENTICATION_FLOW.md), [BUSINESS_WORKFLOWS.md](BUSINESS_WORKFLOWS.md), [SECURITY_AUDIT.md](SECURITY_AUDIT.md), [PERFORMANCE_AUDIT.md](PERFORMANCE_AUDIT.md), [DEPLOYMENT_ARCHITECTURE.md](DEPLOYMENT_ARCHITECTURE.md), and [TECHNICAL_DEBT.md](TECHNICAL_DEBT.md).
