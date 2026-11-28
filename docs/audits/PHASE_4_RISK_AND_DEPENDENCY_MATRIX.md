# Phase 4.1 — Risk and Dependency Matrix

**Repository:** EduSekai / School Sansar (`d:/MAIN-GIT-CLONE-REPOS/ERP`)  
**Role:** Principal Software Architect, Application Security Lead, and Technical Project Manager  
**Execution Mode:** **STRICT READ-ONLY PLANNING ONLY** (Zero application code modified, zero tests executed, zero database operations)  
**Audit Baseline:** **Phase 3.4.2 Qualified Audit Baseline** (62 Canonical Findings, Complete DAG)  

---

## 1. Comprehensive Finding Dependency Matrix

The 62 canonical findings form a **Directed Acyclic Graph (DAG)** ensuring that foundational credential and isolation controls precede higher-level workflow and operational remediations.

| Finding ID | Canonical Title | Priority | Target Batch | Upstream Prerequisites | Downstream Blocked Findings | Blast Radius |
| :--- | :--- | :---: | :---: | :--- | :--- | :---: |
| **MT-005** | Cross-Schema Identity Cascade on Local Student Deletion | **P0** | Batch 1 | — | — | **High** |
| **STF-001** | Terminated Staff Retains Active User Login and Valid Sessions | **P0** | Batch 1 | ACC-001, DB-001 | NOTIF-001 | **High** |
| **ACC-001** | ChangePasswordView Omits Refresh Token Blacklist Revocation | **P1** | Batch 1 | — | STF-001 | **High** |
| **ACC-002** | TenantUsernameBackend Verifies Password Without Tenant Membership Check | **P1** | Batch 1 | DB-001 | — | **High** |
| **AUTH-001** | Public Verify-Account Endpoint Validates Password and Exposes Credential Oracle | **P1** | Batch 3 | — | — | **High** |
| **AUTH-002** | Directory Read Permissions Expose Plaintext Credentials in Response Schemas | **P1** | Batch 9 | — | — | **High** |
| **AUTH-003** | Mandatory Password Change Flag Enforced Only in Frontend | **P1** | Batch 3 | — | — | **High** |
| **AUTH-005** | Admissions Permission (view_admissions) Authorizes Both Read and Write | **P1** | Batch 9 | DB-001 | — | **High** |
| **AUTH-007** | Web Push Subscription Endpoint Accepts Arbitrary Caller URLs (SSRF) | **P1** | Batch 8 | — | — | **High** |
| **AUTH-009** | Disabling ClamAV Scanner in Configuration Fails Open | **P1** | Batch 7 | — | — | **High** |
| **DB-001** | Inactive UserRole Retains Permissions via Role Cache | **P1** | Batch 2 | — | STF-001, ACC-002, AUTH-005, COURSE-001, ROL-002, FAM-001 | **High** |
| **FIN-001** | Concurrent Fee Cancellation Races Against Payment Allocation | **P1** | Batch 5 | — | CORE-002, STU-001 | **High** |
| **FIN-002** | Expense Voucher Status Field Writable via Standard CRUD | **P1** | Batch 5 | — | — | **High** |
| **FO-001** | Gate Pass Status Field Writable Directly via Standard CRUD | **P1** | Batch 6 | — | FO-002 | **High** |
| **PROF-001** | Sensitive Identity Parameter (local_username) Mutable in ProfileView | **P1** | Batch 10 | — | — | **High** |
| **R-003** | Ambient Cookie JWT Authentication Lacks CSRF and Origin Validation | **P1** | Batch 3 | — | — | **High** |
| **ROL-001** | System Roles Permit Permission Mutation via API | **P1** | Batch 2 | — | ROL-002 | **High** |
| **ACAD-001** | Concurrent Academic Year Creation Bypasses Date Overlap Check | **P2** | Batch 6 | — | — | **Medium** |
| **BIL-001** | Billing PayNowView Cycle Parameter Lacks Strict Validation Against Allowed Plan Cycles | **P2** | Batch 5 | — | — | **Medium** |
| **CORE-001** | XLSX Import Processes Entire Workbook into Memory Before Row Cap Enforcement | **P2** | Batch 7 | — | QB-003 | **Medium** |
| **CORE-002** | Repeated Opening-Fee Import Execution Creates Duplicate StudentFee Rows | **P2** | Batch 5 | FIN-001 | — | **Medium** |
| **COURSE-001** | Assignment Edit and Delete Permissions Bundled with Grade Permission | **P2** | Batch 9 | DB-001 | — | **Medium** |
| **DEP-002** | Shared Redis Instance Used for Cache, Session, Rate-Limiting, and Celery | **P2** | Batch 11 | — | — | **Medium** |
| **EXAM-001** | ExamSittingViewSet.allocate_rooms Lacks Row Locking, Risking Over-Allocation | **P2** | Batch 6 | — | — | **Medium** |
| **FEE-001** | Abandoned OnlinePaymentOrder Rows Remain in PENDING State Indefinitely | **P2** | Batch 5 | MT-003 | PAR-001 | **Medium** |
| **FO-002** | Concurrent Gate Pass Exit Confirmation and Cancellation Race | **P2** | Batch 6 | FO-001 | — | **Medium** |
| **MT-003** | Celery Tasks Executing Cross-Tenant Background Jobs May Fail to Restore Schema Context | **P2** | Batch 8 | — | STU-002, FEE-001, TR-005, QB-004 | **Medium** |
| **ORG-001** | CheckDomainView Lacks Rate Throttling, Exposing Registered Subdomains | **P2** | Batch 4 | — | — | **Medium** |
| **PAR-001** | ChildPayFeeView Generates Payment Gateway Orders On Demand Without Deduplication | **P2** | Batch 4 | FEE-001 | — | **Medium** |
| **PAY-002** | Payroll Dual-Control Approver Setting (require_separate_approver) Can Be Bypassed | **P2** | Batch 5 | — | — | **Medium** |
| **ROL-002** | Missing Direct Administrative UserRole Management and Audit API | **P2** | Batch 2 | DB-001, ROL-001 | — | **Medium** |
| **STU-001** | Student Promotion Reversal Does Not Atomically Synchronize Fee or Exam Records | **P2** | Batch 6 | FIN-001 | — | **Medium** |
| **STU-002** | PortalActivationView Provisions Accounts in Bulk Without Throttling or Chunking | **P2** | Batch 4 | MT-003 | — | **Medium** |
| **ATT-001** | Attendance Session Lock Endpoint Evaluates Input Using Python bool() | **P3** | Batch 6 | — | — | **Low** |
| **AUTH-004** | Admission Capability Tokens Accepted via URL Query Parameter | **P3** | Batch 3 | — | — | **Low** |
| **AUTH-006** | Recruitment Candidate Status Capability Tokens Lack Expiration and Revocation | **P3** | Batch 9 | — | — | **Low** |
| **AUTH-008** | Classroom Health Alerts Expose Complete Student Medical History | **P3** | Batch 9 | — | — | **Low** |
| **CERT-001** | Public Certificate Verification Endpoint Lacks Rate Limiting | **P3** | Batch 4 | — | — | **Low** |
| **DEP-001** | Nginx Upstream Timeout (120s) and Large Upload Limit (50MB) Operational Risk | **P3** | Batch 11 | — | — | **Low** |
| **DEP-003** | Gunicorn Worker Concurrency Exceeds PostgreSQL Connection Sizing | **P3** | Batch 11 | — | — | **Low** |
| **FAM-001** | Deleting Student Family Link Leaves Orphaned Parent Accounts | **P3** | Batch 9 | DB-001 | — | **Low** |
| **FIN-003** | Expense Bank Account API Exposes Full Bank Account and IFSC Details | **P3** | Batch 5 | — | — | **Low** |
| **LIB-002** | Students and Parents Lack Dedicated Self-Service Library Endpoints | **P3** | Batch 11 | — | — | **Low** |
| **NOTIF-001** | Web Push Subscriptions Are Not Revoked Upon User Deactivation | **P3** | Batch 9 | STF-001 | — | **Low** |
| **ORG-002** | TenantMainMiddleware Resolves Inactive Organizations Without Status Check | **P3** | Batch 4 | — | — | **Low** |
| **PMT-001** | VerifyPaymentView Allows Unauthenticated Probing of Transaction IDs | **P3** | Batch 4 | — | — | **Low** |
| **PTM-001** | Parent PTM Session Discovery Filters by Grade but Omits Section Filtering | **P3** | Batch 11 | — | — | **Low** |
| **QB-002** | Question Model Lacks Support for Images, Diagrams, or Formula Rendering | **P3** | Batch 11 | — | — | **Low** |
| **QB-003** | Lack of Bulk Import Capability (CSV/Excel/QTI) for Authoring Questions | **P3** | Batch 11 | CORE-001 | — | **Low** |
| **QB-004** | Examination Paper Release Promotion Relies on Manual Endpoint Dispatch | **P3** | Batch 8 | MT-003 | — | **Low** |
| **TR-002** | Students and Parents Lack Self-Service Endpoint to View Their Transport Routes | **P3** | Batch 11 | — | — | **Low** |
| **TR-003** | Transport seats_taken() Does Not Filter Withdrawn Students, Leaking Capacity | **P3** | Batch 10 | — | — | **Low** |
| **TR-004** | RouteSerializer Omits Validation of Vehicle/Driver Active Status and Document Expiry | **P3** | Batch 10 | — | — | **Low** |
| **TR-005** | Monthly Transport Billing and Document Alerts Lack Celery Beat Automation | **P3** | Batch 8 | MT-003 | — | **Low** |
| **TT-003** | PeriodSerializer Omits Chronological Start/End Time Validation | **P3** | Batch 10 | — | — | **Low** |
| **TT-004** | validate_timetable_entry Does Not Check Room Capacity Against Class Enrollment | **P3** | Batch 10 | — | — | **Low** |
| **TT-005** | Substitution Assignment Checks Recurring Schedule but Ignores Date Conflicts | **P3** | Batch 10 | — | — | **Low** |
| **MT-002** | Django Superuser Bypasses Tenant Membership Checks (By-Design Django Admin Behavior) | **P4** | Batch 11 | — | — | **Low** |
| **MT-004** | Private Media Files Rely on Nginx X-Accel-Redirect; Storage Fallback Defense-in-Depth | **P4** | Batch 7 | — | — | **Low** |
| **PROF-002** | Cross-Schema Organization Mutation in InstitutionProfileView Without Atomic Block | **P4** | Batch 10 | — | — | **Low** |
| **PROF-003** | Profile Avatar Upload Omits EXIF Metadata Stripping and Deep Magic-Byte Verification | **P4** | Batch 7 | — | — | **Low** |
| **TT-002** | Timetable ViewSets Omit Explicit Public Schema Rejection Defense-in-Depth Guard | **P4** | Batch 11 | — | — | **Low** |

---

## 2. Technical Risk & Blast Radius Analysis

### 2.1 Risk Categorization Across Architectural Domains
| Risk Domain | Finding Count | High Blast Radius Findings | Primary Failure Modes | Architectural Safeguards |
| :--- | :---: | :--- | :--- | :--- |
| **Authentication & Identity** | 9 | `STF-001`, `ACC-001`, `ACC-002`, `AUTH-001`, `AUTH-003`, `R-003` | Stolen token reuse, persistent login after dismissal, password stuffing, cross-subdomain CSRF | Centralized token blacklisting, pre-auth tenant checks, multi-layer Origin & CSRFCheck |
| **Tenant Isolation & Schema Boundaries** | 8 | `MT-005`, `ORG-002`, `MT-002`, `MT-003`, `PROF-002`, `TT-002` | Cascading cross-schema user deletion, inactive tenant execution, Celery search_path bleed | Non-cascading soft links, middleware inactive checks, `schema_context` decorators, atomic blocks |
| **Authorization & RBAC** | 6 | `DB-001`, `ROL-001`, `ROL-002`, `AUTH-005`, `COURSE-001` | Inactive role permission retention, system role corruption, unauthorized write mutations | Cached permission filtering on `is_active=True`, immutable system roles, split read/write perms |
| **Financial Ledger & Billing** | 8 | `FIN-001`, `FIN-002`, `FIN-003`, `BIL-001`, `FEE-001`, `CORE-002`, `PAY-002` | Concurrent allocation race, negative balances, self-approved expense vouchers, duplicate fees | Row-level locking (`select_for_update`), read-only status in serializers, natural idempotency keys |
| **Operational Workflows & Scheduling** | 12 | `FO-001`, `FO-002`, `ACAD-001`, `EXAM-001`, `STU-001`, `TR-003`, `TR-004`, `TT-004` | Overlapping academic years, exam hall over-seating, phantom bus seats, state bypasses | ExclusionConstraints, state machine action endpoints, row-locked room allocation |
| **File Ingestion & Antivirus** | 4 | `AUTH-009`, `PROF-003`, `CORE-001`, `MT-004` | Fail-open malware ingestion, EXIF privacy leak, memory exhaustion during spreadsheet import | Fail-closed ClamAV policy, Pillow image re-encoding, openpyxl streaming row cap |
| **Public Surface & Abuse Prevention** | 5 | `ORG-001`, `CERT-001`, `PMT-001`, `STU-002`, `PAR-001` | Subdomain dictionary scanning, certificate scraping, unthrottled payment callback probing | ScopedRateThrottle across all unauthenticated endpoints, chunked async activation |
| **Infrastructure & Self-Service** | 10 | `DEP-001`, `DEP-002`, `DEP-003`, `LIB-002`, `TR-002`, `QB-002`, `QB-003` | Redis memory exhaustion, connection pool exhaustion, lack of student self-service | Isolated Redis databases, PgBouncer pooling, scoped self-service endpoints |

### 2.2 Multi-Tenant Database Safety & Schema Boundary Hazards
1. **Shared PostgreSQL Connection Hazard:** `DATABASES['default']` shares one database connection pool across all schemas. Setting `SET search_path = tenant_a, public` alters connection state. Remediation must ensure that any middleware or background worker resets or re-asserts `search_path` on every single request or task execution.
2. **Cross-Schema Cascade Hazard:** Foreign keys pointing from a tenant table to `public.accounts_user` must never carry physical ON DELETE CASCADE constraints. When remediating `MT-005`, all models must use `db_constraint=False` and Django signals must never cascade deletions from local entities to global accounts.
3. **Cross-Schema Transaction Atomicity:** Updating `public.organizations_organization` and `tenant.profiles_institutionprofile` in `PROF-002` uses the same underlying connection. Wrapping them in `transaction.atomic(using='default')` ensures atomic consistency without distributed transactions.

---

## 3. Regression Testing Protocols & Verification Matrix

### 3.1 Testing Architecture
Every batch remediation must pass four levels of automated verification:
1. **Unit Tests:** Isolated serializer, validator, and model method tests.
2. **Integration Tests:** End-to-end API view requests using DRF `APIClient` verifying request parsing, status codes, and payload schemas.
3. **Multi-Tenant Schema Isolation Tests:** Executed via `CloneBaseSchemaRunner` (`backend/config/test_runner.py`), verifying queries execute within the active schema and reject cross-schema data leakage.
4. **Multi-Threaded Barrier Concurrency Tests:** Utilizing `threading.Barrier` across multiple threads to trigger concurrent race conditions and verify row-level locks.

### 3.2 Concurrency Verification Test Specifications
- **`FIN-001` Test:** Two threads simultaneously post `/api/fees/student-fees/{id}/cancel/` and `/api/fees/payments/` for the same fee row. Assert one succeeds and the second fails with validation error or locks cleanly without negative balance.
- **`FO-002` Test:** Two threads call `/api/front-office/gate-passes/{id}/exit/` and `/api/front-office/gate-passes/{id}/cancel/`. Assert strictly one transition succeeds.
- **`ACAD-001` Test:** Two threads insert overlapping date ranges for `AcademicYear`. Assert PostgreSQL `ExclusionConstraint` raises `IntegrityError`.
- **`EXAM-001` Test:** Two threads allocate students to a room with remaining capacity of 1. Assert exactly 1 student is seated and the second receives capacity exceeded error.

---

## 4. Special Security & Architectural Deep Dives

### 4.1 R-003: Ambient Cookie CSRF & Multi-Layer Request Security Specification

#### A. Precise Browser Threat Model
- **Host-Only Scoping:** In `set_jwt_cookies`, omitting `domain` produces a host-only cookie for `victim.schoolsansar.com`. Under RFC 6265, this restricts destination delivery to `victim.schoolsansar.com`, but does **not** evaluate the initiating page origin. A request initiated from `attacker.schoolsansar.com` targeting `victim.schoolsansar.com` satisfies the destination check.
- **Same-Site Sibling Subdomain Relationship:** Under the Public Suffix List (PSL), `schoolsansar.com` is the registrable domain (eTLD+1). Both `attacker.schoolsansar.com` and `victim.schoolsansar.com` share this eTLD+1. Therefore, cross-subdomain requests between them are classified by browsers as **Same-Site, Cross-Origin**.
- **SameSite=Lax Inefficacy:** Because `SameSite=Lax` restricts cookie transmission only on **Cross-Site** requests, it provides **zero defense** against same-site cross-subdomain requests. Ambient cookies are unconditionally attached.
- **DRF CSRF Exemption:** DRF's `APIView.as_view()` wraps dispatches in `@csrf_exempt`, completely bypassing Django's `CsrfViewMiddleware`.
- **Default Parsers:** DRF's default parser list includes `FormParser` and `MultiPartParser`, allowing simple HTML form submissions (`application/x-www-form-urlencoded`) to bypass CORS preflights and execute state-changing actions.

#### B. Why `X-Requested-With` Alone Is NOT a Complete Solution
While standard HTML forms cannot emit custom headers, any JavaScript executing on a compromised or malicious sibling subdomain (`attacker.schoolsansar.com`) can easily issue `fetch()` or `XMLHttpRequest` and set `headers: {'X-Requested-With': 'XMLHttpRequest'}`. If CORS is misconfigured or if an attacker exploits a subdomain XSS, custom header checks alone fail completely. Therefore, `X-Requested-With` is strictly an auxiliary layer, not a standalone defense.

#### C. The Four-Layer Implementation Architecture
1. **Layer 1: Origin / Referer Validation (Primary Boundary Defense):**
   In `JWTCookieAuthentication.authenticate()`, inspect `request.META.get('HTTP_ORIGIN')` (falling back to `HTTP_REFERER`) on all state-changing methods (`POST`, `PUT`, `PATCH`, `DELETE`).
   Validate that `origin == f'https://{request.get_host()}'`. Browsers forbid JavaScript from modifying the `Origin` header. Any request initiated from a sibling subdomain (e.g. `Origin: https://attacker.schoolsansar.com`) targeting `Host: victim.schoolsansar.com` is immediately rejected with HTTP 403 Forbidden.
2. **Layer 2: Django `CSRFCheck` Integration (Synchronizer Token Pattern):**
   Integrate DRF's internal `CSRFCheck` within `JWTCookieAuthentication` for cookie-authenticated sessions. Require `X-CSRFToken` header matching the cookie token. Because Same-Origin Policy (SOP) blocks `attacker.schoolsansar.com` from reading cookies or DOM storage from `victim.schoolsansar.com`, the attacker cannot obtain the token.
3. **Layer 3: Global Parser Restriction to JSON:**
   In `backend/config/settings.py`, explicitly declare:
   ```python
   REST_FRAMEWORK['DEFAULT_PARSER_CLASSES'] = ('rest_framework.parsers.JSONParser',)
   ```
   Simple HTML forms cannot emit raw JSON; form POSTs fail with `HTTP 415 Unsupported Media Type`. Dedicated upload endpoints explicitly opt into `parser_classes = [MultiPartParser]`.
4. **Layer 4: Frontend Client Alignment:**
   Update `tenant_frontend/src/lib/api/client.ts` to automatically read the CSRF cookie and attach `X-CSRFToken` and `X-Requested-With` to all Axios/fetch requests.

---

### 4.2 PROF-002: InstitutionProfile Dual-Write Atomic Transaction Specification

#### A. Source Context
In `backend/profiles/views.py:75-105`, `InstitutionProfileView.patch` updates both `tenant` (`public.organizations_organization`) and `profile` (`school1.profiles_institutionprofile`):
```python
tenant.name = request.data.get('name', tenant.name)
tenant.save()
profile.tagline = request.data.get('tagline', profile.tagline)
profile.save()
```

#### B. Database Connection & Transaction Boundary Analysis
- Both models reside on database alias `'default'` (`DATABASES['default']`).
- Schema separation is achieved via PostgreSQL `search_path`, not separate database instances.
- Because both models share the exact same underlying connection, wrapping the operations in `transaction.atomic(using='default')` is 100% supported by PostgreSQL and Django.

#### C. Proposed Candidate Remediation
```python
with transaction.atomic(using='default'):
    if tenant_changed:
        tenant.save(update_fields=tenant_update_fields)
    profile.save(update_fields=profile_update_fields)
```
- **Verification:** Simulate failure during `profile.save()`; assert `tenant.save()` rolls back cleanly, leaving organization metadata consistent.

---

### 4.3 PROF-003: Profile Avatar Upload Defense-in-Depth Specification

#### A. Source & Execution Context
- Django's `ImageField` and Pillow handle avatar uploads in `ProfileSerializer`.
- Django's `ImageField` runs Pillow verification; non-image files, executable binaries, and PHP/shell scripts are rejected with HTTP 400.
- In production, Nginx serves `/media/` with `X-Content-Type-Options: nosniff`, preventing MIME-sniffing execution.

#### B. Justification for Informational Defense-in-Depth Classification
The absence of EXIF metadata stripping is a privacy hygiene issue (e.g. photos containing GPS location coordinates), not an executable code injection vulnerability. Therefore, `PROF-003` remains strictly classified as **Informational Defense-in-Depth**.

#### C. Proposed Hygiene Remediation
In `ProfileSerializer.validate_avatar()`:
```python
from PIL import Image
import io

def validate_avatar(self, value):
    image = Image.open(value)
    image.verify()
    
    # Re-encode image to strip EXIF metadata cleanly
    value.seek(0)
    img = Image.open(value)
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    value.file = buffer
    return value
```

---

## 5. Execution Boundary Confirmation

- **Planning Governance:** STRICT READ-ONLY PLANNING ONLY. Zero code changes implemented.
- **Verification:** Review master plan and batch specifications before requesting Phase 4 implementation approval.