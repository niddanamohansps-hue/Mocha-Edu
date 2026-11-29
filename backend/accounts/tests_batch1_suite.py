"""
Batch 1 Security Acceptance Test Suite (Phase 4.1.3)

Covers all 18 required scenarios + targeted edge cases:
- STF-001 (TEST-B1-STF-01 through TEST-B1-STF-07)
- MT-005  (TEST-B1-MT-01 through TEST-B1-MT-04)
- ACC-001 (TEST-B1-ACC-01 through TEST-B1-ACC-02)
- ACC-002 (TEST-B1-ACC-03 through TEST-B1-ACC-06)
- Targeted edge cases: tenant-scoped revocation, dual-role preservation, cache fail-safe, rollback.
"""

import uuid
from unittest import mock

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.cache import cache
from django.db import connection, models, transaction
from django.test import TransactionTestCase, override_settings
from django_tenants.utils import tenant_context
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User
from accounts.tenant_access import is_tenant_member
from accounts.views import _blacklist_all_refresh_tokens_for_user
from organizations.models import Domain, Organization
from profiles.models import Profile
from roles.cache import _from_database, forget_school_permissions, role_permissions
from roles.models import Permission, Role, UserRole
from staff.models import StaffMember
from students.models import Student

PASSWORD = "SecurePass1234!"
NEW_PASSWORD = "NewSecurePass5678!"


class Batch1SecurityAcceptanceTests(TransactionTestCase):
    """
    Complete end-to-end acceptance tests for Batch 1.
    Sets up two isolated tenant schemas once per test run for high performance.
    """

    SCHEMA_A = "b1_school_a"
    DOMAIN_A = "b1-a.localhost"
    SCHEMA_B = "b1_school_b"
    DOMAIN_B = "b1-b.localhost"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        connection.set_schema_to_public()
        cls._cleanup_all()

        cls.school_a = Organization.objects.create(
            schema_name=cls.SCHEMA_A, name="Batch 1 School A"
        )
        cls.domain_a = Domain.objects.create(
            domain=cls.DOMAIN_A, tenant=cls.school_a, is_primary=True
        )

        cls.school_b = Organization.objects.create(
            schema_name=cls.SCHEMA_B, name="Batch 1 School B"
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
        User.objects.filter(username__startswith="b1_").delete()

    def setUp(self):
        super().setUp()
        connection.set_schema_to_public()
        # Restore tenant & domain rows in public schema if truncated between test runs
        self.school_a = Organization.objects.filter(schema_name=self.SCHEMA_A).first()
        if not self.school_a:
            self.school_a = Organization(schema_name=self.SCHEMA_A, name="Batch 1 School A")
            self.school_a.auto_create_schema = False
            self.school_a.save()
        self.domain_a, _ = Domain.objects.get_or_create(
            domain=self.DOMAIN_A, defaults={"tenant": self.school_a, "is_primary": True}
        )

        self.school_b = Organization.objects.filter(schema_name=self.SCHEMA_B).first()
        if not self.school_b:
            self.school_b = Organization(schema_name=self.SCHEMA_B, name="Batch 1 School B")
            self.school_b.auto_create_schema = False
            self.school_b.save()
        self.domain_b, _ = Domain.objects.get_or_create(
            domain=self.DOMAIN_B, defaults={"tenant": self.school_b, "is_primary": True}
        )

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
                    "local_username": local_username,
                },
            )
            return profile

    def _give_role(self, school, user, slug, codenames=()):
        with tenant_context(school):
            role, _ = Role.objects.get_or_create(
                slug=slug, defaults={"name": slug.title(), "is_system_role": False}
            )
            if codenames:
                perms = []
                for code in codenames:
                    p, _ = Permission.objects.get_or_create(
                        codename=code,
                        defaults={"name": code, "module": "General"},
                    )
                    perms.append(p)
                role.permissions.set(perms)
            user_role, _ = UserRole.objects.get_or_create(
                user=user, role=role, defaults={"is_active": True}
            )
            return user_role

    def _client_for(self, user, host):
        connection.set_schema_to_public()
        client = APIClient()
        refresh = RefreshToken.for_user(user)
        client.cookies["access_token"] = str(refresh.access_token)
        client.cookies["refresh_token"] = str(refresh)
        client.defaults["HTTP_HOST"] = host
        return client, refresh

    # =========================================================================
    # STF-001: Staff Termination & Tenant Access Revocation
    # =========================================================================

    def test_b1_stf_01_terminate_staff_action(self):
        """TEST-B1-STF-01: Terminate staff sets is_active=False on staff and roles."""
        user = self._make_user(f"b1_stf1_{uuid.uuid4().hex[:6]}")
        profile = self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="teacher", codenames=["view_staff"])

        with tenant_context(self.school_a):
            staff, _ = StaffMember.objects.get_or_create(
                profile=profile, defaults={"employee_id": f"EMP-{uuid.uuid4().hex[:6]}"}
            )

        admin = self._make_user(f"b1_adm_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_a, admin)
        self._give_role(
            self.school_a, admin, slug="admin", codenames=["delete_staff", "view_staff"]
        )

        client, _ = self._client_for(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            res = client.post(
                f"/api/staff/members/{staff.id}/terminate/",
                HTTP_HOST=self.DOMAIN_A,
            )

        self.assertEqual(res.status_code, status.HTTP_200_OK)

        with tenant_context(self.school_a):
            staff.refresh_from_db()
            self.assertFalse(staff.is_active)
            roles = UserRole.objects.filter(user=user)
            self.assertTrue(roles.exists())
            for r in roles:
                self.assertFalse(r.is_active)

    def test_b1_stf_02_terminated_access_token_rejected_immediately(self):
        """TEST-B1-STF-02: Pre-existing access token receives 401 on next request."""
        user = self._make_user(f"b1_stf2_{uuid.uuid4().hex[:6]}")
        profile = self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="teacher", codenames=["view_staff"])

        with tenant_context(self.school_a):
            staff, _ = StaffMember.objects.get_or_create(
                profile=profile, defaults={"employee_id": f"EMP-{uuid.uuid4().hex[:6]}"}
            )

        # Obtain client with active access token
        client, refresh = self._client_for(user, self.DOMAIN_A)

        # Before termination, user is active tenant member
        with tenant_context(self.school_a):
            self.assertTrue(is_tenant_member(user))

        # Terminate staff
        with tenant_context(self.school_a):
            staff.is_active = False
            staff.save()
            UserRole.objects.filter(user=user).update(is_active=False)

        # On the immediate next request, access token is rejected
        with tenant_context(self.school_a):
            self.assertFalse(is_tenant_member(user))
            res = client.get("/api/auth/me/", HTTP_HOST=self.DOMAIN_A)
            self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_b1_stf_03_token_refresh_on_terminated_tenant_rejected(self):
        """TEST-B1-STF-03: Refresh attempt on terminated tenant returns 401."""
        user = self._make_user(f"b1_stf3_{uuid.uuid4().hex[:6]}")
        profile = self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="teacher")

        with tenant_context(self.school_a):
            staff, _ = StaffMember.objects.get_or_create(
                profile=profile, defaults={"employee_id": f"EMP-{uuid.uuid4().hex[:6]}"}
            )

        client, refresh = self._client_for(user, self.DOMAIN_A)

        # Terminate staff in School A
        with tenant_context(self.school_a):
            staff.is_active = False
            staff.save()
            UserRole.objects.filter(user=user).update(is_active=False)

        with tenant_context(self.school_a):
            res = client.post("/api/auth/refresh/", HTTP_HOST=self.DOMAIN_A)
            self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_b1_stf_04_tenant_scoped_termination_preserves_school_b(self):
        """TEST-B1-STF-04: Terminating staff in School A leaves School B sessions active."""
        user = self._make_user(f"b1_stf4_{uuid.uuid4().hex[:6]}")

        # School A: Staff
        profile_a = self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="teacher", codenames=["view_staff"])
        with tenant_context(self.school_a):
            staff_a, _ = StaffMember.objects.get_or_create(
                profile=profile_a, defaults={"employee_id": f"EMP-A-{uuid.uuid4().hex[:6]}"}
            )

        # School B: Instructor
        profile_b = self._make_profile(self.school_b, user)
        self._give_role(self.school_b, user, slug="instructor", codenames=["view_staff"])
        with tenant_context(self.school_b):
            staff_b, _ = StaffMember.objects.get_or_create(
                profile=profile_b, defaults={"employee_id": f"EMP-B-{uuid.uuid4().hex[:6]}"}
            )

        client_b, refresh_b = self._client_for(user, self.DOMAIN_B)

        # Terminate in School A
        with tenant_context(self.school_a):
            staff_a.is_active = False
            staff_a.save()
            UserRole.objects.filter(user=user).update(is_active=False)

        # Assert School B is completely preserved
        with tenant_context(self.school_b):
            staff_b.refresh_from_db()
            self.assertTrue(staff_b.is_active)
            self.assertTrue(UserRole.objects.filter(user=user, is_active=True).exists())
            self.assertTrue(is_tenant_member(user))

            # Refresh token still valid on School B
            res_refresh = client_b.post("/api/auth/refresh/", HTTP_HOST=self.DOMAIN_B)
            self.assertEqual(res_refresh.status_code, status.HTTP_200_OK)

            # API requests still succeed on School B
            res_me = client_b.get("/api/auth/me/", HTTP_HOST=self.DOMAIN_B)
            self.assertEqual(res_me.status_code, status.HTTP_200_OK)

    def test_b1_stf_05_dual_role_parent_access_preserved(self):
        """TEST-B1-STF-05: Terminating employment preserves active parent role."""
        user = self._make_user(f"b1_stf5_{uuid.uuid4().hex[:6]}")
        profile = self._make_profile(self.school_a, user)

        # User has two roles in School A: teacher and parent
        self._give_role(self.school_a, user, slug="staff", codenames=["view_staff"])
        self._give_role(
            self.school_a, user, slug="parent", codenames=["view_own_children"]
        )

        with tenant_context(self.school_a):
            staff, _ = StaffMember.objects.get_or_create(
                profile=profile, defaults={"employee_id": f"EMP-{uuid.uuid4().hex[:6]}"}
            )

        admin = self._make_user(f"b1_adm5_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, slug="admin", codenames=["delete_staff"])

        client, _ = self._client_for(admin, self.DOMAIN_A)

        # Terminate employment only (revoke_all_roles=False)
        with tenant_context(self.school_a):
            res = client.post(
                f"/api/staff/members/{staff.id}/terminate/",
                data={"revoke_all_roles": False},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK)

            # Staff role is inactive; Parent role is active
            self.assertFalse(
                UserRole.objects.get(user=user, role__slug="staff").is_active
            )
            self.assertTrue(
                UserRole.objects.get(user=user, role__slug="parent").is_active
            )

            # User is still a tenant member (via parent role)
            self.assertTrue(is_tenant_member(user))

    @override_settings(PERMISSION_CACHE_SECONDS=300)
    def test_b1_stf_06_permission_cache_invalidation_post_commit(self):
        """TEST-B1-STF-06: Permission cache bumps version post-commit."""
        schema = self.SCHEMA_A
        with tenant_context(self.school_a):
            old_version = cache.get(f"permver:{schema}", 0)
            with transaction.atomic():
                transaction.on_commit(lambda: forget_school_permissions(schema))
                # Inside uncommitted transaction, version has not changed
                self.assertEqual(cache.get(f"permver:{schema}", 0), old_version)

        # After commit, version is incremented
        new_version = cache.get(f"permver:{schema}", 0)
        self.assertGreater(new_version, old_version)

    def test_b1_stf_07_inactive_roles_excluded_from_permission_computation(self):
        """TEST-B1-STF-07: _from_database excludes inactive UserRole rows."""
        user = self._make_user(f"b1_stf7_{uuid.uuid4().hex[:6]}")
        self._give_role(
            self.school_a, user, slug="teacher", codenames=["delete_staff"]
        )

        with tenant_context(self.school_a):
            # Active role grants permissions
            granted = _from_database(user)
            self.assertIn("teacher", granted)
            self.assertIn("delete_staff", granted["teacher"])

            # Deactivate role
            UserRole.objects.filter(user=user).update(is_active=False)

            # Inactive role is strictly excluded
            granted_after = _from_database(user)
            self.assertNotIn("teacher", granted_after)

    # =========================================================================
    # MT-005: Student Deletion Cross-Schema Decoupling
    # =========================================================================

    def test_b1_mt_01_student_delete_preserves_global_user(self):
        """TEST-B1-MT-01: Deleting a student does NOT delete accounts.User."""
        user = self._make_user(f"b1_stu1_{uuid.uuid4().hex[:6]}")
        profile = self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="student")

        with tenant_context(self.school_a):
            student = Student.objects.create(
                profile=profile, enrollment_id=f"ENR-{uuid.uuid4().hex[:6]}"
            )

        admin = self._make_user(f"b1_adm_stu_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, slug="admin", codenames=["delete_student"])

        client, _ = self._client_for(admin, self.DOMAIN_A)

        with tenant_context(self.school_a):
            res = client.delete(
                f"/api/students/detail/{student.id}/",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
            self.assertFalse(Student.objects.filter(id=student.id).exists())

        # CRITICAL ASSERTION: Global User in public schema STILL EXISTS!
        connection.set_schema_to_public()
        self.assertTrue(User.objects.filter(id=user.id).exists())
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_b1_mt_02_student_delete_in_school_a_preserves_school_b(self):
        """TEST-B1-MT-02: Deleting student in School A leaves School B intact."""
        user = self._make_user(f"b1_stu2_{uuid.uuid4().hex[:6]}")

        # School A: Student
        profile_a = self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="student")
        with tenant_context(self.school_a):
            student_a = Student.objects.create(
                profile=profile_a, enrollment_id=f"ENR-A-{uuid.uuid4().hex[:6]}"
            )

        # School B: Student
        profile_b = self._make_profile(self.school_b, user)
        self._give_role(self.school_b, user, slug="student")
        with tenant_context(self.school_b):
            student_b = Student.objects.create(
                profile=profile_b, enrollment_id=f"ENR-B-{uuid.uuid4().hex[:6]}"
            )

        admin = self._make_user(f"b1_adm_stu2_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, slug="admin", codenames=["delete_student"])
        client, _ = self._client_for(admin, self.DOMAIN_A)

        # Delete student in School A
        with tenant_context(self.school_a):
            res = client.delete(
                f"/api/students/detail/{student_a.id}/",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)

        # Verify School B is completely unharmed
        with tenant_context(self.school_b):
            self.assertTrue(Student.objects.filter(id=student_b.id).exists())
            self.assertTrue(Profile.objects.filter(id=profile_b.id).exists())
            self.assertTrue(UserRole.objects.filter(user=user, is_active=True).exists())

        connection.set_schema_to_public()
        self.assertTrue(User.objects.filter(id=user.id).exists())

    def test_b1_mt_03_student_delete_with_protected_records_returns_400(self):
        """TEST-B1-MT-03: ProtectedError returns HTTP 400 and preserves data."""
        user = self._make_user(f"b1_stu3_{uuid.uuid4().hex[:6]}")
        profile = self._make_profile(self.school_a, user)

        with tenant_context(self.school_a):
            student = Student.objects.create(
                profile=profile, enrollment_id=f"ENR-{uuid.uuid4().hex[:6]}"
            )

        admin = self._make_user(f"b1_adm_stu3_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, slug="admin", codenames=["delete_student"])
        client, _ = self._client_for(admin, self.DOMAIN_A)

        # Mock ProtectedError on student.delete
        with tenant_context(self.school_a):
            with mock.patch.object(
                Student, "delete", side_effect=models.ProtectedError("Protected", [student])
            ):
                res = client.delete(
                    f"/api/students/detail/{student.id}/",
                    HTTP_HOST=self.DOMAIN_A,
                )
                self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("other protected records exist", res.data.get("error", ""))

            # Student still exists
            self.assertTrue(Student.objects.filter(id=student.id).exists())

    def test_b1_mt_04_student_delete_preserves_shared_profile(self):
        """TEST-B1-MT-04: Student sharing profile with staff does not delete profile."""
        user = self._make_user(f"b1_stu4_{uuid.uuid4().hex[:6]}")
        profile = self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="student")

        with tenant_context(self.school_a):
            student = Student.objects.create(
                profile=profile, enrollment_id=f"ENR-{uuid.uuid4().hex[:6]}"
            )
            # Create a linked staff record sharing the same profile
            staff, _ = StaffMember.objects.get_or_create(
                profile=profile, defaults={"employee_id": f"EMP-{uuid.uuid4().hex[:6]}"}
            )

        admin = self._make_user(f"b1_adm_stu4_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, slug="admin", codenames=["delete_student"])
        client, _ = self._client_for(admin, self.DOMAIN_A)

        with tenant_context(self.school_a):
            res = client.delete(
                f"/api/students/detail/{student.id}/",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
            # Student is deleted
            self.assertFalse(Student.objects.filter(id=student.id).exists())
            # Profile and StaffMember are PRESERVED!
            self.assertTrue(Profile.objects.filter(id=profile.id).exists())
            self.assertTrue(StaffMember.objects.filter(id=staff.id).exists())

    # =========================================================================
    # ACC-001: Password Change & Token Blacklisting
    # =========================================================================

    def test_b1_acc_01_password_change_blacklists_all_refresh_tokens(self):
        """TEST-B1-ACC-01: Password change blacklists all outstanding tokens."""
        user = self._make_user(f"b1_acc1_{uuid.uuid4().hex[:6]}")
        profile = self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="staff")

        # Mint two refresh tokens (e.g. laptop and phone)
        token1 = RefreshToken.for_user(user)
        token2 = RefreshToken.for_user(user)

        client, _ = self._client_for(user, self.DOMAIN_A)

        with tenant_context(self.school_a):
            res = client.post(
                "/api/auth/change-password/",
                data={"new_password": NEW_PASSWORD},
                format="json",
                HTTP_HOST=self.DOMAIN_A,
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Both tokens are now in BlacklistedToken
        connection.set_schema_to_public()
        blacklisted_tokens = BlacklistedToken.objects.filter(
            token__user=user
        ).values_list("token__token", flat=True)
        self.assertIn(str(token1), blacklisted_tokens)
        self.assertIn(str(token2), blacklisted_tokens)

        # Authenticate with new password succeeds; old password fails
        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))
        self.assertFalse(user.check_password(PASSWORD))

    def test_b1_acc_02_password_change_blacklisting_failure_rolls_back(self):
        """TEST-B1-ACC-02: Failure during blacklisting rolls back password change."""
        user = self._make_user(f"b1_acc2_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="staff")

        client, _ = self._client_for(user, self.DOMAIN_A)

        # Mock blacklisting to raise exception
        with mock.patch(
            "accounts.views._blacklist_all_refresh_tokens_for_user",
            side_effect=RuntimeError("Database lock conflict during blacklist"),
        ):
            with self.assertRaises(RuntimeError):
                with tenant_context(self.school_a):
                    client.post(
                        "/api/auth/change-password/",
                        data={"new_password": NEW_PASSWORD},
                        format="json",
                        HTTP_HOST=self.DOMAIN_A,
                    )

        # Transaction rolled back: old password remains active!
        connection.set_schema_to_public()
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.check_password(NEW_PASSWORD))

    # =========================================================================
    # ACC-002: Tenant Authentication Timing & Membership Hardening
    # =========================================================================

    def test_b1_acc_03_inactive_user_login_rejected(self):
        """TEST-B1-ACC-03: Inactive accounts (is_active=False) cannot authenticate."""
        user = self._make_user(f"b1_inact_{uuid.uuid4().hex[:6]}", is_active=False)
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="staff")

        with tenant_context(self.school_a):
            authenticated = authenticate(
                username=user.username, password=PASSWORD
            )
            self.assertIsNone(authenticated)

    def test_b1_acc_04_cross_tenant_login_rejected(self):
        """TEST-B1-ACC-04: User belonging strictly to School B cannot log into School A."""
        user = self._make_user(f"b1_cross_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_b, user)
        self._give_role(self.school_b, user, slug="staff")

        # Attempt login inside School A
        with tenant_context(self.school_a):
            authenticated = authenticate(
                username=user.username, password=PASSWORD
            )
            self.assertIsNone(authenticated)

        # Attempt login inside School B succeeds
        with tenant_context(self.school_b):
            authenticated_b = authenticate(
                username=user.username, password=PASSWORD
            )
            self.assertEqual(authenticated_b, user)

    def test_b1_acc_05_timing_defense_dummy_hasher_executed(self):
        """TEST-B1-ACC-05: Nonexistent user triggers dummy password hashing."""
        with tenant_context(self.school_a):
            with mock.patch.object(User, "set_password") as mock_set_pwd:
                res = authenticate(
                    username="nonexistent_user_xyz_1234", password="WrongPassword99!"
                )
                self.assertIsNone(res)
                # Dummy hasher was invoked once
                self.assertTrue(mock_set_pwd.called)

    def test_b1_acc_06_superuser_tenant_login_preserved(self):
        """TEST-B1-ACC-06: Platform superuser can authenticate in tenant context."""
        super_user = self._make_user(f"b1_sup_{uuid.uuid4().hex[:6]}", is_superuser=True)

        with tenant_context(self.school_a):
            authenticated = authenticate(
                username=super_user.username, password=PASSWORD
            )
            self.assertEqual(authenticated, super_user)

    # =========================================================================
    # Review fixes: case-only duplicate accounts, local usernames that match a global one, and staying signed in
    # after changing a password.
    # =========================================================================

    def test_b1_rev_01_accounts_differing_only_in_case_never_crash_login(self):
        tag = uuid.uuid4().hex[:6]
        lower = self._make_user(f"b1_case_{tag}")
        upper = self._make_user(f"B1_CASE_{tag}")
        for u in (lower, upper):
            self._make_profile(self.school_a, u)
            self._give_role(self.school_a, u, slug="staff")
        with tenant_context(self.school_a):
            self.assertEqual(authenticate(username=lower.username, password=PASSWORD), lower)
            self.assertEqual(authenticate(username=upper.username, password=PASSWORD), upper)
            self.assertIsNone(authenticate(username=f"B1_case_{tag}", password=PASSWORD),
                              "ambiguous and no exact match: nobody, never a server error")

    def test_b1_rev_02_a_local_username_does_not_hide_a_global_one(self):
        tag = uuid.uuid4().hex[:6]
        name = f"b1_priya_{tag}"
        local = self._make_user(f"b1_local_{tag}")
        local.set_password("SomethingElse987!")
        local.save()
        self._make_profile(self.school_a, local, local_username=name)
        self._give_role(self.school_a, local, slug="staff")
        global_user = self._make_user(name)
        self._make_profile(self.school_a, global_user)
        self._give_role(self.school_a, global_user, slug="staff")
        with tenant_context(self.school_a):
            self.assertEqual(authenticate(username=name, password=PASSWORD), global_user)
            self.assertEqual(authenticate(username=name, password="SomethingElse987!"), local)

    def test_b1_rev_03_changing_the_password_keeps_this_browser_signed_in(self):
        user = self._make_user(f"b1_keep_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="staff")
        client, old_refresh = self._client_for(user, self.DOMAIN_A)
        with tenant_context(self.school_a):
            res = client.post("/api/auth/change-password/", data={"new_password": NEW_PASSWORD}, format="json",
                              HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        fresh = res.cookies.get("refresh_token")
        self.assertIsNotNone(fresh, "a new session is issued")
        self.assertNotEqual(fresh.value, str(old_refresh))
        connection.set_schema_to_public()
        self.assertFalse(BlacklistedToken.objects.filter(token__token=fresh.value).exists())
        self.assertTrue(BlacklistedToken.objects.filter(token__token=str(old_refresh)).exists())

    def test_b1_rev_04_form_data_false_keeps_other_roles_on_termination(self):
        user = self._make_user(f"b1_form_{uuid.uuid4().hex[:6]}")
        profile = self._make_profile(self.school_a, user)
        self._give_role(self.school_a, user, slug="staff", codenames=["view_staff"])
        self._give_role(self.school_a, user, slug="parent", codenames=["view_own_children"])
        with tenant_context(self.school_a):
            staff, _ = StaffMember.objects.get_or_create(
                profile=profile, defaults={"employee_id": f"EMP-{uuid.uuid4().hex[:6]}"})
        admin = self._make_user(f"b1_admf_{uuid.uuid4().hex[:6]}")
        self._make_profile(self.school_a, admin)
        self._give_role(self.school_a, admin, slug="admin", codenames=["delete_staff"])
        client, _ = self._client_for(admin, self.DOMAIN_A)
        with tenant_context(self.school_a):
            res = client.post(f"/api/staff/members/{staff.id}/terminate/", data={"revoke_all_roles": "false"},
                              format="multipart", HTTP_HOST=self.DOMAIN_A)
            self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
            self.assertTrue(UserRole.objects.get(user=user, role__slug="parent").is_active,
                            'the text "false" means false')
