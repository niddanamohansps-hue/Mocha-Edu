# Phase 4.1.1 — Remediation Roadmap Validation Report

**Repository:** EduSekai / School Sansar (`d:/MAIN-GIT-CLONE-REPOS/ERP`)  
**Role:** Principal Software Architect and Security Reviewer  
**Execution Mode:** **STRICT READ-ONLY PLANNING VALIDATION** (Zero application code modified, zero tests executed, zero database operations)  
**Audit Baseline:** **Phase 3.4.2 Qualified Audit Baseline** (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)  

---

## 1. Executive Summary & Review Scope

Phase 4.1 established the repository-wide remediation master plan across 11 batches. This report independently validates that roadmap against the primary source code and historical finding evidence prior to implementation.

### Key Validation Findings:
1. **Complete Finding Coverage:** All 62 canonical findings and 9 historical aliases are verified across the 11 remediation batches. Zero findings were omitted; zero duplicate finding IDs were introduced.
2. **Deconstruction of False Dependencies:** The claim that Batch 1 is an 'absolute prerequisite' for all other batches is technically false. While Batch 1 carries the highest security urgency (P0), domain modules (Fees, Academics, Front Office, Media, Infrastructure) are technically decoupled and can proceed in safe concurrent workstreams.
3. **Source-Level Batch 1 Root Cause Correction:**
   - **`MT-005`:** The defect is located in `StudentDetailView.delete` (`backend/students/views.py:380-385`), which erroneously queries tenant-local roles and executes `User.objects.get(id=user_id).delete()` on the public schema (triggering cross-tenant wipeout in `accounts/signals.py`). It is **not** a `Student.delete()` model override defect.
   - **`STF-001`:** Confirmed that `StaffMemberUpdateSerializer` omits `is_active` from fields, and staff deletion does not touch `Profile`, `UserRole`, or JWT tokens, leaving terminated staff fully authenticated.
   - **`ACC-001`:** Confirmed that `ChangePasswordView` omits `_blacklist_all_refresh_tokens_for_user(request.user)`. Requires wrapping in `transaction.atomic()` to guarantee atomic credential update and session invalidation.
   - **`ACC-002`:** Identified that checking tenant membership before `check_password` must be implemented with constant-time dummy password hashing to prevent account-enumeration timing side channels.

---

## 2. Comprehensive Finding-to-Batch Verification & Cross-Reference

Every canonical finding is mapped to its verified priority, implementation batch, and parallel workstream:

| Canonical ID | Canonical Title | Priority | Assigned Batch | Parallel Stream | Historical Aliases |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **MT-005** | Cross-Schema Identity Cascade on Local Student Deletion | **P0** | Batch 1 | Stream A (Core Security) | — |
| **STF-001** | Terminated Staff Retains Active User Login and Valid Sessions | **P0** | Batch 1 | Stream A (Core Security) | — |
| **ACC-001** | ChangePasswordView Omits Refresh Token Blacklist Revocation | **P1** | Batch 1 | Stream A (Core Security) | — |
| **ACC-002** | TenantUsernameBackend Verifies Password Without Tenant Membership Check | **P1** | Batch 1 | Stream A (Core Security) | — |
| **AUTH-001** | Public Verify-Account Endpoint Validates Password and Exposes Credential Oracle | **P1** | Batch 3 | Stream A (Core Security) | R-002 |
| **AUTH-002** | Directory Read Permissions Expose Plaintext Credentials in Response Schemas | **P1** | Batch 9 | Stream A (Core Security) | — |
| **AUTH-003** | Mandatory Password Change Flag Enforced Only in Frontend | **P1** | Batch 3 | Stream A (Core Security) | — |
| **AUTH-005** | Admissions Permission (view_admissions) Authorizes Both Read and Write | **P1** | Batch 9 | Stream A (Core Security) | — |
| **AUTH-007** | Web Push Subscription Endpoint Accepts Arbitrary Caller URLs (SSRF) | **P1** | Batch 8 | Stream E (Automation & Self-Service) | — |
| **AUTH-009** | Disabling ClamAV Scanner in Configuration Fails Open | **P1** | Batch 7 | Stream D (Operational Ingress) | — |
| **DB-001** | Inactive UserRole Retains Permissions via Role Cache | **P1** | Batch 2 | Stream B (RBAC Core) | MT-001, R-001, INV-001, LIB-001, PAY-001, QB-001, TT-001, TR-001 |
| **FIN-001** | Concurrent Fee Cancellation Races Against Payment Allocation | **P1** | Batch 5 | Stream C (Financial Consistency) | — |
| **FIN-002** | Expense Voucher Status Field Writable via Standard CRUD | **P1** | Batch 5 | Stream C (Financial Consistency) | — |
| **FO-001** | Gate Pass Status Field Writable Directly via Standard CRUD | **P1** | Batch 6 | Stream D (Operational Ingress) | — |
| **PROF-001** | Sensitive Identity Parameter (local_username) Mutable in ProfileView | **P1** | Batch 10 | Stream D (Operational Ingress) | — |
| **R-003** | Ambient Cookie JWT Authentication Lacks CSRF and Origin Validation | **P1** | Batch 3 | Stream A (Core Security) | — |
| **ROL-001** | System Roles Permit Permission Mutation via API | **P1** | Batch 2 | Stream B (RBAC Core) | — |
| **ACAD-001** | Concurrent Academic Year Creation Bypasses Date Overlap Check | **P2** | Batch 6 | Stream D (Operational Ingress) | — |
| **BIL-001** | Billing PayNowView Cycle Parameter Lacks Strict Validation Against Allowed Plan Cycles | **P2** | Batch 5 | Stream C (Financial Consistency) | — |
| **CORE-001** | XLSX Import Processes Entire Workbook into Memory Before Row Cap Enforcement | **P2** | Batch 7 | Stream D (Operational Ingress) | — |
| **CORE-002** | Repeated Opening-Fee Import Execution Creates Duplicate StudentFee Rows | **P2** | Batch 5 | Stream C (Financial Consistency) | — |
| **COURSE-001** | Assignment Edit and Delete Permissions Bundled with Grade Permission | **P2** | Batch 9 | Stream A (Core Security) | — |
| **DEP-002** | Shared Redis Instance Used for Cache, Session, Rate-Limiting, and Celery | **P2** | Batch 11 | Stream E (Automation & Self-Service) | — |
| **EXAM-001** | ExamSittingViewSet.allocate_rooms Lacks Row Locking, Risking Over-Allocation | **P2** | Batch 6 | Stream D (Operational Ingress) | — |
| **FEE-001** | Abandoned OnlinePaymentOrder Rows Remain in PENDING State Indefinitely | **P2** | Batch 5 | Stream C (Financial Consistency) | — |
| **FO-002** | Concurrent Gate Pass Exit Confirmation and Cancellation Race | **P2** | Batch 6 | Stream D (Operational Ingress) | — |
| **MT-003** | Celery Tasks Executing Cross-Tenant Background Jobs May Fail to Restore Schema Context | **P2** | Batch 8 | Stream E (Automation & Self-Service) | — |
| **ORG-001** | CheckDomainView Lacks Rate Throttling, Exposing Registered Subdomains | **P2** | Batch 4 | Stream D (Operational Ingress) | — |
| **PAR-001** | ChildPayFeeView Generates Payment Gateway Orders On Demand Without Deduplication | **P2** | Batch 4 | Stream D (Operational Ingress) | — |
| **PAY-002** | Payroll Dual-Control Approver Setting (require_separate_approver) Can Be Bypassed | **P2** | Batch 5 | Stream C (Financial Consistency) | — |
| **ROL-002** | Missing Direct Administrative UserRole Management and Audit API | **P2** | Batch 2 | Stream B (RBAC Core) | — |
| **STU-001** | Student Promotion Reversal Does Not Atomically Synchronize Fee or Exam Records | **P2** | Batch 6 | Stream D (Operational Ingress) | — |
| **STU-002** | PortalActivationView Provisions Accounts in Bulk Without Throttling or Chunking | **P2** | Batch 4 | Stream D (Operational Ingress) | — |
| **ATT-001** | Attendance Session Lock Endpoint Evaluates Input Using Python bool() | **P3** | Batch 6 | Stream D (Operational Ingress) | — |
| **AUTH-004** | Admission Capability Tokens Accepted via URL Query Parameter | **P3** | Batch 3 | Stream A (Core Security) | — |
| **AUTH-006** | Recruitment Candidate Status Capability Tokens Lack Expiration and Revocation | **P3** | Batch 9 | Stream A (Core Security) | — |
| **AUTH-008** | Classroom Health Alerts Expose Complete Student Medical History | **P3** | Batch 9 | Stream A (Core Security) | — |
| **CERT-001** | Public Certificate Verification Endpoint Lacks Rate Limiting | **P3** | Batch 4 | Stream D (Operational Ingress) | — |
| **DEP-001** | Nginx Upstream Timeout (120s) and Large Upload Limit (50MB) Operational Risk | **P3** | Batch 11 | Stream E (Automation & Self-Service) | — |
| **DEP-003** | Gunicorn Worker Concurrency Exceeds PostgreSQL Connection Sizing | **P3** | Batch 11 | Stream E (Automation & Self-Service) | — |
| **FAM-001** | Deleting Student Family Link Leaves Orphaned Parent Accounts | **P3** | Batch 9 | Stream A (Core Security) | — |
| **FIN-003** | Expense Bank Account API Exposes Full Bank Account and IFSC Details | **P3** | Batch 5 | Stream C (Financial Consistency) | — |
| **LIB-002** | Students and Parents Lack Dedicated Self-Service Library Endpoints | **P3** | Batch 11 | Stream E (Automation & Self-Service) | — |
| **NOTIF-001** | Web Push Subscriptions Are Not Revoked Upon User Deactivation | **P3** | Batch 9 | Stream A (Core Security) | — |
| **ORG-002** | TenantMainMiddleware Resolves Inactive Organizations Without Status Check | **P3** | Batch 4 | Stream D (Operational Ingress) | — |
| **PMT-001** | VerifyPaymentView Allows Unauthenticated Probing of Transaction IDs | **P3** | Batch 4 | Stream D (Operational Ingress) | — |
| **PTM-001** | Parent PTM Session Discovery Filters by Grade but Omits Section Filtering | **P3** | Batch 11 | Stream E (Automation & Self-Service) | — |
| **QB-002** | Question Model Lacks Support for Images, Diagrams, or Formula Rendering | **P3** | Batch 11 | Stream E (Automation & Self-Service) | — |
| **QB-003** | Lack of Bulk Import Capability (CSV/Excel/QTI) for Authoring Questions | **P3** | Batch 11 | Stream E (Automation & Self-Service) | — |
| **QB-004** | Examination Paper Release Promotion Relies on Manual Endpoint Dispatch | **P3** | Batch 8 | Stream E (Automation & Self-Service) | — |
| **TR-002** | Students and Parents Lack Self-Service Endpoint to View Their Transport Routes | **P3** | Batch 11 | Stream E (Automation & Self-Service) | — |
| **TR-003** | Transport seats_taken() Does Not Filter Withdrawn Students, Leaking Capacity | **P3** | Batch 10 | Stream D (Operational Ingress) | — |
| **TR-004** | RouteSerializer Omits Validation of Vehicle/Driver Active Status and Document Expiry | **P3** | Batch 10 | Stream D (Operational Ingress) | — |
| **TR-005** | Monthly Transport Billing and Document Alerts Lack Celery Beat Automation | **P3** | Batch 8 | Stream E (Automation & Self-Service) | — |
| **TT-003** | PeriodSerializer Omits Chronological Start/End Time Validation | **P3** | Batch 10 | Stream D (Operational Ingress) | — |
| **TT-004** | validate_timetable_entry Does Not Check Room Capacity Against Class Enrollment | **P3** | Batch 10 | Stream D (Operational Ingress) | — |
| **TT-005** | Substitution Assignment Checks Recurring Schedule but Ignores Date Conflicts | **P3** | Batch 10 | Stream D (Operational Ingress) | — |
| **MT-002** | Django Superuser Bypasses Tenant Membership Checks (By-Design Django Admin Behavior) | **P4** | Batch 11 | Stream E (Automation & Self-Service) | — |
| **MT-004** | Private Media Files Rely on Nginx X-Accel-Redirect; Storage Fallback Defense-in-Depth | **P4** | Batch 7 | Stream D (Operational Ingress) | — |
| **PROF-002** | Cross-Schema Organization Mutation in InstitutionProfileView Without Atomic Block | **P4** | Batch 10 | Stream D (Operational Ingress) | — |
| **PROF-003** | Profile Avatar Upload Omits EXIF Metadata Stripping and Deep Magic-Byte Verification | **P4** | Batch 7 | Stream D (Operational Ingress) | — |
| **TT-002** | Timetable ViewSets Omit Explicit Public Schema Rejection Defense-in-Depth Guard | **P4** | Batch 11 | Stream E (Automation & Self-Service) | — |

### 2.1 Verification Checklist
- [x] All 62 canonical findings appear in the implementation roadmap.
- [x] Every finding has an appropriate priority assigned (P0: 2, P1: 15, P2: 16, P3: 24, P4: 5).
- [x] Every finding is assigned to exactly one implementation batch (Batches 1 to 11).
- [x] Exactly zero canonical findings were omitted or duplicated.
- [x] All 9 historical aliases remain aliases referencing their canonical parents (`DB-001` and `AUTH-001`), with zero standalone duplicate tasks.

---

## 3. Dependency Graph Validation & Deconstruction

### 3.1 Investigation of Specific Dependency Inquiries

#### A. Why was Batch 1 described as an absolute prerequisite? Is it really?
- **Audit Finding:** Phase 4.1 labeled Batch 1 as an 'absolute prerequisite'.
- **Technical Truth:** Batch 1 is a **Governance & Security Priority (P0)**, not a hard technical dependency for other modules.
  - A developer implementing `FIN-001` (`select_for_update` on fee payment allocation) does **not** depend on `STF-001` (staff termination) or `MT-005` (student delete cascade).
  - A developer implementing `ACAD-001` (academic year exclusion constraint) does **not** depend on `ACC-001` (password change token revocation).
- **Correction:** Remove the blanket blocker. Batch 1 should be prioritized for deployment, but domain teams can work on Financial, Academic, Ingress, and Media batches in parallel.

#### B. Does `STU-002` actually depend on Celery tenant-context infrastructure (`MT-003`)?
- **Audit Finding:** `STU-002` (bulk portal activation) was flagged as depending on `MT-003` (Celery schema context).
- **Technical Truth:** **Recommended Implementation Order**, not a hard dependency.
  - `STU-002` can be implemented by explicitly passing `schema_name` and using `with schema_context(schema_name):` directly within the task.
  - However, adopting the unified `TenantTask` base class from `MT-003` reduces code duplication.
- **Correction:** Classify as Recommended Implementation Order; can proceed in parallel if the task explicitly binds `schema_context`.

#### C. Must `FIN-001` precede `STU-001`?
- **Audit Finding:** Promotion reversal (`STU-001`) was mapped as depending on fee concurrency locking (`FIN-001`).
- **Technical Truth:** **Data Integrity Prerequisite**.
  - In `backend/students/services.py:487-536`, `reverse_promotion` currently rolls back academic level records (`StudentLevel`) without checking or modifying `StudentFee` records.
  - When `STU-001` is expanded to cancel or adjust new-year fees, that fee cancellation logic must acquire row-level locks on `StudentFee` rows.
  - If `reverse_promotion` cancels fees without row locking, concurrent payment processing can cause negative balances.
- **Correction:** Retain as Data Integrity Prerequisite for the fee-cancellation portion of `STU-001`.

#### D. Must Batch 3 (`R-003`) precede frontend refactoring?
- **Audit Finding:** Parser restriction and CSRF protection (`R-003`) was mapped prior to frontend changes.
- **Technical Truth:** **Hard Technical Dependency** (Tightly Coupled).
  - If the backend restricts `REST_FRAMEWORK['DEFAULT_PARSER_CLASSES'] = ('rest_framework.parsers.JSONParser',)` and enforces `CSRFCheck` / `Origin` validation, any frontend view submitting form-encoded payloads or omitting `X-CSRFToken` will fail immediately with HTTP 415 or HTTP 403.
  - The frontend API client (`tenant_frontend/src/lib/api/client.ts`) must be updated **simultaneously with or prior to** backend enforcement.

#### E. Do the RBAC changes (`DB-001`) truly depend on all Batch 1 changes?
- **Audit Finding:** RBAC core (`DB-001`) was sequenced after Batch 1.
- **Technical Truth:** **Independent Task**.
  - Filtering `is_active=True` in `roles.cache.get_user_permissions()` is completely independent of student deletion (`MT-005`) and password changes (`ACC-001`).
  - It can be developed, tested, and reviewed on a separate feature branch in parallel with Batch 1.

---

## 4. Cross-Cutting Security Design Review

### 4.1 R-003 CSRF Protection Architecture
- **Validation:** Verified that `SameSite=Lax` treats sibling subdomains sharing an eTLD+1 as **Same-Site**. Consequently, ambient cookies are unconditionally sent on cross-subdomain form POSTs.
- **Evaluation of Controls:**
  - `X-Requested-With` alone is **insufficient** because compromised sibling subdomains executing JavaScript can attach custom headers via `fetch()`.
  - Origin validation (`Origin == https://{request.get_host()}`) is deterministic because browsers forbid client-side script spoofing of `Origin`.
  - Restricting DRF to `JSONParser` prevents simple HTML form submissions (`application/x-www-form-urlencoded`). Dedicated multipart upload views must explicitly declare `parser_classes = [MultiPartParser]`.
- **Frontend Impact:** Low risk if `client.ts` is configured globally to attach `X-CSRFToken` and `X-Requested-With`.

### 4.2 PROF-002 Transaction Atomicity
- **Validation:** `InstitutionProfileView.patch` mutates `tenant` (`public.organizations_organization`) and `profile` (`school1.profiles_institutionprofile`).
- **Connection Verification:** Confirmed that both models use database alias `"default"` on the same physical PostgreSQL connection.
- **Remediation:** Wrapping in `with transaction.atomic(using="default"):` is fully supported and eliminates partial update risks.

### 4.3 PROF-003 Image Sanitation Classification
- **Validation:** Django's `ImageField` and Pillow guarantee that uploaded files are valid images; non-image binaries and scripts are rejected with HTTP 400. In addition, Nginx serves uploads with `X-Content-Type-Options: nosniff`.
- **Classification Decision:** Confirmed as **Informational Defense-in-Depth**. EXIF metadata stripping is privacy hygiene (GPS location coordinates in photos), not a remote code execution vulnerability.

### 4.4 Centralized RBAC Core (`DB-001`)
- **Validation:** Filtering `is_active=True` in `roles.cache.get_user_permissions()` and `accounts.tenant_access.is_tenant_member()` centrally fixes permission retention across 8 business applications (`roles`, `inventory`, `library`, `payroll`, `question_bank`, `timetable`, `transport`, `accounts`).
- **Cache Invalidation:** Adding cache invalidation hooks on `UserRole.save()` and `UserRole.delete()` guarantees real-time permission revocation without Redis stampedes.

---

## 5. Review of Complexity and Regression Estimates

### 5.1 Complexity Calibration
- **Low Complexity (35 findings / 56.5%):** Accurate. These represent localized serializer adjustments, `read_only_fields` definitions, validator functions, and throttle additions.
- **Medium Complexity (27 findings / 43.5%):** Accurate. These represent multi-file workflows, concurrency locks, and background tasks.
- **High / Very High Complexity (0 findings / 0%):** Validated. No open-ended architectural rewrites exist.

### 5.2 Findings Requiring an Architectural Spike Prior to Implementation
Before writing production code, small targeted technical spikes should be executed for:
1. **`R-003` Spike:** Verify frontend API client CSRF cookie extraction and multipart upload endpoints across Next.js tenant frontends.
2. **`MT-005` Spike:** Verify whether any background administrative tool currently depends on `StudentDetailView.delete` for global user garbage collection.
3. **`STU-001` Spike:** Define exact business rules for handling partially paid vs unpaid fees during promotion reversal.
4. **`DEP-003` Spike:** Benchmark PostgreSQL connection limits with and without PgBouncer under high Gunicorn worker concurrency.

---

## 6. Required Planning Deliverables Status

1. [`PHASE_4_1_1_VALIDATION_REPORT.md`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/PHASE_4_1_1_VALIDATION_REPORT.md): **Created & Authoritative** (This report).
2. [`PHASE_4_1_1_CORRECTED_DEPENDENCY_GRAPH.md`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/PHASE_4_1_1_CORRECTED_DEPENDENCY_GRAPH.md): **Created & Authoritative** (Classified DAG and 5 parallel workstreams).
3. [`PHASE_4_1_1_BATCH_1_READINESS.md`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/PHASE_4_1_1_BATCH_1_READINESS.md): **Created & Authoritative** (Deep source validation and execution runbook for Batch 1).

---

## 7. Execution Restrictions & Boundary Confirmation

- **Tracked Application Code Modified:** Exactly **0** lines.
- **React / Next.js Source Modified:** Exactly **0** lines.
- **Database Migrations Executed:** Exactly **0**.
- **Database Queries or Writes Performed:** Exactly **0**.
- **Runtime Tests Executed:** Exactly **0**.
- **Server or Infrastructure Changes:** Exactly **0**.
- **Git Commits or Pushes:** Exactly **0**.

---

## 8. Final Formal Decisions

### 8.1 Overall Roadmap Readiness
**DECISION: APPROVED WITH DEPENDENCY CORRECTIONS.**  
The 11-batch implementation structure is sound, complete, and properly prioritized. Deconstructing the false 'Batch 1 absolute blocker' allows development to proceed efficiently across five parallel workstreams.

### 8.2 Batch 1 Readiness
**DECISION: FULLY READY FOR IMPLEMENTATION.**  
Primary source verification confirmed the exact root causes, lines of code, and remediation patterns for `STF-001`, `MT-005`, `ACC-001`, and `ACC-002`. The technical runbook is completely specified in `PHASE_4_1_1_BATCH_1_READINESS.md`.

### 8.3 Safe Parallel Implementation Streams
- **Stream A (Core Security & Auth):** `STF-001`, `MT-005`, `ACC-001`, `ACC-002`, `R-003`, `AUTH-001`, `AUTH-003`.
- **Stream B (Centralized RBAC):** `DB-001`, `ROL-001`, `ROL-002`, `AUTH-005`, `COURSE-001`.
- **Stream C (Financial Consistency):** `FIN-001`, `FIN-002`, `FIN-003`, `CORE-002`, `BIL-001`, `FEE-001`, `PAY-002`, `STU-001`.
- **Stream D (Operational Integrity & Ingress):** `FO-001`, `FO-002`, `ACAD-001`, `EXAM-001`, `AUTH-009`, `PROF-003`, `CORE-001`, `ORG-001`, `ORG-002`.
- **Stream E (Automation & Self-Service):** `MT-003`, `TR-005`, `QB-004`, `AUTH-007`, `LIB-002`, `TR-002`, `DEP-001`..`DEP-003`.

### 8.4 Implementation Approval Request
**The planning validation phase (Phase 4.1.1) is complete. Formal implementation approval can now be requested for Batch 1.**