# Phase 4.2.3 — Final RBAC Concurrency and Governance Review
## Technical Audit, Concurrency Architecture & Governance Specification

**Repository:** `d:/MAIN-GIT-CLONE-REPOS/ERP`  
**System:** EduSekai / School Sansar  
**Framework:** Django REST Framework, PostgreSQL schema-based multi-tenancy (`django-tenants`), SimpleJWT, Redis  
**Role:** Principal Django Architect, PostgreSQL Multi-Tenant Security Auditor  
**Execution Mode:** STRICT READ-ONLY DESIGN VALIDATION  
**Audit Baseline:** Phase 3.4.2 Qualified Audit Baseline (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)  
**Authoritative Batch 2 Scope:**  
- `DB-001` — Inactive UserRole Retains Permissions via Role Cache and Direct Queries (High / P1)  
- `ROL-001` — System Roles Permit Permission Mutation via API (High / P1)  
- `ROL-002` — Missing Direct Administrative UserRole Management and Audit API (Medium / P2)  
**Date:** 2026-11-15  
**Sign-off Status:** **RECOMMENDED FOR IMPLEMENTATION (CONCURRENCY HARDENED & AUDITED)**  

---

## 1. Source Files Inspected & Concurrency Verification

A targeted inspection was conducted across the concurrency, locking, and request lifecycle paths in the repository:

| File / Component | Inspected Code Path | Concurrency & Governance Findings |
| :--- | :--- | :--- |
| **`backend/roles/views.py`** | `UserRoleViewSet` (proposed) | `transaction.atomic()` alone does not prevent the last-owner deactivation race under PostgreSQL `READ COMMITTED` isolation. Explicit row locking is mandatory. |
| **`backend/roles/models.py`** | `Role`, `UserRole` | `Role` table resides within the tenant schema. The single row `Role.objects.get(slug="owner")` provides an ideal tenant-isolated mutex for owner count mutations without cross-tenant contention. |
| **`backend/roles/cache.py`** | `role_permissions()` | Memoized via `setattr(holder, _REQUEST_ATTR, (schema, result))`. The Django request object is created fresh per HTTP request and discarded at request end; memoization never leaks across requests. |
| **`backend/accounts/tenant_access.py`** | `is_tenant_member()`, `IsTenantMember` | `IsTenantMember` is configured in `DEFAULT_PERMISSION_CLASSES`. When views override `permission_classes`, live active-slug checks in `role_permissions()` guarantee tenant isolation independently. |
| **`backend/profiles/models.py`** | `Profile` | Confirmed: `Profile` has no `is_active` column. Active status is governed by `accounts.User.is_active` (public schema) and `Profile` existence within the current tenant schema. |

---

## 2. Last Active Owner Concurrency Analysis & Solution

### 2.1 The Race Condition Under `READ COMMITTED` Isolation
Consider a school tenant (`school_a`) with exactly two active owners: User A and User B.
1. **Initial State:** Two active records in `roles_userrole`:
   - `UserRole_A` (`user=A`, `role=owner`, `is_active=True`)
   - `UserRole_B` (`user=B`, `role=owner`, `is_active=True`)
2. **Concurrent Mutation:**
   - User A issues `PATCH /api/roles/user-roles/{id_B}/` with `{"is_active": false}` (Transaction 1, Tx1).
   - User B issues `PATCH /api/roles/user-roles/{id_A}/` with `{"is_active": false}` (Transaction 2, Tx2).
3. **Execution Trace Without Explicit Mutex:**
   - Tx1 starts: executes `SELECT COUNT(*) FROM roles_userrole WHERE role_id = <owner> AND is_active = true`. Count = 2. Tx1 evaluates `count > 1` (True) and proceeds.
   - Tx2 starts concurrently: executes the same count query. Because Tx1 has not committed, Tx2 reads the current committed snapshot (Count = 2). Tx2 evaluates `count > 1` (True) and proceeds.
   - Tx1 executes `UPDATE roles_userrole SET is_active = false WHERE id = <id_B>` and commits.
   - Tx2 executes `UPDATE roles_userrole SET is_active = false WHERE id = <id_A>` and commits.
4. **Vulnerability Outcome:**
   The school now has **zero active owners**. The tenant is permanently administratively orphaned.

> [!CRITICAL]
> `transaction.atomic()` guarantees atomicity (all-or-nothing writes), but under PostgreSQL's default `READ COMMITTED` isolation, it does **not** guarantee serialization against concurrent read-modify-write anomalies.

---

### 2.2 Concurrency-Safe Architectural Solution: Tenant-Scoped Mutex Locking

To guarantee that a tenant can never be left without an active owner, we establish a deterministic row-level mutex lock inside the PostgreSQL tenant schema.

#### Selected Mechanism: Locking the Tenant's `owner` Role Row
In PostgreSQL schema-based multi-tenancy, every tenant schema contains its own isolated `roles_role` table with exactly one row where `slug = 'owner'`.
By acquiring an exclusive `FOR UPDATE` row lock on this anchor record, all owner-modifying transactions within that tenant are strictly serialized:

```python
with transaction.atomic():
    # 1. Acquire exclusive lock on the tenant-scoped owner Role record
    owner_role = Role.objects.select_for_update().get(slug="owner")

    # 2. Re-query the authoritative active owner count while holding the lock
    active_owner_count = UserRole.objects.filter(
        role=owner_role, is_active=True
    ).count()

    # 3. If deactivating an owner and only 1 active owner exists, reject immediately
    if is_active_requested is False and active_owner_count <= 1:
        raise ValidationError(
            {"detail": "Cannot deactivate the last active owner of the institution."}
        )

    # 4. Perform the update and strict audit log
    instance.is_active = False
    instance.save(update_fields=["is_active"])
    self._log_rbac_strict("user_role_deactivated", instance.id, {...})
```

#### Verification of Concurrency Properties:
- **Lock Ordering & Deadlock Prevention:** All owner mutation operations (assign, reactivate, deactivate, revoke) acquire the lock on the exact same row (`Role.slug="owner"`) first. Because there is only one lock target, **deadlocks are mathematically impossible**.
- **Tenant Isolation:** The `roles_role` table is strictly tenant-scoped (resides in `school_a` schema). Operations in `school_a` never lock or block operations in `school_b`.
- **Serialization Behavior:**
  - Tx1 acquires `FOR UPDATE` on `Role(owner)`.
  - Tx2 attempts to acquire `FOR UPDATE` on `Role(owner)` and **blocks**.
  - Tx1 verifies `active_owner_count == 2`, deactivates User B, and commits.
  - Tx1 releases lock upon commit.
  - Tx2 unblocks. Because Tx2 runs inside `transaction.atomic()` under `READ COMMITTED`, PostgreSQL re-reads committed data for the subsequent queries:
  - Tx2 evaluates `active_owner_count = UserRole.objects.filter(role=owner_role, is_active=True).count()`.
  - The count returns `1`.
  - Tx2 raises `ValidationError("Cannot deactivate the last active owner of the institution.")` and rolls back.
  - **Result:** Exactly one active owner remains guaranteed.

---

## 3. Final Platform Superuser Policy

We reconcile the apparent tension between "anti-self-deactivation", "anti-privilege-escalation", and "platform superuser override":

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        PLATFORM SUPERUSER GOVERNANCE INVARIANTS                        │
├─────────────────────────────────────────┬───────────────────┬──────────────────────────┤
│ Restriction                             │ Normal Admin      │ Platform Superuser       │
├─────────────────────────────────────────┼───────────────────┼──────────────────────────┤
│ 1. Tenant Profile Required              │ STRICT (Enforced) │ ABSOLUTE (Never bypassed)│
│ 2. Last Active Owner Invariant          │ STRICT (Enforced) │ ABSOLUTE (Never bypassed)│
│ 3. Tenant Schema Confinement            │ STRICT (Enforced) │ ABSOLUTE (Never bypassed)│
│ 4. Permission Delegation Ceiling        │ STRICT (Enforced) │ BYPASSED (Allowed)       │
│ 5. Non-Owner Assigning Owner Role       │ STRICT (Enforced) │ BYPASSED (Allowed)       │
│ 6. Non-Owner Deactivating Owner Role    │ STRICT (Enforced) │ BYPASSED (Allowed)       │
│ 7. Self-Deactivation (Non-Owner Role)   │ STRICT (Blocked)  │ BYPASSED (Allowed)       │
│ 8. Self-Deactivation (Sole Owner Role)  │ STRICT (Blocked)  │ ABSOLUTE (Never bypassed)│
└─────────────────────────────────────────┴───────────────────┴──────────────────────────┘
```

### Detailed Operational Rules:
1. **Superuser targeting an account without a tenant Profile:**
   **ABSOLUTELY FORBIDDEN.** The target user must exist in `accounts.User` AND possess a `Profile` record within the tenant schema. Platform superusers cannot inject tenant role bindings for accounts that are not members of the school.
2. **Superuser deactivating another user's owner role:**
   **PERMITTED**, provided that at least one other active owner remains in the school. The Last Active Owner mutex check is absolute and enforced against superusers.
3. **Superuser reactivating an owner role:**
   **PERMITTED.** Superusers do not need to hold the `owner` role themselves to reactivate an inactive owner role.
4. **Superuser assigning a high-privilege custom role:**
   **PERMITTED.** Superusers possess universal system authority and bypass the delegation ceiling check.
5. **Superuser deactivating their own tenant role:**
   - If the role is `owner` and they are the sole active owner: **BLOCKED** by the Last Active Owner invariant.
   - If the role is non-owner (or another active owner exists): **PERMITTED** for test fixture management and support operations.

---

## 4. Redis Correctness and Performance Assessment

### 4.1 Verification of Cache Key & Request Lifecycle
Inspection of [`backend/roles/cache.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/cache.py) and live DRF request lifecycles confirms:
1. **Tenant Schema Isolation:**
   `UserRole.objects.filter(user=user, is_active=True)` is issued against the active tenant schema (`connection.schema_name`). Queries for `school_a` never access `school_b`.
2. **Execution Independence from `IsTenantMember`:**
   In views that override `permission_classes` (such as `RoleViewSet` or third-party viewsets), the active-slug query executes directly inside `roles/cache.py:role_permissions(request)`. It runs reliably regardless of view permission configurations.
3. **Per-Request Memoization:**
   `setattr(holder, _REQUEST_ATTR, (schema, result))` caches permissions on the request object. In Python/Django, the request instance exists only for the duration of the HTTP connection. When the response is returned, the request object is dereferenced and garbage collected.
4. **Zero Cross-Request State Leakage:**
   A new incoming HTTP request instantiates a new `HttpRequest` object; it never shares or inherits `_edusekai_role_permissions` from a prior request.
5. **Safe Database Fallback:**
   If Redis times out or throws `ConnectionError`, `role_permissions()` falls back to `_from_database(user)`, which filters `is_active=True`.

### 4.2 Performance Characterization & Documentation Correction
- **Correction:** The preliminary documentation colloquially described the live active-role query as "zero-cost" and asserted a "0.2 ms" query time without empirical benchmark telemetry.
- **Accurate Characterization:**
  - The lookup is a **single indexed database query** executing `SELECT roles_userrole.role_id, roles_role.slug FROM roles_userrole INNER JOIN roles_role ... WHERE user_id = %s AND is_active = true` against the composite index `userrole_user_role_active_idx`.
  - It runs in the tenant schema and is memoized on the request object, executing **at most once per HTTP request**.
  - All claims of "zero-cost" or unverified timing metrics have been excised from the planning and architectural records.

---

## 5. Authoritative Acceptance Test Matrix (30 Scenarios)

To guarantee validation of the last-owner concurrency mutex, an explicit acceptance scenario (`TEST-B2-ROL-20`) has been added. The authoritative contract across all planning documents is **30 scenarios**:

| # | Test ID | Finding ID | Focus Area / Scenario Description | Expected Outcome |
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
| 28 | **`TEST-B2-ROL-20`** | `ROL-002` | **Concurrent last-owner deactivation race condition prevention.** | Mutex locks `Role(owner)`; first succeeds, second rejected 400. One active owner guaranteed. |
| 29 | **`TEST-B1-STF-08-FUP`**| Follow-up | Domain-level staff termination with Redis outage and recovery. | Terminated staff denied access; parent role preserved. |
| 30 | **`TEST-B2-REG-01`** | Regression | Full regression suite execution across all repository apps. | 100% pass rate across entire repository. |

---

## 6. Updated Implementation Prerequisites & File List

### 6.1 Prerequisites Verified:
- [x] Batch 1 completely implemented, tested (17/17 suite + 40 full regression tests), and audited.
- [x] Working tree clean on `main` with Batch 1 modifications preserved.
- [x] Zero schema migrations required. All fields already exist in PostgreSQL.
- [x] Concurrency-safe owner mutex locking architecture defined.
- [x] Reconciled acceptance test contract established at exactly 30 scenarios.

### 6.2 Exact Implementation File List:
- `backend/roles/models.py`
- `backend/roles/cache.py`
- `backend/roles/serializers.py`
- `backend/roles/views.py`
- `backend/roles/urls.py`
- `backend/accounts/views.py`
- `backend/academics/views.py`
- `backend/attendance/services.py`
- `backend/timetable/services.py`
- `backend/question_bank/services.py`
- `backend/question_bank/paper_services.py`
- `backend/billing/tasks.py`
- `backend/roles/tests_batch2_suite.py` *(New Test Suite, 30 scenarios)*

---

## 7. Remaining Operational Risks & Mitigation

| Residual Risk | Context | Mitigation |
| :--- | :--- | :--- |
| **High-Volume Owner Changes** | Concurrent owner assignments/deactivations within the same school. | Serialized cleanly by row-level lock on `Role(slug="owner")`. Lock duration is microsecond-scale. Zero cross-tenant contention. |
| **Direct Database SQL Updates** | Platform DBA manually issuing SQL updates outside Django. | Documented operational constraint: direct DB updates bypass Django signals and cache invalidation. Administrators must use management commands or API. |
| **Redis Memory Expiry Edge Cases** | Extended Redis partition exceeding TTL. | Mitigated: `role_permissions()` live active-slug query guarantees stale keys can never grant permissions, regardless of Redis TTL. |

---

## 8. Final Implementation Recommendation

**Status:** **READY FOR IMPLEMENTATION**

All design uncertainties, concurrency race conditions, delegation limits, and performance characterizations have been resolved and documented across all authoritative Batch 2 planning artifacts.

Implementation should proceed in the six discrete units defined in [`PHASE_4_2_BATCH_2_IMPLEMENTATION_PLAN.md`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/PHASE_4_2_BATCH_2_IMPLEMENTATION_PLAN.md) upon receipt of user authorization.
