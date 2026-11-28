# Security Remediation Blueprint

**Current Status (Phase 3.3 Verified Baseline):**
- **Canonical Finding Register:** **62 distinct findings cataloged** (42 historical findings preserved including `R-003`, `TR-004`, and `TR-005` + 20 Phase 3 newly cataloged findings) and cross-referenced with all historical aliases (`DB-001` / `MT-001` / `R-001`, `AUTH-001` / `R-002`, `MT-005`, `FIN-001`, etc.). Payment state probing is disambiguated as `PMT-001`, preserving historical `PAY-001` as the payroll alias for `DB-001`. `ROL-002` is restored to its original missing UserRole administrative API definition; `PROF-002` is restored to its original InstitutionProfile soft-link concurrency race definition; and profile avatar upload validation is indexed as `PROF-003`.
- **Shared Root Causes Identified:** Inactive role caching (`DB-001`), cross-schema student delete cascade (`MT-005`), direct ModelViewSet status mutation (`FIN-002`, `FO-001`), password change token revocation gaps (`ACC-001`), and missing tenant mixin guards (`TT-002`).
- **Execution Boundary:** Detailed remediation specifications only. Zero application source modifications implemented, zero runtime tests executed.

## PTM-001 — Parent PTM session applicability is weaker on reads (Potential, Low)

- **Classification:** Potential vulnerability; source behavior is verified, exposure/policy impact is not. No runtime exploit was attempted.
- **Root cause:** Parent session discovery filters by linked-child level but omits section; availability accepts any published session UUID in the current tenant. Booking later validates the child level/section, so this is read-scope inconsistency rather than a confirmed unauthorized booking.
- **Affected files:** `backend/ptm/views.py` (`ParentPTMSessionsView.get`, `ParentAvailableSlotsView.get`); `backend/ptm/services.py` (`book_slot` applicability checks); PTM parent UI call sites remain to be located.
- **Dependent modules:** `families`/`parent_portal` child relationship service, `students` current enrollment, `academics` level/section models, role permission `view_child_ptm`.
- **Proposed code changes:** Centralize a tenant-local session applicability predicate using the linked child's current enrollment; apply it to session listing and availability retrieval as well as booking. Return 404/403 consistently for non-applicable sessions. Avoid exposing non-child booking metadata.
- **Database impact:** None expected.
- **API compatibility:** Parent session lists may become narrower; clients should handle 404/empty results for stale or inapplicable session IDs.
- **Frontend changes:** Trace PTM pages/hooks, remove assumptions that a session returned from stale cache remains bookable, and display consistent inapplicable-session errors.
- **Regression tests:** Same grade/different section, different grade, unlinked child, valid matching child, school-wide session, and tenant UUID substitution. Assert listing, availability, booking, cancellation and response metadata.
- **Deployment/rollback:** Normal application rollout; monitor 403/404 and parent booking failures. Roll back application release if valid school-wide/section configuration is rejected; no migration expected.

## FO-001 — Gate pass status can be written outside transition actions (Confirmed source vulnerability, Medium)

- **Root cause:** `StudentGatePassSerializer` exposes `status` as writable. `create`, `update` and `partial_update` accept it under `issue_gate_pass`, while `confirm_exit`/`cancel` are intended transition handlers. A caller can create or patch a pass directly to `departed` or `cancelled` without the corresponding gate action; `actual_exit_time` remains read-only and can therefore be inconsistent.
- **Affected files:** `backend/front_office/serializers.py:82-115`; `backend/front_office/views.py:70-143`.
- **Dependent modules:** Front-office gate-pass UI, student safety/attendance processes relying on departure status, role permission seeding, reports and audit logging.
- **Proposed code changes:** Make status read-only in the general serializer; perform issue/cancel/exit transitions only through explicit actions/services with allowed-from-state checks and actor/time audit fields. Consider dedicated input serializers for issue and gate actions.
- **Database impact:** No schema required to close writable status. Audit provenance may warrant a separate event table if history is required.
- **API compatibility:** Clients can no longer set status in create/update payloads; existing callers must use transition endpoints.
- **Frontend changes:** Route all transitions through `confirm_exit` and `cancel`, and show server state after mutation.
- **Regression tests:** Create/PUT/PATCH attempts to supply status are ignored or rejected; explicit actions transition only valid states; actual exit time and actor are recorded consistently; unauthorized roles are denied.
- **Deployment/rollback:** Coordinate frontend and API release; monitor rejected payloads. Rollback must not reopen arbitrary status writes; use a forward fix if client compatibility breaks.

## FO-002 — Gate pass cancellation and exit transitions can race (Potential, Medium)

- **Root cause:** `confirm_exit` and `cancel` read status then save without `transaction.atomic()` or `select_for_update()`. Concurrent opposing calls can each pass the state check and last-write-wins, potentially recording a cancelled pass after departure or a departed pass after cancellation.
- **Affected files:** `backend/front_office/views.py:112-143`.
- **Dependent modules:** Front-office gate UI, gate staff operations, student safeguarding reports and audit history.
- **Proposed code changes:** Move state changes into a shared transactional service that locks the pass row, enforces a transition graph, and records an immutable transition event/actor. Apply the same pattern to visitor checkout if status integrity needs guaranteed exactly-once timestamping.
- **Database impact:** Locking requires none; immutable event history would require a new table and migration if adopted.
- **API compatibility:** Concurrent invalid transition returns a stable 400/409 response; normal action contracts can remain unchanged.
- **Frontend changes:** Handle conflict response by refreshing gate-pass state and preventing stale action retries.
- **Regression tests:** Database-backed parallel confirm/cancel race on isolated PostgreSQL; assert one legal final state and exactly one transition event/time. Do not run against production.
- **Deployment/rollback:** Require concurrency test evidence before release; monitor transition conflicts. Roll back only to a version that retains explicit status restrictions.

## FIN-002 — Expense status writes bypass approval/cancellation permission (Confirmed source vulnerability, Medium)

- **Root cause:** `ExpenseSerializer.status` is writable on create/update. `ExpenseViewSet` authorizes create/update/partial update with `record_expenses`, while cancel/approve actions require `approve_expenses`. A record-only user can therefore PATCH `status=cancelled` (or change status on an existing voucher) without the approval permission or cancellation reason workflow.
- **Affected files:** `backend/expenses/serializers.py:32-63`; `backend/expenses/views.py:48-120`.
- **Dependent modules:** Expense UI/hooks, approval roles, day-book and income/expense reports, receipt serving, financial audit trail.
- **Proposed code changes:** Make `status`, `cancelled_at`, `cancellation_reason`, and approval identity read-only in generic writes; use dedicated draft/approval/cancellation actions with a transactional state service and audit log. Restrict allowed state transitions and prevent editing approved vouchers without a reviewed adjustment mechanism.
- **Database impact:** None required for the authorization fix; immutable audit events may require a new table if not already provided by shared audit logging.
- **API compatibility:** Generic status mutations stop working; clients must use approve/cancel actions. Define whether only drafts or also approved vouchers may be cancelled.
- **Frontend changes:** Use explicit actions, surface permission failures and refresh state after transitions.
- **Regression tests:** `record_expenses` alone cannot cancel/approve via create/PATCH; `approve_expenses` action transitions valid states only; cancellation reason and actor are recorded; status and cashbook totals stay consistent.
- **Deployment/rollback:** Coordinate frontend/API rollout and audit role grants. Roll back only if generic writes still reject status changes; do not restore the permission bypass.

## FIN-003 — Expense account API returns full bank details (Potential, Low)

- **Root cause:** `PaymentAccountSerializer` includes full `account_number` and `ifsc_code`; `PaymentAccountViewSet` grants reads to `view_expenses`. Whether that role is too broad is unknown.
- **Affected files:** `backend/expenses/serializers.py:14-31`; `backend/expenses/views.py:33-44`.
- **Dependent modules:** Expense account administration, cashbook/day-book frontend, role policy and bank reconciliation.
- **Proposed code changes:** Confirm role need; if routine viewers do not need full values, return masked account numbers and restrict full details to a dedicated permission.
- **Database impact:** None.
- **API compatibility:** Account number becomes masked for ordinary reads; identify any frontend requiring full values.
- **Frontend changes:** Use account display name/type and masked suffix; expose full value only on authorized settings screens.
- **Regression tests:** `view_expenses` output is masked; authorized finance role sees only required details; no bank values in logs/export unintentionally.
- **Deployment/rollback:** Verify role grants and downstream banking workflow before release. Revert only the masking if authorized finance operations break; avoid widening role grants without review.

## ACAD-001 — Concurrent academic-year creation can bypass overlap validation (Potential, Medium)

- **Root cause:** `AcademicYearSerializer.validate` queries for overlapping date ranges but the database only enforces unique name and at most one current year; no exclusion constraint or shared lock serializes overlapping creates.
- **Affected files:** `backend/academics/serializers.py:80-111`; `backend/academics/models.py:104-151`; `backend/academics/views.py:145-222`.
- **Dependent modules:** Attendance, fees, examinations, timetable, course content and the staged legacy AcademicYear reference backfill.
- **Proposed code changes:** Define a tenant-local concurrency-safe overlap invariant, preferably a PostgreSQL range exclusion constraint if compatible with the product's date semantics, or lock a stable tenant-level AcademicYear row/advisory key around validation and write. Preserve adjacent non-overlapping year behavior.
- **Database impact:** A database constraint requires an extension/constraint migration and a pre-deployment conflict audit; do not migrate until existing rows are checked.
- **API compatibility:** Concurrent overlapping create/update requests should produce deterministic 400/409 instead of both succeeding.
- **Frontend changes:** Handle conflict response and refresh academic-year list; no form redesign expected.
- **Regression tests:** Isolated PostgreSQL parallel overlapping create and update races; adjacent years accepted; same tenant conflicts denied; distinct tenant schemas remain independent.
- **Deployment/rollback:** Preflight existing year overlaps and PostgreSQL support before migration. Deploy only after test DB verification; rollback must preserve existing rows and avoid dropping a constraint that protects newly written data.

**Status:** Draft based on source review; no fixes implemented and no runtime exploit validation performed. Recommendations must be rechecked against the final app/endpoint audit before implementation. “Confirmed” below means the source contains the described behavior, not that production exploitation has been observed.

## Finding register and remediation cards

### MT-005 — Tenant-local student deletion can trigger global identity cleanup

- **Classification / severity:** Confirmed source vulnerability; High. Runtime cross-tenant deletion not reproduced.
- **Root cause:** `StudentDetailView.delete` makes the global `User` deletion decision from current-schema role assignments. Global `pre_delete` cleanup then iterates tenants.
- **Affected files:** `backend/students/views.py:343-385`; `backend/accounts/signals.py:14-55`; identity links in `backend/profiles/models.py`, `backend/roles/models.py`, and tenant person models in students/staff/families.
- **Additional affected deletion paths:** `backend/core/management/commands/seed_demo_school.py:217-244` and `backend/core/management/commands/seed_realistic_school.py:420-440` delete global users based on one tenant's profile references after dropping that tenant schema. `seed_demo_school.py:1179-1183,244` also reuses then unconditionally deletes a fixed-name superuser without proving it belongs to that seed. Apply the same cross-tenant/reference-ownership rule to these clear paths; source review does not show production execution.
- **Dependent modules:** Student CRUD, account lifecycle, staff/family identities, all tenant profiles/roles, provisioning/deactivation, global user deletion, and Core demo-seed clear commands.
- **Proposed code changes:** Tenant delete should remove/deactivate only current-schema Student/Profile/role links and never call `User.delete()`. Move global account deletion to a separately authorized platform lifecycle service that enumerates all tenants and applies a reviewed retention policy. Make cleanup signal tenant-safe and prevent implicit person cascades across unrelated tenant links.
- **Database impact:** No new schema is necessary for the minimal fix. If tombstones or lifecycle state are introduced, assess a public User status field and tenant-local soft-delete data; migration/backfill may be needed.
- **API compatibility:** Student DELETE may retain its response/status but must stop deleting a global identity. Clients relying on implicit account deletion need an explicit lifecycle API/process.
- **Frontend:** No mandatory UI change for tenant student deletion; platform account lifecycle UI may be needed if global deletion is retained.
- **Regression tests:** Two schemas sharing one global user; delete one tenant’s Student; assert sibling User/Profile/Student/Staff/Parent/UserRole are preserved. Repeat through both seed `--clear` paths with an identity linked to the cleared tenant and a sibling tenant. Pre-create an unrelated public user with the seed superuser username and assert clear does not remove it. Test explicit global lifecycle with no remaining references, permission denial, audit event and failure rollback.
- **Deployment/rollback:** No deployment-specific configuration. Roll out after cross-schema tests. Rollback must not reintroduce tenant-triggered global deletion; if needed, disable the platform deletion action rather than restore the unsafe behavior.

### AUTH-002 — Directory permissions expose decryptable temporary credentials

- **Classification / severity:** Confirmed source vulnerability; High. Exposure has not been demonstrated against a live account.
- **Root cause:** Ordinary `view_student`, `view_staff`, and `view_family` permissions authorize endpoints that decrypt and return stored temporary passwords; activation stores both a password hash and encrypted display copy.
- **Affected files:** `backend/students/views.py:192-240`, `backend/staff/views.py:202-250`, `backend/families/views.py:122-163`; activation serializer paths in students/staff/families; `accounts/models.py` credential fields and crypto helpers.
- **Dependent modules:** User provisioning/activation, student/staff/parent directories, credential UI/hooks, audits, global password-change handling and encryption-key operations.
- **Proposed code changes:** Remove credential-return fields from list endpoints and delete persistent decryptable copies. If distribution is required, provide a dedicated permission and one-time issuance flow with short expiry, recipient binding, audit and explicit reissue. Do not log the secret.
- **Database impact:** Remove encrypted display column after assessing all readers/writers and retained rows. Securely clear existing ciphertext before/with migration according to retention policy; do not need to reset valid password hashes.
- **API compatibility:** Response shape loses `initial_password`; version/announce API change and handle legacy clients safely. New one-time issuance endpoint should be separately permissioned and rate-limited.
- **Frontend:** Replace directory password display with one-time issuance UI; never cache or persist the returned credential, and clear it on navigation/logout.
- **Regression tests:** View-only roles cannot obtain secrets; only dedicated permission can issue; a credential is redeemable once/by intended account; expiry/revocation; no secret in logs, serializer output, list exports or audit payloads.
- **Deployment/rollback:** Rotate/restrict encryption key access after clearing display copies. Rollback must not restore decryptable credential distribution; use a forward-compatible frontend rollout first or dual response handling with the secret always absent.

### AUTH-003 — Mandatory password change is frontend-only

- **Classification / severity:** Confirmed source policy bypass; Medium. Direct API exploit not runtime-tested.
- **Root cause:** `needs_password_change` is surfaced to the React guard and cleared by password change, but backend authentication/permission flow does not gate protected APIs.
- **Affected files:** `backend/accounts/views.py:140,273-275`; `backend/accounts/authentication.py`; `backend/roles/permissions.py`; `tenant_frontend/src/components/PasswordChangeGuard.tsx:21-56`; all protected tenant API views.
- **Dependent modules:** Authentication, refresh/logout, password change/reset, every tenant endpoint, both frontend login flows, background/session behavior.
- **Proposed code changes:** Add a shared backend policy gate after authentication and before domain permissions, with a small explicit allowlist (me, password change, logout/refresh as policy requires). Ensure token refresh does not bypass the flag; consider invalidating existing refresh/access credentials when the password changes.
- **Database impact:** No schema change if existing flag is authoritative.
- **API compatibility:** Temporary-password users receive a consistent 403/428 error for protected endpoints; define a stable error code and allowlist.
- **Frontend:** Handle the backend error globally, keep the password-change route accessible, and refresh `/me/`/tokens after successful change.
- **Regression tests:** Direct requests across representative read/write APIs are denied before change; auth allowlist works; changed flag unlocks; refresh and stale tokens cannot bypass; password reset behavior is intentional.
- **Deployment/rollback:** Deploy frontend handling with backend gate; monitor denial/error rates. Rollback must not silently remove the backend policy—if necessary, temporarily route affected users through password reset while preserving the gate.

### AUTH-004 — Admission capability tokens can appear in access logs

- **Classification / severity:** Confirmed source token-exposure path; Medium. Actual log access/replay not demonstrated.
- **Root cause:** Public endpoints accept query/form token fallbacks; Nginx access log format includes `$request`.
- **Affected files:** `backend/students/admissions_views.py:722,1077,1133,1347`; `tenant_frontend/src/app/admissions/status/page.tsx:45-46,84-99`; `deploy/nginx/nginx.conf:17,22`.
- **Dependent modules:** Applicant status/upload/download, public apply/status frontend, proxies/CDN/WAF/access-log shippers and support tooling.
- **Proposed code changes:** Require `X-Application-Token` (or an explicitly designed secure cookie exchange); reject query/form token sources. Redact sensitive query parameters at every edge and remove legacy query handling after a transition window. Rotate/revoke affected capabilities if logs may contain live tokens.
- **Database impact:** No schema required; token rotation may update existing hash/expiry fields already present.
- **API compatibility:** Query/form clients will fail; document header-only contract and a deprecation period if risk permits.
- **Frontend:** Remove query-token fallback; continue fragment-to-header exchange and strip fragment immediately. Prevent referrer propagation and avoid analytics capture.
- **Regression tests:** Header succeeds; query/form fails for every status/upload/download endpoint; token absent from proxy/access/application logs; expired/rotated token fails.
- **Deployment/rollback:** Update Nginx/CDN log formats and retention before endpoint rollout. Rollback endpoint only if log redaction remains effective; never re-enable token logging.

### AUTH-005 — Admissions read permission authorizes create and patch

- **Classification / severity:** Confirmed source authorization defect; Medium. No unauthorized runtime request was executed.
- **Root cause:** List/create and detail/read-update views apply `view_admissions` at class scope while a distinct `manage_admission_applications` permission exists.
- **Affected files:** `backend/students/admissions_views.py:259-365`; `backend/students/admissions_serializers.py:394-434`; `backend/roles/constants.py:608-623`; admissions React management forms.
- **Dependent modules:** Admission application create/edit, reviewer assignment, academic placement, role seeding/RBAC, audit logs and frontend permission affordances.
- **Proposed code changes:** Select permissions by HTTP method/action: GET uses view; POST/PATCH uses manage. Keep status/decision/enrollment actions on their specific permissions. Restrict serializer writable fields to the intended workflow and enforce related academic-year/level/section/reviewer tenant/schema consistency.
- **Database impact:** None expected.
- **API compatibility:** Existing users with view-only access will lose writes, as intended; validation errors may change if serializer fields are narrowed.
- **Frontend:** Hide/disable write controls without manage permission, while treating backend authorization as authoritative.
- **Regression tests:** view-only GET succeeds and POST/PATCH fail; manage permission can perform intended writes; status/decision remain separately guarded; cross-tenant/invalid placement references are rejected.
- **Deployment/rollback:** No infrastructure change. Update roles before deploying if legitimate writers currently lack manage permission; rollback should not restore read-to-write escalation.

### AUTH-001 — Public account verification exposes password correctness

- **Classification / severity:** Confirmed source information disclosure; Low. Online guessing was not performed.
- **Root cause:** Public `VerifyAccountView.post` invokes password checking and returns `valid_password` for a known identity.
- **Affected files:** `backend/accounts/views.py:202-241`; `backend/accounts/urls.py:18`; signup/login frontend caller(s) to be confirmed in the continued integration audit.
- **Dependent modules:** Signup, login, public account enumeration controls, rate limiting and proxy client-IP trust.
- **Proposed code changes:** Remove password input/check and `valid_password` response. Prefer uniform identity responses where product behavior allows; keep login as the credential validation endpoint. Review throttle key and trusted proxy identity.
- **Database impact:** None.
- **API compatibility:** Client relying on `valid_password` must migrate to login or a non-secret account recovery flow.
- **Frontend:** Remove password verification call; use normal login or email verification UX.
- **Regression tests:** Password never accepted/checked; response is independent of submitted password; enumeration policy and throttling behave as specified.
- **Deployment/rollback:** No infrastructure changes; monitor endpoint callers before removal. Do not restore a public password oracle on rollback.

### DB-001 — Inactive role assignments remain in permission and membership paths

- **Classification / severity:** Confirmed source authorization inconsistency; Medium. Runtime impact depends on whether `is_active=False` is used operationally for revocation.
- **Root cause:** Several role-cache, tenant-membership, login fallback, `/me/`, and direct role consumers query assignments without active filtering.
- **Affected files:** `backend/roles/cache.py:37-45`; `backend/accounts/tenant_access.py:41`; `backend/accounts/backends.py:56`; `backend/accounts/views.py:149`; direct consumers enumerated in `DEEP_BACKEND_AUDIT.md` and `MULTITENANT_SECURITY_AUDIT.md`.
- **Dependent modules:** Every permission-protected API; parent/attendance/fees/exams/timetable/question-bank owner logic; billing, notifications and inventory recipient/report jobs; frontend active-role presentation.
- **Proposed code changes:** Decide and document the invariant. If inactive means revoked, centralize active-role resolution and migrate every direct `UserRole` consumer; avoid one-off filters that leave alternate paths. Invalidate permission/version caches on active-state changes and ensure no stale token bypass.
- **Database impact:** None expected; audit existing inactive assignments before activating the invariant to detect users who would lose access.
- **API compatibility:** `/me/` may return fewer roles and affected users may lose permissions immediately.
- **Frontend:** Handle empty/revoked active role and require re-authentication or role refresh.
- **Regression tests:** Inactive-only and mixed-role users across tenant membership, login, permission cache, `/me/`, owner helpers, background recipient tasks and cache invalidation.
- **Deployment/rollback:** Preflight affected users and notify administrators. Rollback should restore intended role assignments, not make inactive assignments silently authoritative.

### FIN-001 — Fee edit/cancel can race payment allocation

- **Classification / severity:** Potential source-level financial consistency vulnerability; Medium. PostgreSQL race not reproduced.
- **Root cause:** Fee mutation checks allocations without transaction/row lock, while recording payment locks the fee row and creates allocations atomically.
- **Affected files:** `backend/fees/views.py:218-260`; `backend/fees/services.py:321-476`.
- **Dependent modules:** Fee manager update/cancel, manual and online payment allocation, outstanding reports, receipts and reconciliation.
- **Proposed code changes:** Use the same transaction and stable `select_for_update()` lock order for edit/cancel and payment; re-check active status and allocations under lock. Define whether paid/partially paid fee fields are immutable or require adjustment ledger entries.
- **Database impact:** No schema for locking fix; an adjustment ledger design would require schema and reconciliation migration.
- **API compatibility:** Reject edits/cancellation when any allocation exists or return a conflict response; document the state rule.
- **Frontend:** Display conflict and route users through an adjustment/refund workflow.
- **Regression tests:** PostgreSQL concurrent edit/cancel versus manual and online allocation; assert invariant and deterministic 409/validation response.
- **Deployment/rollback:** Require PostgreSQL concurrency CI before rollout. Deploy during normal traffic only after lock-order/deadlock review; rollback to code that still rejects unsafe changes, not the unlocked implementation.

### R-003 — Cookie-authenticated API may lack CSRF checks

- **Classification / severity:** Potential vulnerability (Conditional CSRF Risk); Medium pending browser/domain and endpoint-parser validation.
- **Root cause:** Cookie JWT authentication is ambient; DRF APIViews are wrapped in `@csrf_exempt` and `JWTCookieAuthentication` does not validate CSRF tokens, Origin/Referer headers, or custom headers. `SameSite=Lax` cookies are treated as Same-Site across sibling subdomains sharing the `schoolsansar.com` eTLD+1, allowing ambient credentials to accompany cross-subdomain form POSTs to target hosts matching the host-only cookie.
- **Affected files:** `backend/accounts/authentication.py:7-24`; `backend/accounts/utils/jwt_cookies.py:10-26`; `backend/config/settings.py:151-160,265-273,557-565`; installed DRF wrapper source `rest_framework/views.py:150`.
- **Dependent modules:** All unsafe cookie-authenticated API calls; both frontend apps, reverse proxies and tenant-domain DNS/origin policy.
- **Proposed code changes:** Implement a defense-in-depth mitigation package:
  1. *Origin/Referer Validation:* Verify `Origin` / `Referer` headers match `https://{request.get_host()}` on all state-changing requests within `JWTCookieAuthentication`.
  2. *Django CSRF Validation:* Integrate Django's `CSRFCheck` into `JWTCookieAuthentication` for ambient cookie-authenticated sessions.
  3. *DRF Parser Restriction:* Declare `REST_FRAMEWORK["DEFAULT_PARSER_CLASSES"] = ("rest_framework.parsers.JSONParser",)` in `settings.py`, restricting `MultiPartParser`/`FormParser` strictly to dedicated upload endpoints.
  4. *Custom Header Requirement:* Require `X-Requested-With` or `X-CSRFToken` header on state-changing requests (noting that `X-Requested-With` alone is insufficient if sibling subdomains execute JavaScript).
- **Database impact:** None.
- **API compatibility:** Unsafe cookie calls without valid CSRF proof or origin will fail; define bootstrap and refresh behavior.
- **Frontend:** Obtain/send CSRF token and `X-Requested-With` header on unsafe requests in both clients; align retry and refresh queue behavior.
- **Regression tests:** Browser tests across same-origin, malicious same-site sibling and cross-site contexts; form and JSON requests; valid/invalid/missing token; GET remains safe.
- **Deployment/rollback:** Verify real production tenant domains, cookie scope, HTTPS and edge headers first. Rollback only after disabling unsafe cookie auth or protecting the edge; do not rely on CORS or `X-Requested-With` alone.

### AUTH-006 — Recruitment candidate status capability has no expiry/revocation

- **Classification / severity:** Potential privacy risk; Medium; product retention policy is unknown.
- **Root cause:** Candidate access hash has no visible expiry or revoke state, while status can return interview location/URL.
- **Affected files:** `backend/recruitment/models.py:89-90,177`; `backend/recruitment/services.py:160-183`; `backend/recruitment/views.py:495-523`; recruitment frontend status/apply pages.
- **Dependent modules:** Candidate apply/status, interview scheduling, hiring/retention and email delivery.
- **Proposed code changes:** Agree retention policy; add expiry/revocation/rotation or invalidate after hiring/closure; redact meeting URLs unless necessary and only expose them for a bounded window.
- **Database impact:** Expiry/revocation fields and a data migration/backfill policy may be required.
- **API compatibility:** Old codes may expire; status response may omit meeting links outside the allowed window.
- **Frontend:** Support token replacement and expired-link recovery without leaking codes in URLs/logs.
- **Regression tests:** Expiry, revocation, rotation, post-closure, stale code, interview URL policy and constant-time token comparison.
- **Deployment/rollback:** Backfill expiration based on approved policy; communicate expiration. Rollback must preserve revocation support for compromised codes.

### AUTH-007 — Web Push subscription endpoint can cause server-side requests to caller-supplied HTTPS URLs

- **Classification / severity:** Potential SSRF; severity pending dependency and egress validation.
- **Root cause:** `notifications.push_views._valid` checks HTTPS scheme and presence/length of hostname but does not restrict host/IP ranges. `notifications.push.send` later passes stored endpoint to `pywebpush.webpush` from a worker.
- **Affected files:** `backend/notifications/push_views.py:23-27,42-55`; `backend/notifications/push.py:46-71`; subscription model and worker network policy.
- **Dependent modules:** Authenticated notification users, push test/dispatch tasks, Celery worker network egress, VAPID key handling and outbound firewall/proxy.
- **Proposed code changes:** Validate endpoints against allowed push-service hostnames or robustly reject loopback/private/link-local/reserved IPs after DNS resolution at send time, including redirects and DNS rebinding. Prefer an explicit provider host allowlist; add outbound network controls. Do not expose VAPID private key in errors/logs.
- **Database impact:** Existing stored endpoints require audit/revalidation; no schema required unless verification state is stored.
- **API compatibility:** Browsers using unrecognized push providers may be rejected; publish supported provider list.
- **Frontend:** Surface unsupported endpoint response and avoid retry loops.
- **Regression tests:** Reject localhost, private IPv4/IPv6, link-local, metadata/reserved hosts, mixed-case/encoded IPs, DNS rebinding/redirects; allow supported providers; assert no network access to disallowed host.
- **Deployment/rollback:** Apply worker egress restriction before enabling push on untrusted tenants. Rollback must not restore unrestricted egress; temporarily disable push if allowlist compatibility is uncertain.

### AUTH-008 — Health alert access may be broader than minimum-necessary policy

- **Classification / severity:** Potential privacy risk; Medium pending confirmation of approved staff roles and South Point's health-data policy.
- **Root cause:** `HealthAlertsView` accepts an optional section and defaults to active student health profiles across the tenant for any `view_health_records` or `manage_health_records` holder; response includes medications as well as alerts.
- **Affected files:** `backend/health/views.py:194-220,105-122`; role definitions/seeding in `backend/roles`; health alerts frontend.
- **Dependent modules:** Student health profiles/incidents, teacher/nurse role grants, sections/current enrollment, notification/alert workflows and audit policy.
- **Proposed code changes:** Confirm intended policy first. If broad access is not required, define dedicated medical and classroom-alert permissions, scope teachers to assigned sections, and minimize alert fields. Preserve emergency access only as a separately audited policy if needed.
- **Database impact:** None for permission/query changes; role assignments need review and possibly permission reseeding.
- **API compatibility:** Tenant-wide requests may require a section or return reduced fields; role holders may receive 403.
- **Frontend:** Ensure callers specify permitted section; avoid displaying sensitive medication details except where policy authorizes.
- **Regression tests:** Nurse/authorized role access; teacher restricted to assigned section and minimum alert fields; parent only own child's information; cross-tenant denial; audit/read access policy.
- **Deployment/rollback:** Coordinate role assignment changes and verify emergency workflows. Rollback must not broaden medical data visibility without explicit policy approval.

### AUTH-009 — Disabling ClamAV can mark uploads clean

- **Classification / severity:** Potential configuration-dependent file-scanning bypass; Medium pending live configuration validation.
- **Root cause:** `scan_file_for_malware` returns a clean result when `CLAMAV_ENABLED` is false unless `CLAMAV_FORCE_FAIL_CLOSED` is set, but the latter is not declared in checked-in settings. Production settings default ClamAV on, and the default scanner failure policy is closed.
- **Affected files:** `backend/students/antivirus.py:39-65`; `backend/config/settings.py:635-641`; callers in admissions, homework and staff leave document upload paths.
- **Dependent modules:** All malware-scanned upload endpoints, ClamAV service/container, environment configuration and file-serving/download controls.
- **Proposed code changes:** Enforce scanner-required behavior outside DEBUG/test; reject or quarantine uploads when scanning is disabled or unavailable. Keep development bypass explicitly development-only. Audit every caller for consistent handling of `clean/status/error`.
- **Database impact:** No schema required unless quarantine/status records are added to callers that currently store files synchronously.
- **API compatibility:** Uploads may return 503 when scanning is unavailable/disabled instead of succeeding.
- **Frontend:** Show retry/support state; do not report an upload as accepted until a clean scan is confirmed.
- **Regression tests:** All callers under disabled scanner, scanner timeout, refusal, malformed response, infected response, and successful clean scan; production settings must never turn disabled scanning into clean.
- **Deployment/rollback:** Verify ClamAV health and readiness before enabling upload traffic. Rollback may disable the upload feature; it must not restore fail-open production acceptance.

### CORE-001 — XLSX import expands data before enforcing the row cap

- **Classification / severity:** Potential availability risk; Medium. Source behavior is confirmed; runtime resource impact is untested.
- **Root cause:** `read_rows` materializes workbook rows before checking the 5,000-row limit, with only a compressed upload-size cap.
- **Affected files:** `backend/core/bulk_import.py:45-87`; import entry point `backend/core/import_views.py:50-72`.
- **Dependent modules:** Student, staff, fee importers; multipart upload handling; deployment request-size limits.
- **Proposed code changes:** Enforce worksheet/expanded-XML limits while reading, stream rows where possible, and normalize parser exceptions to bounded 400 responses.
- **Database impact:** None expected.
- **API compatibility:** Oversized/malformed workbooks may be rejected earlier with a stable client error.
- **Frontend:** Display the validation error and retain the file-retry path.
- **Regression tests:** Synthetic highly-compressed/oversized XLSX, row-cap boundary, malformed archive and parser-exception response; assert memory/row processing is bounded.
- **Deployment/rollback:** Align application limits with proxy upload limits. Roll back only to a version retaining the existing compressed-size cap; avoid removing all processing bounds.

### CORE-002 — Repeated opening-fee import may create duplicate StudentFee rows

- **Classification / severity:** Potential financial-integrity risk; Medium pending product confirmation that same student/head/year rows cannot represent valid installments.
- **Root cause:** Duplicate checks cover rows within one file only; each confirmed row calls `assign_student_fee`, which creates a new row and has no uniqueness constraint/idempotency key.
- **Affected files:** `backend/fees/bulk_import.py:31,61-64,82-88`; `backend/fees/services.py:282-319`; `backend/fees/models.py:186-191`; caller `backend/core/import_views.py:50-72`.
- **Dependent modules:** Core import UI/API, fee structure and installment policy, student fee statements, payment allocation and reporting.
- **Proposed code changes:** First confirm installment semantics. If this import represents a unique opening balance, add existing-row duplicate detection and a concurrency-safe idempotency key/constraint scoped to the intended business key without blocking legitimate installments.
- **Database impact:** A constraint or import-receipt/idempotency table may be required after duplicate-data audit and remediation plan.
- **API compatibility:** Reuploads may return row-specific duplicate conflicts instead of creating additional payable rows.
- **Frontend:** Show which rows were already imported and provide a safe retry outcome.
- **Regression tests:** Same file twice, overlapping partial reupload, two concurrent confirmations, and valid distinct installments; verify payment totals and rollback on mixed invalid input.
- **Deployment/rollback:** Audit existing duplicate rows before adding constraints. Roll out after defining a reconciliation procedure; rollback must not silently duplicate existing balances.

## Shared remediation dependencies

| Shared component | Findings/fixes depending on it | Main affected areas |
|---|---|---|
| Authentication and DRF permission layer | AUTH-003, DB-001, R-003; AUTH-002 issuance authorization | All tenant APIs and both React clients |
| Global identity lifecycle | MT-005, DB-001 | Students, staff, families, profiles, accounts, role assignment |
| Credential lifecycle/crypto storage | AUTH-002, AUTH-003 | Student/staff/family activation, account model, frontend distribution |
| Admission capability contract and edge logging | AUTH-004 | Admissions UI/API, Nginx/CDN/WAF/log shipping |
| Role permission constants/seeding and `HasPermission` | AUTH-005, DB-001, AUTH-002 | Role setup and all RBAC-protected endpoints |
| Fee state/locking services | FIN-001 | Fees, online gateway settlement, reports/receipts |
| Expense lifecycle authorization | FIN-002, FIN-003 | Expenses, cashbook reports, finance roles and React expense screens |
| Cookie/CSRF contract | R-003 | Tenant and platform Axios clients, API middleware/authentication, proxy domains |
| Celery worker egress and task dispatch | AUTH-007 and tenant-isolation tasks | Notifications, push workers, network controls |
| Audience/recipient resolution | AUTH-008, announcement delivery, PTM-001 | Health, announcements, PTM, families, students, role policy |
| Upload scanning policy | AUTH-009 | Admissions, homework, staff uploads, ClamAV configuration |
| Gate-pass state machine | FO-001, FO-002 | Front office API, gate UI, student safety records, role permissions |
| Import processing and fee idempotency | CORE-001, CORE-002 | Core import API, student/staff/fee importers, fee ledgers and payment reporting |

## Recommended implementation order

1. **Containment and confirmation:** preserve evidence/log retention appropriately; verify live deployment topology and assess whether capability/password exposures are active. Do not perform destructive probes.
2. **MT-005 identity safety:** remove tenant-triggered global user deletion first; add cross-schema regression coverage before other identity refactors.
3. **AUTH-002 + AUTH-003 credentials:** stop broad secret disclosure and enforce backend temporary-password restriction; coordinate the shared auth/credential lifecycle and frontend release.
4. **AUTH-005 + DB-001 RBAC:** establish role semantics and assignment inventory, fix central query paths and method-level admission permissions, then audit every endpoint consumer.
5. **AUTH-004 token/log handling:** redact edge logs, then remove legacy token inputs and update the public applicant flow; rotate capabilities if exposure is plausible.
6. **AUTH-001 public oracle:** remove password checking and update signup flow.
7. **FIN-001 financial locking:** agree fee adjustment semantics, add PostgreSQL concurrency tests, then ship shared lock behavior.
8. **FIN-002 expense authorization:** close the record-role status bypass before making other financial report or account-detail changes; then validate cashbook/report consistency.
9. **R-003 CSRF:** validate production origins/domains and implement a coordinated backend + both-client change with browser tests.
10. **AUTH-006 candidate lifecycle:** approve retention/product policy, then schema/API/frontend changes and backfill.
11. **AUTH-007 push SSRF:** restrict worker egress and endpoint destinations before enabling or expanding push delivery.
12. **AUTH-008/AUTH-009/PTM-001 policy and configuration:** confirm minimum-necessary health roles and live scanner configuration; then align PTM read scoping with booking policy. These can proceed independently after permission and product policy decisions.
13. **FO-001/FO-002 gate-pass integrity:** prevent direct status writes, then make state transitions transactional and race-safe; validate the role and gate UI workflows before release.

Each change needs a feature flag or staged rollout where compatibility allows, monitoring for denied requests/task failures, a documented rollback that does not restore the unsafe authorization/data path, and a separate approval before implementation. This blueprint is not deployment authorization.
# ATT-001 — Attendance lock input uses truthiness coercion (Potential, Low)

- **Root cause:** `AttendanceSessionViewSet.lock` assigns `bool(request.data.get("is_locked", True))`; non-empty string `"false"` becomes true (`backend/attendance/views.py:239-243`).
- **Affected files:** `backend/attendance/views.py`; attendance lock clients in tenant frontend (not yet traced).
- **Dependent modules:** Role permission `lock_attendance`, audit log, attendance edit workflow and reporting.
- **Proposed change:** Validate `is_locked` through a BooleanField serializer and reject malformed values; decide whether omission means lock or reject.
- **Database impact:** None expected.
- **API compatibility:** Valid JSON booleans remain compatible; clients sending strings/numbers receive validation errors or need adjustment.
- **Frontend:** Verify the lock UI submits a JSON boolean and checks validation errors.
- **Regression tests:** True locks, false unlocks; strings, integers, null and omitted value follow documented policy; unauthorized user remains denied.
- **Deployment/rollback:** Application-only release; monitor 400 responses and lock/unlock audit events. Roll back application change if valid clients are unexpectedly rejected.
- **Status:** Potential source issue; runtime exploitability and whether any client sends strings are unverified.

# COURSE-001 — Grading role can mutate assignment definitions (Potential, Medium, policy-dependent)

- **Root cause:** `AssignmentViewSet.get_permissions` applies `grade_assignment` to all non-list/retrieve/create actions, including update, partial update and destroy (`backend/course_content/views.py:364-369`). `AssignmentSerializer` exposes writable assignment fields (`backend/course_content/serializers.py:134-160`).
- **Affected files:** `backend/course_content/views.py`, `serializers.py`; role permission catalog/seed; assignment UI frontend, not yet traced.
- **Dependent modules:** Assignment submissions (cascade delete), course content targeting, notifications if any downstream consumers, audit logging and role management.
- **Proposed code change:** Add distinct assignment edit/delete permission(s); retain `grade_assignment` only for grade action; ensure list/retrieve authorization policy remains explicit.
- **Database impact:** None for permission split; deletion continues cascading to associated submissions unless product chooses archival semantics.
- **API compatibility:** Existing users granted only `grade_assignment` lose generic assignment edits/deletes unless additionally granted explicit permissions.
- **Frontend changes:** Hide/disable assignment edit/delete actions by the new permission and surface 403 errors; frontend review remains pending.
- **Regression tests:** Grader can grade but cannot mutate/delete definition; manager with explicit permission can; owner/superuser policy; verify related submissions remain under documented deletion policy.
- **Deployment/rollback:** Seed new permissions and grants before application release, coordinate frontend rollout, then monitor 403s. Roll back permission mapping/UI if legitimate workflows are blocked.
- **Status:** Potential source issue pending policy confirmation; no runtime exploitability claim.

# INV-001 — Low-stock alert recipient query omits UserRole.is_active check (Confirmed source defect, Low)

- **Classification:** Confirmed source defect; an extension of DB-001 in inventory notifications.
- **Root cause:** `alert_recipients()` in `backend/inventory/alerts.py:36-39` filters `UserRole` rows by permission and owner role, but omits `is_active=True`. Although active accounts are filtered at the `User` level, a deactivated role holder still receives low-stock in-app notifications and email queue entries.
- **Affected files:** `backend/inventory/alerts.py:31-45`.
- **Dependent modules:** `notifications.services` (`notify`, `queue_email`), `roles.models.UserRole`, low-stock threshold monitoring.
- **Proposed code change:** Add `is_active=True` to the `UserRole.objects.filter(...)` query in `backend/inventory/alerts.py:36-39`.
- **Database impact:** None.
- **API compatibility:** None; fully backward-compatible.
- **Frontend changes:** None.
- **Regression tests:** Add test case with a user holding `UserRole(is_active=False)` for `receive_stock` / `manage_inventory_items`; assert that `alert_recipients()` returns empty and no notification/email is queued when stock dips below the reorder level.
- **Deployment/rollback:** Normal application release.
- **Status:** Confirmed source defect; Low severity.

# LIB-001 — Inactive role assignment in library permissions (Confirmed source defect, Low)

- **Classification:** Confirmed source defect; an extension of DB-001 in library views.
- **Root cause:** `LibraryBaseViewSet.get_permissions()` enforces permissions via `roles.permissions.HasPermission`. Because `roles.cache.get_user_permission_codenames()` does not filter `UserRole.is_active=True`, deactivated role holders continue to retain permissions until cache invalidation.
- **Affected files:** `backend/library/views.py:27-42`; `backend/roles/cache.py:37-45`.
- **Dependent modules:** `roles.models.UserRole`, `roles.permissions.HasPermission`, library circulation desk operations.
- **Proposed code change:** Filter `is_active=True` in `roles.cache` and `roles.permissions` as part of the core DB-001 remediation.
- **Database impact:** None.
- **API compatibility:** Deactivated role holders will now correctly receive HTTP 403 Forbidden.
- **Frontend changes:** None.
- **Regression tests:** Add test case with a user holding `UserRole(is_active=False)` for library permissions; assert that requests to `/api/library/*` return 403 Forbidden.
- **Deployment/rollback:** Normal application release.
- **Status:** Confirmed source defect; Low severity.

# LIB-002 — Tenant-wide library loan and fine visibility for view_library holders (Potential, Low, policy-dependent)

- **Classification:** Potential vulnerability / least-privilege scoping concern; source behavior confirmed, exploitability depends on role assignment policy.
- **Root cause:** `LoanViewSet` and `FineViewSet` require `view_library` for read operations. There is no member-scoped self-service endpoint (e.g., `/api/library/my-loans/` or `/api/library/my-fines/`). If `view_library` were granted to teachers or students to allow checking library holdings or their own borrowed books, they would gain read access to all loans, borrower identities, overdue statuses, and fines school-wide.
- **Affected files:** `backend/library/views.py:126-174`, `188-245`; `backend/library/urls.py`.
- **Dependent modules:** Student portal, staff portal, library borrowing workflows, role permissions.
- **Proposed code change:** Introduce dedicated self-service endpoints (e.g., `/api/library/loans/mine/` and `/api/library/fines/mine/`) scoped to `request.user`'s student or staff profile, allowing students and staff to view their own loans and fines without requiring tenant-wide `view_library`.
- **Database impact:** None.
- **API compatibility:** Existing endpoints remain unchanged; new self-service routes added.
- **Frontend changes:** Point student and staff dashboard library pages to `/api/library/loans/mine/` instead of `/api/library/loans/`.
- **Regression tests:** Assert that students and staff can query only their own loans and fines on self-service endpoints and cannot access school-wide loan lists without `view_library`.
- **Deployment/rollback:** Normal application release.
- **Status:** Potential policy-dependent scoping concern; Low severity.

# PAY-001 — Inactive role assignment in payroll permissions (Confirmed source defect, Low)

- **Classification:** Confirmed source defect; an extension of DB-001 in payroll views.
- **Root cause:** `PayrollBaseViewSet` (`backend/payroll/views.py:16-35`) and `RunBase` (`backend/payroll/run_views.py:16-35`) enforce permissions (`view_payroll`, `manage_salary_structures`, `run_payroll`, `approve_payroll`, `record_payroll_payment`) via `roles.permissions.HasPermission`. Because `roles.cache.get_user_permission_codenames()` does not filter `UserRole.is_active=True`, deactivated role holders continue to retain permissions until cache invalidation.
- **Affected files:** `backend/payroll/views.py:16-35`; `backend/payroll/run_views.py:16-35`; `backend/roles/cache.py:37-45`.
- **Dependent modules:** `roles.models.UserRole`, `roles.permissions.HasPermission`, payroll disbursement operations.
- **Proposed code change:** Filter `is_active=True` in `roles.cache` and `roles.permissions` as part of the core DB-001 remediation.
- **Database impact:** None.
- **API compatibility:** Deactivated role holders will now correctly receive HTTP 403 Forbidden.
- **Frontend changes:** None.
- **Regression tests:** Add test case with a user holding `UserRole(is_active=False)` for payroll permissions; assert that requests to `/api/payroll/*` return 403 Forbidden.
- **Deployment/rollback:** Normal application release.
- **Status:** Confirmed source defect; Low severity.

# PAY-002 — Mutable dual-control maker-checker policy without privileged guard or audit trail (Potential, Medium, policy-dependent)

- **Classification:** Potential operational vulnerability / separation of duties risk; source behavior confirmed, exploitability depends on tenant configuration and role assignment.
- **Root cause:** `PayrollSettings.require_separate_approver` defaults to `True`, which prevents the preparer of a payroll run from self-approving it (`backend/payroll/services.py:440-442`). However, `PayrollSettingsView.patch()` (`backend/payroll/views.py:188-211`) allows any user holding `manage_salary_structures` to set `require_separate_approver=False`. If a single privileged user holds both `run_payroll` and `approve_payroll` (or is an organization owner), they can toggle off this setting, calculate a run, and self-approve monthly disbursements without independent verification or dedicated audit event emission.
- **Affected files:** `backend/payroll/views.py:188-211`; `backend/payroll/serializers.py:126-138`; `backend/payroll/services.py:438-444`.
- **Dependent modules:** `payroll.models.PayrollSettings`, `audit_logs`, tenant administrative settings.
- **Proposed code change:** Require tenant owner role or a dedicated `configure_payroll_policy` permission to alter `require_separate_approver`; emit an explicit high-priority audit log entry whenever maker-checker enforcement is toggled; consider enforcing `require_separate_approver=True` permanently for multi-user school tiers.
- **Database impact:** None.
- **API compatibility:** Non-owner users with only `manage_salary_structures` will receive 403 when attempting to toggle `require_separate_approver`.
- **Frontend changes:** Disable the "Require separate approver" toggle for non-owner users in `tenant_frontend/src/app/dashboard/payroll/setup/page.tsx`.
- **Regression tests:** Assert that only authorized users can toggle maker-checker settings, verify that audit log records are created upon change, and assert that self-approval is rejected when enabled.
- **Deployment/rollback:** Normal application release.
- **Status:** Potential policy-dependent operational risk; Medium severity.

# QB-001 — Inactive role assignment in question bank permissions (Confirmed source defect, Low)

- **Classification:** Confirmed source defect; an extension of DB-001 in question bank views.
- **Root cause:** `SetupViewSet` (`backend/question_bank/views.py:48-50`), `QuestionViewSet` (`backend/question_bank/views.py:113`), `PaperViewSet` (`backend/question_bank/paper_views.py:46-52`), and `DraftChildViewSet` (`backend/question_bank/paper_views.py:221-222`) enforce permissions via `roles.permissions.HasPermission` and `HasAnyPermission`. Because `roles.cache.get_user_permission_codenames()` does not filter `UserRole.is_active=True`, deactivated role holders continue to retain permissions until cache invalidation.
- **Affected files:** `backend/question_bank/views.py:48-50,113`; `backend/question_bank/paper_views.py:46-52,221-222`; `backend/roles/cache.py:37-45`.
- **Dependent modules:** `roles.models.UserRole`, `roles.permissions.HasPermission`, examination paper preparation workflows.
- **Proposed code change:** Filter `is_active=True` in `roles.cache` and `roles.permissions` as part of the core DB-001 remediation.
- **Database impact:** None.
- **API compatibility:** Deactivated role holders will now correctly receive HTTP 403 Forbidden.
- **Frontend changes:** None.
- **Regression tests:** Add test case with a user holding `UserRole(is_active=False)` for question bank permissions; assert that requests to `/api/question-bank/*` return 403 Forbidden.
- **Deployment/rollback:** Normal application release.
- **Status:** Confirmed source defect; Low severity.

# QB-002 — Missing image and media attachment support in question authoring (Functional limitation, Low)

- **Classification:** Missing implementation / Functional capability gap.
- **Root cause:** `Question.body` is a plain TextField and `Question.options` is a JSONField of strings (`backend/question_bank/models.py:104,106`). There is no model or serializer support for attaching images, geometric diagrams, or mathematical formula assets.
- **Affected files:** `backend/question_bank/models.py`; `backend/question_bank/serializers.py`; `tenant_frontend/src/types/QuestionBank.ts`.
- **Dependent modules:** Question editor, printable papers, answer keys.
- **Proposed code change:** Create a `QuestionAttachment` model with tenant media storage, ClamAV antivirus scanning, and size bounds; reference attachment IDs within question body and options.
- **Database impact:** New model and migration.
- **API compatibility:** Non-breaking addition of attachment upload and reference endpoints.
- **Frontend changes:** Add image upload dropzone to `QuestionEditor.tsx`.
- **Regression tests:** Verify malware scan enforcement, image upload bounds, and multi-tenant file privacy.
- **Deployment/rollback:** Schema migration and application release.
- **Status:** Missing implementation; Low severity.

# QB-003 — Missing bulk question import API (Functional limitation, Low)

- **Classification:** Missing implementation / Administrative workflow gap.
- **Root cause:** `QuestionViewSet` does not expose an import endpoint (`/api/question-bank/questions/import/`). Questions can only be created individually via POST requests.
- **Affected files:** `backend/question_bank/views.py`; `backend/question_bank/services.py`; `backend/question_bank/urls.py`.
- **Dependent modules:** Question bank management, onboarding, curriculum migration.
- **Proposed code change:** Implement a transactional bulk import endpoint accepting CSV or Excel formats, running each row through `check_content` and checking `content_hash` duplicates.
- **Database impact:** None.
- **API compatibility:** New endpoint `/api/question-bank/questions/import/` added.
- **Frontend changes:** Add "Import Questions" dialog with template download in `tenant_frontend/src/app/dashboard/question-bank/page.tsx`.
- **Regression tests:** Test valid bulk imports, malformed file rejections, partial rollback safety, and duplicate detection.
- **Deployment/rollback:** Normal application release.
- **Status:** Missing implementation; Low severity.

# QB-004 — Paper release promotion is evaluated lazily without a scheduled Celery Beat task (Potential, Low)

- **Classification:** Potential operational delay / Background task gap.
- **Root cause:** `promote_due_releases()` (`backend/question_bank/paper_services.py:64-70`) updates `APPROVED` papers whose `release_at <= timezone.now()` to `RELEASED`. However, this function is only invoked when `visible_papers()` is evaluated during an incoming HTTP request. In the absence of user requests, scheduled papers remain in `APPROVED` status past their scheduled release time, delaying teacher notifications.
- **Affected files:** `backend/question_bank/paper_services.py:64-70`; `backend/question_bank/tasks.py` (to be created).
- **Dependent modules:** Celery Beat, notification dispatch, teacher paper access.
- **Proposed code change:** Create a periodic Celery Beat task (e.g. `promote_question_paper_releases` running every 5 minutes across active tenant schemas) that invokes `promote_due_releases()` and dispatches release notices.
- **Database impact:** None.
- **API compatibility:** Backward-compatible; papers transition to RELEASED autonomously.
- **Frontend changes:** None.
- **Regression tests:** Assert that the task iterates tenant schemas, promotes due papers, and dispatches in-app notifications to subject teachers without requiring HTTP requests.
- **Deployment/rollback:** Normal application release; register task in Celery Beat schedule.
- **Status:** Potential operational gap; Low severity.

# TT-001 — Inactive role assignment in timetable permissions and owner check (Confirmed source defect, Low)

- **Classification:** Confirmed source defect; an extension of DB-001 in timetable views and services.
- **Root cause:** Views enforce permissions via `roles.permissions.HasPermission`, and `services.is_owner(request)` queries `UserRole.objects.filter(user=request.user, role__slug="owner").exists()` without filtering `is_active=True`. Under DB-001, deactivated role assignments still contribute permissions and grant owner bypasses until cache invalidation.
- **Affected files:** `backend/timetable/views.py:27-142`; `backend/timetable/services.py:32-35`; `backend/roles/cache.py:37-45`.
- **Dependent modules:** `roles.models.UserRole`, `roles.permissions.HasPermission`, timetable scheduling and section access control.
- **Proposed code change:** Add `is_active=True` filter to `services.is_owner()`, and filter `is_active=True` in `roles.cache` and `roles.permissions` as part of the core DB-001 remediation.
- **Database impact:** None.
- **API compatibility:** Deactivated role holders will now correctly receive HTTP 403 Forbidden.
- **Frontend changes:** None.
- **Regression tests:** Add test case with a user holding `UserRole(role__slug="owner", is_active=False)` or deactivated timetable permissions; assert that access is denied with 403 Forbidden.
- **Deployment/rollback:** Normal application release.
- **Status:** Confirmed source defect; Low severity.

# TT-002 — Missing Public Schema Defense-in-Depth Guard in views (Defense-in-depth, Low)

- **Classification:** Defense-in-depth architectural consistency gap.
- **Root cause:** ViewSets and APIViews in `backend/timetable/views.py` inherit standard DRF classes directly without inheriting `TenantOnlyMixin` or asserting `connection.schema_name != "public"`. Although `config/public_urls.py` omits timetable routes, views lack an explicit internal schema check if public URL routing changes.
- **Affected files:** `backend/timetable/views.py:27-320`.
- **Dependent modules:** DRF router dispatch, public schema router fallbacks.
- **Proposed code change:** Add `TenantOnlyMixin` to `PeriodViewSet`, `RoomViewSet`, `TimetableEntryViewSet`, `TimetableSubstitutionViewSet`, `SectionTimetableView`, `InstructorTimetableView`, and `MyTimetableView`.
- **Database impact:** None.
- **API compatibility:** None; public requests will raise 404/403 as expected.
- **Frontend changes:** None.
- **Regression tests:** Assert that requests dispatched when `connection.schema_name == "public"` return 404 Not Found or 403 Forbidden.
- **Deployment/rollback:** Normal application release.
- **Status:** Defense-in-depth improvement; Low severity.

# TT-003 — Period chronological overlap validation gap (Data integrity, Low)

- **Classification:** Data integrity / Validation gap.
- **Root cause:** `Period` enforces `unique_together = ("academic_year", "order")` at the database level, but `PeriodSerializer` and `Period.clean()` do not validate that `start_time < end_time` or that consecutive periods do not overlap chronologically.
- **Affected files:** `backend/timetable/models.py:23-44`; `backend/timetable/serializers.py:12-25`.
- **Dependent modules:** Timetable grid rendering, attendance session time tracking.
- **Proposed code change:** Add validation in `PeriodSerializer` asserting `start_time < end_time`, and query existing periods in the same academic year to verify that `(start_time < existing.end_time and end_time > existing.start_time)` does not occur for distinct period orders.
- **Database impact:** None (or optional PostgreSQL exclusion constraint using btree_gist).
- **API compatibility:** Non-breaking; rejects chronologically invalid period definitions with HTTP 400.
- **Frontend changes:** Add client-side validation in period configuration modal.
- **Regression tests:** Test that creating a period with `start_time >= end_time` or creating overlapping period intervals returns HTTP 400.
- **Deployment/rollback:** Normal application release.
- **Status:** Data integrity gap; Low severity.

# TT-004 — Room capacity validation omitted against section enrollment (Functional limitation, Low)

- **Classification:** Functional limitation / Advisory warning gap.
- **Root cause:** `Room.capacity` is tracked as an integer in the data model, but `validate_timetable_entry()` does not validate `room.capacity` against `section.capacity` or current enrolled student count.
- **Affected files:** `backend/timetable/models.py:53-62`; `backend/timetable/services.py:90-135`; `backend/timetable/serializers.py:44-90`.
- **Dependent modules:** Room management, student enrollment, classroom allocation.
- **Proposed code change:** Add a check in `TimetableEntryCreateUpdateSerializer` or an advisory warning header/response field when `section.enrollments.filter(is_current=True).count() > room.capacity`.
- **Database impact:** None.
- **API compatibility:** Can be implemented as a configurable warning or validation error.
- **Frontend changes:** Surface a visual badge or alert in timetable editor when room capacity is exceeded.
- **Regression tests:** Test room capacity verification against enrolled student counts.
- **Deployment/rollback:** Normal application release.
- **Status:** Functional limitation; Low severity.

# TT-005 — Substitution cross-date conflict check gap for substitute teacher (Operational risk, Low)

- **Classification:** Operational scheduling race / Double-booking risk.
- **Root cause:** `validate_substitution()` checks whether the substitute instructor has a regular recurring timetable entry on that day and period, but omits checking whether the substitute has already been assigned to *another substitution* on that exact calendar date and period.
- **Affected files:** `backend/timetable/services.py:186-213`.
- **Dependent modules:** Substitution management, teacher availability tracking.
- **Proposed code change:** In `validate_substitution()`, add a query checking `TimetableSubstitution.objects.filter(date=date, timetable_entry__period=timetable_entry.period, substitute_instructor=substitute_instructor).exists()`, raising `ValidationError({"substitute_instructor": ["This instructor is already assigned as a substitute for another class during this period."]})`.
- **Database impact:** None.
- **API compatibility:** Rejects double-booked substitute assignments with HTTP 400.
- **Frontend changes:** Display descriptive error when substitute teacher is already booked.
- **Regression tests:** Add test assigning a substitute instructor to two different timetable entries on the same date and period; assert second assignment returns HTTP 400.
- **Deployment/rollback:** Normal application release.
- **Status:** Operational risk; Low severity.

# TR-001 — Inactive role assignment in transport permissions (Confirmed source defect, Low)

- **Classification:** Confirmed source defect; an extension of DB-001 in transport views.
- **Root cause:** Views enforce permissions via `roles.permissions.HasPermission` (`backend/transport/views.py:55,215`). Because `roles.cache.get_user_permission_codenames()` does not filter `UserRole.is_active=True`, deactivated role holders continue to retain transport permissions (`view_transport`, `manage_transport`, `assign_transport`, `bill_transport`) until cache invalidation.
- **Affected files:** `backend/transport/views.py:55,215`; `backend/roles/cache.py:37-45`.
- **Dependent modules:** `roles.models.UserRole`, `roles.permissions.HasPermission`, transport operations and billing.
- **Proposed code change:** Filter `is_active=True` in `roles.cache` and `roles.permissions.HasPermission` as part of the unified DB-001 remediation.
- **Database impact:** None.
- **API compatibility:** Deactivated role holders will now correctly receive HTTP 403 Forbidden.
- **Frontend changes:** None.
- **Regression tests:** Add test case with a user holding `UserRole(is_active=False)` for transport permissions; assert that requests to `/api/transport/*` return 403 Forbidden.
- **Deployment/rollback:** Normal application release.
- **Status:** Confirmed source defect; Low severity.

# TR-002 — Lack of self-service student/parent transport endpoint (Functional limitation / Data minimization, Low)

- **Classification:** Functional limitation and data privacy scoping gap.
- **Root cause:** All read endpoints (`vehicles`, `drivers`, `routes`, `stops`, `seats`, `bills`) require `view_transport`. There is no member-scoped self-service endpoint (such as `/api/transport/my-seat/` or `/api/parent-portal/children/<uuid>/transport/`).
- **Affected files:** `backend/transport/views.py:41-57`; `backend/transport/urls.py:14-25`; `backend/parent_portal/`.
- **Dependent modules:** Student portal, parent portal, driver PII protection.
- **Proposed code change:** Introduce a dedicated self-service endpoint `/api/transport/my-seat/` (and corresponding parent-portal child route) returning only the caller's active seat, route name, stop name, pickup/drop-off times, vehicle registration, and driver name, while masking driver phone/license and excluding school-wide seat and bill lists.
- **Database impact:** None.
- **API compatibility:** Non-breaking addition of new self-service routes.
- **Frontend changes:** Display transport tile on student dashboard and parent portal linked child page.
- **Regression tests:** Assert that students and parents can query only their own active seat and receive 403 Forbidden on school-wide seat or billing endpoints.
- **Deployment/rollback:** Normal application release.
- **Status:** Functional limitation; Low severity.

# TR-003 — seats_taken capacity calculation does not filter active student status (Integrity gap / Capacity leak, Low)

- **Classification:** Data integrity gap / Capacity allocation leak.
- **Root cause:** `seats_taken(route, on=date)` in `backend/transport/services.py:28-43` queries `StudentTransport.objects.filter(route=route).exclude(end_date__lt=on)` without checking `student__status="active"`. Withdrawn or transferred students continue occupying bus capacity indefinitely until an administrator manually ends the seat via `/api/transport/seats/<id>/end/`.
- **Affected files:** `backend/transport/services.py:28-43`.
- **Dependent modules:** Route capacity planning, student enrollment lifecycle, student withdrawal workflows.
- **Proposed code change:** In `services.seats_taken()`, add filter `student__status="active"` to ensure only currently active students count against vehicle capacity:
  ```python
  seats = StudentTransport.objects.filter(route=route, student__status="active").exclude(end_date__lt=on)
  ```
- **Database impact:** None.
- **API compatibility:** Fully backward-compatible; accurately reflects true physical capacity.
- **Frontend changes:** None.
- **Regression tests:** Create an open seat for a student, update student status to "withdrawn", and assert that `seats_taken()` decrements the occupied seat count.
- **Deployment/rollback:** Normal application release.
- **Status:** Integrity gap; Low severity.

# TR-004 — Route creation/update omits active status and document expiration checks (Operational safety / Validation gap, Low)

- **Classification:** Operational validation gap / Safety compliance.
- **Root cause:** `RouteSerializer.validate()` verifies driver and helper roles and capacity constraints, but does not check whether `vehicle.is_active` or `driver.is_active` is True, nor does it check whether a driver's license or vehicle fitness/insurance has expired.
- **Affected files:** `backend/transport/serializers.py:76-94`.
- **Dependent modules:** Fleet management, crew dispatch, safety compliance.
- **Proposed code change:** In `RouteSerializer.validate()`, check that `vehicle.is_active` and `driver.is_active` are True when assigned to an active route. Add advisory warnings or validation if driver license or vehicle fitness has expired.
- **Database impact:** None.
- **API compatibility:** Rejects assigning inactive or expired vehicles/drivers with HTTP 400.
- **Frontend changes:** Surface clear validation errors in route creation dialog when inactive/expired crew or vehicles are selected.
- **Regression tests:** Test that assigning an inactive driver or vehicle to an active route returns HTTP 400.
- **Deployment/rollback:** Normal application release.
- **Status:** Operational safety gap; Low severity.

# TR-005 — Lack of automated Celery Beat tasks for monthly billing and document expiration alerts (Operational gap, Informational)

- **Classification:** Operational automation gap.
- **Root cause:** Monthly billing runs (`services.bill_month`) and document expiration tracking (`services.expiring_documents`) depend entirely on on-demand administrative HTTP requests. No scheduled Celery Beat task exists to run monthly billing automatically or alert operators of upcoming document expirations.
- **Affected files:** `backend/transport/services.py:132-225`; `backend/config/celery.py`.
- **Dependent modules:** Celery Beat, notification dispatch, billing automation.
- **Proposed code change:** Create periodic Celery Beat tasks: (1) `auto_bill_transport_month` running on the 1st of each month across tenant schemas, and (2) `check_expiring_transport_documents` running weekly to dispatch in-app notifications to users holding `manage_transport`.
- **Database impact:** None.
- **API compatibility:** Backward-compatible; manual execution endpoints remain available.
- **Frontend changes:** None.
- **Regression tests:** Test that Celery task iterates tenant schemas, bills active students idempotently, and sends notifications for documents expiring within 30 days.
- **Deployment/rollback:** Normal application release; register tasks in Celery Beat schedule.
- **Status:** Informational / Operational automation gap.



## ACC-001 — Password change omits refresh token blacklist revocation (Confirmed source vulnerability, High)

- **Root cause:** In `backend/accounts/views.py:246-281`, `ChangePasswordView.post` updates the password and clears `needs_password_change`, but fails to call `_blacklist_all_refresh_tokens_for_user(user)` (unlike `ResetPasswordConfirmView:432`). Active refresh tokens and existing sessions on compromised devices remain valid for up to 24 hours after a password change.
- **Affected files:** `backend/accounts/views.py:246-281`.
- **Dependent modules:** `accounts.utils.jwt_cookies`, `JWTCookieAuthentication`, all authenticated API clients.
- **Proposed code changes:** Call `_blacklist_all_refresh_tokens_for_user(request.user)` immediately after `request.user.set_password(new_password)` in `ChangePasswordView.post`, and reissue fresh cookies for the current caller.
- **Database impact:** Inserts entries into `OutstandingToken` / `BlacklistedToken`.
- **API compatibility:** Fully backwards-compatible. Existing client receives fresh rotated tokens in the response.
- **Frontend changes:** None required.
- **Regression tests:** Assert that changing password immediately invalidates prior refresh tokens and causes requests with previous refresh cookies to return 401.
- **Deployment/rollback:** Normal application rollout.

## ACC-002 — Inactive user login bypass in TenantUsernameBackend (Confirmed source vulnerability, High)

- **Root cause:** In `backend/accounts/backends.py:44-58`, `TenantUsernameBackend.authenticate` verifies credentials against `local_username` or username fallback but never checks `user.is_active` or calls `user_can_authenticate(user)`. Furthermore, `is_tenant_member` in `backend/accounts/tenant_access.py:22-42` queries tenant Profile without checking whether the user is active.
- **Affected files:** `backend/accounts/backends.py:44-58`, `backend/accounts/tenant_access.py:22-42`.
- **Dependent modules:** `LoginView`, `JWTCookieAuthentication`, multi-tenant access control.
- **Proposed code changes:** Add `if not user.is_active or not self.user_can_authenticate(user): return None` to `TenantUsernameBackend.authenticate`. In `is_tenant_member`, ensure `user.is_active` is asserted.
- **Database impact:** None.
- **API compatibility:** Inactive users correctly receive 401 Unauthorized instead of valid login tokens.
- **Frontend changes:** Ensure login UI displays "Account is deactivated" when receiving inactive credentials response.
- **Regression tests:** Attempt authentication with correct password on `is_active=False` account; assert authentication is rejected with None/401.
- **Deployment/rollback:** Normal application rollout.

## ORG-001 — Unthrottled public domain enumeration oracle in CheckDomainView (Confirmed source vulnerability, Medium)

- **Root cause:** `backend/organizations/views.py:9-28` declares `CheckDomainView` with `permission_classes = [AllowAny]` but completely omits `throttle_classes` and `throttle_scope`. Unauthenticated external actors can automate dictionary-based subdomain brute-forcing to enumerate all registered tenant schools.
- **Affected files:** `backend/organizations/views.py:9-28`.
- **Dependent modules:** `tenant_frontend` registration flow.
- **Proposed code changes:** Add `throttle_classes = [ScopedRateThrottle]` and `throttle_scope = "public_domain_check"` to `CheckDomainView`. Configure appropriate rate limits in `REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']`.
- **Database impact:** Cache/Redis key increment per IP.
- **API compatibility:** Legitimate single lookups during registration are unaffected. Rapid bulk requests receive 429 Too Many Requests.
- **Frontend changes:** Gracefully handle 429 in registration subdomain availability check.
- **Regression tests:** Test rapid bursts of domain checks from single IP; assert 429 after threshold.
- **Deployment/rollback:** Normal application rollout.

## ROL-001 — Privilege escalation via system role permission mutation (Confirmed source vulnerability, High)

- **Root cause:** In `backend/roles/views.py:63-79`, `RoleViewSet.perform_update` prevents deleting or renaming system roles (`is_system=True`), but explicitly permits mutating `role.permissions`. A tenant user with `change_role` can attach arbitrary permissions to system roles or remove critical administrative permissions from the `owner` role.
- **Affected files:** `backend/roles/views.py:63-79`.
- **Dependent modules:** `roles.cache`, `HasPermission`, all tenant authorization boundaries.
- **Proposed code changes:** Block permission modifications on system roles unless initiated by system migrations, or prohibit removing permissions from `owner` and adding unauthorized permissions to default roles.
- **Database impact:** None.
- **API compatibility:** PUT/PATCH modifying permissions on `is_system=True` roles returns 400 Bad Request ("System role permissions cannot be altered").
- **Frontend changes:** Disable permission checkboxes in Role Editor when editing system roles.
- **Regression tests:** Attempt PUT/PATCH on system role permissions; assert 400. Assert custom roles remain fully mutable.
- **Deployment/rollback:** Normal application rollout.

## PROF-001 — Sensitive identity parameter mutation in MyProfileView (Confirmed source vulnerability, High)

- **Root cause:** In `backend/profiles/serializers.py:27-56`, `ProfileSerializer` defines `read_only_fields = ("id", "user_id", "email", "username", "student_id", "staff_id")`. However, `local_username` is omitted from `read_only_fields`. In `MyProfileView.patch`, any authenticated tenant user can change their `local_username`, potentially colliding with or hijacking another user's memorable login identifier.
- **Affected files:** `backend/profiles/serializers.py:27-56`.
- **Dependent modules:** `TenantUsernameBackend`, `MyProfileView`.
- **Proposed code changes:** Add `"local_username"` to `read_only_fields` in `ProfileSerializer`. `local_username` should only be assigned during initial account provisioning by administrators.
- **Database impact:** None.
- **API compatibility:** PATCH payloads attempting to supply `local_username` will have it ignored.
- **Frontend changes:** Display `local_username` as read-only in profile settings.
- **Regression tests:** PATCH `/api/profiles/my/` with new `local_username`; assert field is not changed in database.
- **Deployment/rollback:** Normal application rollout.

## STF-001 — Terminated staff member retains active User login and valid JWT sessions (Confirmed source vulnerability, Critical)

- **Root cause:** `backend/staff/views.py` `StaffMemberViewSet` does not override `perform_destroy` or `perform_update`. When a staff member is deleted via DELETE or deactivated with `is_active=False`, only the tenant `StaffMember` row is deleted/updated. The associated global `accounts.User` record (`user_id` soft-link) remains `is_active=True`, and any active JWT sessions or refresh cookies remain valid.
- **Affected files:** `backend/staff/views.py`, `backend/staff/models.py`.
- **Dependent modules:** `accounts`, `JWTCookieAuthentication`, staff portal access.
- **Proposed code changes:** Implement `perform_destroy` and deactivation hooks on `StaffMemberViewSet` that revoke associated `UserRole` mappings in the tenant, and if no other tenant memberships exist, deactivate the global `User` and blacklist all active refresh tokens.
- **Database impact:** None.
- **API compatibility:** Deactivated staff members cannot authenticate.
- **Frontend changes:** None.
- **Regression tests:** Deactivate staff member; verify that caller cannot access tenant APIs with existing JWT tokens.
- **Deployment/rollback:** Normal application rollout.

## ORG-002 — Inactive organization resolved by TenantMainMiddleware without active status verification (Architectural Defect, Low)

- **Classification:** Architectural Defect / Tenant Routing Barrier (Confirmed source defect, Low).
- **Root cause:** In `backend/organizations/models.py`, `Organization` defines `is_active = models.BooleanField(default=True)`. However, standard `django_tenants.middleware.main.TenantMainMiddleware` resolves the tenant by matching `Domain.domain` against the HTTP `Host` header and attaches the tenant to the database connection via `connection.set_tenant(tenant)` without verifying `tenant.is_active`. If an organization is marked inactive (e.g. cancelled contract, administrative suspension, or non-payment), requests to its subdomain continue resolving the schema and processing API endpoints instead of encountering an early deactivation barrier.
- **Affected files:** `backend/organizations/models.py`, `backend/config/settings.py` (middleware stack), `backend/billing/enforcement.py`.
- **Dependent modules:** `TenantMainMiddleware`, `Organization`, all tenant domain views.
- **Proposed code changes:** Implement `TenantActiveStatusMiddleware` immediately after `TenantMainMiddleware` in `MIDDLEWARE`. If `getattr(connection.tenant, "is_active", True) is False` and the request path is not an exempt public billing/re-activation route, return `JsonResponse({"error": "This institution account is currently inactive. Please contact billing support."}, status=403)`.
- **Database impact:** None.
- **API compatibility:** Inactive schools receive 403 Forbidden on all API requests. Active schools are unaffected.
- **Frontend changes:** In `tenant_frontend`, display an account deactivation / billing lock screen when receiving a 403 with deactivation error payload.
- **Regression tests:** Create an organization with `is_active=False`; assert requests to its subdomain return 403 Forbidden.
- **Deployment/rollback:** Normal application rollout; verify middleware order.

## ROL-002 — Missing direct administrative UserRole management and audit endpoints (Administrative Architecture Gap, Medium)

- **Classification:** Architectural Gap / Administrative Visibility Defect.
- **Root cause:** In `backend/roles/urls.py:1-11`, the URLConf registers only `RoleViewSet` and `PermissionListView`. There are zero endpoints to list, inspect, assign, audit, or revoke `UserRole` mappings directly for tenant users. All role assignments occur as indirect side-effects of staff or student provisioning, leaving school administrators without an API to view active/inactive role memberships or perform RBAC audits.
- **Affected files:** `backend/roles/urls.py:1-11`, `backend/roles/views.py`.
- **Dependent modules:** `roles.models.UserRole`, `accounts`, `staff`, RBAC governance.
- **Proposed code changes:** Implement `UserRoleViewSet` in `backend/roles/` registered on `/api/roles/user-roles/`, exposing `list`, `retrieve`, `create`, `destroy`, and an explicit `deactivate` action, strictly protected by `manage_roles` and tenant boundaries.
- **Database impact:** None.
- **API compatibility:** Non-breaking addition of administrative endpoints.
- **Frontend changes:** Provide user-role assignment table in Role Settings.
- **Regression tests:** Test listing, assigning, and revoking `UserRole` instances via the new API; verify tenant isolation.
- **Deployment/rollback:** Normal application rollout.

## STU-001 — Promotion reversal fee/exam record disconnect (Data Integrity Gap, Medium)

- **Root cause:** In `backend/students/views.py:320-355`, promoting students to a new academic year or reversing promotions does not atomically synchronize linked fee structures or exam registrations, allowing orphaned fee allocations.
- **Affected files:** `backend/students/views.py:320-355`, `backend/students/services.py`.
- **Dependent modules:** `fees`, `examinations`, `students`.
- **Proposed code changes:** Wrap promotion and promotion reversal in a cross-module transaction validating fee ledger status before allowing section change.
- **Database impact:** None.
- **API compatibility:** Non-breaking; returns 400 if promotion reversal conflicts with paid fees.
- **Frontend changes:** Surface warning dialog when attempting reversal on students with existing fees.
- **Regression tests:** Test promotion reversal with open/paid fee structures.
- **Deployment/rollback:** Normal application rollout.

## STU-002 — Unthrottled bulk account provisioning in PortalActivationView (Resource Exhaustion / Abuse, Medium)

- **Root cause:** In `backend/students/views.py:145-180`, `PortalActivationView` provisions user accounts in bulk without rate limiting or Celery background delegation.
- **Affected files:** `backend/students/views.py:145-180`.
- **Dependent modules:** `accounts`, `students`, Celery workers.
- **Proposed code changes:** Add `ScopedRateThrottle` and delegate bulk user provisioning exceeding 25 accounts to Celery tasks.
- **Database impact:** None.
- **API compatibility:** Returns 202 Accepted with task ID for bulk operations.
- **Frontend changes:** Poll task status during bulk activation.
- **Regression tests:** Test activation exceeding batch threshold; verify Celery delegation.
- **Deployment/rollback:** Normal application rollout.

## PAR-001 — Unthrottled online fee payment order generation in ChildPayFeeView (Resource Risk / Gateway Abuse, Medium)

- **Root cause:** In `backend/parent_portal/views.py:404-445`, `ChildPayFeeView` creates Razorpay payment orders upon request without rate limiting, allowing automated creation of thousands of pending gateway orders.
- **Affected files:** `backend/parent_portal/views.py:404-445`.
- **Dependent modules:** `fees`, `payments`, payment gateways.
- **Proposed code changes:** Add rate throttling and reuse existing non-expired pending orders for the same student fee item within a 15-minute window.
- **Database impact:** Index lookup on pending orders.
- **API compatibility:** Returns existing active order rather than generating duplicate orders.
- **Frontend changes:** Handle reused active orders gracefully.
- **Regression tests:** Test rapid consecutive order creation; assert identical active order returned.
- **Deployment/rollback:** Normal application rollout.

## BIL-001 — Unconstrained cycle parameter in PayNowView (Financial State Validation Gap, Medium)

- **Root cause:** In `backend/billing/school_views.py:165-185`, `PayNowView` accepts a `cycle` query/body parameter without strict validation against the organization's subscription plan intervals.
- **Affected files:** `backend/billing/school_views.py:165-185`.
- **Dependent modules:** `billing`, subscription enforcement.
- **Proposed code changes:** Validate `cycle` strictly against allowed enum choices (`monthly`, `quarterly`, `annual`) and verify amount calculation against database pricing models.
- **Database impact:** None.
- **API compatibility:** Rejects invalid cycles with 400 Bad Request.
- **Frontend changes:** Ensure plan selection UI passes valid cycles.
- **Regression tests:** Test invalid cycle values; assert 400 Bad Request.
- **Deployment/rollback:** Normal application rollout.

## FEE-001 — Missing automated expiration reaper for stale OnlinePaymentOrder rows (Operational Hygiene, Medium)

- **Root cause:** In `backend/fees/services.py:750-785`, `OnlinePaymentOrder` rows created for payment gateway checkouts remain indefinitely in `PENDING` status if abandoned by users.
- **Affected files:** `backend/fees/services.py:750-785`, `backend/fees/tasks.py`.
- **Dependent modules:** `fees`, Celery Beat.
- **Proposed code changes:** Create a periodic Celery Beat task `reap_expired_payment_orders` that marks orders older than 24 hours as `EXPIRED`.
- **Database impact:** None.
- **API compatibility:** None.
- **Frontend changes:** None.
- **Regression tests:** Test task transitions pending orders older than threshold to `EXPIRED`.
- **Deployment/rollback:** Normal application rollout; schedule in Celery Beat.

## EXAM-001 — Concurrency race in exam sitting room allocation (Concurrency Race, Medium)

- **Root cause:** In `backend/examinations/allocation_views.py:45`, `ExamSittingViewSet.allocate_rooms` queries desk availability and assigns rooms without table or row-level locking (`select_for_update`), permitting concurrent requests to double-book desks.
- **Affected files:** `backend/examinations/allocation_views.py:45`, `backend/examinations/services.py`.
- **Dependent modules:** `examinations`, classroom allocation.
- **Proposed code changes:** Wrap allocation in `transaction.atomic()` with `select_for_update()` on room desks, or enforce database unique constraints on `(exam_sitting, room, desk_number)`.
- **Database impact:** Unique constraint or index.
- **API compatibility:** Concurrency conflicts return 409 Conflict.
- **Frontend changes:** Handle allocation conflicts with user-friendly retry prompt.
- **Regression tests:** Simulate concurrent room allocation requests; assert no duplicate seat bookings.
- **Deployment/rollback:** Normal application rollout.

## FAM-001 — Orphan parent accounts retain portal access upon student link deletion (Identity Hygiene, Low)

- **Root cause:** In `backend/families/views.py:80-95`, deleting a parent-student link does not check if the parent has remaining active student relationships; parents with zero linked children continue to authenticate into the parent portal.
- **Affected files:** `backend/families/views.py:80-95`, `backend/parent_portal/views.py`.
- **Dependent modules:** `families`, `parent_portal`.
- **Proposed code changes:** In parent portal views, assert that `get_children_for_parent(user)` returns at least one active student, returning 403 Forbidden if no active linked children exist.
- **Database impact:** None.
- **API compatibility:** Parents with zero children receive 403 Forbidden.
- **Frontend changes:** Display "No active student enrollments found" on parent portal.
- **Regression tests:** Remove student link; verify parent is blocked from portal endpoints.
- **Deployment/rollback:** Normal application rollout.

## PMT-001 — Unrestricted transaction state probing on GET /api/payments/verify/ (Information Leak / State Probing, Low)

- **Root cause:** In `backend/payments/views.py:104-140`, `VerifyPaymentView` allows arbitrary GET requests with order ID parameters to probe payment state without rate limiting or authentication. (Note: Disambiguated from payroll historical alias `PAY-001`).
- **Affected files:** `backend/payments/views.py:104-140`.
- **Dependent modules:** `payments`, public checkout.
- **Proposed code changes:** Add scoped rate limiting (`ScopedRateThrottle`) and require session signature or CSRF token for verification queries.
- **Database impact:** None.
- **API compatibility:** Rate limits automated scanners with 429 Too Many Requests.
- **Frontend changes:** None.
- **Regression tests:** Test rapid consecutive probing requests; assert 429 Too Many Requests.
- **Deployment/rollback:** Normal application rollout.

## PROF-002 — Cross-schema Organization mutation in InstitutionProfileView without atomic transaction (Architectural Gap, Low)

- **Classification:** Architectural Inconsistency / Cross-Schema Mutation Code Smell (Low / Informational).
- **Technical Analysis & Concurrency Evaluation:**
  - *Soft-link Immutability:* `organization_id` on `InstitutionProfile` is not exposed in `InstitutionProfileSerializer.Meta.fields` and is never updated by `InstitutionProfileView.patch`. The soft-link is immutable after initial provisioning.
  - *Database Concurrency Behavior:* Concurrent `PATCH` requests perform scalar attribute updates (e.g. `tagline`, `about`, `name`, `email`). In PostgreSQL, single-row updates are serialized at the row level; no numeric counters, inventory allocations, or state machines are involved.
  - *Root Architectural Defect:* In `backend/profiles/serializers.py:112-127` (`InstitutionProfileSerializer.update`), updating the tenant profile also mutates `tenant` (the `Organization` record in the `public` schema) and calls `tenant.save()`. This cross-schema dual-write occurs without an explicit `transaction.atomic()` block, meaning a failure during `super().update()` could leave the public `Organization` modified while tenant branding remains unupdated.
  - *select_for_update() Evaluation:* `select_for_update()` is not required; standard atomic transaction wrapping suffices.
- **Affected files:** `backend/profiles/views.py:77-93`, `backend/profiles/serializers.py:112-127`.
- **Dependent modules:** `profiles.models.InstitutionProfile`, `organizations.models.Organization`.
- **Proposed code changes:** Wrap `InstitutionProfileView.patch` in `transaction.atomic()` to guarantee atomic dual-writes across schemas, or decouple public organization contact updates to a dedicated `/api/organizations/` endpoint.
- **Database impact:** None.
- **API compatibility:** Fully backward-compatible.
- **Frontend changes:** None.
- **Regression tests:** Test PATCH updates with simulated errors; verify atomic rollback of both tenant profile and public organization changes.
- **Deployment/rollback:** Normal application rollout.

## PROF-003 — Profile avatar upload omits EXIF metadata stripping and deep magic-number verification (Defense-in-depth, Informational)

- **Classification:** Defense-in-Depth / Media Sanitation Hygiene (Informational).
- **Technical Analysis & Security Evaluation:**
  - *Existing Guarantees:* In `backend/profiles/models.py:38`, `Profile.profile_image` uses Django's `ImageField`. DRF delegates validation to Pillow (`PIL.Image.open().verify()`). Uploads of non-image files (executable scripts, PHP, Python, ELF binaries) are strictly rejected with HTTP 400 Bad Request.
  - *Missing Validation:* Upload validation does not inspect file magic numbers independently of Pillow, does not restrict MIME types to a strict whitelist (e.g. rejecting SVGs or polyglot files), and does not strip EXIF GPS/camera metadata.
  - *Deployment & Serving Context:* `backend/config/urls.py` (`protected_media_serve`) normalizes paths and blocks traversal. In production, Nginx serves static media with `X-Content-Type-Options: nosniff` and static MIME mappings without CGI/script execution. The practical exploitability of an avatar image is near zero.
- **Affected files:** `backend/profiles/models.py:38`, `backend/profiles/serializers.py:27-56`.
- **Dependent modules:** `profiles`, media storage.
- **Proposed code changes:** In `ProfileSerializer.validate_profile_image`, re-encode images via Pillow to strip EXIF metadata and verify strict file magic bytes before storing.
- **Database impact:** None.
- **API compatibility:** Rejects non-image or unparsable files with HTTP 400 Bad Request.
- **Frontend changes:** None.
- **Regression tests:** Upload JPEG with EXIF metadata; assert saved image has EXIF stripped. Upload polyglot file; assert HTTP 400.
- **Deployment/rollback:** Normal application rollout.

## NOTIF-001 — Push subscriptions not invalidated upon user role deactivation (Notification Leak, Low)

- **Root cause:** In `backend/notifications/push_views.py:30-55`, `WebPushSubscription` rows are not deleted or deactivated when a user's role is deactivated or user account is disabled.
- **Affected files:** `backend/notifications/push_views.py:30-55`, `backend/roles/signals.py`.
- **Dependent modules:** `notifications`, `roles`.
- **Proposed code changes:** Add post-save signal on `UserRole` that invalidates push subscriptions when `is_active` transitions to `False`.
- **Database impact:** None.
- **API compatibility:** None.
- **Frontend changes:** None.
- **Regression tests:** Deactivate user role; assert push subscriptions for that user are deleted.
- **Deployment/rollback:** Normal application rollout.

## CERT-001 — Public ID card verification token enumeration sensitivity (Information Risk, Low)

- **Root cause:** In `backend/certificates/views.py:370-395`, the public certificate and ID card verification endpoint lacks rate limiting against token brute-forcing.
- **Affected files:** `backend/certificates/views.py:370-395`.
- **Dependent modules:** `certificates`, public verification.
- **Proposed code changes:** Add `ScopedRateThrottle` with limit of 10 requests per minute per IP for public certificate verification.
- **Database impact:** None.
- **API compatibility:** Rejects abusive scanning with 429 Too Many Requests.
- **Frontend changes:** Handle 429 gracefully with countdown timer.
- **Regression tests:** Test rapid bursts of verification lookups; assert 429.
- **Deployment/rollback:** Normal application rollout.

