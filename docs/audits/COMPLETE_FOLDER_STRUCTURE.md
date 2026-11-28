# Complete Folder Structure (Architectural Inventory)

The repository contains 1,158 paths in the `rg --files` inventory with common build/cache exclusions, although `backend/.venv` is present and contributes generated/vendor paths. The following is a complete top-level and application-domain map rather than reproducing every generated dependency file. Python app files generally follow `models.py`, `views.py`, `serializers.py`, `urls.py`, `services.py`, `tests*.py`, `admin.py`, `apps.py`, and `migrations/`; exceptions and modules are noted.

```text
.
├── backend/                 Django project and app packages
│   ├── config/              settings, tenant DB guards, WSGI/ASGI, Celery, health
│   ├── accounts/            shared identity, authentication, provisioning, JWT helpers
│   ├── organizations/       shared tenant and domain records
│   ├── payments/            shared school signup payment
│   ├── billing/             shared platform plans/subscriptions/invoices; tenant billing APIs
│   ├── core/                tenant audit, imports, health, dates, utility commands
│   ├── roles/ profiles/     tenant RBAC and identity soft-link profile
│   ├── students/ staff/ families/   people, admissions, HR, guardians
│   ├── academics/ course_content/ homework/ attendance/ timetable/
│   ├── examinations/ question_bank/ certificates/
│   ├── fees/ expenses/ payroll/
│   ├── notifications/ announcements/ ptm/ front_office/
│   ├── inventory/ transport/ library/ health/ hostel/ recruitment/ dashboard/
│   ├── media/               uploaded/runtime media area
│   ├── manage.py, requirements.txt, Dockerfile, docker-compose*.yml,
│   │   entrypoint.sh, gunicorn.conf.py, openapi.yaml
│   └── migrations/          per-app schema evolution (many numbered migrations)
├── frontend/                public platform Next.js app (marketing/signup)
│   └── src/app, src/components, src/lib, src/providers, public
├── tenant_frontend/         Next.js school tenant dashboard and public tenant flows
│   ├── src/app/             route groups for dashboard, admissions, verification, careers
│   ├── src/components/      dashboard/domain and shared UI components
│   ├── src/hooks/           React Query hooks by domain
│   ├── src/lib/              Axios, API base, formatting, CSV, payment helpers
│   ├── src/providers/        query, permissions, academic-year context
│   ├── src/types/            TypeScript API/domain DTOs
│   ├── public/               PWA manifest, service worker, icons, brand assets
│   └── tests/                Node tests for UI/source behaviors
├── deploy/nginx/             Nginx main and virtual host configuration
├── docs/                     operations/monitoring documentation
├── loadtest/                 Locust scenario and example user data
├── .github/                  workflows (CI/dependency/build automation)
├── .claude/, .vscode/        local agent/editor settings
├── root docker-compose.prod.yml, README.md, .env.production.example
└── existing audit/phase notes and architecture documents (root Markdown/DOCX)
```

## Django app responsibility index

**Shared/public schema:** `accounts` global `User`, login and identity provisioning; `organizations` `Organization`/`Domain` tenant routing; `payments` platform signup transaction; `billing` platform plans/subscriptions/invoices and enforcement. **Tenant schemas:** `core` audit/import/system health; `roles` RBAC; `profiles` identity/profile and institution settings; `students` enrolment, promotion, admissions; `staff` employees, instructor records, leaves and documents; `families` guardians and student links; `academics` school structure/years/calendar; `course_content` materials/assignments; `attendance`; `timetable`; `examinations`; `question_bank`; `homework`; `parent_portal`; `fees`; `expenses`; `payroll`; `notifications`; `announcements`; `certificates`; `inventory`; `transport`; `library`; `health`; `hostel`; `front_office`; `ptm`; `recruitment`; `dashboard` aggregations.

The authoritative app placement is `backend/config/settings.py` (`SHARED_APPS`, `TENANT_APPS`). The URL include map is `backend/config/urls.py`. `backend/.venv` is an environment, not project source, and should not be treated as first-party app code.

## Frontend route families

`frontend/src/app` includes the landing page, get-started/signup, and payment-success experience. `tenant_frontend/src/app` includes login and account flows, public admissions/status, verification routes, and a large `/dashboard` tree: academics, students/admissions/parents, staff/instructors/HR/recruitment/interviews/offers, attendance, timetable, coursework, examinations, fees, billing, inventory, library, payroll, transport, hostel, expenses, health, notifications, audit logs, institution roles/settings, PTM, and parent portal. The exact source inventory is visible under these paths; the frontend is Next.js App Router, not React Router.

## Configuration and operational files

Root: `.env.production.example`, `docker-compose.prod.yml`, `deploy/nginx/nginx.conf`, `deploy/nginx/conf.d/schoolsansar.conf`, `docs/MONITORING.md`, `loadtest/locustfile.py`. Backend: `config/settings.py`, `config/celery.py`, `config/wsgi.py`, `config/asgi.py`, `config/db_identity.py`, `config/db_guard.py`, `config/migration_gate.py`, `config/tenant_identity_guard.py`, Docker/Gunicorn/entrypoint/requirements. Frontends each have `package.json`, `next.config.ts`, TypeScript, ESLint, PostCSS, Dockerfiles and Compose development manifests. GitHub workflows are under `.github/workflows/`.

`tenant_frontend/AGENTS.md` contains Next version-specific agent guidance. It applies to changes in that subtree; this analysis made no source changes.
