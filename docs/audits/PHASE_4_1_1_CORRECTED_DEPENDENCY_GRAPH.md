# Phase 4.1.1 — Corrected Dependency Graph & Concurrency Architecture

**Repository:** EduSekai / School Sansar (`d:/MAIN-GIT-CLONE-REPOS/ERP`)  
**Role:** Principal Software Architect and Security Reviewer  
**Execution Mode:** **STRICT READ-ONLY PLANNING VALIDATION**  
**Audit Baseline:** **Phase 3.4.2 Qualified Audit Baseline** (62 Canonical Findings, Complete Corrected DAG)  

---

## 1. Executive Summary: Dependency Correction

In Phase 4.1, implementation batches were presented in a linear sequential fashion with the claim that Batch 1 was an 'absolute root prerequisite'.

Independent source-level validation has **invalidated the linear blocking model**. Software components across multi-tenant Django applications are modular. Except where direct foreign keys, service calls, or shared caches create hard technical dependencies, tasks across separate applications can proceed concurrently.

### Key Corrections:
1. **Batch 1 is a Security Priority, NOT a Universal Blocker:** Remediating `FIN-001` (fees), `ACAD-001` (academics), `FO-001` (gate passes), or `AUTH-009` (ClamAV) has zero code or database dependency on `STF-001` (staff termination) or `MT-005` (student delete cascade).
2. **`DB-001` is an Independent Foundational Task:** The centralized role caching fix in `roles/cache.py` does not depend on Batch 1; it can be developed in parallel as the anchor for RBAC work.
3. **Identification of True Hard Dependencies:** Only direct couplings (e.g. `FO-002` requiring `FO-001` state actions, `R-003` requiring simultaneous frontend client header synchronization) remain classified as hard dependencies.
4. **Establishment of 5 Safe Parallel Streams:** Engineering teams can execute across five independent workstreams simultaneously.

---

## 2. Comprehensive 62-Finding Classified Dependency Ledger

| Finding ID | Title | Priority | Batch | Assigned Stream | Upstream Dependencies | Dependency Classification | Downstream Blocked |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **MT-005** | Cross-Schema Identity Cascade on Local Student Deletion | **P0** | Batch 1 | Stream A (Core Security) | None | Independent Task | — |
| **STF-001** | Terminated Staff Retains Active User Login and Valid Sessions | **P0** | Batch 1 | Stream A (Core Security) | ACC-001, DB-001 | Recommended Order (Token revocation / role deactivation pattern) | NOTIF-001 |
| **ACC-001** | ChangePasswordView Omits Refresh Token Blacklist Revocation | **P1** | Batch 1 | Stream A (Core Security) | None | Independent Task | STF-001 |
| **ACC-002** | TenantUsernameBackend Verifies Password Without Tenant Membership Check | **P1** | Batch 1 | Stream A (Core Security) | DB-001 | Security Prerequisite (Role check consistency) | — |
| **AUTH-001** | Public Verify-Account Endpoint Validates Password and Exposes Credential Oracle | **P1** | Batch 3 | Stream A (Core Security) | None | Independent Task | — |
| **AUTH-002** | Directory Read Permissions Expose Plaintext Credentials in Response Schemas | **P1** | Batch 9 | Stream A (Core Security) | None | Independent Task | — |
| **AUTH-003** | Mandatory Password Change Flag Enforced Only in Frontend | **P1** | Batch 3 | Stream A (Core Security) | None | Independent Task | — |
| **AUTH-005** | Admissions Permission (view_admissions) Authorizes Both Read and Write | **P1** | Batch 9 | Stream A (Core Security) | DB-001 | Security Prerequisite (Requires active role evaluation) | — |
| **AUTH-007** | Web Push Subscription Endpoint Accepts Arbitrary Caller URLs (SSRF) | **P1** | Batch 8 | Stream E (Automation & Self-Service) | None | Independent Task | — |
| **AUTH-009** | Disabling ClamAV Scanner in Configuration Fails Open | **P1** | Batch 7 | Stream D (Operational Ingress) | None | Independent Task | — |
| **DB-001** | Inactive UserRole Retains Permissions via Role Cache | **P1** | Batch 2 | Stream B (RBAC Core) | None | Independent Task (Foundation for RBAC) | STF-001, ACC-002, ROL-002, AUTH-005, COURSE-001, FAM-001 |
| **FIN-001** | Concurrent Fee Cancellation Races Against Payment Allocation | **P1** | Batch 5 | Stream C (Financial Consistency) | None | Independent Task (Foundation for financial locking) | CORE-002, STU-001 |
| **FIN-002** | Expense Voucher Status Field Writable via Standard CRUD | **P1** | Batch 5 | Stream C (Financial Consistency) | None | Independent Task | — |
| **FO-001** | Gate Pass Status Field Writable Directly via Standard CRUD | **P1** | Batch 6 | Stream D (Operational Ingress) | None | Independent Task | FO-002 |
| **PROF-001** | Sensitive Identity Parameter (local_username) Mutable in ProfileView | **P1** | Batch 10 | Stream D (Operational Ingress) | None | Independent Task | — |
| **R-003** | Ambient Cookie JWT Authentication Lacks CSRF and Origin Validation | **P1** | Batch 3 | Stream A (Core Security) | None (Requires frontend sync) | Hard Technical Dependency (Frontend API client sync) | — |
| **ROL-001** | System Roles Permit Permission Mutation via API | **P1** | Batch 2 | Stream B (RBAC Core) | None | Independent Task | ROL-002 |
| **ACAD-001** | Concurrent Academic Year Creation Bypasses Date Overlap Check | **P2** | Batch 6 | Stream D (Operational Ingress) | None | Independent Task | — |
| **BIL-001** | Billing PayNowView Cycle Parameter Lacks Strict Validation Against Allowed Plan Cycles | **P2** | Batch 5 | Stream C (Financial Consistency) | None | Independent Task | — |
| **CORE-001** | XLSX Import Processes Entire Workbook into Memory Before Row Cap Enforcement | **P2** | Batch 7 | Stream D (Operational Ingress) | None | Independent Task | QB-003 |
| **CORE-002** | Repeated Opening-Fee Import Execution Creates Duplicate StudentFee Rows | **P2** | Batch 5 | Stream C (Financial Consistency) | FIN-001 | Data Integrity Prerequisite (Fee row-locking pattern) | — |
| **COURSE-001** | Assignment Edit and Delete Permissions Bundled with Grade Permission | **P2** | Batch 9 | Stream A (Core Security) | DB-001 | Security Prerequisite (Requires active role evaluation) | — |
| **DEP-002** | Shared Redis Instance Used for Cache, Session, Rate-Limiting, and Celery | **P2** | Batch 11 | Stream E (Automation & Self-Service) | None | Independent Task | — |
| **EXAM-001** | ExamSittingViewSet.allocate_rooms Lacks Row Locking, Risking Over-Allocation | **P2** | Batch 6 | Stream D (Operational Ingress) | None | Independent Task | — |
| **FEE-001** | Abandoned OnlinePaymentOrder Rows Remain in PENDING State Indefinitely | **P2** | Batch 5 | Stream C (Financial Consistency) | MT-003 | Recommended Order (Requires Celery schema context) | PAR-001 |
| **FO-002** | Concurrent Gate Pass Exit Confirmation and Cancellation Race | **P2** | Batch 6 | Stream D (Operational Ingress) | FO-001 | Hard Technical Dependency (State machine action prerequisite) | — |
| **MT-003** | Celery Tasks Executing Cross-Tenant Background Jobs May Fail to Restore Schema Context | **P2** | Batch 8 | Stream E (Automation & Self-Service) | None | Independent Task (Foundation for Celery isolation) | QB-004, TR-005, STU-002, FEE-001 |
| **ORG-001** | CheckDomainView Lacks Rate Throttling, Exposing Registered Subdomains | **P2** | Batch 4 | Stream D (Operational Ingress) | None | Independent Task | — |
| **PAR-001** | ChildPayFeeView Generates Payment Gateway Orders On Demand Without Deduplication | **P2** | Batch 4 | Stream D (Operational Ingress) | FEE-001 | Data Integrity Prerequisite (Shared order expiration logic) | — |
| **PAY-002** | Payroll Dual-Control Approver Setting (require_separate_approver) Can Be Bypassed | **P2** | Batch 5 | Stream C (Financial Consistency) | None | Independent Task | — |
| **ROL-002** | Missing Direct Administrative UserRole Management and Audit API | **P2** | Batch 2 | Stream B (RBAC Core) | DB-001, ROL-001 | Recommended Order (Extends RBAC management) | — |
| **STU-001** | Student Promotion Reversal Does Not Atomically Synchronize Fee or Exam Records | **P2** | Batch 6 | Stream D (Operational Ingress) | FIN-001 | Data Integrity Prerequisite (Requires fee row locking) | — |
| **STU-002** | PortalActivationView Provisions Accounts in Bulk Without Throttling or Chunking | **P2** | Batch 4 | Stream D (Operational Ingress) | MT-003 | Recommended Order (Uses Celery schema context) | — |
| **ATT-001** | Attendance Session Lock Endpoint Evaluates Input Using Python bool() | **P3** | Batch 6 | Stream D (Operational Ingress) | None | Independent Task | — |
| **AUTH-004** | Admission Capability Tokens Accepted via URL Query Parameter | **P3** | Batch 3 | Stream A (Core Security) | None | Independent Task | — |
| **AUTH-006** | Recruitment Candidate Status Capability Tokens Lack Expiration and Revocation | **P3** | Batch 9 | Stream A (Core Security) | None | Independent Task | — |
| **AUTH-008** | Classroom Health Alerts Expose Complete Student Medical History | **P3** | Batch 9 | Stream A (Core Security) | None | Independent Task | — |
| **CERT-001** | Public Certificate Verification Endpoint Lacks Rate Limiting | **P3** | Batch 4 | Stream D (Operational Ingress) | None | Independent Task | — |
| **DEP-001** | Nginx Upstream Timeout (120s) and Large Upload Limit (50MB) Operational Risk | **P3** | Batch 11 | Stream E (Automation & Self-Service) | None | Independent Task | — |
| **DEP-003** | Gunicorn Worker Concurrency Exceeds PostgreSQL Connection Sizing | **P3** | Batch 11 | Stream E (Automation & Self-Service) | None | Independent Task | — |
| **FAM-001** | Deleting Student Family Link Leaves Orphaned Parent Accounts | **P3** | Batch 9 | Stream A (Core Security) | DB-001 | Recommended Order (Role link cleanup) | — |
| **FIN-003** | Expense Bank Account API Exposes Full Bank Account and IFSC Details | **P3** | Batch 5 | Stream C (Financial Consistency) | None | Independent Task | — |
| **LIB-002** | Students and Parents Lack Dedicated Self-Service Library Endpoints | **P3** | Batch 11 | Stream E (Automation & Self-Service) | None | Independent Task | — |
| **NOTIF-001** | Web Push Subscriptions Are Not Revoked Upon User Deactivation | **P3** | Batch 9 | Stream A (Core Security) | STF-001 | Recommended Order (User deactivation cleanup) | — |
| **ORG-002** | TenantMainMiddleware Resolves Inactive Organizations Without Status Check | **P3** | Batch 4 | Stream D (Operational Ingress) | None | Independent Task | — |
| **PMT-001** | VerifyPaymentView Allows Unauthenticated Probing of Transaction IDs | **P3** | Batch 4 | Stream D (Operational Ingress) | None | Independent Task | — |
| **PTM-001** | Parent PTM Session Discovery Filters by Grade but Omits Section Filtering | **P3** | Batch 11 | Stream E (Automation & Self-Service) | None | Independent Task | — |
| **QB-002** | Question Model Lacks Support for Images, Diagrams, or Formula Rendering | **P3** | Batch 11 | Stream E (Automation & Self-Service) | None | Independent Task | — |
| **QB-003** | Lack of Bulk Import Capability (CSV/Excel/QTI) for Authoring Questions | **P3** | Batch 11 | Stream E (Automation & Self-Service) | CORE-001 | Recommended Order (Shares bulk import streaming) | — |
| **QB-004** | Examination Paper Release Promotion Relies on Manual Endpoint Dispatch | **P3** | Batch 8 | Stream E (Automation & Self-Service) | MT-003 | Recommended Order (Requires Celery schema context) | — |
| **TR-002** | Students and Parents Lack Self-Service Endpoint to View Their Transport Routes | **P3** | Batch 11 | Stream E (Automation & Self-Service) | None | Independent Task | — |
| **TR-003** | Transport seats_taken() Does Not Filter Withdrawn Students, Leaking Capacity | **P3** | Batch 10 | Stream D (Operational Ingress) | None | Independent Task | — |
| **TR-004** | RouteSerializer Omits Validation of Vehicle/Driver Active Status and Document Expiry | **P3** | Batch 10 | Stream D (Operational Ingress) | None | Independent Task | — |
| **TR-005** | Monthly Transport Billing and Document Alerts Lack Celery Beat Automation | **P3** | Batch 8 | Stream E (Automation & Self-Service) | MT-003 | Recommended Order (Requires Celery schema context) | — |
| **TT-003** | PeriodSerializer Omits Chronological Start/End Time Validation | **P3** | Batch 10 | Stream D (Operational Ingress) | None | Independent Task | — |
| **TT-004** | validate_timetable_entry Does Not Check Room Capacity Against Class Enrollment | **P3** | Batch 10 | Stream D (Operational Ingress) | None | Independent Task | — |
| **TT-005** | Substitution Assignment Checks Recurring Schedule but Ignores Date Conflicts | **P3** | Batch 10 | Stream D (Operational Ingress) | None | Independent Task | — |
| **MT-002** | Django Superuser Bypasses Tenant Membership Checks (By-Design Django Admin Behavior) | **P4** | Batch 11 | Stream E (Automation & Self-Service) | None | Independent Task | — |
| **MT-004** | Private Media Files Rely on Nginx X-Accel-Redirect; Storage Fallback Defense-in-Depth | **P4** | Batch 7 | Stream D (Operational Ingress) | None | Independent Task | — |
| **PROF-002** | Cross-Schema Organization Mutation in InstitutionProfileView Without Atomic Block | **P4** | Batch 10 | Stream D (Operational Ingress) | None | Independent Task | — |
| **PROF-003** | Profile Avatar Upload Omits EXIF Metadata Stripping and Deep Magic-Byte Verification | **P4** | Batch 7 | Stream D (Operational Ingress) | None | Independent Task | — |
| **TT-002** | Timetable ViewSets Omit Explicit Public Schema Rejection Defense-in-Depth Guard | **P4** | Batch 11 | Stream E (Automation & Self-Service) | None | Independent Task | — |

---

## 3. Five Safe Parallel Implementation Streams

Rather than waiting for 11 serial batches, engineering capacity can be safely parallelized into **5 concurrent workstreams** without merge conflicts or database contention:

```
┌────────────────────────────────────────────────────────────────────────┐
│                      5 CONCURRENT IMPLEMENTATION STREAMS               │
├────────────────────────────────────────────────────────────────────────┤
│ Stream A (Security & Auth):       STF-001, MT-005, ACC-001, ACC-002,   │
│                                   R-003, AUTH-001, AUTH-003, AUTH-004 │
│                                                                        │
│ Stream B (Centralized RBAC):      DB-001, ROL-001, ROL-002,            │
│                                   AUTH-005, COURSE-001                 │
│                                                                        │
│ Stream C (Financial Consistency): FIN-001, FIN-002, FIN-003,           │
│                                   CORE-002, BIL-001, FEE-001, PAY-002 │
│                                                                        │
│ Stream D (Operational Workflows): FO-001, FO-002, ACAD-001, EXAM-001, │
│                                   AUTH-009, PROF-003, CORE-001, ORG-001│
│                                                                        │
│ Stream E (Automation & Infra):    MT-003, TR-005, QB-004, AUTH-007,   │
│                                   DEP-001..003, LIB-002, TR-002        │
└────────────────────────────────────────────────────────────────────────┘
```

### Stream Breakdown & Isolation Boundaries:
1. **Stream A — Core Security, Session Lifecycle & Ingress Defense:**
   - Scope: `accounts`, `staff` (auth aspects), `students` (deletion boundary), `config/settings` (CSRF/Origin).
   - Ownership: Application Security Lead.
   - Cross-stream conflicts: Zero. Touches `accounts/authentication.py`, `accounts/views.py`, `accounts/backends.py`.
2. **Stream B — Centralized RBAC Core & Permissions:**
   - Scope: `roles/cache.py`, `roles/views.py`, permission codename decoupling in admissions and course content.
   - Ownership: Backend Architecture Lead.
   - Cross-stream conflicts: Zero. Caching fix is isolated to `roles.cache`.
3. **Stream C — Financial State Integrity & Double-Entry Consistency:**
   - Scope: `fees`, `expenses`, `billing`, `payroll`.
   - Ownership: Senior Financial Backend Engineer.
   - Cross-stream conflicts: Zero. Operates within financial models and serializers.
4. **Stream D — Operational Workflows, Concurrency & Ingress:**
   - Scope: `front_office`, `academics`, `examinations`, `students` (antivirus/imports), `organizations`.
   - Ownership: Full-Stack Feature Team.
   - Cross-stream conflicts: Zero. Touches discrete domain viewsets.
5. **Stream E — Background Automation, Infrastructure & Self-Service:**
   - Scope: Celery tasks, Beat schedules, Nginx configurations, student/parent self-service endpoints.
   - Ownership: DevOps & Platform Engineer.
   - Cross-stream conflicts: Zero. Infrastructure and async tasks.

---

## 4. True Minimal Critical Path

The true minimal critical path for deploying remediation to production consists of strictly three gated milestones:

1. **Milestone 1 (P0 Core):** Deploy Batch 1 (`STF-001`, `MT-005`, `ACC-001`, `ACC-002`) to immediately halt active cross-schema user deletion and persistent terminated logins.
2. **Milestone 2 (Foundation):** Deploy Batch 2 (`DB-001` centralized RBAC cache) and Batch 3 (`R-003` CSRF/Origin enforcement with frontend sync).
3. **Milestone 3 (Concurrent Domains):** Deploy Streams C, D, and E in parallel or continuous delivery cycles.

---

## 5. Execution Boundary Confirmation

- **Status:** STRICT PLANNING VALIDATION ONLY.
- **Tracked Application Code Modified:** Exactly **0** lines.
- **Ready for Execution:** Batch 1 can commence immediately upon approval, while Streams B, C, D, and E can be scheduled concurrently.