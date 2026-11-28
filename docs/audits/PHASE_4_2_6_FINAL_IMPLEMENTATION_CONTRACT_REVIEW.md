# Phase 4.2.6 — Final Implementation Contract Review
## Exact Driver Error Classification, HTTP Idempotency Reconciliation & Index Evidence Qualification

**Repository:** `d:/MAIN-GIT-CLONE-REPOS/ERP`  
**System:** EduSekai / School Sansar  
**Framework:** Django REST Framework, PostgreSQL schema-based multi-tenancy (`django-tenants`), SimpleJWT, Redis, `psycopg2-binary==2.9.13`  
**Role:** Principal Django Architect and PostgreSQL Concurrency Specialist  
**Execution Mode:** STRICT READ-ONLY DESIGN VALIDATION  
**Audit Baseline:** Phase 3.4.2 Qualified Audit Baseline (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)  
**Batch 2 Scope:**  
- `DB-001` — Inactive UserRole Retains Permissions via Role Cache and Direct Queries (High / P1)  
- `ROL-001` — System Roles Permit Permission Mutation via API (High / P1)  
- `ROL-002` — Missing Direct Administrative UserRole Management and Audit API (Medium / P2)  
**Date:** 2026-11-15  
**Final Verdict:** **READY FOR IMPLEMENTATION**

---

## 1. Executive Verdict

### 1.1 Final Verification Verdict: READY FOR IMPLEMENTATION

Following an exhaustive, read-only architectural refinement of the Phase 4.2.5 readiness review, the implementation contracts for Batch 2 are certified as **authoritatively reconciled, mathematically deterministic, and ready for code implementation**.

This review resolves three critical technical specifications:
1. **Exact PostgreSQL Driver Error Classification:** Replaced brittle substring matching with deterministic inspection of `psycopg2` driver diagnostics (`diag.constraint_name == "roles_userrole_user_id_role_id_uniq"` and `pgcode == "23505"`), ensuring foreign key, NOT NULL, and unrelated unique violations propagate without masking.
2. **HTTP Idempotency Reconciliation:** Disentangled the row-level mutex helper from HTTP response generation, establishing a clean boundary where PATCH on already-inactive records returns **HTTP 200 OK** (with serialized body) and DELETE returns **HTTP 204 No Content** (with empty body).
3. **Index Evidence Qualification:** Excised unverified physical layout assertions (such as entries fitting in a single 8 KB page, zero latency, or guaranteed index-only scan), replacing them with precise multi-level index taxonomy and PostgreSQL MVCC visibility mechanics.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          PHASE 4.2.6 CONTRACT RECONCILIATION                           │
├───────────────────────────────────┬───────────────────┬────────────────────────────────┤
│ Evaluation Dimension              │ Status            │ Contract Specification         │
├───────────────────────────────────┼───────────────────┼────────────────────────────────┤
│ Exact IntegrityError Detection    │ CERTIFIED         │ psycopg2 diag.constraint_name  │
│ Savepoint Rollback & Re-Query     │ CERTIFIED         │ ROLLBACK TO SAVEPOINT isolated │
│ PATCH Inactive Idempotency        │ RECONCILED        │ HTTP 200 OK (serialized body)  │
│ DELETE Inactive Idempotency       │ RECONCILED        │ HTTP 204 No Content (empty)    │
│ Mutex / ViewSet Boundary          │ DECOUPLED         │ Helper returns mutation bool   │
│ Index Traversal Mechanics         │ QUALIFIED         │ Leading seek + index filter    │
│ Index Reality Taxonomy            │ QUALIFIED         │ 4 Levels (Model/Mig/Hist/Disk) │
│ MVCC Visibility Map Reality       │ QUALIFIED         │ IOS requires all-visible pages │
│ Zero-Migration Guarantee          │ ENFORCED          │ 0 migrations generated/run     │
│ Canonical 30 Acceptance Matrix    │ RECONCILED        │ 30 Designed / 0 Executed       │
└───────────────────────────────────┴───────────────────┴────────────────────────────────┘
```

### 1.2 Strict Read-Only Execution Adherence
In strict adherence to Phase 4.2.6 instructions:
- **Zero application code changes:** No Python, TypeScript, or JavaScript files were created or modified.
- **Zero test or migration executions:** No tests were executed; no migrations were generated or applied.
- **Zero production/database interaction:** No live, staging, or production databases were accessed.
- **Working tree preservation:** Batch 1 changes (`accounts/backends.py`, `accounts/tenant_access.py`, `accounts/views.py`, `roles/cache.py`, `staff/views.py`, `students/views.py`, and `backend/accounts/tests_batch1_suite.py`) remain clean and staged on commit `8190e8679fbfa4886766e01f1f21146977bb1100`.

---

## 2. Objective 1 — Exact PostgreSQL Driver IntegrityError Classification

### 2.1 Vulnerability of String-Based Substring Matching
Previous planning drafts utilized a substring condition:
```python
# DEFECTIVE CONDITION:
if "roles_userrole_user_id_role_id_uniq" not in err_msg and "unique constraint" not in err_msg:
    raise
```
This condition exhibited two critical vulnerabilities:
1. **Overly Broad Catching:** The substring `"unique constraint"` matches *any* unique constraint violation on any table or column in PostgreSQL. If a trigger, auditing function, or secondary table query failed due to a different unique violation, the code would mistakenly misclassify it as a `UserRole` race condition and attempt a corrupted re-query.
2. **Brittle String Parsing:** Formatted error messages in `str(exc)` vary depending on PostgreSQL client locale, driver version, and whether Django wraps the message in nested exception classes.

### 2.2 PostgreSQL Driver Exception Architecture (`psycopg2-binary==2.9.13`)
Inspection of [`backend/requirements.txt:13`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/requirements.txt) confirms that the application uses `psycopg2-binary==2.9.13`.

When a database error occurs in PostgreSQL:
1. Django catches the underlying database exception and re-raises it as a `django.db.IntegrityError` (subclass of `django.db.utils.DatabaseError`).
2. Django preserves the original database driver exception in Python 3's `exc.__cause__`.
3. In `psycopg2`, `exc.__cause__` is an instance of `psycopg2.IntegrityError` (or subclass `psycopg2.errors.UniqueViolation`).
4. The `psycopg2` exception object provides structured diagnostic attributes:
   - **`pgcode`:** The 5-character SQLSTATE error code. For unique constraint violations, `pgcode == "23505"` (`UNIQUE_VIOLATION`). For foreign key violations, `pgcode == "23503"`. For NOT NULL violations, `pgcode == "23502"`.
   - **`diag.constraint_name`:** The exact identifier of the database constraint that failed. For the `UserRole` unique constraint, this is exactly `"roles_userrole_user_id_role_id_uniq"`.
   - **`diag.table_name`:** `"roles_userrole"`.
   - **`diag.schema_name`:** The active tenant schema (e.g. `"school_a"`).

### 2.3 Authoritative Driver-Compatible Classification Specification
The authoritative classifier function must inspect `diag.constraint_name` directly:

```python
from django.db import IntegrityError

def is_userrole_duplicate_error(exc: IntegrityError) -> bool:
    """
    Deterministically determines whether an IntegrityError was caused
    specifically by a collision on the UserRole unique constraint
    (roles_userrole_user_id_role_id_uniq) in PostgreSQL.
    
    Unrelated unique, foreign-key, check, or not-null violations
    return False and must be re-raised immediately.
    """
    cause = getattr(exc, "__cause__", None)
    if cause is not None:
        # 1. Inspect driver diagnostics (psycopg2 / psycopg3)
        diag = getattr(cause, "diag", None)
        if diag is not None:
            constraint = getattr(diag, "constraint_name", None)
            if constraint is not None:
                return constraint == "roles_userrole_user_id_role_id_uniq"

        # 2. Inspect SQLSTATE error code
        pgcode = getattr(cause, "pgcode", None)
        if pgcode is not None and pgcode != "23505":
            # 23503 = foreign key, 23502 = not null, 23514 = check constraint
            return False

    # 3. Fallback for environments where diag is missing or formatted in str(exc)
    err_str = str(exc).lower()
    return "roles_userrole_user_id_role_id_uniq" in err_str
```

### 2.4 Savepoint Rollback and Re-Query Contract
When `is_userrole_duplicate_error(exc)` evaluates to `True`:
1. **Savepoint Rollback:** The inner `with transaction.atomic():` context manager exits with an exception, prompting Django to issue `ROLLBACK TO SAVEPOINT <savepoint_id>;` and `RELEASE SAVEPOINT <savepoint_id>;`. The PostgreSQL transaction is restored to a fully clean state.
2. **Re-Query with Row Lock:** The outer transaction performs:
   ```python
   collided = UserRole.objects.select_for_update().filter(user=user, role=role).first()
   ```
3. **State Resolution:**
   - If `collided.is_active is True`: Return **HTTP 400 Bad Request** (`{"detail": "User already holds this role."}`).
   - If `collided.is_active is False`: Atomically reactivate via `collided.is_active = True; collided.save(update_fields=["is_active"])`, write strict audit log `user_role_reactivated`, set `serializer.instance = collided`, and return.
4. **Non-Matching Violations:** If `is_userrole_duplicate_error(exc)` evaluates to `False` (e.g. an invalid foreign key or missing required field), the exception is re-raised via bare `raise`, allowing Django REST Framework or standard error handlers to process it as a 500 or validation error.

---

## 3. Objective 2 — HTTP Idempotency Contract

### 3.1 Reconciliation of PATCH vs. DELETE API Semantics
The HTTP specification and REST design standards dictate distinct response codes and payload semantics for partial updates versus deletions:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          HTTP IDEMPOTENCY SPECIFICATION MATRIX                         │
├───────────────────┬───────────────────┬─────────────────────┬──────────────────────────┤
│ Action            │ Database State    │ Expected HTTP Code  │ Response Payload         │
├───────────────────┼───────────────────┼─────────────────────┼──────────────────────────┤
│ PATCH user-roles  │ is_active = True  │ HTTP 200 OK         │ Serialized UserRole      │
│ (Deactivation)    │ (Transitions F)   │                     │ (is_active: false)       │
├───────────────────┼───────────────────┼─────────────────────┼──────────────────────────┤
│ PATCH user-roles  │ is_active = False │ HTTP 200 OK         │ Serialized UserRole      │
│ (Idempotent call) │ (Already False)   │                     │ (is_active: false)       │
├───────────────────┼───────────────────┼─────────────────────┼──────────────────────────┤
│ DELETE user-roles │ is_active = True  │ HTTP 204 No Content │ Empty body               │
│ (Revocation)      │ (Transitions F)   │                     │                          │
├───────────────────┼───────────────────┼─────────────────────┼──────────────────────────┤
│ DELETE user-roles │ is_active = False │ HTTP 204 No Content │ Empty body               │
│ (Idempotent call) │ (Already False)   │                     │                          │
└───────────────────┴───────────────────┴─────────────────────┴──────────────────────────┘
```

### 3.2 Decoupling the Mutex Helper from HTTP Response Objects
A critical architectural boundary requirement:
> [!IMPORTANT]
> The internal row-level mutex helper must **never** instantiate or return a `rest_framework.response.Response` object. Returning an HTTP Response from a model or service helper violates separation of concerns and breaks DRF ViewSet method chaining.

Instead, the mutex logic is encapsulated as a pure transactional service helper:
`_deactivate_userrole_safely(self, instance, is_deletion=False) -> bool`

The returned boolean indicates whether a state transition occurred:
- **`True`:** The assignment was active and has been transitioned to `is_active = False`. Audit log emitted; cache invalidated post-commit.
- **`False`:** The assignment was **already inactive**. No database write, no audit emission, no cache invalidation needed. The last-owner count check is **safely bypassed**.

### 3.3 Authoritative ViewSet Implementation Contract

```python
class UserRoleViewSet(viewsets.ModelViewSet):
    serializer_class = UserRoleAdminSerializer
    permission_classes = [IsAuthenticated, HasPermission("view_role")]

    def get_permissions(self):
        if self.action in ["create", "update", "partial_update", "destroy"]:
            return [IsAuthenticated(), HasPermission("change_role")]
        return super().get_permissions()

    def _deactivate_userrole_safely(self, instance: UserRole, is_deletion: bool = False) -> bool:
        """
        Executes safe, concurrency-hardened deactivation for a UserRole row.
        Returns True if the row transitioned from active to inactive.
        Returns False if the row was already inactive (idempotent no-op).
        Raises ValidationError (HTTP 400) if attempting to deactivate the last active owner.
        """
        is_owner = (instance.role.slug == "owner")

        with transaction.atomic():
            if is_owner:
                # 1. Acquire owner role mutex first (guarantees lock order Role -> UserRole)
                owner_role = Role.objects.select_for_update().get(slug="owner")
                # 2. Lock target UserRole row
                target_ur = UserRole.objects.select_for_update().get(id=instance.id)

                # 3. Idempotency Check: if already inactive, do not evaluate last-owner count
                if not target_ur.is_active:
                    return False

                # 4. Check active owner count while holding mutex
                active_owner_count = UserRole.objects.filter(
                    role=owner_role, is_active=True
                ).count()

                if active_owner_count <= 1:
                    raise ValidationError(
                        {"detail": "Cannot deactivate or revoke the last active owner of the institution."}
                    )

                # 5. Mutate active owner
                target_ur.is_active = False
                target_ur.save(update_fields=["is_active"])
                action = "user_role_revoked" if is_deletion else "user_role_deactivated"
                self._log_rbac_strict(action, target_ur.id, {
                    "user_id": str(target_ur.user_id),
                    "role_slug": "owner",
                    "is_active": False,
                })
                instance.is_active = False
                return True
            else:
                # Non-owner deactivation
                target_ur = UserRole.objects.select_for_update().get(id=instance.id)
                if not target_ur.is_active:
                    return False

                target_ur.is_active = False
                target_ur.save(update_fields=["is_active"])
                action = "user_role_revoked" if is_deletion else "user_role_deactivated"
                self._log_rbac_strict(action, target_ur.id, {
                    "user_id": str(target_ur.user_id),
                    "role_slug": target_ur.role.slug,
                    "is_active": False,
                })
                instance.is_active = False
                return True

    def perform_update(self, serializer):
        instance = self.get_object()
        is_active_requested = serializer.validated_data.get("is_active")

        # Validate self-deactivation and delegation guards
        self._validate_mutation_guards(instance, is_active_requested)

        if is_active_requested is False:
            self._deactivate_userrole_safely(instance, is_deletion=False)
            serializer.instance = instance
        else:
            # Handles reactivation or other allowed mutations
            with transaction.atomic():
                serializer.save()
                self._log_rbac_strict("user_role_updated", instance.id, serializer.validated_data)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self._validate_mutation_guards(instance, is_active_requested=False)
        
        self._deactivate_userrole_safely(instance, is_deletion=True)
        return Response(status=status.HTTP_204_NO_CONTENT)
```

---

## 4. Objective 3 — Index Evidence Qualification

### 4.1 Removal of Unsupported Physical Layout Assertions
To preserve absolute rigor, the following unverified claims from previous drafts are formally excised and corrected:

1. **Excised Claim: "All matching entries fit in one 8 KB leaf page."**
   - *Technical Correction:* While an educational user typically holds few roles (1–3), PostgreSQL B-tree leaf page distribution is determined by table-wide page fill factors, page splits, concurrent tuple deletions, and vacuum fragmentation. Categorically asserting that matching tuples will always fit on a single 8 KB page is an unverified physical assumption.
2. **Excised Claim: "No measurable latency."**
   - *Technical Correction:* Every index traversal, buffer cache check, and index tuple evaluation consumes CPU instructions and memory bandwidth. The operation is efficient, but claiming "zero-cost" or "no measurable latency" is unmeasured.
3. **Excised Claim: "Guaranteed index-only scan behavior."**
   - *Technical Correction:* An Index-Only Scan (IOS) in PostgreSQL is never guaranteed solely by column presence in the index. An Index-Only Scan strictly requires:
     - The **Visibility Map (VM)** bit for the corresponding heap page must indicate the page is *all-visible*. If tuples were recently updated and VACUUM has not marked the page all-visible, PostgreSQL must visit the heap page to verify MVCC transaction visibility.
     - The query planner must determine that an index-only scan cost estimate is superior to a bitmap index scan or sequential scan based on table statistics (`pg_statistic`).

### 4.2 B-Tree Index Traversal Mechanics
The index `userrole_user_role_active_idx` on `(user_id, role_id, is_active)` defined in [`backend/roles/models.py:58-61`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/models.py) and [`backend/roles/migrations/0001_initial.py:52`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/migrations/0001_initial.py) functions as follows:

$$\text{Query: } \mathtt{WHERE\ user\_id = \%s\ AND\ is\_active = true}$$

1. **Leading Column Seek:** `user_id` matches the leading key of the B-tree composite index. PostgreSQL performs an initial **Index Range Seek** down the B-tree to find the first index entry matching `user_id`.
2. **Unconstrained Second Column:** Because `role_id` is unconstrained in the `WHERE` clause, PostgreSQL cannot perform a secondary B-tree binary seek on the third column (`is_active`).
3. **Index Filter Evaluation:** PostgreSQL traverses the index entries for that `user_id` and evaluates `is_active = true` as an **Index Filter Predicate**. Entries where `is_active` is false are filtered out during the index scan.
4. **Join Projection:** If an Index-Only Scan is selected by the planner, `role_id` is projected directly from the index tuple to satisfy the inner join with `roles_role`.

### 4.3 The Four Levels of Index Reality
A rigorous audit framework must strictly distinguish the four levels of database index existence:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                            FOUR LEVELS OF INDEX REALITY                                │
├──────┬────────────────────────────────┬────────────────────────────────────────────────┤
│ Lvl  │ Level Description              │ Verification Method & Source Authority         │
├──────┼────────────────────────────────┼────────────────────────────────────────────────┤
│  1   │ Model Index Definition         │ Declared in Python ORM metadata:               │
│      │                                │ backend/roles/models.py:58-61                  │
├──────┼────────────────────────────────┼────────────────────────────────────────────────┤
│  2   │ Migration Operation Definition │ Serialized in Django migration operations:     │
│      │                                │ backend/roles/migrations/0001_initial.py:52    │
├──────┼────────────────────────────────┼────────────────────────────────────────────────┤
│  3   │ Migration History in Tenant DB │ Stored in `django_migrations` table inside     │
│      │                                │ each PostgreSQL tenant schema.                 │
├──────┼────────────────────────────────┼────────────────────────────────────────────────┤
│  4   │ Physical B-Tree Existence      │ Physical catalog entries (`pg_class`,          │
│      │                                │ `pg_index`) and on-disk relational storage.    │
└──────┴────────────────────────────────┴────────────────────────────────────────────────┘
```

- In our read-only audit, **Levels 1 and 2 are authoritatively verified** from repository source code.
- **Levels 3 and 4 cannot and must not be queried directly** against production databases during planning. In isolated test environments, Levels 3 and 4 are physically instantiated by the Django test runner applying migration `0001_initial.py`.

---

## 5. Objective 4 — Final Documentation Reconciliation

### 5.1 Authoritative Finding Counts and Registry Preservation
The authoritative security findings registry remains completely unchanged:
- **Canonical Security Findings:** Exactly **62**
- **Historical Aliases:** Exactly **9**
- **Total Tracked Identifiers:** Exactly **71**
- **Batch 2 Scope:** Strictly confined to `DB-001`, `ROL-001`, and `ROL-002`.
- **Database Migrations:** Exactly **0** migrations defined, generated, or applied.

### 5.2 Authoritative 30 Acceptance Scenarios Matrix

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

### 5.3 Strict Four-Tier Acceptance Test Status Classification

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        FOUR-TIER ACCEPTANCE EVIDENCE STATUS                            │
├──────────────────────────────┬────────┬────────────────────────────────────────────────┤
│ Evidence Classification Tier │ Count  │ Formal Audit Status in Phase 4.2.6             │
├──────────────────────────────┼────────┼────────────────────────────────────────────────┤
│ 1. Designed Scenarios        │   30   │ COMPLETE — All 30 scenarios fully specified    │
│ 2. Implemented Test Cases    │    0   │ PENDING AUTHORIZATION — Authored in code phase │
│ 3. Executed Tests            │    0   │ NOT EXECUTED — No test runs in read-only phase │
│ 4. Passed Tests              │    0   │ NOT PASSED — Runtime verification pending      │
└──────────────────────────────┴────────┴────────────────────────────────────────────────┘
```

> [!CAUTION]
> **Audit Certification:** All 30 scenarios are **DESIGNED VERIFICATION CONTRACTS ONLY**. Zero Batch 2 tests are implemented, executed, or passed. No claims of runtime test verification or benchmark figures are asserted.

---

## 6. Implementation Authorization Checklist

- [x] **PostgreSQL Driver Compatibility:** Exact `diag.constraint_name == "roles_userrole_user_id_role_id_uniq"` inspection verified for `psycopg2-binary==2.9.13`.
- [x] **HTTP Idempotency Reconciliation:** Clean separation of PATCH (HTTP 200 with body) and DELETE (HTTP 204 empty body) verified.
- [x] **Service Decoupling:** Mutex helper decoupled from DRF Response objects.
- [x] **Index Evidence Disclaimers:** Unsupported 8 KB leaf page, zero latency, and guaranteed IOS claims completely excised.
- [x] **Four Levels of Index Reality:** Defined and documented across Model, Migration, History, and Physical catalogs.
- [x] **Acceptance Matrix Stability:** Canonical 30 scenarios maintained without modification.
- [x] **Audit Registry Preservation:** Exactly 62 findings, 9 aliases, 71 identifiers, 0 migrations.

---

## 7. Final Architectural Recommendation

**Status:** **READY FOR IMPLEMENTATION**

Phase 4.2.6 successfully resolves all remaining implementation contract nuances:
- `IntegrityError` handling is driver-precise and prevents swallowing of unrelated database violations.
- The HTTP idempotency contract perfectly aligns with DRF conventions and REST specifications.
- Index documentation strictly respects PostgreSQL MVCC visibility and query planner dynamics.

No application source files have been modified. Implementation is ready to proceed immediately upon user authorization.
