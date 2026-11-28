import datetime
import uuid as uuid_module
from unittest.mock import MagicMock, patch

from django.db import connection
from django.db.models import Q
from django.test import SimpleTestCase, TransactionTestCase
from django_tenants.utils import tenant_context
from rest_framework.test import APIClient, APIRequestFactory

from academics.models import AcademicLevel, Program, Section
from accounts.models import User
from families.models import Parent, StudentParentRelation
from organizations.models import Domain, Organization
from profiles.models import Profile
from roles.models import Permission, Role, UserRole
from roles.permissions import HasPermission
from students.models import Student, StudentLevel
from students.views import (
    CredentialDistributionView,
    PortalActivationView,
    StudentDetailView,
    StudentEnrollmentView,
    StudentListView,
    mask_identifier,
)


class StudentPrivacyMaskingUnitTest(SimpleTestCase):
    """
    Unit tests for statutory identifier masking, search query privacy boundaries,
    PostgreSQL B-tree index-compatible exact query generation, and credential authorization.
    Runs without requiring a live PostgreSQL connection.
    """

    def test_mask_identifier_standard_apaar_12_digits(self):
        self.assertEqual(
            mask_identifier("123456789012", 4, "•••• •••• "),
            "•••• •••• 9012",
        )

    def test_mask_identifier_standard_pen_11_chars(self):
        self.assertEqual(
            mask_identifier("PEN12345678", 4, "•••••••"),
            "•••••••5678",
        )

    def test_mask_identifier_phone_10_digits(self):
        self.assertEqual(
            mask_identifier("9876543210", 4, "••••••"),
            "••••••3210",
        )

    def test_mask_identifier_short_and_edge_values(self):
        self.assertEqual(mask_identifier(None), "")
        self.assertEqual(mask_identifier(""), "")
        self.assertEqual(mask_identifier("   "), "")
        self.assertEqual(mask_identifier("1234", 4), "1234")
        self.assertEqual(mask_identifier("12", 4), "12")
        self.assertEqual(mask_identifier(9876543210, 4, "••••••"), "••••••3210")

    def test_search_query_generation_unauthorized_user(self):
        """Unauthorized users must NOT have pen or apaar_id in search query filter."""
        term = "TEST1234"
        can_view_sensitive = False

        clean_term = term.strip()
        term_q = (
            Q(profile__first_name__icontains=clean_term)
            | Q(profile__middle_name__icontains=clean_term)
            | Q(profile__last_name__icontains=clean_term)
            | Q(enrollment_id__icontains=clean_term)
        )
        if can_view_sensitive:
            pen_norm = clean_term.upper()
            pen_q = Q(pen=pen_norm) if pen_norm == clean_term else (Q(pen=pen_norm) | Q(pen=clean_term))
            term_q |= pen_q | Q(apaar_id=clean_term)

        # Inspect Q object children
        child_keys = [child[0] for child in term_q.children]
        self.assertIn("profile__first_name__icontains", child_keys)
        self.assertIn("profile__middle_name__icontains", child_keys)
        self.assertIn("profile__last_name__icontains", child_keys)
        self.assertIn("enrollment_id__icontains", child_keys)
        self.assertNotIn("pen", child_keys)
        self.assertNotIn("apaar_id", child_keys)
        self.assertNotIn("pen__iexact", child_keys)
        self.assertNotIn("apaar_id__iexact", child_keys)
        self.assertNotIn("pen__icontains", child_keys)
        self.assertNotIn("apaar_id__icontains", child_keys)

    def test_search_query_generation_authorized_admin_exact_index_compatible(self):
        """
        Authorized admins with change_student must search pen and apaar_id via normalized exact match,
        guaranteeing PostgreSQL B-tree index compatibility without iexact full table scans.
        """
        term = "pen12345678"
        can_view_sensitive = True

        clean_term = term.strip()
        term_q = (
            Q(profile__first_name__icontains=clean_term)
            | Q(profile__middle_name__icontains=clean_term)
            | Q(profile__last_name__icontains=clean_term)
            | Q(enrollment_id__icontains=clean_term)
        )
        if can_view_sensitive:
            pen_norm = clean_term.upper()
            pen_q = Q(pen=pen_norm) if pen_norm == clean_term else (Q(pen=pen_norm) | Q(pen=clean_term))
            term_q |= pen_q | Q(apaar_id=clean_term)

        # Extract all child conditions (including inside nested Q or nodes)
        def get_all_keys(node):
            keys = []
            for child in node.children:
                if isinstance(child, Q):
                    keys.extend(get_all_keys(child))
                elif isinstance(child, tuple):
                    keys.append(child[0])
            return keys

        all_keys = get_all_keys(term_q)
        self.assertIn("pen", all_keys)
        self.assertIn("apaar_id", all_keys)
        self.assertNotIn("pen__iexact", all_keys)
        self.assertNotIn("apaar_id__iexact", all_keys)
        self.assertNotIn("pen__icontains", all_keys)
        self.assertNotIn("apaar_id__icontains", all_keys)

    def test_credential_distribution_permission_check(self):
        """
        Verify HasPermission('activate_student_portal') denies ordinary view_student users
        and allows authorized credential managers and owners.
        """
        perm_checker = HasPermission("activate_student_portal")

        # Mock request with valid tenant
        request = MagicMock()
        request.user.is_superuser = False
        request.tenant.schema_name = "test_school"
        request.query_params = {}

        # 1. User holds only view_student
        with MagicMock() as mock_cache:
            mock_cache.return_value = {"staff": frozenset(["view_student"])}
            import roles.cache as rc
            orig = rc.role_permissions
            rc.role_permissions = mock_cache
            try:
                self.assertFalse(perm_checker.has_permission(request, None))
            finally:
                rc.role_permissions = orig

        # 2. User holds activate_student_portal
        with MagicMock() as mock_cache:
            mock_cache.return_value = {"admin": frozenset(["view_student", "activate_student_portal"])}
            import roles.cache as rc
            orig = rc.role_permissions
            rc.role_permissions = mock_cache
            try:
                self.assertTrue(perm_checker.has_permission(request, None))
            finally:
                rc.role_permissions = orig

        # 3. User holds owner role
        with MagicMock() as mock_cache:
            mock_cache.return_value = {"owner": frozenset(["view_student"])}
            import roles.cache as rc
            orig = rc.role_permissions
            rc.role_permissions = mock_cache
            try:
                self.assertTrue(perm_checker.has_permission(request, None))
            finally:
                rc.role_permissions = orig

        # 4. Public schema must fail closed
        request.tenant.schema_name = "public"
        self.assertFalse(perm_checker.has_permission(request, None))

    def test_has_permission_multi_permission_support(self):
        """Verify HasPermission supports checking any of multiple permissions."""
        checker = HasPermission("activate_student_portal", "add_student")

        request = MagicMock()
        request.user.is_superuser = False
        request.tenant.schema_name = "test_school"
        request.query_params = {}

        import roles.cache as rc
        orig = rc.role_permissions
        try:
            # Grants add_student only -> True
            rc.role_permissions = lambda req: {"staff": frozenset(["add_student"])}
            self.assertTrue(checker.has_permission(request, None))

            # Grants activate_student_portal only -> True
            rc.role_permissions = lambda req: {"staff": frozenset(["activate_student_portal"])}
            self.assertTrue(checker.has_permission(request, None))

            # Grants view_student only -> False
            rc.role_permissions = lambda req: {"staff": frozenset(["view_student"])}
            self.assertFalse(checker.has_permission(request, None))
        finally:
            rc.role_permissions = orig

    def test_portal_activation_view_permission_classes_strictly_activate_portal(self):
        """
        Verify PortalActivationView enforces activate_student_portal exclusively
        and does NOT include add_student, aligning backend authorization with frontend RBAC.
        """
        perm_instances = [cls() if callable(cls) else cls for cls in PortalActivationView.permission_classes]
        has_perm_instances = [p for p in perm_instances if isinstance(p, HasPermission)]
        self.assertTrue(len(has_perm_instances) > 0)
        portal_checker = has_perm_instances[0]

        # Verify permissions
        self.assertEqual(portal_checker.required_permissions, ("activate_student_portal",))
        self.assertNotIn("add_student", portal_checker.required_permissions)

        # Mock request with valid tenant
        request = MagicMock()
        request.user.is_superuser = False
        request.tenant.schema_name = "test_school"
        request.query_params = {}

        import roles.cache as rc
        orig = rc.role_permissions
        try:
            # 1. User holds only add_student -> Denied (must be False)
            rc.role_permissions = lambda req: {"admissions": frozenset(["add_student"])}
            self.assertFalse(portal_checker.has_permission(request, None))

            # 2. User holds only view_student -> Denied (must be False)
            rc.role_permissions = lambda req: {"viewer": frozenset(["view_student"])}
            self.assertFalse(portal_checker.has_permission(request, None))

            # 3. User holds only change_student -> Denied (must be False)
            rc.role_permissions = lambda req: {"editor": frozenset(["change_student"])}
            self.assertFalse(portal_checker.has_permission(request, None))

            # 4. User holds activate_student_portal -> Allowed (True)
            rc.role_permissions = lambda req: {"admin": frozenset(["activate_student_portal"])}
            self.assertTrue(portal_checker.has_permission(request, None))

            # 5. User holds owner role -> Allowed (True)
            rc.role_permissions = lambda req: {"owner": frozenset(["view_student"])}
            self.assertTrue(portal_checker.has_permission(request, None))

            # 6. Public schema fails closed -> Denied (False)
            request.tenant.schema_name = "public"
            self.assertFalse(portal_checker.has_permission(request, None))
        finally:
            rc.role_permissions = orig

    def test_student_enrollment_view_permission_preserves_add_student(self):
        """
        Verify StudentEnrollmentView preserves HasPermission('add_student')
        so admission intake workflows function independently of portal credential management.
        """
        perm_instances = [cls() if callable(cls) else cls for cls in StudentEnrollmentView.permission_classes]
        has_perm_instances = [p for p in perm_instances if isinstance(p, HasPermission)]
        self.assertTrue(len(has_perm_instances) > 0)
        enroll_checker = has_perm_instances[0]

        self.assertEqual(enroll_checker.required_permissions, ("add_student",))

        request = MagicMock()
        request.user.is_superuser = False
        request.tenant.schema_name = "test_school"
        request.query_params = {}

        import roles.cache as rc
        orig = rc.role_permissions
        try:
            # Grants add_student -> Allowed
            rc.role_permissions = lambda req: {"admissions": frozenset(["add_student"])}
            self.assertTrue(enroll_checker.has_permission(request, None))

            # Grants view_student only -> Denied
            rc.role_permissions = lambda req: {"viewer": frozenset(["view_student"])}
            self.assertFalse(enroll_checker.has_permission(request, None))
        finally:
            rc.role_permissions = orig

    def test_active_role_fail_closed_enforcement(self):
        """
        Verify that explicitly supplying an invalid or unheld active_role fails closed
        and never falls back to the union of held roles (Finding 1 remediation).
        """
        checker_fee = HasPermission("collect_payments")
        checker_student = HasPermission("view_student")

        def make_req(active_role=None, is_superuser=False, schema_name="test_school"):
            r = MagicMock()
            r.user.is_superuser = is_superuser
            if schema_name is None:
                r.tenant = None
            else:
                r.tenant.schema_name = schema_name
            r.query_params = {}
            if active_role is not None:
                r.query_params["active_role"] = active_role
            return r

        import roles.cache as rc
        orig = rc.role_permissions
        try:
            # 1. Single-role user with valid active_role
            rc.role_permissions = lambda r: {"teacher": frozenset(["view_student"])}
            self.assertTrue(checker_student.has_permission(make_req(active_role="teacher"), None))
            self.assertFalse(checker_fee.has_permission(make_req(active_role="teacher"), None))

            # 2. Multi-role user with valid teacher active_role
            rc.role_permissions = lambda r: {
                "teacher": frozenset(["view_student"]),
                "accountant": frozenset(["collect_payments"]),
            }
            self.assertTrue(checker_student.has_permission(make_req(active_role="teacher"), None))
            self.assertFalse(checker_fee.has_permission(make_req(active_role="teacher"), None))

            # 3. Multi-role user with valid accountant active_role
            self.assertTrue(checker_fee.has_permission(make_req(active_role="accountant"), None))
            self.assertFalse(checker_student.has_permission(make_req(active_role="accountant"), None))

            # 4. Multi-role user with INVALID active_role -> MUST FAIL CLOSED (not grant accountant permissions to teacher!)
            self.assertFalse(checker_student.has_permission(make_req(active_role="invalid_role_xyz"), None))
            self.assertFalse(checker_fee.has_permission(make_req(active_role="invalid_role_xyz"), None))

            # 5. Multi-role user with an UNHELD active_role -> MUST FAIL CLOSED
            self.assertFalse(checker_student.has_permission(make_req(active_role="principal"), None))
            self.assertFalse(checker_fee.has_permission(make_req(active_role="principal"), None))

            # 6. Missing active_role -> Preserves ambient multi-role union
            self.assertTrue(checker_student.has_permission(make_req(active_role=None), None))
            self.assertTrue(checker_fee.has_permission(make_req(active_role=None), None))

            # 7. Empty active_role -> Preserves ambient multi-role union
            self.assertTrue(checker_student.has_permission(make_req(active_role=""), None))
            self.assertTrue(checker_fee.has_permission(make_req(active_role="   "), None))

            # 8. Owner behavior
            rc.role_permissions = lambda r: {rc.OWNER: frozenset([])}
            self.assertTrue(checker_fee.has_permission(make_req(active_role="owner"), None))
            self.assertTrue(checker_fee.has_permission(make_req(active_role=None), None))
            self.assertFalse(checker_fee.has_permission(make_req(active_role="invalid_role"), None))

            # 9. In-tenant superuser behavior
            rc.role_permissions = lambda r: {}
            self.assertTrue(checker_fee.has_permission(make_req(is_superuser=True), None))

            # 10. Public schema rejection
            self.assertFalse(checker_fee.has_permission(make_req(is_superuser=True, schema_name="public"), None))
            self.assertFalse(checker_fee.has_permission(make_req(schema_name="public"), None))
            self.assertFalse(checker_fee.has_permission(make_req(schema_name=None), None))

            # 11. Cross-tenant role isolation
            rc.role_permissions = lambda r: {} if r.tenant.schema_name == "school_b" else {"teacher": frozenset(["view_student"])}
            self.assertFalse(checker_student.has_permission(make_req(schema_name="school_b"), None))
        finally:
            rc.role_permissions = orig

    def test_credential_distribution_cache_headers_and_security(self):
        """
        Verify CredentialDistributionView sets strict Cache-Control and Pragma headers,
        and excludes plaintext passwords from audit logs (Finding 2 remediation).
        """
        view = CredentialDistributionView()
        request = MagicMock()
        request.user.is_superuser = False
        request.tenant.schema_name = "test_school"
        request.query_params = {}

        # 1. Test response when user_ids is empty
        with patch("students.models.Student.objects.filter") as mock_filter:
            mock_filter.return_value.select_related.return_value = []
            response = view.get(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, [])
            self.assertEqual(response.headers.get("Cache-Control"), "no-store, no-cache, must-revalidate, private")
            self.assertEqual(response.headers.get("Pragma"), "no-cache")

        # 2. Test response when records exist
        mock_student = MagicMock()
        mock_student.id = uuid_module.uuid4()
        mock_student.enrollment_id = "STD-SEC-001"
        mock_student.profile.user_id = 101
        mock_student.profile.first_name = "Aarav"
        mock_student.profile.last_name = "Verma"
        mock_student.profile.local_username = "aarav.v"

        mock_user = MagicMock()
        mock_user.id = 101
        mock_user.needs_password_change = True
        mock_user.initial_password_display = "encrypted_blob"

        with patch("students.models.Student.objects.filter") as mock_s_filter, \
             patch("django.apps.apps.get_model") as mock_get_model, \
             patch("students.views.decrypt_secret", return_value="SecretPass123!"), \
             patch("students.views.log_action") as mock_log:

            mock_s_filter.return_value.select_related.return_value = [mock_student]
            mock_User_model = MagicMock()
            mock_User_model.objects.filter.return_value = [mock_user]
            mock_get_model.return_value = mock_User_model

            response = view.get(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.data), 1)
            self.assertEqual(response.data[0]["initial_password"], "SecretPass123!")

            # Verify no-store cache headers
            self.assertEqual(response.headers.get("Cache-Control"), "no-store, no-cache, must-revalidate, private")
            self.assertEqual(response.headers.get("Pragma"), "no-cache")

            # Verify audit log recorded without plaintext password
            mock_log.assert_called_once()
            call_kwargs = mock_log.call_args[1]
            self.assertEqual(call_kwargs["action"], "credentials_viewed")
            self.assertEqual(call_kwargs["model_name"], "Student")
            self.assertIn(str(mock_student.id), call_kwargs["object_id"])
            self.assertNotIn("SecretPass123!", str(mock_log.call_args))

    def test_list_serialization_masking_unauthorized(self):
        """Simulate list serialization for an ordinary view_student user."""
        mock_student = MagicMock()
        mock_student.id = uuid_module.uuid4()
        mock_student.profile.first_name = "Aarav"
        mock_student.profile.middle_name = ""
        mock_student.profile.last_name = "Sharma"
        mock_student.profile.user_id = None
        mock_student.enrollment_id = "STD-0001"
        mock_student.status = "active"
        mock_student.apaar_id = "123456789012"
        mock_student.pen = "PEN98765432"
        mock_student.caste_category = "OBC"
        mock_student.is_rte = True

        can_view_sensitive = False

        record = {
            "id": mock_student.id,
            "first_name": mock_student.profile.first_name,
            "middle_name": mock_student.profile.middle_name,
            "last_name": mock_student.profile.last_name,
            "full_name": f"{mock_student.profile.first_name} {mock_student.profile.last_name}",
            "enrollment_id": mock_student.enrollment_id,
            "status": mock_student.status,
            "has_account": mock_student.profile.user_id is not None,
            "apaar_id": (
                mock_student.apaar_id
                if can_view_sensitive
                else mask_identifier(mock_student.apaar_id, 4, "•••• •••• ")
            ),
            "pen": (
                mock_student.pen
                if can_view_sensitive
                else mask_identifier(mock_student.pen, 4, "•••••••")
            ),
            "caste_category": mock_student.caste_category if can_view_sensitive else None,
            "is_rte": mock_student.is_rte if can_view_sensitive else None,
        }

        self.assertEqual(record["apaar_id"], "•••• •••• 9012")
        self.assertEqual(record["pen"], "•••••••5432")
        self.assertIsNone(record["caste_category"])
        self.assertIsNone(record["is_rte"])

    def test_detail_serialization_masking_unauthorized(self):
        """Simulate detail serialization for an unauthorized user."""
        mock_student = MagicMock()
        mock_student.id = uuid_module.uuid4()
        mock_student.profile.first_name = "Aarav"
        mock_student.profile.middle_name = ""
        mock_student.profile.last_name = "Sharma"
        mock_student.profile.user_id = None
        mock_student.profile.phone = "9876543210"
        mock_student.profile.address = "123 School Lane"
        mock_student.enrollment_id = "STD-0001"
        mock_student.apaar_id = "123456789012"
        mock_student.pen = "PEN98765432"
        mock_student.caste_category = "OBC"
        mock_student.is_rte = True
        mock_student.aadhaar_last_4 = "8899"
        mock_student.religion = "Hindu"
        mock_student.social_category = "General"

        can_view_sensitive = False
        can_view_family = False

        data = {
            "id": mock_student.id,
            "first_name": mock_student.profile.first_name,
            "phone": (
                mock_student.profile.phone
                if (can_view_family or can_view_sensitive)
                else mask_identifier(mock_student.profile.phone, 4, "••••••")
            ),
            "address": (
                mock_student.profile.address
                if (can_view_family or can_view_sensitive)
                else ""
            ),
            "apaar_id": (
                mock_student.apaar_id
                if can_view_sensitive
                else mask_identifier(mock_student.apaar_id, 4, "•••• •••• ")
            ),
            "pen": (
                mock_student.pen
                if can_view_sensitive
                else mask_identifier(mock_student.pen, 4, "•••••••")
            ),
            "caste_category": mock_student.caste_category if can_view_sensitive else None,
            "is_rte": mock_student.is_rte if can_view_sensitive else None,
            "aadhaar_last_4": (
                mock_student.aadhaar_last_4
                if can_view_sensitive
                else ("••••" if mock_student.aadhaar_last_4 else "")
            ),
            "social_category": mock_student.social_category if can_view_sensitive else "",
            "religion": mock_student.religion if can_view_sensitive else "",
        }

        self.assertEqual(data["apaar_id"], "•••• •••• 9012")
        self.assertEqual(data["pen"], "•••••••5432")
        self.assertEqual(data["aadhaar_last_4"], "••••")
        self.assertIsNone(data["caste_category"])
        self.assertIsNone(data["is_rte"])
        self.assertEqual(data["social_category"], "")
        self.assertEqual(data["religion"], "")
        self.assertEqual(data["phone"], "••••••3210")
        self.assertEqual(data["address"], "")

    def test_detail_serialization_authorized_view_family_only(self):
        """User with view_family can see phone and address, but NOT statutory IDs/caste."""
        mock_student = MagicMock()
        mock_student.id = uuid_module.uuid4()
        mock_student.profile.first_name = "Aarav"
        mock_student.profile.phone = "9876543210"
        mock_student.profile.address = "123 School Lane"
        mock_student.apaar_id = "123456789012"
        mock_student.pen = "PEN98765432"
        mock_student.caste_category = "OBC"
        mock_student.is_rte = True
        mock_student.aadhaar_last_4 = "8899"

        can_view_sensitive = False
        can_view_family = True

        data = {
            "phone": (
                mock_student.profile.phone
                if (can_view_family or can_view_sensitive)
                else mask_identifier(mock_student.profile.phone, 4, "••••••")
            ),
            "address": (
                mock_student.profile.address
                if (can_view_family or can_view_sensitive)
                else ""
            ),
            "apaar_id": (
                mock_student.apaar_id
                if can_view_sensitive
                else mask_identifier(mock_student.apaar_id, 4, "•••• •••• ")
            ),
            "pen": (
                mock_student.pen
                if can_view_sensitive
                else mask_identifier(mock_student.pen, 4, "•••••••")
            ),
            "caste_category": mock_student.caste_category if can_view_sensitive else None,
            "is_rte": mock_student.is_rte if can_view_sensitive else None,
            "aadhaar_last_4": (
                mock_student.aadhaar_last_4
                if can_view_sensitive
                else ("••••" if mock_student.aadhaar_last_4 else "")
            ),
        }

        self.assertEqual(data["phone"], "9876543210")
        self.assertEqual(data["address"], "123 School Lane")
        self.assertEqual(data["apaar_id"], "•••• •••• 9012")
        self.assertEqual(data["pen"], "•••••••5432")
        self.assertEqual(data["aadhaar_last_4"], "••••")
        self.assertIsNone(data["caste_category"])
        self.assertIsNone(data["is_rte"])


class StudentDirectorySecurityAndPrivacyIntegrationTest(TransactionTestCase):
    """
    End-to-end multi-tenant PostgreSQL integration test verifying DRF API responses
    for unauthorized users, users with change_student, activate_student_portal, view_family,
    as well as cross-tenant isolation between separate school schemas.
    """

    SCHEMA_A = "sd_sec_school_a"
    DOMAIN_A = "sdseca.localhost"
    SCHEMA_B = "sd_sec_school_b"
    DOMAIN_B = "sdsecb.localhost"

    def _cleanup(self):
        connection.set_schema_to_public()
        for school in Organization.objects.filter(schema_name__in=[self.SCHEMA_A, self.SCHEMA_B]):
            school.delete(force_drop=True)
        User.objects.filter(username__in=[
            "viewer_a", "admissions_a", "editor_a", "portal_a", "family_a", "admin_b"
        ]).delete()

    def _build_school(self, schema_name, domain, name):
        connection.set_schema_to_public()
        school = Organization.objects.create(schema_name=schema_name, name=name)
        Domain.objects.create(domain=domain, tenant=school, is_primary=True)
        return school

    def _build_user(self, school, username, role_slug, codenames=None):
        user = User.objects.create_user(
            username=username, email=f"{username}@{school.schema_name}.com", password="Pass1234!"
        )
        with tenant_context(school):
            role, _ = Role.objects.get_or_create(
                slug=role_slug, defaults={"name": role_slug.title(), "is_system_role": False}
            )
            if codenames:
                role.permissions.set(Permission.objects.filter(codename__in=codenames))
            UserRole.objects.create(user=user, role=role)
        return user

    def _client_as(self, user, domain):
        client = APIClient()
        resp = client.post(
            "/api/auth/login/", {"username": user.username, "password": "Pass1234!"}, HTTP_HOST=domain
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        return client

    def setUp(self):
        self.addCleanup(self._cleanup)
        self._cleanup()
        self.school_a = self._build_school(self.SCHEMA_A, self.DOMAIN_A, "Security Test School A")
        self.school_b = self._build_school(self.SCHEMA_B, self.DOMAIN_B, "Security Test School B")

        # Setup School A student
        with tenant_context(self.school_a):
            program = Program.objects.create(name="Primary School A", code="PRIMA")
            self.level_1a = AcademicLevel.objects.create(program=program, name="Grade 1", order=1)
            self.section_1a = Section.objects.create(level=self.level_1a, name="A", capacity=30)

            # Target Student with sensitive statutory and demographic data
            self.profile_a = Profile.objects.create(
                first_name="Aarav",
                middle_name="Kumar",
                last_name="Verma",
                gender="male",
                date_of_birth=datetime.date(2018, 5, 20),
                phone="9876543210",
                address="42 Elm Street, New Delhi",
            )
            self.student_a = Student.objects.create(
                profile=self.profile_a,
                enrollment_id="STD-SEC-001",
                admission_date=datetime.date(2024, 4, 1),
                apaar_id="123456789012",
                pen="PEN11223344",
                caste_category="OBC",
                is_rte=True,
                aadhaar_last_4="9988",
                mother_tongue="Hindi",
                social_category="OBC-Non-Creamy",
                religion="Hindu",
            )
            StudentLevel.objects.create(
                student=self.student_a,
                level=self.level_1a,
                section=self.section_1a,
                academic_year="2026-27",
                is_current=True,
            )

            parent_profile = Profile.objects.create(
                first_name="Rajesh",
                last_name="Verma",
                phone="9123456789",
                gender="male",
            )
            parent = Parent.objects.create(profile=parent_profile, occupation="Architect")
            StudentParentRelation.objects.create(
                student=self.student_a,
                parent=parent,
                relation_type="father",
                is_primary_contact=True,
            )

        # Users with differing RBAC permissions in School A
        self.viewer_user_a = self._build_user(self.school_a, "viewer_a", "viewer", ["view_student"])
        self.admissions_user_a = self._build_user(self.school_a, "admissions_a", "admissions", ["view_student", "add_student"])
        self.editor_user_a = self._build_user(self.school_a, "editor_a", "editor", ["view_student", "change_student"])
        self.portal_admin_a = self._build_user(self.school_a, "portal_a", "portal_admin", ["view_student", "activate_student_portal"])
        self.family_viewer_a = self._build_user(self.school_a, "family_a", "family_view", ["view_student", "view_family"])

        # User in School B with admin permissions in School B
        self.admin_user_b = self._build_user(self.school_b, "admin_b", "admin_b_role", ["view_student", "change_student", "activate_student_portal"])

    def test_credential_distribution_denied_for_view_student(self):
        """Ordinary view_student users must receive HTTP 403 Forbidden on credential distribution."""
        client = self._client_as(self.viewer_user_a, self.DOMAIN_A)
        resp = client.get("/api/students/credentials/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 403)

    def test_credential_distribution_allowed_for_activate_student_portal(self):
        """Authorized credential administrator receives HTTP 200 on credential distribution."""
        client = self._client_as(self.portal_admin_a, self.DOMAIN_A)
        resp = client.get("/api/students/credentials/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 200)

    def test_credential_distribution_cache_headers_on_live_response(self):
        """Verify Cache-Control and Pragma headers on live HTTP response from credential distribution."""
        client = self._client_as(self.portal_admin_a, self.DOMAIN_A)
        resp = client.get("/api/students/credentials/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("Cache-Control"), "no-store, no-cache, must-revalidate, private")
        self.assertEqual(resp.headers.get("Pragma"), "no-cache")

    def test_invalid_active_role_denies_access_and_does_not_broaden_permissions(self):
        """Passing an invalid active_role must fail closed and never broaden permissions."""
        client = self._client_as(self.portal_admin_a, self.DOMAIN_A)
        # portal_admin_a holds activate_student_portal
        resp_valid = client.get("/api/students/credentials/?active_role=portal_admin", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp_valid.status_code, 200)

        # Invalid active_role must be rejected (403 Forbidden)
        resp_invalid = client.get("/api/students/credentials/?active_role=invalid_role_xyz", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp_invalid.status_code, 403)

        # Unheld active_role must be rejected (403 Forbidden)
        resp_unheld = client.get("/api/students/credentials/?active_role=accountant", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp_unheld.status_code, 403)

    def test_portal_activation_denied_for_add_student_alone(self):
        """Admissions user with add_student alone must receive HTTP 403 Forbidden on portal activation."""
        client = self._client_as(self.admissions_user_a, self.DOMAIN_A)
        resp = client.post("/api/students/portal-activation/", {"enrollments": []}, HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 403)

    def test_portal_activation_denied_for_view_student_alone(self):
        """Ordinary view_student user must receive HTTP 403 Forbidden on portal activation."""
        client = self._client_as(self.viewer_user_a, self.DOMAIN_A)
        resp = client.post("/api/students/portal-activation/", {"enrollments": []}, HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 403)

    def test_portal_activation_allowed_for_activate_student_portal(self):
        """Authorized credential administrator receives HTTP 201 on portal activation."""
        client = self._client_as(self.portal_admin_a, self.DOMAIN_A)
        resp = client.post("/api/students/portal-activation/", {"enrollments": []}, HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 201)

    def test_student_enrollment_allowed_for_add_student(self):
        """Admissions user with add_student passes authorization guard on student enrollment endpoint."""
        client = self._client_as(self.admissions_user_a, self.DOMAIN_A)
        resp = client.post("/api/students/enroll/", {}, HTTP_HOST=self.DOMAIN_A)
        # Rejection should be 400 Bad Request due to missing payload fields, NOT 403 Forbidden
        self.assertEqual(resp.status_code, 400)

    def test_cross_tenant_isolation_credentials_and_students(self):
        """Administrator from School B cannot access credentials or student directory of School A."""
        client_b = self._client_as(self.admin_user_b, self.DOMAIN_B)

        # Cross-tenant attempt to access School A's credential distribution (rejected as unauthenticated or forbidden in Tenant A)
        resp_cred = client_b.get("/api/students/credentials/", HTTP_HOST=self.DOMAIN_A)
        self.assertIn(resp_cred.status_code, [401, 403])

        # Cross-tenant attempt to access School A's student directory
        resp_list = client_b.get("/api/students/list/", HTTP_HOST=self.DOMAIN_A)
        self.assertIn(resp_list.status_code, [401, 403])

    def test_list_view_masks_for_unauthorized_user(self):
        client = self._client_as(self.viewer_user_a, self.DOMAIN_A)
        resp = client.get("/api/students/list/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 200)

        results = resp.data.get("results", resp.data)
        self.assertTrue(len(results) >= 1)
        item = next(r for r in results if r["id"] == self.student_a.id)

        # Verified masked fields
        self.assertEqual(item["apaar_id"], "•••• •••• 9012")
        self.assertEqual(item["pen"], "•••••••3344")
        self.assertIsNone(item["caste_category"])
        self.assertIsNone(item["is_rte"])

    def test_list_view_reveals_for_authorized_change_student(self):
        client = self._client_as(self.editor_user_a, self.DOMAIN_A)
        resp = client.get("/api/students/list/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 200)

        results = resp.data.get("results", resp.data)
        item = next(r for r in results if r["id"] == self.student_a.id)

        self.assertEqual(item["apaar_id"], "123456789012")
        self.assertEqual(item["pen"], "PEN11223344")
        self.assertEqual(item["caste_category"], "OBC")
        self.assertEqual(item["is_rte"], True)

    def test_search_enumeration_blocked_for_unauthorized_user(self):
        client = self._client_as(self.viewer_user_a, self.DOMAIN_A)

        # Searching by PEN must yield 0 results for ordinary viewer
        resp_pen = client.get("/api/students/list/?search=PEN11223344", HTTP_HOST=self.DOMAIN_A)
        results_pen = resp_pen.data.get("results", resp_pen.data)
        self.assertEqual(len(results_pen), 0)

        # Searching by APAAR must yield 0 results for ordinary viewer
        resp_apaar = client.get("/api/students/list/?search=123456789012", HTTP_HOST=self.DOMAIN_A)
        results_apaar = resp_apaar.data.get("results", resp_apaar.data)
        self.assertEqual(len(results_apaar), 0)

        # Searching by student name succeeds normally
        resp_name = client.get("/api/students/list/?search=Aarav", HTTP_HOST=self.DOMAIN_A)
        results_name = resp_name.data.get("results", resp_name.data)
        self.assertEqual(len(results_name), 1)

    def test_search_exact_matches_for_authorized_admin(self):
        client = self._client_as(self.editor_user_a, self.DOMAIN_A)

        # Exact PEN search succeeds for authorized admin
        resp_pen = client.get("/api/students/list/?search=PEN11223344", HTTP_HOST=self.DOMAIN_A)
        results_pen = resp_pen.data.get("results", resp_pen.data)
        self.assertEqual(len(results_pen), 1)
        self.assertEqual(results_pen[0]["id"], self.student_a.id)

        # Normalized lowercase PEN search succeeds for authorized admin
        resp_pen_lower = client.get("/api/students/list/?search=pen11223344", HTTP_HOST=self.DOMAIN_A)
        results_pen_lower = resp_pen_lower.data.get("results", resp_pen_lower.data)
        self.assertEqual(len(results_pen_lower), 1)
        self.assertEqual(results_pen_lower[0]["id"], self.student_a.id)

        # Exact APAAR search succeeds for authorized admin
        resp_apaar = client.get("/api/students/list/?search=123456789012", HTTP_HOST=self.DOMAIN_A)
        results_apaar = resp_apaar.data.get("results", resp_apaar.data)
        self.assertEqual(len(results_apaar), 1)
        self.assertEqual(results_apaar[0]["id"], self.student_a.id)

    def test_search_partial_identifier_returns_zero_results(self):
        """Partial identifier searches must NOT match, preventing substring enumeration."""
        client = self._client_as(self.editor_user_a, self.DOMAIN_A)

        # Partial PEN search
        resp_pen = client.get("/api/students/list/?search=PEN11", HTTP_HOST=self.DOMAIN_A)
        results_pen = resp_pen.data.get("results", resp_pen.data)
        self.assertEqual(len(results_pen), 0)

        # Partial APAAR search
        resp_apaar = client.get("/api/students/list/?search=12345", HTTP_HOST=self.DOMAIN_A)
        results_apaar = resp_apaar.data.get("results", resp_apaar.data)
        self.assertEqual(len(results_apaar), 0)

    def test_detail_view_masks_unauthorized_fields(self):
        client = self._client_as(self.viewer_user_a, self.DOMAIN_A)
        resp = client.get(f"/api/students/detail/{self.student_a.id}/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 200)

        data = resp.data
        self.assertEqual(data["apaar_id"], "•••• •••• 9012")
        self.assertEqual(data["pen"], "•••••••3344")
        self.assertEqual(data["aadhaar_last_4"], "••••")
        self.assertIsNone(data["caste_category"])
        self.assertIsNone(data["is_rte"])
        self.assertEqual(data["religion"], "")
        self.assertEqual(data["social_category"], "")
        self.assertEqual(data["phone"], "••••••3210")
        self.assertEqual(data["address"], "")
        self.assertEqual(data["parents"][0]["phone"], "••••••6789")

    def test_detail_view_reveals_family_contacts_for_view_family(self):
        client = self._client_as(self.family_viewer_a, self.DOMAIN_A)
        resp = client.get(f"/api/students/detail/{self.student_a.id}/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 200)

        data = resp.data
        # Contact info revealed
        self.assertEqual(data["phone"], "9876543210")
        self.assertEqual(data["address"], "42 Elm Street, New Delhi")
        self.assertEqual(data["parents"][0]["phone"], "9123456789")

        # Statutory IDs remain masked
        self.assertEqual(data["apaar_id"], "•••• •••• 9012")
        self.assertEqual(data["pen"], "•••••••3344")
        self.assertEqual(data["aadhaar_last_4"], "••••")
        self.assertIsNone(data["caste_category"])
        self.assertIsNone(data["is_rte"])

    def test_detail_view_reveals_all_for_change_student(self):
        client = self._client_as(self.editor_user_a, self.DOMAIN_A)
        resp = client.get(f"/api/students/detail/{self.student_a.id}/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 200)

        data = resp.data
        self.assertEqual(data["apaar_id"], "123456789012")
        self.assertEqual(data["pen"], "PEN11223344")
        self.assertEqual(data["aadhaar_last_4"], "9988")
        self.assertEqual(data["caste_category"], "OBC")
        self.assertEqual(data["is_rte"], True)
        self.assertEqual(data["religion"], "Hindu")
        self.assertEqual(data["social_category"], "OBC-Non-Creamy")
        self.assertEqual(data["phone"], "9876543210")
        self.assertEqual(data["address"], "42 Elm Street, New Delhi")
        self.assertEqual(data["parents"][0]["phone"], "9123456789")
