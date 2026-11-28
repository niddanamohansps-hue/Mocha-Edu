# Phase 4.1.1 — Batch 1 Implementation Readiness Runbook

**Repository:** EduSekai / School Sansar (`d:/MAIN-GIT-CLONE-REPOS/ERP`)  
**Role:** Principal Software Architect and Security Reviewer  
**Execution Mode:** **STRICT READ-ONLY PLANNING VALIDATION**  
**Audit Baseline:** **Phase 3.4.2 Qualified Audit Baseline**  
**Scope:** Batch 1 — P0 Critical Tenant Isolation & Credential Life-Cycle (`STF-001`, `MT-005`, `ACC-001`, `ACC-002`)  

---

## 1. Executive Batch 1 Readiness Sign-Off

Batch 1 encompasses the four highest-priority foundational security and tenant isolation findings in the repository:
- **`STF-001` (Critical):** Terminated staff retains active User login and valid sessions.
- **`MT-005` (High):** Tenant-local student deletion cascades to destroy global accounts across all schemas.
- **`ACC-001` (High):** Password change omits refresh token blacklist revocation.
- **`ACC-002` (High):** Authentication backend checks password without tenant membership check, risking timing/enumeration side-channels.

### Readiness Verdict: FULLY READY FOR IMPLEMENTATION
Primary source inspection has verified the exact lines of code, database relationships, and potential side channels. The technical specifications below provide surgical, verified implementation steps ready for immediate execution upon user approval.

---

## 2. Deep Source Verification & Detailed Remediation Specifications

### 2.1 STF-001 — Staff Termination Credential & Session Revocation

#### A. Source Context & Flaw Mechanics
- **Files:** [`backend/staff/models.py:5-28`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/models.py#L5-L28), [`backend/staff/serializers.py:340-406`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/serializers.py#L340-L406), [`backend/staff/views.py:17-55`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/staff/views.py#L17-L55).
- **The Defect:**
  1. `StaffMember` has an `is_active` boolean field (default `True`), but `StaffMemberUpdateSerializer.Meta.fields` **omits `is_active`**, making it impossible to deactivate a staff member via the standard update endpoint.
  2. `StaffMemberViewSet` provides no dedicated termination action. If a staff member is deleted via `DELETE /api/staff/staff/{id}/`, Django cascades deletion from `StaffMember` to `Instructor`, but does **not** delete `Profile` or touch the global `accounts.User`.
  3. `Profile` retains `user_id`. `is_tenant_member(user)` evaluates `Profile.objects.filter(user_id=user.id).exists()`, which continues to return **`True`**.
  4. The user's `UserRole` assignments remain active (`is_active=True`).
  5. The user's outstanding JWT refresh and access tokens remain completely valid. A terminated employee can continue authenticating or refreshing sessions indefinitely.

#### B. Proposed Remediation Technical Specification
1. **Add `is_active` to Serializers:** Include `'is_active'` in `StaffMemberSerializer.Meta.fields` and `StaffMemberUpdateSerializer.Meta.fields`.
2. **Implement Dedicated `/api/staff/staff/{id}/terminate/` Action:**
   In `backend/staff/views.py` (`StaffMemberViewSet`):
   ```python
   @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated, HasPermission('delete_staff')])
   def terminate(self, request, pk=None):
       staff_member = self.get_object()
       user_id = staff_member.profile.user_id
       
       with transaction.atomic():
           staff_member.is_active = False
           staff_member.save(update_fields=['is_active'])
           
           if user_id:
               from roles.models import UserRole
               from roles.cache import invalidate_user_role_cache
               from accounts.views import _blacklist_all_refresh_tokens_for_user
               from accounts.models import User
               
               # 1. Deactivate all roles in this tenant schema
               UserRole.objects.filter(user_id=user_id).update(is_active=False)
               invalidate_user_role_cache(user_id)
               
               # 2. Revoke outstanding refresh tokens
               user = User.objects.filter(id=user_id).first()
               if user:
                   _blacklist_all_refresh_tokens_for_user(user)
       
       log_action(request, action='terminate_staff', model_name='StaffMember', object_id=staff_member.id)
       return Response({'status': 'Staff member terminated and credentials revoked.'})
   ```
3. **Transaction Boundary:** Wrapping the termination, role deactivation, and token blacklisting in `transaction.atomic()` guarantees that credentials cannot be revoked unless the status update succeeds.

---

### 2.2 MT-005 — Decoupling Student Deletion from Global Identity

#### A. Source Context & Flaw Mechanics
- **Files:** [`backend/students/views.py:343-386`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/students/views.py#L343-L386) (`StudentDetailView.delete`), [`backend/accounts/signals.py:14-55`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/signals.py#L14-L55) (`cleanup_user_tenant_data`).
- **The Defect:**
  In `StudentDetailView.delete`:
  ```python
  # Lines 378-385 in backend/students/views.py:
  if not UserRole.objects.filter(user__id=user_id).exists():
      try:
          User.objects.get(id=user_id).delete()  # <--- CRITICAL FLAW!
      except User.DoesNotExist:
          pass
  ```
  1. `UserRole` is a tenant table. The check `if not UserRole.objects.filter(user__id=user_id).exists():` queries strictly the **current tenant's schema**.
  2. When a student is deleted, their local `student` role is deleted. If the student has no other roles in *this* school, `StudentDetailView.delete` erroneously assumes the user is an orphan and calls `User.delete()` on the **`public.accounts_user`** table.
  3. `accounts/signals.py` receiver `cleanup_user_tenant_data` runs on `pre_delete, sender=User`. It loops across **EVERY TENANT IN THE DATABASE**, purging `Profile` and `UserRole` in every other school!
  4. A local school admin deleting a student record can instantly destroy that user's identity, guardian links, and enrollment records across other schools on the platform.

#### B. Correction of the Phase 4.1 Plan
- In Phase 4.1, it was incorrectly proposed to override `Student.delete()`.
- **The Correct Target:** `Student.delete()` is a normal ORM model delete. The defect is explicitly located in `StudentDetailView.delete` in `backend/students/views.py`!

#### C. Proposed Remediation Technical Specification
1. **Remove `User.delete()` entirely from `StudentDetailView.delete`:**
   ```python
   @transaction.atomic
   def delete(self, request, pk):
       student = get_object_or_404(Student.objects.select_related('profile'), id=pk)
       user_id = student.profile.user_id
       profile = student.profile
       
       # 1. Delete tenant-local student record (cascades to enrollments, history)
       student.delete()
       
       # 2. Delete tenant-local profile
       profile.delete()
       
       # 3. Clean up tenant-local roles
       if user_id:
           from roles.models import UserRole
           from roles.cache import invalidate_user_role_cache
           UserRole.objects.filter(user__id=user_id, role__slug='student').delete()
           invalidate_user_role_cache(user_id)
           
           # NEVER call User.objects.get(id=user_id).delete()!
           # Global User in public schema is preserved for multi-tenant and re-admission integrity.
       
       return Response(status=status.HTTP_204_NO_CONTENT)
   ```
2. **Re-Admission & Recovery:** Preserving the global `User` ensures that if a student is later re-enrolled or transfers between schools, their existing identity is intact.

---

### 2.3 ACC-001 — Password Change Refresh Token Revocation

#### A. Source Context & Flaw Mechanics
- **Files:** [`backend/accounts/views.py:246-282`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py#L246-L282) (`ChangePasswordView`), [`backend/accounts/views.py:26-38`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py#L26-L38) (`_blacklist_all_refresh_tokens_for_user`).
- **The Defect:**
  `ChangePasswordView.post()` updates `user.password` and resets `needs_password_change`, but completely omits calling `_blacklist_all_refresh_tokens_for_user(request.user)`.
  In contrast, `ResetPasswordConfirmView` (lines 325-330) explicitly invokes `_blacklist_all_refresh_tokens_for_user(user)`.
  An attacker holding a stolen refresh token can continue generating access tokens even after the legitimate user changes their password.

#### B. Proposed Remediation Technical Specification
In `ChangePasswordView.post()` (`backend/accounts/views.py`):
```python
with transaction.atomic():
    user.set_password(new_password)
    user.needs_password_change = False
    user.initial_password_display = None
    user.save(update_fields=['password', 'needs_password_change', 'initial_password_display'])
    
    # Atomically blacklist all outstanding refresh tokens
    _blacklist_all_refresh_tokens_for_user(user)
```
- **Failure Handling:** If token blacklisting encounters an error, `transaction.atomic()` rolls back the password change, preventing half-completed credential updates.

---

### 2.4 ACC-002 — Tenant Membership Pre-Check & Side-Channel Defense

#### A. Source Context & Flaw Mechanics
- **Files:** [`backend/accounts/backends.py:10-60`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/backends.py#L10-L60) (`TenantUsernameBackend`).
- **The Defect:**
  In the global identifier fallback branch (lines 52-58):
  ```python
  user = get_global_user(username)
  if user and user.check_password(password):  # <--- Evaluates password first!
      if user.is_superuser:
          return user
      if Profile.objects.filter(user_id=user.id).exists() or UserRole.objects.filter(user=user).exists():
          return user
      return None
  ```
  Because `check_password(password)` runs **before** checking tenant membership, an attacker can test passwords against any global user on any tenant subdomain.

#### B. Avoiding the Account Enumeration Side-Channel
- If we simply check tenant membership first and return `None` immediately, a request with a valid tenant username executes `check_password` (taking ~300ms of Argon2 CPU time), while an invalid username returns in ~1ms.
- This timing delta creates an **account enumeration oracle**.
- **The Secure Solution:** Execute a constant-time dummy password check when the user does not exist or does not belong to the tenant.

#### C. Proposed Remediation Technical Specification
In `TenantUsernameBackend.authenticate()` (`backend/accounts/backends.py`):
```python
user = get_global_user(username)
if not user:
    User().set_password(password)  # Burn equivalent CPU time
    return None

# Check tenant association
is_member = (
    user.is_superuser
    or Profile.objects.filter(user_id=user.id).exists()
    or UserRole.objects.filter(user=user).exists()
)

# Always execute check_password for constant-time behavior
valid_password = user.check_password(password)

if valid_password and is_member and user.is_active:
    return user

return None
```
- **Platform Superuser Preserved:** `user.is_superuser` is checked in `is_member`, preserving cross-tenant platform administrator access by design.
- **Constant-Time Security:** The password verification is always executed, eliminating timing side channels between existing and non-existing accounts.

---

## 3. Automated Test Specifications for Batch 1

Four dedicated automated test suites must be created and verified during Batch 1:

1. **`backend/staff/tests_lifecycle.py`:**
   - `test_staff_termination_deactivates_staff_record`: Verify `staff.is_active == False`.
   - `test_staff_termination_deactivates_tenant_user_roles`: Verify all `UserRole.is_active == False`.
   - `test_staff_termination_blacklists_refresh_tokens`: Verify refreshing with terminated staff token raises `TokenError`.
   - `test_staff_termination_blocks_subsequent_tenant_api_calls`: Verify subsequent requests return HTTP 401.
2. **`backend/students/tests_isolation.py`:**
   - `test_student_deletion_preserves_global_user`: Delete student; assert `accounts.User.objects.filter(id=user_id).exists()` is `True`.
   - `test_student_deletion_preserves_other_tenant_profiles`: Student enrolled in school A and school B; delete in school A; assert school B profile and roles are completely intact.
3. **`backend/accounts/tests_auth.py`:**
   - `test_change_password_blacklists_outstanding_refresh_tokens`: Issue refresh token A and B; change password with token A; assert token B fails on `/api/auth/refresh/`.
   - `test_change_password_atomic_rollback_on_error`: Mock blacklisting failure; assert password change is rolled back.
4. **`backend/accounts/tests_backends.py`:**
   - `test_tenant_backend_rejects_non_member_even_with_valid_password`: Authenticate with valid global password on foreign tenant; assert returns `None`.
   - `test_tenant_backend_constant_time_response`: Measure response timing between valid member and non-member; assert no statistically significant delta.
   - `test_tenant_backend_allows_superuser`: Superuser credentials authenticate successfully on tenant host.

---

## 4. Execution Boundary Confirmation

- **Status:** STRICT PLANNING VALIDATION ONLY. Zero application code modified.
- **Verification:** Batch 1 is 100% designed, verified, and ready for immediate implementation upon user authorization.