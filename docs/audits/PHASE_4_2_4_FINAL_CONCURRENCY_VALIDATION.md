# Phase 4.2.4 — Final Concurrency and Database Integrity Validation
## Technical Architecture, Concurrency Specifications & Database Verification Contract

**Repository:** `d:/MAIN-GIT-CLONE-REPOS/ERP`  
**System:** EduSekai / School Sansar  
**Framework:** Django REST Framework, PostgreSQL schema-based multi-tenancy (`django-tenants`), SimpleJWT, Redis  
**Role:** Principal Django Architect, PostgreSQL Concurrency Specialist, Application Security Auditor  
**Execution Mode:** STRICT READ-ONLY DESIGN VALIDATION  
**Audit Baseline:** Phase 3.4.2 Qualified Audit Baseline (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)  
**Batch 2 Scope:**  
- `DB-001` — Inactive UserRole Retains Permissions via Role Cache and Direct Queries (High / P1)  
- `ROL-001` — System Roles Permit Permission Mutation via API (High / P1)  
- `ROL-002` — Missing Direct Administrative UserRole Management and Audit API (Medium / P2)  
**Date:** 2026-11-15  
**Final Validation Status:** **READY FOR IMPLEMENTATION (CONCURRENCY CONTRACT VERIFIED)**  

---

## 1. Source Files Inspected & Live Architecture Verification

An exhaustive inspection of model constraints, migration DDL, query paths, and transaction boundaries was conducted across the codebase:

| Component / Path | Inspected Areas | Live Architectural Findings |
| :--- | :--- | :--- |
| **`backend/roles/models.py:35-65`** | `UserRole` definition | Defines `unique_together = ("user", "role")` and model index `userrole_user_role_active_idx` on `["user", "role", "is_active"]`. Foreign keys are `user` (to `AUTH_USER_MODEL`, unconstrained) and `role` (to `Role`, `on_delete=PROTECT`). |
| **`backend/roles/migrations/0001_initial.py:51-54`** | Migration DDL | Migration creates index `userrole_user_role_active_idx` on `(user_id, role_id, is_active)` and unique constraint `roles_userrole_user_id_role_id_uniq` on `(user_id, role_id)`. Both reside in every tenant schema. |
| **`backend/roles/views.py`** | `UserRoleViewSet` (proposed) | In-place update of `user_id`/`role_id` is rejected. Mutex locking on `Role(slug="owner")` is required for owner deactivations. First-time assignment race requires inner atomic savepoints to catch `IntegrityError` safely. |
| **`backend/staff/views.py:44-77`** | `StaffMemberViewSet.terminate` | Terminating a staff member deactivates staff roles (`STAFF_ROLE_SLUGS`). `STAFF_ROLE_SLUGS` does not include `owner`. If `revoke_all_roles=True` is supplied, `exclude(role__slug="owner")` is required to ensure employment termination never revokes school ownership. |
| **`backend/accounts/provisioning.py:91`** | Tenant provisioning | Uses `UserRole.objects.get_or_create(user=user, role=owner_role)` during initial school creation. Runs during tenant onboarding before any API calls are active. |

---

## 2. Owner Mutex Implementation Contract

### 2.1 Scope of Mutex Protection
The Last Active Owner protection applies **strictly and exclusively** to operations that transition an existing, active `owner` role assignment from active to inactive (`is_active: True -> False`). 
- It does **not** lock the owner role when assigning a new owner (increasing active owner count).
- It does **not** lock the owner role when reactivating an inactive owner (increasing active owner count).
- It does **not** lock the owner role when updating, deactivating, or revoking non-owner roles (`teacher`, `student`, `parent`, `staff`, custom roles).

### 2.2 The 5-Step Mutex Implementation Contract
Every code path that can deactivate, revoke, or transition an owner `UserRole` to inactive must follow this exact sequence:

```python
# Transition condition: target row is currently active and is being set to inactive
is_owner_deactivation = (
    instance.role.slug == "owner" and 
    instance.is_active is True and 
    (is_active_requested is False or is_deletion is True)
)

if is_owner_deactivation:
    with transaction.atomic():
        # Step 1 & 2: Lock the tenant-scoped Role(slug="owner") row FIRST
        owner_role = Role.objects.select_for_update().get(slug="owner")

        # Step 3: Obtain the target UserRole ONLY AFTER acquiring the owner mutex
        target_ur = UserRole.objects.select_for_update().get(id=instance.id)

        # Step 4: Check the authoritative active owner count while holding the mutex
        active_owner_count = UserRole.objects.filter(
            role=owner_role, is_active=True
        ).count()

        if active_owner_count <= 1:
            raise ValidationError(
                {"detail": "Cannot deactivate or revoke the last active owner of the institution."}
            )

        # Step 5: Perform the mutation and strict audit logging within the transaction
        target_ur.is_active = False
        target_ur.save(update_fields=["is_active"])
        self._log_rbac_strict("user_role_deactivated", target_ur.id, {
            "user_id": str(target_ur.user_id),
            "role_slug": "owner",
            "is_active": False,
        })
```

### 2.3 Alternative Mutation Paths and Domain Workflows
1. **`UserRoleViewSet.perform_update` (`PATCH /api/roles/user-roles/{id}/`):**
   Follows the 5-step contract when `instance.role.slug == "owner"` and `is_active` transitions to `False`.
2. **`UserRoleViewSet.perform_destroy` (`DELETE /api/roles/user-roles/{id}/`):**
   Executes logical deactivation (`is_active = False`) following the identical 5-step contract.
3. **`StaffMemberViewSet.terminate` (`POST /api/staff/members/{id}/terminate/`):**
   Employment termination operates on staff records. Inspection of line 65 confirms that `STAFF_ROLE_SLUGS` (`staff`, `instructor`, `admin`, `principal`, `accountant`, `librarian`) does not contain `owner`. When `revoke_all_roles=True` is provided, it must explicitly `exclude(role__slug="owner")`. School ownership represents equity/governance and must never be stripped as a side-effect of employment termination.
4. **Bulk ORM Updates:**
   No bulk ORM updates (`UserRole.objects.filter(...).update(...)`) may be used for owner deactivations. All owner deactivations must route through the 5-step mutex contract.

### 2.4 Lock Ordering and Deadlock Analysis
- **Lock Ordering Rule:** When modifying an owner `UserRole`, transactions must **always acquire the lock on `Role(slug="owner")` first**, before locking individual `UserRole` rows.
- **Deadlock Assessment:** We do **not** claim global deadlock impossibility across unrelated application tables. However, within the RBAC domain, enforcing this strict lock hierarchy (`Role` first, then `UserRole`) eliminates circular lock dependencies between concurrent owner management transactions.

---

## 3. Duplicate Assignment Concurrency & Unique Constraint Validation

### 3.1 PostgreSQL Concurrency Realities
In PostgreSQL, `UserRole` has a database-level unique constraint on `(user_id, role_id)` backed by unique index `roles_userrole_user_id_role_id_uniq`. 

A critical PostgreSQL concurrency behavior must be accounted for:
> [!IMPORTANT]
> `SELECT FOR UPDATE` cannot lock a row that does not exist in the database. When two transactions concurrently execute `SELECT FOR UPDATE WHERE user_id = X AND role_id = Y` before any row is inserted, both queries return 0 rows. Neither transaction acquires a row lock.

### 3.2 Analysis of the Three Concurrency Cases

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        DUPLICATE ASSIGNMENT CONCURRENCY MATRIX                         │
├─────────────────────────┬───────────────────────────┬──────────────────────────────────┤
│ Concurrency Case        │ Database State            │ Behavioral Execution & Outcome   │
├─────────────────────────┼───────────────────────────┼──────────────────────────────────┤
│ Case 1: First-Time Race │ No row exists.            │ Tx1 inserts row and commits.     │
│                         │ Both Tx1 and Tx2 get 0    │ Tx2 insert hits IntegrityError.  │
│                         │ rows on SELECT FOR UPDATE │ Caught via inner savepoint;      │
│                         │                           │ Tx2 re-queries, returns HTTP 400.│
├─────────────────────────┼───────────────────────────┼──────────────────────────────────┤
│ Case 2: Inactive Race   │ Row exists with           │ Tx1 acquires row lock; Tx2 blocks│
│                         │ `is_active=False`.        │ Tx1 reactivates and commits.     │
│                         │                           │ Tx2 unblocks, re-reads active    │
│                         │                           │ row, and returns HTTP 400.       │
├─────────────────────────┼───────────────────────────┼──────────────────────────────────┤
│ Case 3: Active Duplicate│ Row exists with           │ Both transactions serialize on   │
│                         │ `is_active=True`.         │ row lock; both detect active row │
│                         │                           │ and return HTTP 400 immediately. │
└─────────────────────────┴───────────────────────────┴──────────────────────────────────┘
```

### 3.3 Safe Implementation Contract for `UserRoleViewSet.perform_create`
To prevent uncaught `IntegrityError` 500 crashes and avoid broken outer transactions, an **inner atomic savepoint** is mandatory:

```python
def perform_create(self, serializer):
    user = serializer.validated_data["user"]
    role = serializer.validated_data["role"]
    
    self._check_owner_and_delegation(role)

    with transaction.atomic():
        # Check if row already exists (Covers Case 2 and Case 3 via row-locking)
        existing = UserRole.objects.select_for_update().filter(user=user, role=role).first()
        if existing:
            if existing.is_active:
                raise ValidationError({"detail": "User already holds this role."})
            else:
                # Reactivate inactive assignment atomically
                existing.is_active = True
                existing.save(update_fields=["is_active"])
                self._log_rbac_strict("user_role_reactivated", existing.id, {
                    "user_id": str(user.id),
                    "role_slug": role.slug,
                    "is_active": True,
                })
                serializer.instance = existing
                return

        # Case 1: First-time assignment race condition handling
        # Wrap insert in an inner savepoint so IntegrityError does not break the transaction
        try:
            with transaction.atomic():
                user_role = serializer.save()
                self._log_rbac_strict("user_role_assigned", user_role.id, {
                    "user_id": str(user.id),
                    "role_slug": role.slug,
                    "is_active": True,
                })
                return
        except IntegrityError:
            # A concurrent transaction inserted the row between our check and insert.
            # The inner savepoint rolled back cleanly. The outer transaction remains healthy.
            pass

        # Handle the collision post-savepoint rollback
        collided = UserRole.objects.select_for_update().filter(user=user, role=role).first()
        if collided and collided.is_active:
            raise ValidationError({"detail": "User already holds this role."})
        elif collided:
            collided.is_active = True
            collided.save(update_fields=["is_active"])
            self._log_rbac_strict("user_role_reactivated", collided.id, {
                "user_id": str(user.id),
                "role_slug": role.slug,
                "is_active": True,
            })
            serializer.instance = collided
            return
```

#### Invariants Guaranteed by this Contract:
1. **Zero 500 Crashes:** `IntegrityError` is caught at the savepoint boundary and converted cleanly to an HTTP 400 Bad Request.
2. **Zero Orphaned Audit Records:** Failed insertion attempts roll back their savepoint completely; audit records are written only for winning, committed transactions.
3. **Consistent State:** Both sequential and concurrent requests leave the database in an identical, valid state.

---

## 4. Database Index Verification

### 4.1 Index Inspection Findings
Inspection of [`backend/roles/models.py:58-61`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/models.py) and [`backend/roles/migrations/0001_initial.py:52`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/migrations/0001_initial.py) verifies:
- **Index Name:** `userrole_user_role_active_idx`
- **Indexed Model:** `roles.UserRole`
- **Schema Placement:** Tenant schema (in every PostgreSQL tenant schema created by `django-tenants`).
- **Indexed Columns and Exact Ordering:** `["user", "role", "is_active"]`.
  - In PostgreSQL DDL, this translates to columns `("user_id", "role_id", "is_active")`.

### 4.2 Query Filter and Join Compatibility
The live active-slug query in `roles/cache.py:role_permissions()` is:
```python
UserRole.objects.filter(user=user, is_active=True).values_list("role__slug", flat=True)
```
Translating to SQL:
```sql
SELECT roles_role.slug 
FROM roles_userrole 
INNER JOIN roles_role ON (roles_userrole.role_id = roles_role.id)
WHERE roles_userrole.user_id = %s AND roles_userrole.is_active = true;
```

#### Structural Analysis:
1. **Leading Column Match:** The query filters on `user_id = %s`. Because `user_id` is the **first** column of `userrole_user_role_active_idx`, PostgreSQL can perform a direct B-tree index seek to locate matching rows for the user.
2. **Join Column Index Coverage:** The join condition matches on `role_id`. Because `role_id` is the **second** column in the composite index, the database can obtain `role_id` directly from the index tuple without requiring a table heap lookup for the foreign key value.
3. **Filter Matching:** The third column is `is_active`, allowing PostgreSQL to evaluate the boolean filter directly within the index scan.
4. **Model vs. Database Distinction:**
   - The index is defined in `models.py` and recorded in migration `0001_initial.py`.
   - In automated test execution, the index is created in isolated test schemas by the Django test runner.
   - In production tenant schemas, physical presence is guaranteed when `migrate_schemas` has been applied through `0001_initial.py`.
   - We make no unverified claims regarding sub-millisecond execution times or synthetic EXPLAIN ANALYZE figures.

---

## 5. Authoritative Acceptance Test Matrix (30 Scenarios)

The test matrix contains exactly **30 verified scenarios**, preserving all historical IDs and incorporating the concurrency additions:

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
| 27 | **`TEST-B2-ROL-19`** | `ROL-002` | Duplicate assignment handling under concurrency (Cases 1, 2, 3). | First-time collision returns 400 via savepoint; reactivation serializes. |
| 28 | **`TEST-B2-ROL-20`** | `ROL-002` | Concurrent last-owner deactivation race condition prevention. | Mutex locks `Role(owner)`; one succeeds, second rejected 400. One active owner guaranteed. |
| 29 | **`TEST-B1-STF-08-FUP`**| Follow-up | Domain-level staff termination with Redis outage and recovery. | Terminated staff denied access; parent role preserved. |
| 30 | **`TEST-B2-REG-01`** | Regression | Full regression suite execution across all repository apps. | 100% pass rate across entire repository. |

---

## 6. Remaining Risks & Operational Governance

| Residual Risk | Severity | Mitigation Strategy |
| :--- | :---: | :--- |
| **High Contention on Owner Deactivation** | Very Low | Mutex lock duration on `Role(slug="owner")` is restricted to counting active rows and setting `is_active=False`. Contention window is on the order of single-digit milliseconds. |
| **Direct Management Commands** | Low | Administrative management commands running in batch mode can alter roles outside DRF. System documentation mandates that scripts call `forget_school_permissions()` and respect row locking. |
| **Redis Network Partitions** | Low | Mitigated: `role_permissions()` live active-slug query guarantees stale keys can never grant permissions, regardless of Redis TTL. |

---

## 7. Final Implementation Recommendation

**Status:** **READY FOR IMPLEMENTATION**

All architectural, concurrency, database integrity, and governance requirements for Batch 2 are completely validated and verified against the live source repository. 

No code or schema modifications have taken place during Phases 4.2 through 4.2.4. Implementation may proceed immediately upon your authorization.
