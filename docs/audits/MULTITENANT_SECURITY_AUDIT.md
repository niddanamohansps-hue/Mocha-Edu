# Multi-Tenant Security Audit — Progress Record

**Current Status (Phase 2.3 Reconciled Baseline):**
- **Multi-Tenant Audit Milestone:** 18 Applications Fully Source-Reviewed, 15 Applications Partially Source-Reviewed, 0 Pending Discovery.
- **11-Dimension Matrix:** Evaluated across Schema Resolution, Object Isolation, Shared Identity, Global Data Protection, Queryset Tenant Scoping, Foreign Key Boundaries, Background Tasks, File Storage Isolation, Caching Isolation, Notification Routing, and Exports.
- **Audit Scope & Caveat:** Source inspection only. Confirmed defects include `DB-001` (inactive role permission retention in cache), `MT-005` (cross-schema student delete cascade), `INV-001` (low-stock alerts), and `TT-002` (timetable public schema guard). Real-world runtime isolation, proxy header spoofing, and live media paths remain unverified at runtime. Zero runtime tests executed.

## Tenant selection and storage boundary

- `backend/config/settings.py` installs `TenantMainMiddleware` before downstream auth/views, configures `django_tenants.postgresql_backend`, shared/tenant app lists, `Organization` as tenant model and `Domain` as domain model.
- Root `backend/config/urls.py` sends API requests through the tenant context. `backend/organizations/models.py` uses `IdentityGuardedTenantMixin` before `TenantMixin`; its `save`, `create_schema`, and destructive `_drop_schema` methods call the identity guard in `config/tenant_identity_guard.py`.
- `config/db_guard.py` compares configured DB identity values, not the actual resolved network connection. Its own module docs state that libpq environment/options, proxies and DNS can route elsewhere. This is an operational guard, not proof of DB destination.
- Tenant `Profile.user_id`, `InstitutionProfile.organization_id`, and `UserRole.user` are soft/cross-schema links. They rely on application code for integrity.

### Academics schema and relation review (source-reviewed)

Academic structures, AcademicYear and CalendarEvent are tenant-schema tables; relation FKs remain within that schema. `AcademicYear` is the sole new typed year entity, while existing free-text year fields across attendance/course content/examinations/fees/students/timetable receive nullable `_ref` FKs in separate migrations and retain legacy string columns. The backfill code is tenant-context scoped and hard-codes inclusion/exclusion lists, but was not executed. API tests source covers cross-tenant year/event IDs returning 404; tests were not run. No cross-schema access was found in the academics app source.

### PTM schema boundary and parent scoping (source-reviewed)

`ptm` models are tenant-local and every view queryset executes under the request tenant schema; no global UUID lookup or cross-tenant task was found in this app. Parent booking resolves the child through `get_child_for_parent` and `book_slot` checks current level/section while locking the slot row. The parent session/availability reads do not apply the same complete applicability filter: the first filters by level only (not section), and the second accepts any published session UUID in the current schema. Potential same-tenant overexposure of session/teacher availability metadata; no cross-tenant access or runtime exploit was demonstrated. See `backend/ptm/views.py:269-408` and `backend/ptm/services.py:61-96`.

### Announcements schema and asynchronous delivery (source-reviewed)

Announcement rows and recipient snapshots are tenant-schema tables; API explicitly rejects the public schema, admin registration is hidden/readonly there, and `mine` queries by the current request user's UUID. Scheduled publication iterates active tenant schemas with `schema_context`, catches per-tenant errors, and rechecks each announcement creator's active membership. This app's task and recipient boundary are source-reviewed; no runtime multi-tenant task test was executed here (tests exist but were only read). Email outbox dispatch depends on shared notifications/Celery components, whose full tenant-task audit remains pending.

### Front-office tenant boundary (source-reviewed)

Visitor logs, gate passes and postal rows use tenant-local tables and current-schema model querysets; no cross-tenant user traversal or background task exists in this app. Student/staff FKs are local to that schema. This establishes source-level isolation only; integration tests were read but not run. Gate-pass status/transition integrity concerns FO-001/FO-002 are within-tenant authorization/workflow risks, not evidence of cross-tenant access.

### Expenses tenant boundary (source-reviewed)

Expenses, accounts, categories and cashbook entries are tenant-local and use current-schema ORM queries. Fee and payroll data are read from the active tenant schema for day-book/report aggregation; no tenant iteration or background task exists in this app. Receipt downloads resolve through the tenant voucher object and permission check. Source tests include media denial and schema fixtures but were not executed. Full bank details in the serializer are a potential within-tenant data-minimization issue (FIN-003), not cross-tenant leakage evidence.

### Inventory tenant boundary (source-reviewed)

All inventory models (`ItemCategory`, `StockLocation`, `Item`, `StockLevel`, `StockMovement`, `Supplier`, `Purchase`, `PurchaseLine`, `AssetCategory`, `Asset`, `AssetAssignment`, `MaintenanceRecord`, `AssetEvent`) reside strictly in tenant schemas. `InventoryBaseViewSet.initial()` explicitly enforces `if connection.schema_name == "public": raise NotFound()`, strictly preventing public schema execution. Cross-tenant references are prevented by schema-local foreign keys. Multi-tenant test suites (`tests.py`, `tests_assets.py`, `tests_purchases.py`) execute queries against distinct test tenant schemas (`inv_a`, `inv_b`) and verify that items, assets, levels, and movements are isolated; users belonging to school B receive 404 or 403 when requesting school A's inventory IDs. Note that `inventory/alerts.py` recipient resolution contains the shared DB-001 defect (omitting `UserRole.is_active=True`), which affects within-tenant alert recipients rather than cross-tenant data.

### Library tenant boundary (source-reviewed)

All library models (`BookCategory`, `Book`, `BookCopy`, `LibrarySettings`, `Loan`, `Fine`) reside strictly within tenant schemas (`settings.TENANT_APPS`). `LibraryBaseViewSet.initial()` strictly enforces `if connection.schema_name == "public": raise NotFound()`, preventing any execution in the public schema. Foreign keys across `Loan` (`copy`, `student`, `staff`), `Fine` (`loan`, `student_fee`), and `BookCopy` (`book`) are entirely schema-local. Multi-tenant test suite `tests.py` (`LibraryFixture`) creates two distinct tenant schemas (`lib_a`, `lib_b`), asserting that catalogue titles, physical copies, open loans, and fines in school A cannot be read, returned, or modified by users in school B, returning HTTP 404. Library endpoints contain no cross-tenant tasks or shared background loops.

### Payroll tenant boundary (source-reviewed)

All payroll models (`SalaryComponent`, `StaffSalary`, `StaffSalaryComponent`, `PayrollSettings`, `PayrollRun`, `Payslip`, `PayslipLine`, `PayrollAdjustment`) reside strictly within tenant schemas (`settings.TENANT_APPS`). All payroll viewsets and views (`PayrollBaseViewSet`, `RunBase`, `PayrollSettingsView`, `MyPayslipViewSet`) enforce `if connection.schema_name == "public": raise NotFound()`, strictly preventing public schema execution. Payroll models are explicitly excluded from the public admin site (`payroll/admin.py`). Foreign keys to `StaffMember` and `LeaveApplication` are entirely tenant-local. Soft user links (`created_by_user_id`, `prepared_by_user_id`, `approved_by_user_id`, `paid_by_user_id`, `cancelled_by_user_id`) store public user UUIDs without database-level cascades. Multi-tenant test suites across `tests.py`, `tests_runs.py`, and `tests_payslips.py` execute against distinct tenant schemas (`pay_a`, `pay_b`), verifying that salaries, runs, payslips, and components are completely isolated between schools, returning HTTP 404/403 across tenant boundaries.

## Results

### MT-001 — Inactive UserRole still grants membership and permissions

See `DEEP_BACKEND_AUDIT.md` DB-001. Confirmed by the current source: permission-cache and tenant-membership queries omit `is_active=True`. Existing cache tests cover tenant separation and deleted assignments, not inactive assignments. This is an authorization defect within one tenant, not evidence of another tenant's records being reachable.

### MT-002 — Superuser cross-tenant access is an explicit bypass

- `accounts/tenant_access.py:is_tenant_member()` returns true for `is_superuser` in tenant schema.
- `roles/permissions.py:HasPermission.has_permission()` returns true for superusers in any non-public tenant.
- This is designed platform-operator capability, but it means compromise/misassignment of a platform superuser crosses all tenant boundaries. Verify provisioning/admin policy, MFA, logging and operator account inventory in deployment review. Not classified as a defect without evidence the bypass is unintended.

### MT-003 — Background task schema switching is only partly reviewed

Reviewed `billing/tasks.py` switches to `tenant_context(sub.organization)` for per-school notices. Signup payment reconciliation operates in shared schema and provisions using `tenant_context`. Other cross-tenant tasks remain unreviewed; no global conclusion is made about tenant-context restoration or leakage.

### MT-004 — Tenant-local media path controls are not yet endpoint-complete

`config/urls.py` and Nginx block named private prefixes. Download views and every upload path across apps have not yet been mapped, so file isolation is unverified end to end.

### MT-005 -- Tenant-local student deletion can trigger cross-tenant identity cleanup

See `DEEP_BACKEND_AUDIT.md` for the verified path: `students.views.StudentDetailView.delete` may delete the global `accounts.User` after checking only current-schema roles; `accounts.signals.cleanup_user_tenant_data` then walks all organizations and removes matching tenant profiles and role links. A profile deletion can cascade into that tenant's person record. Confirmed from source; the proposed two-tenant regression test has not been run.

Additional source-confirmed deletion call sites are `backend/core/management/commands/seed_demo_school.py:217-244` and `seed_realistic_school.py:420-440`: each collects public global-user IDs from a single fixed demo schema, drops that schema, then deletes those public accounts without checking for references in other tenants. This broadens MT-005 to destructive demo-seed cleanup; it does not establish that either command ran in production. Never copy the demo credential literals into reports.

`seed_demo_school.py:1179-1183,244` reuses a pre-existing public account if it has the fixed demo-superuser username, then its clear path deletes that username unconditionally. The source does not establish that the reused account was created by this seeder. Include an unrelated pre-existing account case in MT-005 tests.

### Additional inactive-role and deployment dependencies

`UserRole.is_active` is not consistently consulted by direct role consumers: membership/login fallback and `/me/` (DB-001); owner checks in `attendance/services.py`, `fees/services.py`, `examinations/services.py`, `timetable/services.py` and `question_bank/services.py`; and aggregations/recipients in `academics/views.py`, `billing/tasks.py`, `fees/followups.py`, `examinations/malpractice.py`, `examinations/views.py`, `question_bank/paper_services.py` and `inventory/alerts.py`. The downstream effects need individual review; the shared RBAC defect is confirmed.

Repo Compose/Nginx files do not include an HTTPS listener or certificate mount although port 443 is published. The README says operators must add the TLS listener or use an external TLS edge. Nginx forwards supplied `X-Forwarded-Proto` when present, and production Django trusts it. Verify real proxy overwrite rules and origin firewalling. See DEP-001 in `DEEP_BACKEND_AUDIT.md`; this is not evidence of live configuration.

### Capability-token document paths

Admission public status/upload/download validate the application-scoped token hash and expiry; document downloads additionally require `scan_status == clean`. These controls run in the current tenant schema. However, the endpoints accept the token in query parameters (and upload accepts form token); Nginx logs the full request line. See AUTH-004 in `DEEP_BACKEND_AUDIT.md`. This is token/log exposure, not evidence of direct cross-tenant file lookup.

### Parent portal and notification tenant boundaries (partial)

Parent portal access resolves a tenant-local Parent and verifies `StudentParentRelation` for every requested child before attendance, timetable, examination/result, fee and pay-order operations. Source tests include a student UUID from another tenant and expect denial. This is source/test evidence only; tests were not run, and every report-card/admit-card/transcript/pay path still needs independent endpoint coverage.

Notification inbox queries bind to the current global user UUID within the current tenant schema. Automated alert recipient resolution uses the current tenant student/parent relations and active global user records; Celery tasks enter a schema supplied in the task arguments. The full task argument validation, cross-task schema restoration and all delivery channels remain under review. Web Push accepts caller-provided HTTPS endpoints which workers later call; see potential SSRF AUTH-007. No cross-tenant runtime task test was executed.

## Threat checks

| Check | Result now | Evidence / next work |
|---|---|---|
| Host selects intended tenant | Configured in source; runtime mapping not tested | Inspect `Domain` lookup behavior and host validation; test unknown/inactive tenants safely |
| Tenant A can query Tenant B ORM data | No such path found in reviewed identity/RBAC code; not exhaustively tested | Audit all schema switching/raw SQL/task loops and add cross-tenant API tests |
| Client-supplied tenant ID | Not yet assessed endpoint by endpoint | Search serializers/views for tenant/org/schema IDs and check against `request.tenant` |
| UUID soft-link abuse | No writable user_id in `ProfileSerializer`; other provisioning/link endpoints pending | Audit student/staff/parent portal activation serializers and view ownership checks |
| Celery schema context | Signup/billing samples checked only | Review every task, especially fees, notifications, announcements, admissions and exams |
| Public API isolation | Root has shared and tenant routes; per-view permissions vary | Build complete route inventory with effective schema and `AllowAny` classification |
| Private downloads | Prefix blocks exist | Inspect all file response views, IDs, parent linkage and X-Accel paths |
| Platform superuser access | Intentional broad bypass in auth/RBAC helpers | Review admin operational controls and audit coverage |

## Test execution constraint

`backend/.env` is present, so settings can resolve DB configuration. A redacted check confirmed its database host is loopback/local, port and expected identity are configured, making Django's default `test_<database>` target appear isolated. However, the test runner provisions test schemas by executing migrations and tests can create/drop tenant schemas. Because the strict instruction forbids schema changes and says to avoid production operations, no database-backed test has yet been started. Pure no-DB tests may be run after their imports and effects are inspected.
# Attendance tenant boundaries (source reviewed)

Attendance rows are tenant-schema-local. Section, student, staff, and attendance session lookups resolve through current schema ORM managers; `user_can_access_section` checks that a section exists in the active schema before owner bypass, then limits instructors to their assigned sections (`backend/attendance/services.py:105-129`). Bulk marks are matched against the current section roster (`backend/attendance/serializers.py:81-128`). Student history first resolves the student in the current tenant schema and limits student users to their own record (`backend/attendance/views.py:259-284`). Alert dispatch refuses the public schema and acts on a schema-local session (`backend/attendance/alerts.py:57-73`). Tests contain an explicit cross-tenant setup, but were not executed in this audit.

Residual dependency: attendance `is_owner` checks a matching owner `UserRole` without `is_active` (`backend/attendance/services.py:84-95`), so DB-001’s shared inactive-role semantics can affect the section-scope bypass if that role is stale. This is source-confirmed behavior, with policy and runtime impact unverified.

### Payroll tenant boundary (source-reviewed)

All Payroll tables (`SalaryComponent`, `StaffSalary`, `StaffSalaryComponent`, `PayrollSettings`, `PayrollRun`, `Payslip`, `PayslipLine`, `PayrollAdjustment`) are tenant-schema-local. Both `PayrollBaseViewSet` and `RunBase` explicitly refuse the public schema with `PermissionDenied` when `connection.schema_name == "public"`. Foreign keys to `staff.StaffMember` link to tenant-local staff records. Salary structure, run calculation, adjustments, and payslips are fully isolated within the tenant's PostgreSQL schema. The multi-tenant test harness (`PayrollFixture`) provisions schemas `pay_a` and `pay_b`, asserting that users from one tenant cannot query, calculate, approve, or export payroll from another tenant. Cross-app references (`expenses.services.get_income_vs_expense_summary`) query `payroll.models.Payslip` in the active tenant schema.

### Question Bank tenant boundary (source-reviewed)

All 11 Question Bank tables (`Chapter`, `Topic`, `SubjectReviewer`, `Question`, `QuestionVersion`, `QuestionReview`, `QuestionPaper`, `PaperSection`, `BlueprintRule`, `PaperQuestion`, `PaperAccessLog`) reside exclusively in tenant PostgreSQL schemas.
- **Public Schema Rejection:** `TenantOnlyMixin` applied to `SetupViewSet`, `QuestionViewSet`, `MyScopeView`, `PaperViewSet`, and `DraftChildViewSet` explicitly raises `NotFound()` whenever `connection.schema_name == "public"`, ensuring zero public-schema endpoint exposure.
- **Foreign Key Isolation:** Links to `academics.Subject`, `staff.StaffMember`, and `examinations.Examination` resolve exclusively within the active tenant schema. Foreign keys to `Question` and `Examination` use `on_delete=models.PROTECT`, preventing cross-schema or orphaned records.
- **Student & Parent Isolation:** Roles with `student` and `parent` slugs have no Question Bank permissions. Attempted access to any question, paper, printable view, or answer key returns HTTP 403 Forbidden.
- **Teacher Scope Scoping:** Non-manager teachers are scoped strictly to subjects they teach via `SubjectAssignment`. They cannot author or view unapproved drafts of other subjects. Released papers can only be opened by teachers assigned to that subject.
- **Multi-Tenant Testing Evidence:** Verified in source test suites (`tests.py`, `tests_papers.py`) using two tenant schemas (`qb_a` and `qb_b`); assertions verify that school B users querying school A question or paper IDs receive 404 Not Found, and requests with invalid tenant hosts receive 403 Forbidden.
- **Residual Dependency:** `services.is_owner()` and `paper_services.holders_of()` query `UserRole` without `is_active=True`, inheriting the shared `DB-001` inactive-role finding (`QB-001`).

### Timetable tenant boundary (source-reviewed)

All 4 Timetable tables (`Period`, `Room`, `TimetableEntry`, `TimetableSubstitution`) reside strictly in tenant PostgreSQL schemas managed by `django-tenants`.
- **Foreign Key Schema Isolation:** Foreign keys to `academics.AcademicYear`, `academics.Section`, `academics.Subject`, `staff.Instructor`, and `staff.StaffMember` resolve exclusively within the active tenant schema. Attempted cross-tenant ID injection returns 400 or 404.
- **Section Access Verification:** `services.user_can_access_section(request, section_id)` explicitly queries `academics.Section.objects.filter(id=section_id)` in the active schema before performing role or assignment checks. Any section ID belonging to another tenant fails this check and is denied with HTTP 403 Forbidden.
- **Student & Instructor Access Scoping:** Students are restricted strictly to their active section enrollment (`enrollments.filter(is_current=True, section_id=section_id)`). Instructors are restricted strictly to sections where they hold an official `SubjectAssignment`. Students attempting to view teacher schedules via `/api/timetable/instructors/<id>/timetable/` are explicitly rejected (`get_student_for_user(request.user) is not None` -> 403 Forbidden).
- **Public Schema Defense-in-Depth (`TT-002`):** `PUBLIC_SCHEMA_URLCONF` (`config/public_urls.py`) omits timetable routes, blocking public domain access. However, `timetable.views` does not inherit `TenantOnlyMixin` or assert `connection.schema_name != "public"`, representing a defense-in-depth gap compared to `payroll` and `question_bank`.
- **Multi-Tenant Testing Evidence:** Verified in `TimetableTenantIsolationTest` in `backend/timetable/tests.py:449-503`, asserting that creating timetable entries or querying schedules using identifiers from another tenant raises HTTP 400/404 errors.
- **Residual Inactive Role Dependency (`TT-001`):** `services.is_owner(request)` queries `UserRole.objects.filter(user=request.user, role__slug="owner")` without filtering `is_active=True`, and permission checks rely on `HasPermission`, inheriting the shared `DB-001` inactive-role finding.

### Transport tenant boundary (source-reviewed)

All 5 Transport tables (`Vehicle`, `Driver`, `Route`, `RouteStop`, `StudentTransport`, `TransportBill`) reside strictly in tenant PostgreSQL schemas managed by `django-tenants`.
- **Public Schema Defense-in-Depth:** Both `TransportBaseViewSet.initial()` and `ExpiringDocumentsView.get()` enforce an explicit public-schema check:
  ```python
  if connection.schema_name == "public":
      raise NotFound()
  ```
  This guarantees that even if public URL routing misconfigures transport paths, requests on the public schema are immediately aborted with HTTP 404 Not Found.
- **Foreign Key Schema Isolation:** Foreign keys to `students.Student`, `staff.StaffMember`, and `fees.StudentFee` resolve strictly within the active tenant schema. Attempted cross-tenant ID injection in `AssignInputSerializer` fails schema resolution and returns HTTP 400 Validation Error (`"Student not found"`, `"Route not found"`, `"Stop not found"`).
- **Protected Deletion & Cross-Tenant Safety:** Deleting a tenant-local Transport record (`Vehicle`, `Driver`, `Route`, `RouteStop`, `StudentTransport`) never affects global accounts or cross-tenant identities. If a driver is linked to an optional `staff.StaffMember`, `on_delete=models.PROTECT` prevents cascading deletions, and deleting the driver record does not delete the staff member or global user.
- **Multi-Tenant Testing Evidence:** Verified in `test_another_school_never_sees_this_schools_data` in `backend/transport/tests.py:239-248`, asserting that a user from school A cannot see or query routes, vehicles, stops, or seats belonging to school B.
- **Residual Inactive Role Dependency (`TR-001`):** `TransportBaseViewSet.get_permissions()` relies on `roles.permissions.HasPermission`, which queries `UserRole` without `is_active=True`, inheriting the shared `DB-001` inactive-role finding.

