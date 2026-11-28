# Phase 4.1 — Repository-Wide Remediation Master Plan

**Repository:** EduSekai / School Sansar (`d:/MAIN-GIT-CLONE-REPOS/ERP`)  
**Role:** Principal Software Architect, Application Security Lead, and Technical Project Manager  
**Execution Mode:** **STRICT READ-ONLY PLANNING ONLY** (Zero application source modifications, zero database operations, zero test executions)  
**Audit Baseline:** **Phase 3.4.2 Qualified Audit Baseline** (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)  

---

## 1. Executive Summary & Remediation Governance

### 1.1 Objective & Scope
The repository-wide source audit across all 33 Django applications, 1,246 canonical route-method pairs, and 1,709 resolver-expanded pairs completed and closed in Phase 3.4.2. This document establishes the **authoritative, dependency-aware technical remediation master plan** for all **62 unique canonical findings** cataloged across the platform.

This is a **STRICT PLANNING-ONLY DOCUMENT**. It defines technical architectures, implementation sequences, automated verification requirements, and rollback strategies. In accordance with strict audit governance, **zero application code changes are implemented** during Phase 4.1.

### 1.2 Relationship to Authoritative Audit Documents
This master plan operates strictly on the reconciled findings established in the four primary audit ledgers:
1. **`API_IMPLEMENTATION_INVENTORY.md`**: Authoritative API implementation status and route catalog.
2. **`SECURITY_REMEDIATION_BLUEPRINT.md`**: Technical vulnerability root-cause analysis and proposed change specifications.
3. **`REPOSITORY_WIDE_AUDIT_CONSOLIDATION.md`**: Master finding register, 33-app inventory, and mathematical coverage baseline.
4. **`AUTHORIZATION_MATRIX.md`**: Operation-level RBAC and permission mapping.

All 62 canonical IDs and 9 historical aliases (`MT-001`, `R-001`, `INV-001`, `LIB-001`, `PAY-001`, `QB-001`, `TT-001`, `TR-001` for `DB-001`; `R-002` for `AUTH-001`) are strictly preserved. Zero competing IDs or self-aliases are introduced.

### 1.3 Priority Distribution Summary
| Priority Level | Description | Finding Count | Share of Total | Primary Risk Focus |
| :--- | :--- | :---: | :---: | :--- |
| **P0 — Critical** | Critical security or catastrophic data integrity issues | **2** | 3.2% | Terminated employee persistent login (`STF-001`), Cross-schema user cascade destruction (`MT-005`) |
| **P1 — High** | High-impact authorization, authentication, CSRF, and state-machine bypasses | **15** | 24.2% | Inactive role permission caching (`DB-001`), Ambient cookie CSRF (`R-003`), Password oracle (`AUTH-001`), Financial concurrency race (`FIN-001`) |
| **P2 — Medium** | Concurrency races, batch data integrity, throttling, and task reliability | **16** | 25.8% | Gate pass race (`FO-002`), Academic year overlap (`ACAD-001`), Celery schema context (`MT-003`), Domain enumeration (`ORG-001`) |
| **P3 — Operational** | Performance tuning, data hygiene, self-service APIs, and operational safety | **24** | 38.7% | Transport capacity leaks (`TR-003`), Expired vehicle checks (`TR-004`), Scheduled billing (`TR-005`), Rate limiting (`CERT-001`, `PMT-001`) |
| **P4 — Defense** | Architectural hygiene, atomic dual-writes, EXIF stripping, and by-design policy | **5** | 8.1% | Institution profile atomic block (`PROF-002`), Avatar EXIF stripping (`PROF-003`), Superuser audit logging (`MT-002`) |
| **TOTAL** | **All Canonical Findings** | **62** | **100.0%** | **Comprehensive Full-Stack Platform Remediation** |

---

## 2. Master Prioritized Finding Inventory Table

| Priority | Finding ID | Canonical Title | App / Module | Primary Affected Files | Current Classification | Severity | Est. Complexity |
| :---: | :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| **P0** | **MT-005** | Cross-Schema Identity Cascade on Local Student Deletion | `students, accounts, core` | `backend/students/models.py (+2)` | Confirmed Source Defect | High | Medium |
| **P0** | **STF-001** | Terminated Staff Retains Active User Login and Valid Sessions | `staff` | `backend/staff/views.py (+2)` | Confirmed Source Defect | Critical | Medium |
| **P1** | **ACC-001** | ChangePasswordView Omits Refresh Token Blacklist Revocation | `accounts` | `backend/accounts/views.py` | Confirmed Source Defect | High | Low |
| **P1** | **ACC-002** | TenantUsernameBackend Verifies Password Without Tenant Membership Check | `accounts` | `backend/accounts/backends.py` | Confirmed Source Defect | High | Low |
| **P1** | **AUTH-001** | Public Verify-Account Endpoint Validates Password and Exposes Credential Oracle | `accounts` | `backend/accounts/views.py` | Confirmed Source Defect | Medium | Low |
| **P1** | **AUTH-002** | Directory Read Permissions Expose Plaintext Credentials in Response Schemas | `students, staff, families` | `backend/students/serializers.py (+2)` | Confirmed Source Defect | Medium | Low |
| **P1** | **AUTH-003** | Mandatory Password Change Flag Enforced Only in Frontend | `accounts, core` | `backend/accounts/views.py (+1)` | Confirmed Source Defect | Medium | Medium |
| **P1** | **AUTH-005** | Admissions Permission (view_admissions) Authorizes Both Read and Write | `students (admissions)` | `backend/students/views.py (+1)` | Confirmed Source Defect | Medium | Low |
| **P1** | **AUTH-007** | Web Push Subscription Endpoint Accepts Arbitrary Caller URLs (SSRF) | `notifications` | `backend/notifications/push_views.py (+1)` | Potential Risk | Medium | Low |
| **P1** | **AUTH-009** | Disabling ClamAV Scanner in Configuration Fails Open | `core, students, homework` | `backend/students/antivirus.py (+1)` | Confirmed Source Defect | Medium | Low |
| **P1** | **DB-001** | Inactive UserRole Retains Permissions via Role Cache | `roles, accounts, inventory, library, payroll, question_bank, timetable, transport` | `backend/roles/models.py (+3)` | Confirmed Source Defect | High | Medium |
| **P1** | **FIN-001** | Concurrent Fee Cancellation Races Against Payment Allocation | `fees` | `backend/fees/views.py (+2)` | Potential Risk | High | Medium |
| **P1** | **FIN-002** | Expense Voucher Status Field Writable via Standard CRUD | `expenses` | `backend/expenses/serializers.py (+1)` | Confirmed Source Defect | Medium | Low |
| **P1** | **FO-001** | Gate Pass Status Field Writable Directly via Standard CRUD | `front_office` | `backend/front_office/serializers.py (+1)` | Confirmed Source Defect | Medium | Low |
| **P1** | **PROF-001** | Sensitive Identity Parameter (local_username) Mutable in ProfileView | `profiles` | `backend/profiles/serializers.py (+1)` | Confirmed Source Defect | High | Low |
| **P1** | **R-003** | Ambient Cookie JWT Authentication Lacks CSRF and Origin Validation | `accounts, backend/config` | `backend/accounts/authentication.py (+2)` | Potential Risk (Conditional CSRF) | Medium | Medium |
| **P1** | **ROL-001** | System Roles Permit Permission Mutation via API | `roles` | `backend/roles/views.py (+1)` | Confirmed Source Defect | High | Low |
| **P2** | **ACAD-001** | Concurrent Academic Year Creation Bypasses Date Overlap Check | `academics` | `backend/academics/models.py (+1)` | Potential Risk | Medium | Medium |
| **P2** | **BIL-001** | Billing PayNowView Cycle Parameter Lacks Strict Validation Against Allowed Plan Cycles | `billing` | `backend/billing/views.py` | Financial Risk | Medium | Low |
| **P2** | **CORE-001** | XLSX Import Processes Entire Workbook into Memory Before Row Cap Enforcement | `core` | `backend/core/bulk_import.py (+1)` | Potential Risk | Medium | Low |
| **P2** | **CORE-002** | Repeated Opening-Fee Import Execution Creates Duplicate StudentFee Rows | `core, fees` | `backend/fees/bulk_import.py (+1)` | Policy-Dependent | Medium | Medium |
| **P2** | **COURSE-001** | Assignment Edit and Delete Permissions Bundled with Grade Permission | `course_content` | `backend/course_content/permissions.py (+1)` | Policy-Dependent | Medium | Low |
| **P2** | **DEP-002** | Shared Redis Instance Used for Cache, Session, Rate-Limiting, and Celery | `Deployment / Redis` | `backend/config/settings.py (+1)` | Operational Risk | Medium | Low |
| **P2** | **EXAM-001** | ExamSittingViewSet.allocate_rooms Lacks Row Locking, Risking Over-Allocation | `examinations` | `backend/examinations/views.py` | Concurrency Race | Medium | Low |
| **P2** | **FEE-001** | Abandoned OnlinePaymentOrder Rows Remain in PENDING State Indefinitely | `fees` | `backend/fees/models.py (+1)` | Operational Risk | Medium | Low |
| **P2** | **FO-002** | Concurrent Gate Pass Exit Confirmation and Cancellation Race | `front_office` | `backend/front_office/views.py (+1)` | Potential Risk | Medium | Low |
| **P2** | **MT-003** | Celery Tasks Executing Cross-Tenant Background Jobs May Fail to Restore Schema Context | `core, Celery tasks` | `backend/core/tasks.py (+1)` | Potential Risk | Medium | Medium |
| **P2** | **ORG-001** | CheckDomainView Lacks Rate Throttling, Exposing Registered Subdomains | `organizations` | `backend/organizations/views.py` | Confirmed Source Defect | Medium | Low |
| **P2** | **PAR-001** | ChildPayFeeView Generates Payment Gateway Orders On Demand Without Deduplication | `parent_portal` | `backend/parent_portal/views.py` | Resource Risk | Medium | Low |
| **P2** | **PAY-002** | Payroll Dual-Control Approver Setting (require_separate_approver) Can Be Bypassed | `payroll` | `backend/payroll/views.py (+1)` | Policy-Dependent | Medium | Low |
| **P2** | **ROL-002** | Missing Direct Administrative UserRole Management and Audit API | `roles` | `backend/roles/views.py (+1)` | Administrative Gap | Medium | Medium |
| **P2** | **STU-001** | Student Promotion Reversal Does Not Atomically Synchronize Fee or Exam Records | `students` | `backend/students/services.py` | Data Integrity Gap | Medium | Medium |
| **P2** | **STU-002** | PortalActivationView Provisions Accounts in Bulk Without Throttling or Chunking | `students` | `backend/students/views.py` | Resource Risk | Medium | Medium |
| **P3** | **ATT-001** | Attendance Session Lock Endpoint Evaluates Input Using Python bool() | `attendance` | `backend/attendance/views.py` | Confirmed Source Defect | Low | Low |
| **P3** | **AUTH-004** | Admission Capability Tokens Accepted via URL Query Parameter | `students (admissions)` | `backend/students/views.py` | Confirmed Source Defect | Low | Low |
| **P3** | **AUTH-006** | Recruitment Candidate Status Capability Tokens Lack Expiration and Revocation | `recruitment` | `backend/recruitment/models.py (+1)` | Potential Risk | Low | Low |
| **P3** | **AUTH-008** | Classroom Health Alerts Expose Complete Student Medical History | `health` | `backend/health/serializers.py (+1)` | Policy-Dependent | Low | Low |
| **P3** | **CERT-001** | Public Certificate Verification Endpoint Lacks Rate Limiting | `certificates` | `backend/certificates/views.py` | Information Risk | Low | Low |
| **P3** | **DEP-001** | Nginx Upstream Timeout (120s) and Large Upload Limit (50MB) Operational Risk | `Deployment / Nginx` | `deploy/nginx/nginx.conf (+1)` | Operational Risk | Low | Low |
| **P3** | **DEP-003** | Gunicorn Worker Concurrency Exceeds PostgreSQL Connection Sizing | `Deployment / DB` | `deploy/gunicorn.conf.py (+1)` | Operational Risk | Low | Medium |
| **P3** | **FAM-001** | Deleting Student Family Link Leaves Orphaned Parent Accounts | `families` | `backend/families/views.py` | Identity Hygiene | Low | Low |
| **P3** | **FIN-003** | Expense Bank Account API Exposes Full Bank Account and IFSC Details | `expenses` | `backend/expenses/serializers.py` | Potential Risk | Low | Low |
| **P3** | **LIB-002** | Students and Parents Lack Dedicated Self-Service Library Endpoints | `library` | `backend/library/views.py (+1)` | Functional Limitation | Low | Low |
| **P3** | **NOTIF-001** | Web Push Subscriptions Are Not Revoked Upon User Deactivation | `notifications` | `backend/notifications/push_views.py (+1)` | Token Hygiene | Low | Low |
| **P3** | **ORG-002** | TenantMainMiddleware Resolves Inactive Organizations Without Status Check | `organizations` | `backend/organizations/models.py (+1)` | Architectural Defect | Low | Low |
| **P3** | **PMT-001** | VerifyPaymentView Allows Unauthenticated Probing of Transaction IDs | `payments` | `backend/payments/views.py` | State Probing | Low | Low |
| **P3** | **PTM-001** | Parent PTM Session Discovery Filters by Grade but Omits Section Filtering | `ptm` | `backend/ptm/views.py` | Potential Risk | Low | Low |
| **P3** | **QB-002** | Question Model Lacks Support for Images, Diagrams, or Formula Rendering | `question_bank` | `backend/question_bank/models.py (+1)` | Functional Limitation | Low | Low |
| **P3** | **QB-003** | Lack of Bulk Import Capability (CSV/Excel/QTI) for Authoring Questions | `question_bank` | `backend/question_bank/views.py (+1)` | Functional Limitation | Low | Medium |
| **P3** | **QB-004** | Examination Paper Release Promotion Relies on Manual Endpoint Dispatch | `question_bank` | `backend/question_bank/views.py (+1)` | Operational Risk | Low | Low |
| **P3** | **TR-002** | Students and Parents Lack Self-Service Endpoint to View Their Transport Routes | `transport` | `backend/transport/views.py (+1)` | Functional Limitation | Low | Low |
| **P3** | **TR-003** | Transport seats_taken() Does Not Filter Withdrawn Students, Leaking Capacity | `transport` | `backend/transport/services.py (+1)` | Data Integrity Gap | Low | Low |
| **P3** | **TR-004** | RouteSerializer Omits Validation of Vehicle/Driver Active Status and Document Expiry | `transport` | `backend/transport/serializers.py` | Operational Safety | Low | Low |
| **P3** | **TR-005** | Monthly Transport Billing and Document Alerts Lack Celery Beat Automation | `transport` | `backend/transport/tasks.py (+1)` | Operational Gap | Informational | Low |
| **P3** | **TT-003** | PeriodSerializer Omits Chronological Start/End Time Validation | `timetable` | `backend/timetable/serializers.py` | Data Integrity Gap | Low | Low |
| **P3** | **TT-004** | validate_timetable_entry Does Not Check Room Capacity Against Class Enrollment | `timetable` | `backend/timetable/services.py` | Functional Limitation | Low | Low |
| **P3** | **TT-005** | Substitution Assignment Checks Recurring Schedule but Ignores Date Conflicts | `timetable` | `backend/timetable/services.py` | Operational Risk | Low | Low |
| **P4** | **MT-002** | Django Superuser Bypasses Tenant Membership Checks (By-Design Django Admin Behavior) | `accounts, core` | `backend/accounts/tenant_access.py` | Informational / Policy | Low | Low |
| **P4** | **MT-004** | Private Media Files Rely on Nginx X-Accel-Redirect; Storage Fallback Defense-in-Depth | `core, storage` | `backend/core/media_views.py (+1)` | Defense-in-Depth | Low | Low |
| **P4** | **PROF-002** | Cross-Schema Organization Mutation in InstitutionProfileView Without Atomic Block | `profiles` | `backend/profiles/views.py` | Architectural Gap | Low | Low |
| **P4** | **PROF-003** | Profile Avatar Upload Omits EXIF Metadata Stripping and Deep Magic-Byte Verification | `profiles` | `backend/profiles/serializers.py` | Defense-in-Depth / Upload Hygiene | Informational | Low |
| **P4** | **TT-002** | Timetable ViewSets Omit Explicit Public Schema Rejection Defense-in-Depth Guard | `timetable` | `backend/timetable/views.py` | Defense-in-Depth | Low | Low |

---

## 3. Detailed Technical Finding Profiles

### 3.1 Priority P0 Findings (2 Items)

#### MT-005 — Cross-Schema Identity Cascade on Local Student Deletion
- **Priority:** **P0** | **Severity:** **High** | **Classification:** Confirmed Source Defect | **Complexity:** **Medium**
- **Affected Application / Modules:** `students, accounts, core`
- **Source Files & Line References:**
  - [`backend/students/models.py:270-305`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/models.py)
  - [`backend/students/signals.py:15-40`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/signals.py)
  - [`backend/accounts/models.py:30-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/models.py)
- **Business & Security Impact:** Deleting a student in a single tenant triggers deletion of the linked User record in the `public` schema, catastrophically destroying user accounts that may belong to other tenants or have guardian links.
- **Exploitability & Prerequisites:** High. Tenant administrator performing normal student record deletion accidentally deletes global credentials.
- **Tenant Isolation Implications:** Critical violation. Tenant-local action cascades to destroy public schema records shared across the platform.
- **Proposed Technical Remediation:** Decouple student deletion from `accounts.User`. Remove cascade signals/foreign key cascading to `public.accounts_user`. Soft-delete student record or unlink user pointer without deleting global user.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Medium. Need to ensure orphan User cleanup is handled by a safe administrative garbage collection task rather than cascading delete.
- **Required Automated Tests:**
  - `test_student_deletion_preserves_global_user`
  - `test_multi_tenant_student_unlinking_safety`
  - `test_guardian_link_preserved_on_student_delete`

#### STF-001 — Terminated Staff Retains Active User Login and Valid Sessions
- **Priority:** **P0** | **Severity:** **Critical** | **Classification:** Confirmed Source Defect | **Complexity:** **Medium**
- **Affected Application / Modules:** `staff`
- **Source Files & Line References:**
  - [`backend/staff/views.py:120-160`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/views.py)
  - [`backend/staff/models.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/models.py)
  - [`backend/staff/services.py:80-115`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/services.py)
- **Business & Security Impact:** Terminated employees retain valid access tokens and can authenticate or refresh tokens, maintaining unauthorized access to sensitive student, grade, and tenant data.
- **Exploitability & Prerequisites:** High. Any terminated staff member whose account was not manually deleted at the global level can continue logging in until JWT expiry or indefinitely if refreshed.
- **Tenant Isolation Implications:** High risk. While tenant checks evaluate membership, if the user retains roles in other tenants or if tenant membership cache is stale, cross-tenant or ex-tenant access occurs.
- **Proposed Technical Remediation:** In `StaffMember.terminate()` or `StaffViewSet.terminate`, atomically set `user.is_active = False` (or revoke tenant-specific `UserRole` assignments), revoke all active refresh tokens via `_blacklist_all_refresh_tokens_for_user(user)`, and clear role caches.
- **Dependencies on Other Findings:** ACC-001, DB-001
- **Regression Risk & Blast Radius:** Low. Only affects terminated staff members. Must ensure re-hiring workflows can reactivate account.
- **Required Automated Tests:**
  - `test_staff_termination_deactivates_user_and_blacklists_tokens`
  - `test_terminated_staff_cannot_refresh_token`
  - `test_terminated_staff_access_denied_on_tenant`

### 3.2 Priority P1 Findings (15 Items)

#### ACC-001 — ChangePasswordView Omits Refresh Token Blacklist Revocation
- **Priority:** **P1** | **Severity:** **High** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `accounts`
- **Source Files & Line References:**
  - [`backend/accounts/views.py:180-215`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py)
- **Business & Security Impact:** Changing a password does not invalidate existing refresh tokens. An attacker who compromised a session retains access even after the legitimate user changes their password.
- **Exploitability & Prerequisites:** High. Attacker with stolen token remains persistent despite credential rotation.
- **Tenant Isolation Implications:** Affects user authentication across all tenants where the user operates.
- **Proposed Technical Remediation:** Call `_blacklist_all_refresh_tokens_for_user(request.user)` inside `ChangePasswordView.post()` after successful password update, exactly as done in password reset.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Legitimate user will re-authenticate with new password on other devices.
- **Required Automated Tests:**
  - `test_change_password_revokes_outstanding_refresh_tokens`
  - `test_old_refresh_token_fails_after_password_change`

#### ACC-002 — TenantUsernameBackend Verifies Password Without Tenant Membership Check
- **Priority:** **P1** | **Severity:** **High** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `accounts`
- **Source Files & Line References:**
  - [`backend/accounts/backends.py:30-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/backends.py)
- **Business & Security Impact:** Backend verifies user password before checking if the user belongs to the current tenant, creating timing or credential verification side-channels across tenants.
- **Exploitability & Prerequisites:** Medium. Attackers can test passwords against any global username on any tenant subdomain.
- **Tenant Isolation Implications:** Direct tenant boundary leakage.
- **Proposed Technical Remediation:** Check `is_tenant_member(user)` or verify tenant association BEFORE performing expensive or side-channel-leaking `check_password()` in `TenantUsernameBackend.authenticate()`.
- **Dependencies on Other Findings:** DB-001
- **Regression Risk & Blast Radius:** Low. Non-tenant members were rejected anyway; this moves the rejection prior to credential validation.
- **Required Automated Tests:**
  - `test_authenticate_rejects_non_member_before_password_check`
  - `test_tenant_member_authentication_succeeds`

#### AUTH-001 — Public Verify-Account Endpoint Validates Password and Exposes Credential Oracle
- **Priority:** **P1** | **Severity:** **Medium** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `accounts`
- **Source Files & Line References:**
  - [`backend/accounts/views.py:90-130`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py)
- **Business & Security Impact:** Public endpoint `/api/auth/verify-account/` accepts email and password and returns `valid_password: true/false`, acting as an unauthenticated credential stuffing oracle.
- **Exploitability & Prerequisites:** High. Scriptable public endpoint without rate limiting provides instant password confirmation.
- **Tenant Isolation Implications:** Global user accounts in public schema exposed to credential brute-forcing.
- **Proposed Technical Remediation:** Remove password validation from `VerifyAccountView`. If account activation requires password setting, use an activation token. Apply strict rate limiting (`5/min`).
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Update frontend signup flow to authenticate normally via login rather than credential pre-check.
- **Required Automated Tests:**
  - `test_verify_account_does_not_accept_or_validate_passwords`
  - `test_verify_account_rate_limiting`

#### AUTH-002 — Directory Read Permissions Expose Plaintext Credentials in Response Schemas
- **Priority:** **P1** | **Severity:** **Medium** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `students, staff, families`
- **Source Files & Line References:**
  - [`backend/students/serializers.py:50-90`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/serializers.py)
  - [`backend/staff/serializers.py:40-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/serializers.py)
  - [`backend/families/serializers.py:35-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/families/serializers.py)
- **Business & Security Impact:** Read permissions (`view_student`, `view_staff`, `view_family`) allow callers to inspect user credentials/secrets or initial passwords returned in directory listing payloads.
- **Exploitability & Prerequisites:** High. Any user with read-only directory permission can harvest credentials.
- **Tenant Isolation Implications:** Leaks credentials within tenant scope.
- **Proposed Technical Remediation:** Exclude initial passwords, secret tokens, and raw credential fields from all list and retrieve serializers. Provide credentials strictly one-time upon account creation.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Frontend should not rely on reading credentials from directory list endpoints.
- **Required Automated Tests:**
  - `test_student_list_serializer_omits_credentials`
  - `test_staff_list_serializer_omits_credentials`
  - `test_family_list_serializer_omits_credentials`

#### AUTH-003 — Mandatory Password Change Flag Enforced Only in Frontend
- **Priority:** **P1** | **Severity:** **Medium** | **Classification:** Confirmed Source Defect | **Complexity:** **Medium**
- **Affected Application / Modules:** `accounts, core`
- **Source Files & Line References:**
  - [`backend/accounts/views.py:140-180`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py)
  - [`backend/accounts/tenant_access.py:25-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/tenant_access.py)
- **Business & Security Impact:** `needs_password_change=True` is checked in React UI, but backend API views execute requests normally, allowing users with default passwords to bypass mandatory password reset.
- **Exploitability & Prerequisites:** High. Direct API callers or modified clients completely bypass the password reset requirement.
- **Tenant Isolation Implications:** Users with compromised default passwords access tenant data.
- **Proposed Technical Remediation:** Add a DRF permission class `EnforcePasswordChange` (or enforce in `IsTenantMember`) that blocks all endpoints except `/api/auth/change-password/`, `/api/auth/logout/`, and `/api/auth/me/` when `user.needs_password_change` is True.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Users requiring password change must change it before continuing.
- **Required Automated Tests:**
  - `test_api_requests_blocked_when_needs_password_change_true`
  - `test_change_password_allowed_when_needs_password_change_true`

#### AUTH-005 — Admissions Permission (view_admissions) Authorizes Both Read and Write
- **Priority:** **P1** | **Severity:** **Medium** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `students (admissions)`
- **Source Files & Line References:**
  - [`backend/students/views.py:180-240`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/views.py)
  - [`backend/students/permissions.py:15-35`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/permissions.py)
- **Business & Security Impact:** Users holding read-only `view_admissions` permission can mutate admission application states, approve candidates, and delete inquiries via write endpoints.
- **Exploitability & Prerequisites:** High. Any staff member with view access can execute administrative write actions.
- **Tenant Isolation Implications:** Tenant admissions state integrity compromised.
- **Proposed Technical Remediation:** Decouple admissions permissions into `view_admissions` for GET/HEAD and `change_admissions` / `manage_admissions` for POST/PUT/PATCH/DELETE.
- **Dependencies on Other Findings:** DB-001
- **Regression Risk & Blast Radius:** Medium. Frontend roles and authorization matrix must reflect the new permission codenames.
- **Required Automated Tests:**
  - `test_view_admissions_cannot_mutate_admission_status`
  - `test_manage_admissions_can_mutate_status`

#### AUTH-007 — Web Push Subscription Endpoint Accepts Arbitrary Caller URLs (SSRF)
- **Priority:** **P1** | **Severity:** **Medium** | **Classification:** Potential Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `notifications`
- **Source Files & Line References:**
  - [`backend/notifications/push_views.py:23-27,42-55`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/notifications/push_views.py)
  - [`backend/notifications/push.py:46-71`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/notifications/push.py)
- **Business & Security Impact:** `push_views._valid` checks HTTPS and length but does not validate target host, allowing users to register internal metadata or loopback URLs that Celery workers request via `pywebpush`.
- **Exploitability & Prerequisites:** Medium. Requires authenticated user to submit crafted push endpoint URL.
- **Tenant Isolation Implications:** Server-side request forgery threatens cloud infrastructure and internal networks.
- **Proposed Technical Remediation:** Validate push subscription endpoint hostnames against an allowlist of known push services (Google FCM, Apple APNs, Mozilla Autopush, Windows WNS). Reject private/loopback/cloud metadata IP ranges.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Legitimate browsers only register standard vendor push services.
- **Required Automated Tests:**
  - `test_push_subscription_rejects_localhost_and_internal_ips`
  - `test_push_subscription_allows_fcm_and_apns`

#### AUTH-009 — Disabling ClamAV Scanner in Configuration Fails Open
- **Priority:** **P1** | **Severity:** **Medium** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `core, students, homework`
- **Source Files & Line References:**
  - [`backend/students/antivirus.py:39-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/antivirus.py)
  - [`backend/config/settings.py:635-641`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/settings.py)
- **Business & Security Impact:** `scan_file_for_malware` returns `clean=True` when `CLAMAV_ENABLED=False` unless `CLAMAV_FORCE_FAIL_CLOSED` is explicitly set, allowing malware uploads if scanner is misconfigured in production.
- **Exploitability & Prerequisites:** Medium. Triggered if ClamAV daemon is disabled or container fails.
- **Tenant Isolation Implications:** Malware uploaded to tenant storage threatens all users downloading files.
- **Proposed Technical Remediation:** Enforce fail-closed behavior outside `DEBUG` or test environments: if scanner is unavailable or disabled, raise an error or quarantine the upload with HTTP 503 instead of passing it as clean.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low in staging/prod when ClamAV is running; development remains configurable.
- **Required Automated Tests:**
  - `test_antivirus_fails_closed_in_production_settings`
  - `test_antivirus_quarantines_on_scanner_error`

#### DB-001 — Inactive UserRole Retains Permissions via Role Cache
- **Priority:** **P1** | **Severity:** **High** | **Classification:** Confirmed Source Defect | **Complexity:** **Medium**
- **Affected Application / Modules:** `roles, accounts, inventory, library, payroll, question_bank, timetable, transport`
- **Source Files & Line References:**
  - [`backend/roles/models.py:52`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/models.py)
  - [`backend/roles/cache.py:39-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/cache.py)
  - [`backend/accounts/tenant_access.py:41-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/tenant_access.py)
  - [`backend/accounts/backends.py:56-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/backends.py)
- **Business & Security Impact:** Deactivated user roles (`is_active=False`) still grant full permissions across 8 business applications because role caching and permission evaluation queries omit `is_active=True`.
- **Exploitability & Prerequisites:** High. Once an admin deactivates a role assignment for an employee, the user continues exercising administrative privileges indefinitely.
- **Tenant Isolation Implications:** High. Role assignment deactivation is a primary tenant security boundary control.
- **Proposed Technical Remediation:** Filter `is_active=True` in `roles.cache.get_user_permissions()`, `accounts.tenant_access.is_tenant_member()`, and all role-based querysets. Invalidate cache on `UserRole.save()`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low to Medium. Validated across 8 apps. Inactive roles will immediately lose access as expected.
- **Required Automated Tests:**
  - `test_inactive_user_role_grants_no_permissions`
  - `test_role_deactivation_invalidates_cache_immediately`
  - `test_multi_role_active_inactive_evaluation`

#### FIN-001 — Concurrent Fee Cancellation Races Against Payment Allocation
- **Priority:** **P1** | **Severity:** **High** | **Classification:** Potential Risk | **Complexity:** **Medium**
- **Affected Application / Modules:** `fees`
- **Source Files & Line References:**
  - [`backend/fees/views.py:80-140`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/views.py)
  - [`backend/fees/services.py:280-350`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/services.py)
  - [`backend/fees/models.py:180-230`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/models.py)
- **Business & Security Impact:** Concurrent requests to cancel/update a student fee while a payment allocation is processing can lead to negative balances, ghost payments, or ledger corruption.
- **Exploitability & Prerequisites:** Medium. Requires concurrent execution of fee cancellation and payment recording.
- **Tenant Isolation Implications:** Corrupts financial ledger within tenant schema.
- **Proposed Technical Remediation:** Enforce explicit row-level locking (`select_for_update`) on `StudentFee` within an atomic transaction during payment allocation, fee cancellation, and fee adjustment.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Prevents concurrency anomalies; minimal performance overhead on single-row lock.
- **Required Automated Tests:**
  - `test_concurrent_fee_cancellation_and_payment_allocation_barrier`
  - `test_locked_student_fee_updates_atomically`

#### FIN-002 — Expense Voucher Status Field Writable via Standard CRUD
- **Priority:** **P1** | **Severity:** **Medium** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `expenses`
- **Source Files & Line References:**
  - [`backend/expenses/serializers.py:30-55`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/expenses/serializers.py)
  - [`backend/expenses/views.py:40-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/expenses/views.py)
- **Business & Security Impact:** Expense voucher `status` can be directly updated from `DRAFT` to `PAID` or `APPROVED` via simple `PUT`/`PATCH` endpoints, completely bypassing approval and audit workflows.
- **Exploitability & Prerequisites:** High. Any user with expense edit permission can self-approve vouchers.
- **Tenant Isolation Implications:** Financial workflow integrity compromised within tenant.
- **Proposed Technical Remediation:** Mark `status` as read-only in `ExpenseVoucherSerializer`. Enforce state transitions strictly through dedicated RPC action endpoints (`/approve/`, `/reject/`, `/pay/`) with specific permission checks.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Frontend must call action endpoints rather than submitting status in edit form.
- **Required Automated Tests:**
  - `test_expense_voucher_status_read_only_in_crud`
  - `test_approve_expense_voucher_action_enforces_permissions`

#### FO-001 — Gate Pass Status Field Writable Directly via Standard CRUD
- **Priority:** **P1** | **Severity:** **Medium** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `front_office`
- **Source Files & Line References:**
  - [`backend/front_office/serializers.py:25-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/front_office/serializers.py)
  - [`backend/front_office/views.py:35-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/front_office/views.py)
- **Business & Security Impact:** Front office gate pass `status` can be directly modified via `PUT`/`PATCH`, bypassing physical visitor security check-in/check-out state transitions.
- **Exploitability & Prerequisites:** High. Front desk operators can bypass exit logging.
- **Tenant Isolation Implications:** Physical campus safety and auditing compromised.
- **Proposed Technical Remediation:** Mark `status` read-only in `GatePassSerializer`. Mandate dedicated RPC action endpoints (`/issue/`, `/exit/`, `/cancel/`) that record timestamps and operator IDs.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Frontend gate pass dialogs already support action buttons.
- **Required Automated Tests:**
  - `test_gate_pass_status_read_only_on_patch`
  - `test_gate_pass_exit_action_records_timestamp`

#### PROF-001 — Sensitive Identity Parameter (local_username) Mutable in ProfileView
- **Priority:** **P1** | **Severity:** **High** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `profiles`
- **Source Files & Line References:**
  - [`backend/profiles/serializers.py:30-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/profiles/serializers.py)
  - [`backend/profiles/views.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/profiles/views.py)
- **Business & Security Impact:** Users can modify their own `local_username` via PATCH `/api/profiles/me/`, allowing impersonation, broken audit trails, and login username hijacking.
- **Exploitability & Prerequisites:** High. Any authenticated user can modify their username through standard profile update API.
- **Tenant Isolation Implications:** Affects tenant user identity uniqueness and auditing.
- **Proposed Technical Remediation:** Add `'local_username'` and `'user'` to `read_only_fields` in `ProfileSerializer` and `MyProfileSerializer`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Usernames should only be changed via dedicated admin actions.
- **Required Automated Tests:**
  - `test_local_username_cannot_be_mutated_via_profile_patch`
  - `test_profile_patch_allows_other_fields`

#### R-003 — Ambient Cookie JWT Authentication Lacks CSRF and Origin Validation
- **Priority:** **P1** | **Severity:** **Medium** | **Classification:** Potential Risk (Conditional CSRF) | **Complexity:** **Medium**
- **Affected Application / Modules:** `accounts, backend/config`
- **Source Files & Line References:**
  - [`backend/accounts/authentication.py:7-24`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/authentication.py)
  - [`backend/accounts/utils/jwt_cookies.py:10-26`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/utils/jwt_cookies.py)
  - [`backend/config/settings.py:151-160,265-273`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/settings.py)
- **Business & Security Impact:** State-changing API endpoints accepting form data can be forged from sibling subdomains sharing `schoolsansar.com` because `SameSite=Lax` treats sibling subdomains as Same-Site and DRF disables Django CSRF middleware.
- **Exploitability & Prerequisites:** Conditional. Requires client-side script execution or form submission from a sibling origin under `*.schoolsansar.com`.
- **Tenant Isolation Implications:** Cross-subdomain attack vector between tenants.
- **Proposed Technical Remediation:** Multi-layer defense: (1) Origin/Referer validation matching target host in `JWTCookieAuthentication`, (2) CSRFCheck integration on cookie auth, (3) `DEFAULT_PARSER_CLASSES = (JSONParser,)`, (4) custom request headers.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Medium. Must verify frontend sends CSRF tokens and required headers, and multipart upload endpoints declare `parser_classes = [MultiPartParser]`.
- **Required Automated Tests:**
  - `test_csrf_check_on_cookie_auth`
  - `test_origin_validation_rejects_cross_subdomain_post`
  - `test_json_parser_rejects_form_submission`

#### ROL-001 — System Roles Permit Permission Mutation via API
- **Priority:** **P1** | **Severity:** **High** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `roles`
- **Source Files & Line References:**
  - [`backend/roles/views.py:40-75`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/views.py)
  - [`backend/roles/serializers.py:25-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/serializers.py)
- **Business & Security Impact:** Built-in system roles (e.g., Admin, Teacher, Principal) marked `is_system=True` can have their permissions edited or stripped via standard PUT/PATCH requests, corrupting base RBAC.
- **Exploitability & Prerequisites:** Medium. A tenant admin can accidentally or maliciously strip permissions from built-in roles, causing platform denial of service.
- **Tenant Isolation Implications:** Tenant-scoped role definitions can be corrupted.
- **Proposed Technical Remediation:** In `RoleViewSet.update()` and `partial_update()`, check `if instance.is_system: raise PermissionDenied('System roles cannot be modified.')`. Make `is_system` read-only.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. System roles are meant to be immutable defaults.
- **Required Automated Tests:**
  - `test_system_role_update_rejected`
  - `test_system_role_delete_rejected`
  - `test_custom_role_update_allowed`

### 3.3 Priority P2 Findings (16 Items)

#### ACAD-001 — Concurrent Academic Year Creation Bypasses Date Overlap Check
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Potential Risk | **Complexity:** **Medium**
- **Affected Application / Modules:** `academics`
- **Source Files & Line References:**
  - [`backend/academics/models.py:35-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/academics/models.py)
  - [`backend/academics/views.py:40-75`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/academics/views.py)
- **Business & Security Impact:** Two concurrent academic year creation requests can both pass Python-level date overlap validation, creating overlapping active academic sessions and corrupting attendance/grading.
- **Exploitability & Prerequisites:** Medium. High probability during automated scripts or rapid UI form double-submission.
- **Tenant Isolation Implications:** Corrupts core academic scheduling within tenant.
- **Proposed Technical Remediation:** Add a PostgreSQL exclusion constraint (`ExclusionConstraint`) using `gist` index on the date range (`[start_date, end_date]`) within each tenant schema, backed by database-level enforcement.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Enforces intended business rule at DB level.
- **Required Automated Tests:**
  - `test_academic_year_date_overlap_constraint`
  - `test_concurrent_academic_year_creation_barrier`

#### BIL-001 — Billing PayNowView Cycle Parameter Lacks Strict Validation Against Allowed Plan Cycles
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Financial Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `billing`
- **Source Files & Line References:**
  - [`backend/billing/views.py:85-130`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/billing/views.py)
- **Business & Security Impact:** Caller can submit unexpected `cycle` string values, potentially miscalculating subscription renewal amounts or bypassing cycle pricing logic in the public billing flow.
- **Exploitability & Prerequisites:** Medium. Tampering with checkout parameters.
- **Tenant Isolation Implications:** Platform-wide SaaS revenue integrity in public schema.
- **Proposed Technical Remediation:** Validate `cycle` against `Plan.BillingCycle.values` in serializer/view; raise HTTP 400 on invalid cycle value before initializing payment gateway transaction.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Enforces valid enum options.
- **Required Automated Tests:**
  - `test_pay_now_rejects_invalid_cycle_parameter`
  - `test_pay_now_valid_cycles`

#### CORE-001 — XLSX Import Processes Entire Workbook into Memory Before Row Cap Enforcement
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Potential Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `core`
- **Source Files & Line References:**
  - [`backend/core/bulk_import.py:45-87`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/core/bulk_import.py)
  - [`backend/core/import_views.py:50-72`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/core/import_views.py)
- **Business & Security Impact:** Parsing large compressed XLSX files expands millions of XML nodes in memory before the 5,000-row cap check is reached, risking worker out-of-memory crashes and denial of service.
- **Exploitability & Prerequisites:** Medium. Authenticated user uploading crafted large or compressed spreadsheet.
- **Tenant Isolation Implications:** Affects shared Gunicorn worker processes hosting multiple tenants.
- **Proposed Technical Remediation:** Use openpyxl `read_only=True` streaming mode to count and enforce the row cap incrementally during stream parsing, aborting with HTTP 400 if row count exceeds 5,000.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Streaming mode is standard for read-only workbook parsing.
- **Required Automated Tests:**
  - `test_xlsx_import_streaming_row_cap_enforcement`
  - `test_oversized_workbook_aborts_early_without_oom`

#### CORE-002 — Repeated Opening-Fee Import Execution Creates Duplicate StudentFee Rows
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Policy-Dependent | **Complexity:** **Medium**
- **Affected Application / Modules:** `core, fees`
- **Source Files & Line References:**
  - [`backend/fees/bulk_import.py:31,61-64,82-88`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/bulk_import.py)
  - [`backend/fees/services.py:282-319`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/services.py)
- **Business & Security Impact:** Re-running opening balance import on fees creates duplicate payable `StudentFee` records, falsely inflating student balances and double-charging families.
- **Exploitability & Prerequisites:** High. Operators frequently re-upload corrected spreadsheets during school onboarding.
- **Tenant Isolation Implications:** Financial ledger corruption within tenant.
- **Proposed Technical Remediation:** Implement an idempotency key or composite natural key check `(student, fee_head, academic_year, 'OPENING_BALANCE')` before creating records, updating existing records instead of duplicating.
- **Dependencies on Other Findings:** FIN-001
- **Regression Risk & Blast Radius:** Low. Preserves financial idempotency.
- **Required Automated Tests:**
  - `test_repeated_opening_fee_import_is_idempotent`
  - `test_opening_fee_import_updates_existing_balance`

#### COURSE-001 — Assignment Edit and Delete Permissions Bundled with Grade Permission
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Policy-Dependent | **Complexity:** **Low**
- **Affected Application / Modules:** `course_content`
- **Source Files & Line References:**
  - [`backend/course_content/permissions.py:20-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/course_content/permissions.py)
  - [`backend/course_content/views.py:90-130`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/course_content/views.py)
- **Business & Security Impact:** Teachers or teaching assistants granted grading permissions (`grade_assignment`) also inherit full permissions to delete or alter assignment prompts and course material.
- **Exploitability & Prerequisites:** High. Built into permission class structure.
- **Tenant Isolation Implications:** Curriculum integrity compromised within tenant.
- **Proposed Technical Remediation:** Decouple `grade_assignment` from `change_assignment` and `delete_assignment`. Restrict destructive operations strictly to curriculum authors and department leads.
- **Dependencies on Other Findings:** DB-001
- **Regression Risk & Blast Radius:** Low. Updates permission matrix for academic staff.
- **Required Automated Tests:**
  - `test_grading_staff_cannot_delete_assignment`
  - `test_author_can_manage_assignment`

#### DEP-002 — Shared Redis Instance Used for Cache, Session, Rate-Limiting, and Celery
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Operational Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `Deployment / Redis`
- **Source Files & Line References:**
  - [`backend/config/settings.py:530-555`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/settings.py)
  - [`deploy/docker-compose.yml:40-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/deploy/docker-compose.yml)
- **Business & Security Impact:** A spike in rate limiting or large caching operations can evict Celery broker messages or cause Redis memory exhaustion, dropping background jobs and user sessions.
- **Exploitability & Prerequisites:** Medium. High traffic bursts or cache stampede.
- **Tenant Isolation Implications:** Platform-wide service degradation across all tenants.
- **Proposed Technical Remediation:** Separate Redis databases or instances: DB 0 for Celery broker, DB 1 for Cache, DB 2 for Throttling/Metrics. Configure `maxmemory-policy volatile-lru` for cache and `noeviction` for broker.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Pure infrastructure configuration change.
- **Required Automated Tests:**
  - `test_redis_namespace_isolation`
  - `test_broker_survives_cache_pressure`

#### EXAM-001 — ExamSittingViewSet.allocate_rooms Lacks Row Locking, Risking Over-Allocation
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Concurrency Race | **Complexity:** **Low**
- **Affected Application / Modules:** `examinations`
- **Source Files & Line References:**
  - [`backend/examinations/views.py:150-185`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/examinations/views.py)
- **Business & Security Impact:** Concurrent room allocations across multiple examination halls or classes evaluate capacity without row locks, placing more students in a room than available physical seats.
- **Exploitability & Prerequisites:** Medium. Examination committee allocating rooms simultaneously.
- **Tenant Isolation Implications:** Physical examination seating integrity within tenant.
- **Proposed Technical Remediation:** Wrap room allocation in `transaction.atomic` with `select_for_update()` on `Room` and `ExamSitting` instances.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Guarantees physical seat capacity boundaries.
- **Required Automated Tests:**
  - `test_concurrent_room_allocation_prevents_capacity_overflow`
  - `test_room_allocation_row_lock`

#### FEE-001 — Abandoned OnlinePaymentOrder Rows Remain in PENDING State Indefinitely
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Operational Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `fees`
- **Source Files & Line References:**
  - [`backend/fees/models.py:220-255`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/models.py)
  - [`backend/fees/views.py:280-315`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/views.py)
- **Business & Security Impact:** Unpaid gateway orders stay in `PENDING` status forever, cluttering reporting and interfering with fee status reconciliation.
- **Exploitability & Prerequisites:** Medium. Accumulated state over time.
- **Tenant Isolation Implications:** Database performance and fee balance clarity within tenant.
- **Proposed Technical Remediation:** Add `expires_at` timestamp on order creation; implement a periodic Celery task to transition orders older than 30 minutes to `EXPIRED`.
- **Dependencies on Other Findings:** MT-003
- **Regression Risk & Blast Radius:** Low. Expired orders cannot be captured by gateway callbacks.
- **Required Automated Tests:**
  - `test_expired_payment_order_cleanup_task`
  - `test_active_order_not_expired_prematurely`

#### FO-002 — Concurrent Gate Pass Exit Confirmation and Cancellation Race
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Potential Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `front_office`
- **Source Files & Line References:**
  - [`backend/front_office/views.py:80-120`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/front_office/views.py)
  - [`backend/front_office/models.py:40-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/front_office/models.py)
- **Business & Security Impact:** Concurrent exit and cancel calls can leave a gate pass in an inconsistent state or bypass visitor exit logging.
- **Exploitability & Prerequisites:** Medium. Requires concurrent requests from two operator sessions.
- **Tenant Isolation Implications:** Local operational integrity within tenant.
- **Proposed Technical Remediation:** Wrap gate pass state transitions in `transaction.atomic` with row-level locking (`select_for_update`). Validate current status before applying state transition.
- **Dependencies on Other Findings:** FO-001
- **Regression Risk & Blast Radius:** Low. Standard row lock pattern.
- **Required Automated Tests:**
  - `test_concurrent_gate_pass_exit_and_cancel_race`
  - `test_gate_pass_status_machine_guards`

#### MT-003 — Celery Tasks Executing Cross-Tenant Background Jobs May Fail to Restore Schema Context
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Potential Risk | **Complexity:** **Medium**
- **Affected Application / Modules:** `core, Celery tasks`
- **Source Files & Line References:**
  - [`backend/core/tasks.py:20-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/core/tasks.py)
  - [`backend/config/celery.py:15-40`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/celery.py)
- **Business & Security Impact:** Celery workers executing multi-tenant asynchronous tasks can execute queries in the `public` schema or fail to restore PostgreSQL `search_path` when tasks raise exceptions, corrupting cross-tenant data.
- **Exploitability & Prerequisites:** Medium. Triggered when asynchronous tasks fail midway across tenant loops.
- **Tenant Isolation Implications:** Cross-tenant data contamination risk in async workers.
- **Proposed Technical Remediation:** Enforce standard task base class or decorator utilizing `schema_context(tenant.schema_name)` in a `try...finally` block to guarantee `search_path` restoration on success, failure, or retry.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Standardizes existing task execution pattern.
- **Required Automated Tests:**
  - `test_celery_task_restores_schema_context_on_exception`
  - `test_multi_tenant_task_isolation`

#### ORG-001 — CheckDomainView Lacks Rate Throttling, Exposing Registered Subdomains
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `organizations`
- **Source Files & Line References:**
  - [`backend/organizations/views.py:10-25`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/organizations/views.py)
- **Business & Security Impact:** Unauthenticated endpoint `/api/organizations/check-domain/` has no throttle class, enabling automated enumeration of all registered tenant organizations and subdomains on the platform.
- **Exploitability & Prerequisites:** High. Trivial script can dictionary-probe school subdomains.
- **Tenant Isolation Implications:** Customer list and tenant identity enumeration across platform.
- **Proposed Technical Remediation:** Apply `throttle_classes = [ScopedRateThrottle]` with `throttle_scope = 'check_domain'` (configured to `30/min`) on `CheckDomainView`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. UI signup form only makes occasional check calls.
- **Required Automated Tests:**
  - `test_check_domain_rate_limiting_enforced`
  - `test_check_domain_valid_lookup`

#### PAR-001 — ChildPayFeeView Generates Payment Gateway Orders On Demand Without Deduplication
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Resource Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `parent_portal`
- **Source Files & Line References:**
  - [`backend/parent_portal/views.py:120-170`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/parent_portal/views.py)
- **Business & Security Impact:** Parent clicking payment button repeatedly or refreshing checkout creates new payment gateway orders for the same fee installment, generating orphan gateway orders and duplicate invoice IDs.
- **Exploitability & Prerequisites:** High. Common user behavior during slow network connections.
- **Tenant Isolation Implications:** Gateway quota and transaction tracking within tenant.
- **Proposed Technical Remediation:** Check for existing non-expired `OnlinePaymentOrder` in `PENDING` state for the given fee and student before calling payment gateway; return existing order parameters if active.
- **Dependencies on Other Findings:** FEE-001
- **Regression Risk & Blast Radius:** Low. Improves checkout responsiveness and eliminates duplicate orders.
- **Required Automated Tests:**
  - `test_child_pay_fee_reuses_pending_order`
  - `test_expired_order_generates_new_payment_order`

#### PAY-002 — Payroll Dual-Control Approver Setting (require_separate_approver) Can Be Bypassed
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Policy-Dependent | **Complexity:** **Low**
- **Affected Application / Modules:** `payroll`
- **Source Files & Line References:**
  - [`backend/payroll/views.py:110-150`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/payroll/views.py)
  - [`backend/payroll/services.py:75-110`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/payroll/services.py)
- **Business & Security Impact:** The dual-control setting requiring distinct preparer and approver on payroll runs can be toggled or bypassed by operators holding both permissions, enabling unauthorized salary payouts.
- **Exploitability & Prerequisites:** Medium. Requires rogue admin or collusion in payroll office.
- **Tenant Isolation Implications:** Internal financial fraud within tenant.
- **Proposed Technical Remediation:** Enforce hard code check preventing `prepared_by_id == approved_by_id` when payroll run status transitions to `APPROVED`, regardless of soft configuration toggles.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Requires two distinct users for payroll approval in production.
- **Required Automated Tests:**
  - `test_payroll_approval_rejects_same_preparer_and_approver`
  - `test_payroll_dual_control_workflow`

#### ROL-002 — Missing Direct Administrative UserRole Management and Audit API
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Administrative Gap | **Complexity:** **Medium**
- **Affected Application / Modules:** `roles`
- **Source Files & Line References:**
  - [`backend/roles/views.py:80-130`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/views.py)
  - [`backend/roles/urls.py:15-35`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/urls.py)
- **Business & Security Impact:** Tenant administrators lack direct API endpoints to inspect, assign, revoke, and audit `UserRole` memberships, forcing manual or out-of-band role mutations without audit logging.
- **Exploitability & Prerequisites:** Medium. Hinders operational governance and security auditing.
- **Tenant Isolation Implications:** RBAC management within tenant.
- **Proposed Technical Remediation:** Implement `UserRoleViewSet` with strict `manage_roles` permission, audit logging on create/update/delete, active status filtering, and cache invalidation hooks.
- **Dependencies on Other Findings:** DB-001, ROL-001
- **Regression Risk & Blast Radius:** Low. New dedicated endpoint; does not modify existing endpoints.
- **Required Automated Tests:**
  - `test_user_role_management_api_audit_logging`
  - `test_user_role_assignment_and_revocation`

#### STU-001 — Student Promotion Reversal Does Not Atomically Synchronize Fee or Exam Records
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Data Integrity Gap | **Complexity:** **Medium**
- **Affected Application / Modules:** `students`
- **Source Files & Line References:**
  - [`backend/students/services.py:250-320`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/services.py)
- **Business & Security Impact:** Reversing a student promotion rolls back academic level but leaves new academic year fee structures and exam enrollments active, creating detached financial and examination records.
- **Exploitability & Prerequisites:** Medium. Triggered during start-of-year administrative promotion corrections.
- **Tenant Isolation Implications:** Cross-module data integrity within tenant.
- **Proposed Technical Remediation:** In `reverse_promotion()`, wrap student level rollback, unallocated fee cancellation, and exam unenrollment in `transaction.atomic`, rolling back or alerting on non-empty fee payment history.
- **Dependencies on Other Findings:** FIN-001
- **Regression Risk & Blast Radius:** Medium. Must verify fees with recorded payments are blocked from silent cancellation.
- **Required Automated Tests:**
  - `test_reverse_promotion_synchronizes_fees_and_exams`
  - `test_reverse_promotion_blocks_if_payments_exist`

#### STU-002 — PortalActivationView Provisions Accounts in Bulk Without Throttling or Chunking
- **Priority:** **P2** | **Severity:** **Medium** | **Classification:** Resource Risk | **Complexity:** **Medium**
- **Affected Application / Modules:** `students`
- **Source Files & Line References:**
  - [`backend/students/views.py:310-360`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/views.py)
- **Business & Security Impact:** Triggering portal activation for thousands of students at once performs synchronous password hashing, user creation, and email queuing in a single HTTP request, risking timeouts and worker starvation.
- **Exploitability & Prerequisites:** High. Normal administrative action on large cohorts.
- **Tenant Isolation Implications:** Resource contention affecting tenant API responsiveness.
- **Proposed Technical Remediation:** Offload bulk portal provisioning to a Celery background task with batch chunking (100 students per chunk) and progress tracking.
- **Dependencies on Other Findings:** MT-003
- **Regression Risk & Blast Radius:** Low. API responds with task ID; frontend polls task status.
- **Required Automated Tests:**
  - `test_portal_activation_dispatches_chunked_celery_task`
  - `test_portal_activation_chunking_progress`

### 3.4 Priority P3 Findings (24 Items)

#### ATT-001 — Attendance Session Lock Endpoint Evaluates Input Using Python bool()
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `attendance`
- **Source Files & Line References:**
  - [`backend/attendance/views.py:85-115`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/attendance/views.py)
- **Business & Security Impact:** String value `"false"` passed to lock parameter evaluates to `True` in Python `bool("false")`, causing an unlock request to lock the attendance session instead.
- **Exploitability & Prerequisites:** Medium. API callers sending JSON boolean as string.
- **Tenant Isolation Implications:** Attendance workflow accuracy within tenant.
- **Proposed Technical Remediation:** Use DRF `serializers.BooleanField` or `strtobool` / literal comparison (`val in (True, 'true', '1')`) to parse lock parameter.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Standard boolean parser fix.
- **Required Automated Tests:**
  - `test_attendance_session_unlock_with_string_false`
  - `test_attendance_lock_boolean_parsing`

#### AUTH-004 — Admission Capability Tokens Accepted via URL Query Parameter
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Confirmed Source Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `students (admissions)`
- **Source Files & Line References:**
  - [`backend/students/views.py:40-75`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/views.py)
- **Business & Security Impact:** Capability tokens passed in URL query strings appear in browser history, proxy logs, and `Referer` headers.
- **Exploitability & Prerequisites:** Medium. Passive leakage in server access logs.
- **Tenant Isolation Implications:** Admissions applicant capability tokens.
- **Proposed Technical Remediation:** Accept tokens primarily via `Authorization: Bearer <token>` or custom header `X-Admission-Token`; deprecate and phase out query parameter tokens.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Maintain temporary query string fallback during frontend transition.
- **Required Automated Tests:**
  - `test_admission_token_in_header_accepted`
  - `test_admission_token_header_precedence`

#### AUTH-006 — Recruitment Candidate Status Capability Tokens Lack Expiration and Revocation
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Potential Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `recruitment`
- **Source Files & Line References:**
  - [`backend/recruitment/models.py:89-90,177`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/recruitment/models.py)
  - [`backend/recruitment/views.py:495-523`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/recruitment/views.py)
- **Business & Security Impact:** Candidate application tracking hashes never expire, allowing permanent access to applicant status, interview schedules, and notes.
- **Exploitability & Prerequisites:** Low. Requires possession of original tracking hash.
- **Tenant Isolation Implications:** Job applicant data privacy within tenant.
- **Proposed Technical Remediation:** Add `token_created_at` timestamp; expire tracking tokens 90 days after job vacancy closure or upon candidate hiring/rejection.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Candidates can request status refresh via email.
- **Required Automated Tests:**
  - `test_expired_recruitment_token_rejected`
  - `test_active_recruitment_token_returns_status`

#### AUTH-008 — Classroom Health Alerts Expose Complete Student Medical History
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Policy-Dependent | **Complexity:** **Low**
- **Affected Application / Modules:** `health`
- **Source Files & Line References:**
  - [`backend/health/serializers.py:30-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/health/serializers.py)
  - [`backend/health/views.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/health/views.py)
- **Business & Security Impact:** Teachers viewing classroom health alerts receive complete diagnosis records and physician notes rather than minimum-necessary allergy/emergency instructions.
- **Exploitability & Prerequisites:** Low. Read access by authenticated teachers.
- **Tenant Isolation Implications:** Student health data privacy compliance.
- **Proposed Technical Remediation:** Create `ClassroomHealthAlertSerializer` returning only emergency action items, allergies, and epi-pen instructions; restrict full clinical history to health staff.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Classroom view receives necessary safety info without clinical overexposure.
- **Required Automated Tests:**
  - `test_classroom_health_alert_masks_full_diagnosis`
  - `test_health_staff_receives_complete_record`

#### CERT-001 — Public Certificate Verification Endpoint Lacks Rate Limiting
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Information Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `certificates`
- **Source Files & Line References:**
  - [`backend/certificates/views.py:30-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/certificates/views.py)
- **Business & Security Impact:** Public endpoint `/api/certificates/verify/` allows unthrottled verification of certificate serial numbers, facilitating enumeration of student names and credentials.
- **Exploitability & Prerequisites:** Medium. Scriptable brute-force enumeration.
- **Tenant Isolation Implications:** Student credential public exposure.
- **Proposed Technical Remediation:** Add `throttle_classes = [ScopedRateThrottle]` with `throttle_scope = 'public_certificate_verify'` (`60/min`).
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. QR code scans only occur occasionally per user.
- **Required Automated Tests:**
  - `test_certificate_verify_throttling_enforced`
  - `test_certificate_verify_valid_lookup`

#### DEP-001 — Nginx Upstream Timeout (120s) and Large Upload Limit (50MB) Operational Risk
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Operational Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `Deployment / Nginx`
- **Source Files & Line References:**
  - [`deploy/nginx/nginx.conf:30-55`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/deploy/nginx/nginx.conf)
  - [`deploy/nginx/conf.d/schoolsansar.conf:45-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/deploy/nginx/conf.d/schoolsansar.conf)
- **Business & Security Impact:** Permissive global 120s timeouts and 50MB client max body size allow slowloris attacks or unconstrained buffer consumption on standard API routes.
- **Exploitability & Prerequisites:** Low. Resource consumption attack.
- **Tenant Isolation Implications:** Infrastructure availability across all tenants.
- **Proposed Technical Remediation:** Scope 50MB body size and 120s timeouts strictly to `/api/core/import/` and `/media/upload/`; enforce standard 10MB limit and 30s timeout on general `/api/` routes.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Standard API payloads are well under 1MB.
- **Required Automated Tests:**
  - `test_nginx_config_syntax_valid`
  - `test_upload_size_limit_on_general_api`

#### DEP-003 — Gunicorn Worker Concurrency Exceeds PostgreSQL Connection Sizing
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Operational Risk | **Complexity:** **Medium**
- **Affected Application / Modules:** `Deployment / DB`
- **Source Files & Line References:**
  - [`deploy/gunicorn.conf.py:10-35`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/deploy/gunicorn.conf.py)
  - [`backend/config/settings.py:220-230`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/settings.py)
- **Business & Security Impact:** Configuring Gunicorn with high worker and thread counts alongside persistent connections (`CONN_MAX_AGE=60`) can exhaust PostgreSQL's `max_connections` (100) under peak load.
- **Exploitability & Prerequisites:** Low. High concurrent traffic spikes.
- **Tenant Isolation Implications:** Database connection pool exhaustion affecting all tenants.
- **Proposed Technical Remediation:** Introduce PgBouncer connection pooler in transaction pooling mode; calibrate `max_connections = 200` in PostgreSQL and align Gunicorn worker counts.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Standard production connection pooling architecture.
- **Required Automated Tests:**
  - `test_database_connection_pool_under_concurrency`
  - `test_pgbouncer_transaction_mode_compatibility`

#### FAM-001 — Deleting Student Family Link Leaves Orphaned Parent Accounts
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Identity Hygiene | **Complexity:** **Low**
- **Affected Application / Modules:** `families`
- **Source Files & Line References:**
  - [`backend/families/views.py:60-100`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/families/views.py)
- **Business & Security Impact:** When the last student link for a family is unlinked or deleted, the parent `accounts.User` remains active with zero linked children, cluttering identity tables.
- **Exploitability & Prerequisites:** Low. Benign orphan record accumulation.
- **Tenant Isolation Implications:** Identity hygiene across tenant and public schema.
- **Proposed Technical Remediation:** Add post-delete check on `StudentFamilyMember`: if parent user has zero active student links across all tenants, mark tenant role inactive or flag for review.
- **Dependencies on Other Findings:** DB-001
- **Regression Risk & Blast Radius:** Low. Does not delete global user; safely marks tenant link inactive.
- **Required Automated Tests:**
  - `test_unlinking_last_student_deactivates_tenant_parent_role`
  - `test_parent_with_multiple_children_retains_access`

#### FIN-003 — Expense Bank Account API Exposes Full Bank Account and IFSC Details
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Potential Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `expenses`
- **Source Files & Line References:**
  - [`backend/expenses/serializers.py:60-95`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/expenses/serializers.py)
- **Business & Security Impact:** Non-finance staff viewing expense payees can view complete unmasked bank account numbers and IFSC routing codes.
- **Exploitability & Prerequisites:** Low. Internal data exposure.
- **Tenant Isolation Implications:** Vendor banking privacy within tenant.
- **Proposed Technical Remediation:** Mask bank account numbers (`**** **** 1234`) in standard serializers; expose full unmasked details only to users holding `manage_finance` permission.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Normal expense submission only requires payee name and masked account confirmation.
- **Required Automated Tests:**
  - `test_expense_bank_account_masked_for_general_staff`
  - `test_finance_admin_sees_unmasked_account`

#### LIB-002 — Students and Parents Lack Dedicated Self-Service Library Endpoints
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Functional Limitation | **Complexity:** **Low**
- **Affected Application / Modules:** `library`
- **Source Files & Line References:**
  - [`backend/library/views.py:85-125`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/library/views.py)
  - [`backend/library/urls.py:20-40`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/library/urls.py)
- **Business & Security Impact:** Students and parents cannot view their issued books, due dates, or outstanding library fines without broad staff library permissions.
- **Exploitability & Prerequisites:** None. Functional gap.
- **Tenant Isolation Implications:** Data access scope within tenant.
- **Proposed Technical Remediation:** Implement `/api/library/my-borrowed-books/` filtering loans strictly by `request.user.student`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. New scoped endpoint.
- **Required Automated Tests:**
  - `test_student_views_own_borrowed_books`
  - `test_student_cannot_view_others_borrowed_books`

#### NOTIF-001 — Web Push Subscriptions Are Not Revoked Upon User Deactivation
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Token Hygiene | **Complexity:** **Low**
- **Affected Application / Modules:** `notifications`
- **Source Files & Line References:**
  - [`backend/notifications/push_views.py:60-90`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/notifications/push_views.py)
  - [`backend/notifications/models.py:25-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/notifications/models.py)
- **Business & Security Impact:** When a user account is deactivated or unassigned, existing Web Push subscription records remain in database, resulting in push dispatches to devices after access revocation.
- **Exploitability & Prerequisites:** Low. Requires previous device push subscription.
- **Tenant Isolation Implications:** Notification targeting accuracy within tenant.
- **Proposed Technical Remediation:** Deactivate or delete related `WebPushSubscription` records when `user.is_active` becomes False or when staff/student is terminated.
- **Dependencies on Other Findings:** STF-001
- **Regression Risk & Blast Radius:** Low. Inactive users should not receive push alerts.
- **Required Automated Tests:**
  - `test_user_deactivation_deletes_push_subscriptions`
  - `test_push_dispatch_omits_inactive_recipients`

#### ORG-002 — TenantMainMiddleware Resolves Inactive Organizations Without Status Check
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Architectural Defect | **Complexity:** **Low**
- **Affected Application / Modules:** `organizations`
- **Source Files & Line References:**
  - [`backend/organizations/models.py:30-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/organizations/models.py)
  - [`backend/config/settings.py:153`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/settings.py)
- **Business & Security Impact:** `TenantMainMiddleware` sets `connection.set_tenant(tenant)` even if `tenant.is_active=False`, allowing inactive or delinquent schools to serve read-only routes or API errors.
- **Exploitability & Prerequisites:** Low. Users in suspended schools can still query public endpoints.
- **Tenant Isolation Implications:** Tenant lifecycle enforcement at the gateway level.
- **Proposed Technical Remediation:** In custom tenant middleware subclass, check `if not tenant.is_active: raise SuspendedTenantException()` returning a clean HTTP 403 Forbidden with suspended message.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Active tenants completely unaffected.
- **Required Automated Tests:**
  - `test_inactive_tenant_domain_rejected_with_403`
  - `test_active_tenant_domain_resolved_successfully`

#### PMT-001 — VerifyPaymentView Allows Unauthenticated Probing of Transaction IDs
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** State Probing | **Complexity:** **Low**
- **Affected Application / Modules:** `payments`
- **Source Files & Line References:**
  - [`backend/payments/views.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/payments/views.py)
- **Business & Security Impact:** Public callback endpoint `/api/payments/verify/` lacks rate limiting, allowing brute-force polling of payment transaction identifiers.
- **Exploitability & Prerequisites:** Medium. Automated probing of sequential or guessed IDs.
- **Tenant Isolation Implications:** Public payment verification surface.
- **Proposed Technical Remediation:** Apply `throttle_classes = [ScopedRateThrottle]` with `throttle_scope = 'online_payment_verify'` (`30/min`). Mandate gateway signature verification before database lookup.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Gateways only post one callback per transaction.
- **Required Automated Tests:**
  - `test_payment_verify_throttling_enforced`
  - `test_payment_verify_signature_validation`

#### PTM-001 — Parent PTM Session Discovery Filters by Grade but Omits Section Filtering
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Potential Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `ptm`
- **Source Files & Line References:**
  - [`backend/ptm/views.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/ptm/views.py)
- **Business & Security Impact:** Parent viewing available PTM slots sees all sessions across the grade level, including other sections, leading to confusion and inadvertent bookings with the wrong class teacher.
- **Exploitability & Prerequisites:** Low. Minor scheduling inconvenience.
- **Tenant Isolation Implications:** PTM meeting privacy within tenant.
- **Proposed Technical Remediation:** Filter PTM sessions by both `grade` and `section` matching the student's active enrollment.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Aligns PTM booking strictly with student's assigned section teacher.
- **Required Automated Tests:**
  - `test_ptm_session_discovery_filters_by_section`
  - `test_parent_books_correct_section_teacher`

#### QB-002 — Question Model Lacks Support for Images, Diagrams, or Formula Rendering
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Functional Limitation | **Complexity:** **Low**
- **Affected Application / Modules:** `question_bank`
- **Source Files & Line References:**
  - [`backend/question_bank/models.py:40-75`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/models.py)
  - [`backend/question_bank/serializers.py:30-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/serializers.py)
- **Business & Security Impact:** STEM questions cannot store diagrams, geometry figures, or LaTeX math equations, limiting usefulness for science and math curricula.
- **Exploitability & Prerequisites:** None. Functional limitation.
- **Tenant Isolation Implications:** Question content within tenant.
- **Proposed Technical Remediation:** Add `diagram` ImageField (optional) and support KaTeX/LaTeX Markdown syntax in `question_text`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Backwards compatible optional field.
- **Required Automated Tests:**
  - `test_question_diagram_upload_and_latex_support`
  - `test_text_only_question_compatibility`

#### QB-003 — Lack of Bulk Import Capability (CSV/Excel/QTI) for Authoring Questions
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Functional Limitation | **Complexity:** **Medium**
- **Affected Application / Modules:** `question_bank`
- **Source Files & Line References:**
  - [`backend/question_bank/views.py:80-120`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/views.py)
  - [`backend/question_bank/urls.py:20-40`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/urls.py)
- **Business & Security Impact:** Teachers must manually enter questions one by one through the UI; bulk authoring via spreadsheets or standard QTI export is unsupported.
- **Exploitability & Prerequisites:** None. Usability enhancement.
- **Tenant Isolation Implications:** Bulk data ingestion within tenant.
- **Proposed Technical Remediation:** Add `BulkImportQuestionsView` parsing CSV/Excel format with validation against question types and options.
- **Dependencies on Other Findings:** CORE-001
- **Regression Risk & Blast Radius:** Low. New endpoint; existing question CRUD unaffected.
- **Required Automated Tests:**
  - `test_bulk_question_import_csv`
  - `test_bulk_question_import_validation_errors`

#### QB-004 — Examination Paper Release Promotion Relies on Manual Endpoint Dispatch
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Operational Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `question_bank`
- **Source Files & Line References:**
  - [`backend/question_bank/views.py:140-175`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/views.py)
  - [`backend/config/celery.py:75-95`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/celery.py)
- **Business & Security Impact:** Question papers scheduled for future release require an administrator to trigger `/promote-due-releases/` manually, risking delayed exam releases.
- **Exploitability & Prerequisites:** None. Operational automation gap.
- **Tenant Isolation Implications:** Tenant paper release automation.
- **Proposed Technical Remediation:** Add periodic Celery Beat schedule running `promote_due_releases` hourly across all active tenants.
- **Dependencies on Other Findings:** MT-003
- **Regression Risk & Blast Radius:** Low. Automates existing validated service method.
- **Required Automated Tests:**
  - `test_promote_due_releases_celery_task`
  - `test_future_releases_not_prematurely_promoted`

#### TR-002 — Students and Parents Lack Self-Service Endpoint to View Their Transport Routes
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Functional Limitation | **Complexity:** **Low**
- **Affected Application / Modules:** `transport`
- **Source Files & Line References:**
  - [`backend/transport/views.py:70-110`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/views.py)
  - [`backend/transport/urls.py:20-40`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/urls.py)
- **Business & Security Impact:** Students and parents must hold tenant-wide `view_transport` permission to see their assigned route/bus, or lack direct access in mobile app.
- **Exploitability & Prerequisites:** None. Functional gap.
- **Tenant Isolation Implications:** Data access scope within tenant.
- **Proposed Technical Remediation:** Introduce dedicated `/api/transport/my-route/` endpoint scoped strictly to `request.user.student.studenttransport_set.all()`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. New scoped endpoint.
- **Required Automated Tests:**
  - `test_student_can_view_own_transport_route`
  - `test_student_cannot_view_other_routes`

#### TR-003 — Transport seats_taken() Does Not Filter Withdrawn Students, Leaking Capacity
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Data Integrity Gap | **Complexity:** **Low**
- **Affected Application / Modules:** `transport`
- **Source Files & Line References:**
  - [`backend/transport/services.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/services.py)
  - [`backend/transport/models.py:50-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/models.py)
- **Business & Security Impact:** Withdrawn students retain open seat allocations in route capacity calculations, preventing new students from being assigned to available bus seats.
- **Exploitability & Prerequisites:** None. Operational capacity calculation defect.
- **Tenant Isolation Implications:** Resource management within tenant.
- **Proposed Technical Remediation:** Filter `student__status='active'` in `seats_taken()` queries and automatically close open seats when a student's status changes to `WITHDRAWN`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Accurately reflects true available seat capacity.
- **Required Automated Tests:**
  - `test_withdrawn_student_does_not_consume_route_seat`
  - `test_student_withdrawal_closes_active_seat`

#### TR-004 — RouteSerializer Omits Validation of Vehicle/Driver Active Status and Document Expiry
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Operational Safety | **Complexity:** **Low**
- **Affected Application / Modules:** `transport`
- **Source Files & Line References:**
  - [`backend/transport/serializers.py:35-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/serializers.py)
- **Business & Security Impact:** Vehicles with expired fitness/insurance or drivers with expired licenses or inactive status can be assigned to active school bus routes.
- **Exploitability & Prerequisites:** None. Safety and compliance oversight.
- **Tenant Isolation Implications:** Campus transit safety within tenant.
- **Proposed Technical Remediation:** In `RouteSerializer.validate()`, verify `vehicle.is_active`, `vehicle.insurance_expiry >= today`, `driver.is_active`, and `driver.license_expiry >= today`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Prevents invalid or illegal vehicle assignments.
- **Required Automated Tests:**
  - `test_route_assignment_rejects_expired_driver_license`
  - `test_route_assignment_rejects_inactive_vehicle`

#### TR-005 — Monthly Transport Billing and Document Alerts Lack Celery Beat Automation
- **Priority:** **P3** | **Severity:** **Informational** | **Classification:** Operational Gap | **Complexity:** **Low**
- **Affected Application / Modules:** `transport`
- **Source Files & Line References:**
  - [`backend/transport/tasks.py:15-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/tasks.py)
  - [`backend/config/celery.py:45-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/celery.py)
- **Business & Security Impact:** Transport billing runs and expiring document checks must be manually dispatched via HTTP endpoints rather than running automatically on the 1st of each month.
- **Exploitability & Prerequisites:** None. Operational efficiency gap.
- **Tenant Isolation Implications:** Background task scheduling per tenant.
- **Proposed Technical Remediation:** Configure Celery Beat periodic task schedules for `generate_monthly_transport_bills` and `check_expiring_transport_documents`.
- **Dependencies on Other Findings:** MT-003
- **Regression Risk & Blast Radius:** Low. Automates existing validated service functions.
- **Required Automated Tests:**
  - `test_monthly_transport_billing_celery_task`
  - `test_document_expiry_alert_dispatch`

#### TT-003 — PeriodSerializer Omits Chronological Start/End Time Validation
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Data Integrity Gap | **Complexity:** **Low**
- **Affected Application / Modules:** `timetable`
- **Source Files & Line References:**
  - [`backend/timetable/serializers.py:25-55`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/timetable/serializers.py)
- **Business & Security Impact:** A period can be created with `start_time >= end_time`, corrupting schedule grid layouts and period sequence displays in the UI.
- **Exploitability & Prerequisites:** None. Data entry validation defect.
- **Tenant Isolation Implications:** Timetable schema validity within tenant.
- **Proposed Technical Remediation:** Add validator in `PeriodSerializer.validate()` ensuring `start_time < end_time`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Enforces chronological order.
- **Required Automated Tests:**
  - `test_period_start_time_must_precede_end_time`
  - `test_valid_period_creation`

#### TT-004 — validate_timetable_entry Does Not Check Room Capacity Against Class Enrollment
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Functional Limitation | **Complexity:** **Low**
- **Affected Application / Modules:** `timetable`
- **Source Files & Line References:**
  - [`backend/timetable/services.py:80-120`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/timetable/services.py)
- **Business & Security Impact:** A class with 40 students can be scheduled into a lab or room with capacity for only 20 students without warning.
- **Exploitability & Prerequisites:** None. Scheduling optimization gap.
- **Tenant Isolation Implications:** Classroom capacity allocation within tenant.
- **Proposed Technical Remediation:** In `validate_timetable_entry()`, compare `entry.classroom.capacity` with `class_group.active_students_count`; return non-blocking warning or validation error if exceeded.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Helps prevent overcrowded room assignments.
- **Required Automated Tests:**
  - `test_timetable_entry_checks_room_capacity`
  - `test_oversized_class_allocation_warning`

#### TT-005 — Substitution Assignment Checks Recurring Schedule but Ignores Date Conflicts
- **Priority:** **P3** | **Severity:** **Low** | **Classification:** Operational Risk | **Complexity:** **Low**
- **Affected Application / Modules:** `timetable`
- **Source Files & Line References:**
  - [`backend/timetable/services.py:140-180`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/timetable/services.py)
- **Business & Security Impact:** When assigning a substitute teacher, validation checks if teacher has a regular class at that time, but fails to check if teacher was already assigned another substitution on that exact date.
- **Exploitability & Prerequisites:** None. Double-booking conflict.
- **Tenant Isolation Implications:** Staff assignment accuracy within tenant.
- **Proposed Technical Remediation:** Check `Substitution.objects.filter(date=target_date, period=target_period, substitute_teacher=teacher).exists()` before creating substitution.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Eliminates teacher double-booking.
- **Required Automated Tests:**
  - `test_substitution_rejects_already_booked_substitute`
  - `test_valid_substitution_assignment`

### 3.5 Priority P4 Findings (5 Items)

#### MT-002 — Django Superuser Bypasses Tenant Membership Checks (By-Design Django Admin Behavior)
- **Priority:** **P4** | **Severity:** **Low** | **Classification:** Informational / Policy | **Complexity:** **Low**
- **Affected Application / Modules:** `accounts, core`
- **Source Files & Line References:**
  - [`backend/accounts/tenant_access.py:25-45`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/tenant_access.py)
- **Business & Security Impact:** Django `is_superuser=True` flags bypass tenant membership validation, allowing platform superadmins to access all tenant APIs by design.
- **Exploitability & Prerequisites:** None. Intended platform superuser capability.
- **Tenant Isolation Implications:** Superadmin platform governance.
- **Proposed Technical Remediation:** Preserve by-design superuser behavior; introduce dedicated audit log whenever a global superuser accesses a tenant schema, and provide setting `SUPERUSER_TENANT_STRICT_MODE`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Explicit audit trail without breaking superadmin support operations.
- **Required Automated Tests:**
  - `test_superuser_access_logs_audit_trail`
  - `test_standard_user_strictly_bound_to_tenant`

#### MT-004 — Private Media Files Rely on Nginx X-Accel-Redirect; Storage Fallback Defense-in-Depth
- **Priority:** **P4** | **Severity:** **Low** | **Classification:** Defense-in-Depth | **Complexity:** **Low**
- **Affected Application / Modules:** `core, storage`
- **Source Files & Line References:**
  - [`backend/core/media_views.py:30-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/core/media_views.py)
  - [`deploy/nginx/conf.d/schoolsansar.conf:35-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/deploy/nginx/conf.d/schoolsansar.conf)
- **Business & Security Impact:** Private media protection relies on Nginx reverse proxy configuration (`USE_X_ACCEL_REDIRECT=True`); in direct development or misconfigured reverse proxies, private media could be exposed if static files are misrouted.
- **Exploitability & Prerequisites:** Low. Defense-in-depth architectural hardening.
- **Tenant Isolation Implications:** Confidential document protection.
- **Proposed Technical Remediation:** Enforce fallback in Django storage backend: if `X-Accel-Redirect` is disabled outside production, stream file via chunked Django response with explicit authentication verification.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Preserves performant X-Accel in prod, adds safe dev fallback.
- **Required Automated Tests:**
  - `test_private_media_served_via_x_accel_in_production`
  - `test_private_media_requires_auth_in_fallback`

#### PROF-002 — Cross-Schema Organization Mutation in InstitutionProfileView Without Atomic Block
- **Priority:** **P4** | **Severity:** **Low** | **Classification:** Architectural Gap | **Complexity:** **Low**
- **Affected Application / Modules:** `profiles`
- **Source Files & Line References:**
  - [`backend/profiles/views.py:75-105`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/profiles/views.py)
- **Business & Security Impact:** `InstitutionProfileView.patch` updates both `tenant` (in public schema) and `InstitutionProfile` (in tenant schema) on the same database connection without wrapping both saves in an atomic transaction block.
- **Exploitability & Prerequisites:** Low. Failure between saves is rare but could leave inconsistent organization names.
- **Tenant Isolation Implications:** Consistency between tenant organization metadata and local profile.
- **Proposed Technical Remediation:** Wrap dual write in `with transaction.atomic(using='default'): tenant.save(); profile.save()`, ensuring atomic rollback if either save fails.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Both models share `default` database connection; atomic block guarantees consistency.
- **Required Automated Tests:**
  - `test_institution_profile_update_is_atomic`
  - `test_institution_profile_rollback_on_failure`

#### PROF-003 — Profile Avatar Upload Omits EXIF Metadata Stripping and Deep Magic-Byte Verification
- **Priority:** **P4** | **Severity:** **Informational** | **Classification:** Defense-in-Depth / Upload Hygiene | **Complexity:** **Low**
- **Affected Application / Modules:** `profiles`
- **Source Files & Line References:**
  - [`backend/profiles/serializers.py:40-75`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/profiles/serializers.py)
- **Business & Security Impact:** Uploaded avatars retain GPS coordinates and camera metadata in EXIF data; while Django's `ImageField` and Pillow guarantee file is an image and Nginx serves with `nosniff`, metadata hygiene is omitted.
- **Exploitability & Prerequisites:** Low. User privacy leakage via EXIF coordinates in uploaded photos.
- **Tenant Isolation Implications:** User avatar privacy defense-in-depth.
- **Proposed Technical Remediation:** In `ProfileSerializer.validate_avatar()`, re-encode image via Pillow (`Image.open(file).save(buffer, format='PNG')`), cleanly stripping all EXIF metadata and verifying image bytes.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Transparent image sanitation on upload.
- **Required Automated Tests:**
  - `test_avatar_upload_strips_exif_metadata`
  - `test_invalid_avatar_bytes_rejected`

#### TT-002 — Timetable ViewSets Omit Explicit Public Schema Rejection Defense-in-Depth Guard
- **Priority:** **P4** | **Severity:** **Low** | **Classification:** Defense-in-Depth | **Complexity:** **Low**
- **Affected Application / Modules:** `timetable`
- **Source Files & Line References:**
  - [`backend/timetable/views.py:25-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/timetable/views.py)
- **Business & Security Impact:** While `django-tenants` and URL routing keep timetable routes in tenant schemas, timetable ViewSets omit explicit defense-in-depth check `if connection.schema_name == 'public': raise NotFound()`.
- **Exploitability & Prerequisites:** None. Preempted by URL routing and database routers.
- **Tenant Isolation Implications:** Defense-in-depth tenant boundary assertion.
- **Proposed Technical Remediation:** Add `TenantOnlyMixin` (or `if connection.schema_name == 'public': raise NotFound()`) in `initial()` of `TimetableBaseViewSet`.
- **Dependencies on Other Findings:** None
- **Regression Risk & Blast Radius:** Low. Ensures timetable routes can never be executed on public domain.
- **Required Automated Tests:**
  - `test_timetable_viewset_rejects_public_schema_call`
  - `test_timetable_viewset_runs_in_tenant_schema`

---

## 4. Shared Architectural Fixes & Unified Engineering Pillars

Rather than implementing 62 isolated patches, the remediation architecture identifies **10 shared engineering pillars** resolving multiple findings through unified foundational enhancements:

### 4.1 Pillar 1: Authentication, Session & Token Lifecycle (`STF-001`, `ACC-001`, `ACC-002`, `AUTH-003`, `R-003`)
- **Core Defect:** Inconsistent token revocation, ambient cookie CSRF exposure, missing backend password change enforcement, and credential evaluation prior to tenant membership checks.
- **Unified Solution:** Centralize session management in `accounts.services.jwt_session`:
  1. Unified token revocation: `_blacklist_all_refresh_tokens_for_user(user)` invoked on password change, password reset, user deactivation, and staff termination.
  2. Multi-layer CSRF defense in `JWTCookieAuthentication`: Origin/Referer verification, `CSRFCheck` integration, and DRF parser restriction.
  3. Pre-authentication tenant check: verify tenant membership before invoking `check_password()` in `TenantUsernameBackend`.
  4. Backend enforcement: `IsTenantMember` blocks non-auth endpoints when `needs_password_change=True`.

### 4.2 Pillar 2: Centralized RBAC Core & Role Caching (`DB-001`, `ROL-001`, `ROL-002`, `AUTH-005`, `COURSE-001`)
- **Core Defect:** Inactive role permissions cached across 8 applications, mutable system roles, missing administrative UserRole API, and bundled view/edit/delete permissions.
- **Unified Solution:**
  1. Filter `is_active=True` in `roles.cache.get_user_permissions()` and `accounts.tenant_access.is_tenant_member()`, resolving `DB-001` centrally across `roles`, `inventory`, `library`, `payroll`, `question_bank`, `timetable`, `transport`, and `accounts`.
  2. Invalidate role cache on `UserRole.save()` and `UserRole.delete()`.
  3. Immutable guard on `is_system=True` roles in `RoleViewSet`.
  4. Dedicated `UserRoleViewSet` with full audit logging (`ROL-002`).
  5. Decouple permissions into distinct read vs write codenames in admissions and course content.

### 4.3 Pillar 3: Tenant Resolution, Gateway Routing & Boundary Guards (`ORG-002`, `MT-002`, `TT-002`, `MT-005`)
- **Core Defect:** Middleware resolves inactive tenants; student delete cascades across schema boundaries; missing explicit public-schema rejection.
- **Unified Solution:**
  1. Update `TenantMainMiddleware` to reject inactive organizations (`tenant.is_active=False`) with HTTP 403 Forbidden.
  2. Decouple tenant-local student deletion from global `accounts.User` records.
  3. Enforce `if connection.schema_name == 'public': raise NotFound()` across all tenant base viewsets.
  4. Add audit logging for superuser access across tenant schemas.

### 4.4 Pillar 4: Cross-Schema Transaction Consistency (`MT-005`, `PROF-002`, `STU-001`)
- **Core Defect:** Operations modifying both public and tenant schemas execute outside unified transaction blocks.
- **Unified Solution:** Wrap dual-schema model mutations in `with transaction.atomic(using='default'):`, taking advantage of the shared underlying PostgreSQL connection while guaranteeing all-or-nothing rollback.

### 4.5 Pillar 5: Financial State Machine & Concurrency Row-Locks (`FIN-001`, `FIN-002`, `FIN-003`, `CORE-002`, `BIL-001`, `FEE-001`, `PAR-001`, `PAY-002`, `PMT-001`)
- **Core Defect:** Unlocked payment allocation racing against fee cancellation, direct CRUD mutation of expense voucher status, duplicate opening fee creation, unvalidated billing cycles, and unthrottled payment probing.
- **Unified Solution:**
  1. Explicit row-level locking (`select_for_update`) during fee allocation, cancellation, and updates.
  2. Read-only `status` on `ExpenseVoucherSerializer`; transition via dedicated RPC action endpoints (`/approve/`, `/cancel/`).
  3. Natural idempotency keys on bulk fee imports.
  4. Periodic Celery task to auto-expire abandoned `OnlinePaymentOrder` rows.
  5. Throttling and gateway signature validation on `/api/payments/verify/`.

### 4.6 Pillar 6: Operational Workflow State Machines & Concurrency Locks (`FO-001`, `FO-002`, `ACAD-001`, `EXAM-001`, `ATT-001`)
- **Core Defect:** CRUD writes on gate pass status, concurrent gate pass exit/cancel race, overlapping academic years, unconstrained exam room allocation, and flawed boolean parsing.
- **Unified Solution:**
  1. Read-only gate pass status + dedicated transition actions with row locking.
  2. PostgreSQL `ExclusionConstraint` on academic year start/end dates.
  3. Row locking on `Room` and `ExamSitting` during capacity allocation.
  4. Standardized `serializers.BooleanField` parser for attendance locking.

### 4.7 Pillar 7: Media, File Ingestion & Antivirus Security (`AUTH-009`, `PROF-003`, `CORE-001`, `MT-004`)
- **Core Defect:** ClamAV fails open when disabled, avatars contain unstripped EXIF metadata, XLSX expands memory before row capping, and media storage relies solely on Nginx.
- **Unified Solution:**
  1. Fail-closed ClamAV policy: reject uploads with HTTP 503 if scanner is unreachable outside DEBUG/test.
  2. Re-encode uploaded images via Pillow to cleanly strip EXIF metadata.
  3. Stream XLSX imports using openpyxl `read_only=True` to enforce the 5,000-row cap incrementally.
  4. Verified fallback response in Django media view if `X-Accel-Redirect` is disabled.

### 4.8 Pillar 8: Background Task Reliability & Celery Beat Scheduling (`MT-003`, `TR-005`, `QB-004`, `AUTH-007`)
- **Core Defect:** Inconsistent schema restoration in Celery tasks, missing scheduled automation for transport billing and exam release, and Web Push SSRF risk.
- **Unified Solution:**
  1. Standardized `TenantTask` base class wrapping task execution in `schema_context(tenant.schema_name)` with guaranteed restoration.
  2. Celery Beat periodic task schedules for monthly transport billing runs and hourly exam paper release promotion.
  3. Hostname allowlist validation for Web Push subscription endpoints.

### 4.9 Pillar 9: API Throttling & Public Surface Abuse Prevention (`ORG-001`, `CERT-001`, `PMT-001`, `STU-002`, `AUTH-001`)
- **Core Defect:** Unthrottled public endpoints exposing tenant subdomains, certificate verification, payment verification, account verification, and bulk portal activation.
- **Unified Solution:**
  1. Standardize DRF `ScopedRateThrottle` across all unauthenticated views:
     - `CheckDomainView`: `30/min`
     - `VerifyCertificateView`: `60/min`
     - `VerifyPaymentView`: `30/min`
     - `VerifyAccountView`: `10/min`
  2. Asynchronous chunked processing for bulk portal activations.

### 4.10 Pillar 10: Credential Masking, Data Hygiene & Least Privilege (`AUTH-002`, `AUTH-004`, `AUTH-006`, `AUTH-008`, `FIN-003`, `FAM-001`, `NOTIF-001`)
- **Core Defect:** Directory list endpoints exposing credentials, tokens in query URLs, permanent candidate hashes, complete medical records in classroom alerts, unmasked bank accounts, and orphan parent/push records.
- **Unified Solution:**
  1. Omit credential fields from all list/retrieve serializers; issue credentials strictly one-time.
  2. Header-based token delivery (`Authorization: Bearer` or `X-Admission-Token`).
  3. 90-day expiration on candidate tracking tokens.
  4. Role-specific serializers masking sensitive clinical history and bank account numbers.
  5. Post-delete hooks deactivating orphan family parent links and obsolete push subscriptions.

---

## 5. Multi-Tenant Database Safety & Transaction Boundary Principles

Every remediation in Phase 4 must adhere to these five architectural rules:
1. **Schema Context Isolation:** Never execute ORM queries without an explicit tenant context. In Celery tasks, always utilize `schema_context(schema_name)` within a `try...finally` construct.
2. **Cross-Schema Cascade Prohibition:** Physical foreign keys between tenant schemas and the `public` schema are prohibited (`db_constraint=False`). Deleting a record in a tenant schema must never cascade to delete or modify records in the `public` schema.
3. **Single-Connection Transaction Boundaries:** Because `DATABASES['default']` serves both `public` and tenant schemas via `SET search_path`, multi-model operations spanning `public` (e.g. `Organization`) and tenant schemas (e.g. `InstitutionProfile`) can and must be wrapped in `transaction.atomic(using='default')` to guarantee all-or-nothing atomicity.
4. **Row-Level Concurrency Locking:** Any business action that checks and mutates balances, seats, or capacities must acquire an explicit row-level lock (`select_for_update()`) on the controlling entity within an atomic transaction.
5. **Zero-Downtime Migration Protocol:** Additive migrations only (nullable fields, separate tables). Never drop or rename columns in the same release as application code changes.

---

## 6. Planning Phase Governance & Execution Boundary Confirmation

- **Tracked Application Code Modified:** Exactly **0** lines.
- **Database Migrations Created or Executed:** Exactly **0**.
- **Database Queries or Writes Performed:** Exactly **0**.
- **Runtime Tests Executed:** Exactly **0**.
- **Server or Nginx Infrastructure Changed:** Exactly **0**.
- **Next Step:** Review `PHASE_4_IMPLEMENTATION_BATCHES.md` and `PHASE_4_RISK_AND_DEPENDENCY_MATRIX.md` before approving implementation of Batch 1.