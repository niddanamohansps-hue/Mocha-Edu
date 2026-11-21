from io import StringIO

from django.core.management import CommandError, call_command
from django.db import connection
from django.test import TransactionTestCase
from django_tenants.utils import tenant_context

from organizations.models import Organization


class GrantPermissionsCommandTests(TransactionTestCase):
    def setUp(self):
        connection.set_schema_to_public()
        self.school = Organization.objects.create(schema_name="grant_perm_school", name="Grant Perm School")
        with tenant_context(self.school):
            from roles.models import Role

            # An existing school: its staff role predates the new permissions.
            self.staff = Role.objects.get(slug="staff")
            self.staff.permissions.remove(*self.staff.permissions.filter(codename__in=["review_marks", "approve_marks"]))

    def tearDown(self):
        connection.set_schema_to_public()
        self.school.delete(force_drop=True)

    def _run(self, *args):
        out, err = StringIO(), StringIO()
        call_command("grant_permissions", *args, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def _held(self):
        with tenant_context(self.school):
            return set(self.staff.permissions.filter(codename__in=["review_marks", "approve_marks"])
                       .values_list("codename", flat=True))

    def test_dry_run_reports_and_changes_nothing(self):
        out, _ = self._run("--permission", "review_marks", "--role", "staff", "--schema", "grant_perm_school")
        self.assertIn("would add review_marks", out)
        self.assertIn("Nothing was changed", out)
        self.assertEqual(self._held(), set())

    def test_apply_grants_and_is_safe_to_repeat(self):
        args = ["--permission", "review_marks", "--permission", "approve_marks", "--role", "staff",
                "--schema", "grant_perm_school", "--apply"]
        self._run(*args)
        self.assertEqual(self._held(), {"review_marks", "approve_marks"})
        out, _ = self._run(*args)
        self.assertIn("already has all", out)
        self.assertIn("0 grant(s) added", out)

    def test_other_roles_and_grants_are_untouched(self):
        with tenant_context(self.school):
            from roles.models import Role

            before = {r.slug: set(r.permissions.values_list("codename", flat=True)) for r in Role.objects.all()}
        self._run("--permission", "review_marks", "--role", "staff", "--schema", "grant_perm_school", "--apply")
        with tenant_context(self.school):
            after = {r.slug: set(r.permissions.values_list("codename", flat=True)) for r in Role.objects.all()}
        before["staff"].add("review_marks")
        self.assertEqual(after, before)

    def test_missing_role_is_skipped_and_unknown_permission_stops_the_school(self):
        out, _ = self._run("--permission", "review_marks", "--role", "no_such_role", "--schema", "grant_perm_school",
                           "--apply")
        self.assertIn("role 'no_such_role' does not exist", out)
        _, err = self._run("--permission", "not_a_permission", "--role", "staff", "--schema", "grant_perm_school",
                           "--apply")
        self.assertIn("SKIPPED", err)
        self.assertEqual(self._held(), set())

    def test_refuses_owner_and_unknown_schema(self):
        with self.assertRaises(CommandError):
            self._run("--permission", "review_marks", "--role", "owner")
        with self.assertRaises(CommandError):
            self._run("--permission", "review_marks", "--role", "staff", "--schema", "nope_school")
