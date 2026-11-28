# PHASE 4.4 — BATCH 2 POST-IMPLEMENTATION SECURITY AUDIT REPORT
## Independent Architectural & Security Verification of DB-001, ROL-001, and ROL-002

**Target System:** EduSekai / School Sansar  
**Repository Directory:** `d:/MAIN-GIT-CLONE-REPOS/ERP`  
**Base Commit:** `8190e8679fbfa4886766e01f1f21146977bb1100`  
**Current Branch:** `main`  
**Audit Scope:** Batch 2 (`DB-001`, `ROL-001`, `ROL-002`) & Batch 1 Regression Integrity  
**Execution Mode:** STRICT READ-ONLY INDEPENDENT SECURITY AUDIT  
**Date of Audit:** November 15, 2026  

---

## 1. Executive Verdict

### **FINAL AUDIT VERDICT: NOT READY — SECURITY BLOCKERS FOUND**

Following a rigorous, independent, line-by-line inspection of the Phase 4.3 implementation, database lock hierarchies, and automated test suites, **Batch 2 cannot be certified for immediate production deployment**. 

While the core DB-001 remediation (PostgreSQL authority, Redis elimination for authorization grants, and inactive role filtering) and ROL-001 remediation (system role immutability and delegation ceilings) are exceptionally robust, a **High-Risk Privilege Escalation Vulnerability** has been discovered in the newly introduced `UserRoleViewSet.perform_update` endpoint (`ROL-002`):

1. **Owner Privilege Escalation & Anti-Self-Promotion Bypass via `PATCH /api/roles/user-roles/{id}/`:**  
   In `backend/roles/views.py` (lines 200–209), when a caller with `change_role` permission submits `PATCH /api/roles/user-roles/{id}/` with `{"is_active": true}`, the endpoint reactivates the role assignment **without verifying caller permissions or enforcing anti-self-promotion rules**. An administrator who is not an institution owner can reactivate an inactive `owner` assignment for any user or reactivate their own deactivated roles. Furthermore, this reactivation occurs without acquiring row-level locks (`select_for_update()`).
2. **Sequential Concurrency Test Fidelity:**  
   The concurrency test suite (`backend/roles/tests_batch2_suite.py`) employs sequential transaction simulation and mock injection rather than multithreaded concurrent database connections. While the deactivation lock hierarchy in `_deactivate_userrole_safely` is theoretically sound, genuine multithreaded race contention has not been tested in runtime verification.

Until the PATCH reactivation vulnerability is patched and protected with the same strict invariant guards as `perform_create`, deployment must remain blocked.

---

## 2. Git Working Tree & Repository Integrity Verification

### 2.1 Git Command Evidence
Inspection of the local working tree confirms:
```bash
$ git branch --show-current
main

$ git log -1 --oneline
8190e86 fix(setup): fee structures can be set per class; subject credits optional

$ git status --short
 M backend/academics/views.py
 M backend/accounts/backends.py
 M backend/accounts/tenant_access.py
 M backend/accounts/views.py
 M backend/attendance/services.py
 M backend/billing/tasks.py
 M backend/question_bank/paper_services.py
 M backend/question_bank/services.py
 M backend/roles/cache.py
 M backend/roles/models.py
 M backend/roles/permissions.py
 M backend/roles/serializers.py
 M backend/roles/tests_permission_cache.py
 M backend/roles/urls.py
 M backend/roles/views.py
 M backend/staff/views.py
 M backend/students/views.py
 M backend/timetable/services.py
?? backend/accounts/tests_batch1_suite.py
?? backend/roles/tests_batch2_suite.py
```

### 2.2 Reconciliation of Working Tree Modifications
A total of **18 tracked files** are modified in the working copy (+599 lines, -174 lines):
- **Batch 1 Baseline Files (6 files):**  
  `backend/accounts/backends.py`, `backend/accounts/tenant_access.py`, `backend/accounts/views.py`, `backend/roles/cache.py`, `backend/staff/views.py`, and `backend/students/views.py`.  
  *Audit Confirmation:* All Batch 1 security remediations (tenant boundary checks, timing defense, account preservation on student deletion, token blacklisting on password reset, and staff termination) remain 100% intact.
- **Batch 2 Core RBAC Files (6 files):**  
  `backend/roles/models.py`, `backend/roles/serializers.py`, `backend/roles/views.py`, `backend/roles/urls.py`, `backend/roles/permissions.py`, `backend/roles/tests_permission_cache.py`.
- **Batch 2 Direct Query Callsite Hardening (6 files):**  
  `backend/academics/views.py`, `backend/attendance/services.py`, `backend/billing/tasks.py`, `backend/question_bank/paper_services.py`, `backend/question_bank/services.py`, `backend/timetable/services.py`.
- **Untracked Test Suites:**  
  `backend/accounts/tests_batch1_suite.py` (17 tests) and `backend/roles/tests_batch2_suite.py` (48 tests).

Zero migrations were generated, zero commits or pushes were made, and no production data was touched.

---

## 3. DB-001 Security Audit: Inactive Role Permissions & Cache Consistency

### 3.1 Verification Checklist

| # | Invariant | Verified Status | Evidence File & Line References |
|---|---|---|---|
| 1 | **Redis Cannot Grant Permissions** | **CONFIRMED** | `backend/roles/cache.py:50-74`. Shared Redis cache reading (`cache.get(key)`) is completely removed from authorization decisions. |
| 2 | **PostgreSQL Authority** | **CONFIRMED** | `backend/roles/cache.py:32-47`. `_from_database(user)` executes live SQL against `UserRole` and `Role` tables in the active tenant schema. |
| 3 | **Inactive Roles Filtered** | **CONFIRMED** | `backend/roles/cache.py:35-39`. `UserRole.objects.filter(user=user, is_active=True)` ensures inactive role slugs never enter `_from_database`. |
| 4 | **Request Memoization Scoping** | **CONFIRMED** | `backend/roles/cache.py:40-44`. Cached on `request._request._edusekai_role_permissions` as tuple `(schema_name, result)`. Prevents intra-request redundant SQL queries. |
| 5 | **Tenant Schema Isolation** | **CONFIRMED** | `backend/roles/cache.py:42-44`. `memo[0] == schema` ensures that cross-tenant context switches immediately bust the memoization and re-query live PostgreSQL. |
| 6 | **Fail-Closed on DB Outage** | **CONFIRMED** | `backend/roles/cache.py:65`. Uncaught database exceptions (`OperationalError`, `DatabaseError`) propagate to Django/DRF, terminating the request with HTTP 500 rather than granting access. |
| 7 | **Immediate M2M Visibility** | **CONFIRMED** | `backend/roles/cache.py:93-114`. Direct M2M manipulation (`role.permissions.add/remove/set/clear`) and through-table edits take effect on the very next HTTP request. |
| 8 | **Direct Callsites Hardened** | **CONFIRMED** | All 8 direct query callsites across the codebase now explicitly enforce `is_active=True`. |
| 9 | **No Bypass Path** | **CONFIRMED** | `backend/roles/permissions.py:38-51`. `HasPermission` solely consults `role_permissions(request)`. Superuser bypass is tenant-aware and restricted to platform superusers. |

### 3.2 Direct UserRole Callsite Audit Details
- `backend/accounts/views.py:161`: `UserRole.objects.filter(user=user, is_active=True).select_related("role")` — `MeView` excludes inactive roles from the frontend session profile.
- `backend/academics/views.py:329`: `UserRole.objects.filter(user=user, is_active=True).select_related("role")` — `CalendarEventViewSet` prevents inactive managers from creating/editing calendar events.
- `backend/attendance/services.py:92`: `UserRole.objects.filter(user=request.user, role__slug="owner", is_active=True).exists()` — Inactive owners cannot access attendance overrides.
- `backend/timetable/services.py:53`: `UserRole.objects.filter(user=request.user, role__slug="owner", is_active=True).exists()` — Inactive owners cannot manage timetable master configurations.
- `backend/question_bank/services.py:44`: `UserRole.objects.filter(user=user, role__slug="owner", is_active=True).exists()` — Inactive owners cannot bypass blueprint access controls.
- `backend/question_bank/paper_services.py:424-429`: `UserRole.objects.filter(..., is_active=True)` — Inactive role holders are excluded from question paper review pools.
- `backend/billing/tasks.py:75`: `UserRole.objects.filter(role__slug="owner", is_active=True)` — Inactive owners are excluded from billing delinquency notification dispatches.
- `backend/staff/views.py:60-65`: `StaffMemberViewSet.terminate` updates `UserRole.objects.filter(user_id=user_id).update(is_active=False)`, deactivating permissions immediately upon employment termination.

---

## 4. ROL-001 Security Audit: System Role Immutability & Delegation Ceilings

### 4.1 Verification Checklist

| # | Invariant | Verified Status | Evidence File & Line References |
|---|---|---|---|
| 1 | **System Roles Cannot Be Modified via API** | **CONFIRMED** | `backend/roles/views.py:67-68` & `backend/roles/serializers.py:69-71`. Raises `PermissionDenied` (HTTP 403) on both serializer validation and viewset execution. |
| 2 | **System Roles Cannot Be Deleted** | **CONFIRMED** | `backend/roles/views.py:86-87`. `perform_destroy` raises `ValidationError` (HTTP 400 Bad Request) if `instance.is_system_role` is True. |
| 3 | **`is_system_role=True` Injection Blocked** | **CONFIRMED** | `backend/roles/serializers.py:35` (marked `read_only`) and `backend/roles/views.py:56` (`serializer.save(slug=slug, is_system_role=False)` hardcodes False). |
| 4 | **Permission Delegation Ceiling Enforced** | **CONFIRMED** | `backend/roles/serializers.py:37-66`. `_check_permission_delegation_ceiling` validates requested permissions against the caller's active permissions. Non-owners cannot delegate permissions they do not hold. |
| 5 | **CRUD & Action Coverage** | **CONFIRMED** | PUT, PATCH, POST, and DELETE are strictly protected. No unmapped custom actions exist on `RoleViewSet`. |
| 6 | **Custom Role Management Intact** | **CONFIRMED** | Custom roles (`is_system_role=False`) can be created, edited within the caller's delegation ceiling, and deleted normally. |

---

## 5. ROL-002 Security Audit: Direct Admin UserRole API & Mutex Safety

### 5.1 Verification Checklist

| # | Invariant | Verified Status | Evidence File & Line References |
|---|---|---|---|
| 1 | **Tenant Isolation** | **CONFIRMED** | `backend/roles/views.py:114-126`. All queries are scoped to the active tenant schema. |
| 2 | **Active Profile Requirement** | **CONFIRMED** | `backend/roles/serializers.py:159-161`. Assignment requires an existing `Profile` in the current organization. |
| 3 | **Self-Promotion Guard (POST)** | **CONFIRMED** | `backend/roles/views.py:134-135`. Callers cannot assign roles to themselves. |
| 4 | **Self-Promotion Guard (PATCH)** | **FAILED (CRITICAL)** | `backend/roles/views.py:200-209`. When `is_active: True` is supplied via PATCH, no self-promotion check is performed! |
| 5 | **Anti-Self-Deactivation Guard** | **CONFIRMED** | `backend/roles/views.py:228-229`. `_deactivate_userrole_safely` blocks users from deactivating their own active roles. |
| 6 | **Owner Assignment Guard (POST)** | **CONFIRMED** | `backend/roles/views.py:138-145`. Only active owners or superusers can assign `owner`. |
| 7 | **Owner Reactivation Guard (PATCH)** | **FAILED (CRITICAL)** | `backend/roles/views.py:200-209`. A non-owner with `change_role` can reactivate an inactive `owner` role via PATCH without owner authorization! |
| 8 | **Owner Deactivation Guard** | **CONFIRMED** | `backend/roles/views.py:232-239`. Only active owners or superusers can deactivate an owner role. |
| 9 | **Last-Owner Invariant** | **CONFIRMED** | `backend/roles/views.py:253-255`. Under `Role(slug="owner")` lock, blocks deactivation if `active_owner_count <= 1`. |
| 10 | **Deterministic Lock Ordering** | **CONFIRMED** | `backend/roles/views.py:244-245`. Lock 1: `Role(slug="owner")`, Lock 2: `UserRole`. Prevents deadlocks. |
| 11 | **Savepoint Rollback on Mismatch** | **CONFIRMED** | `backend/roles/views.py:247-248`. Stale role classification under lock raises `ValidationError`, triggering `ROLLBACK TO SAVEPOINT`. |
| 12 | **Duplicate Assignment Race Recovery** | **CONFIRMED** | `backend/roles/views.py:176-191`. Catches `IntegrityError`, verifies PostgreSQL constraint `roles_userrole_user_id_role_id_uniq`, and reactivates atomically. |
| 13 | **Strict Transactional Audit Logging** | **CONFIRMED** | `backend/roles/views.py:275-290`. Audit records are written inside the active transaction block; audit failure triggers total mutation rollback. |
| 14 | **Identity Immutability** | **CONFIRMED** | `backend/roles/serializers.py:129-140`. Updating `user_id` or `role_id` on an existing `UserRole` raises `ValidationError`. |
| 15 | **No Global Account Deactivation** | **CONFIRMED** | Revoking or deactivating a role only alters `UserRole.is_active` within the tenant schema; `User.is_active` is never altered. |

---

## 6. Concurrency Verification & Detailed Scenario Classification

The audit conducted an exhaustive inspection of the concurrency scenarios implemented in `backend/roles/tests_batch2_suite.py`.

### 6.1 Scenario Classification Matrix

| Scenario ID | Test Method Name | Concurrency Classification | Technical Description & Assessment |
|---|---|---|---|
| **TEST-B2-CONC-01** | `test_b2_conc_01_owner_deactivation_nested_savepoint_safety` | **Sequential transaction simulation** | Executes a single PATCH request inside a nested `with transaction.atomic():` block on a single database connection. Asserts that locks are released upon transaction rollback. Does not execute concurrent threads. |
| **TEST-B2-CONC-02** | `test_b2_conc_02_stale_instance_classification_raises_and_rolls_back` | **Sequential transaction simulation** | Directly modifies the underlying database row, sets up a mock instance with a stale role attribute, and executes `_deactivate_userrole_safely`. Asserts `ValidationError` is raised. Does not test competing concurrent transactions. |
| **TEST-B2-ROL-19** | `test_b2_rol_19_duplicate_role_assignment_reactivation` | **Sequential transaction simulation** | Sends two sequential HTTP POST requests (first reactivates inactive role, second returns 400 for active role). The `except IntegrityError:` race handler in `perform_create` is never triggered by parallel threads. |
| **TEST-B2-ROL-20** | `test_b2_rol_20_last_owner_deactivation_blocked` | **Sequential transaction simulation** | Sets the database state to a single active owner and asserts that a PATCH deactivation returns HTTP 400 Bad Request. Does not test two concurrent transactions attempting to deactivate two different owners simultaneously. |

### 6.2 Architectural Concurrency Analysis (Code-Level)
Although the tests are sequential simulations, a static analysis of the PostgreSQL locking semantics in `backend/roles/views.py` reveals:
1. **Owner Mutex Serialization:** In `_deactivate_userrole_safely`, acquiring `Role.objects.select_for_update().get(slug="owner")` before checking `active_owner_count` guarantees that two competing deactivations cannot both read `active_owner_count == 2`. The second transaction blocks on the `Role` row lock until the first commits, at which point it reads `active_owner_count == 1` and fails with HTTP 400.
2. **Deadlock Elimination:** Deactivation of an owner acquires `Role(slug="owner")` then `UserRole`. Creation or reactivation in `perform_create` only acquires `UserRole` (or none). Because `perform_create` never requests the `Role(slug="owner")` row lock, no circular lock dependency ($A \rightarrow B$ and $B \rightarrow A$) can form.
3. **Savepoint Isolation:** When `perform_create` encounters a duplicate key collision on `roles_userrole_user_id_role_id_uniq`, the failure occurs within an inner `transaction.atomic()` savepoint. The rollback cleans the failed PostgreSQL transaction state without aborting the outer HTTP transaction.

---

## 7. Test Evidence & Suite Execution Audit

The three test suites were executed directly against the local PostgreSQL test database using the project virtual environment (`backend/.venv/Scripts/python.exe`).

### 7.1 Automated Execution Scorecard

```
========================================================================================
                          POST-IMPLEMENTATION TEST SCORECARD
========================================================================================
Suite Name                      Test File Path                   Tests  Passed  Time (s)
----------------------------------------------------------------------------------------
Batch 2 Suite                   roles.tests_batch2_suite          48     48     113.475s
Batch 1 Regression Suite        accounts.tests_batch1_suite       17     17      69.397s
Permission Cache Suite          roles.tests_permission_cache      10     10     451.155s
----------------------------------------------------------------------------------------
TOTALS                                                            75     75     634.027s
========================================================================================
```

### 7.2 Test Assertion Rigor & Quality Assessment
Inspection of all 48 test methods in `backend/roles/tests_batch2_suite.py` verified that tests do not merely assert HTTP 200/201/400 status codes:
- **`TEST-B2-DB-01` to `07`:** Explicitly assert that inactive roles are excluded from `MeView`, `CalendarEventViewSet`, `attendance.is_owner`, `timetable.is_owner`, `question_bank.is_owner`, `question_bank.paper_services.holders_of`, and `billing.tasks.send_billing_alerts`.
- **`TEST-B2-ROL-01` & `02`:** Explicitly assert that system role permissions and metadata cannot be mutated, raising HTTP 403 `PermissionDenied`.
- **`TEST-B2-ROL-03`:** Explicitly asserts that system role deletion raises HTTP 400 `ValidationError`.
- **`TEST-B2-ROL-15`:** Explicitly asserts that permission delegation beyond the caller's active permissions raises HTTP 400 with a detailed error listing the unauthorized codenames.
- **`TEST-B2-ROL-16`:** Asserts that an exception in `AuditLog.objects.create` triggers a full database rollback, preventing role assignment without an audit trail.
- **`TEST-B2-AUTH-01` to `08`:** Mock Redis failures, network outages, stale cache recovery, and assert that PostgreSQL is strictly authoritative and request memoization costs zero duplicate queries.

---

## 8. Detailed Findings & Vulnerability Classification

### 8.1 Confirmed Vulnerabilities (Security Blockers)

#### **VULN-B2-01: Privilege Escalation & Self-Promotion via `PATCH /api/roles/user-roles/{id}/`**
- **Severity:** High (CVSS 8.5)
- **Affected Component:** `backend/roles/views.py`, lines 200–209 (`UserRoleViewSet.perform_update`)
- **Vulnerability Description:**  
  In `UserRoleViewSet`, the `perform_create` method (lines 133–145) rigorously enforces:
  1. Anti-Self-Promotion: `if not request_user.is_superuser and request_user.id == target_user.id: raise PermissionDenied`
  2. Owner Role Protection: `if role.slug == "owner": require caller to be owner or superuser`
  
  However, in `perform_update` (lines 200–209):
  ```python
  elif is_active_requested is True:
      with transaction.atomic():
          user_role.is_active = True
          user_role.save(update_fields=["is_active"])
          self._log_rbac_strict("user_role_updated", user_role.id, {
              "user_id": str(user_role.user_id),
              "role_slug": user_role.role.slug,
              "is_active": True,
          })
          serializer.instance = user_role
  ```
  When a user with `change_role` permission submits `PATCH /api/roles/user-roles/{id}/` with `{"is_active": true}`:
  - **No Anti-Self-Promotion Check:** A staff administrator who holds `change_role` can reactivate their own deactivated roles.
  - **No Owner Protection Check:** A non-owner administrator who holds `change_role` can reactivate an inactive `owner` assignment on any user (or on themselves if they previously held the role), elevating an account to full institution ownership without the authorization of an existing owner or superuser.
  - **Missing Concurrency Lock:** Reactivation via `perform_update` does not acquire a `select_for_update()` row lock.
- **Exploit Scenario:**  
  1. An institution owner terminates or revokes another owner's role, leaving an inactive `UserRole(role__slug="owner", is_active=False)`.
  2. A rogue employee with `change_role` permission issues `PATCH /api/roles/user-roles/<target_ur_id>/` with payload `{"is_active": true}`.
  3. The inactive owner role is reactivated immediately, granting full institution ownership.
- **Remediation Specification (Required Before Deployment):**  
  In `UserRoleViewSet.perform_update`, when `is_active_requested is True`, enforce the exact same guards as `perform_create` and `_deactivate_userrole_safely`:
  ```python
  elif is_active_requested is True:
      request_user = self.request.user
      # Anti-Self-Promotion Guard
      if not getattr(request_user, "is_superuser", False) and request_user.id == user_role.user_id:
          raise PermissionDenied("Users cannot activate roles for themselves.")

      # Owner Protection Guard
      if user_role.role.slug == "owner":
          from roles.cache import OWNER, role_permissions
          caller_granted = role_permissions(self.request)
          is_owner = (OWNER in caller_granted) or UserRole.objects.filter(
              user=request_user, role__slug="owner", is_active=True
          ).exists()
          if not getattr(request_user, "is_superuser", False) and not is_owner:
              raise PermissionDenied("Only current institution owners or platform superusers may activate an Owner role.")

      with transaction.atomic():
          locked_ur = UserRole.objects.select_for_update().get(id=user_role.id)
          locked_ur.is_active = True
          locked_ur.save(update_fields=["is_active"])
          self._log_rbac_strict("user_role_reactivated", locked_ur.id, {
              "user_id": str(locked_ur.user_id),
              "role_slug": locked_ur.role.slug,
              "is_active": True,
          })
          serializer.instance = locked_ur
  ```

---

### 8.2 Potential Vulnerabilities (Medium / Low Risk)

#### **POT-B2-01: Unfiltered PUT / Full Replacement Request on UserRole**
- **Severity:** Medium (CVSS 5.3)
- **Affected Component:** `backend/roles/views.py`, lines 211–217 (`UserRoleViewSet.perform_update`)
- **Description:**  
  In `perform_update`, if `is_active_requested` is not explicitly boolean (e.g. an empty PUT request or updating an unmanaged field), the code falls through to:
  ```python
  else:
      with transaction.atomic():
          updated_ur = serializer.save()
          self._log_rbac_strict("user_role_updated", updated_ur.id, ...)
  ```
  While `UserRoleAdminSerializer.validate` blocks changes to `user_id` and `role_id`, allowing arbitrary PUT requests without an explicit action definition is undesirable for a security-critical RBAC model.
- **Recommendation:** Restrict `UserRoleViewSet.http_method_names` to `['get', 'post', 'patch', 'delete', 'head', 'options']` to explicitly disallow full `PUT` replacement.

---

### 8.3 Informational Findings (Non-Blocking)

#### **INFO-B2-01: Sequential Concurrency Testing**
- **Severity:** Informational
- **Affected Component:** `backend/roles/tests_batch2_suite.py`, lines 580–625
- **Description:**  
  As detailed in Section 6, the test suite verifies concurrency guards using sequential execution and transaction mock injection rather than spawning parallel OS threads with multiple database connections.
- **Recommendation:** In a future testing phase, implement a multithreaded test case using `concurrent.futures.ThreadPoolExecutor` with independent `django.db.connections['default']` connections to stress-test row locks under high load.

#### **INFO-B2-02: Legacy Redis Cache Invalidation Signals Retained**
- **Severity:** Informational
- **Affected Component:** `backend/roles/cache.py`, lines 93–114
- **Description:**  
  `backend/roles/cache.py` retains signal handlers that bump `f"permver:{schema}"` in Redis on model and M2M mutations. Because authorization decisions now bypass Redis completely, these signals do not affect authorization, but they do consume minor Redis resources if Redis is configured.
- **Recommendation:** Retain these signals for backward compatibility with external microservices or cache consumers.

---

## 9. Deployment Blockers & Remediation Roadmap

### 9.1 Summary of Deployment Blockers
Before Batch 2 can be authorized for production deployment, the following single blocker must be remediated:
1. **[BLOCKER 1] Patch Reactivation Authorization Bypass:**  
   Update `backend/roles/views.py:UserRoleViewSet.perform_update` to enforce anti-self-promotion, owner-role authorization, and row locking when `is_active: True` is supplied via PATCH. Add corresponding unit test assertions in `backend/roles/tests_batch2_suite.py`.

### 9.2 Post-Remediation Verification Plan
1. Apply the 15-line fix in `backend/roles/views.py`.
2. Add regression tests asserting:
   - A non-owner with `change_role` cannot reactivate an inactive owner role via PATCH (returns HTTP 403).
   - An administrator cannot reactivate their own inactive role via PATCH (returns HTTP 403).
   - An owner or superuser CAN reactivate an inactive owner role via PATCH (returns HTTP 200).
3. Re-run `backend/manage.py test roles.tests_batch2_suite accounts.tests_batch1_suite roles.tests_permission_cache`.
4. Issue final deployment signoff.

---

## 10. Audit File & Line Index

- `backend/roles/cache.py`:
  - `_from_database`: lines 32–47
  - `role_permissions`: lines 50–74
  - `forget_school_permissions`: lines 77–90
  - `_connect_signals`: lines 93–114
- `backend/roles/models.py`:
  - `ActiveUserRoleManager`: lines 35–39
  - `UserRole.objects` & `UserRole.active`: lines 62–63
- `backend/roles/permissions.py`:
  - `HasPermission.has_permission`: lines 20–51
- `backend/roles/serializers.py`:
  - `RoleSerializer`: lines 8–73
  - `_check_permission_delegation_ceiling`: lines 37–63
  - `UserRoleAdminSerializer`: lines 86–163
  - `UserRoleAdminSerializer.validate`: lines 128–163
- `backend/roles/views.py`:
  - `_is_userrole_unique_violation`: lines 14–23
  - `RoleViewSet`: lines 26–98
  - `UserRoleViewSet.perform_create`: lines 128–191
  - `UserRoleViewSet.perform_update`: lines 193–217
  - `UserRoleViewSet._deactivate_userrole_safely`: lines 224–273
  - `UserRoleViewSet._log_rbac_strict`: lines 275–289
- `backend/roles/urls.py`:
  - `UserRoleViewSet` routing: line 6
- `backend/roles/tests_batch2_suite.py`:
  - 48 test methods: lines 212–1157

---

## 11. Final Sign-Off

**Audit Status:** COMPLETE  
**Final Verdict:** **NOT READY — SECURITY BLOCKERS FOUND**  
**Lead Auditor:** Principal Django Architect, PostgreSQL Concurrency Specialist, and Application Security Auditor  
**Next Required Action:** Await user authorization for Phase 4.4.1 targeted patch remediation of `VULN-B2-01`.
