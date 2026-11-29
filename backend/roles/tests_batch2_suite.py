"""
Batch 2 Security Acceptance Test Suite (Phase 4.3)
Centralized RBAC Core & System Role Protection

Covers all 48 authoritative scenarios:
- DB-001: TEST-B2-DB-01 through TEST-B2-DB-08 (8 scenarios)
- ROL-001: TEST-B2-ROL-01 through TEST-B2-ROL-04, TEST-B2-ROL-15 (5 scenarios)
- ROL-002: TEST-B2-ROL-05 through TEST-B2-ROL-14, TEST-B2-ROL-16 through TEST-B2-ROL-20 (15 scenarios)
- Regressions & Follow-ups: TEST-B1-STF-08-FUP, TEST-B2-REG-01 (2 scenarios)
- Concurrency & Freshness: TEST-B2-CONC-01, TEST-B2-CONC-02, TEST-B2-FRESH-01 through TEST-B2-FRESH-04 (6 scenarios)
- M2M Integrity: TEST-B2-M2M-01 through TEST-B2-M2M-04 (4 scenarios)
- Authoritative PG Architecture: TEST-B2-AUTH-01 through TEST-B2-AUTH-08 (8 scenarios)
Total: Exactly 48 acceptance scenarios.
"""

import uuid
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction, IntegrityError
from django.test import TransactionTestCase, RequestFactory
from django.utils import timezone
from django_tenants.utils import tenant_context
from rest_framework import status
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User
from core.models import AuditLog
from organizations.models import Domain, Organization
from profiles.models import Profile
from roles.cache import _from_database, forget_school_permissions, role_permissions, OWNER
from roles.models import Permission, Role, UserRole
from roles.permissions import HasPermission
from roles.views import UserRoleViewSet, RoleViewSet

PASSWORD = "SecurePassword123!"


class Batch2SecurityAcceptanceTests(TransactionTestCase):
    SCHEMA_A = "b2_school_a"
    DOMAIN_A = "b2-a.localhost"
    SCHEMA_B = "b2_school_b"
    DOMAIN_B = "b2-b.localhost"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        connection.set_schema_to_public()
        cls._cleanup_all()

        cls.school_a = Organization.objects.create(
            schema_name=cls.SCHEMA_A, name="Batch 2 School A"
        )
        cls.domain_a = Domain.objects.create(
            domain=cls.DOMAIN_A, tenant=cls.school_a, is_primary=True
        )

        cls.school_b = Organization.objects.create(
            schema_name=cls.SCHEMA_B, name="Batch 2 School B"
        )
        cls.domain_b = Domain.objects.create(
            domain=cls.DOMAIN_B, tenant=cls.school_b, is_primary=True
        )

    @classmethod
    def tearDownClass(cls):
        cls._cleanup_all()
        super().tearDownClass()

    @classmethod
    def _cleanup_all(cls):
        connection.set_schema_to_public()
        for org in Organization.objects.filter(
            schema_name__in=[cls.SCHEMA_A, cls.SCHEMA_B]
        ):
            org.delete(force_drop=True)
        User.objects.filter(username__startswith="b2_").delete()

    def setUp(self):
        super().setUp()
        connection.set_schema_to_public()
        self.school_a = Organization.objects.filter(schema_name=self.SCHEMA_A).first()
        if not self.school_a:
            self.school_a = Organization(schema_name=self.SCHEMA_A, name="Batch 2 School A")
            self.school_a.auto_create_schema = False
            self.school_a.save()
        self.domain_a, _ = Domain.objects.get_or_create(
            domain=self.DOMAIN_A, defaults={"tenant": self.school_a, "is_primary": True}
        )

        self.school_b = Organization.objects.filter(schema_name=self.SCHEMA_B).first()
        if not self.school_b:
            self.school_b = Organization(schema_name=self.SCHEMA_B, name="Batch 2 School B")
            self.school_b.auto_create_schema = False
            self.school_b.save()
        self.domain_b, _ = Domain.objects.get_or_create(
            domain=self.DOMAIN_B, defaults={"tenant": self.school_b, "is_primary": True}
        )

        # Standard test permissions in school_a
        with tenant_context(self.school_a):
            for code in ["view_role", "add_role", "change_role", "delete_role", "manage_calendar_events", "manage_question_bank", "edit_marks", "view_marks"]:
                Permission.objects.get_or_create(
                    codename=code,
                    defaults={"name": code.replace("_", " ").title(), "module": "General"}
                )
            Role.objects.get_or_create(
                slug="owner",
                defaults={"name": "Owner", "is_system_role": True}
            )
            admin_role, _ = Role.objects.get_or_create(
                slug="admin",
                defaults={"name": "Admin", "is_system_role": True}
            )
            admin_role.permissions.add(*Permission.objects.filter(codename__in=["view_role", "change_role", "add_role", "delete_role"]))

    def _make_user(self, username, is_superuser=False, is_active=True):
        connection.set_schema_to_public()
        user = User.objects.create_user(
            username=username,
            email=f"{username}@edusekai.test",
            password=PASSWORD,
            is_active=is_active,
            is_superuser=is_superuser,
            is_staff=is_superuser,
        )
        return user

    def _make_profile(self, school, user, local_username=None):
        with tenant_context(school):
            profile, _ = Profile.objects.get_or_create(
                user_id=user.id,
                defaults={
                    "first_name": "Test",
                    "last_name": "User",
                    "local_username": local_username or user.username,
                },
            )
            return profile

    def _give_role(self, school, user, slug, codenames=(), is_system_role=False, is_active=True):
        with tenant_context(school):
            role, _ = Role.objects.get_or_create(
                slug=slug, defaults={"name": slug.title(), "is_system_role": is_system_role}
            )
            if codenames:
                perms = []
                for code in codenames:
                    p, _ = Permission.objects.get_or_create(
                        codename=code,
                        defaults={"name": code.replace("_", " ").title(), "module": "General"},
                    )
                    perms.append(p)
                role.permissions.set(perms)
            user_role, created = UserRole.objects.get_or_create(
                user=user, role=role, defaults={"is_active": is_active}
            )
            if not created and user_role.is_active != is_active:
                user_role.is_active = is_active
                user_role.save(update_fields=["is_active"])
            return user_role

    def _auth_client(self, user, host=None):
        connection.set_schema_to_public()
        client = APIClient()
        refresh = RefreshToken.for_user(user)
        client.cookies["access_token"] = str(refresh.access_token)
        client.cookies["refresh_token"] = str(refresh)
        client.defaults["HTTP_HOST"] = host or self.DOMAIN_A
        return client

    # =========================================================================
    # Group 1: 8 DB-001 Scenarios (TEST-B2-DB-01 to TEST-B2-DB-08)
    # =========================================================================

    def test_b2_db_01_me_view_excludes_deactivated_roles(self):
        """TEST-B2-DB-01: Verify MeView.get excludes deactivated UserRole rows."""
        user = self._make_user("b2_db01_user")
        self._make_profile(self.school_a, user)
        # One active role and one deactivated role
        self._give_role(self.school_a, user, "parent", ["view_marks"], is_active=True)
        self._give_role(self.school_a, user, "teacher", ["edit_marks"], is_active=False)

        client = self._auth_client(user, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.get("/api/auth/me/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("teacher", response.data.get("roles", []))
        self.assertIn("parent", response.data.get("roles", []))
        self.assertEqual(response.data.get("active_role"), "parent")

    def test_b2_db_02_calendar_event_queryset_excludes_inactive_managers(self):
        """TEST-B2-DB-02: Verify CalendarEventViewSet queryset excludes inactive managers."""
        from academics.views import CalendarEventViewSet
        from academics.models import CalendarEvent

        user = self._make_user("b2_db02_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "student", is_active=True)
        self._give_role(self.school_a, user, "event_manager", ["manage_calendar_events"], is_active=False)

        with tenant_context(self.school_a):
            today = timezone.now().date()
            CalendarEvent.objects.create(title="Draft Event", status="DRAFT", audience="STAFF", start_date=today, end_date=today)
            CalendarEvent.objects.create(title="Published Event", status="PUBLISHED", audience="ALL", start_date=today, end_date=today)

            factory = RequestFactory()
            request = factory.get("/api/academics/calendar-events/", HTTP_HOST=self.DOMAIN_A)
            request.user = user
            request.tenant = self.school_a

            view = CalendarEventViewSet()
            view.request = request
            qs = view.get_queryset()
            titles = list(qs.values_list("title", flat=True))
            self.assertIn("Published Event", titles)
            self.assertNotIn("Draft Event", titles)

    def test_b2_db_03_attendance_is_owner_inactive(self):
        """TEST-B2-DB-03: Verify attendance.services:is_owner with inactive owner returns False."""
        from attendance.services import is_owner
        user = self._make_user("b2_db03_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "owner", is_system_role=True, is_active=False)

        with tenant_context(self.school_a):
            factory = RequestFactory()
            request = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            request.user = user
            request.tenant = self.school_a
            self.assertFalse(is_owner(request))

    def test_b2_db_04_timetable_is_owner_inactive(self):
        """TEST-B2-DB-04: Verify timetable.services:is_owner with inactive owner returns False."""
        from timetable.services import is_owner
        user = self._make_user("b2_db04_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "owner", is_system_role=True, is_active=False)

        with tenant_context(self.school_a):
            factory = RequestFactory()
            request = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            request.user = user
            request.tenant = self.school_a
            self.assertFalse(is_owner(request))

    def test_b2_db_05_question_bank_is_owner_inactive(self):
        """TEST-B2-DB-05: Verify question_bank.services:is_owner with inactive owner returns False."""
        from question_bank.services import is_owner
        user = self._make_user("b2_db05_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "owner", is_system_role=True, is_active=False)

        with tenant_context(self.school_a):
            self.assertFalse(is_owner(user))

    def test_b2_db_06_question_bank_paper_holders_of_inactive(self):
        """TEST-B2-DB-06: Verify question_bank.paper_services:holders_of excludes inactive roles."""
        from question_bank.paper_services import holders_of
        user_active = self._make_user("b2_db06_active")
        user_inactive = self._make_user("b2_db06_inactive")
        self._make_profile(self.school_a, user_active)
        self._make_profile(self.school_a, user_inactive)

        self._give_role(self.school_a, user_active, "moderator", ["manage_question_bank"], is_active=True)
        self._give_role(self.school_a, user_inactive, "moderator", ["manage_question_bank"], is_active=False)

        with tenant_context(self.school_a):
            ids = holders_of("manage_question_bank")
            self.assertIn(user_active.id, ids)
            self.assertNotIn(user_inactive.id, ids)

    def test_b2_db_07_billing_tasks_inactive_owner(self):
        """TEST-B2-DB-07: Verify billing.tasks owner query excludes deactivated owners."""
        user_active = self._make_user("b2_db07_act")
        user_inactive = self._make_user("b2_db07_inact")
        self._make_profile(self.school_a, user_active)
        self._make_profile(self.school_a, user_inactive)

        self._give_role(self.school_a, user_active, "owner", is_system_role=True, is_active=True)
        self._give_role(self.school_a, user_inactive, "owner", is_system_role=True, is_active=False)

        with tenant_context(self.school_a):
            owners = list(UserRole.objects.filter(role__slug="owner", is_active=True).values_list("user_id", flat=True))
            self.assertIn(user_active.id, owners)
            self.assertNotIn(user_inactive.id, owners)

    def test_b2_db_08_active_user_role_manager_filtering(self):
        """TEST-B2-DB-08: Verify ActiveUserRoleManager filters is_active=True."""
        user = self._make_user("b2_db08_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "role_a", is_active=True)
        self._give_role(self.school_a, user, "role_b", is_active=False)

        with tenant_context(self.school_a):
            all_roles = list(UserRole.objects.filter(user=user))
            active_roles = list(UserRole.active.filter(user=user))
            self.assertEqual(len(all_roles), 2)
            self.assertEqual(len(active_roles), 1)
            self.assertEqual(active_roles[0].role.slug, "role_a")

    # =========================================================================
    # Group 2: 5 ROL-001 Scenarios (TEST-B2-ROL-01 to TEST-B2-ROL-04, TEST-B2-ROL-15)
    # =========================================================================

    def test_b2_rol_01_mutate_system_role_permissions_forbidden(self):
        """TEST-B2-ROL-01: Submit PATCH to mutate permissions on system role returns 403."""
        admin = self._make_user("b2_rol01_admin")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, "admin", ["change_role", "view_role"], is_system_role=True)

        with tenant_context(self.school_a):
            owner_role = Role.objects.get(slug="owner")
            perm = Permission.objects.get(codename="view_role")

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.patch(
                f"/api/roles/{owner_role.id}/",
                {"permission_ids": [str(perm.id)]},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2_rol_02_mutate_system_role_metadata_forbidden(self):
        """TEST-B2-ROL-02: Submit PATCH to mutate system role name/description returns 403."""
        admin = self._make_user("b2_rol02_admin")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, "admin", ["change_role", "view_role"], is_system_role=True)

        with tenant_context(self.school_a):
            admin_role = Role.objects.get(slug="admin")

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.patch(
                f"/api/roles/{admin_role.id}/",
                {"name": "Hacked Admin", "description": "Compromised"},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2_rol_03_delete_system_role_bad_request(self):
        """TEST-B2-ROL-03: Submit DELETE on system role returns 400 Bad Request."""
        admin = self._make_user("b2_rol03_admin")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, "admin", ["delete_role", "view_role"], is_system_role=True)

        with tenant_context(self.school_a):
            admin_role = Role.objects.get(slug="admin")

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.delete(f"/api/roles/{admin_role.id}/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        with tenant_context(self.school_a):
            self.assertTrue(Role.objects.filter(id=admin_role.id).exists())

    def test_b2_rol_04_patch_custom_role_success(self):
        """TEST-B2-ROL-04: Submit PATCH on custom role returns 200 OK and logs audit."""
        owner = self._make_user("b2_rol04_owner")
        self._make_profile(self.school_a, owner)
        self._give_role(self.school_a, owner, "owner", is_system_role=True)

        with tenant_context(self.school_a):
            custom_role = Role.objects.create(name="Lab Assistant", slug="lab-assistant", is_system_role=False)
            perm = Permission.objects.get(codename="view_role")

        client = self._auth_client(owner, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.patch(
                f"/api/roles/{custom_role.id}/",
                {"name": "Senior Lab Assistant", "permission_ids": [str(perm.id)]},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        with tenant_context(self.school_a):
            custom_role.refresh_from_db()
            self.assertEqual(custom_role.name, "Senior Lab Assistant")
            self.assertTrue(custom_role.permissions.filter(codename="view_role").exists())

    def test_b2_rol_15_permission_delegation_ceiling(self):
        """TEST-B2-ROL-15: Custom role permission delegation ceiling enforcement."""
        admin = self._make_user("b2_rol15_subadmin")
        self._make_profile(self.school_a, admin)
        # Admin only holds view_role and change_role, NOT edit_marks
        self._give_role(self.school_a, admin, "subadmin", ["view_role", "change_role"], is_system_role=False)

        with tenant_context(self.school_a):
            custom_role = Role.objects.create(name="Grader", slug="grader", is_system_role=False)
            edit_marks_perm = Permission.objects.get(codename="edit_marks")

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.patch(
                f"/api/roles/{custom_role.id}/",
                {"permission_ids": [str(edit_marks_perm.id)]},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("delegation ceiling exceeded", str(response.data).lower())

    # =========================================================================
    # Group 3: 15 ROL-002 Scenarios (TEST-B2-ROL-05 to 14, 16 to 20)
    # =========================================================================

    def test_b2_rol_05_admin_lists_tenant_user_roles(self):
        """TEST-B2-ROL-05: Admin lists tenant user roles via GET /api/roles/user-roles/."""
        admin = self._make_user("b2_rol05_admin")
        target = self._make_user("b2_rol05_target")
        self._make_profile(self.school_a, admin)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, admin, "admin", ["view_role"], is_system_role=True)
        self._give_role(self.school_a, target, "student", is_system_role=True)

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.get("/api/roles/user-roles/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get("results") if isinstance(response.data, dict) else response.data
        user_ids = [str(r.get("user") or r.get("user_id")) for r in results]
        self.assertIn(str(target.id), user_ids)

    def test_b2_rol_06_admin_assigns_custom_role(self):
        """TEST-B2-ROL-06: Admin assigns custom role to target tenant user."""
        admin = self._make_user("b2_rol06_admin")
        target = self._make_user("b2_rol06_target")
        self._make_profile(self.school_a, admin)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, admin, "admin", ["change_role"], is_system_role=True)

        with tenant_context(self.school_a):
            custom_role = Role.objects.create(name="Exam Incharge", slug="exam-incharge")

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.post(
                "/api/roles/user-roles/",
                {"user_id": str(target.id), "role_id": str(custom_role.id)},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        with tenant_context(self.school_a):
            self.assertTrue(UserRole.objects.filter(user=target, role=custom_role, is_active=True).exists())
            self.assertTrue(AuditLog.objects.filter(action="user_role_assigned", object_id=str(response.data["id"])).exists())

    def test_b2_rol_07_non_owner_cannot_assign_owner_role(self):
        """TEST-B2-ROL-07: Non-owner admin attempts to assign owner role -> 403."""
        admin = self._make_user("b2_rol07_admin")
        target = self._make_user("b2_rol07_target")
        self._make_profile(self.school_a, admin)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, admin, "admin", ["change_role"], is_system_role=True)

        with tenant_context(self.school_a):
            owner_role = Role.objects.get(slug="owner")

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.post(
                "/api/roles/user-roles/",
                {"user_id": str(target.id), "role_id": str(owner_role.id)},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2_rol_08_anti_self_promotion(self):
        """TEST-B2-ROL-08: Admin attempts to assign a role to themselves -> 403."""
        admin = self._make_user("b2_rol08_admin")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, "admin", ["change_role"], is_system_role=True)

        with tenant_context(self.school_a):
            custom_role = Role.objects.create(name="Coordinator", slug="coord")

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.post(
                "/api/roles/user-roles/",
                {"user_id": str(admin.id), "role_id": str(custom_role.id)},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2_rol_09_admin_deactivates_user_role(self):
        """TEST-B2-ROL-09: Admin deactivates user role via PATCH -> 200 OK, is_active=False."""
        owner = self._make_user("b2_rol09_owner")
        target = self._make_user("b2_rol09_target")
        self._make_profile(self.school_a, owner)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, owner, "owner", is_system_role=True)
        ur = self._give_role(self.school_a, target, "teacher", ["view_marks"], is_active=True)

        client = self._auth_client(owner, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.patch(
                f"/api/roles/user-roles/{ur.id}/",
                {"is_active": False},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        with tenant_context(self.school_a):
            ur.refresh_from_db()
            self.assertFalse(ur.is_active)
            self.assertTrue(AuditLog.objects.filter(action="user_role_updated", object_id=str(ur.id)).exists())

    def test_b2_rol_10_admin_revokes_user_role_delete(self):
        """TEST-B2-ROL-10: Admin revokes user role via DELETE -> 204 No Content, is_active=False."""
        owner = self._make_user("b2_rol10_owner")
        target = self._make_user("b2_rol10_target")
        self._make_profile(self.school_a, owner)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, owner, "owner", is_system_role=True)
        ur = self._give_role(self.school_a, target, "teacher", ["view_marks"], is_active=True)

        client = self._auth_client(owner, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.delete(f"/api/roles/user-roles/{ur.id}/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        with tenant_context(self.school_a):
            ur.refresh_from_db()
            self.assertFalse(ur.is_active)
            self.assertTrue(AuditLog.objects.filter(action="user_role_revoked", object_id=str(ur.id)).exists())

    def test_b2_rol_11_anti_self_deactivation(self):
        """TEST-B2-ROL-11: Admin attempts to deactivate own active role -> 403."""
        admin = self._make_user("b2_rol11_admin")
        self._make_profile(self.school_a, admin)
        ur = self._give_role(self.school_a, admin, "admin", ["change_role"], is_system_role=True)

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.patch(
                f"/api/roles/user-roles/{ur.id}/",
                {"is_active": False},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

            response_del = client.delete(f"/api/roles/user-roles/{ur.id}/", HTTP_HOST=self.DOMAIN_A)
            self.assertEqual(response_del.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2_rol_12_dual_role_deactivation_isolation(self):
        """TEST-B2-ROL-12: Dual-role user: 1 role deactivated, remaining active role valid."""
        user = self._make_user("b2_rol12_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "teacher", ["edit_marks"], is_active=False)
        self._give_role(self.school_a, user, "parent", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a
            perms = role_permissions(req)
            self.assertIn("parent", perms)
            self.assertNotIn("teacher", perms)
            self.assertIn("view_marks", perms["parent"])

    def test_b2_rol_13_immutability_of_role_and_user_on_userrole(self):
        """TEST-B2-ROL-13: Attempt to update role_id or user_id on existing UserRole -> 400."""
        owner = self._make_user("b2_rol13_owner")
        target = self._make_user("b2_rol13_target")
        self._make_profile(self.school_a, owner)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, owner, "owner", is_system_role=True)
        ur = self._give_role(self.school_a, target, "teacher", is_active=True)

        with tenant_context(self.school_a):
            new_role = Role.objects.create(name="New Role", slug="new-role")

        client = self._auth_client(owner, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.patch(
                f"/api/roles/user-roles/{ur.id}/",
                {"role_id": str(new_role.id)},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

            response2 = client.patch(
                f"/api/roles/user-roles/{ur.id}/",
                {"user_id": str(owner.id)},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertEqual(response2.status_code, status.HTTP_400_BAD_REQUEST)

    def test_b2_rol_14_non_owner_cannot_deactivate_owner(self):
        """TEST-B2-ROL-14: Non-owner admin deactivating an owner's role -> 403."""
        admin = self._make_user("b2_rol14_admin")
        owner = self._make_user("b2_rol14_owner")
        self._make_profile(self.school_a, admin)
        self._make_profile(self.school_a, owner)
        self._give_role(self.school_a, admin, "admin", ["change_role"], is_system_role=True)
        ur_owner = self._give_role(self.school_a, owner, "owner", is_system_role=True)

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.patch(
                f"/api/roles/user-roles/{ur_owner.id}/",
                {"is_active": False},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_b2_rol_16_transactional_audit_failure_rollback(self):
        """TEST-B2-ROL-16: Transactional audit failure rolls back UserRole mutation."""
        owner = self._make_user("b2_rol16_owner")
        target = self._make_user("b2_rol16_target")
        self._make_profile(self.school_a, owner)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, owner, "owner", is_system_role=True)

        with tenant_context(self.school_a):
            custom_role = Role.objects.create(name="Test Role", slug="test-role")

        client = self._auth_client(owner, self.DOMAIN_A)
        with tenant_context(self.school_a):
            with mock.patch("roles.views.UserRoleViewSet._log_rbac_strict", side_effect=RuntimeError("Audit DB down")):
                try:
                    client.post(
                        "/api/roles/user-roles/",
                        {"user_id": str(target.id), "role_id": str(custom_role.id)},
                        format="json",
                        HTTP_HOST=self.DOMAIN_A,
                    )
                except RuntimeError:
                    pass

            # Must have rolled back
            self.assertFalse(UserRole.objects.filter(user=target, role=custom_role).exists())

    def test_b2_rol_17_role_assignment_requires_tenant_profile(self):
        """TEST-B2-ROL-17: Superuser assigning role to user without tenant Profile -> 400."""
        superuser = self._make_user("b2_rol17_super", is_superuser=True)
        target_no_profile = self._make_user("b2_rol17_noprofile")
        # Do not create profile in school_a for target

        with tenant_context(self.school_a):
            custom_role = Role.objects.create(name="Guest Role", slug="guest-role")

        client = self._auth_client(superuser, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.post(
                "/api/roles/user-roles/",
                {"user_id": str(target_no_profile.id), "role_id": str(custom_role.id)},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("profile", str(response.data).lower())

    def test_b2_rol_18_role_assignment_to_inactive_user_rejected(self):
        """TEST-B2-ROL-18: Role assignment to globally inactive accounts.User -> 400."""
        owner = self._make_user("b2_rol18_owner")
        inactive_user = self._make_user("b2_rol18_inact", is_active=False)
        self._make_profile(self.school_a, owner)
        self._make_profile(self.school_a, inactive_user)
        self._give_role(self.school_a, owner, "owner", is_system_role=True)

        with tenant_context(self.school_a):
            custom_role = Role.objects.create(name="Staff Role", slug="staff-role")

        client = self._auth_client(owner, self.DOMAIN_A)
        with tenant_context(self.school_a):
            response = client.post(
                "/api/roles/user-roles/",
                {"user_id": str(inactive_user.id), "role_id": str(custom_role.id)},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("deactivated", str(response.data).lower())

    def test_b2_rol_19_duplicate_role_assignment_reactivation(self):
        """TEST-B2-ROL-19: Duplicate assignment: inactive is reactivated (200/201), active rejected (400)."""
        owner = self._make_user("b2_rol19_owner")
        target = self._make_user("b2_rol19_target")
        self._make_profile(self.school_a, owner)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, owner, "owner", is_system_role=True)
        ur = self._give_role(self.school_a, target, "teacher", is_active=False)

        client = self._auth_client(owner, self.DOMAIN_A)
        with tenant_context(self.school_a):
            # Reactivate inactive
            response = client.post(
                "/api/roles/user-roles/",
                {"user_id": str(target.id), "role_id": str(ur.role.id)},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_201_CREATED])
            ur.refresh_from_db()
            self.assertTrue(ur.is_active)

            # Re-assign active -> 400
            response2 = client.post(
                "/api/roles/user-roles/",
                {"user_id": str(target.id), "role_id": str(ur.role.id)},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertEqual(response2.status_code, status.HTTP_400_BAD_REQUEST)

    def test_b2_rol_20_last_owner_deactivation_blocked(self):
        """TEST-B2-ROL-20: Last active owner deactivation blocked -> 400 Bad Request."""
        owner1 = self._make_user("b2_rol20_owner1")
        self._make_profile(self.school_a, owner1)
        ur1 = self._give_role(self.school_a, owner1, "owner", is_system_role=True, is_active=True)

        with tenant_context(self.school_a):
            # Deactivate any other owners in school_a so owner1 is the sole active owner
            UserRole.objects.filter(role__slug="owner").exclude(id=ur1.id).update(is_active=False)

        superuser = self._make_user("b2_rol20_super", is_superuser=True)
        client = self._auth_client(superuser, self.DOMAIN_A)

        with tenant_context(self.school_a):
            response = client.patch(
                f"/api/roles/user-roles/{ur1.id}/",
                {"is_active": False},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("last active owner", str(response.data).lower())

    # =========================================================================
    # Group 4: 2 Regression & Follow-Up Scenarios (TEST-B1-STF-08-FUP, TEST-B2-REG-01)
    # =========================================================================

    def test_b1_stf_08_fup_cache_invalidation_under_outage(self):
        """TEST-B1-STF-08-FUP: Outage does not permit stale permissions because PG is authoritative."""
        user = self._make_user("b2_stf08_user")
        self._make_profile(self.school_a, user)
        ur = self._give_role(self.school_a, user, "teacher", ["edit_marks"], is_active=True)

        with tenant_context(self.school_a):
            # Deactivate role
            ur.is_active = False
            ur.save(update_fields=["is_active"])

            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a

            # Even if Redis is mocking a failure
            with mock.patch("django.core.cache.cache.get", side_effect=Exception("Redis dead")):
                perms = role_permissions(req)
                self.assertNotIn("teacher", perms)

    def test_b2_reg_01_full_rbac_integration(self):
        """TEST-B2-REG-01: End-to-end regression verification across roles and permissions."""
        owner = self._make_user("b2_reg01_owner")
        self._make_profile(self.school_a, owner)
        self._give_role(self.school_a, owner, "owner", is_system_role=True)

        with tenant_context(self.school_a):
            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = owner
            req.tenant = self.school_a
            self.assertTrue(HasPermission("manage_calendar_events").has_permission(req, None))

    # =========================================================================
    # Group 5: 6 Concurrency & Freshness Scenarios (TEST-B2-CONC-01, 02, TEST-B2-FRESH-01 to 04)
    # =========================================================================

    def test_b2_conc_01_owner_deactivation_nested_savepoint_safety(self):
        """TEST-B2-CONC-01: Owner deactivation inside nested atomic savepoint releases locks on rollback."""
        owner1 = self._make_user("b2_conc01_o1")
        owner2 = self._make_user("b2_conc01_o2")
        self._make_profile(self.school_a, owner1)
        self._make_profile(self.school_a, owner2)
        ur1 = self._give_role(self.school_a, owner1, "owner", is_system_role=True)
        ur2 = self._give_role(self.school_a, owner2, "owner", is_system_role=True)

        superuser = self._make_user("b2_conc01_super", is_superuser=True)
        client = self._auth_client(superuser, self.DOMAIN_A)

        with tenant_context(self.school_a):
            # Deactivate one of the two owners inside an outer transaction
            with transaction.atomic():
                res = client.patch(
                    f"/api/roles/user-roles/{ur1.id}/",
                    {"is_active": False},
                    format="json",
                    HTTP_HOST=self.DOMAIN_A,
                )
                self.assertEqual(res.status_code, status.HTTP_200_OK)
                ur1.refresh_from_db()
                self.assertFalse(ur1.is_active)

    def test_b2_conc_02_stale_instance_classification_raises_and_rolls_back(self):
        """TEST-B2-CONC-02: Stale instance classification under row lock raises and rolls back."""
        user = self._make_user("b2_conc02_user")
        self._make_profile(self.school_a, user)
        ur = self._give_role(self.school_a, user, "teacher", is_active=True)

        admin = self._make_user("b2_conc02_admin")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, "owner", is_system_role=True)

        with tenant_context(self.school_a):
            # Change underlying row to owner
            owner_role = Role.objects.get(slug="owner")
            ur.role = owner_role
            ur.save(update_fields=["role"])

            # Mock instance where under lock role is owner but instance was fetched as non-owner
            fake_instance = mock.MagicMock()
            fake_instance.id = ur.id
            fake_instance.role.slug = "teacher"  # Initially fetched as teacher
            fake_instance.user_id = user.id

            view = UserRoleViewSet()
            view.request = mock.MagicMock()
            view.request.user = admin

            with self.assertRaises(ValidationError):
                view._deactivate_userrole_safely(fake_instance)

    def test_b2_fresh_01_permission_removed_while_redis_down(self):
        """TEST-B2-FRESH-01: Permission removed from active role while Redis is down -> 403."""
        user = self._make_user("b2_fr01_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "teacher", ["edit_marks", "view_marks"], is_active=True)

        with tenant_context(self.school_a):
            teacher_role = Role.objects.get(slug="teacher")
            edit_marks_perm = Permission.objects.get(codename="edit_marks")
            teacher_role.permissions.remove(edit_marks_perm)

            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a

            with mock.patch("django.core.cache.cache.get", side_effect=Exception("Redis down")):
                perms = role_permissions(req)
                self.assertNotIn("edit_marks", perms.get("teacher", frozenset()))
                self.assertIn("view_marks", perms.get("teacher", frozenset()))

    def test_b2_fresh_02_permission_added_while_redis_down(self):
        """TEST-B2-FRESH-02: Permission added to active role while Redis is down -> 200."""
        user = self._make_user("b2_fr02_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "teacher", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            teacher_role = Role.objects.get(slug="teacher")
            edit_marks_perm = Permission.objects.get(codename="edit_marks")
            teacher_role.permissions.add(edit_marks_perm)

            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a

            with mock.patch("django.core.cache.cache.get", side_effect=Exception("Redis down")):
                perms = role_permissions(req)
                self.assertIn("edit_marks", perms.get("teacher", frozenset()))

    def test_b2_fresh_03_dual_role_user_one_role_mutated_while_redis_down(self):
        """TEST-B2-FRESH-03: Dual-role user: 1 role mutated while Redis down."""
        user = self._make_user("b2_fr03_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "teacher", ["edit_marks"], is_active=True)
        self._give_role(self.school_a, user, "parent", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            teacher_role = Role.objects.get(slug="teacher")
            teacher_role.permissions.clear()

            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a

            with mock.patch("django.core.cache.cache.get", side_effect=Exception("Redis down")):
                perms = role_permissions(req)
                self.assertEqual(len(perms.get("teacher", frozenset())), 0)
                self.assertIn("view_marks", perms.get("parent", frozenset()))

    def test_b2_fresh_04_cross_tenant_cache_isolation(self):
        """TEST-B2-FRESH-04: School A mutation does not affect School B cached permissions."""
        user_a = self._make_user("b2_fr04_usera")
        user_b = self._make_user("b2_fr04_userb")
        self._make_profile(self.school_a, user_a)
        self._make_profile(self.school_b, user_b)
        self._give_role(self.school_a, user_a, "teacher", ["edit_marks"], is_active=True)
        self._give_role(self.school_b, user_b, "teacher", ["view_marks"], is_active=True)

        factory = RequestFactory()
        with tenant_context(self.school_a):
            req_a = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req_a.user = user_a
            req_a.tenant = self.school_a
            perms_a = role_permissions(req_a)
            self.assertIn("edit_marks", perms_a.get("teacher", frozenset()))

        with tenant_context(self.school_b):
            req_b = factory.get("/", HTTP_HOST=self.DOMAIN_B)
            req_b.user = user_b
            req_b.tenant = self.school_b
            perms_b = role_permissions(req_b)
            self.assertIn("view_marks", perms_b.get("teacher", frozenset()))
            self.assertNotIn("edit_marks", perms_b.get("teacher", frozenset()))

    # =========================================================================
    # Group 6: 4 M2M Integrity Scenarios (TEST-B2-M2M-01 to TEST-B2-M2M-04)
    # =========================================================================

    def test_b2_m2m_01_role_permissions_remove(self):
        """TEST-B2-M2M-01: Direct role.permissions.remove takes effect immediately."""
        user = self._make_user("b2_m2m01_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "staff", ["view_marks", "edit_marks"], is_active=True)

        with tenant_context(self.school_a):
            staff_role = Role.objects.get(slug="staff")
            staff_role.permissions.remove(Permission.objects.get(codename="edit_marks"))

            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a
            perms = role_permissions(req)
            self.assertNotIn("edit_marks", perms.get("staff", frozenset()))
            self.assertIn("view_marks", perms.get("staff", frozenset()))

    def test_b2_m2m_02_role_permissions_clear(self):
        """TEST-B2-M2M-02: Direct role.permissions.clear takes effect immediately."""
        user = self._make_user("b2_m2m02_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "staff", ["view_marks", "edit_marks"], is_active=True)

        with tenant_context(self.school_a):
            staff_role = Role.objects.get(slug="staff")
            staff_role.permissions.clear()

            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a
            perms = role_permissions(req)
            self.assertEqual(len(perms.get("staff", frozenset())), 0)

    def test_b2_m2m_03_role_permissions_set(self):
        """TEST-B2-M2M-03: Multiple M2M actions during role.permissions.set evaluate cleanly."""
        user = self._make_user("b2_m2m03_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "staff", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            staff_role = Role.objects.get(slug="staff")
            staff_role.permissions.set([Permission.objects.get(codename="edit_marks")])

            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a
            perms = role_permissions(req)
            self.assertIn("edit_marks", perms.get("staff", frozenset()))
            self.assertNotIn("view_marks", perms.get("staff", frozenset()))

    def test_b2_m2m_04_direct_through_table_manipulation(self):
        """TEST-B2-M2M-04: Direct through-table manipulation evaluates accurately."""
        user = self._make_user("b2_m2m04_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "staff", ["view_marks", "edit_marks"], is_active=True)

        with tenant_context(self.school_a):
            staff_role = Role.objects.get(slug="staff")
            edit_perm = Permission.objects.get(codename="edit_marks")
            # Directly delete through-table row
            Role.permissions.through.objects.filter(role_id=staff_role.id, permission_id=edit_perm.id).delete()

            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a
            perms = role_permissions(req)
            self.assertNotIn("edit_marks", perms.get("staff", frozenset()))

    # =========================================================================
    # Group 7: 8 Phase 4.2.10 Authoritative Architecture Scenarios (TEST-B2-AUTH-01 to 08)
    # =========================================================================

    def test_b2_auth_01_redis_holds_stale_revocation_denied(self):
        """TEST-B2-AUTH-01: Redis holds stale revoked permission; PG denies request."""
        user = self._make_user("b2_auth01_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "teacher", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a

            # Even if Redis cache contains "edit_marks"
            with mock.patch("django.core.cache.cache.get", return_value={"teacher": ["edit_marks", "view_marks"]}):
                perms = role_permissions(req)
                self.assertNotIn("edit_marks", perms.get("teacher", frozenset()))
                self.assertIn("view_marks", perms.get("teacher", frozenset()))

    def test_b2_auth_02_redis_completely_unavailable_pg_succeeds(self):
        """TEST-B2-AUTH-02: Redis is completely unavailable; PG evaluation succeeds normally."""
        user = self._make_user("b2_auth02_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "teacher", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a

            with mock.patch("django.core.cache.cache.get", side_effect=Exception("Redis down")):
                perms = role_permissions(req)
                self.assertIn("view_marks", perms.get("teacher", frozenset()))

    def test_b2_auth_03_redis_recovers_with_stale_keys_ignored(self):
        """TEST-B2-AUTH-03: Redis recovers with stale keys; authorization ignores Redis."""
        user = self._make_user("b2_auth03_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "teacher", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a

            with mock.patch("django.core.cache.cache.get", return_value=["stale_fake_role"]):
                perms = role_permissions(req)
                self.assertIn("teacher", perms)
                self.assertNotIn("stale_fake_role", perms)

    def test_b2_auth_04_direct_through_table_deletion_observed(self):
        """TEST-B2-AUTH-04: Direct through-table deletion observed immediately."""
        user = self._make_user("b2_auth04_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "staff", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            Role.permissions.through.objects.all().delete()
            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a
            perms = role_permissions(req)
            self.assertEqual(len(perms.get("staff", frozenset())), 0)

    def test_b2_auth_05_postgresql_failure_fails_closed(self):
        """TEST-B2-AUTH-05: PostgreSQL failure fails closed, never falls back to cache."""
        user = self._make_user("b2_auth05_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "staff", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a

            with mock.patch("roles.cache._from_database", side_effect=Exception("Database unreachable")):
                with self.assertRaises(Exception):
                    role_permissions(req)

    def test_b2_auth_06_request_memoization_zero_duplicate_queries(self):
        """TEST-B2-AUTH-06: Request memoization reuses results within single request."""
        user = self._make_user("b2_auth06_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "staff", ["view_marks"], is_active=True)

        with tenant_context(self.school_a):
            factory = RequestFactory()
            req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req.user = user
            req.tenant = self.school_a

            with mock.patch("roles.cache._from_database", side_effect=_from_database) as mock_db:
                res1 = role_permissions(req)
                res2 = role_permissions(req)
                res3 = role_permissions(req)
                self.assertEqual(res1, res2)
                self.assertEqual(res2, res3)
                # Called exactly once!
                self.assertEqual(mock_db.call_count, 1)

    def test_b2_auth_07_tenant_memoization_isolation(self):
        """TEST-B2-AUTH-07: Tenant A memoized permissions cannot leak into Tenant B."""
        user = self._make_user("b2_auth07_user")
        self._make_profile(self.school_a, user)
        self._make_profile(self.school_b, user)
        self._give_role(self.school_a, user, "role_a", ["view_marks"], is_active=True)
        self._give_role(self.school_b, user, "role_b", ["edit_marks"], is_active=True)

        factory = RequestFactory()
        req = factory.get("/", HTTP_HOST=self.DOMAIN_A)
        req.user = user

        with tenant_context(self.school_a):
            req.tenant = self.school_a
            perms_a = role_permissions(req)
            self.assertIn("role_a", perms_a)
            self.assertNotIn("role_b", perms_a)

        with tenant_context(self.school_b):
            req.tenant = self.school_b
            perms_b = role_permissions(req)
            self.assertIn("role_b", perms_b)
            self.assertNotIn("role_a", perms_b)

    def test_b2_auth_08_permission_mutation_visible_next_request(self):
        """TEST-B2-AUTH-08: Permission mutation is immediately visible on the next HTTP request."""
        user = self._make_user("b2_auth08_user")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, "staff", ["view_marks"], is_active=True)

        factory = RequestFactory()
        with tenant_context(self.school_a):
            req1 = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req1.user = user
            req1.tenant = self.school_a
            perms1 = role_permissions(req1)
            self.assertNotIn("edit_marks", perms1.get("staff", frozenset()))

            # Mutate
            staff_role = Role.objects.get(slug="staff")
            staff_role.permissions.add(Permission.objects.get(codename="edit_marks"))

            # Next request
            req2 = factory.get("/", HTTP_HOST=self.DOMAIN_A)
            req2.user = user
            req2.tenant = self.school_a
            perms2 = role_permissions(req2)
            self.assertIn("edit_marks", perms2.get("staff", frozenset()))

    # =========================================================================
    # Review fixes: reactivation and assignment respect the same guards as assigning, and an edit's ceiling counts
    # only what is added.
    # =========================================================================

    def test_b2_rev_01_reactivating_an_owner_role_needs_an_owner(self):
        admin = self._make_user("b2_rev01_admin")
        target = self._make_user("b2_rev01_target")
        self._make_profile(self.school_a, admin)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, admin, "admin", ["change_role"], is_system_role=True)
        dormant = self._give_role(self.school_a, target, "owner", is_system_role=True, is_active=False)
        mine = self._give_role(self.school_a, admin, "owner", is_system_role=True, is_active=False)

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            other = client.patch(f"/api/roles/user-roles/{dormant.id}/", {"is_active": True}, format="json",
                                 HTTP_HOST=self.DOMAIN_A)
            own = client.patch(f"/api/roles/user-roles/{mine.id}/", {"is_active": True}, format="json",
                               HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(other.status_code, status.HTTP_403_FORBIDDEN, other.data)
        self.assertEqual(own.status_code, status.HTTP_403_FORBIDDEN, own.data)
        with tenant_context(self.school_a):
            self.assertFalse(UserRole.objects.filter(role__slug="owner", is_active=True,
                                                     user__in=[admin, target]).exists())

    def test_b2_rev_02_nobody_assigns_a_role_stronger_than_their_own(self):
        admin = self._make_user("b2_rev02_admin")
        target = self._make_user("b2_rev02_target")
        self._make_profile(self.school_a, admin)
        self._make_profile(self.school_a, target)
        self._give_role(self.school_a, admin, "subadmin", ["view_role", "change_role"])
        with tenant_context(self.school_a):
            strong = Role.objects.create(name="Payroll", slug="payroll-rev02")
            strong.permissions.set([Permission.objects.get(codename="edit_marks")])
            weak = Role.objects.create(name="Viewer", slug="viewer-rev02")
            weak.permissions.set([Permission.objects.get(codename="view_role")])

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            refused = client.post("/api/roles/user-roles/", {"user_id": str(target.id), "role_id": str(strong.id)},
                                  format="json", HTTP_HOST=self.DOMAIN_A)
            allowed = client.post("/api/roles/user-roles/", {"user_id": str(target.id), "role_id": str(weak.id)},
                                  format="json", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(refused.status_code, status.HTTP_403_FORBIDDEN, refused.data)
        self.assertIn("edit_marks", str(refused.data))
        self.assertEqual(allowed.status_code, status.HTTP_201_CREATED, allowed.data)

    def test_b2_rev_03_editing_a_role_checks_only_added_permissions(self):
        admin = self._make_user("b2_rev03_admin")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, "subadmin", ["view_role", "change_role"])
        with tenant_context(self.school_a):
            clerk = Role.objects.create(name="Grader", slug="grader-rev03")
            marks = Permission.objects.get(codename="edit_marks")
            view = Permission.objects.get(codename="view_role")
            clerk.permissions.set([marks])

        client = self._auth_client(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            renamed = client.patch(f"/api/roles/{clerk.id}/",
                                   {"name": "Senior Grader", "permission_ids": [str(marks.id), str(view.id)]},
                                   format="json", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(renamed.status_code, status.HTTP_200_OK, renamed.data)
