# Business Logic Audit — Progress Record

**Current Status (Phase 2.3 Reconciled Baseline):**
- **Domain Audit Milestone:** 18 Applications/Domains Fully Source-Reviewed, 15 Applications/Domains Partially Source-Reviewed, 0 Pending Discovery.
- **Workflow Scope:** Core workflows across Academic structure, Front Office, Expenses, Hostel, Announcements, PTM, Inventory, Library, Payroll, Question Bank, Timetable, and Transport are fully source-inspected; remaining domains partially inspected.
- **Execution Boundary:** Strict Read-Only Audit. Zero application source modifications, zero runtime tests executed.

## Reviewed workflows

### Academic structure, school calendar and year management (source-complete; tests not run)

Programs contain levels; levels contain sections and subjects; a SubjectAssignment links one subject to one section and optional instructor, with uniqueness per section/subject. No serializer cross-check currently enforces that the subject's level matches the section's level. AcademicYear rows are tenant-local, uniquely named, have consecutive `YYYY-YY` names and start-before-end validation; the serializer rejects overlaps and database constraints permit at most one current year. `set-current` atomically clears the old current row, sets the target and relies on the partial unique constraint, mapping races to 409. Overlap validation itself is a non-locking query and may race (ACAD-001 potential). Calendar events validate date/time bounds, promote holiday/closure types to `is_holiday`, and support tenant-scoped list/filter, upcoming/holidays and publish/cancel. Non-manager list access filters status and audience by role slugs; active role semantics depend on shared DB-001. The academic-year backfill command defaults dry-run and only writes on explicit `--apply`; it applies fixed approved tenant mappings in per-tenant transactions and logs created rows. No command or test was run.

### Front-office visitor, gate pass and postal records (source-complete; tests not run)

`VisitorLog` and `StudentGatePass` create numbered tenant-local records; `PostalRecord` tracks inward/outward mail. ViewSets scope reads through tenant schemas and apply `view_front_office` for reads; mutations use `manage_visitors`, `issue_gate_pass`, or `manage_postal_records`. Gate `confirm_exit` and `cancel` implement status checks; however status remains writable through the standard serializer mutation routes (FO-001), and the two transition actions are not row-locked (FO-002 potential race). Visitor checkout is also a direct status write and is not row-locked. The overview service returns counts for the current date/month. Source tests cover basic issuance, checkout, exit, filtering, overview and visitor-create permission; they do not cover arbitrary state payloads or races. No tests were run. See remediation blueprint.

### Expense voucher and cashbook reporting (source-complete; tests not run)

Categories, payment accounts, expense vouchers and cashbook rows are tenant-local. Voucher/entry numbering uses a PostgreSQL advisory transaction lock scoped by schema and yearly prefix. Day-book computes opening/closing balances from opening account values, completed/reversed fee payments, income/transfers, and approved expenses; summary adds payroll and received inventory purchases. CSV export and receipt download require `view_expenses`; protected media URL blocks direct receipt paths. Record-level access is separated among view, record and approve/settings permissions, but writable `Expense.status` bypasses the approve lifecycle permission (FIN-002). Bank account number/IFSC are returned to `view_expenses` users (FIN-003 potential policy risk). Tests cover report math, reversal, account routing, numbering concurrency and private receipt access; read only, not run.

### Hostel allocation and billing (source-complete; tests not run)

`Hostel` links to a warden and optional fee structure; rooms enforce unique numbers per hostel and capacity >=1; a conditional unique constraint allows one current allocation per student. Allocation requires active student/hostel/room, checks gender when profile gender is known, locks the room and enforces capacity, and closes a prior stay atomically when moving. Vacating locks the allocation and validates its date. Staff with `view_hostel`/`manage_hostel` can view student stay history; a parent can view only a linked child. Fee preview/charge requires both hostel and fee-structure management permissions and charges current active boarders enrolled in the fee structure's year. Tests source covers fee idempotency and parent isolation; no tests were run. Hostel list currently makes per-hostel room and occupancy count queries (N+1 risk).

### Announcements lifecycle and delivery (source-complete; tests not run)

Managers create a draft through `AnnouncementViewSet`; model `full_clean()` enforces audience target and schedule shape. Schedule/publish/cancel/archive operations route through row-locked services. Publish resolves active students/parents/staff in the tenant schema, maps soft `Profile.user_id` links to active shared accounts, de-duplicates account IDs, stores an immutable recipient snapshot, writes in-app notifications and optional email outbox entries in one transaction. Email dispatch is deferred until commit; failed dispatch leaves a pending outbox record. The periodic task iterates active tenant schemas, processes bounded due batches, and rechecks the creator's active account and active role plus broadcast permission before publishing; failures are isolated per tenant. Admin list/detail requires `view_announcements`; mutations require `manage_announcements`; audience `all` additionally requires `broadcast_announcements`. Recipient listing is manager-only; recipient-facing `mine` endpoints return minimal fields and are scoped to the authenticated user. Source tests cover tenant separation, audience resolution, duplicate-account de-duplication, write rollback, scheduled task retries, role revocation, recipient access and concurrent lifecycle transitions; they were read, not run. Files: `backend/announcements/{models,serializers,services,tasks,views,urls,tests,admin}.py`.

### Parent-teacher meeting workflow (source-complete; tests not run)

`PTMSessionViewSet` creates/manages sessions and generates per-teacher `PTMSlot` rows; `publish` auto-generates slots when none exist. Parent discovery requires `view_child_ptm`, resolves the authenticated parent and linked children, and lists published sessions. `ParentBookSlotView` verifies child linkage before `book_slot`; the service locks the slot, requires a published future session, checks current level/section, rejects duplicate teacher/time bookings, then stores parent/student/notes atomically. Parent cancellation uses another row lock and requires `booked_by_parent` ownership. Teachers resolve through the user's tenant profile and may block/unblock only their own slots or record feedback; managers with `manage_ptm` may manage any. `TeacherScheduleView` scopes to the resolved staff record. Serializers return student/parent identifiers and notes/feedback to PTM viewers, so `view_ptm` role grants should be least-privilege reviewed. Source tests cover slot generation idempotency, booking collision, parent cancellation, teacher/manager actions and permission denial; no test was executed. Parent read filters are less strict than booking checks (potential PTM-001; see remediation blueprint).

### Identity and roles

- Global `accounts.User`; tenant `Profile.user_id` and `UserRole.user` link via UUID/DB-constraint-disabled relation.
- Login serializer resolves local profile username, then backend authenticates global user/password and tenant association. Cookie JWT membership is separately checked on requests.
- Role permission cache keys by tenant schema, version, user. Save/delete/M2M role signals bump version. Cache exceptions fall back to DB (fail closed relative to permission grants, though inactive assignment is included in DB result).
- Owner role is an unconditional permission bypass; role seeding is transactional and only grants defaults at first role creation.
- Confirmed logic issue DB-001: inactive role assignments still contribute.

### Signup to school provisioning

- `POST /api/payments/init/`: validate provider secret/config and amount, validate registration, create pending reservation and encrypted signup password, return signed eSewa parameters.
- `GET /api/payments/verify/`: verify signed callback before lookup; match UUID, configured product code and stored amount; require COMPLETE; locked transition marks paid; claim status prevents concurrent duplicate provisioning; provisioning creates organization/domain/user/owner role and clears stored password after success.
- Periodic `reconcile_signup_payments` checks pending/expired payments with provider, queues provisioning retries and operator alerts. Provider query helper has not yet been reviewed, so the reconciliation's independent identity/status validation remains pending.
- Billing setup runs after tenant creation; billing failure is logged and does not roll back school creation.

### Subscription billing (partial)

- Plan signup resolves public plan/cycle, validates registration, uses trial or platform Razorpay checkout, then confirms signature and performs a server-side Razorpay payment lookup (captured, INR, exact amount) before provisioning.
- `mark_invoice_paid` locks invoice/subscription, checks amount and duplicate payment ID, numbers the invoice under locked annual counter, and advances access period.
- Autopay webhook verifies body HMAC before handling event; charged amounts/status/currency are checked against subscription. Payment ID is unique on invoice.
- `SubscriptionWriteGuard` blocks tenant API write methods outside auth/billing/health paths when subscription cannot write.
- Race review remains: `refresh_status()` mutates status without a visible row lock while invoice payment updates status/period under lock. Analyze exact interleavings/tests before deciding severity.
- Pay-now multiple pending invoice/order behavior and void/failed invoice transitions need review.

### Students and admissions (selected paths only)

- Student list uses tenant-local student rows, related profile loading and a batched level lookup. The student detail delete path checks for remaining role assignments in the current tenant, then may delete the shared global user; that triggers all-tenant cleanup (`MT-005`).
- Student/staff/family activation stores an initial password hash and a decryptable display copy; credential distribution endpoints return it to actors with ordinary directory-view permissions (`AUTH-002`). The password-change requirement is read by the UI but is not an API authorization gate (`AUTH-003`).
- Inspected public admissions capability-token paths use random tokens, hash at rest, check expiry and compare in constant time. Upload locks the application; scanning is queued after commit and uses tenant context. The overall admissions state machine remains pending review.

Verified admission journey slice: public application create serializer saves the application and issues the raw token once; model stores only `access_token_hash` and expiry. The tenant frontend presents the token once and creates a status URL fragment. Applicant status checks number + capability token; public upload locks the application, validates allowed extension/size/magic bytes, creates a pending/quarantined `AdmissionDocument`, and schedules a scanner with `transaction.on_commit`. The task enters the supplied schema, locks the document, is idempotent for clean/infected states, and fails closed on missing/error/infected files. Staff review/download uses permission or capability token, and download requires `scan_status == clean`. Enroll requires an approved/offer-accepted application, locks it, checks section belongs to level and checks student capacity before atomically creating Student/Profile/placement/guardian relations. This is a verified slice, not the full admissions lifecycle.

### Fees and payment settlement (selected paths)

- Manual recording validates allocation sum, positive amounts, same-student ownership, active fee status and current outstanding balance while locking fee rows in stable order; Payment and allocations are created atomically (`fees/services.py:392-476`). Reversal locks the original Payment and uses a OneToOne reversal constraint; online-origin payments are barred from local reversal (`:480-530`).
- Online settlement requires provider evidence, locks the order and fees, rechecks expiry, fee status and balances, then invokes atomic recording. Duplicate callbacks return existing state; late/conflicting confirmed payments route to staff reconciliation (`fees/services.py:693-930`).
- Fee read and online-payment flows use student/self/parent relationship checks (`fees/services.py:65-164`; `fees/views.py:141-179,558-630,724-797`). Public reminder pay links use signed bearer tokens with a 14-day max age (`fees/paylinks.py`); token holders can see the student's name and outstanding fee labels/amounts and start checkout. Treat a leaked link as limited financial-data disclosure.
- This is partial: fee gateway credential/configuration, all fee endpoints, provider outage/reconciliation, refunds and tests remain to inspect.
- FIN-001 is a source-level concurrency risk: fee update/cancel does not take the StudentFee lock used by payment allocation, so immutable-after-payment logic can race.

### Recruitment and exam results (selected paths)

- Recruitment ViewSets use view/manage/feedback permissions; hiring additionally requires `add_staff`. Applicant resume is served through a permission-checked view, using X-Accel when configured (`recruitment/views.py:69-79,140-241`). Public openings/apply/status are AllowAny and need privacy/abuse review of CAPTCHA, lookup tokens and response fields.
- Public recruitment application issues a random 24-byte URL-safe access code; only SHA-256 is stored and `/public/status/` constant-time checks it. No expiry or rotation endpoint is present. At interview stage the status response returns `location_or_url`; indefinite token lifetime is a potential privacy risk (AUTH-006), subject to product policy.
- Student exam results permit the student self path or require `view_results` plus `user_can_access_student_result`; report cards use a separate object helper (`examinations/views.py:787-840`, `examinations/services.py:87`). Mark mutation, moderation, report privacy and complete route permissions remain pending.
- Admissions application list/create and detail/read-update views use `view_admissions` at class scope for both safe and unsafe methods, while the app defines `manage_admission_applications` separately. The writable serializer includes academic placement and reviewer fields; this is AUTH-005.

### Parent portal, health and homework (continuation slices)

- Parent portal has no models of its own. Its endpoints resolve the authenticated global account to the tenant Parent soft-link and re-check the current `StudentParentRelation` before retrieving a child’s attendance, timetable, results, exam schedule, report card, transcript, fees or initiating a fee order. Tests source includes another tenant’s Student UUID and unrelated-child denials, but the full portal test file was not completely audited and no tests were run.
- Health stores tenant-local medical profile and incident rows. Health profile read permits `view_health_records`, `manage_health_records`, or a linked parent; writes and incident mutation require `manage_health_records`. Incident log and alerts are tenant-wide for view/manage permissions; alerts accept an optional section, default to all active students, and return medications with allergy/condition data (AUTH-008 policy risk). Read/write audit logs omit health field contents. This app’s implementation and tests were fully read; tests were not run.
- Homework binds assignments to tenant-local section/subject and checks instructor assignments (owner/non-teaching staff are intentionally broad). Student/parent reads and marks resolve self or linked child and require the child’s current section to match. Attachments are size/extension limited, passed through configured malware scanner, downloaded only after staff section or student/parent checks, and blocked from direct `/media/` by the shared media route. Reminder task iterates tenant schemas and uses a cache key based on homework UUID/due date. All homework implementation and test files were read; no tests were run. The shared inactive-role behavior in attendance owner helpers remains applicable (DB-001).
- Notifications uses self-bound inbox query/update, tenant permission-checked settings/log, transactional alert/outbox writes, and schema-context Celery tasks. Push subscriptions accept arbitrary HTTPS endpoints later called by a worker (AUTH-007 potential SSRF). Notification tests/tasks/provider files are only partially read; no app completion claim is made.
- Certificates are partially reviewed: issuance uses tenant-local numbering and row locks, keyed HMAC seals, permission-checked reads/PDFs and random, revocable ID-card tokens. Full renderer/test and file upload/storage review remains pending.

## Feature coverage matrix

| Module | Implementation status |
|---|---|
| User/roles | Reviewed; DB-001 identified; endpoint-specific user-role assignment flows pending |
| Students/staff/admissions | Partial: selected student CRUD, credential, capability-token, upload/download, scan and enrollment paths; endpoint-complete review pending |
| Academics/year/promotions | Academics reviewed; timetable pending; promotion-related student behavior remains within partial student review |
| Attendance/timetable | Attendance backend source reviewed; timetable pending; attendance frontend integration pending |
| Course content/homework | Course-content backend source reviewed; homework reviewed; frontend end-to-end contract review pending |
| Examinations/question papers/marks/results | Partial: route/permission inventory and student result access path; mutation/moderation/services pending |
| Fees/payments/refunds/receipts | Partial: selected payment allocation/settlement/object authorization; provider config, all callbacks, refunds and endpoint review pending |
| Platform subscriptions/billing | Partial; route/view exact audit pending |
| Payroll/recruitment | Payroll reviewed end-to-end; Recruitment partial (routes and selected view authorization) |
| Hostel/Inventory/Library | Hostel reviewed; Inventory reviewed end-to-end; Library reviewed end-to-end; transport pending |
| Certificates/notifications | Partial: certificate issuance/verification slices and notification inbox/outbox/push slices; full tests/tasks/provider/file audit pending |

No finding should be inferred for an unreviewed module. Exact business-state transitions, formulas, validations and locking need to be traced in the implementation and tests.
# Attendance workflow (source reviewed; tests not run)

The attendance API serves current rosters, records one section/day session, updates attendance marks, locks sessions, reports aggregate percentages and records staff attendance. The source chain is `attendance.urls` → `AttendanceSessionViewSet` / APIViews → bulk serializers → attendance models. Section roster is derived from active students with a current enrollment. Session creation derives academic year from current StudentLevel enrollment rather than wall-clock date. Student marks are upserted atomically, and the unique constraints prevent duplicate session/day and session/student rows. Audit logging records summary counts and changed status values.

Absence alerts are registered with `transaction.on_commit`; eligible absent marks are sent to student/linked parent recipients only when the tenant notification switch is enabled and date is within two days. The callback executes notification sending inline after commit; delivery exceptions do not roll back attendance. Duplicate suppression relies on notification dispatch dedupe keys. `AttendanceSettings` weights statuses, threshold and weekly off days. Attendance locks have no automatic lock-after-days enforcement observed in the endpoint flow; `lock_after_days` exists as a setting, so automated enforcement needs product validation.

# Inventory consumables, stock movement ledger, purchases and asset lifecycle (source-complete; tests not run)

Reviewed `backend/inventory/models.py`, `serializers.py`, `services.py`, `asset_services.py`, `alerts.py`, `views.py`, `urls.py`, `admin.py`, migrations `0001_initial.py`–`0003_assets.py`, and test suites `tests.py`, `tests_assets.py`, `tests_purchases.py`, `tests_seed.py`.

### Consumables and Stock Ledger Engine (`services.py`):
1. **Stock Levels & Balances:** `StockLevel` tracks on-hand quantity per item and location. `_locked_level` acquires row-level locks via `select_for_update()`. If a level does not exist, it is created with quantity 0 under transaction and locked. Non-negative balances are enforced at service level and database level (`inventory_stocklevel_nonneg`: `quantity >= 0`).
2. **Movements & Ledger Immutability:** `StockMovement` records every receipt, issue, return, adjustment, write-off, and transfer. Movements are append-only; `save()` and `delete()` explicitly raise `RuntimeError` if not `self._state.adding`.
3. **Deadlock-Free Transfers:** Transfers create two linked movements (`TRANSFER_OUT` and `TRANSFER_IN`) sharing a `transfer_group` UUID. To prevent deadlocks under concurrent bidirectional transfers, `transfer()` sorts locations by primary key (`sorted([from_location, to_location], key=lambda loc: str(loc.pk))`) prior to acquiring locks.
4. **Reversals:** Individual movements cannot be modified or deleted. Reversals create an explicit offsetting movement with `kind=Kind.REVERSAL` linked via `reverses` (OneToOneField). Reversing an already-reversed movement or a reversal movement is rejected. Reversing a receipt where stock has already been consumed is rejected if the resulting balance would become negative. Transfers and purchase-generated movements cannot be reversed individually; purchases must be cancelled as a unit.
5. **Purchases & Supplier Integration:** `Purchase` aggregates multiple lines. `receive_purchase()` sorts lines by `item_id` to prevent lock-ordering deadlocks. Each line creates a receipt `StockMovement` and links it via `OneToOneField`. Purchases cannot be edited; `cancel_purchase()` reverses all associated movements under row lock, rejecting cancellation if any line's stock has since been consumed.
6. **Low-Stock Alerts:** When an item's total on-hand stock across all locations drops to or below `reorder_level` (and `reorder_level > 0`), an alert is dispatched to users with stock management permissions. Debouncing via `low_stock_notified_at` prevents spamming; the state is reset only after stock rises above `reorder_level`. The alert runs inside a savepoint so alert delivery failures never roll back the stock movement. Note finding INV-001: alert recipient queries omit `UserRole.is_active=True`.

### Asset Register & Lifecycle Engine (`asset_services.py`):
1. **State Machine:** Assets enforce strict status transitions:
   - `AVAILABLE` → `assign()` → `ASSIGNED`
   - `ASSIGNED` → `return_asset()` → `AVAILABLE`
   - `AVAILABLE` / `ASSIGNED` → `send_to_repair()` → `IN_REPAIR`
   - `IN_REPAIR` → `complete_repair()` → `AVAILABLE`
   - `AVAILABLE` / `ASSIGNED` → `mark_lost()` → `LOST`
   - `LOST` → `mark_found()` → `AVAILABLE`
   - `AVAILABLE` / `LOST` → `dispose()` → `DISPOSED` (terminal state)
2. **Holder Integrity:** `AssetAssignment` records staff and/or location holders. Partial unique constraint `inventory_assign_one_open` (`condition=Q(returned_at__isnull=True)`) guarantees at most one active assignment per asset at the database level.
3. **Maintenance Records:** `MaintenanceRecord` tracks repairs, costs, and notes. Partial unique constraint `inventory_maint_one_open` (`condition=Q(closed_at__isnull=True)`) guarantees at most one open maintenance ticket per asset at the database level.
4. **Audit Events:** Every asset transition appends an immutable `AssetEvent` record (`save()` and `delete()` raise `RuntimeError`).
5. **No Deletion:** Neither items nor assets can be deleted through the API; `ItemViewSet` omits `destroy` and uses `is_active=False`, while `AssetViewSet` omits `DestroyModelMixin` and uses the terminal `dispose` action. Referenced configuration records (categories, locations, suppliers) are guarded by `on_delete=models.PROTECT`, returning HTTP 409 Conflict.

# Library catalogue, copy circulation, borrower limits, and fine settlement (source-complete; tests not run)

Reviewed `backend/library/models.py`, `serializers.py`, `services.py`, `views.py`, `urls.py`, `admin.py`, initial migration `0001_initial.py`, and test suites `tests.py` and `tests_review_fixes.py`.

### Catalogue & Physical Copies:
1. **Hierarchical Catalogue:** `BookCategory` organizes titles (`unique=True` on name). `Book` records bibliographic metadata (title, author, ISBN with index, publisher, edition, price with `CheckConstraint(check=Q(price__gte=0))`). `BookCopy` represents physical instances with a tenant-unique `accession_number`, barcode, rack/shelf location, and status (`AVAILABLE`, `ISSUED`, `LOST`, `WITHDRAWN`).
2. **Accession Number Immutability & Copy Protection:** Once created, a `BookCopy` cannot be moved to another book. `BookCopySerializer.validate_status` strictly blocks manual transitions to `ISSUED` or `LOST` (which must occur via circulation workflows), and blocks any edit while a copy is `ISSUED`. Deletion of categories, books, or copies referenced in circulation is prevented by `models.PROTECT`, returning HTTP 409 Conflict.
3. **Singleton Configuration:** `LibrarySettings` uses a singleton model pattern with `singleton=True` check constraint and unique constraint. Configurable bounds govern `student_loan_days`, `staff_loan_days`, `student_max_books`, `staff_max_books`, `max_renewals`, and `fine_per_day` (with check constraint `fine_per_day >= 0`).

### Circulation, Borrower Limits & Concurrency (`services.py`):
1. **Issue Workflow & Deadlock-Free Concurrency:** `issue_book()` executes inside `@transaction.atomic`. It verifies exactly one borrower (`Student` or `StaffMember`), verifies `issued_on <= school_today()`, and acquires a row lock on the physical `BookCopy` via `select_for_update()`.
2. **Race-Free Borrower Limit Enforcement:** To prevent concurrent issue requests from exceeding borrower quotas (`student_max_books` or `staff_max_books`), `issue_book()` acquires a row-level lock on the borrower (`Student` or `StaffMember`) via `select_for_update()`. It then verifies `held.count() < max_books` and checks that the borrower does not already hold another copy of the same `Book`.
3. **Dual-Layer Open Loan Guarantee:** A new `Loan` is created, and the copy status is set to `ISSUED`. At the database level, PostgreSQL partial unique constraint `library_one_open_loan_per_copy` (`UniqueConstraint(fields=["copy"], condition=Q(returned_on__isnull=True))`) guarantees that at most one open loan can exist per physical copy. Check constraints enforce `due_on >= issued_on` and mutual exclusivity of `student` and `staff` borrowers.
4. **Return Workflow & Overdue Fine Generation:** `return_book()` locks the open `Loan` and `BookCopy`. It validates `loan.issued_on <= returned_on <= school_today()`, sets `Loan.outcome = RETURNED`, and sets `copy.status = AVAILABLE`. If `returned_on > loan.due_on` and `settings.fine_per_day > 0`, an overdue fine is created: `Fine(kind=Fine.Kind.OVERDUE, amount=rate * days)`.
5. **Lost Book Workflow & Replacement Billing:** `report_lost()` locks the open `Loan` and `BookCopy`, sets `Loan.outcome = LOST`, and marks `copy.status = LOST`. If `book.price > 0`, a replacement fine is automatically created: `Fine(kind=Fine.Kind.LOST, amount=price)`.
6. **Renewal Workflow:** `renew()` locks the open `Loan`, rejects renewals if the loan is overdue (`school_today() > loan.due_on`), rejects renewals if `loan.renewals >= settings.max_renewals`, extends `due_on` by the borrower's allowed loan days, and increments `loan.renewals += 1`.

### Fine Settlement & Financial Separation of Duties:
1. **Fine Immutability:** PostgreSQL unique constraint `library_one_fine_per_loan_and_kind` ensures at most one fine per loan and kind (`OVERDUE` or `LOST`).
2. **Student Fine Billing:** Student fines cannot be collected at the library circulation desk. `services.collect_fine()` explicitly forbids collecting student fines (`if fine.loan.student_id: raise ValidationError("Student fines must be billed to Fees.")`). Instead, `bill_fine()` creates an official fee item in the student billing ledger by invoking `fees.services.assign_student_fee()` linked to the active academic year's "Library" `FeeHead`. Once billed, the fine transitions to `status = BILLED`, links `fine.student_fee`, and cannot be waived from the library module.
3. **Staff Fine Collection:** Staff fines cannot be billed through the Fees module (`bill_fine()` rejects staff loans). Staff fines are collected directly at the library desk via `collect_fine()`, transitioning the fine to `status = COLLECTED`.
4. **Fine Waiver:** `waive_fine()` requires a mandatory waiver reason, locks the fine row, verifies `fine.status == PENDING`, and sets `status = WAIVED`. Billed or collected fines cannot be waived.

# Payroll salary structures, monthly calculation, LOP, and disbursements (source-complete; tests not run)

Reviewed `backend/payroll/models.py`, `serializers.py`, `run_serializers.py`, `services.py`, `views.py`, `run_views.py`, `my_views.py`, `pdf.py`, `urls.py`, `admin.py`, migrations `0001_initial.py` and `0002_payroll_runs.py`, and test suites `tests.py`, `tests_runs.py`, and `tests_payslips.py`.

### Salary Structure & Component Management:
1. **Component Catalog:** `SalaryComponent` models earnings and deductions with either fixed sums or percentages of basic salary (`Calculation.FIXED`, `Calculation.PERCENT_OF_BASIC`). Constraints enforce non-negative values and percent caps (`default_value <= 100`). If a component has existing staff assignments, its `kind` and `calculation` cannot be altered. Deletion of referenced components is prevented via `on_delete=models.PROTECT`, returning HTTP 409 Conflict.
2. **Immutable Staff Salaries:** `StaffSalary` records an employee's basic salary starting from an `effective_from` date. The model strictly raises `RuntimeError` on update or deletion (`if not self._state.adding: raise RuntimeError(...)`). Salary increases create new rows; earlier salary rows remain permanently in the database, ensuring historical compensation is tamper-proof.
3. **Component Assignment Lifecycle:** `StaffSalaryComponent` records individual employee allowances and deductions. Database partial unique constraint `payroll_staffcomp_one_open` (`condition=Q(effective_to__isnull=True)`) ensures at most one open assignment per component per person. Ending a component sets `effective_to` without deleting the record, preserving auditability.
4. **Pure Structure Calculation:** `compute_structure(staff, on_date)` resolves the active salary and all components active on that date. Lines are quantized first (to whole rupee if configured, or paisa `Decimal("0.01")`). Totals (`gross`, `deductions`, `net`) are computed strictly as the sums of rounded lines, ensuring exact arithmetic without rounding drift.

### Monthly Payroll Run & Lifecycle Engine:
1. **Run State Machine:** `PayrollRun` models monthly payroll (`DRAFT` → `CALCULATED` → `APPROVED` → `PAID` or `CANCELLED`). Unique constraint `payroll_run_one_per_month` (`UniqueConstraint(fields=["year", "month"], condition=~Q(status="cancelled"))`) permits at most one active payroll run per calendar month.
2. **Calendar Working Days Integration:** `working_dates()` evaluates the calendar month between `period_start` and `period_end`, dynamically excluding the school's configured weekly off days (`AttendanceSettings.weekly_off()`) and published school holidays (`CalendarEvent` where `is_holiday=True` and `status="PUBLISHED"`).
3. **Attendance & Leave Integration (Unpaid Days / LOP):**
   - For mid-month joiners (`staff.joining_date > period_start`), working days prior to joining are automatically marked as 1.0 unpaid days.
   - Approved unpaid leave (`LeaveApplication` where `status="approved"` and `leave_type__is_paid=False`) adds 1.0 (full day) or 0.5 (half day) unpaid days.
   - Attendance records (`StaffAttendance`) add 1.0 (absent) or 0.5 (half day) unpaid days.
   - De-duplication: overlapping absence and unpaid leave are counted at most once per day.
   - Weekly off days and holidays are never deducted.
   - Unmarked days (working days with no attendance mark and no leave) are paid, but tracked as `unmarked_days` so administrators can review them in the problems filter prior to approval.
   - Loss of pay is computed from the unrounded basic salary: `salary.basic_amount / Decimal(working) * unpaid_days`, capped at `structure.basic`.
4. **One-Off Adjustments:** `PayrollAdjustment` allows adding one-off bonuses, advance recoveries, or corrections with a mandatory name and reason while a run is in `DRAFT` or `CALCULATED` state. Adding or removing an adjustment automatically recalculates that staff member's payslip (`_refresh_payslip`).

### Approval, Locking & Disbursement:
1. **No Negative Pay Rule:** If total deductions exceed total earnings, `net_amount` is negative. The run tracks `negative_net`, and `approve_run()` strictly refuses approval: `if run.payslips.filter(net_amount__lt=0).exists(): raise ValidationError(...)`. Negative pay must be resolved via adjustments or salary adjustments prior to locking.
2. **Maker-Checker Separation:** `approve_run()` strictly enforces that the user approving the run cannot be the user who prepared or last calculated it (`if require_separate_approver and user_id == run.prepared_by_user_id: raise ValidationError(...)`).
3. **Locking & Immutability:** Once approved, `run.is_locked = True`. `Payslip.save/delete`, `PayslipLine.save/delete`, and `PayrollAdjustment.delete` check `run.is_locked` and raise `RuntimeError`. Subsequent raises or attendance edits cannot modify locked payslips.
4. **Cancellation Rules:** An unapproved run can be cancelled by `run_payroll`. An approved run can only be cancelled by an authorized user holding `approve_payroll`. Once paid (`status = PAID`), cancellation is permanently prohibited.
5. **Disbursement:** `record_payment()` records `payment_method`, `paid_on` (validated against future dates and month boundaries), `payment_reference`, and `paid_by_user_id`, moving the run to `PAID`.
6. **Self-Service & Privacy:** Staff access their own approved or paid payslips via `/api/payroll/my-payslips/` (`MyPayslipViewSet`), which automatically scopes queries to the authenticated user's staff record. Staff can never inspect unapproved runs, other employees' payslips, or school-wide payroll data.
7. **Expense Ledger Integration:** `expenses.services.get_income_vs_expense_summary` directly queries `payroll.models.Payslip` for approved/paid runs within the reporting period, including `payroll_total` in the school's total expenses.

# Question Bank curriculum taxonomy, question lifecycle, blueprint assembly, and paper access (source-complete; tests not run)

Reviewed `backend/question_bank/models.py`, `serializers.py`, `paper_serializers.py`, `services.py`, `paper_services.py`, `views.py`, `paper_views.py`, `urls.py`, `apps.py`, migrations `0001_initial.py`, `0002_question_papers.py`, and `0003_blueprint_rule_marks.py`, and test suites `tests.py`, `tests_papers.py`, and `tests_stage_a.py` (81 test methods total).

### 1. Subject Taxonomy & Curriculum Structure
- `Chapter` links to `academics.Subject` (`UniqueConstraint(fields=["subject", "name"])`). `Topic` links to `Chapter` (`UniqueConstraint(fields=["chapter", "name"])`).
- Deletion of chapters or topics used by questions is blocked by `models.PROTECT`, caught and mapped to HTTP 409 Conflict with descriptive messages.
- Setup operations (create, update, delete) are strictly restricted to users holding `manage_question_bank` or the organization owner.

### 2. Teacher Authoring Scope & Content Validation
- Teachers can author questions only for subjects they are actively assigned to teach in `academics.models.SubjectAssignment` via their `Instructor` record. Managers and owners can author for any subject.
- Question types: `MCQ`, `MULTI_SELECT`, `TRUE_FALSE`, `SHORT`, `LONG`, `CASE_BASED`.
- Options validation: Choice types require 2 to 8 options (TRUE_FALSE requires exactly True and False). MCQ and True/False require exactly one correct option; Multi-Select requires at least one correct option. Option text length capped at 500 chars, non-empty, and unique per question. Written question types forbid options and require a model answer.
- Marks must be positive and in increments of 0.5 (`Decimal(marks) * 2 == int(Decimal(marks) * 2)`).
- Curriculum links cross-validated: chapter must belong to the question's subject, topic must belong to the chosen chapter.

### 3. Question Versioning, Duplication Defense & Review Lifecycle
- Every content edit increments `version` and saves an immutable `QuestionVersion` snapshot.
- Duplicate detection: Computes SHA-256 `content_hash = sha256(f"{subject_id}|{normalise(body)}")`. Refuses creation or update if an identical question exists in the subject (excluding archived/rejected questions).
- Only drafts that were never submitted (`submitted_at is None`) can be deleted. Once submitted, questions cannot be deleted; they must be archived.
- Review workflow: `submit_question()` transitions question to `SUBMITTED` and dispatches in-app notifications to named reviewers (`SubjectReviewer`) excluding the author.
- Self-review strictly forbidden: `review_question()` raises `ValidationError("You cannot review your own question.")` if `question.created_by_user_id == request.user.id`.
- Review decisions: `APPROVED`, `CHANGES_REQUESTED` (requires comment), `REJECTED` (requires comment). Concurrency is guarded via row-level locks (`select_for_update(of=("self",))`).

### 4. Examination Paper Assembly & Blueprint Matching
- `QuestionPaper` models an examination set linked to `examinations.Examination` and `academics.Subject`. Total marks must match `examinations.models.ExamSchedule.max_marks` if scheduled.
- `BlueprintRule` defines per-section requirements: `count`, `question_type`, `difficulty`, `chapter`, and optional `marks`.
- Candidate questions: Only `APPROVED` questions of the paper's subject not already in the paper. Sibling set isolation: questions in Set A cannot be placed in Set B unless `allow_shared_questions=True`.
- Automated autofill: `autofill()` prioritizes specific rules, shuffles eligible pool, and populates sections. If any rule cannot be satisfied, the transaction rolls back cleanly with zero partial writes and returns the shortfall.

### 5. Maker-Checker Paper Approval, Freezing & Release Governance
- Pre-submission validation: `problems(paper)` checks that planned marks equal total marks, question marks sum to total marks, all questions are approved, blueprint rules are fully satisfied, sibling set isolation is maintained, and scheduled exam marks match.
- Approval & Content Freezing: `paper_services.approve` strictly blocks self-approval: `if paper.prepared_by_user_id == request.user.id: raise ValidationError("Someone other than the person who prepared this paper must approve it.")`. Upon approval, question bodies, options, correct indices, answers, explanations, and marking schemes are copied into `paper.frozen_content` JSON. Future question changes or archivals never alter approved papers.
- Release & Access: Release can be immediate or scheduled (`release_at`). Exam controllers and approvers can view papers anytime. Subject teachers can view papers only after release. Students and parents have zero access (403 Forbidden).
- Security & Answer Key Separation: `printable` strips all answers, explanations, and marking schemes. `answer-key` provides complete solutions. Every opening of a printable paper or answer key writes an audit entry to `PaperAccessLog`.

# Timetable scheduling, conflict detection, instructor eligibility, and substitution workflows (source-complete; tests not run)

Reviewed `backend/timetable/models.py`, `serializers.py`, `services.py`, `views.py`, `urls.py`, `admin.py`, `apps.py`, migrations `0001_initial.py` and `0002_period_academic_year_ref_and_more.py`, and test suite `tests.py` (28 test methods across 7 test classes).

### 1. Weekly Template Model vs Dated Substitutions
- Timetable operates on a recurring weekly template: `day_of_week` (0=Monday through 6=Sunday).
- The template maps `section`, `subject`, `instructor`, `room`, and `period` across each day of the week for an `academic_year`.
- One-off departures from the schedule (e.g. sick leave, school events) do not mutate the recurring template; instead, dated overrides are created via `TimetableSubstitution(timetable_entry, date, substitute_instructor, reason)`.

### 2. Period Configuration & Break Period Protection
- `Period` belongs to an academic year and has an integer `order`, human-readable `name`, and `start_time` / `end_time`.
- `Period` enforces `unique_together = ("academic_year", "order")`.
- Break protection: Periods flagged with `is_break=True` participate in daily chronological sequencing, but `validate_timetable_entry()` strictly forbids assigning classes or subjects to break periods (`"Cannot schedule entries during break periods"`).

### 3. Curriculum Alignment & Instructor Eligibility
- Curriculum Grade Level: `validate_timetable_entry()` enforces that `subject.level_id == section.level_id`. A high school physics subject cannot be scheduled into a primary school section.
- Teacher Qualification Constraint: Unlike generic schedulers that allow any staff member to be assigned, `validate_timetable_entry()` strictly checks `academics.models.SubjectAssignment.objects.filter(section=section, subject=subject, instructor=instructor).exists()`. An instructor can only be scheduled for a class if they have been officially assigned to teach that subject to that section.

### 4. Three-Tier Database & Python Conflict Detection
- Every slot insertion or update validates against three distinct collision vectors:
  1. Section Conflict: A class section cannot have two subjects/instructors scheduled during the same day and period.
  2. Teacher Conflict: An instructor cannot teach two different classes at the same time.
  3. Room Conflict: A physical classroom/laboratory cannot host two different classes simultaneously.
- Defense-in-depth:
  - Python-level pre-validation (`check_entry_conflicts`) queries the database and surfaces explicit, user-friendly field errors.
  - PostgreSQL-level `unique_together` constraints guarantee that even if concurrent requests race past Python checks, the database raises an `IntegrityError`.
  - Serializer transaction handling catches `IntegrityError` and converts it into a standard HTTP 400 validation error (`{"non_field_errors": ["This slot is already taken. Please choose a different period, room, or instructor."]}`).

### 5. Teacher Substitution Workflow
- A substitution temporarily reassigns a class on a specific calendar date to a substitute instructor.
- Pre-validation:
  - Validates `date` against the entry's recurring day of the week (`if date.weekday() != timetable_entry.day_of_week`).
  - Verifies that the substitute teacher is not already scheduled to teach their own regular recurring class on that day and period (`validate_substitution`).
  - Database constraint `unique_together = ("timetable_entry", "date")` guarantees that only one substitution can exist for a given slot on a given date.
  - Audit logging: Creation and deletion of substitutions record the acting staff user and emit audit events.

### 6. Role-Based Timetable Visibility & Access Control
- Section Timetable (`/api/timetable/sections/<uuid:section_id>/timetable/`):
  - Requires `view_timetable`.
  - `user_can_access_section()` verifies caller authorization:
    - Owners have full access.
    - Instructors can only view sections where they hold a `SubjectAssignment`.
    - Students can only view the section in which they are currently enrolled (`enrollments.filter(is_current=True)`).
    - Other staff members must hold `view_timetable`.
    - Cross-tenant section access returns 403 Forbidden.
- Instructor Timetable (`/api/timetable/instructors/<int:instructor_id>/timetable/`):
  - Requires `view_timetable`.
  - `user_can_access_instructor_timetable()` allows instructors to view their own schedule and authorized staff to view all instructors.
  - Students and parents are strictly denied access (`if get_student_for_user(request.user) is not None: return False` -> 403 Forbidden).
- Self-Service Schedule (`/api/timetable/my-timetable/`):
  - Automatically identifies whether caller is a student (renders enrolled section timetable) or instructor (renders assigned teaching timetable).

# Transport fleet, route scheduling, dynamic capacity, student seating, and monthly billing (source-complete; tests not run)

Reviewed `backend/transport/models.py`, `serializers.py`, `services.py`, `views.py`, `urls.py`, `apps.py`, migrations `0001_initial.py`, `0002_route_fee_and_optional_stops.py`, and `0003_route_required_stop_optional.py`, and test suites `tests.py` and `tests_review_fixes.py` (66 test methods across 10 test classes).

### 1. Fleet & Crew Configuration
- `Vehicle`: Manages school buses and vans. Unique uppercase registration number. Capacity must be at least 1 seat (`MinValueValidator(1)`). Tracks `insurance_expiry` and `fitness_expiry` dates. Deletion is blocked (`models.PROTECT`) if assigned to any route; `destroy()` catches `ProtectedError` and returns HTTP 409 Conflict.
- `Driver`: Manages drivers and helpers. Can be linked to an official `staff.StaffMember` or exist as an independent contractor (`staff=None`). Role choices: `driver` or `helper`. Tracks driver `license_number` and `license_expiry`.

### 2. Route & Stop Architecture with Optional Stop-Level Pricing
- `Route`: Models a school bus run (`start_point`, `end_point`, `monthly_fee`, `vehicle`, `driver`, `helper`). Check constraint ensures `monthly_fee >= 0`.
- Optional Stops: Routes can operate with or without stops:
  - If a route has stops, every student assigned must select a stop (`RouteStop`).
  - If a route has no stops, students are assigned directly to the route, and an optional `pickup_note` (e.g. "near the temple") is recorded.
- Tiered Pricing:
  - `Route.monthly_fee` defines the default monthly route fare.
  - `RouteStop.monthly_fee` overrides the route fare for that specific stop when populated (distance-based pricing). If null, the stop inherits the parent route's fee (`RouteStop.fee` property).
- Stop Sequencing: Enforces `unique_together = ("route", "sequence")` and `unique_together = ("route", "name")`. Stops cannot be moved to another route (`RouteStopSerializer.validate_route`).

### 3. Dynamic Date-Span Peak Occupancy & Capacity Enforcement
- Dynamic Peak Occupancy (`services.seats_taken`):
  - Rather than simple static counting, `seats_taken(route, on=date)` checks `on` and all subsequent seat start dates. It evaluates the concurrent seat count across time spans, finding the peak occupancy.
  - A seat that ends next month continues to count against vehicle capacity until its `end_date`. A seat starting next month reserves capacity from its `start_date`.
- Vehicle Capacity Guard:
  - `check_capacity()` raises HTTP 400 if `taken >= vehicle.capacity`.
  - Serializer guards: `VehicleSerializer.validate_capacity` forbids lowering vehicle capacity below the fullest route seat count. `RouteSerializer.validate` forbids assigning a smaller vehicle whose capacity is less than currently seated students, and forbids removing a vehicle or deactivating a route if students are currently seated.

### 4. Student Seating, Atomic Moves & Immutability
- Student Eligibility: Only active students (`student.status == "active"`) can receive transport seats.
- Partial Unique Constraint: `UniqueConstraint(fields=["student"], condition=Q(end_date__isnull=True), name="transport_one_open_seat_per_student")` guarantees at most one open seat per student at the database level.
- Atomic Student Moves:
  - When a student moves from one route/stop to another, `services.assign_student()` locks `Route` (using `select_for_update(of=("self",))`) and `Student`.
  - Enforces `start_date > current.start_date`.
  - Atomically sets `current.end_date = start_date - timedelta(days=1)` and creates the new `StudentTransport` row in the same transaction, eliminating both gaps and overlapping double-seating.
- Immutable History: `StudentTransportViewSet` only supports list, retrieve, create (assign), and end (`POST /api/transport/seats/<pk>/end/`). Seats are never edited in place or deleted through the API, preserving an immutable audit trail of transportation history.

### 5. Automated Fees Integration & Repeatable Monthly Billing Run
- Integration with `fees`:
  - `services.bill_month()` iterates active seated students whose assignment covers any day of the billing month.
  - Resolves or creates `fees.models.FeeHead(name="Transport")`.
  - Calls `fees.services.assign_student_fee()` with the student's effective stop/route fee, linking to the student's current academic year enrollment.
- Idempotency & Repeatability:
  - Every created fee is recorded in `TransportBill(student, month, route, stop, amount, student_fee)`.
  - Unique constraint `UniqueConstraint(fields=["student", "month"], name="transport_one_bill_per_student_month")` guarantees that repeating the billing run never bills a student twice for the same calendar month.
- Cancelled Fee Re-Billing:
  - If a transport fee was cancelled in the `fees` module (e.g. administrative adjustment), `bill_month()` detects `previous.student_fee.status == "cancelled"`, locks the existing `TransportBill` row, generates a replacement `StudentFee`, and re-points the bill cleanly.
- Concurrency Protection:
  - Two simultaneous billing runs attempting to bill the same student are protected by atomic transactions and `IntegrityError` trapping, updating the summary counter without failure.




