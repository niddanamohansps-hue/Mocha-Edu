# Phase 4.1.2 — Multi-Tenant Identity Lifecycle Matrix (Qualified Baseline)

**Repository:** EduSekai / School Sansar (`d:/MAIN-GIT-CLONE-REPOS/ERP`)  
**Role:** Principal Software Architect and Application Security Reviewer  
**Execution Mode:** **STRICT READ-ONLY DESIGN VALIDATION**  
**Audit Baseline:** **Phase 3.4.2 Qualified Audit Baseline + Architect Review Addendum**  
**Scope:** Identity lifecycle across public and tenant schemas (`MT-005`, `STF-001`, `ACC-001`, `ACC-002`)

---

## 1. Multi-Tenant Architectural Principles

In EduSekai's multi-tenant architecture:
1. **Public Schema (`public`):** Stores global authentication credentials (`accounts.User`), tenant definitions (`organizations.Organization`), domain mappings (`organizations.Domain`), and centralized billing/subscriptions.
2. **Tenant Schemas (`school_<id>`):** Stores school-isolated business logic, student records (`students.Student`), staff employment records (`staff.StaffMember`), academic data (`academic.*`), grading and exams (`examinations.*`), attendance, fee structures and invoices (`fees.*`), local roles and permissions (`roles.UserRole`, `roles.Role`, `roles.Permission`), and identity representations (`profiles.Profile`).
3. **Cross-Schema Decoupling:** Cross-schema references are **soft links** (stored as UUIDs or `db_constraint=False` foreign keys). Postgres cannot enforce foreign key integrity across schemas.
4. **Shared vs Isolated Identity:** An individual human being is represented by exactly **one** global `accounts.User` record, but may hold **multiple distinct contextual identities** across different tenant schools (e.g. teaching at School A, holding a parent account at School B, or taking courses at School C).
5. **Strict Cardinality Invariant:** A tenant-level lifecycle event (e.g., student deletion or staff termination) must **never cascade up to mutate or delete the global `accounts.User` record**.

---

## 2. Comprehensive Identity Lifecycle Matrix

| Event | `accounts.User` (Public) | `profiles.Profile` (Tenant) | Domain Entity (`Student` / `Staff` / `Parent`) | `roles.UserRole` (Tenant) | Related Records (Fees, Exams, Attendance) | Session & Cache Impact |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Student Enrollment** | Queried by email/username. If missing, created (`is_active=True`). If existing, reused. | Created in tenant schema with `user_id = user.id`. | `Student` created (`status="active"`), linked 1:1 to `Profile`. | Assigned role `student` (`is_active=True`). | Initial fee structure assigned; class enrollment created. | `transaction.on_commit(forget_school_permissions)`. User can log in to tenant. |
| **2. Student Graduation** | Unchanged (`is_active` remains `True`). User can still access other schools or alumni portal. | Unchanged; marked alumni/graduated if tagged. | `Student.status` updated to `"graduated"`. Record retained. | `UserRole(role="student")` updated to `is_active=False` (or switched to `alumni`). | All historical records (transcripts, certificates, past fees) permanently preserved. | `transaction.on_commit(forget_school_permissions)`. Active academic permissions revoked. |
| **3. Student Transfer (Exit School A)** | Unchanged (`is_active=True`). Global identity preserved for destination school. | Retained or archived in School A (depending on school audit policy). | `Student.status` in School A updated to `"transferred"`. | In School A, `UserRole` set to `is_active=False`. | School A fee ledger closed (dues cleared / transferred). Historical exams preserved. | School A permissions invalidated via `transaction.on_commit(forget_school_permissions)`. |
| **4. Student Transfer (Entry School B)** | Unchanged; existing `User` linked. | New `Profile` created in School B schema with `user_id = user.id`. | New `Student` record created in School B (`status="active"`). | In School B, `UserRole(role="student")` created (`is_active=True`). | New fee structure and course enrollments initialized in School B. | School B cache updated. User accesses School B seamlessly. |
| **5. Student Deletion (School A)** | **UNCHANGED.** `User.delete()` is **STRICTLY PROHIBITED**. | Deleted in School A **ONLY IF** not shared with `staff_record` or `parent_record`. | `Student` deleted in School A (only if no `PROTECT` foreign keys block it). | All `UserRole(role="student")` rows in School A deleted. | Blocked by Django's `PROTECT` if fees, loans, or gate passes exist. Catch `ProtectedError` -> HTTP 400. | School A cache invalidated post-commit. School B and School C remain 100% unaffected. |
| **6. Staff Onboarding** | Queried by email. Created if new (`is_active=True`); reused if existing instructor/parent. | Created in tenant schema with `user_id = user.id`. | `StaffMember` created (`is_active=True`, designation, department), linked 1:1 to `Profile`. | Assigned staff/teacher role(s) (`is_active=True`). | Payroll profile initialized; timetable assignments created. | `transaction.on_commit(forget_school_permissions)`. |
| **7. Staff Suspension** | Unchanged (`is_active` remains `True`). Staff may still have children in School A/B. | Retained; `is_active` flags updated if present. | `StaffMember.is_active` set to `False`. | `UserRole.objects.filter(user_id, role__slug__in=STAFF_ROLES).update(is_active=False)`. | Timetable classes reallocated. Payroll records preserved. | `transaction.on_commit(forget_school_permissions)`. In-flight staff permissions revoked. |
| **8. Staff Termination (`STF-001`)** | **UNCHANGED.** Global `User` remains active. | Retained for historical audit / payroll / compliance records. | `StaffMember.is_active = False` (and `departure_date = today`). | Deactivated according to policy (all roles if total tenant exit; staff roles only if preserving parent role). | Historical grade books, lesson plans, payroll audit logs preserved. | 1. Post-commit cache bumped (`forget_school_permissions`).<br>2. Refresh tokens blacklisted.<br>3. In-flight access tokens blocked if all roles deactivated. |
| **9. Parent Registration** | Created or reused. Single parent can have children across multiple schools. | Created in tenant schema with `user_id = user.id`. | `Parent` record created in `families` module, linked to student(s). | Assigned role `parent` (`is_active=True`). | Access to student fee invoices, attendance, and report cards granted. | `transaction.on_commit(forget_school_permissions)`. |
| **10. Password Reset / Change (`ACC-001`)** | `user.set_password(new)`. Updated atomically on `public.accounts_user`. | Unchanged. | Unchanged. | Unchanged. | Unchanged. | All outstanding refresh tokens blacklisted atomically (`_blacklist_all_refresh_tokens_for_user`). Old tokens fail refresh. |
| **11. Tenant Deactivation / Offboarding** | Global users retain accounts. If users have no other tenants, remain as platform unattached identities. | Tenant schema dropped or archived (`DROP SCHEMA school_x CASCADE` or archival export). | All tenant domain records dropped with the schema. | All tenant roles dropped with the schema. | All tenant records dropped with the schema. | Redis tenant caches purged (`permver:school_x`, etc.). |

---

## 3. Strict Lifecycle Rules & Invariants

### 3.1 Student Creation Rules
1. Check `accounts.User` in the public schema by unique email or username.
2. If found, link the existing `user.id` to the new tenant `Profile`. If not found, provision a new `accounts.User` with a secure randomized temporary password or activation invitation.
3. Instantiate `profiles.Profile` within the active tenant schema.
4. Instantiate `students.Student` within the active tenant schema, establishing the 1:1 relation to `Profile`.
5. Create `roles.UserRole` for role `"student"` with `is_active=True`.
6. Call `roles.cache.forget_school_permissions(schema)` via `transaction.on_commit()`.

### 3.2 Student Deletion Rules (`MT-005` Architectural Fix)
1. **Source Correction:** In `backend/students/views.py` (`StudentDetailView.delete:380-385`), permanently excise:
   ```python
   # DELETED CODE - MUST NEVER BE EXECUTED:
   # if not UserRole.objects.filter(user__id=user_id).exists():
   #     try:
   #         User.objects.get(id=user_id).delete()
   #     except User.DoesNotExist:
   #         pass
   ```
2. **Referential Integrity Enforcement:**
   - Attempting to delete a `Student` who has existing invoices (`fees.StudentFee`), ledger payments (`fees.Payment`), gate logs (`front_office.GatePass`), transport manifests, or issued certificates MUST raise `django.db.models.ProtectedError` and return HTTP 400 Bad Request to the caller.
   - Deletion of an academic record is only permissible if the student was enrolled in error without historical financial/academic transactions.
3. **Profile Safety Guard:**
   - Check if `profile` has reverse relationships to other tenant domain records:
     ```python
     if profile and not hasattr(profile, "staff_record") and not hasattr(profile, "parent_record"):
         profile.delete()
     ```
   - If the user is also a parent or staff member sharing that profile, `profile` is retained.
4. **Tenant-Local Scope:**
   - Deleting a student strictly deletes `Student`, `Profile` (if unshared), and `UserRole(role="student")` rows **within the tenant schema**.
   - Under no circumstances does a tenant-level delete query execute on `accounts.User` in the `public` schema.

### 3.3 Student Transfer Between Schools
1. The student is not deleted from School A if historical audit compliance is required. Instead, `Student.status` is set to `"transferred"`.
2. School A sets `UserRole.is_active = False` for the student's role in School A, immediately revoking access to School A's portals and data.
3. School B executes standard enrollment: it resolves the existing global `User` by email, creates a local `Profile` and `Student` in School B, and provisions active `UserRole` in School B.
4. The user logs in with the exact same credentials, and the tenant context routes them to School B.

### 3.4 User Record Creation Rules
1. `accounts.User` represents a real-world human identity and primary authentication credential.
2. User creation occurs either through:
   - Self-registration / onboarding invitation (public or tenant gateway).
   - Administrative provisioning by tenant staff or superusers.
3. Email must be normalized (lowercase) and unique across `accounts.User`.
4. `is_active` defaults to `True`.

### 3.5 User Record Deactivation Rules
1. **Tenant-Local Deactivation:**
   - When a user is suspended, terminated, or expelled from a specific school, only their tenant `UserRole.is_active` and domain record (`StaffMember.is_active`, `Student.status`) are modified.
   - Global `accounts.User.is_active` remains `True`.
2. **Platform-Wide Global Deactivation:**
   - Global deactivation (`accounts.User.is_active = False`) is strictly a **Platform Superuser Action** executed in the public schema (e.g. for global terms-of-service violations, fraud, or global legal holds).
   - When `accounts.User.is_active = False`, `TenantUsernameBackend` and `JWTCookieAuthentication` reject logins across **all** schools immediately.

### 3.6 User Record Deletion Rules (Decoupled Orphan Policy)
1. **Zero Tenant Deletion Authority:** No tenant administrator, view, or serializer may delete an `accounts.User` record.
2. **Signal Safety:** `accounts.signals.cleanup_user_tenant_data` remains active as a defensive safeguard for when platform superusers delete a test or GDPR-erased account from the public admin. However, application views must never trigger it.
3. **Independent Orphan Retention Policy:**
   - As noted in the Principal Architect Review, a 30-day orphan cleanup grace period is a new business policy and must not be implemented as an ad-hoc side effect of fixing `MT-005`.
   - Fixing `MT-005` strictly terminates the cross-schema delete call. Unattached users remain safely in `public.accounts_user`. A dedicated future platform maintenance command will govern unattached user lifecycles under explicit institutional policy.

---

## 4. Cross-Schema Lifecycle Architecture Diagram

```
+-------------------------------------------------------------------------------+
|                             PUBLIC SCHEMA (public)                            |
|                                                                               |
|   +-----------------------------------------------------------------------+   |
|   |                         accounts.User                                 |   |
|   |   id: uuid-1234                                                       |   |
|   |   email: john.doe@example.com                                         |   |
|   |   is_active: True                                                     |   |
|   +-------------------+-------------------------------+-------------------+   |
+-----------------------|-------------------------------|-----------------------+
                        | (Soft link: user_id)          | (Soft link: user_id)
                        v                               v
+------------------------------------+  +------------------------------------+
|      TENANT SCHEMA: school_a       |  |      TENANT SCHEMA: school_b       |
|                                    |  |                                    |
|  profiles.Profile                  |  |  profiles.Profile                  |
|    id: prof-aaa                    |  |    id: prof-bbb                    |
|    user_id: uuid-1234              |  |    user_id: uuid-1234              |
|                                    |  |                                    |
|  staff.StaffMember                 |  |  students.Student                  |
|    id: stf-aaa                     |  |    id: stu-bbb                     |
|    profile: prof-aaa               |  |    profile: prof-bbb               |
|    is_active: False (TERMINATED)   |  |    status: 'active' (ENROLLED)     |
|                                    |  |                                    |
|  roles.UserRole                    |  |  roles.UserRole                    |
|    user_id: uuid-1234              |  |    user_id: uuid-1234              |
|    role: 'staff'                   |  |    role: 'student'                 |
|    is_active: False                |  |    is_active: True                 |
|                                    |  |                                    |
|  >>> ACCESS TO SCHOOL_A: DENIED <<<|  |  >>> ACCESS TO SCHOOL_B: ALLOWED <<|
+------------------------------------+  +------------------------------------+
```
