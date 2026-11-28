 

# Phase 4.2 — Batch 2: Centralized RBAC Core & System Role Protection

## Implementation Acceptance Criteria & Test Verification Matrix

**Repository:** `d:/MAIN-GIT-CLONE-REPOS/ERP`
**System:** EduSekai / School Sansar
**Framework:** Django REST Framework, PostgreSQL schema-based multi-tenancy (`django-tenants`), Redis
**Role:** Principal Software Architect, Application Security Lead, QA Engineer
**Execution Mode:** STRICT READ-ONLY PLANNING AND DESIGN VALIDATION
**Audit Baseline:** Phase 3.4.2 Qualified Audit Baseline (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)
**Status:** **CRITERIA DEFINED & GAP RESOLVED — READY WITH CONDITIONS**
**Date:** 2026-11-15

---

## 1. Acceptance Gates & Governance

To ensure regression-free remediation and strict multi-tenant isolation during Batch 2 implementation:

1. **Zero Database Migrations:** No migration files may be generated or applied. All fixes are model managers, query filters, serializer validators, ViewSet logic, and signal handlers.
2. **Fail-Closed Authorization:** Any deactivated role, inactive user, or unauthenticated request must evaluate to denied access (HTTP 401 or HTTP 403).
3. **Multi-Tenant Schema Confinement:** All queries to `Role`, `UserRole`, and `Permission` must execute strictly within the requesting tenant schema. Cross-schema writes to `public.accounts_user` are prohibited.
4. **Automated Evidence Requirement:** All acceptance tests must be implemented in [`backend/roles/tests_batch2_suite.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/tests_batch2_suite.py) and executed against an isolated test database with a 100% pass rate before Batch 2 closure.
5. **Exact Test Contract:** Exactly **30 acceptance scenarios** (8 `DB-001` + 5 `ROL-001` + 15 `ROL-002` + 2 Cross-Batch/Regression) are verified.

---

## 2. Detailed Acceptance Criteria by Finding

### 2.1 DB-001 — Centralized Active-Role Filtering

#### Pre-conditions

- User `user_1` exists in tenant schema `school_a`.
- `user_1` has a `UserRole` record with `is_active=False` (e.g. deactivated `owner`, `teacher`, or custom role).
- `user_1` may hold other active roles in `school_a` or `school_b`.

#### Post-conditions & Expected Behaviors

- **`accounts.views.MeView`:** `GET /api/auth/me/` omits deactivated roles from `data["roles"]`. If all roles are deactivated, `data["active_role"]` is `None`.
- **`academics.views.CalendarEventViewSet`:** If `user_1`'s only management role is deactivated, `get_queryset` treats `user_1` as a non-manager, returning only published events matching public/student audience.
- **`attendance.services.is_owner`:** Returns `False` when the user's `owner` role has `is_active=False`.
- **`timetable.services.is_owner`:** Returns `False` when the user's `owner` role has `is_active=False`.
- **`question_bank.services.is_owner`:** Returns `False` for non-superusers when the user's `owner` role has `is_active=False`.
- **`question_bank.paper_services.holders_of`:** Excludes user IDs whose roles are deactivated (`is_active=False`).
- **`billing.tasks`:** Excludes user IDs whose `owner` roles are deactivated (`is_active=False`).
- **Cache Invalidation Ordering:** `forget_school_permissions()` in signal handlers runs via `transaction.on_commit()`, preventing pre-commit cache version increments.

---

### 2.2 ROL-001 — System Role Protection & Delegation Ceilings

#### Pre-conditions

- System roles (`owner`, `staff`, `instructor`, `student`, `parent`) exist in tenant schema `school_a` with `is_system_role=True`.
- Custom roles (e.g. `exam_coordinator`) exist with `is_system_role=False`.
- Caller is authenticated with administrative permission (`change_role`, `delete_role`).

#### Post-conditions & Expected Behaviors

- **System Role Modification Attempt:** `PUT` or `PATCH` to `/api/roles/{system_role_id}/` returns **HTTP 403 Forbidden** (or HTTP 400 Validation Error). The system role's name, description, and permissions remain completely unchanged.
- **System Role Deletion Attempt:** `DELETE` to `/api/roles/{system_role_id}/` returns **HTTP 400 Bad Request** ("System roles cannot be deleted").
- **Custom Role Modification:** `PATCH` to `/api/roles/{custom_role_id}/` successfully updates name and permissions, logs audit entry `role_updated`, and invalidates the tenant permission cache post-commit.
- **System Role Injection Prevention:** `POST /api/roles/` with `is_system_role: true` creates the role with `is_system_role=False`.
- **Custom Role Delegation Ceiling:** An administrator attempting to create or update a custom role with permissions they do not personally hold is rejected with **HTTP 400 Bad Request** ("Permission delegation ceiling exceeded").

---

### 2.3 ROL-002 — Direct Administrative UserRole Management & Audit API

#### Pre-conditions

- User `admin_user` is authenticated in `school_a` with `change_role` permission.
- User `target_user` has an active `Profile` in `school_a`.
- Roles `teacher` (system) and `lab_assistant` (custom) exist in `school_a`.

#### Post-conditions & Expected Behaviors

- **Endpoint Availability:** `/api/roles/user-roles/` is registered and functional under permissions `view_role` (read) and `change_role` (write).
- **List / Filter:** `GET /api/roles/user-roles/` returns paginated list of user roles for `school_a`, supporting filters `?user_id=`, `?role=`, and `?is_active=`.
- **Assign Role:** `POST /api/roles/user-roles/` with `{"user_id": target_user.id, "role_id": role.id}` creates `UserRole`, invalidates cache post-commit, and logs audit action `user_role_assigned` atomically.
- **Anti-Self-Promotion Guard:** `admin_user` attempting to assign a role to themselves returns **HTTP 403 Forbidden** ("Users cannot assign or elevate roles for themselves").
- **Anti-Privilege-Escalation Guard:** Non-owner administrator attempting to assign the `owner` role returns **HTTP 403 Forbidden** ("Only current institution owners or platform superusers may assign the Owner role").
- **Toggle Role Status:** `PATCH /api/roles/user-roles/{id}/` with `{"is_active": false}` deactivates the role, immediately strips granted permissions, and logs audit action `user_role_updated` atomically.
- **Immutable User and Role:** Attempting to update `user_id` or `role_id` via PUT/PATCH returns **HTTP 400 Bad Request**.
- **Anti-Self-Deactivation Guard:** `admin_user` cannot deactivate their own active role.
- **Anti-Owner-Deactivation Guard:** Non-owner administrator cannot deactivate an owner's role.
- **Revoke Role:** `DELETE /api/roles/user-roles/{id}/` deactivates the `UserRole` row (`is_active=False`), invalidates cache post-commit, and logs audit action `user_role_revoked` atomically.
- **Cross-Tenant Guard:** Attempting to assign a role to a `user_id` that does not possess a `Profile` in the current tenant returns **HTTP 400 Bad Request**.
- **Globally Inactive User Guard:** Attempting to assign a role to an inactive `accounts.User` returns **HTTP 400 Bad Request**.
- **Duplicate Role Handling:** Assigning a role that already exists with `is_active=False` reactivates it atomically; assigning an already active role returns **HTTP 400 Bad Request**.
- **Transactional Audit Rollback:** If audit logging fails during role mutation, the entire database transaction rolls back, preventing silent unaudited changes.
- **Redis Recovery Resilience:** If Redis fails during role deactivation and subsequently recovers, stale cached role permissions do not resurface for dual-role users.

---

## 3. Authoritative Acceptance Test Matrix (30 Scenarios)

| Test ID                          | Finding ID  | Test Scenario Description                                                       | Target Code Path / Module               | Expected Outcome                                                 |
| :------------------------------- | :---------- | :------------------------------------------------------------------------------ | :-------------------------------------- | :--------------------------------------------------------------- |
| **`TEST-B2-DB-01`**      | `DB-001`  | Verify `MeView.get` excludes deactivated `UserRole` rows.                   | `accounts/views.py:MeView`            | Inactive roles omitted from `roles` and `active_role`.       |
| **`TEST-B2-DB-02`**      | `DB-001`  | Verify `CalendarEventViewSet` queryset excludes inactive managers.            | `academics/views.py`                  | Draft events hidden; public events returned.                     |
| **`TEST-B2-DB-03`**      | `DB-001`  | Verify `attendance.services:is_owner` with inactive owner.                    | `attendance/services.py`              | Returns `False`.                                               |
| **`TEST-B2-DB-04`**      | `DB-001`  | Verify `timetable.services:is_owner` with inactive owner.                     | `timetable/services.py`               | Returns `False`.                                               |
| **`TEST-B2-DB-05`**      | `DB-001`  | Verify `question_bank.services:is_owner` with inactive owner.                 | `question_bank/services.py`           | Returns `False`.                                               |
| **`TEST-B2-DB-06`**      | `DB-001`  | Verify `question_bank.paper_services:holders_of` with inactive role.          | `question_bank/paper_services.py`     | Deactivated user IDs excluded from distribution.                 |
| **`TEST-B2-DB-07`**      | `DB-001`  | Verify `billing.tasks` owner alert query with inactive owner.                 | `billing/tasks.py`                    | Deactivated owner excluded from billing notifications.           |
| **`TEST-B2-DB-08`**      | `DB-001`  | Verify `ActiveUserRoleManager` filters `is_active=True`.                    | `roles/models.py:UserRole.active`     | Queryset contains only active rows.                              |
| **`TEST-B2-ROL-01`**     | `ROL-001` | Submit PATCH to mutate permissions on system role (`owner`, `admin`, etc.). | `roles/views.py:RoleViewSet`          | **HTTP 403 Forbidden**; permissions untouched.             |
| **`TEST-B2-ROL-02`**     | `ROL-001` | Submit PATCH to mutate system role `name` / `description`.                  | `roles/views.py:RoleViewSet`          | **HTTP 403 Forbidden**; metadata untouched.                |
| **`TEST-B2-ROL-03`**     | `ROL-001` | Submit DELETE on system role.                                                   | `roles/views.py:RoleViewSet`          | **HTTP 400 Bad Request**; deletion blocked.                |
| **`TEST-B2-ROL-04`**     | `ROL-001` | Submit PATCH on custom role (`is_system_role=False`).                         | `roles/views.py:RoleViewSet`          | **HTTP 200 OK**; updated; audited; cache invalidated.      |
| **`TEST-B2-ROL-05`**     | `ROL-002` | Admin lists tenant user roles via `GET /api/roles/user-roles/`.               | `roles/views.py:UserRoleViewSet`      | **HTTP 200 OK**; scoped strictly to current tenant.        |
| **`TEST-B2-ROL-06`**     | `ROL-002` | Admin assigns custom role to target tenant user.                                | `roles/views.py:UserRoleViewSet`      | **HTTP 201 Created**; audited; cache invalidated.          |
| **`TEST-B2-ROL-07`**     | `ROL-002` | Non-owner admin attempts to assign `owner` role to user.                      | `roles/views.py:UserRoleViewSet`      | **HTTP 403 Forbidden**; assignment blocked.                |
| **`TEST-B2-ROL-08`**     | `ROL-002` | Admin attempts to assign a role to themselves.                                  | `roles/views.py:UserRoleViewSet`      | **HTTP 403 Forbidden**; self-promotion blocked.            |
| **`TEST-B2-ROL-09`**     | `ROL-002` | Admin deactivates user role via `PATCH /api/roles/user-roles/{id}/`.          | `roles/views.py:UserRoleViewSet`      | **HTTP 200 OK**; `is_active=False`; permissions revoked. |
| **`TEST-B2-ROL-10`**     | `ROL-002` | Admin revokes user role via `DELETE /api/roles/user-roles/{id}/`.             | `roles/views.py:UserRoleViewSet`      | **HTTP 204 No Content**; `is_active=False`; audited.     |
| **`TEST-B2-ROL-11`**     | `ROL-002` | Admin attempts to deactivate own active role.                                   | `roles/views.py:UserRoleViewSet`      | **HTTP 403 Forbidden**; self-deactivation blocked.         |
| **`TEST-B2-ROL-12`**     | `ROL-002` | Redis recovery with stale cache for dual-role user.                             | `roles/cache.py:role_permissions`     | Stale permissions filtered; staff denied, parent allowed.        |
| **`TEST-B2-ROL-13`**     | `ROL-002` | UserRole self-promotion through PATCH/PUT `role_id`.                          | `roles/serializers.py`                | **HTTP 400 Bad Request**; `role_id` is immutable.        |
| **`TEST-B2-ROL-14`**     | `ROL-002` | Non-owner admin deactivating an owner's role assignment.                        | `roles/views.py:UserRoleViewSet`      | **HTTP 403 Forbidden**; owner modification blocked.        |
| **`TEST-B2-ROL-15`**     | `ROL-001` | Custom role permission delegation ceiling enforcement.                          | `roles/serializers.py:RoleSerializer` | **HTTP 400 Bad Request**; unheld permissions rejected.     |
| **`TEST-B2-ROL-16`**     | `ROL-002` | Transactional audit failure rolls back UserRole mutation.                       | `roles/views.py:_log_rbac_strict`     | DB transaction rolls back; no silent role grant.                 |
| **`TEST-B2-ROL-17`**     | `ROL-002` | Platform superuser assigning role to user without tenant Profile.               | `roles/serializers.py`                | **HTTP 400 Bad Request**; profile required.                |
| **`TEST-B2-ROL-18`**     | `ROL-002` | Role assignment to globally inactive `accounts.User`.                         | `roles/serializers.py`                | **HTTP 400 Bad Request**; inactive user rejected.          |
| **`TEST-B2-ROL-19`**     | `ROL-002` | Duplicate assignment handling under concurrency (`select_for_update`).          | `roles/views.py:perform_create`       | Inactive reactivated (200/201); active rejected (400).           |
| **`TEST-B2-ROL-20`**     | `ROL-002` | Concurrent last-owner deactivation race condition prevention.                   | `roles/views.py:perform_update`       | Mutex locks `Role(owner)`; one succeeds, second rejected 400.    |
| **`TEST-B1-STF-08-FUP`** | Follow-up   | Formal Batch 1 follow-up verifying cache invalidation under outage.             | `roles/cache.py`                      | Zero stale access granted during/after outage.                   |
| **`TEST-B2-REG-01`**     | Regression  | Full regression suite execution across all affected apps.                       | Test runner                             | 100% pass rate across entire repository.                         |

---

## 4. Definition of Done (DoD) Checklist

- [ ] **Code Changes Completed:**
  - [ ] `backend/roles/models.py`: `ActiveUserRoleManager` implemented as secondary manager `UserRole.active`.
  - [ ] `backend/roles/cache.py`: Signal handlers wrapped in `transaction.on_commit()`; `role_permissions()` filters cached roles against live active role slugs.
  - [ ] Centralized active filtering applied in `accounts/views.py:MeView`, `academics/views.py:CalendarEventViewSet`, `attendance/services.py:is_owner`, `timetable/services.py:is_owner`, `question_bank/services.py:is_owner`, `question_bank/paper_services.py:holders_of`, and `billing/tasks.py`.
  - [ ] `backend/roles/views.py`: `RoleViewSet.perform_update` and `RoleSerializer.validate` lock system roles against mutation.
  - [ ] `backend/roles/serializers.py`: `RoleSerializer.validate_permissions` enforces permission delegation ceiling.
  - [ ] `backend/roles/serializers.py`: `UserRoleAdminSerializer` implemented with immutable `user_id`/`role_id` and strict Profile/User validation.
  - [ ] `backend/roles/views.py`: `UserRoleViewSet` implemented with `view_role`/`change_role` permissions, anti-self-promotion, anti-self-deactivation, anti-owner-modification, duplicate reactivation, and strict atomic audit logging.
  - [ ] `backend/roles/urls.py`: `/api/roles/user-roles/` route registered.
- [ ] **Database Integrity:**
  - [ ] Zero schema migrations generated or applied.
  - [ ] Schema isolation strictly preserved.
- [ ] **Automated Testing:**
  - [ ] Acceptance suite [`backend/roles/tests_batch2_suite.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/tests_batch2_suite.py) authored containing all 30 test scenarios.
  - [ ] 100% pass rate achieved on test runner.
  - [ ] Full regression test suite passing cleanly.
- [ ] **Audit Governance:**
  - [ ] Post-implementation audit report authored and reviewed.
  - [ ] Git status verified clean prior to Batch 2 sign-off.
