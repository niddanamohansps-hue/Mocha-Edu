# Phase 4.1.2 — Batch 1 Security Design Sign-Off (Qualified Baseline)

**Repository:** EduSekai / School Sansar (`d:/MAIN-GIT-CLONE-REPOS/ERP`)  
**Role:** Principal Software Architect and Application Security Reviewer  
**Execution Mode:** **STRICT READ-ONLY DESIGN VALIDATION** (Zero application code modified, zero tests executed, zero database operations)  
**Audit Baseline:** **Phase 3.4.2 Qualified Audit Baseline + Architect Review Addendum**  
**Scope:** Batch 1 — P0 Critical Tenant Isolation & Credential Life-Cycle (`STF-001`, `MT-005`, `ACC-001`, `ACC-002`)

---

## 1. Executive Summary & Review Scope

Phase 4.1.2 provides the definitive architectural and security design baseline for the four foundational findings in Batch 1. Following the Principal Architect's review, all design specifications have been refined to resolve race conditions, clarify role scopes, qualify side-channel guarantees, and establish rigorous failure testing requirements.

### Key Architecture & Security Decisions:
1. **`STF-001` Multi-Tenant Safe Revocation & Cache Race Elimination:**
   - Staff termination must **never** globally deactivate `accounts.User` because users may hold independent identities across multiple schools.
   - Termination deactivates `StaffMember.is_active = False` and the associated tenant roles.
   - **Cache Race Resolution:** To eliminate the race where Redis is invalidated before the PostgreSQL transaction commits (allowing a concurrent request to read pre-commit DB state and repopulate stale cache), Redis invalidation is deferred strictly until post-commit using `transaction.on_commit(lambda: forget_school_permissions(schema))`.
   - **Inactive Role Invalidation:** In `backend/roles/cache.py`, `_from_database(user)` is corrected to filter `UserRole.objects.filter(user=user, is_active=True)`, preventing inactive roles from granting permissions upon cache repopulation.
   - **Role Scope Policy:** By default, termination revokes all staff/instructor roles held by the user in that tenant (`role__slug__in=['staff', 'instructor', ...]` or all roles if total school exit is mandated). If total school exit is chosen, `is_tenant_member()` immediately fails closed.
2. **`MT-005` Tenant-Local Student Deletion & Profile Integrity:**
   - The root cause is strictly in `StudentDetailView.delete` (`backend/students/views.py:380-385`), which called `User.objects.get(id=user_id).delete()` on the public schema when no local roles remained, triggering platform-wide wipeout in `accounts/signals.py`.
   - Lines 380–385 are permanently removed.
   - **Profile Safety Guard:** Deleting a student checks `hasattr(profile, 'staff_record')` and `hasattr(profile, 'parent_record')`. If the profile is shared with another entity in the same school, `profile.delete()` is skipped and only `student.delete()` executes.
   - **Controlled ProtectedError Handling:** Catches `django.db.models.ProtectedError` (raised by `on_delete=models.PROTECT` on fees, library, gate pass) and returns a consistent HTTP 400 Bad Request response.
   - **Decoupled Lifecycle Policy:** Platform-level orphan user cleanup is treated as a separate, distinct roadmap item rather than an ad-hoc side effect of fixing MT-005.
3. **`ACC-001` Atomic Credential & Token Blacklisting:**
   - Both `ChangePasswordView` and `_blacklist_all_refresh_tokens_for_user()` operate on `SHARED_APPS` models (`accounts.User`, `OutstandingToken`, `BlacklistedToken`) on database alias `"default"`.
   - Wrapping both operations in `transaction.atomic()` guarantees all-or-nothing atomicity.
   - Source inspection confirms `_blacklist_all_refresh_tokens_for_user()` performs pure ORM operations, does not swallow exceptions, and contains no non-transactional side effects. If token blacklisting fails, the transaction rolls back cleanly, preserving the original password.
4. **`ACC-002` Qualified Side-Channel Defense & Active Member Enforcement:**
   - `TenantUsernameBackend` inherits from Django's `ModelBackend`.
   - **Timing Guarantee Qualified:** Non-existent accounts execute `UserModel().set_password(password)` using Django's default hasher to reduce the common fast-return timing delta (Ticket #20760). This significantly mitigates brute-force username enumeration, but does not claim identical microsecond CPU execution across varying hashers or account states.
   - Password checking (`user.check_password`) runs before `self.user_can_authenticate(user)`.
   - Inactive accounts (`user.is_active=False`) and non-tenant members (`is_tenant_member=False`) are rejected via `user_can_authenticate()`, returning `None` (generic 401).

---

## 2. STF-001 — Immediate Tenant Access Revocation Specification

### 2.1 Complete Authentication & Authorization Pipeline Trace
1. **Token Lifespan & Validation:**
   - `ACCESS_TOKEN_LIFETIME`: 15 minutes (`settings.py:381-383`).
   - `REFRESH_TOKEN_LIFETIME`: 1 day (`settings.py:384-386`).
   - On every request, `JWTCookieAuthentication` (`backend/accounts/authentication.py:7-24`):
     - Decodes `access_token` and verifies cryptographic signature and `exp`.
     - Invokes `is_tenant_member(user)` (`backend/accounts/tenant_access.py:22-42`).
2. **Tenant Membership Resolution:**
   - `is_tenant_member(user)` currently checks:
     ```python
     Profile.objects.filter(user_id=user.id).exists() or UserRole.objects.filter(user=user).exists()
     ```
   - **Correction:** Must assert active role status:
     ```python
     return UserRole.objects.filter(user=user, is_active=True).exists()
     ```
3. **Permission Evaluation & Cache Invalidation:**
   - DRF permission classes invoke `roles.cache.role_permissions(request)` (`backend/roles/cache.py:48-80`).
   - Permissions are cached under `perm:{schema}:{version}:{user.pk}` where `{version}` is stored in `permver:{schema}`.
   - **Cache Race Hazard & Solution:** Bulk updating roles via `UserRole.objects.filter(...).update(is_active=False)` does not trigger Django signals. Calling `forget_school_permissions()` inside an uncommitted transaction creates a race condition: a concurrent request reading between cache flush and DB commit would reload the old `is_active=True` state into the new cache version.
   - **The Fix:** Redis invalidation must be registered with `transaction.on_commit(lambda: forget_school_permissions(schema))`.

### 2.2 Dual-Role Handling & Revocation Scope
When a staff member is terminated:
- **Case 1: Total School Termination (Default Security Policy):**
  If the institution policy mandates complete removal of the user from the school:
  ```python
  UserRole.objects.filter(user_id=user_id).update(is_active=False)
  ```
  All roles are deactivated. `is_tenant_member(user)` immediately returns `False`. The user is completely blocked from the tenant on their next request.
- **Case 2: Employment-Only Termination (Preserving Parent Role):**
  If the staff member is also a parent of an enrolled student in the same school and must retain parent portal access:
  ```python
  STAFF_ROLE_SLUGS = ["staff", "instructor", "admin", "principal", "accountant", "librarian"]
  UserRole.objects.filter(user_id=user_id, role__slug__in=STAFF_ROLE_SLUGS).update(is_active=False)
  ```
  The user retains active `UserRole(role="parent")`. `is_tenant_member(user)` remains `True`, but their staff permissions (`view_staff`, `manage_admissions`, etc.) are completely revoked because `_from_database(user)` filters strictly active roles.

### 2.3 Exact Transaction & Revocation Implementation
In `backend/staff/views.py` (`StaffMemberViewSet`):
```python
@action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated, HasPermission('delete_staff')])
def terminate(self, request, pk=None):
    staff_member = self.get_object()
    user_id = staff_member.profile.user_id if staff_member.profile else None
    schema = connection.schema_name
    revoke_all_roles = request.data.get('revoke_all_roles', True)
    
    with transaction.atomic():
        # 1. Update StaffMember record to inactive
        staff_member.is_active = False
        staff_member.save(update_fields=['is_active'])
        
        if user_id:
            from roles.models import UserRole
            from roles.cache import forget_school_permissions
            from accounts.views import _blacklist_all_refresh_tokens_for_user
            from accounts.models import User
            
            # 2. Deactivate roles according to agreed scope policy
            if revoke_all_roles:
                UserRole.objects.filter(user_id=user_id).update(is_active=False)
            else:
                STAFF_ROLE_SLUGS = ["staff", "instructor", "admin", "principal", "accountant", "librarian"]
                UserRole.objects.filter(user_id=user_id, role__slug__in=STAFF_ROLE_SLUGS).update(is_active=False)
            
            # 3. Post-commit Redis cache invalidation (eliminates cache race)
            transaction.on_commit(lambda: forget_school_permissions(schema))
            
            # 4. Revoke outstanding refresh tokens
            user = User.objects.filter(id=user_id).first()
            if user:
                _blacklist_all_refresh_tokens_for_user(user)
    
    log_action(request, action='terminate_staff', model_name='StaffMember', object_id=staff_member.id)
    return Response({'status': 'Staff member terminated and tenant permissions revoked.'})
```

---

## 3. MT-005 — Tenant-Local Student Deletion Specification

### 3.1 Line-by-Line Root Cause Elimination
In `backend/students/views.py:380-385` (`StudentDetailView.delete`):
```python
# PERMANENTLY REMOVED:
# if not UserRole.objects.filter(user__id=user_id).exists():
#     try:
#         User.objects.get(id=user_id).delete()
#     except User.DoesNotExist:
#         pass
```
- **Why this was catastrophic:** `UserRole` exists only in the tenant schema. Deleting a student in School A left 0 roles in School A, triggering `User.delete()` on the `public` schema. That fired `cleanup_user_tenant_data` in `accounts/signals.py`, purging `Profile` and `UserRole` across **all other tenant schemas**.
- **Fix:** Removing these lines ensures that `public.accounts_user` is never touched by tenant student deletion.

### 3.2 Profile Preservation & Safe Deletion Logic
```python
@transaction.atomic
def delete(self, request, pk):
    try:
        student = Student.objects.select_related("profile").get(id=pk)
    except Student.DoesNotExist:
        return Response({"error": "Student not found"}, status=status.HTTP_404_NOT_FOUND)

    profile = student.profile
    user_id = profile.user_id if profile else None

    try:
        # 1. Delete student record (subject to ProtectedError from fees, library, etc.)
        student.delete()
        
        # 2. Delete profile ONLY if not shared with staff or parent entities
        if profile and not hasattr(profile, "staff_record") and not hasattr(profile, "parent_record"):
            profile.delete()
            
        # 3. Delete student role in THIS tenant
        if user_id:
            from roles.models import UserRole
            UserRole.objects.filter(user__id=user_id, role__slug="student").delete()
            
    except models.ProtectedError as exc:
        return Response(
            {"error": "Cannot delete student with associated academic, financial, or attendance records."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(status=status.HTTP_204_NO_CONTENT)
```

---

## 4. ACC-001 — Atomic Password Change Specification

### 4.1 Implementation Verification of `_blacklist_all_refresh_tokens_for_user`
Source inspection of `backend/accounts/views.py:35-48` confirms:
```python
def _blacklist_all_refresh_tokens_for_user(user):
    for outstanding in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=outstanding)
```
- Operates strictly on `OutstandingToken` and `BlacklistedToken` via Django ORM.
- Resides on database alias `"default"` in `SHARED_APPS`.
- Contains zero non-transactional side effects (no external API or cache calls).
- Does not swallow exceptions.
- Wrapping `user.set_password()` and `_blacklist_all_refresh_tokens_for_user(user)` in `with transaction.atomic():` ensures that if an exception occurs during token blacklisting, the password change is completely rolled back.

---

## 5. ACC-002 — Authentication Timing & Membership Specification

### 5.1 Qualified Timing Defense
- Django's built-in `ModelBackend.authenticate()` calls `UserModel().set_password(password)` when a user does not exist.
- **Qualified Claim:** This dummy password computation reduces the obvious fast-return timing discrepancy that allows trivial user enumeration. It does **not** guarantee identical execution time down to the microsecond, as differing password hashers, work factors, and subsequent database membership checks introduce natural timing variance.

### 5.2 Corrected `TenantUsernameBackend` Implementation
In `backend/accounts/backends.py`:
```python
class TenantUsernameBackend(ModelBackend):
    """
    Authenticates users using local_username or global username/email,
    strictly enforcing active status and tenant membership via user_can_authenticate.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None

        schema_name = connection.schema_name
        user = None

        # 1. Tenant schema: attempt local_username lookup first
        if schema_name != get_public_schema_name():
            try:
                profile = Profile.objects.filter(local_username=username).first()
                if profile and profile.user_id:
                    user = User.objects.filter(id=profile.user_id).first()
            except Exception:
                pass

        # 2. Fallback to global identifier (username or email)
        if user is None:
            try:
                if "@" in username:
                    user = User.objects.get(email__iexact=username)
                else:
                    user = User.objects.get(username__iexact=username)
            except User.DoesNotExist:
                # Run default hasher once to reduce timing difference (Django #20760)
                UserModel().set_password(password)
                return None

        # 3. Verify password first, then check active status and tenant membership
        if user.check_password(password) and self.user_can_authenticate(user):
            return user

        return None

    def user_can_authenticate(self, user):
        """
        Reject inactive users and users who do not belong to the current tenant schema.
        """
        # Base Django active check (user.is_active)
        if not super().user_can_authenticate(user):
            return False

        # Public schema: global users can authenticate
        if connection.schema_name == get_public_schema_name():
            return True

        # Superusers retain platform-wide access
        if getattr(user, "is_superuser", False):
            return True

        # Tenant schema: must be an active tenant member
        from accounts.tenant_access import is_tenant_member
        return is_tenant_member(user)
```

---

## 6. Refined Risk & Qualification Matrix

| Finding ID | Title | Technical Risk | Regression Risk | Mitigation Strategy |
| :--- | :--- | :---: | :---: | :--- |
| `STF-001` | Staff Termination Revocation | Low | Low (Managed) | Post-commit cache invalidation (`transaction.on_commit`); test suite asserts access token rejection on next request. |
| `MT-005` | Student Deletion Decoupling | Low | Low (Managed) | Remove 6 view lines; check `hasattr` for profile preservation; catch `ProtectedError`; multi-tenant test case. |
| `ACC-001` | Password Change Token Blacklist | Low | Low (Managed) | Single-connection atomic block; failure test asserts rollback of password update on simulated blacklist failure. |
| `ACC-002` | Timing Defense & Member Check | Low | Low (Managed) | Inherit from `ModelBackend`; dummy hash for non-existent users; test inactive user rejection and cross-tenant rejection. |

*Status of All Findings:* **DESIGN AND SOURCE VERIFIED** (Runtime verification to be performed via automated tests in Phase 4.1.3).
