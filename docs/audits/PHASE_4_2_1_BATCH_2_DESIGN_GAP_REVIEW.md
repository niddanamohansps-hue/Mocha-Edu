# Phase 4.2.1 — Batch 2 Security Design Gap Review
## Technical Architecture, Gap Resolution & Readiness Assessment

**Repository:** `d:/MAIN-GIT-CLONE-REPOS/ERP`  
**System:** EduSekai / School Sansar  
**Framework:** Django REST Framework, PostgreSQL schema-based multi-tenancy (`django-tenants`), SimpleJWT, Redis  
**Role:** Principal Software Architect, Django REST Framework Security Engineer, Multi-Tenant SaaS Security Auditor  
**Execution Mode:** STRICT READ-ONLY DESIGN VALIDATION  
**Audit Baseline:** Phase 3.4.2 Qualified Audit Baseline (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)  
**Authoritative Scope:**  
- `DB-001` — Inactive UserRole Retains Permissions via Role Cache & Direct Queries (High / P1)  
- `ROL-001` — System Roles Permit Permission Mutation via API (High / P1)  
- `ROL-002` — Missing Direct Administrative UserRole Management and Audit API (Medium / P2)  
**Date:** 2026-11-15  
**Readiness Status:** **READY WITH CONDITIONS**  

---

## 1. Executive Assessment

Following the completion and independent post-implementation audit of Batch 1 (`STF-001`, `MT-005`, `ACC-001`, `ACC-002`), this Phase 4.2.1 review conducts a rigorous, line-by-line design gap analysis of the preliminary Batch 2 planning artifacts. 

The preliminary Phase 4.2 planning documents successfully identified the root causes of active-role query bypasses across the codebase (`DB-001`), the missing immutability checks on system roles in `RoleViewSet` (`ROL-001`), and the absence of a direct administrative endpoint for managing user-role bindings (`ROL-002`). However, five critical architectural vulnerabilities and operational gaps were identified during this review:

1. **Gap A (Privilege Escalation via UserRole Modification):** The initial `UserRoleViewSet` design prevented self-promotion on creation but failed to restrict `role_id` and `user_id` mutation during `PATCH`/`PUT` updates, enabling administrative self-promotion to `owner` or other privileged roles.
2. **Gap B (Custom Role Delegation Ceiling):** Protecting system roles (`ROL-001`) without bounding custom role creation allows administrators with `change_role` to construct arbitrary custom roles containing permissions beyond their own granted authority (e.g., financial manipulation, grade tampering, exam leaks).
3. **Gap C (Non-Transactional Audit Logging):** `core.audit.log_action()` currently catches and swallows all exceptions, permitting privileged role mutations to succeed silently without an audit log record if database constraints or connection issues occur.
4. **Gap D (Redis Failure & Stale Cache Resurfacing):** Relying solely on `cache.incr("permver:{schema}")` creates a critical failure mode: if Redis fails during role deactivation and subsequently recovers before key TTL expiration, stale cached permissions resurface for dual-role users.
5. **Gap E (Tenant Boundary & Profile Validation Integrity):** Initial serializer draft referenced nonexistent `Profile.is_active` fields and lacked strict tenant-scoped profile validation, risking accidental cross-tenant role assignments by platform superusers.

This document formally resolves all five gaps, establishes a fail-safe dual-key permission validation model, formalizes atomic audit persistence, bounds custom role delegation, and expands the acceptance test matrix from 20 to 28 comprehensive scenarios.

---

## 2. Source Code Verification Results

A comprehensive inspection of the current working tree and live backend code revealed the following facts:

| Component / File | Current Source Implementation | Audit Finding & Gap Identification |
| :--- | :--- | :--- |
| **`backend/roles/constants.py`** | Defines `SYSTEM_PERMISSIONS` including `view_role`, `add_role`, `change_role`, `delete_role`. | **No `manage_roles` permission exists.** The previous design's reference to `manage_roles` was an invented permission codename. All role management must be mapped to `view_role`, `add_role`, `change_role`, and `delete_role`. |
| **`backend/roles/models.py`** | `UserRole` defines `unique_together = ("user", "role")` and an index on `["user", "role", "is_active"]`. No custom manager exists. | Reassigning a previously deactivated role via direct `create()` triggers a database `UniqueViolation` (`IntegrityError` 500). Creation logic must detect inactive existing records and reactivate them. |
| **`backend/roles/views.py:63-79`** | `RoleViewSet.perform_update()` permits updating permissions on any role: `updated_role = serializer.save()`. | Confirmed source defect `ROL-001`. System roles (`is_system_role=True`) permit full permission mutation via PUT/PATCH. |
| **`backend/core/audit.py`** | `log_action()` executes `AuditLog.objects.create(...)` wrapped in `except Exception: logger.exception(...)`. | `AuditLog` writes synchronously to the tenant schema on the `default` DB connection. Swallowing exceptions violates non-repudiation: if audit creation fails, role changes still commit. |
| **`backend/profiles/models.py`** | `Profile` is a tenant model linked by `user_id = models.UUIDField(db_index=True)`. Has no `is_active` field. | Proposed `Profile.is_active` checks in draft serializers were invalid. Tenant membership validation must verify `Profile.objects.filter(user_id=...).exists()`, while active status resides on `accounts.User.is_active`. |
| **`backend/roles/cache.py`** | Caches `perm:{schema}:{version}:{user.pk}`. Bumps `permver:{schema}` on role/user-role save/delete. | If Redis is unreachable during `forget_school_permissions()`, the version is not bumped. If Redis recovers with unexpired keys, stale permissions resurface for dual-role users. |

---

## 3. Critical Design Gap Resolutions

### 3.1 Critical Gap A — UserRole Self-Promotion and Mutation Hardening

#### Vulnerability Analysis
In the preliminary design, `UserRoleViewSet.perform_create()` prevented an administrator from assigning the `owner` role or granting a role to themselves if they lacked ownership. However, `perform_update()` only checked:
```python
# FLAWED PRELIMINARY LOGIC:
if instance.user == request.user and not validated_data.get("is_active", True):
    raise ValidationError("Administrators cannot deactivate their own roles.")
```
An administrator with `change_role` could issue:
```http
PATCH /api/roles/user-roles/<own-userrole-id>/ HTTP/1.1
Content-Type: application/json

{"role_id": "<owner_role_uuid>"}
```
Because `role_id` was not guarded on update, the administrator would be elevated to School Owner, completely bypassing the creation-time hierarchy check.

#### Resolved Security Policy
1. **Strict Immutability of Identity and Role (`user_id` and `role_id`):**
   A `UserRole` represents a specific historical binding between a user and a role. In `UserRoleAdminSerializer`, `user_id` and `role_id` are strictly immutable on update (`update` and `partial_update`). Attempting to submit `user_id` or `role_id` in a PUT/PATCH payload is rejected with HTTP 400 (`"Role assignment cannot be modified in place. Revoke the existing assignment and create a new one."`).
2. **Permitted Updates Limited to `is_active`:**
   The only mutable field on an existing `UserRole` is `is_active` (activation / deactivation).
3. **Anti-Self-Deactivation / Anti-Self-Revocation:**
   An administrator cannot deactivate their own active `UserRole` if:
   - The role is `owner`.
   - The role provides `change_role` and the administrator has no other active role providing `change_role` in this tenant.
4. **Owner Protection:**
   - Only a tenant `owner` (or platform superuser) may deactivate or reactivate an `owner` `UserRole`.
   - Standard administrators with `change_role` cannot deactivate an owner's role assignment under any circumstance.
5. **Platform Superuser Exemption:**
   Platform superusers (`is_superuser=True`) may manage roles across tenants for emergency support, but must operate within the current tenant context and cannot assign roles to accounts without a tenant profile.

---

### 3.2 Critical Gap B — Custom Role Permission Delegation Ceiling

#### Vulnerability Analysis
`ROL-001` locks down system roles (`is_system_role=True`) against permission modifications. However, an administrator holding `change_role` could simply create a custom role (e.g., `"Academic Coordinator"`) and attach arbitrary sensitive permissions to it (e.g., `process_fee_refund`, `change_grade`, `delete_student_audit_trail`), then assign this custom role to a peer or confederate.

#### Resolved Security Policy: Delegation Ceiling (Rule of Non-Escalation)
In accordance with ANSI/NIST RBAC delegation standards:
1. **Non-Escalation Principle:**
   No actor may delegate or assign any permission that they do not personally hold in the current tenant schema, unless the actor is a tenant `owner` or platform superuser.
2. **Ceiling Verification on Custom Role Creation & Update (`RoleSerializer.validate`):**
   When `permissions` / `permission_ids` are submitted for a custom role:
   ```python
   def validate_permission_ids(self, permissions):
       request = self.context.get("request")
       if not request or not request.user.is_authenticated:
           raise ValidationError("Authentication required.")
       
       user = request.user
       if user.is_superuser:
           return permissions
           
       from roles.cache import OWNER, role_permissions
       granted = role_permissions(request)
       
       # Tenant Owner holds all permissions by definition
       if OWNER in granted or any(ur.role.slug == OWNER for ur in user.user_roles.filter(is_active=True)):
           return permissions
           
       # Compile caller's active permissions in this tenant
       caller_codenames = {code for codes in granted.values() for code in codes}
       requested_codenames = {p.codename for p in permissions}
       
       unauthorized_codenames = requested_codenames - caller_codenames
       if unauthorized_codenames:
           raise ValidationError(
               f"Permission delegation ceiling exceeded. You cannot grant permissions you do not hold: "
               f"{', '.join(sorted(unauthorized_codenames))}"
           )
       return permissions
   ```
3. **Reserved Slugs & Names:**
   Custom roles cannot be created with reserved system slugs (`owner`, `admin`, `teacher`, `student`, `parent`, `staff`).

---

### 3.3 Critical Gap C — Transactional Audit Integrity

#### Vulnerability Analysis
`core.audit.log_action()` currently catches all exceptions and logs a warning, never raising. If database constraints fail or the disk is full, the role assignment succeeds while the audit log write fails silently. This violates non-repudiation requirements for security administration.

#### Resolved Transactional Audit Architecture
1. **Shared Database Connection:**
   `Role`, `UserRole`, and `AuditLog` all reside within the PostgreSQL tenant schema on the `default` database connection.
2. **Strict Transactional Boundary:**
   For all administrative RBAC mutations (`create`, `update`, `destroy` in `UserRoleViewSet` and `RoleViewSet`), the role modification and audit record creation must execute within the same `transaction.atomic()` block.
3. **Atomic Audit Persistence (`log_audit_action_strict`):**
   A dedicated audit helper is introduced for RBAC operations:
   ```python
   def log_rbac_action_strict(request, action, object_id, changes):
       """
       Strict audit logger for RBAC mutations. Must be called inside transaction.atomic().
       Does not swallow database exceptions; fails the enclosing transaction if audit fails.
       """
       from core.models import AuditLog
       from core.audit import _get_client_ip
       
       user = request.user
       AuditLog.objects.create(
           actor_id=user.id if user.is_authenticated else None,
           actor_username=user.username if user.is_authenticated else None,
           action=action,
           model_name="UserRole",
           object_id=str(object_id),
           changes=changes,
           ip_address=_get_client_ip(request),
           user_agent=(request.META.get("HTTP_USER_AGENT", "") or "")[:512],
       )
   ```
4. **Security Rejection Logging:**
   If a mutation is rejected due to security policy violations (e.g., self-promotion attempt, delegation ceiling breach), a security violation audit event is logged via standard `log_action` outside of any rolled-back transaction so that the audit trail preserves evidence of unauthorized attempts.

---

### 3.4 Critical Gap D — Redis Failure & Recovery Analysis

#### Detailed Failure Scenario Breakdown
Consider a dual-role user (e.g., Dr. Jane Smith, holding both `staff` / `teacher` and `parent` roles in School A):
1. **Initial State:** Dr. Smith accesses the portal. Schema `school_a` cache version is `1`. Permissions cached in Redis:
   `perm:school_a:1:<uuid>` -> `[("teacher", ["grade_exams", "view_staff"]), ("parent", ["view_own_children"])]`.
2. **Deactivation Event:** Principal revokes Dr. Smith's teaching appointment. `StaffMember.terminate()` runs:
   - `UserRole.objects.filter(user=user, role__slug="teacher").update(is_active=False)`.
   - `transaction.on_commit(lambda: forget_school_permissions("school_a"))`.
3. **Redis Outage:** During `forget_school_permissions()`, Redis connection times out. `cache.incr("permver:school_a")` fails and logs a warning.
4. **Interim Phase (Redis Down):** Dr. Smith makes a request. `cache.get("permver:school_a")` fails with `ConnectionError`. Catch block calls `_from_database(user)`. Database query filters `is_active=True`, returning ONLY `parent` permissions. Teaching endpoint returns HTTP 403. **Safe while Redis is down.**
5. **Recovery Phase (Redis Back Online with Stale Keys):**
   - Redis recovers without memory flush.
   - `permver:school_a` is still `1` in Redis!
   - `perm:school_a:1:<uuid>` is still cached in Redis with remaining TTL!
   - Dr. Smith requests `/api/academics/grade-exams/`.
   - `role_permissions()` reads version `1` from Redis, reads cached permissions from Redis, and sees `teacher` permissions!
   - **Vulnerability:** Revoked staff permissions have resurfaced for up to 300 seconds!

#### Architectural Solution: Live Active-Role Filter on Cached Roles Memoized per Request
We solve this by ensuring live active role slugs are verified directly in `roles/cache.py:role_permissions()`:
1. `role_permissions()` executes a single indexed query for active role slugs in the tenant schema (`UserRole.objects.filter(user=user, is_active=True)`).
2. The lookup is memoized on the Django request object, executing at most once per HTTP request lifecycle.
3. In `roles/cache.py:role_permissions(request)`:
   When reading cached roles from Redis, it intersects the cached role dictionary with the active slugs.
4. Even if Redis recovers with stale keys, any role marked `is_active=False` in the database is stripped immediately. Stale permissions can never resurface.

---

## 5. Authoritative Reconciled Acceptance Test Matrix (30 Scenarios)

The preliminary documents contained conflicting scenario counts. With the addition of the new gap scenarios, follow-up verifications, and concurrent last-owner race prevention (`TEST-B2-ROL-20`), the complete, reconciled test matrix contains exactly **30 acceptance scenarios**:

### 5.1 DB-001: Active-Role Enforcement across Modules (8 Scenarios)
- **`TEST-B2-DB-01`**: `MeView.get` returns only active roles in `roles` and `active_role`.
- **`TEST-B2-DB-02`**: `CalendarEventViewSet` excludes inactive managers from unpublished draft events.
- **`TEST-B2-DB-03`**: `attendance.services.is_owner` returns `False` for deactivated owner role.
- **`TEST-B2-DB-04`**: `timetable.services.is_owner` returns `False` for deactivated owner role.
- **`TEST-B2-DB-05`**: `question_bank.views._can_manage` denies deactivated question bank coordinator.
- **`TEST-B2-DB-06`**: `billing.tasks.billing_security_guard` excludes deactivated billing managers.
- **`TEST-B2-DB-07`**: `ActiveUserRoleManager` returns only records where `is_active=True`.
- **`TEST-B2-DB-08`**: Dual-role user preserves active role while deactivated role is excluded.

### 5.2 ROL-001: System Role Protection & Delegation Ceilings (5 Scenarios)
- **`TEST-B2-ROL-01`**: PUT/PATCH on system role `permissions` rejected with HTTP 400.
- **`TEST-B2-ROL-02`**: PUT/PATCH on system role `name` / `description` rejected with HTTP 400.
- **`TEST-B2-ROL-03`**: DELETE on system role rejected with HTTP 400 (`"System roles cannot be deleted."`).
- **`TEST-B2-ROL-04`**: Custom role permissions and metadata remain fully mutable by authorized admin.
- **`TEST-B2-ROL-15`**: Custom role permission delegation ceiling rejects granting unheld permissions.

### 5.3 ROL-002: Administrative UserRole Management & Hardening (15 Scenarios)
- **`TEST-B2-ROL-05`**: List and retrieve user roles scoped strictly to current tenant.
- **`TEST-B2-ROL-06`**: Assign custom role to tenant user succeeds with strict audit record.
- **`TEST-B2-ROL-07`**: Non-owner administrator assigning `owner` role rejected with HTTP 403.
- **`TEST-B2-ROL-08`**: Administrator self-deactivation rejected with HTTP 400.
- **`TEST-B2-ROL-09`**: Role revocation sets `is_active=False` and triggers post-commit cache invalidation.
- **`TEST-B2-ROL-10`**: Non-owner administrator deactivating an owner's role rejected with HTTP 403.
- **`TEST-B2-ROL-11`**: Unauthenticated or unauthorized caller rejected with HTTP 401/403.
- **`TEST-B2-ROL-12`**: Redis recovery with stale cache does not resurface deactivated role permissions.
- **`TEST-B2-ROL-13`**: UserRole self-promotion through PATCH/PUT `role_id` rejected with HTTP 400.
- **`TEST-B2-ROL-14`**: Owner assignment through PATCH/PUT rejected for non-owner administrators.
- **`TEST-B2-ROL-16`**: Transactional audit failure rolls back UserRole mutation atomically.
- **`TEST-B2-ROL-17`**: Platform superuser assigning role to user without tenant Profile rejected.
- **`TEST-B2-ROL-18`**: Role assignment to globally inactive `accounts.User` rejected with HTTP 400.
- **`TEST-B2-ROL-19`**: Duplicate role assignment reactivates inactive record under concurrency.
- **`TEST-B2-ROL-20`**: Concurrent last-owner deactivation race condition prevention via `Role(owner)` row lock.

### 5.4 Cross-Batch Regressions & Verification (2 Scenarios)
- **`TEST-B1-STF-08-FUP`**: Formal Batch 1 follow-up verifying cache invalidation under network failure.
- **`TEST-B2-REG-01`**: Full regression suite (Batch 1 + Batch 2 + Core Authentication) passes 100%.

---

## 6. Revised Implementation Sequence

The implementation sequence is structured into six discrete, reviewable change sets:

1. **Change Set 1 (`backend/roles/models.py`):**
   Add `ActiveUserRoleManager` to `UserRole` as secondary manager (`UserRole.active`). Keep `objects` default.
2. **Change Set 2 (`backend/roles/cache.py`):**
   Update `role_permissions()` to filter cached role dictionaries against live active role slugs (`active_slugs`), neutralizing Redis recovery stale cache bugs.
3. **Change Set 3 (`backend/roles/views.py` & `backend/roles/serializers.py`):**
   Implement system role immutability in `RoleViewSet` (`ROL-001`) and delegation ceiling validation in `RoleSerializer`.
4. **Change Set 4 (`backend/roles/` UserRole Admin API):**
   Implement `UserRoleAdminSerializer`, `UserRoleViewSet`, `urls.py` with immutable `user_id`/`role_id`, anti-self-deactivation, last-owner concurrency row locking on `Role(owner)`, and strict audit persistence (`ROL-002`).
5. **Change Set 5 (Repository-Wide Active-Role Query Fixes):**
   Fix `is_active=True` query filters in `accounts/views.py`, `academics/views.py`, `attendance/services.py`, `timetable/services.py`, `question_bank/views.py`, and `billing/tasks.py` (`DB-001`).
6. **Change Set 6 (Acceptance & Regression Testing):**
   Implement `backend/roles/tests_batch2_suite.py` containing all 30 acceptance scenarios. Run full regression suite.

---

## 7. Final Readiness Recommendation

**Status:** **READY WITH CONDITIONS**

### Conditions for Implementation Authorization:
1. **Approval of Delegation Ceiling Policy:** Confirm that custom role permission creation must strictly enforce the subset rule against the caller's active permissions.
2. **Acceptance of 30-Scenario Test Matrix:** Formal architectural sign-off on the expanded 30-test verification contract.
3. **Preservation of Read-Only Constraint:** Zero application code has been modified in Phase 4.2.1. Batch 2 implementation must await explicit user authorization.
