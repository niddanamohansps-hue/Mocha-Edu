# Deployment Architecture

## Checked-in production topology

Root `docker-compose.prod.yml` defines seven services: PostgreSQL 15 Alpine, Redis 7 Alpine, Django/Gunicorn backend, Celery worker, Celery Beat, tenant Next.js frontend, and Nginx. Named volumes persist PostgreSQL, Redis, media and static files. The backend, worker and Beat share a Docker image/config; frontend build args include same-origin API mode and public Turnstile key. Nginx publishes ports 80 and 443, routes `/api/` and `/admin/` to Django, other requests to Next, serves static/public media and blocks private media paths.

```mermaid
flowchart LR
  Internet --> N[Nginx :80/:443]
  N -->|/api, /admin| B[backend Gunicorn :8000]
  N -->|pages/assets| F[tenant frontend :3555]
  N -->|static/media aliases| V[(static_data / media_data)]
  B --> DB[(PostgreSQL 15 volume)]
  B --> R[(Redis 7 volume)]
  W[Celery worker] --> R
  Beat[Celery Beat] --> R
  W --> DB
  B --> DB
```

## Backend startup and web serving

`backend/Dockerfile` builds Python 3.11 slim, installs `backend/requirements.txt`, copies source and uses `entrypoint.sh`. The entrypoint waits for PostgreSQL only when `DATABASE=postgres`; migrations are opt-in via `RUN_MIGRATIONS_ON_START=true` and gated shared/tenant calls, and no auto-seeding occurs. Production Compose starts `gunicorn config.wsgi -c gunicorn.conf.py`. `gunicorn.conf.py` configures gthread workers/threads, timeouts, graceful timeout and max request recycling. Healthcheck calls `/api/health/`, which tests DB and cache.

## Background processing

`config/celery.py` creates Celery and autodiscovers task modules. Production Compose runs one worker service and one Beat service. Broker/result/cache URLs are environment-configured Redis databases. Beat runs jobs for homework reminders, subscription refresh, heartbeat, stale outbox recovery, announcements, pending fee/signup payment reconciliation, daily fee reminders, exam mark reminders and admission/follow-up reminders. Exactly one Beat process per environment is an operational requirement noted in settings comments.

## Frontend serving and API routing

The tenant frontend production Dockerfile builds/serves Next on 3555. With `NEXT_PUBLIC_API_SAME_ORIGIN=true`, the browser calls same-host `/api`; local tenant development uses `<school>.localhost:8000/api`. The separate platform `frontend` has port 3000 and its own Dockerfile/Compose manifest, but root production Compose does not define that public frontend service. This is a deployment gap/ambiguity: verify whether platform site is served elsewhere before assuming it is included in the production stack.

## TLS, static and media

Nginx config listens on port 80 in the checked-in vhost; Compose maps 443 too, but the inspected `schoolsansar.conf` did not contain an active TLS `listen 443 ssl` block or certificate paths. The deploy README describes obtaining certificates and enabling TLS. Django defaults `SECURE_SSL_REDIRECT` and trusted proxy HTTPS handling on in production, so a plain HTTP-only setup may redirect/fail unless proxy/TLS is correctly configured. HSTS defaults off pending confirmation. Nginx sets basic security headers, gzip, request size and upstream timeouts. Static/media volume aliases persist across container replacement; private media uses an internal X-Accel alias.

## Environment/configuration

`.env.production.example` declares DB credentials, `SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, certificate integrity keys, tenant base domain/login URL, TLS flags, Redis/Celery settings, Turnstile, WhatsApp, Razorpay, email, and Gunicorn sizing. Do not place actual values in reports. Django production startup requires encryption and certificate integrity material and non-local tenant base domain. Root Compose overrides `DB_HOST=db`, `REDIS_CACHE_URL` DB 1, Celery broker DB 2 and result DB 3. Confirm env example and settings remain aligned when deploying.

## Operational risks

- Root stack includes Nginx port 443 publication but checked-in vhost appears HTTP-only; TLS enablement must be verified before production.
- Platform marketing/signup frontend is absent from root production Compose although separate frontend artifacts exist.
- A container/image restart does not apply schema migrations by default. This is intentional safety, but release procedure must explicitly migrate each schema scope and handle partial success.
- If migration run is opted into at entrypoint, shared migration can complete and tenant migration fail; already-applied changes are not rolled back.
- Losing DB/media volumes or incomplete backup/restore procedures causes data loss. Compose alone does not configure off-host backups or restore drills.
- Redis persistence and high availability are not specified beyond a local named volume; loss affects queued tasks/cache, and Redis is a shared dependency.
- A second Beat instance can duplicate scheduled work. Celery delivery/retry/idempotency must be monitored.
- CPU-derived Gunicorn defaults may overcommit PostgreSQL on a small VPS; explicitly set `WEB_CONCURRENCY` and threads.
- `deploy/README.md` is a guide, not an executed or live-verified production configuration. No deploy command was run.

## Deployment model discrepancy

User context mentions Ubuntu, Nginx, Gunicorn and systemd. Source confirms Nginx/Gunicorn but the committed production model is Docker Compose; no systemd unit was found. Live infrastructure may differ and is outside repository verification.
