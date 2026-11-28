# Deep Backend Implementation Audit — Progress Record

**Current Status (Phase 2.3 Reconciled Baseline):**
- **Application Milestone:** 18 Applications Fully Source-Reviewed, 15 Applications Partially Source-Reviewed, 0 Applications Pending Discovery (33 first-party apps total).
- **Endpoint Milestone:** 598 Canonical Business Method Pairs Source-Reviewed out of 1,246 canonical business pairs (47.99%) and 1,709 resolver pairs (35.00%).
- **Execution Boundary:** Strict Read-Only Audit. Files marked reviewed only after line-by-line inspection. Zero application source files changed, zero runtime tests executed.

## Reviewed in this pass

| Area | Implementation inspected | Status |
|---|---|---|
| Tenant routing and DB safety | `config/settings.py`, `config/urls.py`, `config/public_urls.py`, `config/tenant_identity_guard.py`, `config/db_identity.py`, `config/db_guard.py`, `config/wsgi.py`, `manage.py` | Reviewed for configuration/entry behavior; not live-tested |
| Accounts | `accounts/models.py`, `managers.py`, `backends.py`, `authentication.py`, `tenant_access.py`, `serializers.py`, `urls.py`, `views.py`, `provisioning.py`, `signals.py`, `utils/jwt_cookies.py`, `utils/crypto.py`, `apps.py`, audit management commands | Production paths reviewed; account tests only sampled |
| Profiles | models, serializers, views, signals, utils, urls, apps | Reviewed |
| Roles | models, serializers, views, urls, permissions, cache, signals, constants, apps | Reviewed; test files for cache/seeding/audit read |
| Organizations | models, views, urls, apps | Reviewed |
| Platform signup payments | models, utils, services, views, tasks, urls | Reviewed; provider shared helpers still to inspect |
| Billing | models, services, signup, autopay, enforcement, tasks, URLs and principal views | Partial; large view/service files need a separate exact line review and tests |
| Inventory | models (13 models), services, asset_services, alerts, serializers, views, urls, admin, 3 migrations, 4 test suites | Reviewed end-to-end; tests not executed |
| Library | models (6 models), services, serializers, views, urls, admin, initial migration, 2 test suites (73 test methods) | Reviewed end-to-end; tests not executed |
| Payroll | models (6 models), services, serializers, views, run_views, my_views, pdf, urls, admin, 2 migrations, 3 test suites (104 test methods) | Reviewed end-to-end; tests not executed |
| Question Bank | models (11 models), services, paper_services, serializers, paper_serializers, views, paper_views, urls, 3 migrations, 3 test suites (81 test methods) | Reviewed end-to-end; tests not executed |
| Timetable | models (4 models), services, serializers, views, urls, admin, 2 migrations, test suite (28 test methods) | Reviewed end-to-end; tests not executed |
| Transport | models (5 models), services, serializers, views, urls, 3 migrations, 2 test suites (66 test methods) | Reviewed end-to-end; tests not executed |

Some initial multi-file terminal outputs were truncated, so only the individually reread files listed above count as reviewed. Migrations, admin implementations and most tests for these apps remain pending unless listed.

## Findings verified from implementation

### DB-001 — Inactive role assignments remain an authorization source

- **Severity:** Medium (confirmed authorization logic defect; exploitability depends on whether deployments use the model's `is_active=False` state as revocation).
- **Files:** `backend/roles/models.py:52` defines `UserRole.is_active`; `backend/roles/cache.py:37–45` builds grants from `UserRole.objects.filter(user=user)` without filtering active rows; `backend/accounts/tenant_access.py:41` treats any UserRole as tenant membership. `accounts/backends.py:56` has the same unfiltered membership fallback; `accounts/views.py:149` reports all assignments.
- **Behavior:** Marking a user's assignment inactive does not remove its role grants from `HasPermission` and does not remove tenant membership. `roles/views.py:39` uses `user_roles__is_active=True` for the role's displayed user count, which makes the authorization/count behavior inconsistent.
- **Scenario:** A tenant administrator or data operation deactivates a UserRole to revoke access. The user's cookie remains valid and permission checks still load the inactive role. `is_tenant_member()` also accepts the user if that was their only link.
- **Impact:** Access revocation by deactivation is ineffective; permissions can persist. This does not establish cross-tenant schema leakage.
- **Fix direction:** Decide whether inactive assignments are supported. If yes, filter `is_active=True` consistently in role cache, membership, authentication, `/me/` and role-scoped helpers; ensure cache invalidation fires on the field update (post_save already does). Add inactive-only and mixed active/inactive regression coverage.
- **Tests:** Existing `roles/tests_permission_cache.py` verifies role deletion and grant changes but contains no inactive-assignment case. No tests were executed in this pass.

### AUTH-001 — Public account-verification endpoint exposes password correctness

- **Severity:** Low (confirmed information disclosure; endpoint is explicitly rate-limited).
- **File:** `backend/accounts/views.py:202–241`, `VerifyAccountView.post`; `backend/accounts/urls.py:18`.
- **Behavior:** Given an existing email, POST may return `valid_password` based on `check_password`, in addition to `email_exists`/`username_exists`/`exists`.
- **Scenario/impact:** A caller can test guesses against a known email and receive an online password oracle. The endpoint's throttle is 5/minute in settings, but effective client identity depends on proxy configuration.
- **Fix direction:** Remove the password input/check; use the normal login endpoint for credential verification. Minimize public identity-existence responses where product flow permits and ensure edge proxy trust is configured.
- **Tests:** Add assertions that public verification never accepts/checks a password and has uniform responses for account existence if enumeration is removed. Existing verification tests have not yet been inspected.

### AUTH-002 — Directory permissions expose temporary passwords for whole cohorts

- **Severity:** High (confirmed credential disclosure; practical impact applies while temporary credentials remain valid).
- **Files/functions:** `backend/students/views.py:192–240` `CredentialDistributionView.get` requires `view_student` at line 199 and returns decrypted `initial_password` at 232; `backend/staff/views.py:202–250` requires `view_staff` at 210 and returns it at 244; `backend/families/views.py:122–163` requires `view_family` at 129 and returns it at 156. Activation serializers store the usable password hash and a decryptable copy in `students/serializers.py:261–335` and equivalent staff/family serializers.
- **Behavior:** A user with ordinary directory-view permission can retrieve every pending student/staff/parent temporary password in that tenant. The response includes usernames and names. Activation sets `needs_password_change=True`, but the backend still accepts login and does not gate API authentication on that flag.
- **Scenario:** A user with `view_student` calls the endpoint directly and receives pending student credentials, then logs in as those students before they change them.
- **Impact:** Impersonation of student, staff or guardian accounts and access to their tenant records/actions according to those roles.
- **Fix direction:** Use a dedicated, narrowly granted credential-distribution permission. Prefer one-time disclosure without decryptable long-term storage. Enforce required password change server-side for protected APIs, retain audit events and shorten credential retention.
- **Tests:** Directory permissions must not retrieve passwords; only the intended activation/distribution actor may receive a one-time credential; `needs_password_change` users cannot perform protected writes before changing it.

### MT-005 — Deleting a student in one school can delete a shared user and records in every school

- **Severity:** High (confirmed cross-tenant destructive side effect).
- **Files/functions:** `backend/students/views.py:343–385`, `StudentDetailView.delete`; line 382 deletes the global `accounts.User` when no `UserRole` remains in the current schema. `backend/accounts/signals.py:14–55`, `cleanup_user_tenant_data`, responds to that global deletion by iterating every Organization/schema and deleting matching tenant `Profile` and `UserRole` rows.
- **Behavior:** The user-existence test is tenant-local but the account is global. The pre-delete signal purges the soft links in all tenants. Deleting another schema's Profile may cascade to that tenant's Student/Staff/Parent record.
- **Scenario:** One global account has a student profile in schools A and B. An authorized user deletes the student in A; if the account has no other role in A, the code deletes the global User and the signal removes the profile/role in B too.
- **Impact:** A tenant-local action can revoke access and destroy unrelated tenant records.
- **Call chain:** `StudentDetailView.get_permissions()` at `backend/students/views.py:247-255` requires `delete_student`, but that permission is only tenant-level. The atomic DELETE at lines 343-385 deletes the Student and Profile, removes the student role in this schema, then calls global `User.delete()` when no role remains in this schema. `accounts.signals.cleanup_user_tenant_data` (`backend/accounts/signals.py:14-55`) runs on that global deletion, loops all Organizations, enters each schema and deletes matching Profile/UserRole; deleting another schema's Profile may cascade into its Student/Staff/Parent record. This confirms a tenant-local operation can destroy sibling-tenant links/records. No two-tenant runtime test was run.
- **Fix direction:** Tenant deletion should unlink/deactivate only the current schema's identity and role, never delete a global account based solely on current-schema references. Global identity deletion needs a separate platform-level lifecycle action that checks all schemas and is explicitly authorized.
- **Tests:** Set up one account with two tenant records; delete A and assert B's User, Profile, Student and UserRole remain. Test global cleanup only through its explicit platform workflow.

**Additional destructive call site under the same finding ID:** `backend/core/management/commands/seed_demo_school.py:217-244` and `seed_realistic_school.py:420-440` collect global User IDs from profiles in one fixed demo tenant, drop that tenant schema, and delete those public User rows without checking whether another tenant still references them. The first command also removes a fixed demo-superuser username. Because identity links are shared across schemas, this can trigger the same global cleanup signal and tenant-local person cascades described above. These are source-confirmed unsafe deletion paths; the commands are presented as development/demo seeders and no production execution is established. Test clearing the seed tenant when a linked user also belongs to another tenant. Do not reproduce demo credential literals in audit artifacts.

The demo superuser cleanup has an additional ownership ambiguity: creation reuses an already-existing account with the fixed username (`seed_demo_school.py:1179-1183`), while clear unconditionally deletes that username (`:244`). If a prior unrelated public account already had that name, the seed command can delete it. This is included in MT-005's required cross-tenant/global identity regression matrix; it is not a separate ID.

### CORE-001 — XLSX import parsing materializes worksheet rows before enforcing the row cap

- **Severity/classification:** Potential Medium availability risk; source behavior is confirmed, exploitability has not been runtime-tested.
- **Evidence:** `backend/core/bulk_import.py:48-58,86-87` checks compressed upload size (5 MiB), then reads the workbook into `raw`, iterates the worksheet into a fully materialized `table`, builds the row list, and only then enforces the 5,000-row cap. The upload path is reachable through `backend/core/import_views.py:50-72` for the three permission-protected import kinds.
- **Impact:** A malformed or highly compressed XLSX with a large expanded worksheet may consume excessive memory/CPU before the row limit rejects it. The fixed compressed-size limit reduces but does not establish a bound on expanded XML/worksheet dimensions. No crafted workbook or runtime behavior was tested.
- **Recommendation:** Enforce worksheet dimensions/expanded processing limits while streaming, reject suspicious ZIP/XML expansion, and map parser exceptions to controlled client errors. Add a bounded-resource regression test with a synthetic oversized worksheet.

### CORE-002 — Repeated opening-fee import can create duplicate student fee rows

- **Severity/classification:** Potential Medium financial-integrity risk; the repeated-create behavior is source-confirmed, while product policy on intentional duplicate fee-head/year rows remains to be confirmed.
- **Evidence:** `backend/fees/bulk_import.py:31,61-64` detects duplicate `(admission_no, fee_head, academic_year)` keys only within the uploaded file. Its `save()` at `:82-88` calls `fees.services.assign_student_fee()` for every confirmed row. `backend/fees/services.py:282-319` unconditionally creates `StudentFee`; `backend/fees/models.py:186-191` shows indexes but no uniqueness constraint on student/fee head/year.
- **Scenario/impact:** An operator confirms the same opening-balance file twice, or reuploads a row already imported; a second active StudentFee is created and may be charged again. Each individual save is atomic, but there is no request/file idempotency or existing-row duplicate check.
- **Recommendation:** Confirm whether multiple same-head/year fees are valid for installments/adjustments. If this import is intended to be one-time per key, detect existing active fees, add a concurrency-safe idempotency/uniqueness policy that preserves legitimate installments, and return row-level duplicate errors. Test repeated imports and intentional distinct installments.

### Core application review complete (2026-11-14)

All files under `backend/core` (44 files, including all 14 test modules and the initial migration), all command/support modules, import implementations and their student/staff/fee plus fee/billing dependencies, and request/tenant middleware dependencies have been source-inspected. All 22 Core endpoint-method pairs were traced through URL registration and implementation. Tests and commands were not executed. Core is counted Reviewed in `API_IMPLEMENTATION_INVENTORY.md`; repository-wide application coverage is 12/33 complete, 15 partial, 6 pending, and endpoint-method source coverage is 366/1,709 (21.42%).

The installed django-tenants middleware resolves a request host to a Domain/Organization and sets the schema, but does not check `Organization.is_active`; the tenant login backend and membership helper also do not check the organization flag. Whether an inactive organization must be denied is policy-dependent. This is an unverified policy risk, not a source-confirmed vulnerability absent the applicable lifecycle policy and runtime evidence.

### AUTH-003 — Required password change is enforced only by the dashboard UI

- **Severity:** Medium (confirmed policy bypass; effective actions are still limited by the user's assigned role).
- **Files/functions:** `tenant_frontend/src/components/PasswordChangeGuard.tsx:21–56` blocks dashboard rendering; flag read in `backend/accounts/views.py:140` and cleared only in `ChangePasswordView.post` at 273–275. `JWTCookieAuthentication.authenticate` and permission helpers do not inspect `needs_password_change`.
- **Behavior:** A user can authenticate with the temporary password and receive cookies. The UI prompts for replacement, but direct API requests remain authorized by their role before replacement.
- **Scenario/impact:** The user bypasses the browser and invokes protected endpoints directly with the temporary credential; interception/reuse window remains until the password is changed.
- **Fix direction:** Add a backend gate permitting only necessary account endpoints until password replacement; keep the frontend guard for UX.
- **Tests:** A needs-password-change user can access `/me/`, refresh, logout and change-password but cannot access protected domain APIs before changing it.

### AUTH-004 -- Public admissions capability tokens can be accepted in query strings that Nginx logs

- **Severity:** Medium (confirmed token-in-access-log path when a caller uses the supported query-token fallback; exposure depends on log access/retention).
- **Files/functions:** `backend/students/admissions_views.py:1077` `PublicApplicationStatusView.get`, `:1133` `PublicAdmissionDocumentUploadView.post`, `:722` `AdmissionDocumentDownloadView.get` and `:1347` `PublicAdmissionDocumentDownloadView.get` accept `?token=` as a fallback to `X-Application-Token` (public upload also accepts a form token). `tenant_frontend/src/app/admissions/status/page.tsx:45-46,84-99` accepts `?token=` for backward compatibility and removes it only in a client-side effect after page load. `deploy/nginx/nginx.conf:17,22` logs the full `$request` line to access log.
- **Behavior:** A caller using the supported query parameter sends a bearer capability in the URL, and Nginx records the page/API request URL before browser-side cleanup runs. The token permits viewing applicant status, uploading documents, or downloading clean documents until expiry/rotation. Newly generated links use a URL fragment (`tenant_frontend/src/apply/page.tsx:307`), which is not sent to the server, and subsequent API calls use `X-Application-Token` (`tenant_frontend/src/hooks/useAdmissions.ts:530,558`). Legacy/manual query URLs remain accepted and logged.
- **Impact/scenario:** An applicant opens `/admissions/status?ref=<number>&token=<capability>` from a legacy link or uses the API query fallback; an operator, log shipper or user with access to Nginx logs can replay the token and view status/documents, or upload while it remains valid.
- **Fix direction:** Remove query/form token fallbacks for capability credentials; require a header or secure cookie flow, redact sensitive query strings at the proxy/logging layer, and review existing log access/retention. Keep `Cache-Control: no-store` on sensitive responses.
- **Tests:** Query-string capability is rejected; header token succeeds; access logs redact sensitive query parameters if any remain.

### AUTH-005 -- Admissions read permission authorizes application create and edit

- **Severity:** Medium (confirmed broken function-level access control; impact is limited to users already authenticated in the same tenant with admissions read access).
- **Files/functions:** `backend/students/admissions_views.py:259-330` `AdmissionApplicationListView` sets `IsAuthenticated + HasPermission(view_admissions)` for GET and POST; `:332-365` `AdmissionApplicationDetailView` sets the same permission for GET and PATCH. `backend/students/admissions_serializers.py:394-434` `AdmissionApplicationCreateSerializer` accepts `academic_year`, `academic_year_ref`, `level`, `section`, `assigned_reviewer`, `notes` and personal/guardian fields as writable. `backend/roles/constants.py:608-623` defines distinct `view_admissions` and `manage_admission_applications` permissions.
- **Behavior:** A principal granted only `view_admissions` can POST a new application and PATCH existing application fields. PATCH blocks only already-enrolled applications. This bypasses the separately defined manage permission. Status/decision fields are read-only here and have separate transitions, so the finding does not establish final-decision bypass.
- **Scenario/impact:** Admissions viewer sends direct POST `/api/admissions/applications/` or PATCH `/api/admissions/applications/<uuid>/`; they can create or alter applicant/guardian PII and alter academic placement/reviewer assignment. Changes are audit logged, but logging does not prevent the operation.
- **Fix direction:** Make write method permissions action-specific: `view_admissions` for GET, `manage_admission_applications` for POST/PATCH, while preserving the dedicated status/decision permissions on their separate endpoints.
- **Coverage:** `backend/students/admissions_tests.py:140` creates a role with only `view_admissions`; tests assert view behavior around line 1743 but do not assert that application create/edit are denied.

### AUTH-006 -- Recruitment candidate access codes have no expiry or revocation path

- **Severity:** Medium potential risk; acceptability depends on the intended lifetime of candidate status access.
- **Files/functions:** `backend/recruitment/models.py:89-90` stores only `reference` and `access_token_hash` (no expiry/revoked field); `recruitment/services.py:160-183` issues 24-byte URL-safe random token, stores SHA-256 and looks it up with constant-time compare; `recruitment/views.py:495-523` returns candidate status and, at interview stage, `location_or_url`; no public token rotation/revoke endpoint appears in `recruitment/urls.py`.
- **Behavior:** The token is strong and only its hash is stored, but remains valid as long as the applicant record exists. Candidate status reveals stage and interview details; a compromised email/response can therefore continue to reveal data, including online interview URL, indefinitely.
- **Scenario/impact:** A candidate's email or initial apply response is compromised after hiring closes; the token still works against `/api/recruitment/public/status/` because there is no expiry/revocation check.
- **Fix direction:** Decide an explicit retention policy; add expiry and/or candidate/staff token rotation/revocation, and avoid returning sensitive meeting URLs unless needed.
- **Verification boundary:** Source confirms no expiry/revocation implementation in the inspected recruitment app; whether indefinite access is an approved business policy is not established.

## Transaction and state-machine notes

- Signup payment confirmation uses row locking (`payments/services.py:78 onward`) and a conditional provisioning claim (`:118 onward`); tenant schema creation is deliberately outside one DB transaction and resumable.
- Subscription invoice payment uses `transaction.atomic()` and locks invoice/subscription (`billing/services.py:106 onward`). `refresh_status()` is not shown using a row lock, so concurrent payment/expiry transition ordering requires race review.
- Provisioning uses `Organization`, `Domain`, owner role and tenant profiles. `accounts/provisioning.py` handles retries and conflicts but spans public rows, schema DDL and tenant context.
- These are source observations, not proof of correct concurrency under PostgreSQL; a safe concurrency test plan is in `TEST_COVERAGE_GAPS.md`.

## Not reviewed yet

### Additional source dependencies confirmed in continuation

- **Inactive assignments:** beyond `role_permissions()` and `is_tenant_member()`, direct role queries that omit `is_active=True` appear in `accounts/backends.py:56`, `accounts/views.py:149`, `academics/views.py:329`, owner helpers in `attendance/services.py:92`, `fees/services.py:60`, `examinations/services.py:57`, `timetable/services.py:53`, `question_bank/services.py:44`, and role-holder/recipient queries in `billing/tasks.py:75`, `fees/followups.py:163`, `examinations/malpractice.py:131`, `examinations/views.py:210,1069`, `question_bank/paper_services.py:424`, and `inventory/alerts.py:36`. These are authorization, reporting or notification paths; the exact impact varies by caller. `post_save` on UserRole invalidates the permission cache, but the fresh DB query still includes inactive rows.
- **Credential persistence:** search found exactly three plaintext-returning distribution views in inspected first-party runtime code: students, staff/instructors and parents. Each reads shared `accounts.User.initial_password_display`, decrypts it, and emits `initial_password`; the three activation serializer paths write both the usable password and encrypted display copy. `ChangePasswordView` clears the display copy on rotation. No other runtime reads of `initial_password_display` were found in the search scope (`backend/**/*.py`, excluding migrations/tests).
- **Fees/payments partial review:** tenant fee view endpoints use object-level self/parent/staff checks for read/payment-order paths; manual payments lock affected fee rows and enforce student/fee ownership; reversals lock original payments and are one-to-one. Online settlement verifies gateway evidence, row-locks order and fee rows, rechecks balances and records payment atomically. Pay links are bearer capabilities with Django signing and a 14-day max age; exposure of a link reveals a student's name, fee heads and outstanding amounts, so treat the URL as sensitive. Complete fee model/view/serializer/provider/test review is still pending.
- **Recruitment/examinations partial review:** route declarations and selected view permission/queryset/object-check paths were inspected. Recruitment serves resumes through permission-checked views and uses `/protected_media/` X-Accel paths when enabled. Examination student results check self identity or `view_results` plus a school-level access helper. Full serializers, service transitions, file coverage, model constraints and tests remain pending.
- **Deployment artifacts reviewed:** Compose, backend Dockerfile/entrypoint, Gunicorn config, Nginx config and deployment README. See DEP-001/DEP-002 below for repo-only risks; live topology is unverified.

PTM is now fully source-reviewed at `backend/ptm/{models,serializers,services,views,urls,tests,apps}.py` and migration `0001_initial.py` (tests read, not run). `book_slot` uses `transaction.atomic()` and `select_for_update()`, checks session publication/date and current student level/section; parent identity is checked by the view's linked-child lookup and stored on the booking. `cancel_booking` similarly locks the row and checks `booked_by_parent`. Teacher block/unblock/feedback checks assigned `teacher_id` in service code; manager override derives from `manage_ptm`. Potential data-minimization concern: `ParentPTMSessionsView.get` filters sessions by level but not section, while `ParentAvailableSlotsView.get` returns slots for any published session ID without checking whether the linked child's level/section matches; booking itself later enforces applicability in `book_slot`. Thus a parent may learn meeting metadata/teacher roster and availability for another section/grade if they can obtain a session UUID. Validate school policy, permissions, and runtime behavior before classifying impact. Test source covers booking/cancel/teacher authorization; tests were not executed.

Announcements is now fully source-reviewed at `backend/announcements/{models,serializers,services,tasks,views,urls,tests,admin,apps}.py` and migration `0001_initial.py` (tests read, not run). `AnnouncementViewSet` refuses public-schema access; admin read/write routes use view/manage permissions and broad `all` audience publish/schedule also requires broadcast permission. `publish_announcement` locks the announcement and transactionally writes status, recipient snapshot and in-app notifications; email outbox dispatch occurs after commit. Recipient resolution is tenant-local through StudentLevel/relations/StaffMember and soft `Profile.user_id`, then verifies active shared User records and de-duplicates. Scheduled task visits active tenants and rechecks author active account/active UserRole and permission before publishing. `mine` and detail return only the authenticated recipient's published snapshot. Test source covers tenant IDs, recipient masking, role changes, side-effect rollback and concurrency; no tests were run. No new confirmed security issue found in this app.

Front office is now fully source-reviewed at `backend/front_office/{models,serializers,services,views,urls,tests,apps}.py` and migration `0001_initial.py`; there are no task/signal/admin modules. The app provides tenant-local visitor logs, student gate passes, postal records and an aggregate overview. All routes require authentication and role permissions; querysets use current tenant schema and have search/date filters. **FO-001 (Medium, confirmed source vulnerability):** `StudentGatePassSerializer.status` is not read-only (`serializers.py:109-115`), while create/update/partial update are available to `issue_gate_pass`; this permits bypassing the explicit `confirm_exit`/`cancel` transitions at `views.py:112-143` and can create a departed row without `actual_exit_time`. No runtime request was executed. **FO-002 (Medium, potential):** confirm/cancel actions check and then write status without row lock/transaction (`views.py:112-143`), so concurrent opposing transitions may last-write-win; race not reproduced. Visitor status is also writable in its serializer. Source tests cover basic issuance, checkout, exit, overview and permission denial, but not arbitrary status payloads or concurrency; tests not run.

Expenses is now fully source-reviewed at `backend/expenses/{models,serializers,services,signals,views,urls,apps,tests,tests_review_fixes}.py` and migration `0001_initial.py`; no Celery task/admin is present. Number generation uses per-schema/year PostgreSQL advisory transaction locks; cashbook calculations include fee reversals, IST school-day boundaries, approved expense, payroll and inventory totals. Receipt responses use a permission-checked endpoint and direct `/media/` access is denied in source tests. **FIN-002 (Medium, confirmed source vulnerability):** `ExpenseSerializer.status` is writable while ordinary create/update permission is `record_expenses` and lifecycle approve/cancel actions require `approve_expenses` (`serializers.py:32-63`; `views.py:48-120`), so a record-only role can submit a cancellation/status change without the lifecycle action. Runtime request not executed. Potential data-minimization item: `PaymentAccountSerializer` returns full `account_number` and IFSC to any `view_expenses` holder; role policy and operational need are not yet verified. Source test suites were read; no tests run.

Hostel is now fully source-reviewed at `backend/hostel/{models,services,views,urls,tests,apps}.py` and migration `0001_initial.py`; no serializer module, admin, signal or task exists (serializers are in `views.py`). `allocate` locks the destination room, validates active hostel/room, student status/gender, capacity and current allocation, then closes the prior stay and creates the new one atomically. A conditional unique constraint permits only one open allocation per student. `vacate` locks the allocation and validates end date. Parent detail access checks the linked-child relation; hostel fee charging requires both `manage_hostel` and `manage_fee_structures` and uses fee charging service for current boarders with year enrollment. Test source covers capacity, gender, moves, vacating, parent scope and repeat-safe fee charges; not run. Performance note: hostel list computes bed and occupied counts with per-hostel queries in `_with_beds`, a potential N+1 under large installations.

Academics is fully source-reviewed at `backend/academics/{models,serializers,views,urls,calendar_urls,backfill,admin,apps}.py`, management command `management/commands/backfill_academic_years.py`, migrations `0001_initial.py`–`0003_calendarevent.py`, and the complete 1,082-line test file. No app signal or Celery task exists. Program/level/section/subject/assignment CRUD uses action-specific RBAC and schema-local model querysets; `ProtectedError` becomes 400 only for level/section deletes. Subject assignments lack validation that `subject.level_id == section.level_id`, a business-integrity concern pending policy confirmation. AcademicYear validates consecutive names, date order, and no overlap in serializer; DB enforces tenant-local unique names and one current year. **ACAD-001 (potential, Medium):** overlap is only checked by a read-before-write serializer query, with no date-range constraint/lock, so concurrent overlapping year creation/update may both pass. Existing tests cover current-year switching race (mapped to 409) but not overlap races. The staged backfill command defaults to dry-run and writes only with `--apply`; no command was run. Calendar events enforce tenant schema, active route permissions, published/audience filters for non-managers, date validation, and audit logs; `UserRole` role filtering remains subject to DB-001. Calendar status/type choices are uppercase in responses while frontend types/components compare lowercase, and the frontend sends an `audience` filter omitted by `CalendarEventFilter`; integration gap recorded in frontend report. Tests were read, not executed.

Still pending after the Transport review: Zero applications remain pending (all 33 first-party apps touched); 15 apps are partial as enumerated in `API_IMPLEMENTATION_INVENTORY.md`. Endpoint-method source coverage is 598/1,709 (35.00%) (603/1,709 including router HEAD/OPTIONS and root/format aliases). Frontend end-to-end mapping, cross-app Celery task/dependency review, and remaining migrations/admin/test source inspection are incomplete. Deployment Compose/Nginx/Docker/Gunicorn source has been inspected in part; live production configuration remains unverified.

### DEP-001 -- TLS termination and forwarded scheme are not complete in the checked-in deployment

- **Severity:** Medium potential deployment risk; live topology is unverified.
- **Files:** `docker-compose.prod.yml:136-138` publishes ports 80 and 443; `deploy/nginx/conf.d/schoolsansar.conf:21-22` configures only port 80, with no certificate listener; `deploy/README.md` says operators must add certificates and an SSL listener manually. `backend/config/settings.py:575-586` enables SSL redirect and trusts `HTTP_X_FORWARDED_PROTO` by default in production. Nginx forwards incoming forwarded scheme values when present (`schoolsansar.conf:2-5,81`).
- **Risk:** As checked in, the stack itself does not terminate TLS. A deployment needs an external TLS edge or an operator-added Nginx HTTPS listener. Forwarded scheme trust is safe only when a trusted proxy overwrites the header and the origin is restricted; this config does not itself enforce either condition.
- **Verification boundary:** These are repository artifacts, not evidence of the live proxy, certificate, firewall or CDN configuration.
- **Fix direction:** Configure TLS at a declared trusted edge, overwrite/allowlist forwarded headers, restrict origin reachability, and verify secure cookies/redirect/HSTS end to end. Do not enable HSTS until HTTPS is confirmed.

### DEP-002 -- Container and Redis hardening gaps in the checked-in Compose stack

- **Severity:** Low hardening risk, potentially higher after service compromise.
- **Files:** `backend/Dockerfile:1-25` declares no non-root `USER`; Compose declares no runtime user, capability drop, read-only filesystem or resource limit. Redis uses unauthenticated `redis://redis:6379` URLs (`docker-compose.prod.yml:23-25`) and has no host-published port, limiting exposure to the Compose network.
- **Impact:** A backend/worker compromise gets root inside that container and access to reachable internal services. Host isolation and firewall controls are not represented in this repository.
- **Fix direction:** Use an unprivileged runtime UID, scope service networks, add Redis ACL/authentication and resource/security constraints, and verify host controls separately.

### DEP-003 -- Platform frontend and systemd deployment are not represented by production artifacts

- **Severity:** Informational deployment completeness gap; live topology unknown.
- **Files:** `docker-compose.prod.yml:111-130` builds `tenant_frontend/Dockerfile.prod`; the separate `frontend/Dockerfile` runs `npm run dev` and `frontend/docker-compose.yml` bind-mounts source for development. No production platform-frontend service/build artifact or `.service`/`.timer` unit file was found in the repository search.
- **Impact:** The deployment guide's seven-service Compose stack does not account for the separate platform application. It may be hosted elsewhere, which cannot be verified from this checkout.
- **Fix direction:** Document the platform frontend's actual deployment/host and operational ownership, or add its production build/service configuration if it belongs in this stack.

### R-003 -- JWT cookie-authenticated API calls may lack CSRF enforcement

- **Severity:** Potential Medium; exploitability depends on browser/domain topology and the accepted parsers/actions.
- **Files/functions:** `backend/accounts/authentication.py:7-24` reads the `access_token` cookie and validates JWT/tenant membership, without checking a CSRF token or request origin. `backend/accounts/utils/jwt_cookies.py:10-17,19-26` sets access and refresh cookies as HttpOnly, Secure-configurable, SameSite=Lax. `backend/config/settings.py:151-160` includes `CsrfViewMiddleware`; however DRF's `APIView.as_view()` is wrapped with `csrf_exempt` (installed DRF source, `rest_framework/views.py:150`), so middleware does not enforce CSRF on those API views. CORS is restricted to local origins in checked-in settings (`settings.py:557-565`), but CORS alone does not prevent cross-site form submissions.
- **Potential scenario:** If tenant sites share a registrable domain, a hostile sibling origin may be same-site and the browser may attach Lax cookies to a cross-origin unsafe request. A form-compatible parser/endpoint could accept a forged request without reading the response. This requires a real domain and endpoint/browser test; no exploit was run and no live domain configuration was inspected.
- **Fix direction:** Require CSRF token/origin validation for unsafe cookie-authenticated API requests (or use a non-ambient authorization mechanism), and test every unsafe endpoint from same-origin, cross-origin same-site, and cross-site contexts. Keep CORS as a separate response-sharing policy.

### AUTH-007 -- Web Push can make a worker request a caller-supplied HTTPS endpoint

- **Severity:** Potential SSRF; severity and reachable impact require dependency/runtime egress validation.
- **Files/functions:** `backend/notifications/push_views.py:23-27` accepts any endpoint with HTTPS scheme, hostname and bounded length; `:42-55` stores that endpoint for an authenticated tenant member. `backend/notifications/push.py:46-71` later passes the stored endpoint to `pywebpush.webpush()` from the worker.
- **Potential scenario:** An authenticated user registers an HTTPS URL resolving to an internal, loopback, link-local or otherwise sensitive service, then triggers the push path. If the installed webpush client sends a request to that destination and worker egress allows it, this is an SSRF primitive. The path requires push to be enabled and a notification to be sent to the subscription.
- **Verification boundary:** Source confirms weak destination validation followed by server-side use. No network request, private-host reachability, redirects, DNS rebinding, or installed dependency behavior was tested. Confirm in an isolated network before classifying as exploitable.
- **Fix direction:** Restrict to supported push-service hostnames or reject private/reserved IP ranges after resolution at send time; defend against redirects and rebinding; add worker egress controls and negative tests.

### FIN-001 -- Fee edit/cancel checks can race with payment allocation

- **Severity:** Medium potential financial-consistency risk; concurrency has not been reproduced.
- **Files/functions:** `backend/fees/views.py:218-260` `StudentFeeUpdateView.patch` and `CancelStudentFeeView.post`; `backend/fees/services.py:321-389` `can_edit_student_fee`, `update_student_fee`, `cancel_student_fee`; payment path at `:392-476` `record_payment` uses `transaction.atomic()` and `select_for_update()` on each fee row.
- **Behavior:** Edit/cancel checks `allocations.exists()` before save but neither service is atomic nor locks the StudentFee. A concurrent payment locks the row and inserts allocations, while the edit/cancel check may already have passed. After payment commits, the uncoordinated save can alter amount/discount/due date or mark the fee cancelled despite an allocation.
- **Impact/scenario:** A collector and fee manager act concurrently on the same fee; paid amount may be recalculated against changed due/discount, or a fee with a payment may be cancelled. This can create inaccurate outstanding reports and reconciliation work.
- **Fix direction:** Use a common transaction and `select_for_update()` lock for both mutation paths, recheck allocation state under lock, and keep lock ordering consistent with payment recording.
- **Tests:** Race update/cancel against record payment for the same StudentFee; assert edits/cancel are rejected once allocation commits and balances/status remain consistent.

### Deployment controls observed

CI source review: `.github/workflows/ci.yml` runs tenant frontend typecheck/build and a backend matrix with disposable Postgres and Redis services; it runs Django `check`, `makemigrations --check --dry-run`, and test labels. The matrix omits `health` and `hostel` test modules. There is no deployment job in this workflow. This does not establish that CI passed for the current commit.

`.env.production.example` declares database, Django, encryption, email, messaging, payment, Redis and frontend public-key settings; no values are reproduced here. The production Compose stack does not publish PostgreSQL or Redis ports, but places services on one bridge network. Nginx sets frame, nosniff, legacy XSS and referrer headers; no CSP or HSTS is present in the config, and Django's HSTS default is zero (`settings.py:605-609`). These are repo observations. No actual secrets, certificate, firewall, host, proxy, backup or monitoring configuration were inspected.

## Additional app audit checkpoint: parent portal and notifications

`parent_portal` has no models of its own. Its route file exposes 12 APIView routes. The inspected child-specific views resolve the authenticated user to a tenant Parent and require a current `StudentParentRelation` for the requested child before attendance, timetable, exam, result, report-card, transcript, fee, or pay-order access. The relation helper intentionally returns the same denial for absent/unlinked children. Tests include cross-tenant student denial and unrelated-child denial; full test/view reading and all route-level method/serializer contracts remain in progress, so the app is not marked complete.

The notifications source review found self-scoped inbox reads and read updates (`notifications/views.py:46-103`), tenant-member checks for settings and alert logs (`:106-191`), and transactional/idempotent alert logging (`notifications/alerts.py:98-190`). Push subscription endpoints accept any HTTPS hostname (`notifications/push_views.py:23-27`) and the worker later invokes `pywebpush.webpush` against that stored endpoint (`notifications/push.py:46-71`): see potential SSRF finding AUTH-007. The full notifications models/tasks/tests and push-provider dependency behavior remain under review.

### AUTH-008 -- Health alert endpoint can return sensitive health details for the whole tenant

- **Severity:** Potential Medium privacy risk; intended staff policy and deployed role grants require confirmation.
- **Files/functions:** `backend/health/views.py:194-220` `HealthAlertsView.get` requires `view_health_records` or `manage_health_records`; `section` is optional, and without it the queryset includes active students across the tenant. The response includes allergies, medical conditions and medications. `StudentHealthView.get` also allows those permissions to read a student's health profile (`:105-122`).
- **Behavior:** The permission name and endpoint description suggest health-record access is intentional, but the source does not require a section-scoped teaching relationship or separate nurse/medical permission. A role with `view_health_records` can omit the section and receive tenant-wide alert data.
- **Impact/verification boundary:** This may be intended for authorized health/administrative staff. Actual role assignments and South Point School's minimum-necessary policy were not validated; therefore this is a potential excessive-scope disclosure, not a confirmed policy violation.
- **Fix direction:** Confirm business policy; if access should be narrower, separate medical access from classroom allergy alerts, require permitted sections or designated health roles, and return only fields needed for the stated alert purpose. Add role/section tests.

### Health application source review complete

`backend/health/models.py`, `views.py`, `urls.py`, `tests.py` and `apps.py` were read; no `admin.py`, separate serializer/service, signal, or task file exists in the app. The five URL patterns expand to six implemented method groups (GET/PUT on student profile, POST incident, PATCH incident, GET incident log, GET alerts). Relevant cross-app parent linkage is in `fees.services`; tests cover permission boundaries, parent-child access, audit content minimization, incident immutability and alert filtering. Source review is complete; tests were not run. The all-tenant alert scope remains AUTH-008 for policy verification.

### AUTH-009 -- File antivirus scanning can be bypassed by a disabled-scanner configuration

- **Severity:** Potential Medium deployment/configuration risk; checked-in production default enables ClamAV, but runtime settings were not inspected.
- **Files/functions:** `backend/config/settings.py:637-641` defaults `CLAMAV_ENABLED` to true outside debug/test and defaults `CLAMAV_FAIL_CLOSED` true. However `backend/students/antivirus.py:47-65` returns `(True, "clean", ...)` whenever scanning is disabled unless `CLAMAV_FORCE_FAIL_CLOSED` is truthy; that force setting is not declared in the checked-in settings. Scanner callers include admissions/homework and staff leave upload paths.
- **Impact/verification boundary:** If a production environment sets `CLAMAV_ENABLED=false`, uploads are treated as clean and accepted by those callers. No live environment values were inspected; `.env.production.example` did not provide an explicit override in the inspected search, and default production behavior is fail-closed when ClamAV is enabled but unavailable. This is a configuration-dependent bypass, not evidence of current production exposure.
- **Fix direction:** Enforce fail-closed in non-debug/non-test settings, make scanner-disabled behavior explicit and reject uploads in production, and test all scanner callers under disabled/unreachable/failing service conditions.
# Attendance source review (2026-11-14)

Reviewed `backend/attendance/models.py`, `serializers.py`, `views.py`, `services.py`, `alerts.py`, `urls.py`, `admin.py`, `apps.py`, migrations `0001_initial.py`–`0003_attendancesettings_weekly_off_days.py`, `tests.py`, and `tests_absence_alerts.py`. No app-local signals or Celery task module exists. Tests were read, not executed.

`AttendanceSessionViewSet` in `backend/attendance/views.py:111` maps create/change/delete/lock/view to distinct `HasPermission` codenames; section-sensitive actions also call `user_can_access_section` (`services.py:105`). Instructor users are limited through `SubjectAssignment`; student history enforces own-student access or permission plus instructor section scope (`views.py:259`, `services.py:131`). Tenant schema isolation is supplied by schema-local ORM tables and was not runtime-tested here. Staff history uses a tenant-schema staff UUID lookup and endpoint permission.

Bulk submissions validate section and the active current roster (`serializers.py:81`), then upsert under `transaction.atomic` with a session uniqueness constraint (`serializers.py:132`; `models.py`); per-student uniqueness is also enforced by the DB. Session locking uses `select_for_update().get_or_create`, while staff bulk update uses sequential `update_or_create` calls inside one atomic block. Student removal and session deletion cascade attendance records; section deletion cascades sessions and marks; staff deletion cascades staff attendance, while recorder references use SET_NULL. The academic-year FK uses PROTECT.

Absence notices are scheduled via `transaction.on_commit` (`alerts.py:112`) but executed inline in the callback; failures are logged and swallowed. The code filters public-schema invocations, notification opt-in, recent dates, active student and absent status, and relies on notification dispatch dedupe keys. This provides source evidence of intended boundaries, not evidence that outbound notification providers/runtime settings are safe.

Review follow-ups: (1) `services.py:84` checks owner role existence without `UserRole.is_active`; this is an instance of DB-001’s shared role state issue. (2) `AttendanceSession.lock` coerces `request.data["is_locked"]` with Python `bool()` (`views.py:240`): string `"false"` is truthy, so clients sending non-JSON booleans may lock rather than unlock; input should be validated as Boolean. (3) `AttendanceSettings.get_solo()` (`models.py`) uses first-then-create without singleton constraint, so concurrent first reads can create multiple rows and selection becomes nondeterministic. (4) alert delivery is synchronous after commit and may extend response latency. These are source-confirmed code behaviors; severity/impact depends on API client contracts and operational configuration. No runtime exploitability is claimed.

# Course content source review (2026-11-14)

Reviewed all app code files: `backend/course_content/models.py`, `serializers.py`, `views.py`, `urls.py`, `admin.py`, `apps.py`, package init, migrations `0001_initial.py`–`0003_subjectenrollment_academic_year_ref.py`, `tests.py`, and `tests_authorization.py`. No app-local service, signal, or Celery task module is present. Source tests cover targeting equivalence/query scaling, tenant academic-year validation, submission ownership/field allowlists, grade bounds, parent/download scope, unsupported methods, membership gate, and direct media submission denial. Tests were not run.

`CourseContent` targeting is many-to-many across programs, levels, sections, subjects and specific students. Students get published content only, filtered using current enrollment and subject enrollments (`views.py:78-138, 156-179`). Submission list/detail scope is own-student for students and requires grade/manage permission for nonstudents (`views.py:500-542`); submit accepts only file/text/link and checks own identity, status and 10MB upload limit (`views.py:543-579`, `serializers.py:271-295`). Grade action checks staff identity, submitted/graded state and score ceiling; download allows student, grader/course manager, superuser, or a linked parent (`views.py:580-655`). File streaming is performed by Django FileResponse; actual storage visibility must be verified against live Nginx/object storage configuration.

**COURSE-001 — Assignment definition mutation uses grader permission (Potential, Medium, policy-dependent).** `AssignmentViewSet.get_permissions` gives `grade_assignment` to every action other than list/retrieve/create (`views.py:364-369`), including ModelViewSet update/partial_update/destroy; `AssignmentSerializer` has no read-only restrictions for `content`, due date, total points, submission type, late policy or instructions (`serializers.py:134-160`). A grader may therefore alter or delete assignment definitions if the permission map grants grade permission. Existing authorization tests focus on submission grading and do not exercise assignment definition mutation. Confirm intended policy, then separate assignment edit/delete permission. Runtime behavior was not exercised.

Data-integrity risks to address: assignment creation creates CourseContent, targeting relations, Assignment, and one submission per targeted student without a surrounding atomic transaction (`views.py:389-460`); exceptions can leave partial records/files. `_get_targeted_students` does not filter student status active (`views.py:462-499`), unlike student content access does not independently verify status; policy should decide whether withdrawn/inactive learners get new pending submissions. `CreateAssignmentSerializer.total_points` and `late_penalty_percent` have no lower/upper bounds beyond field digit limits (`serializers.py:220-269`), and generic assignment serializer can accept the same fields. Subject enrollment bulk checks year existence but does not validate subject belongs to target students’ current level/academic context (`views.py:306-353`).

# Inventory source review (2026-11-14)

Reviewed all inventory files: `backend/inventory/models.py`, `serializers.py`, `services.py`, `asset_services.py`, `alerts.py`, `views.py`, `urls.py`, `admin.py`, `apps.py`, migrations `0001_initial.py`–`0003_assets.py`, and test modules `tests.py`, `tests_assets.py`, `tests_purchases.py`, and `tests_seed.py` (114 test methods total). Frontend integration was inspected in `tenant_frontend/src/hooks/useInventory.ts`, `tenant_frontend/src/app/dashboard/inventory/**`, and components. Tests were read, not executed.

### Architecture & Safety Highlights:
- **Tenant Isolation:** Registered in `settings.TENANT_APPS`. Base class `InventoryBaseViewSet.initial()` rejects public schema requests (`connection.schema_name == "public"` raises `NotFound()`). All models and foreign keys are partitioned strictly within tenant schemas.
- **Stock Concurrency & Deadlock Prevention:** `services._locked_level()` acquires row-level locks via `select_for_update()`. `services.transfer()` sorts location primary keys before locking to eliminate deadlocks under concurrent bidirectional transfers. `services.receive_purchase()` sorts purchase lines by `item_id` to eliminate deadlocks under concurrent multi-line purchases.
- **Stock Ledger Immutability:** `StockMovement.save()` and `delete()` explicitly raise `RuntimeError` if not `self._state.adding`. Reversals are executed strictly through offsetting `REVERSAL` movements linked via `reverses` OneToOneField.
- **Asset State Machine & Constraints:** Assets enforce a strict lifecycle state machine (`AVAILABLE`, `ASSIGNED`, `IN_REPAIR`, `LOST`, `DISPOSED`). `AssetAssignment` partial unique constraint `inventory_assign_one_open` ensures at most one active holder. `MaintenanceRecord` partial unique constraint `inventory_maint_one_open` ensures at most one open repair. `AssetEvent` is immutable (`save`/`delete` raise `RuntimeError`). Disposal is final.
- **Deletion Safety:** Items cannot be deleted via API (`ItemViewSet.http_method_names` excludes DELETE); soft-deactivation is enforced. Assets cannot be deleted via API (`DestroyModelMixin` excluded); disposal is enforced. All foreign keys (`Item`, `StockLocation`, `Supplier`, `AssetCategory`, `StaffMember`) use `on_delete=models.PROTECT`, returning HTTP 409 Conflict with descriptive guidance.

### INV-001 — Low-stock alert recipient query omits UserRole.is_active check (Confirmed source defect, Low)

- **Severity:** Low (confirmed source defect; an extension of DB-001).
- **Files:** `backend/inventory/alerts.py:36-39`, `alert_recipients()`.
- **Behavior:** `UserRole.objects.filter(Q(role__slug="owner") | Q(role__permissions__codename__in=ALERT_PERMISSIONS)).values_list("user_id", flat=True)` retrieves user IDs holding stock management permissions without filtering `is_active=True`. While line 43 filters active accounts (`User.objects.filter(id__in=user_ids, is_active=True)`), a user whose role was marked inactive (`UserRole.is_active=False`) still receives in-app notifications (`notify`) and email queue entries (`queue_email`).
- **Impact:** Operational notifications delivered to former role holders whose roles have been deactivated.
- **Fix direction:** Add `is_active=True` to the `UserRole` filter query in `backend/inventory/alerts.py:36-39`.
- **Tests:** Add a regression test verifying that users with `UserRole(is_active=False)` are excluded from `alert_recipients()`.

# Library source review (2026-11-14)

Reviewed all library files: `backend/library/models.py` (6 models: `BookCategory`, `Book`, `BookCopy`, `LibrarySettings`, `Loan`, `Fine`), `serializers.py`, `services.py`, `views.py`, `urls.py`, `admin.py`, `apps.py`, initial migration `0001_initial.py`, and test modules `tests.py` (70 test methods) and `tests_review_fixes.py` (3 test methods) (73 test methods total). Frontend integration was inspected in `tenant_frontend/src/hooks/useLibrary.ts`, `tenant_frontend/src/app/dashboard/library/**`, and components. Tests were read, not executed.

### Architecture & Safety Highlights:
- **Tenant Isolation:** Registered in `settings.TENANT_APPS`. Base class `LibraryBaseViewSet.initial()` strictly enforces `if connection.schema_name == "public": raise NotFound()`, preventing execution in the public schema. All models (`BookCategory`, `Book`, `BookCopy`, `LibrarySettings`, `Loan`, `Fine`) reside exclusively within tenant schemas with schema-local foreign keys.
- **Copy Circulation Concurrency:** `services.issue_book()` acquires row-level locks on `BookCopy` via `select_for_update()`, requiring `status == AVAILABLE`. Database-level partial unique constraint `library_one_open_loan_per_copy` (`UniqueConstraint(fields=["copy"], condition=Q(returned_on__isnull=True))`) guarantees that at most one open loan can exist per physical copy even if concurrency controls are stressed.
- **Borrower Quota Race Safety:** To prevent concurrent checkout requests from exceeding `student_max_books` or `staff_max_books`, `services.issue_book()` locks the borrower row (`Student` or `StaffMember`) via `select_for_update()` before counting active open loans.
- **Concurrent Copy Edit Safety:** `BookCopyViewSet.update()` executes inside `transaction.atomic()` and locks the target `BookCopy` with `select_for_update()` before validating and applying status transitions, preventing an issued copy from being concurrently edited back to available.
- **Return & Renewal State Integrity:** `services.return_book()`, `report_lost()`, and `renew()` acquire row locks on `Loan` and `BookCopy`. Renewals verify `due_on >= school_today()`, prevent renewals on overdue loans, enforce `loan.renewals < settings.max_renewals`, and advance `due_on` atomically.
- **Fine Immutability and Settlement Separation:** Database partial unique constraint `library_one_fine_per_loan_and_kind` (`fields=["loan", "kind"]`) prevents duplicate fine creation for the same loan and fine type. Financial separation of duties is strictly enforced:
  - Student fines cannot be collected at the library circulation desk (`services.collect_fine` explicitly enforces `if fine.loan.student_id: raise ValidationError("Student fines must be billed to Fees.")`). Student fines must be billed to the Fees module via `bill_fine()`, which calls `fees.services.assign_student_fee()` and links `fine.student_fee`.
  - Staff fines cannot be billed to the Fees module (`bill_fine` requires `fine.loan.student_id`). Staff fines are collected directly at the library desk via `collect_fine()`.
  - Once a fine is billed (`status == BILLED`), it cannot be waived or altered from the library module (`waive_fine` requires `status == PENDING`).
- **Timezone Safety:** All calendar day calculations use `core.dates.school_today()`, which calculates the current date in the configured school timezone (`ALERT_TIME_ZONE`), preventing UTC vs local calendar date discrepancies.
- **Deletion Safety:** Loans and Fines cannot be updated or deleted via standard CRUD endpoints (`LoanViewSet` and `FineViewSet` exclude `UpdateModelMixin` and `DestroyModelMixin`, returning HTTP 405 Method Not Allowed). Books, Categories, and Copies protect against deletion when referenced via foreign keys (`on_delete=models.PROTECT`), returning HTTP 409 Conflict.

### LIB-001 — Inactive role assignment in library permissions (Confirmed source defect, Low)
- **Severity:** Low (confirmed source defect; an extension of DB-001).
- **Files:** `backend/library/views.py:27-42`, `LibraryBaseViewSet.get_permissions()`.
- **Behavior:** Views enforce permissions via `roles.permissions.HasPermission`. Because `roles.cache.get_user_permission_codenames()` queries `UserRole.objects.filter(user=user)` without filtering `is_active=True` (DB-001), a user whose library role assignment (`manage_library`, `lend_library_books`, `manage_library_fines`, or `view_library`) was deactivated continues to pass permission checks until cache invalidation / role revocation occurs.
- **Impact:** Deactivated role holders may continue to access library management and circulation endpoints.
- **Fix direction:** Filter `is_active=True` in `roles.cache` and `roles.permissions.HasPermission` as part of the unified DB-001 remediation.
- **Tests:** Add regression coverage asserting that a user with `UserRole(is_active=False)` for library permissions is denied access (HTTP 403 Forbidden).

### LIB-002 — Tenant-wide library loan and fine visibility for view_library holders (Potential, Low, policy-dependent)
- **Severity:** Low (potential data-minimization / authorization scoping concern).
- **Files:** `backend/library/views.py:126-174` (`LoanViewSet.list/retrieve`), `backend/library/views.py:188-245` (`FineViewSet.list/retrieve`).
- **Behavior:** `LoanViewSet` and `FineViewSet` require `view_library` for read operations. There is no member-scoped self-service endpoint (e.g., `/api/library/my-loans/` or `/api/library/my-fines/`). If `view_library` were granted to teachers or students to allow checking library holdings or their own borrowed books, they would gain read access to all loans, borrower identities, overdue statuses, and fines school-wide.
- **Impact:** School-wide visibility of circulation and overdue/lost fine records if `view_library` is granted beyond library staff. Currently, student and parent system roles are not granted `view_library` by default.
- **Fix direction:** Introduce dedicated self-service endpoints (e.g., `/api/library/loans/mine/`) scoped to `request.user`'s student or staff profile, allowing students and staff to view their own loans and fines without requiring tenant-wide `view_library`.
- **Tests:** Add tests asserting that students can query only their own loans and fines on self-service endpoints and cannot access school-wide loan lists without `view_library`.

# Payroll source review (2026-11-14)

Reviewed all payroll files: `backend/payroll/models.py` (6 models: `SalaryComponent`, `StaffSalary`, `StaffSalaryComponent`, `PayrollSettings`, `PayrollRun`, `Payslip`, `PayslipLine`, `PayrollAdjustment`), `serializers.py`, `run_serializers.py`, `services.py`, `views.py`, `run_views.py`, `my_views.py`, `pdf.py`, `urls.py`, `admin.py`, `apps.py`, migrations `0001_initial.py` and `0002_payroll_runs.py`, and test modules `tests.py` (36 test methods), `tests_runs.py` (48 test methods), and `tests_payslips.py` (20 test methods) (104 test methods total). Frontend integration was inspected in `tenant_frontend/src/hooks/usePayroll.ts`, `tenant_frontend/src/app/dashboard/payroll/**`, and components. Tests were read, not executed.

### Architecture & Safety Highlights:
- **Tenant Isolation:** Registered in `settings.TENANT_APPS`. Base classes `PayrollBaseViewSet.initial()`, `RunBase.initial()`, `PayrollSettingsView.initial()`, and `MyPayslipViewSet.initial()` strictly enforce `if connection.schema_name == "public": raise NotFound()`, strictly preventing public schema execution. Foreign keys across `StaffSalary`, `StaffSalaryComponent`, `PayrollRun`, `Payslip`, `PayslipLine`, and `PayrollAdjustment` are entirely schema-local.
- **Historical Salary & Structure Immutability:**
  - `StaffSalary.save()` and `delete()` explicitly raise `RuntimeError` if not `self._state.adding`. A salary increase is always recorded as a new row with an `effective_from` date; past salary history is never rewritten or deleted.
  - Component assignments (`StaffSalaryComponent`) are stopped by setting `effective_to` rather than deleting records, ensuring historic calculations remain explainable.
  - Deletion of components in use is prevented by `models.PROTECT`, mapped to HTTP 409 Conflict with clear guidance.
- **Locking & Finalization Safety:**
  - Once approved (`status = APPROVED`), the run is locked (`is_locked = True`).
  - `Payslip.save()` and `delete()` check `self.run.is_locked` and raise `RuntimeError`.
  - `PayslipLine.save()` and `delete()` check `self.payslip.run.is_locked` and raise `RuntimeError`.
  - `PayrollAdjustment.delete()` checks `self.run.is_locked` and raises `RuntimeError`.
  - Later salary raises, component edits, or attendance changes have zero effect on finalized payslips.
- **Financial Calculation Invariants & Rounding:**
  - Quantization is performed line-by-line first (to whole rupee if `round_to_whole_rupee=True`, or to paisa `Decimal("0.01")` if `False`) using `ROUND_HALF_UP`.
  - Totals are computed strictly as sums of rounded lines (`gross = sum(earnings)`, `deductions = sum(deductions)`, `net = gross - deductions`), guaranteeing that line items always add up to the net total without rounding discrepancies.
  - Attendance and unpaid leave LOP calculations cap deductions at `structure.basic` so attendance penalties alone never exceed basic pay.
  - Negative net salaries are flagged during calculation (`net_is_negative`), and `approve_run()` strictly blocks approval if any payslip in the run has `net_amount < 0`.
- **Maker-Checker Separation of Duties:**
  - `PayrollSettings.require_separate_approver` (default True).
  - `approve_run()` strictly blocks self-approval: `if require_separate_approver and user_id == run.prepared_by_user_id: raise ValidationError("A different person must approve this run: you prepared it.")`.
  - Cancelling an approved run requires `approve_payroll` in addition to `run_payroll`.
- **CSV Formula Injection Defense:**
  - The bank/accountant CSV export (`PayrollReportMixin.export`) sanitizes cell values via `_safe()`, prefixing cells that begin with `=`, `+`, `-`, `@`, `\t`, or `\r` with `'` unless the cell is a plain numeric value, preventing spreadsheet macro execution.
- **Privacy & Self-Service Isolation:**
  - `MyPayslipViewSet` requires only `IsAuthenticated` and automatically resolves the user's staff profile via `_staff_for(request.user)`.
  - Queryset filters strictly to `staff=self.staff` and `run__status__in=["approved", "paid"]`. Staff members cannot see draft/calculated runs or access any other employee's payslip or PDF.

### PAY-001 — Inactive role assignment in payroll permissions (Confirmed source defect, Low)
- **Severity:** Low (confirmed source defect; an extension of DB-001).
- **Files:** `backend/payroll/views.py:52-54`, `backend/payroll/run_views.py:56-57`.
- **Behavior:** Views enforce permissions via `roles.permissions.HasPermission`. Because `roles.cache.get_user_permission_codenames()` queries `UserRole.objects.filter(user=user)` without filtering `is_active=True` (DB-001), a user whose payroll role assignment (`run_payroll`, `approve_payroll`, `record_payroll_payment`, `manage_salary_structures`, or `view_payroll`) was deactivated continues to pass permission checks until cache invalidation / role revocation occurs.
- **Impact:** Deactivated role holders may continue to access payroll calculation, approval, and disbursement endpoints.
- **Fix direction:** Filter `is_active=True` in `roles.cache` and `roles.permissions.HasPermission` as part of the unified DB-001 remediation.
- **Tests:** Add regression coverage asserting that a user with `UserRole(is_active=False)` for payroll permissions is denied access (HTTP 403 Forbidden).

### PAY-002 — Maker-checker separation of duties can be toggled off via settings (Potential, Low, policy-dependent)
- **Severity:** Low (policy-dependent operational control).
- **Files:** `backend/payroll/models.py:128` (`PayrollSettings.require_separate_approver`), `backend/payroll/services.py:459-460` (`approve_run`).
- **Behavior:** The two-person maker-checker rule (`require_separate_approver`) is configurable per school and can be disabled via `PATCH /api/payroll/settings/` by any user holding `manage_salary_structures`. If disabled, an operator with both `run_payroll` and `approve_payroll` permissions can prepare, calculate, and approve their own payroll run without independent review.
- **Impact:** Elimination of dual-control authorization on staff salary disbursements if disabled. Small schools with a single accountant may require this flexibility, but enterprise governance policies typically mandate maker-checker enforcement.
- **Fix direction:** Confirm school operational policy. For strict enterprise governance, consider enforcing `require_separate_approver = True` unconditionally or requiring dual-authorization to disable the setting.
- **Tests:** Existing test `test_the_two_person_rule_can_be_switched_off` verifies that setting toggles behave as designed; add audit log verification when the setting is modified.

# Question Bank source review (2026-11-14)

Full source code review of `backend/question_bank/` was completed end-to-end under the strict review criteria. All 11 models, 2 services, 2 serializers, 2 view modules, URLs, 3 migrations (`0001_initial`, `0002_question_papers`, `0003_blueprint_rule_marks`), and all 3 test files (`tests.py`, `tests_papers.py`, `tests_stage_a.py` — 81 test methods total) were inspected in source. No tests, migrations, or database commands were executed.

### Core Architectural Invariants Verified
- **Teacher Authoring Scope Enforcement:**
  - `services.authorable_subject_ids(request)` checks `academics.models.SubjectAssignment.objects.filter(instructor=staff.instructor_record)`. Teachers can author questions only for subjects they are actively assigned to teach. Managers/owners can author for any subject.
- **Question Versioning & Historical Immutability:**
  - `QuestionVersion` stores immutable snapshot rows (`question`, `number`, `content`, `created_by_user_id`). Updates increment `question.version` and create a new `QuestionVersion`.
  - Only drafts that were never submitted (`submitted_at is None`) can be deleted. Once submitted or decided, questions cannot be deleted; they must be archived (`status="archived"`).
- **Duplicate Detection via SHA-256 Content Hashing:**
  - `content_hash = sha256(f"{subject_id}|{normalise(body)}")`. Indexed in database. Prevents creating or editing a question to match an existing question in the same subject (excluding archived/rejected).
- **Review Workflow & Self-Review Prevention:**
  - `services.review_question` enforces `if question.created_by_user_id == request.user.id: raise ValidationError("You cannot review your own question.")`. Even school owners cannot review their own questions.
  - Reviewer must be named in `SubjectReviewer` for that subject and have `review_questions`.
  - Concurrency protected via `select_for_update(of=("self",))` on Question. Multi-thread tests assert that concurrent decisions result in exactly one review.
- **Paper Blueprint Assembly & Atomic Autofill Rollback:**
  - `BlueprintRule` specifies question counts by section, question_type, difficulty, chapter, and marks.
  - `autofill` evaluates rule specificity, shuffles eligible questions, and fills sections. If any rule has a shortfall, `transaction.set_rollback(True)` is invoked and the entire autofill operation is aborted cleanly with zero partial writes.
- **Paper Content Freezing & Immutability:**
  - Upon paper approval (`paper_services.approve`), the complete question text, options, correct indices, answers, explanations, marking schemes, and chapter names are frozen into `paper.frozen_content` JSON.
  - Subsequent edits or archivals of underlying questions never alter approved papers.
- **Maker-Checker Dual Control on Papers:**
  - In `paper_services.approve`: `if paper.prepared_by_user_id == request.user.id: raise ValidationError("Someone other than the person who prepared this paper must approve it.")`. Even school owners cannot self-approve papers they prepared.
- **Sibling Set Question Isolation:**
  - Unless `allow_shared_questions=True`, questions used in one live set (e.g. Set A) of an exam paper are excluded from other sets (e.g. Set B) of the same examination and subject.
- **Access Logging & Answer Key Privacy:**
  - Students and parents have zero access to the module (HTTP 403 Forbidden).
  - Subject teachers can access papers only after release.
  - The `printable` endpoint strips all answers, explanations, and marking schemes (`with_answers=False`).
  - The `answer-key` endpoint provides complete solutions.
  - Every opening of a printable paper or answer key writes an audit record to `PaperAccessLog`.

### QB-001 — Inactive role assignment in question bank permissions (Confirmed source defect, Low)
- **Severity:** Low (confirmed source defect; shared DB-001 extension).
- **Files:** `backend/question_bank/views.py:48-50,113`, `backend/question_bank/paper_views.py:46-52`.
- **Behavior:** Views enforce permissions via `HasPermission` and `HasAnyPermission`. Under DB-001, deactivated `UserRole` assignments (`is_active=False`) still contribute permissions.
- **Impact:** Deactivated role holders retain question authoring, review, paper preparation, and approval permissions until cache invalidation.
- **Fix direction:** Filter `is_active=True` in `roles.cache` and `roles.permissions` as part of the core DB-001 remediation.
- **Tests:** Add test asserting that `UserRole(is_active=False)` receives HTTP 403 across Question Bank endpoints.

### QB-002 — Missing attachment/image media support for question bodies (Missing implementation / Functional limitation)
- **Severity:** Informational / Functional limitation.
- **Files:** `backend/question_bank/models.py:104` (`Question.body`), `tenant_frontend/src/types/QuestionBank.ts:83`.
- **Behavior:** The `Question` model stores `body` as plain text and options as plain text strings (`[{"text": "...", "is_correct": true}]`). There is no file/image attachment field or inline media upload capability for diagrams, geometry figures, circuit schematics, or science illustrations.
- **Impact:** Teachers cannot attach figures or formulas directly to questions without third-party external image URLs.
- **Fix direction:** Introduce a dedicated `QuestionAttachment` model or sanitized image upload workflow with malware scanning and quota enforcement.

### QB-003 — Missing bulk question import endpoint (Missing implementation / Functional limitation)
- **Severity:** Informational / Functional limitation.
- **Files:** `backend/question_bank/views.py`, `backend/question_bank/urls.py`.
- **Behavior:** No CSV, Excel, or QTI bulk import endpoint is exposed in `QuestionViewSet` or `views.py`. Questions must be authored one-by-one via POST requests.
- **Impact:** Higher administrative friction when migrating existing question repositories from external sources.
- **Fix direction:** Implement a bulk import action (`/api/question-bank/questions/import/`) utilizing the existing `check_content` and `content_hash` duplicate detection routines in an atomic transaction.

### QB-004 — Paper release promotion is evaluated lazily without a scheduled Celery Beat task (Potential, Low)
- **Severity:** Low (operational consistency concern).
- **Files:** `backend/question_bank/paper_services.py:64-74`.
- **Behavior:** `promote_due_releases()` updates `APPROVED` papers whose `release_at <= timezone.now()` to `RELEASED`. However, this function is only invoked lazily when `visible_papers(request)` is evaluated during user HTTP requests. If no user accesses the papers endpoint, a scheduled paper remains in `APPROVED` status past its due timestamp.
- **Impact:** Paper status transitions depend on incoming user requests rather than autonomous background execution. Notifications to subject teachers are delayed until a request triggers promotion.
- **Fix direction:** Add a periodic Celery Beat task (e.g. running every 5 minutes across tenant schemas) to call `promote_due_releases()` and dispatch release notifications autonomously.

# Timetable source review (2026-11-14)

Full source code review of `backend/timetable/` was completed end-to-end under the strict review criteria. All 4 models (`Period`, `Room`, `TimetableEntry`, `TimetableSubstitution`), serializers (`serializers.py`), services (`services.py`), views (`views.py`), URLs (`urls.py`), admin configuration (`admin.py`), app config (`apps.py`), 2 migrations (`0001_initial.py`, `0002_period_academic_year_ref_and_more.py`), and test suite (`tests.py` — 28 test methods total across 7 test classes, plus query count assertions in `backend/core/tests_query_counts.py`) were inspected in source. No tests, migrations, or database commands were executed.

- **Data Models & Database Constraints:**
  - `Period`: Weekly recurring period definition per academic year (`academic_year`, `academic_year_ref`, `name`, `order`, `start_time`, `end_time`, `is_break`). Enforces `unique_together = ("academic_year", "order")`. Break periods (`is_break=True`) participate in daily chronological ordering but cannot have timetable entries.
  - `Room`: Physical facility with `name` (unique=True) and integer `capacity`. Optional on timetable entries (multiple entries with `room=None` allowed).
  - `TimetableEntry`: Weekly recurring schedule slot (`day_of_week` 0=Mon..6=Sun, `academic_year`, `academic_year_ref`, `section`, `subject`, `instructor`, `room`, `period`).
    - Triple database conflict constraints:
      1. Section conflict: `unique_together = ("section", "academic_year", "day_of_week", "period")`
      2. Instructor conflict: `unique_together = ("instructor", "academic_year", "day_of_week", "period")`
      3. Room conflict: `unique_together = ("room", "academic_year", "day_of_week", "period")`
    - Compound index: `("academic_year", "day_of_week")` for high-speed weekly schedule queries.
  - `TimetableSubstitution`: Dated override for a specific calendar date (`timetable_entry`, `date`, `substitute_instructor`, `reason`, `created_by`). Enforces `unique_together = ("timetable_entry", "date")`. Deletion cascades if parent entry is deleted.

- **Business Logic & Conflict Prevention:**
  - `validate_timetable_entry()`: Verifies period belongs to the same academic year; rejects periods with `is_break=True`; checks curriculum grade alignment (`subject.level_id == section.level_id`); strictly verifies that if an instructor is assigned, an official teaching qualification exists in `academics.models.SubjectAssignment(section=section, subject=subject, instructor=instructor)`.
  - `check_entry_conflicts()`: Python-level pre-validation checking class, teacher, and room double-booking, providing granular field error messages prior to database insertion.
  - Concurrency & Race Condition Safety: `create()` and `update()` in `TimetableEntryCreateUpdateSerializer` run inside `@transaction.atomic`. If two concurrent requests pass Python pre-validation simultaneously, the underlying PostgreSQL `unique_together` constraint raises `django.db.IntegrityError`, which is trapped and mapped to a clean HTTP 400 validation error (`{"non_field_errors": ["This slot is already taken. Please choose a different period, room, or instructor."]}`).
  - `validate_substitution()`: Verifies substitute teacher has no recurring class on that day of week and period.

- **Access Scoping & Multi-Tenant Role Isolation:**
  - `user_can_access_section()`: Ensures section exists in the current tenant schema; tenant owners pass unconditionally; instructors can only access sections where they have a `SubjectAssignment`; students can only access their currently enrolled section (`enrollments.filter(is_current=True, section_id=section_id)`); staff holding `view_timetable` have tenant-wide view access. Foreign tenant section IDs return HTTP 403 Forbidden.
  - `user_can_access_instructor_timetable()`: Instructors can view their own schedule; staff with `view_timetable` can view; students and parents are strictly denied access (`if get_student_for_user(request.user) is not None: return False` -> HTTP 403).
  - `MyTimetableView`: Automatically routes callers based on their active identity: students receive their enrolled section schedule; instructors receive their teaching schedule; unlinked callers receive 400 Bad Request.

### TT-001 — Inactive role assignment in timetable permissions and owner check (Confirmed source defect, Low)
- **Severity:** Low (confirmed source defect; shared DB-001 extension).
- **Files:** `backend/timetable/views.py:27-142`, `backend/timetable/services.py:32-35`.
- **Behavior:** Views enforce permissions via `roles.permissions.HasPermission`. Furthermore, `services.is_owner(request)` queries `UserRole.objects.filter(user=request.user, role__slug="owner").exists()` without filtering `is_active=True`. Under DB-001, deactivated role assignments still grant access.
- **Impact:** Users whose timetable management roles or owner roles have been deactivated continue to have schedule creation, modification, and deletion access until cache invalidation.
- **Fix direction:** Add `is_active=True` filter in `services.is_owner()`, and resolve the unified DB-001 active-role remediation in `roles.cache` and `roles.permissions.HasPermission`.
- **Tests:** Add regression test asserting that a user with `UserRole(role__slug="owner", is_active=False)` or deactivated timetable permissions receives HTTP 403 Forbidden.

### TT-002 — Missing Public Schema Defense-in-Depth Guard in views (Defense-in-depth, Low)
- **Severity:** Low (defense-in-depth architectural consistency).
- **Files:** `backend/timetable/views.py:27-320`.
- **Behavior:** ViewSets in `views.py` inherit DRF `ModelViewSet` and `APIView` directly without inheriting `TenantOnlyMixin` or asserting `connection.schema_name != "public"`. While `config/public_urls.py` omits timetable routes (preventing public domain access), defense-in-depth is weaker than `payroll` and `question_bank` which explicitly guard against public-schema execution.
- **Impact:** If public URL configuration is inadvertently modified or route fallbacks occur, views lack an internal schema guard.
- **Fix direction:** Add `TenantOnlyMixin` or `check_tenant_schema()` guard across Timetable views.
- **Tests:** Add test asserting that requests dispatched with `connection.schema_name == "public"` return HTTP 404 or 403.

### TT-003 — Period chronological overlap validation gap (Data integrity, Low)
- **Severity:** Low (data integrity validation gap).
- **Files:** `backend/timetable/models.py:23-44`, `backend/timetable/serializers.py:12-25`.
- **Behavior:** `Period` enforces `unique_together = ("academic_year", "order")`. However, `PeriodSerializer` and `Period.clean()` do not validate that `start_time < end_time`, nor do they verify that consecutive periods do not chronologically overlap (e.g. Period 1 from 08:00 to 09:30 and Period 2 from 09:00 to 10:00 can both be saved if orders differ).
- **Impact:** Misconfigured periods can create silent chronological double-booking across periods that share clock minutes.
- **Fix direction:** Add `validate()` in `PeriodSerializer` to assert `start_time < end_time`, and check against existing periods in the same academic year for time-interval overlaps.
- **Tests:** Add test verifying that creating overlapping periods raises HTTP 400 validation error.

### TT-004 — Room capacity validation omitted against section enrollment (Functional limitation, Low)
- **Severity:** Low (functional limitation / advisory warning gap).
- **Files:** `backend/timetable/models.py:53-62`, `backend/timetable/services.py:90-135`.
- **Behavior:** `Room` model defines `capacity = models.IntegerField(default=30)`. However, `validate_timetable_entry()` does not validate `room.capacity` against `section.capacity` or current enrolled student count.
- **Impact:** An administrator can allocate a lecture section of 60 students to a lab or room with capacity 20 without warning or rejection.
- **Fix direction:** Add validation or advisory warning in `TimetableEntryCreateUpdateSerializer` when `section.enrollments.filter(is_current=True).count() > room.capacity`.
- **Tests:** Add test verifying that room capacity vs enrollment mismatch can be detected and reported.

### TT-005 — Substitution cross-date conflict check gap for substitute teacher (Operational risk, Low)
- **Severity:** Low (operational scheduling race / conflict gap).
- **Files:** `backend/timetable/services.py:186-213`.
- **Behavior:** `validate_substitution()` checks whether the substitute instructor has a regular recurring timetable entry (`TimetableEntry.objects.filter(academic_year=entry.academic_year, day_of_week=day_of_week, period=entry.period, instructor=substitute_instructor).exists()`). However, it does not check if the substitute teacher has already been assigned to *another substitution* on that exact calendar date and period (`TimetableSubstitution.objects.filter(date=date, timetable_entry__period=entry.period, substitute_instructor=substitute_instructor).exists()`).
- **Impact:** A teacher can be substituted into two different class sections during the same period on the same calendar day.
- **Fix direction:** In `validate_substitution()`, add a query checking for existing substitutions for `substitute_instructor` on `date` where `timetable_entry__period == timetable_entry.period`.
- **Tests:** Add test verifying that assigning a substitute instructor to two different timetable entries on the same date and period raises HTTP 400.

# Transport source review (2026-11-14)

Full source code review of `backend/transport/` was completed end-to-end under the strict review criteria. All 5 models (`Vehicle`, `Driver`, `Route`, `RouteStop`, `StudentTransport`, `TransportBill`), serializers (`serializers.py`), services (`services.py`), views (`views.py`), URLs (`urls.py`), app config (`apps.py`), all 3 migrations (`0001_initial.py`, `0002_route_fee_and_optional_stops.py`, `0003_route_required_stop_optional.py`), and both test suites (`tests.py`, `tests_review_fixes.py` — 66 test methods total across 10 test classes, including threading barrier race tests) were inspected in source. No tests, migrations, or database commands were executed.

- **Data Models & Database Constraints:**
  - `Vehicle`: Bus or van tracking (`registration_number` unique=True uppercase, `name`, `make_model`, `capacity` >= 1, `insurance_expiry`, `fitness_expiry`, `is_active`, `notes`).
  - `Driver`: Driver or helper crew (`full_name`, `role` driver/helper, `phone`, `license_number`, `license_expiry`, `staff` FK staff.StaffMember with PROTECT, `is_active`, `notes`).
  - `Route`: Bus run (`name` unique=True, `vehicle` FK PROTECT, `driver` FK PROTECT, `helper` FK PROTECT, `start_point`, `end_point`, `monthly_fee` >= 0, `is_active`, `notes`). Check constraint `transport_route_fee_not_negative`.
  - `RouteStop`: Ordered stop on route (`route` FK CASCADE, `name`, `sequence` >= 1, `pickup_time`, `drop_time`, `monthly_fee`). Constraints: `transport_stop_unique_sequence`, `transport_stop_unique_name`, `transport_stop_fee_not_negative`. Stop fee overrides route fee when set.
  - `StudentTransport`: Student seat (`student` FK PROTECT, `route` FK PROTECT, `stop` FK PROTECT, `mode` both/pickup/dropoff, `pickup_note`, `start_date`, `end_date`, `created_by_user_id`).
    - Partial Unique Constraint: `UniqueConstraint(fields=["student"], condition=Q(end_date__isnull=True), name="transport_one_open_seat_per_student")` guarantees at most one open seat per student at database level.
    - Check Constraint: `transport_seat_end_after_start` ensures `end_date >= start_date`.
  - `TransportBill`: Monthly billing record (`student` FK PROTECT, `month`, `route` FK PROTECT, `stop` FK PROTECT, `amount`, `student_fee` OneToOneField fees.StudentFee PROTECT, `billed_by_user_id`).
    - Unique Constraint: `UniqueConstraint(fields=["student", "month"], name="transport_one_bill_per_student_month")` guarantees idempotency and prevents double-billing for the same calendar month.

- **Concurrency, Capacity & Financial Workflows:**
  - Dynamic Date-Span Peak Occupancy: `services.seats_taken(route, on=date)` iterates seat start/end intervals to calculate maximum concurrent occupancy from `on` onward, preventing overbooking across staggered seat start/end dates.
  - Concurrency Locking: In `services.assign_student()`, the route row is locked via `Route.objects.select_for_update(of=("self",))` (preventing PostgreSQL outer-join locking errors on nullable vehicle while serializing seat assignments on the route), and student row is locked with `Student.objects.select_for_update()`.
  - Student Move Workflow: When moving an existing seated student, `assign_student()` validates `start_date > current.start_date`, atomically sets `current.end_date = start_date - timedelta(days=1)`, and inserts the new `StudentTransport` row in the same transaction with zero gap and zero double-seat overlap.
  - Protected Deletion Mapping: Viewset `destroy()` methods catch Django's `ProtectedError` when records are referenced by active routes, seats, or bills, returning HTTP 409 Conflict with descriptive guidance.
  - Fees Integration & Cancelled Re-Billing: `services.bill_month()` generates `fees.models.StudentFee` entries under fee head "Transport". If a prior fee was cancelled in `fees`, `bill_month()` acquires a row lock on `TransportBill`, generates a replacement fee, and updates the bill pointer cleanly.
  - Public Schema Defense-in-Depth: Both `TransportBaseViewSet.initial()` and `ExpiringDocumentsView.get()` explicitly verify `if connection.schema_name == "public": raise NotFound()`, strictly preventing public-schema execution.

### TR-001 — Inactive role assignment in transport permissions (Confirmed source defect, Low)
- **Severity:** Low (confirmed source defect; shared DB-001 extension).
- **Files:** `backend/transport/views.py:55`, `backend/transport/views.py:215`.
- **Behavior:** Views enforce permissions via `roles.permissions.HasPermission`. Because `roles.cache.get_user_permission_codenames()` queries `UserRole.objects.filter(user=user)` without filtering `is_active=True`, deactivated role assignments continue to grant transport permissions (`view_transport`, `manage_transport`, `assign_transport`, `bill_transport`) until cache invalidation.
- **Impact:** Users whose transport administrative or billing roles have been deactivated retain access to fleet, student seating, and billing endpoints.
- **Fix direction:** Filter `is_active=True` in `roles.cache` and `roles.permissions.HasPermission` as part of the unified DB-001 remediation.
- **Tests:** Add regression test asserting that a user with `UserRole(is_active=False)` for transport permissions receives HTTP 403 Forbidden.

### TR-002 — Lack of self-service student/parent transport endpoint (Functional limitation / Data minimization, Low)
- **Severity:** Low (functional limitation and data privacy scoping gap).
- **Files:** `backend/transport/views.py:41-57`, `backend/transport/urls.py:14-25`.
- **Behavior:** All read endpoints (`vehicles`, `drivers`, `routes`, `stops`, `seats`, `bills`) require `view_transport`. There is no member-scoped self-service endpoint (such as `/api/transport/my-seat/` or `/api/parent-portal/children/<uuid>/transport/`).
- **Impact:** Students and parents cannot view their bus route, stop location, or pickup/drop-off times. If `view_transport` were granted to parents or students, they would gain school-wide visibility of all vehicles, driver personal phone numbers and license numbers, all student seats, and billing logs.
- **Fix direction:** Introduce a dedicated self-service endpoint `/api/transport/my-seat/` (and corresponding parent-portal child route) that returns only the caller's (or linked child's) current route, stop, vehicle registration, and driver contact info without exposing school-wide records.
- **Tests:** Add test verifying that students and parents can query only their own active seat and receive 403 Forbidden on school-wide seat or billing endpoints.

### TR-003 — seats_taken capacity calculation does not filter active student status (Integrity gap / Capacity leak, Low)
- **Severity:** Low (capacity allocation leak).
- **Files:** `backend/transport/services.py:28-43` (`seats_taken`).
- **Behavior:** `seats_taken(route, on=date)` queries `StudentTransport.objects.filter(route=route).exclude(end_date__lt=on)` without checking `student__status="active"`. In contrast, `assign_student` requires `student.status == "active"` and `bill_month` filters `student__status="active"`.
- **Impact:** If an active student holding a transport seat withdraws, transfers, or is expelled from the school (`student.status != "active"`), their open seat continues to occupy vehicle capacity on the route indefinitely, preventing other active students from taking the seat until an administrator manually ends the seat via `/api/transport/seats/<id>/end/`.
- **Fix direction:** In `services.seats_taken()`, add filter `student__status="active"` (or ensure student withdrawal triggers automatic closure of open transport seats).
- **Tests:** Add test creating a seat for a student, updating student status to "withdrawn", and asserting that `seats_taken()` decrements the occupied seat count.

### TR-004 — Route creation/update omits active status and document expiration checks (Operational safety / Validation gap, Low)
- **Severity:** Low (operational validation gap).
- **Files:** `backend/transport/serializers.py:76-94` (`RouteSerializer.validate`).
- **Behavior:** `RouteSerializer.validate()` verifies that the assigned driver has `role == Driver.Role.DRIVER` and helper has `role == Driver.Role.HELPER`, and checks vehicle capacity against currently seated students. However, it does not check whether `vehicle.is_active` or `driver.is_active` is True, nor does it check whether `driver.license_expiry` or vehicle `insurance_expiry` / `fitness_expiry` has already passed.
- **Impact:** Administrators can assign deactivated vehicles, deactivated drivers, drivers with expired licenses, or vehicles with expired fitness certificates to active school bus routes without validation or warning.
- **Fix direction:** In `RouteSerializer.validate()`, verify `vehicle.is_active` and `driver.is_active`, and add validation or advisory warnings if driver license or vehicle fitness/insurance has expired.
- **Tests:** Add test asserting that attempting to assign an inactive driver or vehicle to an active route raises HTTP 400 validation error.

### TR-005 — Lack of automated Celery Beat tasks for monthly billing and document expiration alerts (Operational gap, Informational)
- **Severity:** Informational / Operational automation gap.
- **Files:** `backend/transport/services.py:132-207`, `backend/transport/services.py:211-225`.
- **Behavior:** `bill_month()` and `expiring_documents()` are implemented as on-demand synchronous endpoints called via administrative HTTP requests (`POST /api/transport/bills/run/` and `GET /api/transport/expiring/`). No periodic Celery Beat tasks exist to automatically run monthly transport fee billing on the 1st of each month or send push/email alerts when vehicle insurance or driver licenses are nearing expiration.
- **Impact:** Administrative staff must remember to manually trigger monthly billing and manually check expiring documents, creating risk of missed billing runs or unaddressed license expirations.
- **Fix direction:** Implement periodic Celery Beat tasks: (1) `auto_bill_transport_month` running on the first day of each month, and (2) `alert_expiring_transport_documents` running weekly to dispatch in-app notifications to transport managers.
- **Tests:** Add tests asserting that Celery tasks iterate active tenant schemas and dispatch notifications / execute billing idempotently.




