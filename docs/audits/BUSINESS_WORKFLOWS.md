# Business Workflows

Each workflow below is traced from checked-in route families and app responsibilities. Exact required payloads/state transitions depend on the named serializer/service; no undocumented transition is assumed.

## Platform signup and tenant provisioning

```mermaid
sequenceDiagram
  participant F as frontend get-started
  participant P as /api/payments + /api/billing
  participant E as eSewa/provider
  participant DB as public schema
  participant C as Celery reconcile task
  F->>P: signup/payment initiation
  P->>DB: create pending Payment/signup state
  P-->>F: payment handoff details
  F->>E: browser payment
  E-->>P: return/verification
  P->>DB: verify amount/signature/status
  C->>DB: reconcile pending signups
  C->>DB: provision Organization, tenant schema, owner/subscription
```

Evidence: `frontend/src/app/get-started/page.tsx`, `frontend/src/app/payment-success/page.tsx`, `backend/payments/urls.py`, `backend/payments/views.py`, `backend/payments/models.py`, `backend/organizations`, `backend/billing`, `payments.tasks.reconcile_signup_payments` in Celery settings. Existing root phase reports cover signup payment security/amount decisions; those are historical notes and should be reconciled with current source before implementation.

## Tenant login and daily dashboard

Tenant host → Next app proxy/layout → Axios `/api/auth/login/` → tenant username backend → global account lookup → HttpOnly cookies → `/auth/me/` role/permission data → dashboard route and hooks → tenant-scoped DRF ViewSet/APIView → schema-local ORM → React Query cache updates. Key sources: `tenant_frontend/src/lib/apiBase.ts`, `lib/axios.ts`, `hooks/useAuth.ts`, providers, `backend/accounts/*`, `backend/roles/*`, `backend/config/urls.py`.

## Student admission

Public admissions pages collect applications/enquiries and upload required documents via `/api/admissions/` routes (`students/admissions_urls.py`, `admissions_views`/related implementation); tenant staff review applications, manage seats/interviews/activity and convert accepted candidates into students and academic placement. `students` models include `AdmissionApplication`, `AdmissionDocument`, `AdmissionInterview`, `AdmissionActivityLog`, `AdmissionSeatLimit`, `AdmissionRequiredDocument`, plus Student/StudentLevel. Scheduled reminders are wired to admission follow-up/document tasks in `config/celery.py`. UI exists under `tenant_frontend/src/app/admissions` and dashboard student/admission routes; hooks/components under `src/hooks/useAdmissions.ts` and `src/components/dashboard/students/admission*`.

## Academic year and promotion

School configures years and structure via `/api/academics/` and `/api/calendar-events/`. Students are placed in levels/sections; promotion preview and execute endpoints (`students/urls.py`) produce history/placement changes across academic years. A backfill management command exists at `academics/management/commands/backfill_academic_years.py`. Root `PHASE_1_*` docs identify an ongoing year-FK design/backfill project, so current source and migration state should be treated as evolving. No backfill or migration was run.

## Fees: charge, collect and reconcile

Staff configure fee heads/structures/installments, charge a student or cohort, record manual payments, allocate payment against fee obligations, issue receipts, reverse payments, and review dues/follow-ups. Routes are in `backend/fees/urls.py`; logic is split across `charging.py`, `collection.py`, `dues.py`, `followups.py`, `receipts.py`, `services.py`. Online collection uses tenant gateway config/order and provider-specific initiation/callback/webhook/verification; `OnlinePaymentOrder` is reconciled periodically (`fees.tasks.reconcile_pending_online_payments`). Parent portal fee screens and payment callback routes surface balances/payment outcomes. Transaction locking/idempotency should be checked in each provider path before operational reliance.

## Examinations

Staff configure exam types and schedules/components, allocate seats/invigilation, enter marks, moderate/publish results, handle rechecks/supplementary and reports. Question bank supports questions/reviews/versions and blueprint-generated papers. UI routes cover examinations and question-bank subtrees; API routes and service modules are under `backend/examinations` and `backend/question_bank`. Models include audit/change records (`ExamMarkChange`, `PaperAccessLog`) and room/malpractice records. The source contains scheduled reminders for overdue/due marks.

## Communications and scheduled work

Announcements can be scheduled and Celery Beat publishes due items every five minutes. Notifications use in-app records and outbox events; the worker retries email/WhatsApp work and Beat recovers stale outbox rows. Other scheduled jobs send fee reminders/follow-ups, homework reminders, admission reminders, pending exam mark reminders, subscription refresh, payment reconciliation and system heartbeat. Schedule is in `backend/config/settings.py`; task implementation is in each named `tasks.py`.

## HR/recruitment and onboarding

Staff management supports employee/instructor records, leave applications/approval/balances, document checklists, onboarding/portal activation. Recruitment is a tenant module with public job openings/apply/status and staff routes for openings/applicants/interviews/panel options/conflicts; the dashboard has HR recruit/interview/offer-like pages. The source model list confirms jobs, applicants, applicant events, interviews and panelists, but no independent panelist application was found. Verify actual offer/onboarding transitions in `backend/recruitment` before describing them as automated.

## Other daily workflows

Attendance session/bulk marking and reports; timetable and substitutions; course content and assignment submission/grading; library issue/return/fines; inventory purchases/stock/asset tracking; transport routes/students/billing; payroll runs and payslips; health records/incidents; hostel allocation/vacating; front-office visitor/gate pass/post; PTM session/slot booking; certificates/ID cards/verification; expenses and cashbook. Each is exposed through the API prefix map and matching tenant dashboard pages/hooks.
