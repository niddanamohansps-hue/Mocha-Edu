# Phase 4.1.2 — Implementation Acceptance Criteria & Test Matrix (Qualified Baseline)

**Repository:** EduSekai / School Sansar (`d:/MAIN-GIT-CLONE-REPOS/ERP`)  
**Role:** Principal Software Architect and Application Security Reviewer  
**Execution Mode:** **STRICT READ-ONLY DESIGN VALIDATION**  
**Audit Baseline:** **Phase 3.4.2 Qualified Audit Baseline + Architect Review Addendum**  
**Scope:** Acceptance criteria and automated test specifications for Batch 1 (`STF-001`, `MT-005`, `ACC-001`, `ACC-002`)

---

## 1. Implementation Boundaries & Governance

To ensure regression-free remediation during Batch 1 execution:
1. **Zero Database Schema Migrations:** None of the Batch 1 findings require alterations to table structures, new columns, or migration files. All fixes are view, backend, and utility logic corrections.
2. **Atomic Commits:** Each finding must be remediated in a dedicated, isolated commit with its corresponding unit/integration tests:
   - `commit 1: fix(staff): STF-001 revoke tenant access, bump cache post-commit, and blacklist tokens`
   - `commit 2: fix(students): MT-005 eliminate cross-schema User deletion and handle ProtectedError`
   - `commit 3: fix(accounts): ACC-001 atomic password change and token revocation with rollback`
   - `commit 4: fix(accounts): ACC-002 timing-safe authentication and active member enforcement`
3. **Fail-Closed Principle:** Any authorization, membership, or credential ambiguity must resolve to denied access (HTTP 401 / 403).
4. **Engineering Risk Qualification:** No remediation carries "zero" risk. All changes must be backed by concrete automated tests and regression test runs covering existing login, staff, student, parent, and admin workflows.

---

## 2. Detailed Acceptance Criteria by Finding

### 2.1 STF-001 — Immediate Tenant Access Revocation

#### Pre-conditions
- An active staff member (`StaffMember.is_active = True`) exists in tenant schema `school_a`.
- The staff member is linked to `profiles.Profile` with `user_id = user.id`.
- The user holds active `UserRole` entries in `school_a` (e.g. `role="teacher"`, `is_active=True`).
- The user holds active SimpleJWT access and refresh tokens.
- Optionally, the user also holds active employment or roles in `school_b`, or a parent role in `school_a`.

#### Implementation Specification
1. In `backend/staff/views.py` (`StaffMemberViewSet`):
   - Wrap termination logic in `transaction.atomic()`.
   - Set `staff_member.is_active = False` and save `update_fields=['is_active']`.
   - Deactivate tenant-local roles (either all roles or staff-specific roles according to invocation parameters).
   - Defer cache version bump to post-commit: `transaction.on_commit(lambda: forget_school_permissions(schema))`.
   - Call `_blacklist_all_refresh_tokens_for_user(user)`.
2. In `backend/roles/cache.py` (`_from_database`):
   - Filter `UserRole.objects.filter(user=user, is_active=True)`, preventing inactive roles from granting permissions upon cache rebuild.
3. In `backend/accounts/tenant_access.py` (`is_tenant_member`):
   - Require `UserRole.objects.filter(user=user, is_active=True).exists()`.

#### Post-conditions
- `StaffMember.is_active` is `False`.
- Target `UserRole` records in `school_a` have `is_active=False`.
- Post-commit hook bumps `permver:school_a`, clearing cached permissions across Redis without transaction race conditions.
- Outstanding SimpleJWT refresh tokens are blacklisted in `public.token_blacklist`.
- **Immediate Access Invalidation:** If all tenant roles are deactivated, in-flight JWT access tokens fail `is_tenant_member(user)` on the very next request and return HTTP 401 Unauthorized.
- Multi-Tenant Integrity: The user's `accounts.User.is_active` remains `True` in `public`. Roles and memberships in `school_b` remain completely intact.

---

### 2.2 MT-005 — Multi-Tenant Student Deletion Decoupling

#### Pre-conditions
- Student `stu_1` exists in tenant schema `school_a`, linked to `Profile` with `user_id = user_1.id`.
- `user_1` has active `UserRole(role="student")` in `school_a`.
- `user_1` also exists in tenant schema `school_b` (e.g., student in another branch).

#### Implementation Specification
- In `backend/students/views.py` (`StudentDetailView.delete:380-385`):
  - Completely excise lines 380–385 (`User.objects.get(id=user_id).delete()`).
  - Restrict deletion strictly to tenant-local entities: `Student`, `Profile` (if not shared), and `UserRole`.
  - Guard `profile.delete()`: if `hasattr(profile, 'staff_record')` or `hasattr(profile, 'parent_record')`, do not delete `profile`.
  - Wrap deletion in `try ... except models.ProtectedError:` and return HTTP 400 Bad Request.

#### Post-conditions
- In `school_a`: `Student` and local `UserRole(role="student")` are deleted. `Profile` is deleted only if not shared.
- In `public`: `accounts.User` record is **retained without modification** (`is_active=True`).
- In `school_b`: `Profile`, `Student`, and `UserRole` rows remain **100% untouched and functional**.
- `accounts.signals.cleanup_user_tenant_data` is **never triggered**.

---

### 2.3 ACC-001 — Atomic Password Change Token Blacklisting

#### Pre-conditions
- User is authenticated with valid credentials.
- User has one or more active refresh tokens across multiple sessions/devices.

#### Implementation Specification
- In `backend/accounts/views.py` (`ChangePasswordView.post`):
  ```python
  with transaction.atomic():
      self.request.user.set_password(serializer.validated_data['new_password'])
      self.request.user.save(update_fields=['password'])
      _blacklist_all_refresh_tokens_for_user(self.request.user)
  ```

#### Post-conditions
- `accounts.User.password` contains the newly hashed password.
- All outstanding refresh tokens previously issued for this user are blacklisted.
- Any attempt to use an old refresh token returns HTTP 401 (`"Token is blacklisted"`).
- **Rollback Guarantee:** If `_blacklist_all_refresh_tokens_for_user()` raises an exception, the entire atomic transaction rolls back, and the original password remains valid.

---

### 2.4 ACC-002 — Authentication Timing & Side-Channel Defense

#### Pre-conditions
- Request arrives at `/api/auth/login/` on a tenant subdomain or public domain.

#### Implementation Specification
- In `backend/accounts/backends.py` (`TenantUsernameBackend`):
  - Inherit from `django.contrib.auth.backends.ModelBackend`.
  - When user does not exist, execute `UserModel().set_password(password)` (reducing the fast-return timing discrepancy).
  - When user exists, execute `user.check_password(password)` first, followed by `self.user_can_authenticate(user)`.
  - In `user_can_authenticate(self, user)`:
    - Reject if `not super().user_can_authenticate(user)` (rejects `is_active=False`).
    - Allow if public schema.
    - Allow if superuser.
    - Assert `is_tenant_member(user)` on tenant schemas.

#### Post-conditions
- Inactive user (`is_active=False`) with correct password: returns HTTP 401 (`"Invalid credentials"`).
- Non-member user with correct password on tenant domain: returns HTTP 401 (`"Invalid credentials"`).
- Non-existent user: executes dummy password hash, returns HTTP 401 (`"Invalid credentials"`).
- Valid active tenant member: returns HTTP 200 with JWT tokens.
- Platform superuser: authenticates successfully on all domains.

---

## 3. Comprehensive Automated Test Verification Matrix

| Test ID | Finding | Test Scenario Description | Expected Result |
| :--- | :--- | :--- | :--- |
| `TEST-B1-STF-01` | `STF-001` | Terminate staff member via `/api/staff/{id}/terminate/`. | HTTP 200; `StaffMember.is_active == False`; `UserRole.is_active == False`. |
| `TEST-B1-STF-02` | `STF-001` | Send API request with staff member's pre-existing JWT access token immediately after termination. | HTTP 401 Unauthorized (`is_tenant_member` returns `False`). |
| `TEST-B1-STF-03` | `STF-001` | Attempt token refresh via `/api/auth/refresh/` using pre-existing refresh token after termination. | HTTP 401 Unauthorized (Token is blacklisted). |
| `TEST-B1-STF-04` | `STF-001` | Staff member in School A also holds student/staff record in School B. Terminate in School A. | School B records remain active; user can authenticate and access School B. |
| `TEST-B1-STF-05` | `STF-001` | Staff member in School A is also a Parent in School A. Terminate with `revoke_all_roles=False`. | Staff role is inactive; Parent role remains active; parent portal accessible; staff endpoints return HTTP 403. |
| `TEST-B1-STF-06` | `STF-001` | Simulate permission cache population during termination; verify `transaction.on_commit` ordering. | Cache invalidation executes strictly after DB commit; no stale active permissions reloaded. |
| `TEST-B1-STF-07` | `STF-001` | Verify `roles/cache.py:_from_database` when `UserRole.is_active=False`. | Database query excludes inactive roles; returns empty permission set. |
| `TEST-B1-MT-01` | `MT-005` | Delete student in School A with no financial/academic protect constraints. | Student deleted in School A; `accounts.User` in public schema STILL EXISTS. |
| `TEST-B1-MT-02` | `MT-005` | User has student record in School A and School B. Delete student in School A. | School A record deleted; School B record and `accounts.User` remain completely intact. |
| `TEST-B1-MT-03` | `MT-005` | Delete student with existing fee invoice (`fees.StudentFee`). | HTTP 400 Bad Request (`ProtectedError`); deletion rejected; data preserved. |
| `TEST-B1-MT-04` | `MT-005` | Delete student whose profile is shared with a `staff_record` or `parent_record`. | Student record deleted; Profile preserved; linked staff/parent record intact. |
| `TEST-B1-ACC-01` | `ACC-001` | User changes password via `/api/auth/password/change/`. | HTTP 200; password updated; all previous refresh tokens return HTTP 401 on refresh. |
| `TEST-B1-ACC-02` | `ACC-001` | Simulate exception inside `_blacklist_all_refresh_tokens_for_user()`. | Transaction rolls back; password hash remains original; old password still works. |
| `TEST-B1-ACC-03` | `ACC-002` | Attempt login with inactive user (`is_active=False`) and correct password. | HTTP 401 Invalid Credentials. |
| `TEST-B1-ACC-04` | `ACC-002` | Attempt login on School A with user who only belongs to School B. | HTTP 401 Invalid Credentials. |
| `TEST-B1-ACC-05` | `ACC-002` | Authenticate nonexistent user; verify `UserModel().set_password(password)` executes. | Returns `None` (HTTP 401); fast-return path eliminated. |
| `TEST-B1-ACC-06` | `ACC-002` | Attempt login on School A with platform superuser. | HTTP 200 OK (Superuser platform access preserved). |
| `TEST-B1-REG-01` | Regression | Full test suite execution across existing authentication, student, staff, and parent views. | 100% test pass rate with zero regression in existing test suite. |

---

## 4. Definition of Done (DoD) Checklist

- [ ] **Code Changes:**
  - [ ] `backend/staff/views.py`: Terminate action implemented with selective role deactivation, post-commit cache bump (`transaction.on_commit`), and token blacklisting.
  - [ ] `backend/roles/cache.py`: `_from_database` queries filter `UserRole.objects.filter(user=user, is_active=True)`.
  - [ ] `backend/accounts/tenant_access.py`: `is_tenant_member` asserts `UserRole.is_active=True`.
  - [ ] `backend/students/views.py`: `StudentDetailView.delete` lines 380–385 permanently removed; profile preservation check and `ProtectedError` handler in place.
  - [ ] `backend/accounts/views.py`: `ChangePasswordView` wrapped in `transaction.atomic()` with `_blacklist_all_refresh_tokens_for_user`.
  - [ ] `backend/accounts/backends.py`: `TenantUsernameBackend` inherits from `ModelBackend`, runs dummy hasher on nonexistent user, and overrides `user_can_authenticate`.
- [ ] **Database Integrity:**
  - [ ] Zero schema migrations required or generated.
  - [ ] Single-database consistency on alias `"default"` preserved.
- [ ] **Verification:**
  - [ ] All 18 automated test cases (`TEST-B1-STF-01` through `TEST-B1-REG-01`) pass with 100% assertion success.
  - [ ] Full regression test suite passes cleanly.
- [ ] **Audit Governance:**
  - [ ] Canonical finding IDs (`STF-001`, `MT-005`, `ACC-001`, `ACC-002`) referenced in git commit messages.
  - [ ] Git status verified clean prior to closing Batch 1.
