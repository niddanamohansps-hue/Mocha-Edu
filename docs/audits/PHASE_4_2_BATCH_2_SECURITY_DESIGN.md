# Phase 4.2 — Batch 2: Centralized RBAC Core & System Role Protection
## Security Architecture & Technical Design Document

**Repository:** `d:/MAIN-GIT-CLONE-REPOS/ERP`  
**System:** EduSekai / School Sansar  
**Framework:** Django REST Framework, PostgreSQL schema-based multi-tenancy (`django-tenants`), SimpleJWT, Redis  
**Role:** Principal Software Architect, Django Security Engineer, Multi-Tenant SaaS Auditor  
**Execution Mode:** STRICT READ-ONLY PLANNING AND DESIGN VALIDATION  
**Audit Baseline:** Phase 3.4.2 Qualified Audit Baseline (62 Canonical Findings, 9 Historical Aliases, 71 Tracked Identifiers)  
**Status:** **DESIGN GAP RESOLUTION COMPLETE — READY WITH CONDITIONS**  
**Date:** 2026-11-15  

---

## 1. Executive Summary & Batch 2 Scope Reconciliation

### 1.1 Objective
Following the completion and formal closure of Batch 1 (`STF-001`, `MT-005`, `ACC-001`, `ACC-002`), this security design prepares **Batch 2** for controlled, regression-free implementation.

Batch 1 established foundational tenant-scoped access revocation, public/tenant identity decoupling, atomic credential blacklisting, and timing-safe authentication. Batch 2 builds directly upon this baseline by hardening the centralized Role-Based Access Control (RBAC) core, eliminating lingering active-role query bypasses across the application, locking foundational system roles against unauthorized API modification, and establishing an auditable administrative `UserRole` management API.

### 1.2 Canonical Finding Reconciliation & Scope Discrepancy Note

> [!IMPORTANT]
> **Authoritative Scope Reconciliation Notice:**  
> In the Phase 4.2 kickoff instruction, the header was styled `# PHASE 4.2 — BATCH 2: SESSION & TRANSPORT HARDENING`. However, the findings table in Section 3 of that instruction explicitly specified `DB-001`, `ROL-001`, and `ROL-002`.
> 
> Cross-referencing against the three authoritative master planning documents (`PHASE_4_IMPLEMENTATION_BATCHES.md:78-107`, `PHASE_4_REMEDIATION_MASTER_PLAN.md:52,58,72`, and `PHASE_4_RISK_AND_DEPENDENCY_MATRIX.md:26,32,46`) confirms that:
> - **Batch 2 Canonical Title:** **Centralized RBAC Core & System Role Protection**
> - **Batch 2 Canonical Scope:** Exactly three findings:
>   1. **`DB-001`** [High / P1 — Confirmed Source Defect]: Inactive UserRole Retains Permissions via Role Cache & Direct Queries
>   2. **`ROL-001`** [High / P1 — Confirmed Source Defect]: System Roles Permit Permission Mutation via API
>   3. **`ROL-002`** [Medium / P2 — Administrative Gap]: Missing Direct Administrative UserRole Management and Audit API
> 
> The subtitle "Session & Transport Hardening" in the instruction header is an acknowledged naming artifact; in the master roadmap, session hardening (CSRF, ambient cookies) is Batch 3, and transport domain validation is Batch 10. The table below represents the authoritative Batch 2 scope.

| Finding ID | Priority | Classification | Canonical Title | Historical Aliases Resolved | Primary Affected Modules |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **`DB-001`** | **P1** | Confirmed Source Defect | Inactive UserRole Retains Permissions via Role Cache and Direct ORM Queries | `MT-001`, `R-001`, `INV-001`, `LIB-001`, `PAY-001`, `QB-001`, `TT-001`, `TR-001` | `roles`, `accounts`, `academics`, `attendance`, `timetable`, `question_bank`, `billing` |
| **`ROL-001`** | **P1** | Confirmed Source Defect | System Roles Permit Permission Mutation via API | None | `roles` (`RoleViewSet`) |
| **`ROL-002`** | **P2** | Administrative Gap | Missing Direct Administrative UserRole Management and Audit API | None | `roles` (`UserRoleViewSet`, `serializers`, `urls`) |

---

## 2. Root-Cause Analysis by Finding

### 2.1 DB-001 — Inactive UserRole Retains Permissions via Query Bypasses

#### 1. The Core Defect
In Django-based multi-tenancy, a user's permissions within a tenant schema are mediated by `roles.UserRole`. Each `UserRole` contains an `is_active` boolean field (default `True`). When an employee is suspended, a student is transferred, or a role is revoked, `UserRole.is_active` is set to `False`.

While Batch 1 fixed the Redis permission cache fallback query in [`backend/roles/cache.py:_from_database`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/cache.py) and the authentication membership check in [`backend/accounts/tenant_access.py:is_tenant_member`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/tenant_access.py), a deep repository-wide inspection revealed seven additional critical code paths that continue to query `UserRole.objects` **without filtering `is_active=True`**:

1. **`accounts.views.MeView.get` ([`backend/accounts/views.py:161`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/accounts/views.py)):**
   ```python
   # CURRENT CODE (DEFECTIVE):
   role_objects = UserRole.objects.filter(user=user).select_related("role")
   role_slugs = [ur.role.slug for ur in role_objects]
   data["roles"] = role_slugs
   ```
   **Security Impact:** Deactivated roles are reported back to the frontend in the current session profile (`data["roles"]` and `data["active_role"]`). The frontend displays administrative controls, pickers, and navigation items for deactivated roles.
2. **`academics.views.CalendarEventViewSet.get_queryset` ([`backend/academics/views.py:329-333`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/academics/views.py)):**
   ```python
   # CURRENT CODE (DEFECTIVE):
   user_roles = list(UserRole.objects.filter(user=user).select_related("role"))
   has_manage = any(
       ur.role.slug == "owner" or ur.role.permissions.filter(codename="manage_calendar_events").exists()
       for ur in user_roles
   )
   ```
   **Security Impact:** Deactivated staff or instructors continue to be classified as managers, exposing unpublished draft events and private academic calendar items.
3. **`attendance.services.is_owner` ([`backend/attendance/services.py:92`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/attendance/services.py)):**
   ```python
   # CURRENT CODE (DEFECTIVE):
   return UserRole.objects.filter(user=request.user, role__slug="owner").exists()
   ```
   **Security Impact:** A deactivated owner role evaluates to `True`, bypassing attendance section scoping.
4. **`timetable.services.is_owner` ([`backend/timetable/services.py:53`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/timetable/services.py)):**
   ```python
   # CURRENT CODE (DEFECTIVE):
   return UserRole.objects.filter(user=request.user, role__slug="owner").exists()
   ```
   **Security Impact:** A deactivated owner role evaluates to `True`, allowing unauthorized timetable modifications across all sections.
5. **`question_bank.services.is_owner` ([`backend/question_bank/services.py:44`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/services.py)):**
   ```python
   # CURRENT CODE (DEFECTIVE):
   return bool(getattr(user, "is_superuser", False)) or UserRole.objects.filter(user=user, role__slug="owner").exists()
   ```
   **Security Impact:** Deactivated owner retains full visibility and editing rights over confidential examination question banks.
6. **`question_bank.paper_services.holders_of` ([`backend/question_bank/paper_services.py:16-20`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/question_bank/paper_services.py)):**
   ```python
   # CURRENT CODE (DEFECTIVE):
   ids = set(UserRole.objects.filter(
       Q(role__slug="owner") | Q(role__permissions__codename=codename)
   ).values_list("user_id", flat=True))
   ```
   **Security Impact:** Users with deactivated roles are included in confidential workflow distributions, notifications, and examination paper approval chains.
7. **`billing.tasks.billing_security_guard` ([`backend/billing/tasks.py:46`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/billing/tasks.py)):**
   ```python
   # CURRENT CODE (DEFECTIVE):
   owners = list(UserRole.objects.filter(role__slug="owner").values_list("user_id", flat=True))
   ```
   **Security Impact:** Billing alerts, invoice notices, and sensitive financial reports are routed to users whose owner role has been deactivated.

---

### 2.2 ROL-001 — System Roles Permit Permission Mutation via API

#### 1. The Core Defect
Source inspection of [`backend/roles/views.py:RoleViewSet`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/views.py) lines 63-79 revealed:
```python
    def perform_update(self, serializer):
        role = self.get_object()
        # Prevent renaming system roles (slug is read-only anyway)
        # But we allow changing permissions for system roles!
        updated_role = serializer.save()
        log_action(
            self.request,
            action="role_updated",
            model_name="Role",
            object_id=updated_role.id,
            changes={
                "name": updated_role.name,
                "permissions": list(
                    updated_role.permissions.values_list("codename", flat=True)
                ),
            },
        )
```
The developer comment explicitly noted: *"But we allow changing permissions for system roles!"*

#### 2. Security Impact
System roles (`owner`, `admin`, `teacher`, `student`, `parent`, `staff`) represent the immutable security foundation of the ERP. Because `RoleViewSet.perform_update` permits changing permissions on system roles:
1. An administrator can strip essential permissions from `teacher` or `admin`, causing institutional denial-of-service.
2. A compromised account with `change_role` can attach arbitrary high-privilege permissions (e.g. `delete_student`, `manage_fees`, `process_refund`) to the unprivileged `student` or `parent` system roles, creating widespread privilege escalation.
3. System roles are shared archetypes across tenant operations; mutating their permission matrix corrupts role-based access assumptions across the entire tenant schema.

---

### 2.3 ROL-002 — Missing Administrative UserRole Management and Audit API

#### 1. The Core Defect
Source inspection of [`backend/roles/urls.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/urls.py) and [`backend/roles/views.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/views.py) confirms:
- The `roles` router registers only `RoleViewSet` (at `r""`) and `PermissionListView` (at `permissions/`).
- There is **zero API endpoint** exposing `UserRole` for administrative inspection, assignment, or deactivation.
- `UserRoleSerializer` in [`backend/roles/serializers.py:37-42`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/serializers.py) is a read-only stub with no writable `user` or `role` fields.

#### 2. Architectural Gap & Operational Workarounds
Currently, `UserRole` rows are only created as side effects during:
- Tenant onboarding (`accounts/provisioning.py`)
- Student enrollment (`students/serializers.py`)
- Staff onboarding (`staff/serializers.py`)
- Instructor onboarding (`staff/views.py`)

If an administrator needs to:
1. Assign a custom role (e.g. "Examination Incharge", "Lab Assistant", "Bus Coordinator") to an existing staff member;
2. Deactivate a role temporarily without firing employment termination;
3. Audit who holds which roles across the school;
there is no API route. Administrators are forced to manipulate database records manually or abuse side-effect endpoints, with zero audit logging.

---

## 3. Proposed Remediation Architecture

```
                                      TENANT BOUNDARY
┌───────────────────────────────────────────────────────────────────────────────────────┐
│                                                                                       │
│   HTTP Request (Tenant Host: school-a.edusekai.test)                                  │
│         │                                                                             │
│         ▼                                                                             │
│   ┌───────────────────────────────────────────────────────────────────────────────┐   │
│   │                         RoleViewSet & UserRoleViewSet                         │   │
│   │                                                                               │   │
│   │  [ ROL-001 Guard ]                                                           │   │
│   │  if role.is_system_role:                                                      │   │
│   │      raise PermissionDenied("System roles cannot be modified via API.")       │   │
│   │                                                                               │   │
│   │  [ Gap B Delegation Ceiling Guard ]                                           │   │
│   │  caller_codenames = role_permissions(request)                                 │   │
│   │  if requested_permissions - caller_codenames:                                 │   │
│   │      raise ValidationError("Cannot delegate permissions caller lacks.")       │   │
│   │                                                                               │   │
│   │  [ ROL-002 API (/api/roles/user-roles/) ]                                     │   │
│   │  - Permissions: view_role (GET), change_role (POST/PUT/PATCH/DELETE)          │   │
│   │  - Gap A Immutability: user_id and role_id strictly immutable on update       │   │
│   │  - Anti-Self-Promotion: caller cannot assign roles to own user_id             │   │
│   │  - Anti-Self-Deactivation: caller cannot deactivate own active role           │   │
│   │  - Anti-Owner-Modification: non-owner cannot assign/deactivate owner role     │   │
│   │  - Duplicate Assignment: reactivate inactive UserRole; reject active 400      │   │
│   │  - Gap C Atomic Audit: log_rbac_action_strict inside transaction.atomic       │   │
│   └───────────────────────────────────────────────────────────────────────────────┘   │
│         │                                                                             │
│         ▼                                                                             │
│   ┌───────────────────────────────────────────────────────────────────────────────┐   │
│   │            Post-Commit Cache Invalidation & Gap D Resilient Recovery          │   │
│   │  - Signals dispatch forget_school_permissions via transaction.on_commit       │   │
│   │  - role_permissions(request) filters cached permissions by live active slugs  │   │
│   │    (_active_role_slugs from tenant check): eliminates stale recovery bugs     │   │
│   └───────────────────────────────────────────────────────────────────────────────┘   │
│         │                                                                             │
│         ▼                                                                             │
│   ┌───────────────────────────────────────────────────────────────────────────────┐   │
│   │                     DB-001 Centralized Query Filtering                        │   │
│   │                                                                               │   │
│   │  ActiveUserRoleManager: UserRole.active.filter(...) / .filter(is_active=True) │   │
│   │  Applied across: MeView, CalendarEvent, is_owner (Attendance/Timetable/QB),  │   │
│   │  holders_of, Billing tasks                                                    │   │
│   └───────────────────────────────────────────────────────────────────────────────┘   │
│                                                                                       │
└───────────────────────────────────────────────────────────────────────────────────────┘
```

### 3.1 DB-001 Remediation Design: Active-Role Manager & Centralized Filtering

#### 1. Model-Level Active Manager
In [`backend/roles/models.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/models.py), introduce an `ActiveUserRoleManager` alongside the standard manager:
```python
class ActiveUserRoleManager(models.Manager):
    """Filters strictly active UserRole rows."""
    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)

class UserRole(models.Model):
    ...
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()          # Unfiltered default manager (preserves admin & audit queries)
    active = ActiveUserRoleManager()    # Explicit active manager for business queries
```

#### 2. Query Remediation Across All Affected Files
Every location identified in Section 2.1 will be updated to filter `is_active=True`:
- **`backend/accounts/views.py:MeView.get`**:
  ```python
  role_objects = UserRole.objects.filter(user=user, is_active=True).select_related("role")
  ```
- **`backend/academics/views.py:CalendarEventViewSet.get_queryset`**:
  ```python
  user_roles = list(UserRole.objects.filter(user=user, is_active=True).select_related("role"))
  ```
- **`backend/attendance/services.py:is_owner`**:
  ```python
  return UserRole.objects.filter(user=request.user, role__slug="owner", is_active=True).exists()
  ```
- **`backend/timetable/services.py:is_owner`**:
  ```python
  return UserRole.objects.filter(user=request.user, role__slug="owner", is_active=True).exists()
  ```
- **`backend/question_bank/services.py:is_owner`**:
  ```python
  return bool(getattr(user, "is_superuser", False)) or UserRole.objects.filter(user=user, role__slug="owner", is_active=True).exists()
  ```
- **`backend/question_bank/paper_services.py:holders_of`**:
  ```python
  ids = set(UserRole.objects.filter(
      Q(role__slug="owner") | Q(role__permissions__codename=codename),
      is_active=True
  ).values_list("user_id", flat=True))
  ```
- **`backend/billing/tasks.py`**:
  ```python
  owners = list(UserRole.objects.filter(role__slug="owner", is_active=True).values_list("user_id", flat=True))
  ```

---

### 3.2 ROL-001 Remediation Design: System Role Immutability & Custom Role Delegation Ceiling

#### 1. Enforcing Immutability at ViewSet & Serializer Boundaries
In [`backend/roles/views.py:RoleViewSet`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/views.py):
```python
    def perform_update(self, serializer):
        role = self.get_object()
        if role.is_system_role:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("System roles cannot be modified via API.")
        
        updated_role = serializer.save()
        log_action(
            self.request,
            action="role_updated",
            model_name="Role",
            object_id=updated_role.id,
            changes={
                "name": updated_role.name,
                "permissions": list(
                    updated_role.permissions.values_list("codename", flat=True)
                ),
            },
        )
```
In [`backend/roles/serializers.py:RoleSerializer`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/serializers.py):
```python
    def validate(self, attrs):
        if self.instance and self.instance.is_system_role:
            raise serializers.ValidationError("System roles are immutable and cannot be updated.")
        return attrs
```

#### 2. Critical Gap B: Custom Role Permission Delegation Ceiling
In [`backend/roles/serializers.py:RoleSerializer`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/serializers.py), prevent administrators from delegating permissions they do not hold:
```python
    def validate_permissions(self, permissions):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError("Authentication required.")
        
        user = request.user
        if user.is_superuser:
            return permissions
            
        from roles.cache import OWNER, role_permissions
        granted = role_permissions(request)
        
        # Tenant Owner holds all permissions
        if OWNER in granted or any(ur.role.slug == OWNER for ur in user.user_roles.filter(is_active=True)):
            return permissions
            
        caller_codenames = {code for codes in granted.values() for code in codes}
        requested_codenames = {p.codename for p in permissions}
        unauthorized = requested_codenames - caller_codenames
        
        if unauthorized:
            raise serializers.ValidationError(
                f"Permission delegation ceiling exceeded. You cannot grant permissions you do not hold: "
                f"{', '.join(sorted(unauthorized))}"
            )
        return permissions
```

#### 3. System Role Creation Protection
In `RoleViewSet.perform_create`:
`is_system_role=False` is hardcoded upon creation, preventing malicious callers from setting `is_system_role: true`. Slugs matching reserved system role names (`owner`, `admin`, `teacher`, `student`, `parent`, `staff`) are rejected.

---

### 3.3 ROL-002 Remediation Design: Administrative UserRole Management & Audit API

#### 1. `UserRoleAdminSerializer` with Gap A Immutability & Gap E Profile Validation
In [`backend/roles/serializers.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/serializers.py):
```python
class UserRoleAdminSerializer(serializers.ModelSerializer):
    role = RoleSerializer(read_only=True)
    role_id = serializers.PrimaryKeyRelatedField(
        queryset=Role.objects.all(), source="role", write_only=True
    )
    user_id = serializers.UUIDField(write_only=True)
    user_details = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = UserRole
        fields = [
            "id",
            "user_id",
            "role_id",
            "role",
            "is_active",
            "created_at",
            "user_details",
        ]
        read_only_fields = ["id", "created_at"]

    def get_user_details(self, obj):
        from profiles.models import Profile
        profile = Profile.objects.filter(user_id=obj.user_id).first()
        if profile:
            return {
                "user_id": str(obj.user_id),
                "first_name": profile.first_name,
                "last_name": profile.last_name,
                "local_username": profile.local_username,
            }
        return {"user_id": str(obj.user_id), "first_name": "Unknown", "last_name": "User"}

    def validate(self, attrs):
        # Critical Gap A: Immutable Identity and Role on Update
        if self.instance is not None:
            if "role_id" in self.initial_data or "role" in attrs:
                raise serializers.ValidationError({"role_id": "Role cannot be modified on an existing UserRole. Revoke and create a new assignment."})
            if "user_id" in self.initial_data or "user" in attrs:
                raise serializers.ValidationError({"user_id": "User cannot be modified on an existing UserRole. Revoke and create a new assignment."})
            return attrs

        # Critical Gap E: Profile and Active User Validation on Creation
        user_id = attrs.get("user_id")
        from accounts.models import User
        from profiles.models import Profile

        user = User.objects.filter(id=user_id).first()
        if not user:
            raise serializers.ValidationError({"user_id": "Target user does not exist."})
        if not user.is_active:
            raise serializers.ValidationError({"user_id": "Target user account is globally deactivated."})

        profile = Profile.objects.filter(user_id=user_id).first()
        if not profile:
            raise serializers.ValidationError({"user_id": "Target user does not have a profile in this organization."})

        attrs["user"] = user
        return attrs
```

#### 2. `UserRoleViewSet` with Anti-Self-Deactivation & Atomic Audit Persistence
In [`backend/roles/views.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/views.py):
```python
class UserRoleViewSet(viewsets.ModelViewSet):
    """
    Administrative API for listing, assigning, deactivating, and revoking user roles within the current tenant.
    """
    serializer_class = UserRoleAdminSerializer

    def get_permissions(self):
        from rest_framework.permissions import IsAuthenticated
        from roles.permissions import HasPermission
        base_permissions = [IsAuthenticated()]
        if self.action in ["list", "retrieve"]:
            base_permissions.append(HasPermission("view_role"))
        else:
            base_permissions.append(HasPermission("change_role"))
        return base_permissions

    def get_queryset(self):
        qs = UserRole.objects.select_related("role").order_by("-created_at")
        user_id = self.request.query_params.get("user_id")
        role_slug = self.request.query_params.get("role")
        is_active = self.request.query_params.get("is_active")

        if user_id:
            qs = qs.filter(user_id=user_id)
        if role_slug:
            qs = qs.filter(role__slug=role_slug)
        if is_active in ("true", "false"):
            qs = qs.filter(is_active=(is_active == "true"))
        return qs

    def perform_create(self, serializer):
        request_user = self.request.user
        target_user = serializer.validated_data["user"]
        role = serializer.validated_data["role"]

        # Anti-Self-Promotion Guard
        if not request_user.is_superuser and request_user.id == target_user.id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Users cannot assign or elevate roles for themselves.")

        # Anti-Privilege-Escalation Guard (Owner role assignment)
        if role.slug == "owner":
            from roles.cache import OWNER, role_permissions
            caller_granted = role_permissions(self.request)
            if not request_user.is_superuser and OWNER not in caller_granted:
                from rest_framework.exceptions import PermissionDenied
                raise PermissionDenied("Only current institution owners or platform superusers may assign the Owner role.")

        # Duplicate Assignment Handling (Meta unique_together)
        existing = UserRole.objects.filter(user=target_user, role=role).first()
        if existing:
            if existing.is_active:
                from rest_framework.exceptions import ValidationError
                raise ValidationError({"detail": "User already holds this role."})
            else:
                # Reactivate inactive assignment atomically with audit logging
                with transaction.atomic():
                    existing.is_active = True
                    existing.save(update_fields=["is_active"])
                    self._log_rbac_strict("user_role_reactivated", existing.id, {
                        "user_id": str(target_user.id),
                        "role_slug": role.slug,
                        "is_active": True,
                    })
                    serializer.instance = existing
                    return

        with transaction.atomic():
            user_role = serializer.save()
            self._log_rbac_strict("user_role_assigned", user_role.id, {
                "user_id": str(user_role.user.id),
                "role_slug": user_role.role.slug,
                "is_active": user_role.is_active,
            })

    def perform_update(self, serializer):
        user_role = self.get_object()
        request_user = self.request.user
        is_active_requested = serializer.validated_data.get("is_active")

        # Anti-Self-Deactivation lockout guard
        if not request_user.is_superuser and request_user.id == user_role.user.id:
            if is_active_requested is False:
                from rest_framework.exceptions import PermissionDenied
                raise PermissionDenied("Users cannot deactivate their own active roles.")

        # Anti-Owner-Deactivation Guard (non-owners cannot deactivate owners)
        if user_role.role.slug == "owner" and is_active_requested is False:
            from roles.cache import OWNER, role_permissions
            caller_granted = role_permissions(self.request)
            if not request_user.is_superuser and OWNER not in caller_granted:
                from rest_framework.exceptions import PermissionDenied
                raise PermissionDenied("Only current institution owners or platform superusers may deactivate an Owner role.")

        with transaction.atomic():
            updated_ur = serializer.save()
            self._log_rbac_strict("user_role_updated", updated_ur.id, {
                "is_active": updated_ur.is_active,
                "role_slug": updated_ur.role.slug,
            })

    def perform_destroy(self, instance):
        request_user = self.request.user
        if not request_user.is_superuser and request_user.id == instance.user.id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Users cannot revoke their own roles.")

        if instance.role.slug == "owner":
            from roles.cache import OWNER, role_permissions
            caller_granted = role_permissions(self.request)
            if not request_user.is_superuser and OWNER not in caller_granted:
                from rest_framework.exceptions import PermissionDenied
                raise PermissionDenied("Only current institution owners or platform superusers may revoke an Owner role.")

        with transaction.atomic():
            instance.is_active = False
            instance.save(update_fields=["is_active"])
            self._log_rbac_strict("user_role_revoked", instance.id, {
                "user_id": str(instance.user.id),
                "role_slug": instance.role.slug,
                "is_active": False,
            })

    def _log_rbac_strict(self, action, object_id, changes):
        """Strict transactional audit logging. Must run inside transaction.atomic()."""
        from core.models import AuditLog
        from core.audit import _get_client_ip
        user = self.request.user
        AuditLog.objects.create(
            actor_id=user.id if user.is_authenticated else None,
            actor_username=user.username if user.is_authenticated else None,
            action=action,
            model_name="UserRole",
            object_id=str(object_id),
            changes=changes,
            ip_address=_get_client_ip(self.request),
            user_agent=(self.request.META.get("HTTP_USER_AGENT", "") or "")[:512],
        )
```

#### 3. Route Registration in `backend/roles/urls.py`
In [`backend/roles/urls.py`](file:///d:/MAIN-GIT-CLONE-REPOS/ERP/backend/roles/urls.py):
```python
router = DefaultRouter()
router.register(r"user-roles", UserRoleViewSet, basename="user-roles")
router.register(r"", RoleViewSet, basename="roles")
```

---

## 4. Multi-Tenant Security Invariants

| Invariant | Security Requirement | Enforcement Mechanism in Batch 2 |
| :--- | :--- | :--- |
| **1. Zero Cross-Tenant Leakage** | A user assigned a role in School A gains zero permissions in School B. | All `Role` and `UserRole` queries are strictly bounded by PostgreSQL schema (`connection.schema_name`). `UserRoleAdminSerializer` validates that the target user has a `Profile` in the current schema. |
| **2. Public Schema Integrity** | Role mutations must never alter public schema tables (`accounts.User`). | `UserRoleViewSet` manipulates only tenant-level `roles_userrole` rows. No writes to `accounts_user` exist in the roles app. |
| **3. Immutable System Baseline** | Foundational roles (`owner`, `admin`, `teacher`, `student`, `parent`, `staff`) cannot be altered. | `RoleViewSet.perform_update` and `RoleSerializer.validate` reject any modification to roles with `is_system_role=True` (HTTP 403 / HTTP 400). |
| **4. Permission Delegation Ceiling** | Sub-administrators cannot grant permissions beyond their own authority. | `RoleSerializer.validate_permissions` enforces that requested permissions are a subset of the caller's active permissions. |
| **5. Inactive Role Ineffective** | Deactivated roles (`is_active=False`) must grant zero access. | Model manager `UserRole.active` and explicit query filters (`is_active=True`) enforced across `MeView`, `CalendarEventViewSet`, `attendance.is_owner`, `timetable.is_owner`, `question_bank.is_owner`, and `billing.tasks`. |
| **6. Redis Stale-Cache Immunity** | Stale permissions cannot resurface after Redis outage and recovery. | `role_permissions()` filters cached role dictionaries against live active role slugs (`_active_role_slugs`), neutralizing Redis recovery stale cache bugs. |
| **7. Anti-Self-Promotion & Immutability** | Callers cannot elevate their own roles; `user_id`/`role_id` immutable. | `UserRoleAdminSerializer` forbids updating `user_id` or `role_id`. `UserRoleViewSet` rejects self-assignment and self-deactivation. |
| **8. Anti-Privilege-Escalation** | Non-owners cannot grant or deactivate the `owner` role. | `UserRoleViewSet` verifies `OWNER in caller_granted` before permitting `owner` role assignment or deactivation. |
| **9. Strict Transactional Audit** | Role mutations must not succeed silently if audit persistence fails. | Role modifications and audit records execute within the same `transaction.atomic()` block via `_log_rbac_strict()`. |
| **10. Zero Schema Migrations** | No database migrations required or generated. | All models already possess `is_active` and `is_system_role` fields. Pure logic, query, and serializer remediation. |

---

## 5. Architectural Follow-Up on TEST-B1-STF-08 & Redis Recovery

### 5.1 Context & Vulnerability Assessment
In Phase 4.1.3 and 4.1.4, a specific edge case was tracked: **`TEST-B1-STF-08: Redis invalidation failure during dual-role termination`**.
- If Redis is down when `forget_school_permissions()` is called post-commit, the version key `permver:{schema}` is not incremented.
- If Redis subsequently recovers before TTL expiry (5 minutes), pre-existing keys in Redis could resurface for dual-role users (who pass tenant membership via their other active role).

### 5.2 Batch 2 Fail-Safe Resolution (Live Active Role Filter Memoized per Request)
Batch 2 resolves this conclusively by ensuring live active role slugs are verified directly in `roles/cache.py:role_permissions()`:
1. `role_permissions()` queries active role slugs from the tenant schema:
   `active_slugs = set(UserRole.objects.filter(user=user, is_active=True).values_list("role__slug", flat=True))`.
2. This single indexed lookup executes against `userrole_user_role_active_idx` and is memoized on the request object, executing at most once per HTTP request.
3. In `roles/cache.py:role_permissions(request)`:
   When reading cached roles from Redis, it intersects the cached roles with `active_slugs`.
4. Even if Redis recovers with stale keys, any role marked `is_active=False` in the database is stripped immediately. Stale permissions can never resurface.

---

## 6. Authoritative Reconciled Acceptance Test Matrix (30 Scenarios)

The acceptance suite contains exactly **30 verified scenarios**:

### 6.1 DB-001: Active-Role Enforcement across Modules (8 Scenarios)
- **`TEST-B2-DB-01`**: `MeView.get` returns only active roles in `roles` and `active_role`.
- **`TEST-B2-DB-02`**: `CalendarEventViewSet` excludes inactive managers from unpublished draft events.
- **`TEST-B2-DB-03`**: `attendance.services.is_owner` returns `False` for deactivated owner role.
- **`TEST-B2-DB-04`**: `timetable.services.is_owner` returns `False` for deactivated owner role.
- **`TEST-B2-DB-05`**: `question_bank.views._can_manage` denies deactivated question bank coordinator.
- **`TEST-B2-DB-06`**: `billing.tasks.billing_security_guard` excludes deactivated billing managers.
- **`TEST-B2-DB-07`**: `ActiveUserRoleManager` returns only records where `is_active=True`.
- **`TEST-B2-DB-08`**: Dual-role user preserves active role while deactivated role is excluded.

### 6.2 ROL-001: System Role Protection & Delegation Ceilings (5 Scenarios)
- **`TEST-B2-ROL-01`**: PUT/PATCH on system role `permissions` rejected with HTTP 400.
- **`TEST-B2-ROL-02`**: PUT/PATCH on system role `name` / `description` rejected with HTTP 400.
- **`TEST-B2-ROL-03`**: DELETE on system role rejected with HTTP 400 (`"System roles cannot be deleted."`).
- **`TEST-B2-ROL-04`**: Custom role permissions and metadata remain fully mutable by authorized admin.
- **`TEST-B2-ROL-15`**: Custom role permission delegation ceiling rejects granting unheld permissions.

### 6.3 ROL-002: Administrative UserRole Management & Hardening (15 Scenarios)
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

### 6.4 Cross-Batch Regressions & Verification (2 Scenarios)
- **`TEST-B1-STF-08-FUP`**: Formal Batch 1 follow-up verifying cache invalidation under network failure.
- **`TEST-B2-REG-01`**: Full regression suite (Batch 1 + Batch 2 + Core Authentication) passes 100%.

---

## 7. Migration & Deployment Safety

- **Database Migrations:** **ZERO**. All required model fields exist in the database.
- **Breaking API Changes:**
  - `PATCH /api/roles/{id}/` on system roles returns HTTP 403 Forbidden.
  - `GET /api/auth/me/` hides inactive roles from `data.roles`.
- **Deployment Strategy:** Pure application code deployment. Safe for zero-downtime rolling deployment.
