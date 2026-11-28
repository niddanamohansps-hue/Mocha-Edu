import uuid as uuid_module
from decimal import Decimal

from django.db import IntegrityError, connection, transaction
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django_tenants.utils import tenant_context
from rest_framework.test import APIClient

from academics.models import AcademicLevel, Program, Section
from accounts.models import User
from core.models import AuditLog
from families.models import Parent, StudentParentRelation
from organizations.models import Domain, Organization
from profiles.models import Profile
from roles.models import Permission, Role, UserRole
from staff.models import Instructor, StaffMember

from .models import PromotionRecord, Student, StudentLevel
from .services import (
    execute_lifecycle_actions,
    get_exam_warning,
    get_exam_warnings_bulk,
    get_fee_warning,
    get_fee_warnings_bulk,
    get_next_level,
    preview_lifecycle_actions,
    reverse_promotion,
    validate_academic_year,
)


class PromotionFixtureMixin:
    """Mirrors fees/parent_portal/examinations tests.py exactly."""

    SCHEMA_NAME = "promo_test_school"
    DOMAIN = "promotest.localhost"

    def _build_school(self, schema_name=None, domain=None, name="Promotion Test School"):
        schema_name = schema_name or self.SCHEMA_NAME
        domain = domain or self.DOMAIN
        connection.set_schema_to_public()
        school = Organization.objects.create(schema_name=schema_name, name=name)
        Domain.objects.create(domain=domain, tenant=school, is_primary=True)
        return school

    def _build_user(self, username, role_slug):
        user = User.objects.create_user(
            username=username, email=f"{username}@promotest.com", password="Pass1234!"
        )
        with tenant_context(self.school):
            role, _ = Role.objects.get_or_create(
                slug=role_slug, defaults={"name": role_slug.title(), "is_system_role": True}
            )
            UserRole.objects.create(user=user, role=role)
        return user

    def _give_role_only(self, user, codenames):
        with tenant_context(self.school):
            unique_suffix = uuid_module.uuid4().hex[:8]
            role = Role.objects.create(
                name=f"custom-{unique_suffix}", slug=f"custom-{unique_suffix}", is_system_role=False
            )
            role.permissions.set(Permission.objects.filter(codename__in=codenames))
            UserRole.objects.filter(user=user).delete()
            UserRole.objects.create(user=user, role=role)
        return role

    def _client_as(self, user, password="Pass1234!"):
        client = APIClient()
        resp = client.post(
            "/api/auth/login/", {"username": user.username, "password": password}, HTTP_HOST=self.DOMAIN
        )
        assert resp.status_code == 200, resp.data
        return client

    def _make_student(self, enrollment_id, first_name, last_name, level, section, academic_year, status="active", user=None):
        with tenant_context(self.school):
            profile = Profile.objects.create(
                user_id=user.id if user else None, first_name=first_name, last_name=last_name
            )
            student = Student.objects.create(
                profile=profile, enrollment_id=enrollment_id, status=status
            )
            StudentLevel.objects.create(
                student=student, level=level, section=section, academic_year=academic_year, is_current=True
            )
            if user:
                student_role, _ = Role.objects.get_or_create(
                    slug="student", defaults={"name": "Student", "is_system_role": True}
                )
                UserRole.objects.create(user=user, role=student_role)
        return student

    def _make_parent(self, username, first_name, last_name):
        user = User.objects.create_user(
            username=username, email=f"{username}@promotest.com", password="Pass1234!"
        )
        with tenant_context(self.school):
            profile = Profile.objects.create(user_id=user.id, first_name=first_name, last_name=last_name)
            parent = Parent.objects.create(profile=profile, occupation="Engineer")
            parent_role, _ = Role.objects.get_or_create(
                slug="parent", defaults={"name": "Parent", "is_system_role": True}
            )
            UserRole.objects.create(user=user, role=parent_role)
        return user, parent

    def setUp(self):
        self.school = self._build_school()

        with tenant_context(self.school):
            program = Program.objects.create(name="High School", code="HSPR")
            self.level_9 = AcademicLevel.objects.create(program=program, name="Grade 9", order=1)
            self.level_10 = AcademicLevel.objects.create(program=program, name="Grade 10", order=2)
            self.level_11 = AcademicLevel.objects.create(program=program, name="Grade 11", order=3)
            self.section_9a = Section.objects.create(level=self.level_9, name="A", capacity=40)
            self.section_10a = Section.objects.create(level=self.level_10, name="A", capacity=40)
            self.section_10b = Section.objects.create(level=self.level_10, name="B", capacity=40)

        self.student1 = self._make_student("ENR-PR-1", "Sam", "Pupil", self.level_9, self.section_9a, "2026")
        self.student2 = self._make_student("ENR-PR-2", "Alex", "Second", self.level_9, self.section_9a, "2026")
        self.student3 = self._make_student("ENR-PR-3", "Otto", "Other", self.level_9, self.section_9a, "2026")
        self.final_student = self._make_student("ENR-PR-FIN", "Grad", "Uate", self.level_11, None, "2026")
        self.inactive_student = self._make_student(
            "ENR-PR-INACT", "In", "Active", self.level_9, self.section_9a, "2026", status="inactive"
        )

        # Staff member with an instructor record (auth test target)
        self.instructor_user = self._build_user("pr_instructor", "instructor")
        with tenant_context(self.school):
            instr_profile = Profile.objects.create(
                user_id=self.instructor_user.id, first_name="Ivy", last_name="Teach"
            )
            instr_staff = StaffMember.objects.create(
                profile=instr_profile, employee_id="EMP-PR-1", designation="Teacher"
            )
            self.instructor = Instructor.objects.create(staff_member=instr_staff, specialization="Math")

        # Admin/finance-style staff who will be granted manage_student_promotion per
        # test. Built directly (not via _build_user) so the Profile can be linked
        # BEFORE the UserRole is created - profiles.signals.create_profile_for_role
        # fires on UserRole post_save and auto-creates a Profile for any role NOT
        # in its ["student", "instructor"] skip list. "staff" is not skip-listed,
        # so building via _build_user first and creating a real Profile afterward
        # would leave two Profile rows for the same user_id (the exact bug already
        # found and fixed in fees/tests.py's finance_user fixture).
        self.admin_user = User.objects.create_user(
            username="pr_admin", email="pr_admin@promotest.com", password="Pass1234!"
        )
        with tenant_context(self.school):
            admin_profile = Profile.objects.create(
                user_id=self.admin_user.id, first_name="Ad", last_name="Min"
            )
            self.admin_staff_member = StaffMember.objects.create(
                profile=admin_profile, employee_id="EMP-PR-ADMIN", designation="Registrar"
            )
            staff_role, _ = Role.objects.get_or_create(
                slug="staff", defaults={"name": "Staff", "is_system_role": True}
            )
            UserRole.objects.create(user=self.admin_user, role=staff_role)

        self.owner_user = self._build_user("pr_owner", "owner")
        self.random_staff_user = self._build_user("pr_random", "staff")

        # Parent linked to student1
        self.parent_user, self.parent = self._make_parent("pr_parent", "Pat", "Guardian")
        with tenant_context(self.school):
            StudentParentRelation.objects.create(
                student=self.student1, parent=self.parent, relation_type="mother", is_primary_contact=True
            )

        # A logged-in student account (for "student account" security tests)
        self.student_login_user = User.objects.create_user(
            username="pr_student_self", email="pr_student_self@promotest.com", password="Pass1234!"
        )
        with tenant_context(self.school):
            self.student1.profile.user_id = self.student_login_user.id
            self.student1.profile.save()
            student_role, _ = Role.objects.get_or_create(
                slug="student", defaults={"name": "Student", "is_system_role": True}
            )
            UserRole.objects.create(user=self.student_login_user, role=student_role)

        # A second, separate tenant to prove cross-tenant isolation.
        self.school2 = self._build_school(
            schema_name="promo_test_school2", domain="promotest2.localhost", name="Promotion Test School 2"
        )
        with tenant_context(self.school2):
            program2 = Program.objects.create(name="Other School", code="OSPR")
            level2 = AcademicLevel.objects.create(program=program2, name="Grade 1", order=1)
            section2 = Section.objects.create(level=level2, name="A", capacity=10)
            profile2 = Profile.objects.create(first_name="Cross", last_name="Tenant")
            self.other_tenant_student = Student.objects.create(
                profile=profile2, enrollment_id="ENR-OT-1", status="active"
            )
            StudentLevel.objects.create(
                student=self.other_tenant_student, level=level2, section=section2,
                academic_year="2026", is_current=True,
            )

    def tearDown(self):
        connection.set_schema_to_public()
        self.school.delete(force_drop=True)
        self.school2.delete(force_drop=True)

    def _promote_entry(self, student, action="promoted", target_year="2027", target_level=None, target_section=None, reason=""):
        entry = {"student": student, "action": action, "target_academic_year": target_year, "reason": reason}
        if target_level is not None:
            entry["target_level_obj"] = target_level
        if target_section is not None:
            entry["target_section_obj"] = target_section
        return entry

    def _execute(self, entries):
        with tenant_context(self.school):
            return execute_lifecycle_actions(entries=entries, created_by=self.admin_staff_member)

    def _api_entries(self, students, action="promoted", target_year="2027", target_level_id=None, target_section_id=None):
        entries = []
        for s in students:
            e = {"student": str(s.id), "action": action, "target_academic_year": target_year}
            if target_level_id:
                e["target_level"] = str(target_level_id)
            if target_section_id:
                e["target_section"] = str(target_section_id)
            entries.append(e)
        return entries


class PromotionModelTests(PromotionFixtureMixin, TransactionTestCase):
    def test_promotion_record_created(self):
        with tenant_context(self.school):
            record = PromotionRecord.objects.create(
                student=self.student1, action="promoted",
                source_academic_year="2026", target_academic_year="2027",
            )
            self.assertEqual(PromotionRecord.objects.count(), 1)
            self.assertEqual(record.action, "promoted")

    def test_action_choices_enforced_at_form_level(self):
        with tenant_context(self.school):
            valid_actions = {c[0] for c in PromotionRecord._meta.get_field("action").choices}
            self.assertEqual(
                valid_actions,
                {"promoted", "retained", "transferred", "withdrawn", "graduated", "reversed"},
            )

    def test_student_status_supports_transferred(self):
        with tenant_context(self.school):
            valid_statuses = {c[0] for c in Student._meta.get_field("status").choices}
            self.assertIn("transferred", valid_statuses)
            self.assertEqual(
                valid_statuses, {"active", "inactive", "graduated", "withdrawn", "transferred"}
            )

    def test_studentlevel_unique_together_still_enforced(self):
        with tenant_context(self.school):
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    StudentLevel.objects.create(
                        student=self.student1, level=self.level_9, academic_year="2026", is_current=True
                    )

    def test_current_studentlevel_correctness_after_promotion(self):
        self._execute([self._promote_entry(self.student1)])
        with tenant_context(self.school):
            current_rows = StudentLevel.objects.filter(student=self.student1, is_current=True)
            self.assertEqual(current_rows.count(), 1)
            self.assertEqual(current_rows.first().academic_year, "2027")
            old_row = StudentLevel.objects.get(student=self.student1, academic_year="2026")
            self.assertFalse(old_row.is_current)

    def test_promotion_record_not_deleted_by_anything_in_this_module(self):
        self._execute([self._promote_entry(self.student1)])
        with tenant_context(self.school):
            self.assertEqual(PromotionRecord.objects.filter(student=self.student1).count(), 1)


class PromotionExecutionTests(PromotionFixtureMixin, TransactionTestCase):
    def test_single_student_promotion(self):
        results = self._execute([self._promote_entry(self.student1)])
        self.assertEqual(results[0]["status"], "success")
        self.assertEqual(results[0]["action"], "promoted")

    def test_whole_section_promotion(self):
        entries = [self._promote_entry(s) for s in [self.student1, self.student2, self.student3]]
        results = self._execute(entries)
        self.assertTrue(all(r["status"] == "success" for r in results))
        with tenant_context(self.school):
            for s in [self.student1, self.student2, self.student3]:
                self.assertTrue(
                    StudentLevel.objects.filter(student=s, academic_year="2027", is_current=True).exists()
                )

    def test_deselected_student_not_included(self):
        entries = [self._promote_entry(self.student1)]  # student2/student3 deliberately excluded
        self._execute(entries)
        with tenant_context(self.school):
            self.assertFalse(StudentLevel.objects.filter(student=self.student2, academic_year="2027").exists())

    def test_mixed_actions_in_one_batch(self):
        entries = [
            self._promote_entry(self.student1, action="promoted"),
            self._promote_entry(self.student2, action="retained"),
            self._promote_entry(self.student3, action="withdrawn", target_year=""),
        ]
        results = self._execute(entries)
        by_student = {r["student"]: r for r in results}
        self.assertEqual(by_student[str(self.student1.id)]["status"], "success")
        self.assertEqual(by_student[str(self.student2.id)]["status"], "success")
        self.assertEqual(by_student[str(self.student3.id)]["status"], "success")
        with tenant_context(self.school):
            self.student3.refresh_from_db()
            self.assertEqual(self.student3.status, "withdrawn")

    def test_explicit_target_level_override(self):
        results = self._execute([self._promote_entry(self.student1, target_level=self.level_11)])
        self.assertEqual(results[0]["status"], "success")
        with tenant_context(self.school):
            row = StudentLevel.objects.get(student=self.student1, academic_year="2027")
            self.assertEqual(row.level_id, self.level_11.id)

    def test_explicit_target_section(self):
        results = self._execute(
            [self._promote_entry(self.student1, target_level=self.level_10, target_section=self.section_10b)]
        )
        self.assertEqual(results[0]["status"], "success")
        with tenant_context(self.school):
            row = StudentLevel.objects.get(student=self.student1, academic_year="2027")
            self.assertEqual(row.section_id, self.section_10b.id)

    def test_default_next_level_used_when_not_specified(self):
        results = self._execute([self._promote_entry(self.student1)])
        self.assertEqual(results[0]["status"], "success")
        with tenant_context(self.school):
            row = StudentLevel.objects.get(student=self.student1, academic_year="2027")
            self.assertEqual(row.level_id, self.level_10.id)  # order 2, next after level_9's order 1


class RetentionTests(PromotionFixtureMixin, TransactionTestCase):
    def test_retention_keeps_same_level(self):
        results = self._execute([self._promote_entry(self.student1, action="retained")])
        self.assertEqual(results[0]["status"], "success")
        with tenant_context(self.school):
            row = StudentLevel.objects.get(student=self.student1, academic_year="2027")
            self.assertEqual(row.level_id, self.level_9.id)

    def test_retention_requires_different_target_year(self):
        results = self._execute([self._promote_entry(self.student1, action="retained", target_year="2026")])
        self.assertEqual(results[0]["status"], "skipped")


class TransferTests(PromotionFixtureMixin, TransactionTestCase):
    def test_transfer_sets_status(self):
        results = self._execute([self._promote_entry(self.student1, action="transferred", target_year="")])
        self.assertEqual(results[0]["status"], "success")
        with tenant_context(self.school):
            self.student1.refresh_from_db()
            self.assertEqual(self.student1.status, "transferred")

    def test_transfer_closes_current_studentlevel(self):
        self._execute([self._promote_entry(self.student1, action="transferred", target_year="")])
        with tenant_context(self.school):
            row = StudentLevel.objects.get(student=self.student1, academic_year="2026")
            self.assertFalse(row.is_current)

    def test_transfer_creates_no_new_studentlevel(self):
        self._execute([self._promote_entry(self.student1, action="transferred", target_year="")])
        with tenant_context(self.school):
            self.assertEqual(StudentLevel.objects.filter(student=self.student1).count(), 1)


class WithdrawalTests(PromotionFixtureMixin, TransactionTestCase):
    def test_withdrawal_sets_status(self):
        results = self._execute([self._promote_entry(self.student1, action="withdrawn", target_year="")])
        self.assertEqual(results[0]["status"], "success")
        with tenant_context(self.school):
            self.student1.refresh_from_db()
            self.assertEqual(self.student1.status, "withdrawn")

    def test_withdrawal_closes_current_studentlevel(self):
        self._execute([self._promote_entry(self.student1, action="withdrawn", target_year="")])
        with tenant_context(self.school):
            row = StudentLevel.objects.get(student=self.student1, academic_year="2026")
            self.assertFalse(row.is_current)


class GraduationTests(PromotionFixtureMixin, TransactionTestCase):
    def test_graduation_sets_status(self):
        results = self._execute([self._promote_entry(self.final_student, action="graduated", target_year="")])
        self.assertEqual(results[0]["status"], "success")
        with tenant_context(self.school):
            self.final_student.refresh_from_db()
            self.assertEqual(self.final_student.status, "graduated")

    def test_graduation_closes_current_studentlevel(self):
        self._execute([self._promote_entry(self.final_student, action="graduated", target_year="")])
        with tenant_context(self.school):
            row = StudentLevel.objects.get(student=self.final_student, academic_year="2026")
            self.assertFalse(row.is_current)

    def test_graduation_not_automatic_from_level_order(self):
        """Reaching the highest-order level must never auto-graduate a
        student - graduation is always an explicit admin action."""
        with tenant_context(self.school):
            self.assertEqual(self.final_student.status, "active")
            self.assertIsNone(get_next_level(self.level_11))


class WarningTests(PromotionFixtureMixin, TransactionTestCase):
    def test_outstanding_fee_warning_shown(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee

            head = FeeHead.objects.create(name="PromoTest Tuition")
            StudentFee.objects.create(
                student=self.student1, fee_head=head, academic_year="2026", amount_due=Decimal("500")
            )
            results = preview_lifecycle_actions(entries=[self._promote_entry(self.student1)])
        self.assertTrue(any("Outstanding fees" in w for w in results[0]["warnings"]))

    def test_failed_exam_warning_shown(self):
        with tenant_context(self.school):
            from examinations.models import ExamResult, Examination, ExamType

            exam_type = ExamType.objects.create(name="Annual", order=1)
            import datetime

            examination = Examination.objects.create(
                academic_year="2026", name="Annual 2026", exam_type=exam_type,
                start_date=datetime.date(2026, 3, 1), end_date=datetime.date(2026, 3, 10),
            )
            ExamResult.objects.create(
                examination=examination, student=self.student1, academic_year="2026",
                total_marks_obtained=Decimal("20"), total_max_marks=Decimal("100"),
                percentage=Decimal("20"), overall_grade="F", is_pass=False, subject_breakdown=[],
            )
            results = preview_lifecycle_actions(entries=[self._promote_entry(self.student1)])
        self.assertTrue(any("Failed examination" in w for w in results[0]["warnings"]))

    def test_warnings_do_not_block_execution(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee

            head = FeeHead.objects.create(name="PromoTest Tuition 2")
            StudentFee.objects.create(
                student=self.student1, fee_head=head, academic_year="2026", amount_due=Decimal("500")
            )
        results = self._execute([self._promote_entry(self.student1)])
        self.assertEqual(results[0]["status"], "success")


class PromotionWarningBulkOptimizationTests(PromotionFixtureMixin, TransactionTestCase):
    """
    Phase 9E: get_fee_warnings_bulk()/get_exam_warnings_bulk() must produce
    results identical to calling get_fee_warning()/get_exam_warning() once
    per student (the confirmed N+1), and PromotionCandidatesView/
    preview_lifecycle_actions - both of which now call the bulk versions -
    must not scale query count with candidate count.
    """

    def _candidates(self, client, section=None):
        params = f"academic_year=2026&level={self.level_9.id}"
        if section:
            params += f"&section={section.id}"
        return client.get(f"/api/students/promotion/candidates/?{params}", HTTP_HOST=self.DOMAIN)

    def _make_exam_result(self, student, *, academic_year="2026", is_pass=False, name="Annual"):
        import datetime

        from examinations.models import ExamResult, Examination, ExamType

        exam_type = ExamType.objects.create(name=f"{name}Type", order=1)
        examination = Examination.objects.create(
            academic_year=academic_year, name=name, exam_type=exam_type,
            start_date=datetime.date(2026, 3, 1), end_date=datetime.date(2026, 3, 10),
        )
        return ExamResult.objects.create(
            examination=examination, student=student, academic_year=academic_year,
            total_marks_obtained=Decimal("20"), total_max_marks=Decimal("100"),
            percentage=Decimal("20"), overall_grade="F", is_pass=is_pass, subject_breakdown=[],
        )

    # --- A. Behavioral equivalence (via the real PromotionCandidatesView) ---

    def test_candidate_with_no_fees_and_no_exams_has_no_warnings(self):
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = self._candidates(client)
        self.assertEqual(resp.status_code, 200)
        row = next(r for r in resp.data if r["student_id"] == str(self.student1.id))
        self.assertIsNone(row["fee_warning"])
        self.assertIsNone(row["exam_warning"])

    def test_candidate_with_outstanding_fee_warning(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee

            head = FeeHead.objects.create(name="BulkTest Tuition")
            StudentFee.objects.create(
                student=self.student1, fee_head=head, academic_year="2026", amount_due=Decimal("500")
            )
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        row = next(r for r in self._candidates(client).data if r["student_id"] == str(self.student1.id))
        self.assertEqual(Decimal(str(row["fee_warning"])), Decimal("500"))

    def test_candidate_with_fully_paid_fee_has_no_fee_warning(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee
            from fees.services import record_payment

            head = FeeHead.objects.create(name="BulkTest Paid")
            sf = StudentFee.objects.create(
                student=self.student1, fee_head=head, academic_year="2026", amount_due=Decimal("300")
            )
            record_payment(
                student=self.student1, amount=Decimal("300"), method="cash",
                allocations=[{"student_fee_id": sf.id, "amount": Decimal("300")}],
                recorded_by=self.admin_staff_member,
            )
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        row = next(r for r in self._candidates(client).data if r["student_id"] == str(self.student1.id))
        self.assertIsNone(row["fee_warning"])

    def test_candidate_with_partial_payment_shows_remaining_balance(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee
            from fees.services import record_payment

            head = FeeHead.objects.create(name="BulkTest Partial")
            sf = StudentFee.objects.create(
                student=self.student1, fee_head=head, academic_year="2026", amount_due=Decimal("1000")
            )
            record_payment(
                student=self.student1, amount=Decimal("400"), method="cash",
                allocations=[{"student_fee_id": sf.id, "amount": Decimal("400")}],
                recorded_by=self.admin_staff_member,
            )
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        row = next(r for r in self._candidates(client).data if r["student_id"] == str(self.student1.id))
        self.assertEqual(Decimal(str(row["fee_warning"])), Decimal("600"))

    def test_candidate_with_multiple_fee_records_sums_all(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee

            head1 = FeeHead.objects.create(name="BulkTest Multi A")
            head2 = FeeHead.objects.create(name="BulkTest Multi B")
            StudentFee.objects.create(
                student=self.student1, fee_head=head1, academic_year="2026", amount_due=Decimal("200")
            )
            StudentFee.objects.create(
                student=self.student1, fee_head=head2, academic_year="2026", amount_due=Decimal("150")
            )
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        row = next(r for r in self._candidates(client).data if r["student_id"] == str(self.student1.id))
        self.assertEqual(Decimal(str(row["fee_warning"])), Decimal("350"))

    def test_candidate_with_multiple_allocations_on_one_fee(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee
            from fees.services import record_payment

            head = FeeHead.objects.create(name="BulkTest MultiAlloc")
            sf = StudentFee.objects.create(
                student=self.student1, fee_head=head, academic_year="2026", amount_due=Decimal("1000")
            )
            record_payment(
                student=self.student1, amount=Decimal("300"), method="cash",
                allocations=[{"student_fee_id": sf.id, "amount": Decimal("300")}],
                recorded_by=self.admin_staff_member,
            )
            record_payment(
                student=self.student1, amount=Decimal("200"), method="cash",
                allocations=[{"student_fee_id": sf.id, "amount": Decimal("200")}],
                recorded_by=self.admin_staff_member,
            )
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        row = next(r for r in self._candidates(client).data if r["student_id"] == str(self.student1.id))
        self.assertEqual(Decimal(str(row["fee_warning"])), Decimal("500"))

    def test_candidate_with_reversed_payment_shows_outstanding_again(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee
            from fees.services import record_payment, reverse_payment

            head = FeeHead.objects.create(name="BulkTest Reversal")
            sf = StudentFee.objects.create(
                student=self.student1, fee_head=head, academic_year="2026", amount_due=Decimal("700")
            )
            payment = record_payment(
                student=self.student1, amount=Decimal("700"), method="cash",
                allocations=[{"student_fee_id": sf.id, "amount": Decimal("700")}],
                recorded_by=self.admin_staff_member,
            )
            reverse_payment(payment=payment, recorded_by=self.admin_staff_member)
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        row = next(r for r in self._candidates(client).data if r["student_id"] == str(self.student1.id))
        self.assertEqual(Decimal(str(row["fee_warning"])), Decimal("700"))

    def test_candidate_with_failed_exam_shows_exam_warning(self):
        with tenant_context(self.school):
            self._make_exam_result(self.student1, is_pass=False, name="BulkFail")
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        row = next(r for r in self._candidates(client).data if r["student_id"] == str(self.student1.id))
        self.assertIsNotNone(row["exam_warning"])
        self.assertIn("BulkFail", row["exam_warning"])

    def test_candidate_without_failed_exam_has_no_exam_warning(self):
        with tenant_context(self.school):
            self._make_exam_result(self.student1, is_pass=True, name="BulkPass")
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        row = next(r for r in self._candidates(client).data if r["student_id"] == str(self.student1.id))
        self.assertIsNone(row["exam_warning"])

    # --- B. Multiple candidates, warnings correctly associated per student ---

    def test_multiple_candidates_warnings_correctly_associated_per_student(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee

            head = FeeHead.objects.create(name="BulkTest MultiCand")
            StudentFee.objects.create(
                student=self.student1, fee_head=head, academic_year="2026", amount_due=Decimal("111")
            )
            self._make_exam_result(self.student2, is_pass=False, name="MultiCandFail")
            # student3 deliberately has neither a fee nor a failing exam.

        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        by_id = {r["student_id"]: r for r in self._candidates(client).data}

        self.assertEqual(Decimal(str(by_id[str(self.student1.id)]["fee_warning"])), Decimal("111"))
        self.assertIsNone(by_id[str(self.student1.id)]["exam_warning"])

        self.assertIsNone(by_id[str(self.student2.id)]["fee_warning"])
        self.assertIsNotNone(by_id[str(self.student2.id)]["exam_warning"])

        self.assertIsNone(by_id[str(self.student3.id)]["fee_warning"])
        self.assertIsNone(by_id[str(self.student3.id)]["exam_warning"])

    def test_preview_multiple_entries_warnings_correctly_associated(self):
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee

            head = FeeHead.objects.create(name="BulkTest PreviewMulti")
            StudentFee.objects.create(
                student=self.student1, fee_head=head, academic_year="2026", amount_due=Decimal("250")
            )
            self._make_exam_result(self.student2, is_pass=False, name="PreviewMultiFail")

            results = preview_lifecycle_actions(
                entries=[
                    self._promote_entry(self.student1),
                    self._promote_entry(self.student2),
                    self._promote_entry(self.student3),
                ]
            )

        by_student = {r["student"]: r for r in results}
        self.assertTrue(any("Outstanding fees" in w for w in by_student[str(self.student1.id)]["warnings"]))
        self.assertFalse(any("Failed examination" in w for w in by_student[str(self.student1.id)]["warnings"]))

        self.assertTrue(any("Failed examination" in w for w in by_student[str(self.student2.id)]["warnings"]))
        self.assertFalse(any("Outstanding fees" in w for w in by_student[str(self.student2.id)]["warnings"]))

        self.assertEqual(by_student[str(self.student3.id)]["warnings"], [])

    # --- C/D. Query-count / query-scaling regression ---

    def test_bulk_warnings_query_count_does_not_scale_with_student_count(self):
        """10 students vs 40 students must cost the same, small, fixed
        number of queries - not one+ extra query per additional student."""
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee

            head = FeeHead.objects.create(name="ScaleTestHead")

            def make_batch(n, prefix):
                batch = []
                for i in range(n):
                    s = self._make_student(
                        f"ENR-{prefix}-{i}", f"{prefix}{i}", "Student", self.level_9, self.section_9a, "2026"
                    )
                    StudentFee.objects.create(
                        student=s, fee_head=head, academic_year="2026", amount_due=Decimal("10")
                    )
                    batch.append(s)
                return batch

            small_batch = make_batch(10, "SCALE10")
            with CaptureQueriesContext(connection) as small_ctx:
                get_fee_warnings_bulk(small_batch)
                get_exam_warnings_bulk(small_batch, {s.id: "2026" for s in small_batch})

            large_batch = make_batch(40, "SCALE40")
            with CaptureQueriesContext(connection) as large_ctx:
                get_fee_warnings_bulk(large_batch)
                get_exam_warnings_bulk(large_batch, {s.id: "2026" for s in large_batch})

        small_count = len(small_ctx.captured_queries)
        large_count = len(large_ctx.captured_queries)
        self.assertEqual(small_count, large_count)
        self.assertLessEqual(large_count, 6)

    def test_old_unbatched_path_scales_but_new_bulk_path_does_not(self):
        """Documents the exact N+1 this phase fixes: calling the original
        get_fee_warning()/get_exam_warning() once per student costs at
        least 1 query per student; the batched equivalents cost a small
        fixed number of queries regardless of student count."""
        with tenant_context(self.school):
            from fees.models import FeeHead, StudentFee

            head = FeeHead.objects.create(name="ContrastTestHead")
            batch = []
            for i in range(12):
                s = self._make_student(
                    f"ENR-CONTRAST-{i}", f"C{i}", "Student", self.level_9, self.section_9a, "2026"
                )
                StudentFee.objects.create(
                    student=s, fee_head=head, academic_year="2026", amount_due=Decimal("10")
                )
                batch.append(s)

            with CaptureQueriesContext(connection) as old_ctx:
                for s in batch:
                    get_fee_warning(s)
                    get_exam_warning(s, "2026")

            with CaptureQueriesContext(connection) as new_ctx:
                get_fee_warnings_bulk(batch)
                get_exam_warnings_bulk(batch, {s.id: "2026" for s in batch})

        old_count = len(old_ctx.captured_queries)
        new_count = len(new_ctx.captured_queries)
        self.assertGreaterEqual(old_count, len(batch))
        self.assertLessEqual(new_count, 6)


class FailureCaseTests(PromotionFixtureMixin, TransactionTestCase):
    def test_duplicate_target_year_rejected(self):
        with tenant_context(self.school):
            StudentLevel.objects.create(
                student=self.student1, level=self.level_10, academic_year="2027", is_current=False
            )
        results = self._execute([self._promote_entry(self.student1)])
        self.assertEqual(results[0]["status"], "skipped")
        self.assertIn("already exists", results[0]["error"])

    def test_invalid_level_reported_not_500(self):
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = client.post(
            "/api/students/promotion/execute/",
            {
                "source_academic_year": "2026",
                "entries": [
                    {
                        "student": str(self.student1.id), "action": "promoted",
                        "target_academic_year": "2027",
                        "target_level": str(uuid_module.uuid4()),
                    }
                ],
            },
            HTTP_HOST=self.DOMAIN, format="json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["results"][0]["status"], "skipped")

    def test_invalid_section_reported_not_500(self):
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = client.post(
            "/api/students/promotion/execute/",
            {
                "source_academic_year": "2026",
                "entries": [
                    {
                        "student": str(self.student1.id), "action": "promoted",
                        "target_academic_year": "2027",
                        "target_section": str(uuid_module.uuid4()),
                    }
                ],
            },
            HTTP_HOST=self.DOMAIN, format="json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["results"][0]["status"], "skipped")

    def test_missing_target_year_rejected(self):
        results = self._execute([self._promote_entry(self.student1, target_year="")])
        self.assertEqual(results[0]["status"], "skipped")

    def test_inactive_student_excluded_from_candidates(self):
        with tenant_context(self.school):
            from .services import get_promotion_candidates

            candidates = get_promotion_candidates("2026", self.level_9.id)
            student_ids = {row.student_id for row in candidates}
            self.assertNotIn(self.inactive_student.id, student_ids)

    def test_inactive_student_rejected_on_execute(self):
        results = self._execute([self._promote_entry(self.inactive_student)])
        self.assertEqual(results[0]["status"], "skipped")

    def test_withdrawn_student_cannot_be_promoted_again(self):
        self._execute([self._promote_entry(self.student1, action="withdrawn", target_year="")])
        results = self._execute([self._promote_entry(self.student1)])
        self.assertEqual(results[0]["status"], "skipped")

    def test_graduated_student_cannot_be_promoted_again(self):
        self._execute([self._promote_entry(self.final_student, action="graduated", target_year="")])
        results = self._execute([self._promote_entry(self.final_student)])
        self.assertEqual(results[0]["status"], "skipped")

    def test_transferred_student_cannot_be_promoted_again(self):
        self._execute([self._promote_entry(self.student1, action="transferred", target_year="")])
        results = self._execute([self._promote_entry(self.student1)])
        self.assertEqual(results[0]["status"], "skipped")

    def test_malformed_academic_year_rejected(self):
        with tenant_context(self.school):
            with self.assertRaises(Exception):
                validate_academic_year("")

    def test_one_bad_student_does_not_abort_whole_batch(self):
        with tenant_context(self.school):
            StudentLevel.objects.create(
                student=self.student2, level=self.level_10, academic_year="2027", is_current=False
            )
        entries = [self._promote_entry(self.student1), self._promote_entry(self.student2)]
        results = self._execute(entries)
        by_student = {r["student"]: r for r in results}
        self.assertEqual(by_student[str(self.student1.id)]["status"], "success")
        self.assertEqual(by_student[str(self.student2.id)]["status"], "skipped")


class SecurityTests(PromotionFixtureMixin, TransactionTestCase):
    def _candidates(self, client):
        return client.get(
            f"/api/students/promotion/candidates/?academic_year=2026&level={self.level_9.id}",
            HTTP_HOST=self.DOMAIN,
        )

    def test_unauthenticated_denied(self):
        resp = self._candidates(APIClient())
        self.assertIn(resp.status_code, (401, 403))

    def test_no_permission_denied(self):
        client = self._client_as(self.random_staff_user)
        resp = self._candidates(client)
        self.assertEqual(resp.status_code, 403)

    def test_student_account_denied(self):
        client = self._client_as(self.student_login_user)
        resp = self._candidates(client)
        self.assertEqual(resp.status_code, 403)

    def test_parent_account_denied(self):
        client = self._client_as(self.parent_user)
        resp = self._candidates(client)
        self.assertEqual(resp.status_code, 403)

    def test_instructor_account_denied(self):
        client = self._client_as(self.instructor_user)
        resp = self._candidates(client)
        self.assertEqual(resp.status_code, 403)

    def test_unrelated_staff_role_denied(self):
        self._give_role_only(self.random_staff_user, ["view_student"])
        client = self._client_as(self.random_staff_user)
        resp = self._candidates(client)
        self.assertEqual(resp.status_code, 403)

    def test_authorized_administrator_allowed(self):
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = self._candidates(client)
        self.assertEqual(resp.status_code, 200)

    def test_owner_allowed(self):
        client = self._client_as(self.owner_user)
        resp = self._candidates(client)
        self.assertEqual(resp.status_code, 200)

    def test_cross_tenant_student_not_promotable(self):
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = client.post(
            "/api/students/promotion/execute/",
            {
                "source_academic_year": "2026",
                "entries": [
                    {
                        "student": str(self.other_tenant_student.id), "action": "promoted",
                        "target_academic_year": "2027",
                    }
                ],
            },
            HTTP_HOST=self.DOMAIN, format="json",
        )
        self.assertEqual(resp.data["results"][0]["status"], "skipped")

    def test_nonexistent_student_reported_cleanly(self):
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = client.post(
            "/api/students/promotion/execute/",
            {
                "source_academic_year": "2026",
                "entries": [
                    {
                        "student": str(uuid_module.uuid4()), "action": "promoted",
                        "target_academic_year": "2027",
                    }
                ],
            },
            HTTP_HOST=self.DOMAIN, format="json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["results"][0]["status"], "skipped")

    def test_no_self_access_endpoint_exists_for_students(self):
        """Promotion is purely administrative - even the student's own
        account must never be authorized, unlike Attendance/Examinations."""
        client = self._client_as(self.student_login_user)
        resp = client.get(
            f"/api/students/promotion/history/?student={self.student1.id}", HTTP_HOST=self.DOMAIN
        )
        self.assertEqual(resp.status_code, 403)


class ConcurrencyTests(PromotionFixtureMixin, TransactionTestCase):
    def test_duplicate_concurrent_promotion_second_call_rejected(self):
        """Simulates two sequential promotion attempts on the same student
        for the same target year - the second must be rejected, not create
        a second is_current row (the select_for_update + unique_together
        combination is what actually prevents a true concurrent race; this
        proves the same-process sequential case, which already exercises
        the duplicate-target-year guard identically)."""
        first = self._execute([self._promote_entry(self.student1)])
        self.assertEqual(first[0]["status"], "success")
        second = self._execute([self._promote_entry(self.student1)])
        self.assertEqual(second[0]["status"], "skipped")

        with tenant_context(self.school):
            self.assertEqual(
                StudentLevel.objects.filter(student=self.student1, is_current=True).count(), 1
            )


class AuditTests(PromotionFixtureMixin, TransactionTestCase):
    def _execute_via_api(self, entries, source_year="2026"):
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        return client.post(
            "/api/students/promotion/execute/",
            {"source_academic_year": source_year, "entries": entries},
            HTTP_HOST=self.DOMAIN, format="json",
        )

    def test_one_audit_event_per_action_group(self):
        entries = self._api_entries([self.student1], action="promoted") + self._api_entries(
            [self.student3], action="withdrawn", target_year=""
        )
        self._execute_via_api(entries)
        with tenant_context(self.school):
            self.assertTrue(AuditLog.objects.filter(action="student_promoted").exists())
            self.assertTrue(AuditLog.objects.filter(action="student_withdrawn").exists())

    def test_audit_metadata_has_correct_student_count(self):
        entries = self._api_entries([self.student1, self.student2], action="promoted")
        self._execute_via_api(entries)
        with tenant_context(self.school):
            log = AuditLog.objects.filter(action="student_promoted").first()
            self.assertEqual(log.changes["student_count"], 2)

    def test_reversal_audit_logged(self):
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        exec_resp = self._execute_via_api(self._api_entries([self.student1], action="promoted"))
        record_id = exec_resp.data["results"][0]["record_id"]

        client.post(f"/api/students/promotion/{record_id}/reverse/", {}, HTTP_HOST=self.DOMAIN)
        with tenant_context(self.school):
            self.assertTrue(AuditLog.objects.filter(action="promotion_reversed").exists())

    def test_no_audit_event_when_batch_is_entirely_skipped(self):
        with tenant_context(self.school):
            StudentLevel.objects.create(
                student=self.student1, level=self.level_10, academic_year="2027", is_current=False
            )
        self._execute_via_api(self._api_entries([self.student1], action="promoted"))
        with tenant_context(self.school):
            self.assertFalse(AuditLog.objects.filter(action="student_promoted").exists())


class ReversalTests(PromotionFixtureMixin, TransactionTestCase):
    def test_promotion_can_be_reversed(self):
        with tenant_context(self.school):
            record = execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1)], created_by=self.admin_staff_member
            )
            reversal = reverse_promotion(
                record=PromotionRecord.objects.get(id=record[0]["record_id"]), created_by=self.admin_staff_member
            )
            self.assertEqual(reversal.action, "reversed")

    def test_history_remains_after_reversal(self):
        with tenant_context(self.school):
            result = execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1)], created_by=self.admin_staff_member
            )
            original = PromotionRecord.objects.get(id=result[0]["record_id"])
            reverse_promotion(record=original, created_by=self.admin_staff_member)
            original.refresh_from_db()
            self.assertTrue(PromotionRecord.objects.filter(id=original.id).exists())
            self.assertEqual(PromotionRecord.objects.filter(student=self.student1).count(), 2)

    def test_previous_current_level_restored(self):
        with tenant_context(self.school):
            result = execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1)], created_by=self.admin_staff_member
            )
            original = PromotionRecord.objects.get(id=result[0]["record_id"])
            reverse_promotion(record=original, created_by=self.admin_staff_member)

            old_row = StudentLevel.objects.get(student=self.student1, academic_year="2026")
            new_row = StudentLevel.objects.get(student=self.student1, academic_year="2027")
            self.assertTrue(old_row.is_current)
            self.assertFalse(new_row.is_current)

    def test_reversed_record_created(self):
        with tenant_context(self.school):
            result = execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1)], created_by=self.admin_staff_member
            )
            original = PromotionRecord.objects.get(id=result[0]["record_id"])
            reversal = reverse_promotion(record=original, created_by=self.admin_staff_member)
            self.assertEqual(reversal.reverses_id, original.id)

    def test_invalid_reversal_rejected_when_already_reversed(self):
        with tenant_context(self.school):
            result = execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1)], created_by=self.admin_staff_member
            )
            original = PromotionRecord.objects.get(id=result[0]["record_id"])
            reverse_promotion(record=original, created_by=self.admin_staff_member)

            from rest_framework.exceptions import ValidationError as DRFValidationError

            with self.assertRaises(DRFValidationError):
                reverse_promotion(record=original, created_by=self.admin_staff_member)

    def test_invalid_reversal_rejected_when_state_changed(self):
        with tenant_context(self.school):
            result = execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1)], created_by=self.admin_staff_member
            )
            original = PromotionRecord.objects.get(id=result[0]["record_id"])
            # Student is promoted again from the 2027 row before anyone tries to reverse the first promotion.
            execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1, target_year="2028")],
                created_by=self.admin_staff_member,
            )

            from rest_framework.exceptions import ValidationError as DRFValidationError

            with self.assertRaises(DRFValidationError):
                reverse_promotion(record=original, created_by=self.admin_staff_member)

    def test_reversal_of_terminal_action_rejected(self):
        with tenant_context(self.school):
            result = execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1, action="withdrawn", target_year="")],
                created_by=self.admin_staff_member,
            )
            record = PromotionRecord.objects.get(id=result[0]["record_id"])

            from rest_framework.exceptions import ValidationError as DRFValidationError

            with self.assertRaises(DRFValidationError):
                reverse_promotion(record=record, created_by=self.admin_staff_member)

    def test_reverse_endpoint_requires_permission(self):
        with tenant_context(self.school):
            result = execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1)], created_by=self.admin_staff_member
            )
            record_id = result[0]["record_id"]
        client = self._client_as(self.random_staff_user)
        resp = client.post(f"/api/students/promotion/{record_id}/reverse/", {}, HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 403)


class PreviewEndpointTests(PromotionFixtureMixin, TransactionTestCase):
    def test_preview_performs_no_writes(self):
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = client.post(
            "/api/students/promotion/preview/",
            {"source_academic_year": "2026", "entries": self._api_entries([self.student1])},
            HTTP_HOST=self.DOMAIN, format="json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data[0]["eligible"])
        with tenant_context(self.school):
            self.assertFalse(StudentLevel.objects.filter(student=self.student1, academic_year="2027").exists())

    def test_preview_surfaces_conflict(self):
        with tenant_context(self.school):
            StudentLevel.objects.create(
                student=self.student1, level=self.level_10, academic_year="2027", is_current=False
            )
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = client.post(
            "/api/students/promotion/preview/",
            {"source_academic_year": "2026", "entries": self._api_entries([self.student1])},
            HTTP_HOST=self.DOMAIN, format="json",
        )
        self.assertFalse(resp.data[0]["eligible"])


class HistoryEndpointTests(PromotionFixtureMixin, TransactionTestCase):
    """
    PromotionHistoryView now paginates (see the pagination-audit task) -
    resp.data is {"count", "next", "previous", "results"}, not a bare
    list. These two tests were written against the pre-pagination shape
    and are updated here to read resp.data["results"] accordingly; no
    other test in this file touches this endpoint's response shape.
    """

    def test_history_filters_by_student(self):
        with tenant_context(self.school):
            execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1), self._promote_entry(self.student2)],
                created_by=self.admin_staff_member,
            )
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = client.get(
            f"/api/students/promotion/history/?student={self.student1.id}", HTTP_HOST=self.DOMAIN
        )
        self.assertEqual(resp.data["count"], 1)
        # PromotionRecordSerializer's "student" is a ModelSerializer FK
        # field, so resp.data holds the raw UUID (not yet JSON-rendered to
        # a string) - compare UUID to UUID, not UUID to str.
        self.assertEqual(resp.data["results"][0]["student"], self.student1.id)

    def test_history_filters_by_action(self):
        with tenant_context(self.school):
            execute_lifecycle_actions(
                entries=[self._promote_entry(self.student1, action="withdrawn", target_year="")],
                created_by=self.admin_staff_member,
            )
        self._give_role_only(self.admin_user, ["manage_student_promotion"])
        client = self._client_as(self.admin_user)
        resp = client.get("/api/students/promotion/history/?action=withdrawn", HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.data["count"], 1)


class StudentListPaginationTest(PromotionFixtureMixin, TransactionTestCase):
    """
    Focused tests for StudentListView's pagination (added as part of the
    full-application pagination audit). The fixture's own setUp() already
    creates 5 students (student1/2/3/final_student/inactive_student) -
    20 more are added here so there are 25 total, enough to exercise two
    full pages at the endpoint's page_size=20 default.
    """

    def setUp(self):
        super().setUp()
        with tenant_context(self.school):
            for i in range(20):
                self._make_student(
                    f"ENR-PAGE-{i:02d}", f"Extra{i:02d}", "Student",
                    self.level_9, self.section_9a, "2026",
                )

    def test_default_page_returns_bounded_results_with_correct_count(self):
        client = self._client_as(self.owner_user)
        resp = client.get("/api/students/list/", HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["count"], 25)
        self.assertEqual(len(resp.data["results"]), 20)
        self.assertIsNotNone(resp.data["next"])
        self.assertIsNone(resp.data["previous"])

    def test_second_page_returns_the_remaining_distinct_records(self):
        client = self._client_as(self.owner_user)
        page1 = client.get("/api/students/list/?page=1", HTTP_HOST=self.DOMAIN)
        page2 = client.get("/api/students/list/?page=2", HTTP_HOST=self.DOMAIN)
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.data["results"]), 5)
        self.assertIsNone(page2.data["next"])
        self.assertIsNotNone(page2.data["previous"])

        page1_ids = {row["id"] for row in page1.data["results"]}
        page2_ids = {row["id"] for row in page2.data["results"]}
        self.assertEqual(len(page1_ids & page2_ids), 0, "page 1 and page 2 must not overlap")

    def test_invalid_page_returns_404_not_a_crash(self):
        client = self._client_as(self.owner_user)
        resp = client.get("/api/students/list/?page=9999", HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 404)

    def test_page_size_is_capped_at_maximum(self):
        client = self._client_as(self.owner_user)
        resp = client.get("/api/students/list/?page_size=100000", HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["count"], 25)
        self.assertEqual(len(resp.data["results"]), 25)  # all 25 fit under the max_page_size=100 cap

    def test_empty_result_set_is_well_formed(self):
        """A tenant with zero students must get a clean, well-formed empty
        page - not an error, not a null results list."""
        empty_school = self._build_school(schema_name="promo_test_school_empty", domain="promotestempty.localhost")
        try:
            empty_owner = self._build_user("empty_owner", "owner")
            with tenant_context(empty_school):
                role, _ = Role.objects.get_or_create(
                    slug="owner", defaults={"name": "Owner", "is_system_role": True}
                )
                UserRole.objects.create(user=empty_owner, role=role)

            client = APIClient()
            login = client.post(
                "/api/auth/login/", {"username": empty_owner.username, "password": "Pass1234!"},
                HTTP_HOST="promotestempty.localhost",
            )
            assert login.status_code == 200, login.data

            resp = client.get("/api/students/list/", HTTP_HOST="promotestempty.localhost")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.data["count"], 0)
            self.assertEqual(resp.data["results"], [])
            self.assertIsNone(resp.data["next"])
            self.assertIsNone(resp.data["previous"])
        finally:
            connection.set_schema_to_public()
            empty_school.delete(force_drop=True)

    def test_permission_still_enforced_with_pagination(self):
        limited_user = self._build_user("page_limited", "staff")
        self._give_role_only(limited_user, [])
        client = self._client_as(limited_user)
        resp = client.get("/api/students/list/", HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 403)

    def test_tenant_isolation_preserved_across_pages(self):
        """A second tenant's students must never appear in this tenant's
        paginated response, on any page."""
        other_school = self._build_school(schema_name="promo_test_school_b", domain="promotestb.localhost")
        try:
            with tenant_context(other_school):
                program = Program.objects.create(name="Other Program", code="OTHPR")
                level = AcademicLevel.objects.create(program=program, name="Grade 9", order=1)
                section = Section.objects.create(level=level, name="A", capacity=40)
                for i in range(5):
                    profile = Profile.objects.create(first_name=f"Other{i}", last_name="Student")
                    other_student = Student.objects.create(
                        profile=profile, enrollment_id=f"ENR-OTHER-{i}", status="active"
                    )
                    StudentLevel.objects.create(
                        student=other_student, level=level, section=section,
                        academic_year="2026", is_current=True,
                    )

            client = self._client_as(self.owner_user)
            all_ids = set()
            resp = client.get("/api/students/list/?page=1", HTTP_HOST=self.DOMAIN)
            all_ids.update(row["id"] for row in resp.data["results"])
            resp2 = client.get("/api/students/list/?page=2", HTTP_HOST=self.DOMAIN)
            all_ids.update(row["id"] for row in resp2.data["results"])

            self.assertEqual(resp.data["count"], 25, "tenant B's students must not inflate tenant A's count")
            for enrollment_id in [f"ENR-OTHER-{i}" for i in range(5)]:
                self.assertNotIn(
                    enrollment_id, [r["enrollment_id"] for r in resp.data["results"] + resp2.data["results"]]
                )
        finally:
            connection.set_schema_to_public()
            other_school.delete(force_drop=True)


class StudentDeletionProtectionTests(PromotionFixtureMixin, TransactionTestCase):
    """Examination marks and results are protected evidence (examinations PROTECT foreign keys): deleting a
    student who has them is refused with a clear 400, nothing is removed, and other students still delete."""

    def _url(self, student):
        return f"/api/students/detail/{student.id}/"

    def _exam_with_mark(self, student, **mark_fields):
        import datetime

        from academics.models import Subject
        from examinations.models import ExamMark, ExamSchedule, ExamType, Examination

        with tenant_context(self.school):
            subject = Subject.objects.create(level=self.level_9, name="Maths", code="MTH-PR")
            exam = Examination.objects.create(
                academic_year="2026", name="Mid-Term", exam_type=ExamType.objects.create(name="Term", order=1),
                start_date=datetime.date(2026, 6, 1), end_date=datetime.date(2026, 6, 5),
            )
            schedule = ExamSchedule.objects.create(
                examination=exam, academic_year="2026", subject=subject, section=self.section_9a,
                date=datetime.date(2026, 6, 2), start_time=datetime.time(9, 0), end_time=datetime.time(11, 0),
                max_marks=Decimal("100"), pass_marks=Decimal("40"),
            )
            mark = ExamMark.objects.create(exam_schedule=schedule, student=student, **mark_fields)
        return exam, mark

    def _assert_refused(self, resp):
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("cannot be deleted", resp.data["error"])
        self.assertIn("examination marks, results, fees, payments", resp.data["error"])
        self.assertNotIn("attendance", resp.data["error"])  # attendance is not protected; do not claim it is

    def test_student_with_examination_marks_is_refused_and_kept(self):
        _, mark = self._exam_with_mark(self.student2, marks_obtained=Decimal("72.50"))
        resp = self._client_as(self.owner_user).delete(self._url(self.student2), HTTP_HOST=self.DOMAIN)
        self._assert_refused(resp)
        with tenant_context(self.school):
            from examinations.models import ExamMark

            student = Student.objects.select_related("profile").get(id=self.student2.id)
            self.assertEqual(student.profile.last_name, "Second")  # profile not deleted either
            kept = ExamMark.objects.get(id=mark.id)
            self.assertEqual((kept.student_id, kept.marks_obtained), (self.student2.id, Decimal("72.50")))

    def test_student_with_published_results_is_refused_and_kept(self):
        from examinations.models import ExamMark, ExamResult

        exam, mark = self._exam_with_mark(self.student2, marks_obtained=Decimal("60"))
        with tenant_context(self.school):
            result = ExamResult.objects.create(
                examination=exam, student=self.student2, academic_year="2026", total_marks_obtained=Decimal("60"),
                total_max_marks=Decimal("100"), percentage=Decimal("60.00"), overall_grade="B", is_pass=True,
                subject_breakdown=[],
            )
            exam.is_published = True
            exam.save(update_fields=["is_published"])
            # Results alone are protected too: drop the mark, keep the published result.
            ExamMark.objects.filter(id=mark.id).delete()
        resp = self._client_as(self.owner_user).delete(self._url(self.student2), HTTP_HOST=self.DOMAIN)
        self._assert_refused(resp)
        with tenant_context(self.school):
            self.assertTrue(Student.objects.filter(id=self.student2.id).exists())
            self.assertTrue(ExamResult.objects.filter(id=result.id, student=self.student2).exists())

    def test_student_without_protected_records_still_deletes(self):
        resp = self._client_as(self.owner_user).delete(self._url(self.student3), HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 204, resp.content)
        with tenant_context(self.school):
            self.assertFalse(Student.objects.filter(id=self.student3.id).exists())

    def test_deletion_still_needs_the_permission(self):
        self._give_role_only(self.random_staff_user, ["view_student"])
        resp = self._client_as(self.random_staff_user).delete(self._url(self.student3), HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 403)
        with tenant_context(self.school):
            self.assertTrue(Student.objects.filter(id=self.student3.id).exists())

    # --- shared profiles, logins and tenant scope ------------------------------------------------------------

    def test_profile_shared_with_a_staff_record_survives(self):
        student = self._make_student("ENR-PR-STAFF", "Sia", "Shared", self.level_9, self.section_9a, "2026")
        with tenant_context(self.school):
            staff = StaffMember.objects.create(profile=student.profile, employee_id="EMP-PR-SH", designation="Teacher")
        resp = self._client_as(self.owner_user).delete(self._url(student), HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 204, resp.content)
        with tenant_context(self.school):
            self.assertFalse(Student.objects.filter(id=student.id).exists())
            self.assertTrue(Profile.objects.filter(id=student.profile_id).exists())
            self.assertTrue(StaffMember.objects.filter(id=staff.id, profile_id=student.profile_id).exists())

    def test_profile_shared_with_a_parent_record_survives(self):
        student = self._make_student("ENR-PR-PAR", "Pia", "Shared", self.level_9, self.section_9a, "2026")
        with tenant_context(self.school):
            parent = Parent.objects.create(profile=student.profile, occupation="Nurse")
        resp = self._client_as(self.owner_user).delete(self._url(student), HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 204, resp.content)
        with tenant_context(self.school):
            self.assertFalse(Student.objects.filter(id=student.id).exists())
            self.assertTrue(Profile.objects.filter(id=student.profile_id).exists())
            self.assertTrue(Parent.objects.filter(id=parent.id, profile_id=student.profile_id).exists())

    def _login_status(self, user, domain):
        return APIClient().post(
            "/api/auth/login/", {"username": user.username, "password": "Pass1234!"}, HTTP_HOST=domain
        ).status_code

    def test_student_only_login_is_kept_but_loses_access_to_this_school(self):
        login = self.student_login_user  # linked to student1 with only the student role here
        self.assertEqual(self._login_status(login, self.DOMAIN), 200)
        resp = self._client_as(self.owner_user).delete(self._url(self.student1), HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 204, resp.content)
        connection.set_schema_to_public()
        self.assertTrue(User.objects.filter(id=login.id).exists(), "the global login is not deleted")
        with tenant_context(self.school):
            self.assertFalse(UserRole.objects.filter(user_id=login.id, role__slug="student").exists())
            self.assertFalse(UserRole.objects.filter(user_id=login.id).exists())
        self.assertNotEqual(self._login_status(login, self.DOMAIN), 200, "no longer a member of this school")

    def test_login_belonging_to_a_second_school_still_works_there(self):
        login = self.student_login_user
        with tenant_context(self.school2):
            role, _ = Role.objects.get_or_create(slug="parent", defaults={"name": "Parent", "is_system_role": True})
            UserRole.objects.create(user=login, role=role)
        self.assertEqual(self._login_status(login, "promotest2.localhost"), 200)
        resp = self._client_as(self.owner_user).delete(self._url(self.student1), HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 204, resp.content)
        self.assertEqual(self._login_status(login, "promotest2.localhost"), 200, "still usable in the other school")
        with tenant_context(self.school2):
            self.assertTrue(UserRole.objects.filter(user_id=login.id, role__slug="parent").exists())

    def test_fee_and_payment_records_prevent_deletion_and_are_unchanged(self):
        from fees.models import FeeHead, Payment, StudentFee

        with tenant_context(self.school):
            head, _ = FeeHead.objects.get_or_create(name="Deletion Test Tuition")
            fee = StudentFee.objects.create(student=self.student2, fee_head=head, academic_year="2026",
                                            amount_due=Decimal("5000.00"))
            payment = Payment.objects.create(student=self.student2, amount=Decimal("1500.00"),
                                             receipt_number="RCPT-DEL-1")
        resp = self._client_as(self.owner_user).delete(self._url(self.student2), HTTP_HOST=self.DOMAIN)
        self._assert_refused(resp)
        with tenant_context(self.school):
            self.assertTrue(Student.objects.filter(id=self.student2.id).exists())
            kept_fee = StudentFee.objects.get(id=fee.id)
            kept_payment = Payment.objects.get(id=payment.id)
            self.assertEqual((kept_fee.student_id, kept_fee.amount_due), (self.student2.id, Decimal("5000.00")))
            self.assertEqual((kept_payment.student_id, kept_payment.amount, kept_payment.status),
                             (self.student2.id, Decimal("1500.00"), "completed"))

    def test_unknown_student_returns_404(self):
        resp = self._client_as(self.owner_user).delete(
            f"/api/students/detail/{uuid_module.uuid4()}/", HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 404)

    def test_student_from_another_school_cannot_be_deleted(self):
        resp = self._client_as(self.owner_user).delete(self._url(self.other_tenant_student), HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 404)
        with tenant_context(self.school2):
            self.assertTrue(Student.objects.filter(id=self.other_tenant_student.id).exists())


class StudentDirectoryFilterAndMaskingTests(PromotionFixtureMixin, TransactionTestCase):
    """Student list/detail: hidden sensitive fields are null (not placeholders), and level/section filters are
    ID-based and must hold for the SAME current enrollment."""

    LIST = "/api/students/list/"

    def _ids(self, client, **params):
        resp = client.get(self.LIST, {**params, "page_size": 100}, HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 200, resp.content)
        rows = resp.data["results"]
        ids = [r["id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)), "no student is listed twice")
        return set(ids)

    def _viewer(self):
        self._give_role_only(self.random_staff_user, ["view_student"])  # may view, may not edit students
        return self._client_as(self.random_staff_user)

    def _mark_sensitive(self):
        with tenant_context(self.school):
            Student.objects.filter(id=self.student1.id).update(caste_category="OBC", is_rte=True)

    # --- hidden vs visible -----------------------------------------------------------------------------------

    def test_hidden_sensitive_fields_are_null_for_a_viewer(self):
        self._mark_sensitive()
        client = self._viewer()
        row = next(r for r in client.get(self.LIST, HTTP_HOST=self.DOMAIN).data["results"] if r["id"] == self.student1.id)
        self.assertIsNone(row["caste_category"])
        self.assertIsNone(row["is_rte"])
        self.assertTrue(row["sensitive_hidden"])
        detail = client.get(f"/api/students/detail/{self.student1.id}/", HTTP_HOST=self.DOMAIN)
        self.assertEqual(detail.status_code, 200)
        self.assertIsNone(detail.data["caste_category"])
        self.assertIsNone(detail.data["is_rte"])
        self.assertTrue(detail.data["sensitive_hidden"])

    def test_sensitive_fields_are_real_values_for_an_editor(self):
        self._mark_sensitive()
        client = self._client_as(self.owner_user)
        row = next(r for r in client.get(self.LIST, HTTP_HOST=self.DOMAIN).data["results"] if r["id"] == self.student1.id)
        self.assertEqual((row["caste_category"], row["is_rte"], row["sensitive_hidden"]), ("OBC", True, False))
        other = next(r for r in client.get(self.LIST, HTTP_HOST=self.DOMAIN).data["results"] if r["id"] == self.student2.id)
        self.assertIs(other["is_rte"], False, "a real 'not RTE' stays False for an editor")
        detail = client.get(f"/api/students/detail/{self.student1.id}/", HTTP_HOST=self.DOMAIN).data
        self.assertEqual((detail["caste_category"], detail["is_rte"], detail["sensitive_hidden"]), ("OBC", True, False))

    # --- level and section on the same current enrollment ------------------------------------------------------

    def test_level_and_section_must_match_the_same_current_enrollment(self):
        # Inconsistent data: student2 has two "current" enrollments (Grade 9 / 9A in 2026, Grade 10 / 10B in 2027).
        with tenant_context(self.school):
            StudentLevel.objects.create(student=self.student2, level=self.level_10, section=self.section_10b,
                                        academic_year="2027", is_current=True)
        client = self._client_as(self.owner_user)
        # Level from one enrollment and section from the other must NOT match.
        self.assertNotIn(self.student2.id, self._ids(client, level=str(self.level_10.id), section=str(self.section_9a.id)))
        # Each real pair matches, and the student is listed once.
        self.assertIn(self.student2.id, self._ids(client, level=str(self.level_10.id), section=str(self.section_10b.id)))
        self.assertIn(self.student2.id, self._ids(client, level=str(self.level_9.id), section=str(self.section_9a.id)))

    def test_a_non_current_enrollment_does_not_match(self):
        with tenant_context(self.school):
            StudentLevel.objects.create(student=self.student3, level=self.level_10, section=self.section_10a,
                                        academic_year="2025", is_current=False)
        client = self._client_as(self.owner_user)
        self.assertNotIn(self.student3.id, self._ids(client, level=str(self.level_10.id)))
        self.assertIn(self.student3.id, self._ids(client, level=str(self.level_9.id)))

    def test_section_filter_alone(self):
        client = self._client_as(self.owner_user)
        ids = self._ids(client, section=str(self.section_9a.id))
        self.assertTrue({self.student1.id, self.student2.id, self.student3.id} <= ids)
        self.assertNotIn(self.final_student.id, ids)

    # --- duplicate level names across programs -------------------------------------------------------------------

    def test_same_level_name_in_another_program_is_not_mixed_in(self):
        with tenant_context(self.school):
            other_program = Program.objects.create(name="Evening School", code="EVPR")
            other_grade_9 = AcademicLevel.objects.create(program=other_program, name="Grade 9", order=1)
            other_9a = Section.objects.create(level=other_grade_9, name="A", capacity=30)
        evening = self._make_student("ENR-PR-EVE", "Eve", "Ning", other_grade_9, other_9a, "2026")
        client = self._client_as(self.owner_user)

        day = self._ids(client, level=str(self.level_9.id))
        self.assertIn(self.student1.id, day)
        self.assertNotIn(evening.id, day, "Grade 9 of another program must not be mixed in")
        self.assertEqual(self._ids(client, level=str(other_grade_9.id)), {evening.id})
        self.assertEqual(self._ids(client, section=str(other_9a.id)), {evening.id})

    def test_a_name_instead_of_an_id_matches_nothing(self):
        client = self._client_as(self.owner_user)
        self.assertEqual(self._ids(client, level="Grade 9"), set())
        self.assertEqual(self._ids(client, section="A"), set())
