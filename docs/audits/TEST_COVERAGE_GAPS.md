# Test Coverage Gaps — Progress Record

**Current Status (Phase 2.3 Reconciled Baseline):**
- **Test Inventory Discovered:** 90 test files, 474 test classes, 2,276 test methods across all 33 applications (43 files, 244 classes, 1,096 methods in 18 fully reviewed apps; 47 files, 230 classes, 1,180 methods in 15 partially reviewed apps).
- **Test Source Inspection:** 1,354 test methods read line-by-line (1,096 methods across 18 fully reviewed apps + 258 methods sampled across 15 partially reviewed apps).
- **Runtime Execution Status:** **STRICTLY ZERO RUNTIME TESTS EXECUTED.** Zero tests passed at runtime. No database schemas created, no tests run.

## Existing test inventory observed

The backend has app-local `tests.py` and many focused `tests_*.py` files. This review read `roles/tests_permission_cache.py`, `roles/tests.py`, `roles/tests_seeding.py`, `accounts/tests_tenant_access.py`, `accounts/tests_login_stale_cookie.py`, and selected portions of `accounts/tests.py`. Tests create PostgreSQL tenants and schemas; they are integration tests, not harmless unit-only checks.

The tenant membership tests cover cross-school role membership, profile-only/role-only memberships, public-host behavior, stale invalid cookies, and strict default permissions. Role cache tests cover role removal and grant add/remove, tenant cache separation and cache failure fallback. They do **not** test `UserRole.is_active=False`, despite the production permission code ignoring that flag.

Accounts tests include logout blacklist, cookie flags, throttles, password policy/reset expiry/reuse/refresh revocation and generic reset response. This is useful coverage but does not prove CSRF enforcement for cookie JWT unsafe methods. We have not audited every assertion or suite.

The checked-in `.github/workflows/ci.yml` runs tenant frontend typecheck/build and a PostgreSQL/Redis-backed Django test matrix on pushes/PRs to `main`; it also runs Django check and `makemigrations --check --dry-run`. Its listed test labels omit the `health` and `hostel` apps even though both contain `tests.py`. This is workflow source inspection only; no CI run was triggered and no conclusion is made about current GitHub status.

## Prioritized missing or unverified coverage

1. **Tenant isolation:** every object endpoint with supplied UUID IDs; cross-tenant host with valid other-tenant JWT; disabled/unknown tenant; public-schema request to tenant route; soft-link reassignment and orphan cases.
2. **RBAC:** inactive UserRole, user with one inactive and one active role, role deletion/reassignment, cache invalidation under concurrent changes, active_role query manipulation, superuser audit behavior.
3. **CSRF:** unsafe authenticated cookie requests with no token, valid token, cross-origin and sibling-subdomain origin. Confirm actual deployment cookie/domain behavior.
4. **Files:** private admission/resume/submission/leave/receipt files by same-tenant unauthorized user, other tenant, unauthenticated user, path traversal and malformed UUID.
5. **Payments:** duplicate callbacks, same gateway payment applied to two invoices, wrong order/amount/currency/status, duplicate webhook concurrency, late payment after retention, provider lookup outage, subdomain reservation race, and pay-now parallel orders.
6. **Financial calculations:** GST rounding/split boundaries, partial fee allocation, reversal effects, installment/concession calculations, invoice periods around timezone/year boundary, one-time validity.
7. **Transactions/concurrency:** admission seat limit, student capacity, stock issue/transfer, payroll run/approve/pay, attendance duplicate marking, exam marks moderation/recheck, appointment/PTM slot booking, receipt numbering.
8. **Task reliability:** task retries/idempotency, tenant-context restoration after exception, batch/deadline behavior, duplicate Beat, outbox claim/recovery, per-tenant error isolation.
9. **Frontend integration:** API contract tests for pagination, status enums, upload responses, stale query cache after tenant/user switch and refresh concurrent requests.

## Newly identified regression cases

- Cross-tenant identity lifecycle: create one global user with student/profile/role rows in two schemas; deleting the student in one schema must preserve the other tenant's records and role assignment.
- Credential distribution: users with only `view_student`, `view_staff` or `view_family` must not retrieve plaintext temporary credentials; intended issuance should be one-time and auditable.
- Password rotation policy: with `needs_password_change=True`, direct API requests to protected domain writes must be denied while login, refresh/logout and password change remain available.
- `UserRole.is_active=False`: test membership, permission-cache results, `/me/` output and cache invalidation on active-state updates.
- Tenant-specific Celery execution: enqueue the same task for two schema IDs, assert each query sees only its tenant, assert context returns to the caller schema on success and exception, and reject unknown/public schema names where appropriate. Cover duplicate delivery and retry/idempotency for notification, receipt, payment reconciliation and admissions scanning tasks.
- Payment idempotency: race signed callback, webhook and manual reconciliation for the same gateway order; assert exactly one Payment, one receipt number, one allocation set and stable order status. Race two orders against one fee balance and verify captured excess payment becomes explicit reconciliation work, never duplicate allocation.
- Fee mutation/payment concurrency: race `StudentFeeUpdateView.patch` and `CancelStudentFeeView.post` with `RecordPaymentView.post` against one fee; assert the lock/check ordering prevents editing or cancelling a fee once a payment allocation commits.
- Unauthorized document download: for admission documents and recruitment resumes, test unauthenticated, other tenant, same tenant without permission, malformed IDs and clean/infected scan states; assert no file bytes or X-Accel path escapes.
- Admission capability-token logging: assert status/upload/download require header capability tokens, query/form tokens are rejected, and proxy access logs cannot retain bearer secrets. Test old rotated/expired tokens against each operation.
- Admissions read/write separation: assign a user only `view_admissions`; GET list/detail succeeds while POST application, PATCH detail, and all other state-changing methods are denied. Verify `manage_admission_applications` grants only the intended write methods and status/decision continue to require their dedicated permissions.
- Recruitment candidate capability lifecycle: verify access code hash-only storage and constant-time lookup; test intended expiry/revocation policy, replaced/expired token behavior and whether interview meeting URLs should appear in candidate status.
- RBAC endpoint matrix: for each method/action, test anonymous, unrelated role, scoped role, inactive role, owner and superuser; include object UUIDs belonging to a different student/application in the same tenant.
- Cookie CSRF browser matrix: exercise unsafe API calls with access cookies from same-origin, hostile same-site sibling, and cross-site origins; cover form and JSON parsers, and verify required CSRF token/origin behavior. Django middleware is present, but DRF APIView's CSRF exemption and cookie authentication path make middleware presence alone insufficient evidence.
- Web Push SSRF isolation: register endpoints resolving to loopback, private IPv4/IPv6, link-local/metadata, reserved, redirecting, and rebinding hosts; assert they are rejected before any outbound request. Confirm only approved push providers are reachable from workers and that one failed endpoint cannot expose VAPID material or stall other tenants.
- Health data scope: test tenant-wide versus assigned-section visibility for `view_health_records`, ensure classroom alerts return only policy-approved allergy/condition fields, restrict medication details to authorized medical roles, and retain linked-parent-only child access.
- Antivirus fail-closed: for admission, homework and staff leave uploads, test scanner disabled, unreachable, timeout, infected and malformed responses. In production settings, disabled/unavailable scanning must reject or quarantine, never return a clean result.
- PTM read/booking applicability: for linked children in same/different sections and grades, assert parent session listing and availability match `book_slot` applicability; reject arbitrary published session UUIDs without exposing teacher/slot metadata. Test concurrent bookings at database level in an isolated disposable test DB (not production).
- Front-office gate-pass integrity: create/update/partial-update payloads cannot directly set `status`; only explicit issue/confirm-exit/cancel transitions change it. Add isolated PostgreSQL concurrent confirm-exit versus cancel test; exactly one valid terminal state should persist with matching exit timestamp and transition audit.
- Expense authorization: a user with `record_expenses` but not `approve_expenses` cannot change status to cancelled/approved through create, PUT, or PATCH; only explicit lifecycle action can change status, with actor/reason audit. Verify day-book and summary totals after each transition.
- Expense account confidentiality: verify the minimum roles allowed to read complete bank account number/IFSC; if routine `view_expenses` users do not need it, mask details in list/retrieve and retain full values only for a separately authorized workflow.
- Academic-year overlap integrity: concurrent overlapping create/update attempts on separate PostgreSQL connections must not both commit; adjacent intervals remain valid, and separate tenant schemas remain independent. Current serializer overlap tests are sequential only.
- Academic subject assignment consistency: verify a subject can only be assigned to a section at the same academic level, if that is the intended school rule; test both serializer/API rejection and legacy-data audit.
- Calendar frontend contract: assert backend uppercase enum responses map to UI state, audience filter behavior matches backend, and paginated list results are consumed safely. Existing test source covers backend contracts only.
- Frontend contract checks: admissions uploads and token rotation, public token URL handling, credential distributions, fee order verify, pagination and error envelope types; clear query cache on logout/tenant switch.

## Safe execution decision

A redacted check of `backend/.env` found a loopback DB host, port and expected identity configured, suggesting Django would use its derived `test_<DB_NAME>` database. No DB-backed tests have been run because tenant fixtures create/drop schemas and test setup runs migrations, while the current request also prohibits schema changes. Pure tests with no database/migration side effects may be considered after source inspection. This is a test plan, not a claim of execution.
# Attendance coverage added to source inventory

`attendance/tests.py` and `tests_absence_alerts.py` were inspected but not run. Existing coverage includes DB uniqueness, settings validation/calculation, active roster filtering, bulk atomic rejection, repeated upsert, session lock/override, instructor assignment scope, student own-history enforcement, cross-tenant setup, per-action permissions, audit events, reports, staff attendance, query-count regression, academic-year fallback and absence-alert gating/dedupe/date/failure handling.

Add isolated regression cases for: (1) lock endpoint rejects string/number/null values and consistently honors JSON false; (2) concurrent first `AttendanceSettings.get_solo()` calls preserve singleton behavior or explicitly avoid singleton assumptions; (3) inactive owner role does not grant section bypass, aligned with DB-001 policy; (4) concurrent attendance submissions do not leak integrity errors and preserve complete mark sets; (5) staff history cross-role/object policy is explicit; (6) alert callbacks keep latency and notification-provider retry behavior within a defined SLO. Do not run against production data; tenant-schema tests require disposable PostgreSQL.

# Course content source test coverage (tests inspected, not run)

Existing tests cover content target matching and query scaling, bulk enrollment academic-year checks, assignment submission identity and allowed-field boundaries, submit/grade state transitions, score limits, download access for student/parent/grader, cross-tenant download denial, direct submission media path denial, and subject enrollment authorization. Add cases for assignment generic update/destroy under grader-only permission (COURSE-001), atomic rollback of assignment creation when one dependent operation fails, inactive/withdrawn student behavior for auto-created pending submissions, bounds for total points/late penalty, cross-target reference ownership, unauthorized content CRUD, and `external_url` policy (including SSRF/product decision where consumed server-side). Runtime file exposure requires validation against deployed Nginx/storage, not only Django route tests.

# Core test source coverage (all read; not run)

All 14 Core test modules were read: `tests.py`, `tests_bulk_import.py`, `tests_db_guard.py`, `tests_db_guard_adapter.py`, `tests_db_guard_django_contract.py`, `tests_db_guard_settings.py`, `tests_db_identity.py`, `tests_migration_gate.py`, `tests_query_counts.py`, `tests_query_params.py`, `tests_seed_connect.py`, `tests_system_health.py`, `tests_tenant_identity_guard.py` and `tests_tenant_model_integration.py`. They cover DB identity/guard behavior without real connection use in guard contract cases, tenant mixin call ordering/MRO, migration-gate argument parsing and repository policy, parameter validation, query-count constraints, system health redaction/permissions/metrics, and synthetic tenant integration. The seed-connect integration test invokes management commands and has cleanup behavior but was not executed.

Add regression tests (in isolated disposable tenant schemas only) for MT-005 through both demo `--clear` paths: a shared public user linked to a profile/person in a sibling schema must remain, and an unrelated pre-existing account with the fixed seed superuser username must not be deleted. Add import tests for expanded XLSX/resource limits and parser exception handling (CORE-001), repeated opening-fee file confirmation and intentional installment behavior (CORE-002), and concurrent student-capacity checks if plan limits must be strict. Tests remain unexecuted; no test database was touched.

# Inventory test source coverage (all read; not run)

All 4 Inventory test modules were read: `tests.py` (43 test methods), `tests_assets.py` (27 test methods), `tests_purchases.py` (37 test methods), and `tests_seed.py` (7 test methods), totaling 114 test methods. The test harness (`InventoryFixture`) creates real PostgreSQL tenant schemas (`inv_a`, `inv_b`), exercises multi-tenant isolation, tests thread barriers for concurrency race cases (`threading.Barrier`), enforces ledger immutability and PostgreSQL constraints, validates end-to-end API authorization across all 58 endpoint-method pairs, and tests seed commands and clearing.

Coverage gaps identified:
1. **Inactive role assignment in alert recipients (INV-001 / DB-001):** `LowStockAlertTests` in `tests_purchases.py` tests inactive `User` records (`test_viewers_issuers_and_inactive_users_are_not_told`), but omits testing a user whose `UserRole.is_active` flag is set to `False`. A regression test should assert that deactivated role holders do not receive low-stock notifications or queued emails.
2. **Purchase line limits under high load:** Serializer validation restricts purchases to 200 lines (`PurchaseCreateSerializer.lines`). Concurrency tests verify opposite-ordered purchase lock ordering, but long-running purchases near the 200-line limit under concurrent stock transactions should be explicitly exercised.
3. **Frontend synchronous pagination limits:** Frontend hook `useAllOf` iterates up to 20 pages synchronously. While backend API tests verify pagination bounds, large inventories should have stress tests asserting frontend client resilience.

# Library test source coverage (all read; not run)

Both Library test modules were read: `tests.py` (70 test methods) and `tests_review_fixes.py` (3 test methods), totaling 73 test methods. The test harness (`LibraryFixture`, inheriting from `TransactionTestCase`) provisions two real PostgreSQL tenant schemas (`lib_a`, `lib_b`), asserting multi-tenant isolation and 404 responses for cross-tenant ID queries.
Existing coverage includes:
- Concurrency race tests using `threading.Barrier`: concurrent issue attempts on the same copy (exactly one succeeds, one fails with 409), concurrent issue attempts against borrower quota limit (exactly one succeeds, one fails with 409), concurrent copy edit vs issue lock safety.
- Model constraints: `library_one_open_loan_per_copy`, `library_loan_due_after_issue`, `library_one_fine_per_loan_and_kind`, borrower check constraints.
- Catalogue operations: categories, books, copies, search filtering, ISBN indexing, price check constraints, deletion protection (`on_delete=models.PROTECT`).
- Circulation lifecycle: issue book, return book, lost book, renewals (quota limit, overdue rejection), overdue fine calculation, lost fine calculation.
- Fine workflows: staff fine desk collection (`collect_fine`), student fine billing to fees (`bill_fine` integration with `fees.services.assign_student_fee`), fine waiving (`waive_fine`), waiver reason requirement, immutable billed fines.
- Settings management: singleton constraint, validation bounds, allowlist enforcement.
- Timezone safety: `school_today()` midnight timezone handling in `tests_review_fixes.py`.

Coverage gaps identified:
1. **Inactive role assignment in permissions (LIB-001 / DB-001):** Permission tests exercise valid roles and unauthorized roles, but omit testing a user whose `UserRole.is_active` flag is set to `False`. A regression test should assert that deactivated role holders receive 403 Forbidden on circulation and management endpoints.
2. **Automated overdue loan scan task:** Overdue loans are identified dynamically at query time (`overdue_loans()` service). The repository currently lacks a periodic background Celery task to scan for overdue loans and emit daily notifications/alerts to borrowers and librarians. When implemented, background task retry, idempotency, and tenant iteration tests should be added.
3. **Borrower self-service endpoint coverage:** Currently, all loan and fine endpoints require school-wide `view_library`. When borrower self-service endpoints (`/api/library/loans/mine/`) are implemented (LIB-002), tests should verify that students and staff cannot access other members' circulation or fine records.

# Payroll test source coverage (all read; not run)

All three Payroll test modules were read: `tests.py` (36 test methods), `tests_runs.py` (48 test methods), and `tests_payslips.py` (20 test methods), totaling 104 test methods. The test harness (`PayrollFixture`, inheriting from `TransactionTestCase`) provisions two real PostgreSQL tenant schemas (`pay_a`, `pay_b`), asserting multi-tenant isolation, cross-tenant 404 responses, and role-based access control.
Existing coverage includes:
- Concurrency race tests using `threading.Barrier`: concurrent `set_salary` race (one succeeds, one aborts/raises), concurrent `assign_component` race, concurrent `calculate_run` race, concurrent `approve_run` race (dual approval blocked, double approval prevented).
- Model immutability & validation: `StaffSalary` runtime save/delete immutability (`RuntimeError`), `UniqueConstraint` on staff + effective_from, `StaffSalaryComponent` unique open component constraint, `PayrollSettings` singleton constraint and thread-safe lock.
- Run lifecycle & state transitions: DRAFT -> CALCULATED -> APPROVED -> PAID, and CANCELLED. Lock enforcement preventing payslip, payslip line, and payroll adjustment mutation once run is locked (`is_locked=True`).
- Attendance & Leave Loss of Pay (LOP) calculations: mid-month joining date unpaid day counting, unpaid leave days, attendance absent/half-day penalties, de-duplication so a single date is never penalized twice, exclusion of Sundays/weekly-off and published holidays.
- Maker-checker separation of duties: `services.approve_run` rejects self-approval when `require_separate_approver=True` if `prepared_by_user_id == approved_by_user_id`.
- Negative net pay rejection: approval blocked if any payslip has `net_amount < 0`.
- Self-service privacy (`MyPayslipViewSet`): staff can view and download their own payslips in approved/paid runs; 404 for other staff payslips; unapproved runs return empty list.
- Bank CSV export sanitization: formula injection defense test verifying `=`, `+`, `-`, `@` characters in staff names/accounts are prepended with an apostrophe.
- PDF generation: ReportLab canvas rendering, font fallbacks (`?` substitution), memory buffer streaming.
- In-app notification integration: `transaction.on_commit(notify_payslips_ready)` dispatches notifications to staff.

Coverage gaps identified:
1. **Inactive role assignment in permissions (PAY-001 / DB-001):** Permission tests exercise valid roles and unauthorized roles, but omit testing a user whose `UserRole.is_active` flag is set to `False`. A regression test should assert that deactivated role holders receive 403 Forbidden across all payroll endpoints.
2. **Maker-checker toggle security & audit trail (PAY-002):** Tests cover `require_separate_approver=True` and `False` behavior, but do not assert audit logging or elevated authorization when toggling `require_separate_approver` via `PayrollSettingsView`.
3. **High headcount bulk calculation stress testing:** Tests run with 2-10 staff members. Performance under 500-2,000 staff members with complex component matrices and year-long attendance histories should be verified in load tests to measure query count and execution time.
4. **Mid-month salary raise proration:** Current calculation takes `salary_on(staff, period_end)` or active salary for the month without pro-rating if a staff member received a salary hike mid-month (e.g. on the 15th). Tests should document and verify expected system behavior for mid-month salary modifications.

# Question Bank test source coverage (all read; not run)

All three Question Bank test modules were read: `tests.py` (38 test methods), `tests_papers.py` (28 test methods), and `tests_stage_a.py` (15 test methods), totaling 81 test methods. The test harness (`QuestionBankFixture`, `PaperFixture`, inheriting from `TransactionTestCase`) provisions two real PostgreSQL tenant schemas (`qb_a`, `qb_b`), asserting multi-tenant isolation, cross-tenant 404 responses, and role-based access control.
Existing coverage includes:
- Concurrency race tests using `threading.Thread`: concurrent review decisions on the same question (exactly one succeeds with 200, one fails with 400), concurrent paper approvals by two administrators (exactly one succeeds with 200, one fails with 400).
- Authoring scope: teachers can write questions only for assigned subjects; non-teachers cannot write; managers and owners write for any subject; client cannot tamper with status, version, or author.
- Content validation: options validation (2–8 options, MCQ single correct, multi-select >= 1 correct, true/false exactly true and false), non-choice questions require model answers and forbid options; marks in 0.5 steps; duplicate question detection via SHA-256 hash.
- Versioning & Immutability: version incrementation on change; `QuestionVersion` creation; history endpoint; subject immutability; never-submitted draft deletion vs post-submission archive requirement.
- Review workflow: reviewer approval and author notification; changes requested -> edit -> resubmit -> approve cycle; comment requirements for reject/changes; self-review prevention (owner/reviewer cannot review own question); subject reviewer scoping.
- Visibility & Student privacy: colleague sees approved questions of taught subject, never drafts; reviewer never sees unsubmitted drafts; teacher of other subject sees nothing; `view_question_bank` reads approved across all subjects; students and parents receive 403 Forbidden on all endpoints.
- Paper assembly & blueprint: total marks matching ExamSchedule; unique set label per exam/subject; published exam rejection; approved-only question addition; sibling set question isolation (Set A vs Set B); autofill following blueprint rules; atomic autofill rollback on shortfall.
- Paper validation & approval: pre-submission problems check; blueprint rule shortfall matching; maker-checker approval prevention (`prepared_by_user_id == user.id` blocked); paper content freezing into `frozen_content` JSON; question edits/archivals after approval do not mutate approved paper.
- Release & Access: subject teacher sees paper only after release; scheduled release promotion; non-subject teacher cannot view; student/parent 403; access logging for paper and answer key opens; answer stripping on `printable` vs answer retention on `answer-key`; paper withdrawal with reason freeing questions and set label.

Coverage gaps identified:
1. **Inactive role assignment in permissions (QB-001 / DB-001):** Permission tests exercise valid roles and unauthorized roles, but omit testing a user whose `UserRole.is_active` flag is set to `False`. A regression test should assert that deactivated role holders receive 403 Forbidden across all Question Bank endpoints.
2. **Celery Beat paper release task testing (QB-004):** `promote_due_releases()` is tested via in-request calls, but no background Celery Beat task test exists for multi-tenant autonomous release execution.
3. **High question volume blueprint autofill stress testing:** Tests verify autofill with 10–20 pool questions. Large question bank pools (5,000–50,000 questions across 50 chapters) should be tested to ensure acceptable in-memory shuffle and query latency.
4. **Multi-section paper complex rule coverage:** Additional tests for complex overlapping rules (e.g. general rules vs specific chapter rules across multiple sections) to verify optimal question distribution and minimum shortfall.

# Timetable test source coverage (all read; not run)

All test files for Timetable were read: `backend/timetable/tests.py` (697 lines, 28 test methods across 7 test classes) and query count test module `backend/core/tests_query_counts.py` (2 timetable test methods).
The test suite provisions test fixtures across models and views, exercising model constraints, REST API CRUD, permissions, tenant boundaries, and substitutions.

Existing coverage across the 7 test classes:
1. `TimetableModelTest` (4 test methods): Period string formatting and ordering; Room uniqueness and capacity; TimetableEntry weekly slot creation and triple conflict unique constraint enforcement; TimetableSubstitution creation and `unique_together` constraint on entry + date.
2. `TimetableAPITest` (6 test methods): Period listing and creation; Room listing and creation; TimetableEntry creation with conflict detection (section conflict, instructor conflict, room conflict); TimetableEntry update and conflict re-validation; Period/Room invalid payload rejection.
3. `TimetableAuthorizationTest` (4 test methods): Instructor access to own teaching timetable; Student access to currently enrolled section timetable; Denial of students/parents attempting to view instructor timetable (403 Forbidden); Denial of unauthorized section timetable queries.
4. `TimetableTenantIsolationTest` (3 test methods): Period tenant isolation; TimetableEntry cross-tenant foreign key rejection (attempting to use section or instructor ID from another tenant); Substitution cross-tenant boundary isolation.
5. `TimetablePermissionTest` (5 test methods): Granular permission gates verifying `view_timetable`, `manage_periods`, `manage_rooms`, `manage_timetable`, and `manage_substitutions`.
6. `TimetableSubstitutionTest` (3 test methods): Substitution creation and regular schedule conflict validation; Substitution deletion restoring weekly template; Expired / past substitution retrieval.
7. `TimetableAuditTest` (2 test methods): Audit logging on timetable entry create/update/delete; Audit logging on substitution create/delete.
8. `TimetableSectionAndInstructorViewTest` (1 test method in `tests.py`): Querying section and instructor endpoints with and without academic year filter.
- In `backend/core/tests_query_counts.py`: `test_section_timetable` (asserts exactly 4 SQL queries) and `test_instructor_timetable` (asserts exactly 4 SQL queries).

Coverage gaps identified:
1. **Inactive role assignment in permissions (`TT-001` / `DB-001`):** Tests exercise valid role holders and unauthorized callers, but do not test a user whose `UserRole.is_active` flag is `False`. Add regression test asserting that deactivated role holders receive 403 Forbidden across all Timetable endpoints.
2. **Owner inactive role check in services (`TT-001`):** `services.is_owner(request)` queries `UserRole.objects.filter(role__slug="owner")` without checking `is_active=True`. Add test asserting that a deactivated owner role does not bypass section access control.
3. **Public schema defense-in-depth test (`TT-002`):** No test exercises timetable views when `connection.schema_name == "public"`. Add test asserting that dispatch on public schema returns 404 or 403.
4. **Chronological period overlap tests (`TT-003`):** No test verifies whether overlapping period start and end times (e.g. Period 1 ending after Period 2 starts) are rejected.
5. **Room capacity vs enrollment mismatch tests (`TT-004`):** No test checks behavior when scheduling an entry whose section enrollment exceeds room capacity.
6. **Concurrent substitution conflict test (`TT-005`):** `validate_substitution` checks against recurring schedule, but does not check against other substitutions on the same date and period. Add test asserting that substituting teacher A into section 1 and section 2 during the same date and period is rejected.

# Transport test source coverage (all read; not run)

Both test modules for Transport were read: `backend/transport/tests.py` (685 lines, 59 test methods across 7 test classes) and `backend/transport/tests_review_fixes.py` (105 lines, 7 test methods across 3 test classes), totaling **66 test methods across 10 test classes**. The test harness (`TransportFixture` inheriting from `TransactionTestCase`) provisions test data in real schema contexts, asserting CRUD operations, capacity constraints, atomic moves, monthly billing idempotency, and multi-tenant isolation.

Existing coverage across the 10 test classes:
1. `CrudTests` (8 test methods): Uppercase unique vehicle registration numbers; Minimum vehicle capacity of 1; Driver optional staff linkage and roles; Route driver and helper role enforcement; Stop sequence/name uniqueness and non-negative fees; Stop route immutability; Protected deletion 409 rejection for in-use records; Audit logging.
2. `PermissionTests` (5 test methods): The 4 transport permissions catalog check; Unauthenticated/unauthorized rejection; Read-only viewer access enforcement; Granular action permission isolation (`view_transport`, `manage_transport`, `assign_transport`, `bill_transport`); Cross-tenant isolation asserting school A data is never visible to school B.
3. `SeatTests` (16 test methods): Student seat assignment; Atomic move ending old seat the day prior with zero gap/overlap; Moving must start after current seat; Re-assigning identical seat rejected; Full bus capacity rejection; Moving between stops on a full bus allowed; Ended seat freeing capacity; Refused edge cases; Ending a seat; Immutability of seats through API; Single open seat database constraint; End date after start date database check; Bus downsizing rejected when seats exceeded; Active route with students cannot be switched off or lose bus; Route roster ordering; Multi-threaded concurrency race test using `threading.Barrier` proving two concurrent requests for the last seat cannot both succeed.
4. `BillingTests` (13 test methods): Monthly billing run fee creation; Idempotent repeat run never billing twice; Late-added students billed by subsequent runs; Date coverage filtering; Moving students billed for destination stop; Inactive students, free stops, and unenrolled students handling; Future month billing rejection; Invalid input rejection; Custom due date handling; Switched-off fee head rejection; Bill list month filtering and audit logging; Database unique constraint on student and month; Multi-threaded concurrency race test using `threading.Barrier` proving two simultaneous billing runs bill each student exactly once.
5. `ExpiringDocumentsTests` (2 test methods): Document expiration window filtering and sorting soonest first; Parameter validation on days query parameter (0–365).
6. `StopsAreOptionalTests` (10 test methods): Route without stops taking seats directly and billing route fee; Route without stops rejecting foreign stop; Route with stops requiring stop; Foreign stop rejection; Stop fee inheritance; Stop fee override; Zero-fee route billing zero; Effective fee display; Non-negative fee check; Start and end point persistence.
7. `SeatModeTests` (5 test methods): Default mode ("both"); Invalid mode rejection; Mode change recorded as a historical move; Identical seat rejection; Seat list filtering by route and mode.
8. `CapacityByDateTests` (4 test methods in `tests_review_fixes.py`): Seat ending later still counting until end; Seat starting later blocking open seat that would overlap; Ended seat freeing capacity; Peak occupancy calculation from today.
9. `RebillAfterCancelTests` (2 test methods in `tests_review_fixes.py`): Cancelled transport fee in `fees` module can be re-billed; Active fee is never re-billed.
10. `SchoolDayTests` (1 test method in `tests_review_fixes.py`): 1st of month billing handling school day timezones before UTC midnight.

Coverage gaps identified:
1. **Inactive role assignment in permissions (`TR-001` / `DB-001`):** Tests exercise authorized and unauthorized roles, but omit testing a user whose `UserRole.is_active` flag is `False`. Add regression test asserting that deactivated role holders receive 403 Forbidden across all Transport endpoints.
2. **Withdrawn student capacity leak test (`TR-003`):** No test verifies what happens to `seats_taken()` when an active student holding an open seat is withdrawn or transferred (`student.status = "withdrawn"`). Add test asserting that `seats_taken` decrements capacity when student status changes to inactive.
3. **Inactive vehicle and driver route assignment tests (`TR-004`):** No test checks whether an administrator can assign an inactive driver (`driver.is_active = False`) or driver with an expired license to an active route. Add test asserting that inactive drivers/vehicles or expired credentials are rejected during route assignment.
4. **Driver license expiration boundary test:** Existing tests in `ExpiringDocumentsTests` test valid date windows, but no test verifies operational alert delivery or notification generation.
5. **Route sequence gap / re-ordering tests:** No test exercises re-ordering stops or inserting a stop between existing sequences when sequences are dense (e.g. inserting sequence 2 between 1 and 2).



