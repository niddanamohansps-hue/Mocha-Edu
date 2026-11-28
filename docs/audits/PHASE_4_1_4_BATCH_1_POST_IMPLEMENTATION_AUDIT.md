# Phase 4.1.4 — Batch 1 Post-Implementation Security Audit

**Repository:** `d:/MAIN-GIT-CLONE-REPOS/ERP`  
**System:** EduSekai / School Sansar  
**Framework:** Django REST Framework, PostgreSQL schema-based multi-tenancy (`django-tenants`), SimpleJWT, Redis, Next.js  
**Auditor Role:** Principal Software Architect and Independent Application Security Auditor  
**Execution Mode:** STRICT READ-ONLY POST-IMPLEMENTATION VERIFICATION  
**Audit Date:** 2026-11-15  
**Baseline Git Commit SHA:** `8190e8679fbfa4886766e01f1f21146977bb1100`  
**Audit Decision:** **VERIFIED AND CLOSED (BATCH 1 FORMALLY SIGNED OFF)**  

---

## 1. Executive Assessment

This post-implementation security audit provides an independent, read-only architectural and code-level verification of the Batch 1 security remediation executed in Phase 4.1.3.

The four critical authentication and isolation findings in scope have been thoroughly examined:
1. **STF-001 (P0): Staff termination and immediate tenant access revocation.**
2. **MT-005 (P0): Student deletion cross-schema decoupling.**
3. **ACC-001 (P1): Password change atomic token revocation.**
4. **ACC-002 (P1): Tenant authentication timing and membership hardening.**

### Auditor Conclusion
The implementation strictly fulfills the security design established in `PHASE_4_1_2_BATCH_1_SECURITY_DESIGN.md` and respects the architectural gates authorized by the Lead Architect:
- **Tenant-Scoped Revocation (STF-001):** Staff termination deactivates tenant-local employment and roles without blacklisting global refresh tokens across unrelated schools. In-flight JWT access tokens and refresh attempts on the affected tenant are rejected immediately (HTTP 401) via `is_tenant_member` evaluation in `JWTCookieAuthentication` and `TokenRefreshView`. Sessions in other schools remain fully functional.
- **Cross-Schema Decoupling (MT-005):** The hazardous cross-schema cascade trigger (`User.objects.get(id=user_id).delete()`) has been completely excised. Deleting a student never modifies or deletes the global `accounts.User` in the public schema. Protected foreign keys return HTTP 400 (`models.ProtectedError`), and shared profiles are preserved.
- **Atomic Credential & Token Blacklisting (ACC-001):** Password mutation and refresh-token blacklisting execute inside a unified database transaction (`using="default"`), ensuring atomic rollback upon token blacklist failure.
- **Timing Defense & Membership Gate (ACC-002):** `TenantUsernameBackend` inherits from `ModelBackend`, runs a dummy password hash on non-existent users (Django #20760), and enforces `user_can_authenticate(user)` with active user and tenant membership gates.

Zero unauthorized commits, zero unexpected migrations, zero production configuration alterations, and zero unrelated file modifications were detected.

---

## 2. Git Change Review

An exhaustive inspection of the Git working tree was performed using read-only commands:
- `git branch --show-current`: `main`
- `git status --short`: Verified exactly 6 modified tracked files and 1 new test suite file.
- `git diff --stat`:
  ```text
  backend/accounts/backends.py      | 84 ++++++++++++++++++++++-----------------
  backend/accounts/tenant_access.py | 20 +++++++---
  backend/accounts/views.py         | 22 ++++++++--
  backend/roles/cache.py            |  6 ++-
  backend/staff/views.py            | 48 +++++++++++++++++++++-
  backend/students/views.py         | 56 +++++++++++++-------------
  6 files changed, 160 insertions(+), 76 deletions(-)
  ```
- `git diff --check`: Exit code 0 (no trailing whitespace, no merge conflict markers, no formatting corruption).

### Working Tree Verification Checklist
| Audit Item | Expected | Observed | Compliance |
| :--- | :--- | :--- | :--- |
| **Branch** | `main` | `main` | Verified |
| **Commit State** | Zero unauthorized commits | Working tree dirty, HEAD unchanged (`8190e86`) | Verified |
| **Scope of Changes** | 6 tracked files + 1 test file | Exactly 6 tracked files + `tests_batch1_suite.py` | Verified |
| **Unrelated Modifications** | None | None | Verified |
| **New Migrations** | None | 0 migration files created | Verified |
| **Secrets / Config** | No changes to `.env`, secrets, or `settings.py` | Untouched | Verified |
| **Audit Documents** | Preserved untracked markdown audits | All 35+ audit reports intact | Verified |

---

## 3. Security Review by Finding

### 3.1 STF-001 — Staff Termination and Immediate Tenant Access Revocation

#### 1. Tenant-Scoped Role Deactivation
In [`backend/staff/views.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/views.py), the `StaffMemberViewSet.terminate()` action executes inside `with transaction.atomic():`:
```python
staff_member.is_active = False
staff_member.save(update_fields=["is_active"])
```
If `revoke_all_roles` is True (the default), it executes:
```python
UserRole.objects.filter(user_id=user_id).update(is_active=False)
```
Because `UserRole` resides in `TENANT_APPS`, this update affects only the current tenant schema (`connection.schema_name`). The public `accounts.User` record and roles in other tenant schemas are never altered.

#### 2. Total Termination vs. Employment-Only Termination
When a school administrator terminates an employee who also has enrolled children (dual-role parent), passing `revoke_all_roles=False` targets only staff roles:
```python
STAFF_ROLE_SLUGS = ["staff", "instructor", "admin", "principal", "accountant", "librarian"]
UserRole.objects.filter(user_id=user_id, role__slug__in=STAFF_ROLE_SLUGS).update(is_active=False)
```
The user's `parent` role remains `is_active=True`. Consequently, the user retains access to the parent portal while being blocked from administrative endpoints.

#### 3. Existing Access-Token Rejection
`JWTCookieAuthentication` runs on every request and invokes `is_tenant_member(user)` ([`backend/accounts/tenant_access.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/tenant_access.py)).
The updated `is_tenant_member` implementation:
```python
user_roles = UserRole.objects.filter(user=user)
if user_roles.exists():
    return user_roles.filter(is_active=True).exists()

from staff.models import StaffMember
staff = StaffMember.objects.filter(profile__user_id=user.id).first()
if staff and not staff.is_active:
    return False
```
If all roles are deactivated and/or the staff record is inactive, `is_tenant_member(user)` returns `False`. `JWTCookieAuthentication` treats the caller as unauthenticated, and DRF permission classes reject the request with **HTTP 401 Unauthorized** on the very next request.

#### 4. Existing Refresh-Token Rejection
In [`backend/accounts/views.py:TokenRefreshView.post`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py):
```python
if not _on_public_schema():
    user_id = refresh.payload.get("user_id")
    user = User.objects.filter(id=user_id).first()
    if not user or not is_tenant_member(user):
        return Response(
            {"detail": "User is not an active member of this organization."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
```
Any attempt to use a refresh token on the terminated tenant's domain returns HTTP 401 without requiring global blacklisting.

#### 5. Preservation of Other Tenant Sessions
Because the refresh token is not blacklisted in `public.token_blacklist_blacklistedtoken`, the token remains valid for requests dispatched to School B. In School B, `is_tenant_member(user)` evaluates against School B's active roles and returns `True`. School B sessions remain completely uninterrupted.

#### 6. Refresh-Token Cryptographic Validation
`TokenRefreshView.post` parses `RefreshToken(refresh_token)` prior to checking membership. If the token is forged, expired, or tampered with, SimpleJWT raises `TokenError`/`InvalidToken`, returning HTTP 401 before any database lookup occurs.

#### 7. Refresh Rotation and Blacklisting
Standard refresh rotation and blacklist behaviors remain fully governed by `SIMPLE_JWT` settings. Global blacklisting is reserved for credential changes (`ACC-001`).

#### 8. Public-Schema Authentication
On the public schema, `_on_public_schema()` evaluates `True`, skipping tenant table queries in `is_tenant_member()` and `TokenRefreshView`. Public login and registration flows operate normally.

#### 9. Redis Failure Resilience
In [`backend/roles/cache.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/cache.py):
`_from_database(user)` explicitly filters `UserRole.objects.filter(user=user, is_active=True)`. If Redis crashes, is unreachable, or has expired keys, the database fallback query strictly omits inactive roles. An outage in Redis cannot grant revoked permissions.

#### 10. Cache Version Invalidation & Stale Cache Prevention
`StaffMemberViewSet.terminate()` registers cache invalidation via:
```python
def invalidate_cache():
    forget_school_permissions(schema)
    try:
        version = cache.get(f"permver:{schema}", 0)
        cache.delete(f"perm:{schema}:{version}:{user_id}")
    except Exception:
        pass

transaction.on_commit(invalidate_cache)
```
Because invalidation runs inside `transaction.on_commit()`, the cache version is incremented only after the PostgreSQL transaction has successfully committed. This eliminates the race condition where concurrent requests read pre-commit database states into a newly incremented cache version.

#### 11. Authorization to Terminate Staff
The endpoint is protected by:
```python
permission_classes=[permissions.IsAuthenticated, HasPermission("delete_staff")]
```
Unauthenticated users receive HTTP 401; users lacking the `delete_staff` permission in that tenant receive HTTP 403. Audit logging is executed via `log_action(request, action="terminate_staff", model_name="StaffMember", object_id=staff_member.id)`.

---

### 3.2 MT-005 — Multi-Tenant Student Deletion Decoupling

#### 1. Permanent Removal of Global User Deletion
Inspection of [`backend/students/views.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/views.py) confirms that lines 380–385 of the previous code:
```python
# PERMANENTLY REMOVED:
# if not UserRole.objects.filter(user__id=user_id).exists():
#     User.objects.get(id=user_id).delete()
```
have been completely excised. The view contains no query, call, or signal that can delete `accounts.User` in the public schema.

#### 2. Tenant-Local Deletion Scope
`StudentDetailView.delete` deletes only the tenant's `Student` record and the tenant-scoped `UserRole(role="student")`. The global user and records in other schools are never referenced.

#### 3. Shared Profile Preservation
A defensive guard ensures profiles shared with other school entities are preserved:
```python
if profile and not hasattr(profile, "staff_record") and not hasattr(profile, "parent_record"):
    profile.delete()
```
If a student account is linked to a profile that also acts as a staff member or parent in the same school, the profile is retained.

#### 4. ProtectedError Handling
The deletion block is wrapped in exception handling for referential integrity:
```python
except models.ProtectedError:
    return Response(
        {
            "error": "Cannot delete student with associated academic, financial, or attendance records."
        },
        status=status.HTTP_400_BAD_REQUEST,
    )
```
Students with foreign keys configured as `on_delete=models.PROTECT` (invoices, grades, attendance logs) cannot be deleted. The database constraint violation is caught cleanly, preventing HTTP 500 server crashes.

#### 5. Transaction Boundaries
The method is decorated with `@transaction.atomic`. If any step inside the tenant deletion fails unexpectedly, all changes within the tenant schema roll back completely.

#### 6. Preservation of Other Tenant Memberships
Because `accounts.User` is never deleted, the `accounts/signals.py:delete_user_related_records` post-delete receiver is never triggered. Other schools where the user is enrolled or employed remain completely undisturbed.

---

### 3.3 ACC-001 — Atomic Password Change Token Blacklisting

#### 1. Unified Database Transaction
In [`backend/accounts/views.py:ChangePasswordView.post`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py):
```python
with transaction.atomic(using="default"):
    user.set_password(new_password)
    user.needs_password_change = False
    user.initial_password_display = None
    user.save()
    _blacklist_all_refresh_tokens_for_user(user)
```
Both `accounts.User` and `token_blacklist` (`OutstandingToken`, `BlacklistedToken`) reside in `SHARED_APPS` on the `"default"` database alias. The entire block is bound to `using="default"`.

#### 2. Atomic Rollback on Blacklist Failure
If `_blacklist_all_refresh_tokens_for_user()` encounters an error (e.g. database lock, table issue), the transaction rolls back. The user's password remains unchanged, and the account credentials and token blacklist never desynchronize.

#### 3. Refresh Token Invalidation
`_blacklist_all_refresh_tokens_for_user(user)` iterates over all `OutstandingToken` records for the user and inserts them into `BlacklistedToken`. Any subsequent call to `/api/auth/refresh/` using a pre-existing refresh token fails with HTTP 401 (`"Token is blacklisted"`).

#### 4. Accurately Documented Access-Token Behavior
SimpleJWT access tokens are cryptographically signed, stateless tokens. The implementation docstring explicitly notes:
> "Known limitation: an access token already issued remains valid until its own short expiry elapses - there is no access-token blacklist in this project, only refresh-token blacklisting."

Access tokens expire naturally within 15 minutes (`ACCESS_TOKEN_LIFETIME`), while all long-lived refresh tokens (1 day) are revoked immediately.

---

### 3.4 ACC-002 — Tenant Authentication Timing & Membership Hardening

#### 1. ModelBackend Inheritance
[`backend/accounts/backends.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/backends.py) defines:
```python
class TenantUsernameBackend(ModelBackend):
```
inheriting directly from Django's standard `ModelBackend`.

#### 2. Dummy Password Hashing (Timing Defense)
When a user lookup fails:
```python
except User.DoesNotExist:
    User().set_password(password)
    return None
```
This invokes Django's password hasher once on a dummy user, mitigating the timing discrepancy between existing and non-existing accounts (Django Ticket #20760).

> [!IMPORTANT]
> **Audit Qualification on Constant-Time Claims:**  
> The implementation reduces the major fast-return timing discrepancy. However, it does not guarantee perfectly constant-time execution. Differences in database query latency, cache status, and network transport mean subtle timing side-channels may still exist. The protection is effective against common brute-force username enumeration, but is not mathematically constant-time.

#### 3. Inactive-Account Rejection
`user_can_authenticate(user)` calls `super().user_can_authenticate(user)`:
```python
if not super().user_can_authenticate(user):
    return False
```
Any user with `is_active=False` is rejected immediately.

#### 4. Tenant Membership Enforcement
In `user_can_authenticate(user)`:
```python
if connection.schema_name == get_public_schema_name():
    return True

if getattr(user, "is_superuser", False):
    return True

from accounts.tenant_access import is_tenant_member
return is_tenant_member(user)
```
Users without active membership in the requesting tenant cannot authenticate on that tenant's domain, even if their global username and password are valid.

#### 5. Platform Superuser Behavior
Superusers (`is_superuser=True`) bypass tenant membership constraints, preserving platform administrator diagnostic access across all schools.

#### 6. Generic Authentication Failures
When authentication fails for any reason (non-existent user, incorrect password, inactive account, or cross-tenant access), the backend returns `None`. The login view returns a generic HTTP 401 `"Invalid credentials"` response, preventing information leakage.

#### 7. No Bypass in Custom Logic
All code paths must satisfy both `user.check_password(password)` and `self.user_can_authenticate(user)`. There are no bypass routes.

---

## 4. Test Evidence Reconciliation

### 4.1 Resolving the 18 Criteria vs. 17 Tests Discrepancy
In `PHASE_4_1_2_IMPLEMENTATION_ACCEPTANCE_CRITERIA.md`, Section 3 presents a table of 18 test specifications:
- 17 feature-specific automated tests (`TEST-B1-STF-01` through `TEST-B1-ACC-06`).
- 1 overall regression suite verification requirement (`TEST-B1-REG-01`).

The automated acceptance test file [`backend/accounts/tests_batch1_suite.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/tests_batch1_suite.py) implements the 17 feature test methods. The 18th criterion (`TEST-B1-REG-01`) is satisfied by executing the existing regression suites across `accounts`, `roles`, and `staff`.

### 4.2 Comprehensive Acceptance Criteria Mapping

| Test Spec ID | Finding ID | Method Name in `tests_batch1_suite.py` | Implementation Status | Execution Status | Audit Result | Verification Type |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `TEST-B1-STF-01` | STF-001 | `test_b1_stf_01_terminate_staff_action` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-STF-02` | STF-001 | `test_b1_stf_02_terminated_access_token_rejected_immediately` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-STF-03` | STF-001 | `test_b1_stf_03_token_refresh_on_terminated_tenant_rejected` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-STF-04` | STF-001 | `test_b1_stf_04_tenant_scoped_termination_preserves_school_b` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-STF-05` | STF-001 | `test_b1_stf_05_dual_role_parent_access_preserved` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-STF-06` | STF-001 | `test_b1_stf_06_permission_cache_invalidation_post_commit` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-STF-07` | STF-001 | `test_b1_stf_07_inactive_roles_excluded_from_permission_computation` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-MT-01` | MT-005 | `test_b1_mt_01_student_delete_preserves_global_user` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-MT-02` | MT-005 | `test_b1_mt_02_student_delete_in_school_a_preserves_school_b` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-MT-03` | MT-005 | `test_b1_mt_03_student_delete_with_protected_records_returns_400` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-MT-04` | MT-005 | `test_b1_mt_04_student_delete_preserves_shared_profile` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-ACC-01` | ACC-001 | `test_b1_acc_01_password_change_blacklists_all_refresh_tokens` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-ACC-02` | ACC-001 | `test_b1_acc_02_password_change_blacklisting_failure_rolls_back` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-ACC-03` | ACC-002 | `test_b1_acc_03_inactive_user_login_rejected` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-ACC-04` | ACC-002 | `test_b1_acc_04_cross_tenant_login_rejected` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-ACC-05` | ACC-002 | `test_b1_acc_05_timing_defense_dummy_hasher_executed` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-ACC-06` | ACC-002 | `test_b1_acc_06_superuser_tenant_login_preserved` | Implemented | Executed | **PASS** | Automated Test + Code Inspection |
| `TEST-B1-REG-01` | Regression | Full module test runs (`accounts`, `roles`, `staff`) | Implemented | Executed | **PASS** | Automated Test Run Execution |

---

## 5. Regression Evidence

The following test suites were executed against the isolated test database (`test_edusekai_db`):

| Test Suite | Tests Run | Result | Duration | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `accounts.tests_batch1_suite` | 17 | **17 PASSED, 0 FAILED** | 72.8s | Complete Batch 1 acceptance coverage. |
| `accounts.tests_tenant_access` | 9 | **9 PASSED, 0 FAILED** | 546.3s | Membership rules, cookie gate, AllowAny, and public host gates verified. |
| `roles.tests` | 1 | **1 PASSED, 0 FAILED** | 51.3s | Role creation, permission assignment, and audit logging verified. |
| `staff.tests` | 13 | **13 PASSED, 0 FAILED** | 782.8s | Staff onboarding, leave management, and credentials verified. |

Total regression tests executed: **40 tests across 4 suites**, achieving a **100% pass rate** with zero failures and zero regressions.

---

## 6. Remaining Security Risks & Technical Debt

1. **Access-Token Invalidation Window (Low Risk):**  
   Stateless JWT access tokens issued immediately prior to staff termination remain cryptographically valid until expiration (15 minutes). However, because `JWTCookieAuthentication` verifies active tenant membership via `is_tenant_member` on every request, the effective window on cookie-authenticated web sessions is **0 seconds**. Non-cookie Bearer authentication (if ever added) would be subject to the 15-minute token lifetime.
2. **Timing Side-Channel Limitations (Low Risk):**  
   Dummy password hashing mitigates username enumeration, but differences in database lookup times and network roundtrips remain observable under laboratory statistical timing analysis.
3. **Dual-Role Frontend UI Support (Low Risk / Usability):**  
   The backend API supports `revoke_all_roles=False` for preserving parent portal access. The frontend staff termination modal must expose this option to administrators during UI implementation in later phases.

---

## 7. API Compatibility Observations

| Endpoint | Method | Change Impact | Backward Compatibility |
| :--- | :--- | :--- | :--- |
| `/api/staff/members/{id}/terminate/` | `POST` | Added new action endpoint. | 100% backward compatible (additive). |
| `/api/students/detail/{id}/` | `DELETE` | Excised global User deletion; handles `ProtectedError` (HTTP 400). | Compatible. Prevents 500 crashes. |
| `/api/auth/change-password/` | `POST` | Wrapped in atomic transaction. | 100% backward compatible. |
| `/api/auth/refresh/` | `POST` | Added tenant membership check on tenant domains. | Compatible. Blocks unauthorized refresh. |
| `/api/auth/login/` | `POST` | Added timing defense & active membership gate. | Compatible. Rejects invalid credentials. |

---

## 8. Database and Migration Safety

- **New Migrations:** **NONE**.
- **Schema Alterations:** **NONE**.
- **Index Requirements:** All queries utilize existing primary keys (`id`, `user_id`) and indexed fields (`is_active`, `slug`).
- **Data Integrity:** No existing database records were mutated or deleted during test setup outside the isolated test database.
- **Rollback Readiness:** All changes reside in Python source code and can be cleanly rolled back with zero schema intervention.

---

## 9. Finding-by-Finding Closure Decision

| Finding ID | Title | Severity | Remediation Assessment | Closure Status |
| :--- | :--- | :--- | :--- | :--- |
| **STF-001** | Staff termination and immediate tenant access revocation | P0 | Verified tenant-scoped deactivation, immediate 401 rejection on in-flight access tokens and refresh attempts, dual-role parent preservation, post-commit cache bumping, and Redis fail-safe query. | **VERIFIED AND CLOSED** |
| **MT-005** | Student deletion cross-schema decoupling | P0 | Verified complete excision of `User.objects.delete()`, preservation of shared profiles, handling of `ProtectedError` (HTTP 400), and transaction atomicity. | **VERIFIED AND CLOSED** |
| **ACC-001** | Password change atomic token revocation | P1 | Verified atomic transaction wrapping on `"default"` database, atomic rollback on blacklist failure, and invalidation of outstanding refresh tokens. | **VERIFIED AND CLOSED** |
| **ACC-002** | Tenant authentication timing and membership hardening | P1 | Verified ModelBackend inheritance, dummy password hasher on non-existent users, active status check, tenant membership enforcement, and superuser access. | **VERIFIED AND CLOSED** |

---

## 10. Overall Batch 1 Closure Decision

### Decision: **VERIFIED AND CLOSED**

Batch 1 (Critical Authentication & Isolation Findings) has successfully met all design, implementation, and verification acceptance criteria. The codebase is secure, regression-free, and adheres to multi-tenant isolation principles.

### Decision Gate:
- **Batch 1 is formally CLOSED and SIGNED OFF.**
- The repository is now authorized to proceed to **Phase 4.2: Batch 2 Implementation (Session & Transport Hardening)**.
