# Phase 4.2 — Batch 2: Centralized RBAC Core & System Role Protection
## Implementation & Technical Execution Plan

**Repository:** `d:/MAIN-GIT-CLONE-REPOS/ERP`  
**System:** EduSekai / School Sansar  
**Framework:** Django REST Framework, PostgreSQL schema-based multi-tenancy (`django-tenants`), Redis  
**Role:** Principal Software Architect, Django Security Engineer, Technical Project Manager  
**Execution Mode:** STRICT READ-ONLY PLANNING AND DESIGN VALIDATION  
**Audit Baseline:** Phase 3.4.2 Qualified Audit Baseline (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)  
**Status:** **PLANNING COMPLETE & GAP RESOLVED — READY WITH CONDITIONS**  
**Date:** 2026-11-15  

---

## 1. Executive Summary & Batch 2 Overview

Batch 2 remediates the centralized RBAC authorization engine, locks foundational system roles against API tampering, and establishes an auditable administrative interface for tenant user role management.

### Findings in Scope
1. **`DB-001`** [P1]: Inactive UserRole Retains Permissions via Role Cache & Direct ORM Queries
2. **`ROL-001`** [P1]: System Roles Permit Permission Mutation via API
3. **`ROL-002`** [P2]: Missing Direct Administrative UserRole Management and Audit API

### Prerequisites
- **Batch 1 Completed & Verified:** All four foundational credential and isolation findings (`STF-001`, `MT-005`, `ACC-001`, `ACC-002`) are implemented, tested (100% pass rate), and formally signed off.
- **Working Tree Baseline:** Clean working tree on `main` at commit `8190e8679fbfa4886766e01f1f21146977bb1100` with Batch 1 working files preserved.

---

## 2. Dependency Graph & Sequencing

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│                      BATCH 1 BASELINE (CLOSED & VERIFIED)                         │
│  - STF-001: Tenant-scoped deactivation & JWTCookieAuthentication membership gate  │
│  - MT-005: Decoupled student deletion                                            │
│  - ACC-001: Atomic password change token revocation                               │
│  - ACC-002: ModelBackend timing defense & active tenant check                     │
└────────────────────────────────────────┬──────────────────────────────────────────┘
                                         │
                                         ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│              UNIT 2.1 — DB-001: Centralized Active-Role Filtering                 │
│  - UserRole.active manager & explicit query filters across 7 apps                 │
│  - Post-commit signal wrapping in roles/cache.py (eliminates cache race)          │
│  - Gap D: role_permissions() active-role slug filtering (Redis recovery immunity) │
└────────────────────────────────────────┬──────────────────────────────────────────┘
                                         │
                                         ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│       UNIT 2.2 — ROL-001: System Role API Mutation Lock & Delegation Ceiling      │
│  - RoleViewSet.perform_update raises PermissionDenied if is_system_role           │
│  - RoleSerializer.validate enforces immutability defense-in-depth                 │
│  - Gap B: RoleSerializer.validate_permissions delegation ceiling enforcement     │
└────────────────────────────────────────┬──────────────────────────────────────────┘
                                         │
                                         ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│        UNIT 2.3 — ROL-002: Administrative UserRole API & Atomic Audit             │
│  - UserRoleAdminSerializer: immutable user_id/role_id, Gap E Profile validation   │
│  - UserRoleViewSet: permissions (view_role/change_role), anti-self-promotion,    │
│    anti-self-deactivation, anti-owner-modification, duplicate reactivation        │
│  - Gap C: Strict atomic audit logging (_log_rbac_strict inside atomic block)      │
│  - Register /api/roles/user-roles/ in roles/urls.py                               │
└────────────────────────────────────────┬──────────────────────────────────────────┘
                                         │
                                         ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│              UNIT 2.4 — TEST-B2: Acceptance Suite & Full Regression               │
│  - Full automated acceptance suite (backend/roles/tests_batch2_suite.py)          │
│  - 30 Total Scenarios (8 DB-001 + 5 ROL-001 + 15 ROL-002 + 2 Cross-Batch/Reg)    │
│  - Full regression execution across roles, accounts, staff, students, etc.       │
└───────────────────────────────────────────────────────────────────────────────────┘
```

### Dependency Analysis
- **Technical Blockers:**
  - `ROL-002` depends on `DB-001`: Direct UserRole management requires that active/inactive role transitions are consistently respected across the application.
  - `ROL-002` depends on `ROL-001`: UserRole assignment logic must reference protected, immutable system role definitions.
- **Recommended Implementation Order:** Strict linear execution: Unit 2.1 -> Unit 2.2 -> Unit 2.3 -> Unit 2.4.
- **Parallelizability:** Units 2.1 and 2.2 touch different files (`roles/cache.py` + query locations vs. `roles/views.py` role update) and can be authored independently, but must merge before Unit 2.3.

---

## 3. Detailed Implementation Units

### Unit 2.1 — DB-001: Centralized Active-Role Filtering & Redis Resilience

#### 1. Scope of Changes
- [`backend/roles/models.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/models.py): Add `ActiveUserRoleManager` to `UserRole` as secondary manager (`active = ActiveUserRoleManager()`). Default `objects` remains untouched.
- [`backend/roles/cache.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/cache.py):
  - Update `_connect_signals()` to dispatch `forget_school_permissions` via `transaction.on_commit()`.
  - In `role_permissions()`, filter cached role permissions against `request._active_role_slugs` (memoized from `is_tenant_member` or queried directly). Eliminates stale permission resurrection upon Redis recovery.
- [`backend/accounts/views.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py): In `MeView.get` (line 161), filter `is_active=True`.
- [`backend/academics/views.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/academics/views.py): In `CalendarEventViewSet.get_queryset` (line 329), filter `is_active=True`.
- [`backend/attendance/services.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/attendance/services.py): In `is_owner` (line 92), filter `is_active=True`.
- [`backend/timetable/services.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/timetable/services.py): In `is_owner` (line 53), filter `is_active=True`.
- [`backend/question_bank/services.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/services.py): In `is_owner` (line 44), filter `is_active=True`.
- [`backend/question_bank/paper_services.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/paper_services.py): In `holders_of` (line 424), filter `is_active=True`.
- [`backend/billing/tasks.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/billing/tasks.py): In task billing notifications (line 75), filter `is_active=True`.

#### 2. Acceptance Verification
- `TEST-B2-DB-01` through `TEST-B2-DB-08`.

---

### Unit 2.2 — ROL-001: System Role Immutability & Custom Role Delegation Ceiling

#### 1. Scope of Changes
- [`backend/roles/views.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/views.py): In `RoleViewSet.perform_update`, check `if role.is_system_role: raise PermissionDenied("System roles cannot be modified via API.")`.
- [`backend/roles/serializers.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/serializers.py):
  - In `RoleSerializer.validate`, reject updates targeting `instance.is_system_role`.
  - In `RoleSerializer.validate_permissions`, enforce the **Permission Delegation Ceiling**: verify that requested permissions are a subset of the caller's active permissions (`role_permissions(request)`), unless the caller is a tenant `owner` or platform superuser.

#### 2. Acceptance Verification
- `TEST-B2-ROL-01` through `TEST-B2-ROL-04` and `TEST-B2-ROL-15`.

---

### Unit 2.3 — ROL-002: Administrative UserRole Management & Atomic Audit API

#### 1. Scope of Changes
- [`backend/roles/serializers.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/serializers.py): Add `UserRoleAdminSerializer`:
  - `user_id` and `role_id` write-once on creation; strictly immutable on update (`validate()` rejects `role_id`/`user_id` in update payloads).
  - Creation validation verifies target user exists in `accounts.User` (`is_active=True`) and has an active `Profile` within the current tenant schema (`Profile.objects.filter(user_id=...).exists()`).
- [`backend/roles/views.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/views.py): Add `UserRoleViewSet`:
  - Permissions: `view_role` for `list`/`retrieve`; `change_role` for `create`/`update`/`partial_update`/`destroy`.
  - `perform_create`: Enforce anti-self-promotion (`caller.id != target.id`) and anti-privilege-escalation (`caller must hold owner role to assign owner`). Handle duplicate assignments (reactivate inactive record atomically; reject active duplicate with 400).
  - `perform_update`: Enforce anti-self-deactivation (cannot deactivate own active role) and anti-owner-deactivation (non-owners cannot deactivate owners). Prevent concurrent last-owner deactivation race via row-level mutex locking on `Role.objects.select_for_update().get(slug="owner")`.
  - `perform_destroy`: Deactivates record logically (`is_active=False`) within an atomic block; prevents self-revocation.
  - Atomic audit logging: Execute `_log_rbac_strict` within the same `transaction.atomic()` block.
- [`backend/roles/urls.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/urls.py): Register `router.register(r"user-roles", UserRoleViewSet, basename="user-roles")`.

#### 2. Acceptance Verification
- `TEST-B2-ROL-05` through `TEST-B2-ROL-14`, and `TEST-B2-ROL-16` through `TEST-B2-ROL-20`.

---

### Unit 2.4 — TEST-B2: Automated Acceptance Test Suite & Regression Protocols

#### 1. Scope of Changes
- [`backend/roles/tests_batch2_suite.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/tests_batch2_suite.py): Author full end-to-end acceptance suite containing all **30 Batch 2 test cases** across isolated tenant schemas.

#### 2. Regression Protocol Execution
- Execute Django test runner on:
  - `backend/manage.py test roles.tests_batch2_suite --keepdb`
  - `backend/manage.py test accounts.tests_batch1_suite --keepdb`
  - `backend/manage.py test accounts.tests_tenant_access --keepdb`
  - `backend/manage.py test roles.tests --keepdb`
  - `backend/manage.py test staff.tests --keepdb`

---

## 4. Frontend Coordination & User Experience

| Component / File | Current State | Batch 2 Coordination Plan |
| :--- | :--- | :--- |
| [`tenant_frontend/src/app/dashboard/institution/roles/page.tsx`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/app/dashboard/institution/roles/page.tsx) | Edit dropdown item shown for system roles. | Frontend will receive HTTP 403 if an administrator attempts to edit a system role. In frontend alignment, disable or hide "Edit" on rows where `role.is_system_role === true`. |
| [`tenant_frontend/src/hooks/useRoles.ts`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/tenant_frontend/src/hooks/useRoles.ts) | Queries `/roles/` and `/roles/permissions/`. | Add new hook `useUserRoles()` querying `/api/roles/user-roles/` for the administrative user role table. |
| User Profile & Navigation (`useAuth.ts`) | Reads `data.roles` from `/api/auth/me/`. | Because `MeView` will filter `is_active=True`, deactivated roles will vanish from navigation cleanly without frontend code changes. |

---

## 5. Rollback Strategies by Unit

| Unit | Rollback Strategy | Risk Level |
| :--- | :--- | :--- |
| **Unit 2.1 (DB-001)** | Revert queries across the 7 service/view files. Restore `roles/models.py` manager. Revert `roles/cache.py` signal handler. No database rollback required. | Very Low |
| **Unit 2.2 (ROL-001)** | Remove `is_system_role` check and delegation ceiling from `RoleViewSet` and `RoleSerializer`. | Very Low |
| **Unit 2.3 (ROL-002)** | Unregister `user-roles` from `backend/roles/urls.py` and remove `UserRoleViewSet` from `views.py`. Any `UserRole` rows created in the database remain valid. | Very Low |
| **Unit 2.4 (TEST-B2)** | Delete `backend/roles/tests_batch2_suite.py`. | Zero |

---

## 6. Migration and Database Safety Assessment

- **Database Migrations:** **NONE**.
- **Model Fields:** `is_active` already exists on `UserRole`; `is_system_role` already exists on `Role`. Both have database columns present in all existing tenant schemas.
- **Indexes:** The composite index `userrole_user_role_active_idx` on `(user, role, is_active)` is already present in PostgreSQL.
- **Data Risk:** Zero. No schema alteration, column deletion, or table recreation occurs.
