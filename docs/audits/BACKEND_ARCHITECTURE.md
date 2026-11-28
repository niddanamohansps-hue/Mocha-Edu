# Backend Architecture

## Django setup and request pipeline

`backend/config/settings.py` declares Django 5.2, Django REST Framework, `django_tenants`, JWT token blacklist, CORS, `drf_spectacular`, and app lists. Middleware order begins with CORS, tenant resolution, security/session/common/CSRF/auth/messages/clickjacking, then `core.request_metrics.RequestMetricsMiddleware` and `billing.enforcement.SubscriptionWriteGuard`. DRF defaults to `accounts.authentication.JWTCookieAuthentication`, `accounts.tenant_access.IsTenantMember`, and `drf_spectacular` schema generation. A view can override these, so inspect endpoint-specific `permission_classes` before treating the default as universal.

`backend/config/urls.py` is the root router. It mounts the app URLs described in [API_DOCUMENTATION.md](API_DOCUMENTATION.md), plus health, imports, system health and protected media. `backend/config/public_urls.py` is a narrower shared-schema route set for health/admin/auth/payments/organizations/billing. Root media serving denies direct access to private prefixes; production Nginx repeats these blocks and offers an internal `/protected_media/` alias for authorized X-Accel downloads.

Useful line anchors from the checked-in tree: `config/settings.py` app placement at lines 74–112, middleware at 151–169, DB at 203–229, DRF auth/default permissions at 265–299, JWT at 380–386, Celery Beat at 492 onward, proxy/CORS/TLS near 559 onward; `config/urls.py` API mounts at 10–50 and private media guard at 55–81; `accounts/authentication.py:7`, `accounts/tenant_access.py:22–53`, `roles/permissions.py:4`, `billing/enforcement.py:31–50`, `config/celery.py:7–11`. Line numbers refer to this checkout and will shift when code changes.

## App map and principal models

| App | Responsibility and key models |
|---|---|
| `accounts` (shared) | Global `User`; `UserManager`; login, refresh, logout, password reset/change, provisioning and tenant access |
| `organizations` (shared) | `Organization`, `Domain`; tenant schema/domain routing |
| `payments` (shared) | Platform signup `Payment`, eSewa onboarding transaction |
| `billing` (shared + tenant-facing API) | `Plan`, `Subscription`, `Invoice`, `InvoiceCounter`; status, signup and write guard |
| `roles` | `Permission`, `Role`, `UserRole`; tenant RBAC/cache |
| `profiles` | `Profile`, `InstitutionProfile`; UUID user soft link and school identity |
| `students` | `Student`, `StudentLevel`, `AcademicHistory`, `PromotionRecord`, admission enquiry/application/document/interview/log/seat/document requirements |
| `staff` | `StaffMember`, `Instructor`, leave/balance/approval and document checklist models |
| `families` | `Parent`, `StudentParentRelation` |
| `academics` | `Program`, `AcademicLevel`, `Section`, `Subject`, assignment, `AcademicYear`, `CalendarEvent` |
| `course_content`, `homework` | `CourseContent`, `SubjectEnrollment`, `Assignment`, `AssignmentSubmission`; homework, attachments and progress |
| `attendance`, `timetable` | attendance sessions/student/staff rows/settings; periods/rooms/entries/substitutions |
| `examinations`, `question_bank` | exams, schedule/components, marks/change/recheck/results/grading/seats/duties/malpractice/supplementary/report; question/review/version/papers/blueprints/access logs |
| `fees`, `expenses`, `payroll` | fee structures/charges/payments/allocations/gateways/orders/installments/concessions; expense/cashbook; salary/runs/payslips/adjustments |
| `notifications`, `announcements` | inbox/outbox settings and events, push, alert logs; announcement and recipient |
| `certificates` | sequence/settings/certificate/integrity and ID-card token |
| `inventory`, `transport`, `library` | stock/purchase/asset; vehicles/routes/stops/student transport/bills; books/copies/loans/fines |
| `health`, `hostel`, `front_office`, `ptm`, `recruitment` | health profiles/incidents; hostel/rooms/allocation; visitor/gate/postal; sessions/slots; openings/applicants/events/interviews/panelists |
| `dashboard`, `core` | aggregate read APIs, audit log, import, system-health and shared helpers |

Detailed field-level relationships are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md). Model names are from each app's `models.py`; each app's migrations are the persistent schema history.

## Authentication and permissions

`accounts.authentication.JWTCookieAuthentication` reads `access_token`, validates the Simple JWT token, resolves the global user and calls `is_tenant_member`. The helper in `accounts/tenant_access.py` allows a public-schema request, platform superusers, or a tenant profile/user-role link. `roles.permissions.HasPermission` checks `roles.cache.role_permissions(request)` and supports a requested `active_role`; otherwise a permission granted by any held role passes. An `owner` role and platform superuser bypass granular checks. See [AUTHENTICATION_FLOW.md](AUTHENTICATION_FLOW.md).

The user model is `accounts.User` (`AbstractBaseUser`, `PermissionsMixin`, UUID key, globally unique username and nullable unique email). `accounts/managers.py` provides password-hashing manager methods. Cookie setters are in `accounts/utils/jwt_cookies.py`. `accounts/utils/crypto.py` encrypts temporary secrets with Fernet using mandatory production `FIELD_ENCRYPTION_KEY`, but has a legacy plaintext fallback on decrypt. Tenant RBAC grants are cached through Redis per `PERMISSION_CACHE_SECONDS`; the setting defaults to five minutes outside tests.

## Domain logic and transactions

Business logic is distributed across `services.py` and focused modules rather than a single service layer. Examples: fees (`charging.py`, `collection.py`, `dues.py`, `gateways.py`, `callbacks.py`, `razorpay.py`, `paylinks.py`, `reminders.py`, `receipts.py`, `tasks.py`); examinations (`marks.py`, `moderation.py`, `allocation.py`, `hall.py`, `ranking.py`, `progress.py`, `analytics.py`, `supplementary.py`); inventory (`services.py`, `asset_services.py`, `alerts.py`); certificates (`services.py`, `pdf.py`, `idcards.py`, `cbse.py`); student admission and promotion logic; notifications (`services.py`, `tasks.py`, `push.py`, `whatsapp.py`). Transactions and row-lock behavior are endpoint-specific; inspect each service before assuming atomicity. The tree uses `transaction.atomic()` in important multi-row operations and `transaction.on_commit()` for queued email delivery. The relevant code must be read for each workflow.

`core.audit.log_action` supplies the application audit log. `notifications` has email/WhatsApp outbox event models and retry/recovery tasks. `backend/config/celery.py` autodiscovers app `tasks.py` modules. Its Beat schedule is listed in [DEPLOYMENT_ARCHITECTURE.md](DEPLOYMENT_ARCHITECTURE.md).

## Serialization, pagination, errors, uploads

Domain serializers are app-specific (`serializers.py`, and special-purpose serializers like `paper_serializers.py`). ViewSets are used in several apps with DRF routers; other APIs use APIView/function views. `backend/config/settings.py` enables DRF throttling rates for selected sensitive public/auth/payment endpoints, but leaves global throttle classes unset. Pagination behavior is defined in settings and/or view classes; verify each endpoint. Error behavior typically uses DRF validation/permission exceptions, with Django middleware returning JSON for subscription lockout. Do not assume uniform error envelopes.

Upload storage uses Django `MEDIA_ROOT` (settings/env) and app-specific FileFields. Nginx serves public media and blocks private prefixes. Private download authorization and optional `USE_X_ACCEL_REDIRECT` are implemented in backend download views/config; actual production values are not available here.

## Signals, managers and migrations

Signals exist at least in `accounts/signals.py`, `profiles/signals.py`, `fees/signals.py`, and `expenses/signals.py`; inspect app `apps.py` for registration/import. `accounts.UserManager` is the custom manager identified. No custom manager/queryset pattern was established across all apps beyond roles cache/service abstractions. Migrations are per app, including long histories for examinations, fees, students and notifications. `backend/manage.py` routes migration commands through `config/migration_gate.py`, which requires explicit scope, apply confirmation, expected database identity, and stronger flags for destructive operations. This report did not run migrations or inspect live migration state.

## Operational and quality observations

The backend is a modular monolith with substantial cross-app imports: student/staff identity provisioning touches accounts/profiles/roles; fees invokes notifications and payment providers; examinations depends on academic structure, students and notifications; billing wraps every API write via middleware. This is manageable at current scale but raises regression risk. Existing tests are numerous and app-local; they were not run under the instruction to keep this analysis read-only and avoid verification commands not requested by developer guidance.
