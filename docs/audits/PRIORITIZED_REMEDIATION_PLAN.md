# Prioritized Remediation Plan — Preliminary

**Current Status (Phase 2.3 Reconciled Baseline):**
- **40 Consolidated Findings** organized into 6 strictly ordered execution phases:
  - Phase A: Critical Security & Tenant Isolation (MT-005, AUTH-001, AUTH-002, AUTH-004, AUTH-005, AUTH-007, AUTH-009, R-003).
  - Phase B: Shared Authorization & Identity Lifecycle (DB-001 / MT-001 / R-001 centralized fix and rollout, AUTH-003, TT-002).
  - Phase C: Financial & Business Integrity (FIN-001, FIN-002, FIN-003, PAY-002, CORE-002).
  - Phase D: Operational Reliability & Automation (TR-005, QB-004, MT-003, DEP-002).
  - Phase E: Data Integrity & Domain Workflows (FO-001, FO-002, ACAD-001, PTM-001, TR-003, TR-004, TT-003, TT-004, TT-005, ATT-001, COURSE-001).
  - Phase F: Performance, Self-Service & Maintainability (CORE-001, TR-002, LIB-002, QB-002, QB-003, RouteSerializer N+1).
- **Execution Boundary:** This is an architectural planning document, not approval to execute code modifications. Zero code changes implemented.

## P0 — access revocation correctness

**R-001 / Medium, confirmed:** Decide the semantics of `UserRole.is_active`. If false means revoked, filter active assignments consistently in role cache, tenant membership, login fallback, `/auth/me/`, and any role-holder notification/report query. Add tests for inactive-only and mixed assignments. Source: `roles/models.py:52`, `roles/cache.py:39`, `accounts/tenant_access.py:41`, `accounts/backends.py:56`, `accounts/views.py:149`.

## P1 — public credential oracle

**R-002 / Low, confirmed:** Remove password checking from public `/api/auth/verify-account/`; this endpoint currently returns `valid_password` for a matching email. Preserve signup UX with a normal authenticated login step and assess whether identity existence must be exposed. Add uniform-response and throttle tests.

## P1 — cookie CSRF policy

**R-003 / Potential Medium, not yet confirmed by browser/deployment test:** `JWTCookieAuthentication.authenticate` reads the access cookie without CSRF/origin validation (`backend/accounts/authentication.py:7-24`); the installed DRF `APIView` wrapper is CSRF-exempt (`rest_framework/views.py:150`), despite `CsrfViewMiddleware` in settings. Cookies are SameSite=Lax (`accounts/utils/jwt_cookies.py:10-26`). A hostile same-site sibling origin may therefore submit unsafe form-compatible API requests if the live tenant domain topology and endpoint parsers permit it. Test with actual browser/domain configuration; then enforce CSRF token/origin checks for unsafe cookie-authenticated calls. This remains a potential risk until verified.

## P1 — continue high-risk endpoint review

Complete object-authorization, file-download and transaction review for student/admission records, fees/online payment, exam marks/results, portal activation and recruitment resumes. No remediation recommendation should be finalized for unreviewed modules.

## P1 — align PTM parent read scope with booking policy

**PTM-001 / Potential Low:** `ParentPTMSessionsView.get` filters by grade but not section; `ParentAvailableSlotsView.get` accepts any published same-tenant session UUID, while `book_slot` later enforces linked-child level/section. First verify school policy and frontend exposure, then apply one shared applicability query to discovery, availability and booking. Add different-section/grade tests. PTM source review is complete; tests were read, not run.

## P2 — payment concurrency and lifecycle

Review fee provider verification, invoice state transitions, duplicate order creation, duplicate webhook behavior, payment allocation/reversal and refund semantics. Add DB-backed PostgreSQL concurrency tests in a disposable CI DB before changing code.

## P1 — front-office gate-pass transition integrity

**FO-001 / Medium, confirmed source vulnerability:** Gate pass `status` is writable through serializer create/update alongside explicit transition actions (`backend/front_office/serializers.py:109-115`, `views.py:70-143`). Restrict status changes to validated actions and add API tests.

**FO-002 / Medium, potential:** `confirm_exit` and `cancel` check then save without row locks. Reproduce only in isolated PostgreSQL concurrency tests; then use a locked transition service and audit trail if confirmed.

**FIN-002 / Medium, confirmed:** Expense `status` is writable via `record_expenses`, bypassing `approve_expenses` lifecycle actions. Restrict status writes and test role-specific mutation paths (`backend/expenses/serializers.py:32-63`, `views.py:48-120`).

**FIN-003 / Low, potential:** Full bank account number and IFSC are serialized to `view_expenses` readers. Confirm role policy and workflow need, then mask or split permission as appropriate (`backend/expenses/serializers.py:14-31`).

**ACAD-001 / Medium, potential:** Academic-year overlap validation is a serializer read-before-write without a database exclusion constraint or shared lock (`backend/academics/serializers.py`; AcademicYear unique constraints cover name/current only). Confirm PostgreSQL approach, preflight existing rows, then add isolated concurrency tests before any schema change.

## P2 — operational verification

Verify live TLS termination, forwarded-proxy trust, Redis access policy, DB grants, backup/restore, Beat singleton, Celery retries, and task-duration monitoring. These cannot be concluded from repository files alone.

## Newly identified remediation priorities

- **High, confirmed (MT-005):** Remove shared `User` deletion from tenant-local student deletion. Keep identity cleanup tenant-scoped; reserve global account deletion for an explicit platform lifecycle action that checks all tenant references. Regression test with the same global user linked in two schemas. Sources: `students/views.py:343-385`, `accounts/signals.py:14-55`.
- **High, confirmed (AUTH-002):** Replace ordinary directory-view access to credential distribution with a narrowly scoped issuance workflow; avoid persistent decryptable temporary passwords. Sources: `students/views.py:192-240`, `staff/views.py:202-250`, `families/views.py:122-163`.
- **Medium, confirmed (AUTH-003):** Enforce required password change on the backend before protected API operations; retain UI guard as user guidance.
- **Medium, potential (DEP-001):** Define the TLS termination point and only trust forwarded scheme from that trusted edge. The committed Compose/Nginx config publishes 443 without an SSL listener; verify live proxy and origin firewall before classifying production exposure.
- **Low hardening (DEP-002):** Run backend/worker containers non-root, scope internal networks, configure Redis ACL/auth and add container resource/security controls. Redis is not published to the host in the checked-in stack.
- **Informational deployment gap (DEP-003):** Document where the platform frontend and any systemd-managed services run; the checked-in Compose deploys only the tenant frontend, and no systemd unit is present.
- **Medium, confirmed path (AUTH-004):** Stop accepting admission capability tokens in query strings/forms and ensure sensitive URL parameters are redacted in edge logs. The current tenant UI sends the token in a header, but API fallback parameters are accepted and Nginx logs `$request`.
- **Medium, confirmed (AUTH-005):** Apply separate `view_admissions` and `manage_admission_applications` checks by method on application list/create and detail/read-update views. Current read permission allows create and PATCH of applicant/guardian and placement data.
- **Medium, potential (AUTH-006):** Define a privacy lifecycle for candidate status access codes; the strong token has no expiry/revocation path and status can return interview location/URL.
- **Medium, potential (FIN-001):** Serialize fee edit/cancel and payment through the same row lock and transaction; add PostgreSQL concurrency coverage before relying on application-level “immutable after payment” checks.
- **Potential SSRF (AUTH-007; severity pending validation):** Push subscription endpoint accepts arbitrary HTTPS hosts and a worker later calls `pywebpush.webpush` against them. Verify installed client redirects/DNS behavior and worker egress in isolation; restrict destinations and network egress before enabling push broadly.
- **Potential privacy scope (AUTH-008; Medium pending policy confirmation):** Health alert access can omit the section and returns tenant-wide active student allergies/conditions and medication details to `view_health_records` holders. Confirm intended roles and minimum-necessary disclosure, then scope by section/medical permission if required (`backend/health/views.py:194-220`).
- **Potential upload bypass (AUTH-009; Medium pending live config validation):** `scan_file_for_malware` returns clean when scanning is disabled unless `CLAMAV_FORCE_FAIL_CLOSED` is truthy; production settings do not declare that force flag. Confirm runtime config and enforce fail-closed production behavior across admission, homework and staff leave upload callers.
- **Operational risk, potential:** Prevent duplicate online fee orders from being created against the same outstanding balance or make the user experience/reconciliation path explicit. Settlement locks/rechecks and avoids double allocation, but already-captured concurrent charges may need staff action (`fees/services.py:532-690,693-930`).
- **Privacy risk, potential:** Treat fee reminder URLs as bearer secrets; review delivery, access-log, referer, revocation and link expiry exposure (current max age 14 days).

## Exit criteria for final audit

Do not call the SaaS secure/complete until every first-party app's endpoints have a reviewed status, critical cross-tenant file/task paths are covered, the frontend/backend contract map is complete, the test plan has been assessed in an isolated environment, and each finding is separated into confirmed defect, potential risk, or test gap.
# Continuation source findings (2026-11-14)

- **MT-005 (High, source-confirmed unsafe delete paths):** Include both demo seed `--clear` flows and fixed-username superuser ownership ambiguity in the cross-tenant identity fix and regression matrix; no production execution is established.
- **CORE-001 (Potential, Medium):** Bound XLSX expanded-content/row processing before full materialization and normalize malformed workbook errors; no crafted workbook runtime test was run.
- **CORE-002 (Potential, Medium, policy-dependent):** Confirm opening-fee duplicate/installment policy, then add concurrency-safe idempotency only if each student/head/year opening row is intended to be unique.
- **Policy follow-up:** Decide whether inactive Organizations must be rejected at domain resolution/authentication; source currently does not check `Organization.is_active`, but no policy/runtime evidence establishes a vulnerability.
- **COURSE-001 (Potential, Medium, policy-dependent):** Split assignment definition edit/delete permissions from `grade_assignment` after confirming intended role policy. Add regression coverage for generic ViewSet update/delete.
- **ATT-001 (Potential, Low):** Validate attendance lock input with a Boolean serializer rather than Python truthiness; verify actual frontend payload contract first.
- Attendance singleton and role helper follow-ups: decide singleton invariant for `AttendanceSettings.get_solo()` and align attendance owner bypass with DB-001 active-role semantics.
- Course assignment creation should become atomic, and point/penalty bounds plus inactive-student targeting should be explicitly validated.
- **INV-001 (Confirmed source defect, Low):** `backend/inventory/alerts.py:36-39` resolves low-stock alert recipients via `UserRole.objects.filter(...)` without filtering `is_active=True`. Deactivated role holders still receive low-stock in-app notifications and email queue entries. Add `is_active=True` filter to the query and add inactive role assignment regression coverage.
- **LIB-001 (Confirmed source defect, Low):** `backend/library/views.py:27-42` enforces permissions via `HasPermission`, which relies on the role cache. Under DB-001, inactive `UserRole` assignments still contribute permissions. Include library permissions (`manage_library`, `lend_library_books`, `manage_library_fines`, `view_library`) in the unified DB-001 active-role remediation and add regression coverage.
- **LIB-002 (Potential, Low, policy-dependent):** `LoanViewSet` and `FineViewSet` require `view_library` for list/retrieve, granting school-wide visibility of circulation and fine records. Provide dedicated self-service endpoints (`/api/library/loans/mine/`) for students and staff to view their own borrowed books and fines without requiring tenant-wide `view_library`.
- **PAY-001 (Confirmed source defect, Low / Shared DB-001):** `backend/payroll/views.py:16-35` and `run_views.py:16-35` enforce permissions (`view_payroll`, `manage_salary_structures`, `run_payroll`, `approve_payroll`, `record_payroll_payment`) via `HasPermission`, which relies on `roles.cache`. Under DB-001, deactivated `UserRole` assignments (`is_active=False`) still contribute permissions. Include payroll permissions in the unified DB-001 active-role remediation and add regression coverage.
- **PAY-002 (Policy observation / Operational risk, Medium, policy-dependent):** Dual-control maker-checker enforcement (`require_separate_approver`) in `PayrollSettings` can be disabled via PATCH on `/api/payroll/settings/` by any user holding `manage_salary_structures`. When disabled, a user holding both `run_payroll` and `approve_payroll` can prepare and self-approve monthly disbursements. Restrict `require_separate_approver` modification to tenant owners / superusers, emit an audit trail event on change, or make dual-control mandatory in production multi-user tenant tiers.
- **QB-001 (Confirmed source defect, Low / Shared DB-001):** `backend/question_bank/views.py:48-50,113` and `paper_views.py:46-52` enforce permissions (`view_question_bank`, `create_questions`, `review_questions`, `manage_question_bank`, `prepare_papers`, `approve_papers`) via `HasPermission` and `HasAnyPermission`, which rely on `roles.cache`. Under DB-001, deactivated `UserRole` assignments (`is_active=False`) still contribute permissions. Include question bank permissions in the unified DB-001 active-role remediation and add regression coverage.
- **QB-002 (Missing feature / Functional limitation, Low):** `Question` model lacks support for image or diagram attachments (`Question.body` is plain text; options are text strings). Add `QuestionAttachment` model or sanitized upload workflow with ClamAV malware scanning.
- **QB-003 (Missing feature / Functional limitation, Low):** No bulk import API (CSV/Excel/QTI) exists for question authoring. Implement `/api/question-bank/questions/import/` using transactional validation and content hash de-duplication.
- **QB-004 (Operational risk, Low):** Paper release promotion (`promote_due_releases()`) is only triggered lazily when users query the papers endpoint. Implement a recurring Celery Beat task to promote scheduled papers to `RELEASED` autonomously and dispatch notifications to subject teachers on time.
- **TT-001 (Confirmed source defect, Low / Shared DB-001):** `backend/timetable/views.py:27-142` and `services.py:32-35` enforce permissions (`view_timetable`, `manage_timetable`, `manage_periods`, `manage_rooms`, `manage_substitutions`) via `HasPermission`, and check owner bypass via `services.is_owner()`, which queries `UserRole.objects.filter(role__slug="owner")` without checking `is_active=True`. Under DB-001, deactivated role assignments still grant access. Add `is_active=True` filter in `services.is_owner()`, include timetable permissions in the unified DB-001 active-role remediation, and add regression tests.
- **TT-002 (Defense-in-depth / Missing guard, Low):** `backend/timetable/views.py` lacks `TenantOnlyMixin` or an explicit schema check (`connection.schema_name == "public"`). Although `PUBLIC_SCHEMA_URLCONF` omits timetable routes, adding explicit schema rejection aligns timetable views with security defense-in-depth patterns observed in `payroll` and `question_bank`. Add `TenantOnlyMixin` across timetable viewsets and APIViews.
- **TT-003 (Data integrity / Validation gap, Low):** `Period` enforces `unique_together = ("academic_year", "order")` but lacks chronological interval validation in `PeriodSerializer.validate()`. Period start time can be later than end time, and consecutive periods can overlap chronologically. Add `start_time < end_time` validation and non-overlapping interval checks against existing periods in the same academic year.
- **TT-004 (Functional limitation / Advisory warning, Low):** `validate_timetable_entry()` does not compare `room.capacity` against section enrollment, allowing class sections with large student rosters to be assigned to undersized rooms. Add advisory warning or optional capacity check in `TimetableEntryCreateUpdateSerializer`.
- **TT-005 (Operational risk / Scheduling conflict, Low):** `validate_substitution()` checks whether the substitute instructor has a recurring timetable entry on that day/period, but omits checking whether the substitute has already been assigned to *another substitution* on that exact calendar date and period. Add `TimetableSubstitution.objects.filter(date=date, timetable_entry__period=entry.period, substitute_instructor=substitute_instructor).exists()` check.
- **TR-001 (Confirmed source defect, Low / Shared DB-001):** `backend/transport/views.py:55` and `views.py:215` enforce permissions (`view_transport`, `manage_transport`, `assign_transport`, `bill_transport`) via `HasPermission`, which relies on `roles.cache`. Under DB-001, deactivated `UserRole` assignments (`is_active=False`) still contribute permissions. Include transport permissions in the unified DB-001 active-role remediation and add regression coverage.
- **TR-002 (Functional limitation / Data minimization, Low):** `StudentTransport` and `Route` require school-wide `view_transport`, with no self-service endpoint for students and parents to view their own bus assignment, driver contact info, and stop schedule. Provide dedicated self-service endpoints (`/api/transport/my-seat/` and `/api/parent-portal/children/<uuid>/transport/`) to return caller-specific transport data with driver phone/license masked.
- **TR-003 (Integrity gap / Capacity leak, Low):** `seats_taken()` in `backend/transport/services.py:34` does not filter `student__status="active"`. Withdrawn or transferred students who held open transport seats continue occupying bus capacity indefinitely until manually closed via `/api/transport/seats/<id>/end/`. Add `student__status="active"` to `seats_taken()`, or trigger automatic seat closure upon student withdrawal.
- **TR-004 (Operational safety / Validation gap, Low):** `RouteSerializer.validate()` in `backend/transport/serializers.py:76-94` omits checks verifying that assigned vehicles and drivers are active (`is_active=True`), and does not check whether a driver's license or vehicle fitness/insurance has expired. Add validation in `RouteSerializer` to prevent assigning inactive or expired vehicles/drivers.
- **TR-005 (Operational automation gap, Informational):** Monthly transport billing and document expiration monitoring depend on manual HTTP requests (`POST /api/transport/bills/run/` and `GET /api/transport/expiring/`). Implement periodic Celery Beat tasks to run automated monthly billing on the 1st of each month and dispatch proactive alerts when driver licenses or vehicle fitness certificates are nearing expiration.

