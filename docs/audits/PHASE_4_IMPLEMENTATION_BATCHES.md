# Phase 4.1 — Comprehensive Remediation Implementation Batches

**Repository:** EduSekai / School Sansar (`d:/MAIN-GIT-CLONE-REPOS/ERP`)  
**Role:** Principal Software Architect, Application Security Lead, and Technical Project Manager  
**Execution Mode:** **STRICT READ-ONLY PLANNING ONLY** (Zero application code modified, zero tests executed, zero database operations)  
**Audit Baseline:** **Phase 3.4.2 Qualified Audit Baseline** (62 Canonical Findings, 11 Batches)  

---

## 1. Remediation Batching Strategy & Execution Methodology

### 1.1 Sequencing Principles
To ensure continuous multi-tenant database safety and minimize regression risks across all 33 Django applications, the 62 canonical findings are organized into **11 strictly ordered implementation batches** following a Directed Acyclic Graph (DAG) dependency flow:

```
[ Batch 1: P0 Tenant Isolation & Auth Life-Cycle ]
        │
        ├──────────────────────────┐
        ▼                          ▼
[ Batch 2: RBAC Core ]      [ Batch 3: Ambient Cookie CSRF ]
        │                          │
        ├──────────────────────────┼──────────────────────────┐
        ▼                          ▼                          ▼
[ Batch 4: Public Ingress ] [ Batch 5: Financial Locks ] [ Batch 7: Media & Uploads ]
        │                          │                          │
        ▼                          ▼                          ▼
[ Batch 8: Celery Tasks ]   [ Batch 6: Workflow Locks ]  [ Batch 9: Identity Privacy ]
        │                          │                          │
        └──────────────────────────┼──────────────────────────┘
                                   ▼
                     [ Batch 10: Domain Integrity ]
                                   │
                                   ▼
                     [ Batch 11: Deployment & Self-Service ]
```

### 1.2 Batch Gating & Definition of Done
No subsequent batch may begin implementation until the active batch satisfies four mandatory exit criteria:
1. **Zero Tracked Diff Outside Specified Files:** Changes are strictly confined to the files declared in the batch specification.
2. **Passing Automated Multi-Tenant Test Suite:** Unit, integration, and cross-schema isolation test suites run green without regression.
3. **Documented Rollback Validation:** The rollback procedure is verified against a staging clone database.
4. **Audit Ledger Synchronization:** `API_IMPLEMENTATION_INVENTORY.md` status updated to reflect implemented and verified finding resolution.

---

## 2. Comprehensive Implementation Batches (Batches 1 to 11)

### 2.1 Batch 1 — P0 Critical Tenant Isolation & Credential Life-Cycle
- **Target Priority:** **P0 / P1** | **Finding Count:** **4 Findings**
- **Included Canonical Findings:**
  - **`STF-001`** [Critical - Confirmed Source Defect]: Terminated Staff Retains Active User Login and Valid Sessions
  - **`MT-005`** [High - Confirmed Source Defect]: Cross-Schema Identity Cascade on Local Student Deletion
  - **`ACC-001`** [High - Confirmed Source Defect]: ChangePasswordView Omits Refresh Token Blacklist Revocation
  - **`ACC-002`** [High - Confirmed Source Defect]: TenantUsernameBackend Verifies Password Without Tenant Membership Check
- **Technical Justification & Grouping Logic:** Resolves fundamental credential persistence and catastrophic cross-schema cascade destruction. Terminated staff retain access (STF-001), deleting a local student cascades to destroy global User credentials (MT-005), password change omits refresh token blacklist revocation (ACC-001), and backend checks password before tenant membership (ACC-002).
- **Required Prerequisites:** None (Foundational Phase).
- **Affected Backend Files & Line References:**
  - [`backend/staff/views.py:120-160`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/views.py)
  - [`backend/staff/models.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/models.py)
  - [`backend/staff/services.py:80-115`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/services.py)
  - [`backend/students/models.py:270-305`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/models.py)
  - [`backend/students/signals.py:15-40`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/signals.py)
  - [`backend/accounts/views.py:180-215`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py)
  - [`backend/accounts/backends.py:30-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/backends.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/features/staff/components/StaffTerminationDialog.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/staff/components/StaffTerminationDialog.tsx)
  - [`tenant_frontend/src/features/auth/hooks/useChangePassword.ts`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/auth/hooks/useChangePassword.ts)
- **Database & Migration Impact:** Zero schema migrations required. Removes physical foreign-key cascades/signals from `students.Student` to `accounts.User` (`db_constraint=False`).
- **API Compatibility & Breaking Change Risks:** Fully backwards-compatible. Staff termination returns status; password change returns standard 200 OK while revoking other device sessions.
- **Regression Testing Protocols:**
  - `backend/staff/tests_lifecycle.py:test_staff_termination_deactivates_user_and_revokes_tokens`
  - `backend/students/tests_isolation.py:test_student_deletion_preserves_global_user`
  - `backend/accounts/tests_auth.py:test_change_password_blacklists_all_refresh_tokens`
  - `backend/accounts/tests_backends.py:test_tenant_backend_checks_membership_before_password`
- **Rollback Considerations:** Revert view methods in staff and accounts; restore signal handlers. No database rollback required.
- **Definition of Done (Batch Exit Criteria):** Automated tests confirm terminated staff cannot refresh tokens or authenticate; student deletion leaves global User intact; password change immediately invalidates all active sessions.

### 2.2 Batch 2 — Centralized RBAC Core & System Role Protection
- **Target Priority:** **P1 / P2** | **Finding Count:** **3 Findings**
- **Included Canonical Findings:**
  - **`DB-001`** [High - Confirmed Source Defect]: Inactive UserRole Retains Permissions via Role Cache
  - **`ROL-001`** [High - Confirmed Source Defect]: System Roles Permit Permission Mutation via API
  - **`ROL-002`** [Medium - Administrative Gap]: Missing Direct Administrative UserRole Management and Audit API
- **Technical Justification & Grouping Logic:** Fixes inactive role permissions caching centrally across the platform (resolving historical aliases across 8 apps: inventory, library, payroll, question_bank, timetable, transport, accounts), locks system roles against API mutation (ROL-001), and establishes administrative UserRole CRUD with auditing (ROL-002).
- **Required Prerequisites:** Batch 1 (Requires clean credential lifecycle baseline).
- **Affected Backend Files & Line References:**
  - [`backend/roles/models.py:52`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/models.py)
  - [`backend/roles/cache.py:39-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/cache.py)
  - [`backend/roles/views.py:40-130`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/views.py)
  - [`backend/roles/serializers.py:25-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/serializers.py)
  - [`backend/roles/urls.py:15-35`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/urls.py)
  - [`backend/accounts/tenant_access.py:41-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/tenant_access.py)
  - [`backend/accounts/backends.py:56-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/backends.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/features/roles/components/RoleFormDialog.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/roles/components/RoleFormDialog.tsx)
  - [`tenant_frontend/src/features/roles/components/UserRoleManagementTable.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/roles/components/UserRoleManagementTable.tsx)
- **Database & Migration Impact:** Zero schema migrations. Cache key versioning and invalidation hooks added to `UserRole` model.
- **API Compatibility & Breaking Change Risks:** System role update/delete requests return HTTP 403 Forbidden. New `/api/roles/user-roles/` endpoint added.
- **Regression Testing Protocols:**
  - `backend/roles/tests_permissions.py:test_inactive_user_role_grants_no_permissions`
  - `backend/roles/tests_permissions.py:test_system_role_cannot_be_mutated_or_deleted`
  - `backend/roles/tests_user_roles.py:test_user_role_management_api_audit_logging`
  - `backend/inventory/tests_security.py:test_inactive_role_blocked_in_inventory`
  - `backend/transport/tests_security.py:test_inactive_role_blocked_in_transport`
- **Rollback Considerations:** Revert cache filtering and role serializer guards. Restore previous RoleViewSet.
- **Definition of Done (Batch Exit Criteria):** Deactivating a UserRole immediately strips all permissions across all 8 apps; system roles cannot be modified via API; user roles can be administered with full audit logging.

### 2.3 Batch 3 — Ambient Cookie CSRF & Multi-Layer Request Security
- **Target Priority:** **P1 / P3** | **Finding Count:** **4 Findings**
- **Included Canonical Findings:**
  - **`R-003`** [Medium - Potential Risk (Conditional CSRF)]: Ambient Cookie JWT Authentication Lacks CSRF and Origin Validation
  - **`AUTH-001`** [Medium - Confirmed Source Defect]: Public Verify-Account Endpoint Validates Password and Exposes Credential Oracle
  - **`AUTH-003`** [Medium - Confirmed Source Defect]: Mandatory Password Change Flag Enforced Only in Frontend
  - **`AUTH-004`** [Low - Confirmed Source Defect]: Admission Capability Tokens Accepted via URL Query Parameter
- **Technical Justification & Grouping Logic:** Neutralizes ambient cookie forgery across sibling subdomains (R-003), eliminates public credential oracle in account verification (AUTH-001), enforces mandatory password changes at the backend API level (AUTH-003), and transitions capability tokens from URLs to headers (AUTH-004).
- **Required Prerequisites:** Batch 1, Batch 2.
- **Affected Backend Files & Line References:**
  - [`backend/accounts/authentication.py:7-24`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/authentication.py)
  - [`backend/accounts/utils/jwt_cookies.py:10-26`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/utils/jwt_cookies.py)
  - [`backend/accounts/views.py:90-180`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py)
  - [`backend/accounts/tenant_access.py:25-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/tenant_access.py)
  - [`backend/students/views.py:40-75`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/views.py)
  - [`backend/config/settings.py:151-160,265-273`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/settings.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/lib/api/client.ts`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/lib/api/client.ts)
  - [`tenant_frontend/src/features/auth/hooks/useAuth.ts`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/auth/hooks/useAuth.ts)
  - [`tenant_frontend/src/features/admissions/services/admissionsApi.ts`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/admissions/services/admissionsApi.ts)
- **Database & Migration Impact:** None.
- **API Compatibility & Breaking Change Risks:** State-changing form POSTs without Origin matching the host or CSRF proof will be rejected. VerifyAccountView no longer returns password validation boolean.
- **Regression Testing Protocols:**
  - `backend/accounts/tests_csrf.py:test_origin_validation_blocks_cross_subdomain_post`
  - `backend/accounts/tests_csrf.py:test_csrf_check_enforced_on_cookie_auth`
  - `backend/accounts/tests_auth.py:test_verify_account_omits_password_validation`
  - `backend/accounts/tests_permissions.py:test_needs_password_change_blocks_general_api`
  - `backend/students/tests_admissions.py:test_admission_token_accepted_in_header`
- **Rollback Considerations:** Revert authenticator Origin check; restore legacy VerifyAccountView fields.
- **Definition of Done (Batch Exit Criteria):** Cross-subdomain form POSTs fail; DRF only accepts JSON by default; VerifyAccount does not validate passwords; needs_password_change is strictly enforced in backend.

### 2.4 Batch 4 — Public Surface Rate-Limiting & Gateway Route Hardening
- **Target Priority:** **P2 / P3** | **Finding Count:** **6 Findings**
- **Included Canonical Findings:**
  - **`ORG-001`** [Medium - Confirmed Source Defect]: CheckDomainView Lacks Rate Throttling, Exposing Registered Subdomains
  - **`ORG-002`** [Low - Architectural Defect]: TenantMainMiddleware Resolves Inactive Organizations Without Status Check
  - **`PMT-001`** [Low - State Probing]: VerifyPaymentView Allows Unauthenticated Probing of Transaction IDs
  - **`CERT-001`** [Low - Information Risk]: Public Certificate Verification Endpoint Lacks Rate Limiting
  - **`STU-002`** [Medium - Resource Risk]: PortalActivationView Provisions Accounts in Bulk Without Throttling or Chunking
  - **`PAR-001`** [Medium - Resource Risk]: ChildPayFeeView Generates Payment Gateway Orders On Demand Without Deduplication
- **Technical Justification & Grouping Logic:** Hardens platform ingress against automated enumeration, brute-forcing, and resource exhaustion. Restricts CheckDomainView (ORG-001), blocks inactive tenant routing at middleware (ORG-002), throttles payment verification probing (PMT-001), throttles certificate verification (CERT-001), chunks bulk portal activation (STU-002), and deduplicates child fee payment order generation (PAR-001).
- **Required Prerequisites:** Batch 1, Batch 3.
- **Affected Backend Files & Line References:**
  - [`backend/organizations/views.py:10-25`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/organizations/views.py)
  - [`backend/organizations/models.py:30-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/organizations/models.py)
  - [`backend/payments/views.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/payments/views.py)
  - [`backend/certificates/views.py:30-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/certificates/views.py)
  - [`backend/students/views.py:310-360`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/views.py)
  - [`backend/parent_portal/views.py:120-170`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/parent_portal/views.py)
  - [`backend/config/settings.py:153,321-336`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/settings.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/features/students/components/PortalActivationModal.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/students/components/PortalActivationModal.tsx)
  - [`tenant_frontend/src/features/parent/components/FeePaymentDialog.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/parent/components/FeePaymentDialog.tsx)
- **Database & Migration Impact:** None.
- **API Compatibility & Breaking Change Risks:** Public endpoints enforce standard rate limits. Inactive tenant domains return HTTP 403 Forbidden.
- **Regression Testing Protocols:**
  - `backend/organizations/tests_views.py:test_check_domain_rate_limiting`
  - `backend/organizations/tests_middleware.py:test_inactive_tenant_rejected_with_403`
  - `backend/payments/tests_views.py:test_verify_payment_throttling_and_signature`
  - `backend/certificates/tests_views.py:test_certificate_verify_throttling`
  - `backend/parent_portal/tests_views.py:test_child_pay_fee_reuses_pending_order`
- **Rollback Considerations:** Remove throttle classes from views; revert middleware inactive check.
- **Definition of Done (Batch Exit Criteria):** All public unauthenticated routes throttled; inactive tenants blocked; duplicate payment gateway order spam eliminated.

### 2.5 Batch 5 — Financial State Integrity, Concurrency & Double-Entry Consistency
- **Target Priority:** **P1 / P2 / P3** | **Finding Count:** **7 Findings**
- **Included Canonical Findings:**
  - **`FIN-001`** [High - Potential Risk]: Concurrent Fee Cancellation Races Against Payment Allocation
  - **`FIN-002`** [Medium - Confirmed Source Defect]: Expense Voucher Status Field Writable via Standard CRUD
  - **`FIN-003`** [Low - Potential Risk]: Expense Bank Account API Exposes Full Bank Account and IFSC Details
  - **`BIL-001`** [Medium - Financial Risk]: Billing PayNowView Cycle Parameter Lacks Strict Validation Against Allowed Plan Cycles
  - **`FEE-001`** [Medium - Operational Risk]: Abandoned OnlinePaymentOrder Rows Remain in PENDING State Indefinitely
  - **`PAY-002`** [Medium - Policy-Dependent]: Payroll Dual-Control Approver Setting (require_separate_approver) Can Be Bypassed
  - **`CORE-002`** [Medium - Policy-Dependent]: Repeated Opening-Fee Import Execution Creates Duplicate StudentFee Rows
- **Technical Justification & Grouping Logic:** Protects ledger integrity and financial workflows. Eliminates concurrent fee update/payment allocation race (FIN-001), enforces state-machine transition on expense vouchers (FIN-002), masks payee bank account details (FIN-003), validates billing subscription cycles (BIL-001), auto-expires abandoned payment orders (FEE-001), enforces dual-control payroll approver (PAY-002), and adds natural idempotency keys to opening fee imports (CORE-002).
- **Required Prerequisites:** Batch 1, Batch 2.
- **Affected Backend Files & Line References:**
  - [`backend/fees/views.py:80-140,280-315`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/views.py)
  - [`backend/fees/services.py:280-350`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/services.py)
  - [`backend/fees/models.py:180-255`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/models.py)
  - [`backend/fees/bulk_import.py:31,61-88`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/fees/bulk_import.py)
  - [`backend/expenses/views.py:40-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/expenses/views.py)
  - [`backend/expenses/serializers.py:30-95`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/expenses/serializers.py)
  - [`backend/billing/views.py:85-130`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/billing/views.py)
  - [`backend/payroll/views.py:110-150`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/payroll/views.py)
  - [`backend/payroll/services.py:75-110`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/payroll/services.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/features/expenses/components/ExpenseVoucherDetail.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/expenses/components/ExpenseVoucherDetail.tsx)
  - [`tenant_frontend/src/features/fees/components/FeeCollectionModal.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/fees/components/FeeCollectionModal.tsx)
  - [`tenant_frontend/src/features/payroll/components/PayrollApprovalDialog.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/payroll/components/PayrollApprovalDialog.tsx)
- **Database & Migration Impact:** Add `expires_at` field to `OnlinePaymentOrder` via tenant schema migration. Add unique index/constraint for opening fee balance idempotency.
- **API Compatibility & Breaking Change Risks:** Expense voucher status becomes read-only in CRUD; must call `/approve/`, `/cancel/`. Invalid billing cycle returns HTTP 400.
- **Regression Testing Protocols:**
  - `backend/fees/tests_concurrency.py:test_concurrent_fee_cancellation_and_payment_barrier`
  - `backend/fees/tests_import.py:test_repeated_opening_fee_import_is_idempotent`
  - `backend/expenses/tests_workflow.py:test_expense_voucher_status_read_only_in_crud`
  - `backend/payroll/tests_workflow.py:test_payroll_approval_blocks_same_preparer_and_approver`
  - `backend/billing/tests_views.py:test_pay_now_rejects_invalid_cycle`
- **Rollback Considerations:** Revert serializer read-only attributes; rollback optional migration fields.
- **Definition of Done (Batch Exit Criteria):** Concurrent fee allocations execute atomically with row locks; expense state transitions guarded; duplicate opening fee creation prevented.

### 2.6 Batch 6 — Operational State Machines, Concurrency Locks & Academic Integrity
- **Target Priority:** **P1 / P2 / P3** | **Finding Count:** **6 Findings**
- **Included Canonical Findings:**
  - **`FO-001`** [Medium - Confirmed Source Defect]: Gate Pass Status Field Writable Directly via Standard CRUD
  - **`FO-002`** [Medium - Potential Risk]: Concurrent Gate Pass Exit Confirmation and Cancellation Race
  - **`ACAD-001`** [Medium - Potential Risk]: Concurrent Academic Year Creation Bypasses Date Overlap Check
  - **`EXAM-001`** [Medium - Concurrency Race]: ExamSittingViewSet.allocate_rooms Lacks Row Locking, Risking Over-Allocation
  - **`STU-001`** [Medium - Data Integrity Gap]: Student Promotion Reversal Does Not Atomically Synchronize Fee or Exam Records
  - **`ATT-001`** [Low - Confirmed Source Defect]: Attendance Session Lock Endpoint Evaluates Input Using Python bool()
- **Technical Justification & Grouping Logic:** Enforces state machine transitions on front office gate passes (FO-001, FO-002), prevents overlapping academic years via PostgreSQL exclusion constraints (ACAD-001), prevents exam room over-allocation via row locking (EXAM-001), synchronizes fees and exams on promotion reversal (STU-001), and fixes attendance session unlock boolean parsing (ATT-001).
- **Required Prerequisites:** Batch 1, Batch 2, Batch 5.
- **Affected Backend Files & Line References:**
  - [`backend/front_office/views.py:35-120`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/front_office/views.py)
  - [`backend/front_office/serializers.py:25-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/front_office/serializers.py)
  - [`backend/front_office/models.py:40-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/front_office/models.py)
  - [`backend/academics/models.py:35-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/academics/models.py)
  - [`backend/academics/views.py:40-75`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/academics/views.py)
  - [`backend/examinations/views.py:150-185`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/examinations/views.py)
  - [`backend/students/services.py:250-320`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/services.py)
  - [`backend/attendance/views.py:85-115`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/attendance/views.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/features/front_office/components/GatePassModal.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/front_office/components/GatePassModal.tsx)
  - [`tenant_frontend/src/features/attendance/components/AttendanceLockControl.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/attendance/components/AttendanceLockControl.tsx)
- **Database & Migration Impact:** Add PostgreSQL `ExclusionConstraint` using `gist` index on `AcademicYear` date ranges across tenant schemas.
- **API Compatibility & Breaking Change Risks:** Gate pass status read-only in CRUD; attendance lock accepts strict boolean values.
- **Regression Testing Protocols:**
  - `backend/front_office/tests_workflow.py:test_gate_pass_status_read_only_and_actions`
  - `backend/front_office/tests_workflow.py:test_concurrent_gate_pass_exit_and_cancel_race`
  - `backend/academics/tests_constraints.py:test_academic_year_date_overlap_constraint`
  - `backend/examinations/tests_allocation.py:test_exam_room_allocation_row_locking`
  - `backend/students/tests_lifecycle.py:test_reverse_promotion_synchronizes_fees_and_exams`
  - `backend/attendance/tests_views.py:test_attendance_lock_boolean_parsing`
- **Rollback Considerations:** Revert database constraint migration; revert serializer read-only fields.
- **Definition of Done (Batch Exit Criteria):** Gate pass state machine strictly enforced; overlapping academic years rejected by DB; exam room seating bounded by physical capacity; attendance unlock string parsed properly.

### 2.7 Batch 7 — File Ingestion, Media Security & Malware Defense
- **Target Priority:** **P1 / P2 / P4** | **Finding Count:** **4 Findings**
- **Included Canonical Findings:**
  - **`AUTH-009`** [Medium - Confirmed Source Defect]: Disabling ClamAV Scanner in Configuration Fails Open
  - **`PROF-003`** [Informational - Defense-in-Depth / Upload Hygiene]: Profile Avatar Upload Omits EXIF Metadata Stripping and Deep Magic-Byte Verification
  - **`CORE-001`** [Medium - Potential Risk]: XLSX Import Processes Entire Workbook into Memory Before Row Cap Enforcement
  - **`MT-004`** [Low - Defense-in-Depth]: Private Media Files Rely on Nginx X-Accel-Redirect; Storage Fallback Defense-in-Depth
- **Technical Justification & Grouping Logic:** Hardens file and document processing. Configures ClamAV antivirus to fail closed outside DEBUG/test (AUTH-009), strips EXIF metadata from uploaded profile avatars (PROF-003), streams XLSX imports to enforce 5,000-row cap incrementally (CORE-001), and verifies Django media storage fallback when X-Accel-Redirect is disabled (MT-004).
- **Required Prerequisites:** Batch 1, Batch 3.
- **Affected Backend Files & Line References:**
  - [`backend/students/antivirus.py:39-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/antivirus.py)
  - [`backend/profiles/serializers.py:40-75`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/profiles/serializers.py)
  - [`backend/core/bulk_import.py:45-87`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/core/bulk_import.py)
  - [`backend/core/import_views.py:50-72`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/core/import_views.py)
  - [`backend/core/media_views.py:30-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/core/media_views.py)
  - [`backend/config/settings.py:635-641`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/settings.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/features/core/components/BulkImportDropzone.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/core/components/BulkImportDropzone.tsx)
  - [`tenant_frontend/src/features/profiles/components/AvatarUpload.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/profiles/components/AvatarUpload.tsx)
- **Database & Migration Impact:** None.
- **API Compatibility & Breaking Change Risks:** Oversized XLSX files rejected earlier with clean HTTP 400. Uploads fail with HTTP 503 if ClamAV daemon is unreachable.
- **Regression Testing Protocols:**
  - `backend/students/tests_antivirus.py:test_antivirus_fails_closed_in_production`
  - `backend/profiles/tests_avatar.py:test_avatar_upload_strips_exif_metadata`
  - `backend/core/tests_import.py:test_xlsx_import_streams_and_enforces_row_cap`
  - `backend/core/tests_media.py:test_media_storage_fallback_requires_auth`
- **Rollback Considerations:** Revert settings ClamAV fail-closed flag; restore legacy openpyxl workbook loader.
- **Definition of Done (Batch Exit Criteria):** Malware uploads blocked; avatar EXIF coordinates stripped; memory inflation on bulk import eliminated; media access strictly authenticated.

### 2.8 Batch 8 — Background Tasks, Automation & Celery Beat Scheduling
- **Target Priority:** **P1 / P2 / P3** | **Finding Count:** **4 Findings**
- **Included Canonical Findings:**
  - **`MT-003`** [Medium - Potential Risk]: Celery Tasks Executing Cross-Tenant Background Jobs May Fail to Restore Schema Context
  - **`TR-005`** [Informational - Operational Gap]: Monthly Transport Billing and Document Alerts Lack Celery Beat Automation
  - **`QB-004`** [Low - Operational Risk]: Examination Paper Release Promotion Relies on Manual Endpoint Dispatch
  - **`AUTH-007`** [Medium - Potential Risk]: Web Push Subscription Endpoint Accepts Arbitrary Caller URLs (SSRF)
- **Technical Justification & Grouping Logic:** Ensures asynchronous task isolation and time-sensitive automation. Guarantees Celery schema context restoration across tenant tasks (MT-003), schedules automated monthly transport billing (TR-005), automates scheduled question paper releases (QB-004), and validates Web Push subscription hostnames against SSRF (AUTH-007).
- **Required Prerequisites:** Batch 1, Batch 2.
- **Affected Backend Files & Line References:**
  - [`backend/core/tasks.py:20-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/core/tasks.py)
  - [`backend/transport/tasks.py:15-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/tasks.py)
  - [`backend/question_bank/views.py:140-175`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/views.py)
  - [`backend/notifications/push_views.py:23-27,42-55`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/notifications/push_views.py)
  - [`backend/notifications/push.py:46-71`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/notifications/push.py)
  - [`backend/config/celery.py:15-95`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/config/celery.py)
- **Affected Frontend Files & Components:**
  - *None (Backend-only architectural batch)*
- **Database & Migration Impact:** None.
- **API Compatibility & Breaking Change Risks:** Web Push subscription rejects unverified push provider domains.
- **Regression Testing Protocols:**
  - `backend/core/tests_tasks.py:test_celery_task_restores_schema_context_on_exception`
  - `backend/transport/tests_tasks.py:test_monthly_transport_billing_beat_schedule`
  - `backend/question_bank/tests_tasks.py:test_promote_due_releases_beat_schedule`
  - `backend/notifications/tests_push.py:test_push_subscription_rejects_internal_urls`
- **Rollback Considerations:** Remove Celery Beat schedules from celery.py; revert task decorator.
- **Definition of Done (Batch Exit Criteria):** Celery tasks guaranteed to restore tenant search_path; transport billing and question paper releases automated on schedule; SSRF blocked on push subscriptions.

### 2.9 Batch 9 — Identity & Directory Privacy, Scope Decoupling & Token Hygiene
- **Target Priority:** **P1 / P2 / P3** | **Finding Count:** **7 Findings**
- **Included Canonical Findings:**
  - **`AUTH-002`** [Medium - Confirmed Source Defect]: Directory Read Permissions Expose Plaintext Credentials in Response Schemas
  - **`AUTH-005`** [Medium - Confirmed Source Defect]: Admissions Permission (view_admissions) Authorizes Both Read and Write
  - **`AUTH-006`** [Low - Potential Risk]: Recruitment Candidate Status Capability Tokens Lack Expiration and Revocation
  - **`AUTH-008`** [Low - Policy-Dependent]: Classroom Health Alerts Expose Complete Student Medical History
  - **`FAM-001`** [Low - Identity Hygiene]: Deleting Student Family Link Leaves Orphaned Parent Accounts
  - **`NOTIF-001`** [Low - Token Hygiene]: Web Push Subscriptions Are Not Revoked Upon User Deactivation
  - **`COURSE-001`** [Medium - Policy-Dependent]: Assignment Edit and Delete Permissions Bundled with Grade Permission
- **Technical Justification & Grouping Logic:** Reduces credential and privacy exposure. Masks plaintext passwords in directory listings (AUTH-002), decouples admissions read vs write permissions (AUTH-005), bounds recruitment candidate tracking tokens (AUTH-006), masks classroom health alerts to minimum allergy info (AUTH-008), cleans up orphan family parent accounts (FAM-001), purges push subscriptions on user deactivation (NOTIF-001), and decouples assignment editing from grading (COURSE-001).
- **Required Prerequisites:** Batch 1, Batch 2.
- **Affected Backend Files & Line References:**
  - [`backend/students/serializers.py:50-90`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/serializers.py)
  - [`backend/staff/serializers.py:40-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/serializers.py)
  - [`backend/families/serializers.py:35-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/families/serializers.py)
  - [`backend/families/views.py:60-100`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/families/views.py)
  - [`backend/students/views.py:180-240`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/views.py)
  - [`backend/recruitment/models.py:89-90,177`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/recruitment/models.py)
  - [`backend/recruitment/views.py:495-523`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/recruitment/views.py)
  - [`backend/health/serializers.py:30-65`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/health/serializers.py)
  - [`backend/notifications/push_views.py:60-90`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/notifications/push_views.py)
  - [`backend/course_content/permissions.py:20-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/course_content/permissions.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/features/students/components/StudentDirectoryList.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/students/components/StudentDirectoryList.tsx)
  - [`tenant_frontend/src/features/health/components/ClassroomHealthAlertCard.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/health/components/ClassroomHealthAlertCard.tsx)
- **Database & Migration Impact:** Add `token_created_at` timestamp to `Candidate` model in recruitment tenant schema.
- **API Compatibility & Breaking Change Risks:** Directory list responses omit raw credential fields. Classroom health alert schema trimmed.
- **Regression Testing Protocols:**
  - `backend/students/tests_serializers.py:test_directory_serializers_omit_credentials`
  - `backend/students/tests_admissions.py:test_view_admissions_cannot_mutate_status`
  - `backend/recruitment/tests_status.py:test_recruitment_candidate_token_expiration`
  - `backend/health/tests_serializers.py:test_classroom_health_alert_schema_masked`
  - `backend/families/tests_views.py:test_orphan_parent_link_deactivation`
  - `backend/course_content/tests_permissions.py:test_grade_permission_cannot_delete_assignment`
- **Rollback Considerations:** Revert serializer field exclusions and permission class splits.
- **Definition of Done (Batch Exit Criteria):** Directory credentials redacted; permissions split into least-privilege codenames; candidate tokens expire safely; health alerts strictly masked.

### 2.10 Batch 10 — Domain Data Integrity, Transit Safety & Profile Atomicity
- **Target Priority:** **P1 / P3 / P4** | **Finding Count:** **7 Findings**
- **Included Canonical Findings:**
  - **`TR-003`** [Low - Data Integrity Gap]: Transport seats_taken() Does Not Filter Withdrawn Students, Leaking Capacity
  - **`TR-004`** [Low - Operational Safety]: RouteSerializer Omits Validation of Vehicle/Driver Active Status and Document Expiry
  - **`TT-003`** [Low - Data Integrity Gap]: PeriodSerializer Omits Chronological Start/End Time Validation
  - **`TT-004`** [Low - Functional Limitation]: validate_timetable_entry Does Not Check Room Capacity Against Class Enrollment
  - **`TT-005`** [Low - Operational Risk]: Substitution Assignment Checks Recurring Schedule but Ignores Date Conflicts
  - **`PROF-001`** [High - Confirmed Source Defect]: Sensitive Identity Parameter (local_username) Mutable in ProfileView
  - **`PROF-002`** [Low - Architectural Gap]: Cross-Schema Organization Mutation in InstitutionProfileView Without Atomic Block
- **Technical Justification & Grouping Logic:** Resolves domain-level data integrity and validation defects. Filters withdrawn students in transport capacity (TR-003), validates vehicle/driver active status and document expiration (TR-004), validates timetable period chronological order (TT-003), checks room capacity against enrollment (TT-004), checks substitution double-booking (TT-005), makes `local_username` read-only in profile (PROF-001), and wraps InstitutionProfileView dual writes in `transaction.atomic(using='default')` (PROF-002).
- **Required Prerequisites:** Batch 1, Batch 2, Batch 6.
- **Affected Backend Files & Line References:**
  - [`backend/transport/services.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/services.py)
  - [`backend/transport/models.py:50-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/models.py)
  - [`backend/transport/serializers.py:35-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/serializers.py)
  - [`backend/timetable/serializers.py:25-55`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/timetable/serializers.py)
  - [`backend/timetable/services.py:80-180`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/timetable/services.py)
  - [`backend/profiles/serializers.py:30-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/profiles/serializers.py)
  - [`backend/profiles/views.py:45-105`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/profiles/views.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/features/profiles/components/ProfileEditForm.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/profiles/components/ProfileEditForm.tsx)
  - [`tenant_frontend/src/features/transport/components/RouteAssignmentForm.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/transport/components/RouteAssignmentForm.tsx)
- **Database & Migration Impact:** None.
- **API Compatibility & Breaking Change Risks:** local_username becomes read-only in profile PATCH; invalid period times return HTTP 400.
- **Regression Testing Protocols:**
  - `backend/transport/tests_capacity.py:test_withdrawn_student_does_not_consume_seat`
  - `backend/transport/tests_validation.py:test_route_assignment_validates_vehicle_and_driver`
  - `backend/timetable/tests_validation.py:test_period_start_time_must_precede_end_time`
  - `backend/timetable/tests_validation.py:test_substitution_rejects_double_booking`
  - `backend/profiles/tests_views.py:test_local_username_immutable_in_profile_patch`
  - `backend/profiles/tests_views.py:test_institution_profile_update_is_atomic`
- **Rollback Considerations:** Revert serializer field read-only attributes and validator checks.
- **Definition of Done (Batch Exit Criteria):** Transport capacity accurate; vehicle compliance enforced; timetable periods ordered; local_username immutable; InstitutionProfile atomic dual-write verified.

### 2.11 Batch 11 — Deployment Sizing, Public Defense-in-Depth & Self-Service Features
- **Target Priority:** **P2 / P3 / P4** | **Finding Count:** **10 Findings**
- **Included Canonical Findings:**
  - **`DEP-001`** [Low - Operational Risk]: Nginx Upstream Timeout (120s) and Large Upload Limit (50MB) Operational Risk
  - **`DEP-002`** [Medium - Operational Risk]: Shared Redis Instance Used for Cache, Session, Rate-Limiting, and Celery
  - **`DEP-003`** [Low - Operational Risk]: Gunicorn Worker Concurrency Exceeds PostgreSQL Connection Sizing
  - **`MT-002`** [Low - Informational / Policy]: Django Superuser Bypasses Tenant Membership Checks (By-Design Django Admin Behavior)
  - **`TT-002`** [Low - Defense-in-Depth]: Timetable ViewSets Omit Explicit Public Schema Rejection Defense-in-Depth Guard
  - **`LIB-002`** [Low - Functional Limitation]: Students and Parents Lack Dedicated Self-Service Library Endpoints
  - **`TR-002`** [Low - Functional Limitation]: Students and Parents Lack Self-Service Endpoint to View Their Transport Routes
  - **`QB-002`** [Low - Functional Limitation]: Question Model Lacks Support for Images, Diagrams, or Formula Rendering
  - **`QB-003`** [Low - Functional Limitation]: Lack of Bulk Import Capability (CSV/Excel/QTI) for Authoring Questions
  - **`PTM-001`** [Low - Potential Risk]: Parent PTM Session Discovery Filters by Grade but Omits Section Filtering
- **Technical Justification & Grouping Logic:** Long-term infrastructure sizing, defense-in-depth isolation guards, and self-service student/parent features. Nginx timeout/body size tuning (DEP-001), Redis namespace isolation (DEP-002), PgBouncer connection pooling (DEP-003), superuser access audit logging (MT-002), Timetable public schema rejection (TT-002), student library loans endpoint (LIB-002), student transport route endpoint (TR-002), STEM question diagrams/LaTeX (QB-002), bulk question import (QB-003), and PTM section filtering (PTM-001).
- **Required Prerequisites:** Batch 1 through Batch 10.
- **Affected Backend Files & Line References:**
  - [`deploy/nginx/nginx.conf:30-55`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/deploy/nginx/nginx.conf)
  - [`deploy/nginx/conf.d/schoolsansar.conf:45-70`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/deploy/nginx/conf.d/schoolsansar.conf)
  - [`deploy/docker-compose.yml:40-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/deploy/docker-compose.yml)
  - [`deploy/gunicorn.conf.py:10-35`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/deploy/gunicorn.conf.py)
  - [`backend/accounts/tenant_access.py:25-45`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/tenant_access.py)
  - [`backend/timetable/views.py:25-50`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/timetable/views.py)
  - [`backend/library/views.py:85-125`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/library/views.py)
  - [`backend/transport/views.py:70-110`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/transport/views.py)
  - [`backend/question_bank/models.py:40-75`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/models.py)
  - [`backend/question_bank/views.py:80-120`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/views.py)
  - [`backend/ptm/views.py:45-80`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/ptm/views.py)
- **Affected Frontend Files & Components:**
  - [`tenant_frontend/src/features/student_portal/components/MyTransportCard.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/student_portal/components/MyTransportCard.tsx)
  - [`tenant_frontend/src/features/student_portal/components/MyLibraryLoans.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/student_portal/components/MyLibraryLoans.tsx)
  - [`tenant_frontend/src/features/question_bank/components/QuestionAuthoringCanvas.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/features/question_bank/components/QuestionAuthoringCanvas.tsx)
- **Database & Migration Impact:** Add optional `diagram` ImageField to `Question` model in question_bank tenant schema.
- **API Compatibility & Breaking Change Risks:** Fully backwards-compatible new self-service endpoints and Nginx performance tuning.
- **Regression Testing Protocols:**
  - `backend/library/tests_self_service.py:test_student_views_own_loans`
  - `backend/transport/tests_self_service.py:test_student_views_own_route`
  - `backend/question_bank/tests_views.py:test_question_diagram_upload_and_latex`
  - `backend/timetable/tests_views.py:test_timetable_rejects_public_schema`
  - `backend/ptm/tests_views.py:test_ptm_session_discovery_filters_by_section`
- **Rollback Considerations:** Revert Nginx config; revert docker-compose Redis databases; roll back optional question migration.
- **Definition of Done (Batch Exit Criteria):** Infrastructure hardened; Redis isolated; PgBouncer active; all student/parent self-service endpoints operational; full platform remediation 100% complete.

---

## 3. Recommended First Remediation Batch: Detailed Execution Runbook

### 3.1 Overview of Batch 1 Execution
Batch 1 targets the four most critical foundational defects in authentication, tenant isolation, and identity lifecycle: `STF-001`, `MT-005`, `ACC-001`, and `ACC-002`.

### 3.2 Detailed Step-by-Step Execution Plan

#### Step 1: Remediate `STF-001` (Terminated Staff Token Revocation)
- **File:** `backend/staff/views.py` (and `backend/staff/services.py`)
- **Implementation:** In `StaffViewSet.terminate()` / `terminate_staff()`:
  ```python
  from accounts.views import _blacklist_all_refresh_tokens_for_user
  from roles.cache import invalidate_user_role_cache
  
  with transaction.atomic():
      staff_member.status = StaffMember.Status.TERMINATED
      staff_member.save(update_fields=['status'])
      
      # Deactivate tenant-scoped roles and revoke all global JWT refresh tokens
      staff_member.user.userrole_set.filter(tenant=connection.tenant).update(is_active=False)
      invalidate_user_role_cache(staff_member.user_id)
      _blacklist_all_refresh_tokens_for_user(staff_member.user)
  ```
- **Verification:** Issue access token for staff user; terminate staff member; assert refresh token is rejected with `TokenError` and tenant API returns 401.

#### Step 2: Remediate `MT-005` (Decouple Student Delete from Global User)
- **File:** `backend/students/views.py` (`StudentDetailView.delete:343-386`)
- **Implementation:** Remove the dangerous orphan check in `StudentDetailView.delete` that calls `User.objects.get(id=user_id).delete()` on the public schema (which triggers cross-tenant account purging via `accounts/signals.py`):
  ```python
  @transaction.atomic
  def delete(self, request, pk):
      student = get_object_or_404(Student.objects.select_related("profile"), id=pk)
      user_id = student.profile.user_id
      profile = student.profile

      # 1. Delete tenant-local student record (cascades to enrollments, history)
      student.delete()

      # 2. Delete tenant-local profile
      profile.delete()

      # 3. Clean up tenant-local role assignment only
      if user_id:
          from roles.models import UserRole
          from roles.cache import invalidate_user_role_cache
          UserRole.objects.filter(user__id=user_id, role__slug="student").delete()
          invalidate_user_role_cache(user_id)
          
          # NEVER call User.objects.get(id=user_id).delete()!
          # Global User in public schema is preserved for multi-tenant and re-admission integrity.

      return Response(status=status.HTTP_204_NO_CONTENT)
  ```
- **Verification:** Create student with global User; delete student in tenant A; verify `accounts.User.objects.filter(id=user_id).exists()` is `True`, and profiles/roles in other tenants remain untouched.

#### Step 3: Remediate `ACC-001` (Password Change Refresh Token Revocation)
- **File:** `backend/accounts/views.py` (`ChangePasswordView:246-282`)
- **Implementation:** Wrap in `transaction.atomic()` and invoke token blacklisting:
  ```python
  with transaction.atomic():
      user.set_password(serializer.validated_data["new_password"])
      user.needs_password_change = False
      user.initial_password_display = None
      user.save(update_fields=["password", "needs_password_change", "initial_password_display"])

      # Revoke all outstanding refresh tokens minted on older sessions
      _blacklist_all_refresh_tokens_for_user(user)
  ```
- **Verification:** Authenticate on device A and device B; change password on device A; assert device B refresh token is blacklisted.

#### Step 4: Remediate `ACC-002` (Check Tenant Membership with Constant-Time Side-Channel Defense)
- **File:** `backend/accounts/backends.py` (`TenantUsernameBackend:10-60`)
- **Implementation:** Ensure constant-time authentication to prevent account-enumeration timing side channels while strictly blocking non-tenant members:
  ```python
  user = get_global_user(username)
  if not user:
      User().set_password(password)  # Burn equivalent CPU time
      return None

  # Check tenant association (or superuser)
  is_member = (
      user.is_superuser
      or Profile.objects.filter(user_id=user.id).exists()
      or UserRole.objects.filter(user=user).exists()
  )

  # Always run check_password for constant-time behavior
  valid_password = user.check_password(password)

  if valid_password and is_member and user.is_active:
      return user

  return None
  ```
- **Verification:** Measure response timing between valid member and non-member credentials; assert no statistically significant delta and confirm non-members are rejected.

---

## 4. Execution Boundary Confirmation

- **Status:** STRICT PLANNING ONLY. Zero application code modified.
- **Approval Required:** Phase 4.1 roadmap must be reviewed and signed off before commencing implementation of Batch 1.