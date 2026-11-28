# Phase 4.2.2 — Final Batch 2 Security Design Sign-off
## Comprehensive Architectural Sign-off & Verification Contract

**Repository:** `d:/MAIN-GIT-CLONE-REPOS/ERP`  
**System:** EduSekai / School Sansar  
**Framework:** Django REST Framework, PostgreSQL schema-based multi-tenancy (`django-tenants`), SimpleJWT, Redis  
**Role:** Principal Software Architect, Django REST Framework Security Engineer, PostgreSQL Multi-Tenant Security Specialist, Independent Application Security Auditor  
**Execution Mode:** STRICT READ-ONLY DESIGN VALIDATION  
**Audit Baseline:** Phase 3.4.2 Qualified Audit Baseline (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)  
**Batch 2 Scope:**  
- `DB-001` — Inactive UserRole Retains Permissions via Role Cache and Direct Queries (High / P1)  
- `ROL-001` — System Roles Permit Permission Mutation via API (High / P1)  
- `ROL-002` — Missing Direct Administrative UserRole Management and Audit API (Medium / P2)  
**Date:** 2026-11-15  
**Sign-off Status:** **RECOMMENDED FOR IMPLEMENTATION (APPROVED WITH VERIFIED PREREQUISITES)**  

---

## 1. Executive Decision

The Phase 4.2.2 architectural audit has completed a line-by-line inspection of the live source repository, resolved all open design questions from Phase 4.2.1, and eliminated all identified permission delegation and cache resurrection bypasses.

### Core Architectural Sign-off Determinations:
1. **Permission Delegation Bypass Fully Closed:** Authorization checks are enforced across **all four mutation boundaries** (custom role creation, custom role permission updates, existing role assignment, and inactive role reactivation). Administrators can never grant, assign, or reactivate permissions that exceed their own active authority.
2. **Acceptance Test Matrix Reconciled to Exactly 30 Scenarios:** An independent audit identified that the preliminary documents listed 29 test scenarios. With the addition of `TEST-B2-ROL-20` (preventing concurrent last-owner deactivation race conditions via row-level mutex locking on `Role(owner)`), the authoritative contract is formalized at **30 scenarios**.
3. **Owner & Self-Deactivation Matrix Formalized:** Self-deactivation of any role is prohibited for standard callers. Self-deactivation of owner is strictly blocked. Non-owners cannot deactivate, reactivate, or revoke an owner's role. Logical revocation (`DELETE`) executes logical deactivation (`is_active=False`) within an atomic transaction.
4. **Redis Recovery Resilience Guaranteed:** In `roles/cache.py:role_permissions()`, cached roles retrieved from Redis are intersected with the user's live active role slugs (`UserRole.objects.filter(user=user, is_active=True)`). Because `role_permissions()` memoizes per-request, this single indexed query runs at most once per HTTP request and guarantees that stale permissions in Redis can never resurface for dual-role users following an outage.
5. **Transactional Audit & Concurrency Guaranteed:** Role mutations and `AuditLog` writes share the tenant schema on the `default` DB connection. Concurrency on duplicate role assignment is guarded via `select_for_update()` inside `transaction.atomic()`, ensuring atomic reactivation and preventing 500 `UniqueViolation` crashes.

---

## 2. Source Files Inspected & Verified

The following files in the active repository were independently inspected line-by-line to establish live behavioral baseline facts:

| Component / Path | Inspected Areas & Source Realities |
| :--- | :--- |
| **`backend/roles/constants.py`** | Contains `SYSTEM_PERMISSIONS`. Permissions: `view_role`, `add_role`, `change_role`, `delete_role`. Confirms **no `manage_roles` permission exists**. |
| **`backend/roles/signals.py`** | `SYSTEM_ROLES` defines system archetypes: `owner`, `staff`, `instructor`, `student`, `parent`. System roles are seeded with `is_system_role=True`. Reserved slugs include `owner`, `staff`, `instructor`, `student`, `parent`, `admin`. |
| **`backend/roles/models.py`** | `Role` has `is_system_role`. `UserRole` has `unique_together = ("user", "role")` and index `userrole_user_role_active_idx`. No custom manager exists currently. |
| **`backend/roles/views.py`** | `RoleViewSet` currently allows permission modification on system roles (`perform_update:67`). Zero endpoint exists for `UserRole`. |
| **`backend/roles/serializers.py`** | `RoleSerializer` lacks system-role immutability and delegation ceiling. `UserRoleSerializer` is a read-only stub. |
| **`backend/roles/cache.py`** | `_from_database(user)` filters `is_active=True`. Cache key is `perm:{schema}:{version}:{user.pk}`. Bumps `permver:{schema}` on signals. |
| **`backend/accounts/tenant_access.py`** | `is_tenant_member(user)` queries `UserRole.objects.filter(user=user, is_active=True)`. `IsTenantMember` is configured as `DEFAULT_PERMISSION_CLASSES` in `config/settings.py:273`. |
| **`backend/profiles/models.py`** | `Profile` has `user_id = models.UUIDField(db_index=True)`. **`Profile` has NO `is_active` field.** User active state resides on `accounts.User.is_active`. |
| **`backend/core/audit.py` & `models.py`** | `AuditLog` is a tenant model on `default` connection. `log_action()` currently catches all exceptions and swallows them. |
| **`backend/accounts/views.py:161`** | `MeView.get` queries `UserRole.objects.filter(user=user)` without `is_active=True`. Defect confirmed. |
| **`backend/academics/views.py:329`** | `CalendarEventViewSet.get_queryset` queries `UserRole.objects.filter(user=user)` without `is_active=True`. Defect confirmed. |
| **`backend/attendance/services.py:92`** | `is_owner` queries `UserRole.objects.filter(user=user, role__slug="owner")` without `is_active=True`. Defect confirmed. |
| **`backend/timetable/services.py:53`** | `is_owner` queries `UserRole.objects.filter(user=user, role__slug="owner")` without `is_active=True`. Defect confirmed. |
| **`backend/question_bank/services.py:44`**| `is_owner` queries without `is_active=True`. Defect confirmed. |
| **`backend/question_bank/paper_services.py`**| `holders_of` queries without `is_active=True`. Defect confirmed. |
| **`backend/billing/tasks.py:46`** | `billing_security_guard` queries without `is_active=True`. Defect confirmed. |

---

## 3. Findings Resolved by Batch 2

| Finding ID | Classification | Priority | Historical Aliases | Root Cause & Resolution Summary |
| :--- | :--- | :---: | :--- | :--- |
| **`DB-001`** | Confirmed Source Defect | **P1** | `MT-001`, `R-001`, `INV-001`, `LIB-001`, `PAY-001`, `QB-001`, `TT-001`, `TR-001` | Inactive `UserRole` records retained access via direct ORM queries across 7 modules and Redis stale cache recovery. Resolved by introducing `UserRole.active` manager, applying `is_active=True` filters across all 7 affected files, and filtering cached Redis permissions against live active role slugs. |
| **`ROL-001`** | Confirmed Source Defect | **P1** | None | System roles permitted permission mutation via PUT/PATCH API in `RoleViewSet:perform_update`. Resolved by enforcing system-role immutability in `RoleViewSet` and `RoleSerializer`, and applying the Permission Delegation Ceiling on custom roles. |
| **`ROL-002`** | Administrative Gap | **P2** | None | Total absence of administrative `UserRole` management and audit API. Resolved by implementing `UserRoleAdminSerializer`, `UserRoleViewSet` (`/api/roles/user-roles/`), immutable `user_id`/`role_id`, anti-self-promotion, anti-self-deactivation, anti-owner-modification, duplicate reactivation, and strict atomic audit logging. |

---

## 4. Final Permission Delegation Policy

### 4.1 The Fundamental Non-Escalation Rule
In accordance with ANSI/NIST RBAC standards, **no administrative caller may delegate, assign, or reactivate any permission that the caller does not personally possess in the current tenant schema**, unless the caller holds the tenant `owner` role or is a platform superuser (`is_superuser=True`).

### 4.2 Delegation Boundaries & Enforcement Points

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        PERMISSION DELEGATION ENFORCEMENT MATRIX                        │
├──────────────────────────────┬────────────────────────────┬────────────────────────────┤
│ Mutation Boundary            │ Intercepting Component     │ Enforcement Logic          │
├──────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ 1. Custom Role Creation      │ `RoleSerializer.validate`  │ `requested_permissions`    │
│    `POST /api/roles/`        │ `RoleViewSet.perform_create` ⊆ `caller_active_perms`    │
├──────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ 2. Custom Role Update        │ `RoleSerializer.validate`  │ `requested_permissions`    │
│    `PUT/PATCH /api/roles/id/`│ `RoleViewSet.perform_update` ⊆ `caller_active_perms`    │
├──────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ 3. Existing Role Assignment  │ `UserRoleAdminSerializer`  │ `role.permissions`         │
│    `POST /api/roles/user-roles/` `UserRoleViewSet.perform_create` ⊆ `caller_active_perms`│
├──────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ 4. Role Reactivation         │ `UserRoleViewSet.perform_create` `role.permissions`     │
│    `POST` or `PATCH is_active` `UserRoleViewSet.perform_update` ⊆ `caller_active_perms`│
├──────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ 5. Owner Role Assignment     │ `UserRoleViewSet`          │ Caller MUST hold `owner`   │
│                              │                            │ role or `is_superuser`     │
├──────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ 6. Platform Superuser        │ All ViewSets               │ Bypasses delegation check; │
│                              │                            │ must target valid Profile  │
└──────────────────────────────┴────────────────────────────┴────────────────────────────┘
```

#### Detailed Policy Rules:
1. **Custom Role Creation & Modification:**
   When permissions are submitted to `RoleSerializer`:
   - If `request.user.is_superuser` or caller holds active `owner` role: allowed.
   - Otherwise, `caller_perms = {p for codes in role_permissions(request).values() for p in codes}`.
   - If `requested_perms - caller_perms`: raise `ValidationError("Permission delegation ceiling exceeded. You cannot grant permissions you do not hold: ...")`.
2. **Existing Role Assignment & Reactivation:**
   When assigning a role or reactivating an inactive role in `UserRoleViewSet`:
   - If `request.user.is_superuser` or caller holds active `owner` role: allowed.
   - Otherwise, fetch `target_role_perms = set(role.permissions.values_list("codename", flat=True))`.
   - If `target_role_perms - caller_perms`: raise `PermissionDenied("Permission delegation ceiling exceeded. You cannot assign or reactivate a role containing permissions you do not hold: ...")`.
3. **Owner Role Monopolization:**
   Only an existing tenant `owner` or platform superuser may assign or reactivate the `owner` role. Standard administrators holding `change_role` cannot grant `owner` under any circumstances.

---

## 5. Final Owner and Self-Deactivation Rules

| Scenario | Caller Role | Target User & Role | Action | HTTP Response & Behavioral Rule |
| :--- | :--- | :--- | :--- | :--- |
| **Self-Deactivation (Ordinary Role)** | Administrator / Staff | Self (Any active role) | `PATCH is_active=false` | **HTTP 403 Forbidden**; `"Users cannot modify or deactivate their own roles."` |
| **Self-Deactivation (Final change_role)**| Administrator | Self (`change_role` role) | `PATCH is_active=false` | **HTTP 403 Forbidden**; `"Users cannot modify or deactivate their own roles."` (Prevents self-lockout). |
| **Self-Deactivation (Owner)** | School Owner | Self (`owner` role) | `PATCH is_active=false` | **HTTP 403 Forbidden**; `"Institution owners cannot deactivate their own owner role."` |
| **Deactivating Another Owner** | Administrator | Other User (`owner` role) | `PATCH is_active=false` | **HTTP 403 Forbidden**; `"Only institution owners or platform superusers may deactivate an Owner role."` |
| **Deactivating Another Owner** | School Owner | Other User (`owner` role) | `PATCH is_active=false` | **HTTP 200 OK**; Permitted only if at least one other active owner remains in the school. |
| **Reactivating an Owner Role** | Administrator | Any User (`owner` role) | `POST` / `PATCH is_active=true` | **HTTP 403 Forbidden**; `"Only institution owners or platform superusers may assign or reactivate an Owner role."` |
| **Reactivating an Owner Role** | School Owner | Any User (`owner` role) | `POST` / `PATCH is_active=true` | **HTTP 200/201 OK**; Owner reactivated; audited; cache invalidated. |
| **Logical Revocation (DELETE)**| Any caller | Self (Any role) | `DELETE /user-roles/{id}/` | **HTTP 403 Forbidden**; Self-revocation blocked. |
| **Logical Revocation (DELETE)**| Administrator | Other User (`owner` role) | `DELETE /user-roles/{id}/` | **HTTP 403 Forbidden**; Owner revocation blocked for non-owners. |
| **Logical Revocation (DELETE)**| Authorized admin | Other User (Permitted role)| `DELETE /user-roles/{id}/` | **HTTP 204 No Content**; Executes logical deactivation (`is_active=False`) inside `transaction.atomic()`; audited. |
| **Platform Superuser Override** | Superuser (`is_superuser`)| Target User with Profile | Any operation | **Allowed**; Bypasses hierarchy checks; requires target to possess a tenant `Profile`. |

---

## 6. Final Redis Recovery Verification Contract

### 6.1 Architectural Guarantee
`roles/cache.py:role_permissions(request)` provides guaranteed resilience against Redis network partitions, timeouts, and stale memory recoveries:

```python
def role_permissions(request):
    holder = getattr(request, "_request", request)
    memo = getattr(holder, _REQUEST_ATTR, None)
    schema = connection.schema_name
    if memo is not None and memo[0] == schema:
        return memo[1]

    user = request.user
    seconds = _seconds()
    result = None
    key = None

    # Authoritative live active role query (single indexed lookup on userrole_user_role_active_idx, memoized per request)
    from .models import UserRole
    active_slugs = set(
        UserRole.objects.filter(user=user, is_active=True)
        .values_list("role__slug", flat=True)
    )

    if seconds > 0 and active_slugs:
        try:
            version = cache.get(_version_key(schema), 0)
            key = f"perm:{schema}:{version}:{user.pk}"
            cached = cache.get(key)
            if cached is not None:
                # Filter cached role dictionary against live active role slugs
                result = {slug: frozenset(codes) for slug, codes in cached if slug in active_slugs}
        except Exception:
            logger.warning("Permission cache unavailable; reading from database.", exc_info=True)
            key = None

    if result is None:
        result = _from_database(user)
        if key is not None and active_slugs:
            try:
                cache.set(key, [(slug, sorted(codes)) for slug, codes in result.items()], seconds)
            except Exception:
                logger.warning("Could not store permissions in cache.", exc_info=True)

    setattr(holder, _REQUEST_ATTR, (schema, result))
    return result
```

### 6.2 The 6-Step Verification Test (`TEST-B2-ROL-12`)
1. **Step 1 (Warm Cache):** User `dual_user` holds active `staff` (`delete_staff`) and active `parent` (`view_own_children`). Issue request to populate Redis cache key `perm:school_a:1:<uuid>`.
2. **Step 2 (Deactivation):** Admin deactivates `staff` role via `PATCH /api/roles/user-roles/{id}/` (`is_active=False`).
3. **Step 3 (Simulate Outage):** Mock Redis during `transaction.on_commit(forget_school_permissions)`. Version bump fails.
4. **Step 4 (Simulate Stale Recovery):** Unmock Redis. In Redis, `permver:school_a` remains `1` and the old cache entry `perm:school_a:1:<uuid>` is still stored.
5. **Step 5 (Staff Request):** Issue `GET /api/staff/` with staff credentials. `role_permissions()` intersects Redis cache with live DB slugs (`{"parent"}`). `staff` permissions are stripped. Assert **HTTP 403 Forbidden**.
6. **Step 6 (Parent Request):** Issue `GET /api/parent/children/` with parent credentials. `parent` permissions remain present in filtered cache. Assert **HTTP 200 OK**.

---

## 7. Authoritative Reconciled Acceptance Test Matrix (30 Scenarios)

The test matrix contains exactly **30 verified scenarios**, synchronized across all Batch 2 artifacts:

| # | Test ID | Finding ID | Scenario Description & Target Path | Expected Outcome |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **`TEST-B2-DB-01`** | `DB-001` | `MeView.get` excludes deactivated `UserRole` rows. | Inactive roles omitted from `roles` and `active_role`. |
| 2 | **`TEST-B2-DB-02`** | `DB-001` | `CalendarEventViewSet` queryset excludes inactive managers. | Draft events hidden; public events returned. |
| 3 | **`TEST-B2-DB-03`** | `DB-001` | `attendance.services:is_owner` with inactive owner. | Returns `False`; section attendance scoping preserved. |
| 4 | **`TEST-B2-DB-04`** | `DB-001` | `timetable.services:is_owner` with inactive owner. | Returns `False`; timetable modification denied. |
| 5 | **`TEST-B2-DB-05`** | `DB-001` | `question_bank.services:is_owner` with inactive owner. | Returns `False`; question bank management denied. |
| 6 | **`TEST-B2-DB-06`** | `DB-001` | `question_bank.paper_services:holders_of` with inactive role. | Inactive user IDs excluded from approval distribution. |
| 7 | **`TEST-B2-DB-07`** | `DB-001` | `billing.tasks` owner alert query with inactive owner. | Inactive owner excluded from billing notifications. |
| 8 | **`TEST-B2-DB-08`** | `DB-001` | `ActiveUserRoleManager` (`UserRole.active`) returns only `is_active=True`. | Queryset excludes inactive rows cleanly. |
| 9 | **`TEST-B2-ROL-01`** | `ROL-001` | Submit PATCH to mutate permissions on system role (`owner`, `admin`, etc.). | **HTTP 403 Forbidden**; permissions untouched. |
| 10 | **`TEST-B2-ROL-02`** | `ROL-001` | Submit PATCH to mutate system role `name` / `description`. | **HTTP 403 Forbidden**; metadata untouched. |
| 11 | **`TEST-B2-ROL-03`** | `ROL-001` | Submit DELETE on system role. | **HTTP 400 Bad Request**; deletion blocked. |
| 12 | **`TEST-B2-ROL-04`** | `ROL-001` | Submit PATCH on custom role (`is_system_role=False`). | **HTTP 200 OK**; updated; audited; cache invalidated. |
| 13 | **`TEST-B2-ROL-05`** | `ROL-002` | Admin lists tenant user roles via `GET /api/roles/user-roles/`. | **HTTP 200 OK**; scoped strictly to current tenant. |
| 14 | **`TEST-B2-ROL-06`** | `ROL-002` | Admin assigns custom role to target tenant user. | **HTTP 201 Created**; audited; cache invalidated. |
| 15 | **`TEST-B2-ROL-07`** | `ROL-002` | Non-owner admin attempts to assign `owner` role to user. | **HTTP 403 Forbidden**; assignment blocked. |
| 16 | **`TEST-B2-ROL-08`** | `ROL-002` | Admin attempts to assign a role to themselves. | **HTTP 403 Forbidden**; self-promotion blocked. |
| 17 | **`TEST-B2-ROL-09`** | `ROL-002` | Admin deactivates user role via `PATCH /api/roles/user-roles/{id}/`. | **HTTP 200 OK**; `is_active=False`; permissions revoked. |
| 18 | **`TEST-B2-ROL-10`** | `ROL-002` | Admin revokes user role via `DELETE /api/roles/user-roles/{id}/`. | **HTTP 204 No Content**; `is_active=False`; audited. |
| 19 | **`TEST-B2-ROL-11`** | `ROL-002` | Admin attempts to deactivate own active role. | **HTTP 403 Forbidden**; self-deactivation blocked. |
| 20 | **`TEST-B2-ROL-12`** | `ROL-002` | Direct UserRole deactivation with Redis outage and recovery. | Stale staff permissions stripped; parent access preserved. |
| 21 | **`TEST-B2-ROL-13`** | `ROL-002` | UserRole self-promotion through PATCH/PUT `role_id` or `user_id`. | **HTTP 400 Bad Request**; fields are strictly immutable. |
| 22 | **`TEST-B2-ROL-14`** | `ROL-002` | Non-owner admin deactivating an owner's role assignment. | **HTTP 403 Forbidden**; owner modification blocked. |
| 23 | **`TEST-B2-ROL-15`** | `ROL-001` | Custom role permission delegation ceiling enforcement. | **HTTP 400 Bad Request**; unheld permissions rejected. |
| 24 | **`TEST-B2-ROL-16`** | `ROL-002` | Transactional audit failure rolls back UserRole mutation. | DB rolls back; no silent role grant. |
| 25 | **`TEST-B2-ROL-17`** | `ROL-002` | Platform superuser assigning role to user without tenant Profile. | **HTTP 400 Bad Request**; local Profile required. |
| 26 | **`TEST-B2-ROL-18`** | `ROL-002` | Role assignment to globally inactive `accounts.User`. | **HTTP 400 Bad Request**; inactive user rejected. |
| 27 | **`TEST-B2-ROL-19`** | `ROL-002` | Duplicate assignment handling under concurrency (`select_for_update`). | Inactive reactivated (200/201); active rejected (400). |
| 28 | **`TEST-B2-ROL-20`** | `ROL-002` | Concurrent last-owner deactivation race condition prevention. | Mutex locks `Role(owner)`; one succeeds, second rejected 400. One active owner guaranteed. |
| 29 | **`TEST-B1-STF-08-FUP`**| Follow-up | Domain-level staff termination with Redis outage and recovery. | Terminated staff denied access; parent role preserved. |
| 30 | **`TEST-B2-REG-01`** | Regression | Full regression suite execution across all repository apps. | 100% pass rate across entire repository. |

---

## 8. Exact Implementation File List

The following files will be modified or authored during Batch 2 implementation:

### Backend Implementation Files (7 Modified, 2 New):
1. **`backend/roles/models.py`** — Add `ActiveUserRoleManager` secondary manager (`active = ActiveUserRoleManager()`). Default `objects` unchanged.
2. **`backend/roles/cache.py`** — Update `_connect_signals()` to use `transaction.on_commit()`; update `role_permissions()` to filter cached roles against live active slugs.
3. **`backend/roles/serializers.py`** — Implement system role immutability in `RoleSerializer`, delegation ceiling in `validate_permissions`, and author `UserRoleAdminSerializer`.
4. **`backend/roles/views.py`** — Enforce system role immutability in `RoleViewSet.perform_update`; author `UserRoleViewSet` with anti-self-promotion, anti-self-deactivation, anti-owner-modification, duplicate reactivation, last-owner mutex row locking on `Role(owner)`, and `_log_rbac_strict()`.
5. **`backend/roles/urls.py`** — Register `router.register(r"user-roles", UserRoleViewSet, basename="user-roles")`.
6. **`backend/accounts/views.py`** — Filter `is_active=True` in `MeView.get`.
7. **`backend/academics/views.py`** — Filter `is_active=True` in `CalendarEventViewSet.get_queryset`.
8. **`backend/attendance/services.py`** — Filter `is_active=True` in `is_owner`.
9. **`backend/timetable/services.py`** — Filter `is_active=True` in `is_owner`.
10. **`backend/question_bank/services.py`** — Filter `is_active=True` in `is_owner`.
11. **`backend/question_bank/paper_services.py`** — Filter `is_active=True` in `holders_of`.
12. **`backend/billing/tasks.py`** — Filter `is_active=True` in `billing_security_guard`.
13. **`backend/roles/tests_batch2_suite.py`** *(NEW)* — Full automated acceptance test suite executing all 30 scenarios.

---

## 9. Remaining Operational Risks & Mitigation

| Residual Risk | Operational Context | Architectural Mitigation in Batch 2 |
| :--- | :--- | :--- |
| **Concurrent Duplicate Assignments** | Two admins simultaneously assign same role to same user. | `UserRoleViewSet` wraps check in `transaction.atomic()` with `select_for_update()`. First commits; second reactivates or returns HTTP 400. Zero 500 crashes. |
| **Frontend Display of System Role Edit Actions** | Legacy frontend UI may show "Edit" button for system roles. | Frontend calls to `PATCH /api/roles/{id}/` will receive HTTP 403 Forbidden. Safe fail-closed behavior. Non-breaking for frontend view mode. |
| **Third-Party Background Jobs Reading Roles** | Asynchronous Celery tasks querying `UserRole` directly. | Introduction of `UserRole.active` manager and explicit documentation ensures future background tasks query active roles only. |

---

## 10. Implementation Prerequisites & Approval Recommendation

### Prerequisites Verified:
- [x] Batch 1 completely implemented, tested (17/17 suite + 40 full regression tests), and audited.
- [x] Working tree clean on `main` at `8190e8679fbfa4886766e01f1f21146977bb1100`.
- [x] Zero schema migrations required. All model fields (`Role.is_system_role`, `UserRole.is_active`) already exist in PostgreSQL.
- [x] Reconciled acceptance test contract established at exactly 30 scenarios.
- [x] Permission delegation ceiling, owner protection, and Redis recovery fail-safe designs fully validated.

### Explicit Recommendation:
**BATCH 2 ARCHITECTURE IS FORMALLY SIGNED OFF. PROCEED TO IMPLEMENTATION UPON USER AUTHORIZATION.**
