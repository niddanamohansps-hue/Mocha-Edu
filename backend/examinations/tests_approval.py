"""Marks approval workflow: teacher -> HOD -> examination controller (examinations.approval)."""
import datetime
import threading
from decimal import Decimal
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TransactionTestCase
from django_tenants.utils import tenant_context
from rest_framework.test import APIClient

from accounts.models import User
from academics.models import AcademicYear
from core.models import AuditLog
from profiles.models import Profile
from staff.models import StaffMember

from .models import (
    ExamMark, ExamResponsibility, ExamResult, ExaminationSettings, Examination, MarksSubmission, MarksSubmissionEvent,
)
from .tests import ExamFixtureMixin

D = Decimal
S = MarksSubmission.State


class ApprovalFixture(ExamFixtureMixin):
    def setUp(self):
        super().setUp()
        self.paper = self._create_schedule()  # Math, Grade 10 section A: students Sam Pupil and Alex Second
        with tenant_context(self.school):
            self.year = AcademicYear.objects.create(name="2026", start_date=datetime.date(2026, 1, 1),
                                                    end_date=datetime.date(2026, 12, 31), is_current=True)
            ExaminationSettings.objects.update_or_create(singleton=True, defaults={"require_marks_approval": True})
        self.hod_user, self.hod = self._staff("appr_hod", ["view_examinations", "review_marks"])
        self.ctrl_user, self.ctrl = self._staff("appr_ctrl", ["view_examinations", "approve_marks"])
        self.ctrl2_user, self.ctrl2 = self._staff("appr_ctrl2", ["view_examinations", "approve_marks"])
        self.hod_assignment = self._assign("hod", self.hod, subject=self.subject)
        self._assign("controller", self.ctrl)
        self._assign("controller", self.ctrl2)
        self.m1 = self._mark(self.student, D("70"))
        self.m2 = self._mark(self.student2, D("55"))

    # --- helpers ---------------------------------------------------------------------------------------------

    def _staff(self, username, perms):
        user = User.objects.create_user(username=username, email=f"{username}@examtest.com", password="Pass1234!")
        with tenant_context(self.school):
            profile = Profile.objects.create(user_id=user.id, first_name=username, last_name="Staff")
            staff = StaffMember.objects.create(profile=profile, employee_id=f"EMP-{username}", designation="Teacher")
        self._grant(user, perms)
        return user, staff

    def _grant(self, user, codenames):
        """Replace the user's roles with one custom role holding exactly ``codenames`` (unique slug per role)."""
        import uuid

        from roles.models import Permission, Role, UserRole

        with tenant_context(self.school):
            tag = uuid.uuid4().hex[:8]
            role = Role.objects.create(name=f"approval-{tag}", slug=f"approval-{tag}", is_system_role=False)
            role.permissions.set(Permission.objects.filter(codename__in=codenames))
            UserRole.objects.filter(user=user).delete()
            UserRole.objects.create(user=user, role=role)

    def _assign(self, kind, staff, subject=None, level=None, valid_from=datetime.date(2026, 1, 1), valid_to=None, year=None):
        with tenant_context(self.school):
            return ExamResponsibility.objects.create(kind=kind, staff_member=staff, subject=subject, level=level,
                                                     academic_year=year or self.year, valid_from=valid_from, valid_to=valid_to)

    def _mark(self, student, marks, **kw):
        with tenant_context(self.school):
            return ExamMark.objects.create(exam_schedule=self.paper, student=student, marks_obtained=marks, **kw)

    def _sub(self):
        with tenant_context(self.school):
            return MarksSubmission.objects.filter(schedule=self.paper).first()

    def _version(self):
        sub = self._sub()
        return sub.version if sub else 1

    def _act(self, user, action, version=None, **body):
        body.setdefault("expected_version", self._version() if version is None else version)
        return self._client_as(user).post(f"/api/examinations/schedules/{self.paper.id}/submission/{action}/", body,
                                          format="json", HTTP_HOST=self.DOMAIN)

    def _approve_all(self):
        self.assertEqual(self._act(self.instructor_user, "submit").status_code, 200)
        self.assertEqual(self._act(self.hod_user, "hod-approve").status_code, 200)
        r = self._act(self.ctrl_user, "controller-approve")
        self.assertEqual(r.status_code, 200, r.data)

    def _publish(self, **body):
        return self._client_as(self.owner_user).post(f"/api/examinations/examinations/{self.examination.id}/publish/",
                                                     body, format="json", HTTP_HOST=self.DOMAIN)

    def _audits(self, action):
        with tenant_context(self.school):
            return AuditLog.objects.filter(action=action)

    def _code(self, resp):
        return resp.data.get("code") if hasattr(resp, "data") and isinstance(resp.data, dict) else None


class WorkflowTests(ApprovalFixture, TransactionTestCase):
    def test_full_path_locks_the_paper_and_allows_publication(self):
        from notifications.models import EmailOutboxEvent

        self.assertEqual(self._publish().data["code"], "approval_incomplete")  # nothing approved yet
        self._approve_all()
        sub = self._sub()
        self.assertEqual((sub.state, sub.version, sub.hod_approved_version), (S.CONTROLLER_APPROVED, 1, 1))
        with tenant_context(self.school):
            self.paper.refresh_from_db()
            self.assertTrue(self.paper.is_locked)
            events = list(sub.events.order_by("created_at", "id"))
            self.assertEqual([e.action for e in events], ["initialized", "submit", "hod_approve", "controller_approve"])
            self.assertEqual([e.actor_capacity for e in events], ["system", "teacher", "hod", "controller"])
            self.assertEqual(len(events[-1].snapshot), 2)  # the approved values, per student
            self.assertIsNone(events[1].snapshot)
        for action in ("marks_submitted_for_review", "marks_hod_approved", "marks_controller_approved"):
            self.assertEqual(self._audits(action).count(), 1, action)
        resp = self._publish()
        self.assertEqual(resp.status_code, 200, resp.data)
        with tenant_context(self.school):
            self.assertEqual(ExamResult.objects.count(), 2)
            # The existing result-published notification is queued as before.
            self.assertTrue(EmailOutboxEvent.objects.filter(to_email=self.student_user.email).exists())

    def test_invalid_transitions_are_refused(self):
        r = self._act(self.hod_user, "hod-approve")
        self.assertEqual((r.status_code, self._code(r)), (409, "invalid_transition"))
        self._act(self.instructor_user, "submit")
        for user, action in ((self.ctrl_user, "controller-approve"), (self.ctrl_user, "reopen"),
                             (self.instructor_user, "submit"), (self.ctrl_user, "acknowledge")):
            r = self._act(user, action, comment="x")
            self.assertEqual((r.status_code, self._code(r)), (409, "invalid_transition"), action)
        self.assertEqual(self._act(self.ctrl_user, "promote").status_code, 404)

    def test_returns_need_a_comment_and_resubmission_increments_the_version(self):
        self._act(self.instructor_user, "submit")
        r = self._act(self.hod_user, "return", comment="   ")
        self.assertEqual((r.status_code, self._code(r)), (400, "comment_required"))
        self.assertEqual(self._act(self.hod_user, "return", comment="Check question 4").status_code, 200)
        self.assertEqual((self._sub().state, self._sub().version), (S.RETURNED, 1))
        # Returned marks are editable again.
        r = self._client_as(self.instructor_user).post(
            f"/api/examinations/schedules/{self.paper.id}/marks/",
            {"records": [{"student": str(self.student.id), "marks_obtained": 72, "is_absent": False}]},
            HTTP_HOST=self.DOMAIN, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self._act(self.instructor_user, "submit").status_code, 200)
        self.assertEqual((self._sub().state, self._sub().version), (S.SUBMITTED, 2))
        self.assertEqual(self._act(self.hod_user, "hod-approve").status_code, 200)
        # The controller can also return, with a comment; then reopen applies only to approved marks.
        self.assertEqual(self._act(self.ctrl_user, "return", comment="Total looks wrong").status_code, 200)
        with tenant_context(self.school):
            self.assertEqual(MarksSubmissionEvent.objects.filter(action="controller_return").count(), 1)
        self.assertEqual(self._act(self.instructor_user, "submit").status_code, 200)
        self.assertEqual(self._sub().version, 3)

    def test_reopen_needs_a_comment_and_unlocks_the_paper(self):
        self._approve_all()
        self.assertEqual(self._code(self._act(self.ctrl2_user, "reopen")), "comment_required")
        self.assertEqual(self._act(self.ctrl2_user, "reopen", comment="Correction requested by HOD").status_code, 200)
        with tenant_context(self.school):
            self.paper.refresh_from_db()
            self.assertFalse(self.paper.is_locked)
        self.assertEqual(self._sub().state, S.RETURNED)

    def test_transition_is_rolled_back_when_its_audit_cannot_be_written(self):
        with mock.patch("core.audit.log_action_required", side_effect=RuntimeError("audit down")):
            r = self._act(self.instructor_user, "submit")
        self.assertEqual((r.status_code, self._code(r)), (400, "not_saved"))
        self.assertIsNone(self._sub())  # not even the initial draft row survives
        with tenant_context(self.school):
            self.assertFalse(MarksSubmissionEvent.objects.exists())

    def test_disabled_setting_refuses_actions_and_publishing_is_unchanged(self):
        with tenant_context(self.school):
            ExaminationSettings.objects.filter(singleton=True).update(require_marks_approval=False)
        r = self._act(self.instructor_user, "submit")
        self.assertEqual((r.status_code, self._code(r)), (409, "approval_not_enabled"))
        self.assertEqual(self._publish().status_code, 200)


class IdentityAndScopeTests(ApprovalFixture, TransactionTestCase):
    def test_nobody_reviews_their_own_submission_not_even_the_owner(self):
        self.assertEqual(self._act(self.owner_user, "submit").status_code, 200)
        with tenant_context(self.school):
            self.assertEqual(self._sub().events.get(action="submit").actor_capacity, "owner")
        r = self._act(self.owner_user, "hod-approve")
        self.assertEqual((r.status_code, self._code(r)), (403, "self_approval"))

    def test_the_hod_approver_is_never_the_controller_approver(self):
        # Give the HOD controller rights too: they still cannot approve the version they approved as HOD.
        self._grant(self.hod_user, ["view_examinations", "review_marks", "approve_marks"])
        self._assign("controller", self.hod)
        self._act(self.instructor_user, "submit")
        self._act(self.hod_user, "hod-approve")
        r = self._act(self.hod_user, "controller-approve")
        self.assertEqual((r.status_code, self._code(r)), (403, "same_approver"))

    def test_owner_acts_without_assignment_but_keeps_separation_of_duties(self):
        with tenant_context(self.school):
            ExamResponsibility.objects.update(is_active=False)  # nobody is assigned at all
        self._act(self.instructor_user, "submit")
        r = self._act(self.owner_user, "hod-approve")
        self.assertEqual(r.status_code, 200, r.data)
        r = self._act(self.owner_user, "controller-approve")
        self.assertEqual((r.status_code, self._code(r)), (403, "same_approver"))
        with tenant_context(self.school):
            self.assertEqual(self._sub().events.get(action="hod_approve").actor_capacity, "owner")

    def test_non_owner_hod_is_blocked_when_no_hod_is_assigned(self):
        with tenant_context(self.school):
            ExamResponsibility.objects.filter(kind="hod").update(is_active=False)
        self._act(self.instructor_user, "submit")
        r = self._act(self.hod_user, "hod-approve")
        self.assertEqual((r.status_code, self._code(r)), (409, "no_hod_assigned"))
        self.assertIn("must be assigned", r.data["error"])

    def test_hod_scope_by_subject_dates_year_and_permission(self):
        self._act(self.instructor_user, "submit")
        science_hod_user, science_hod = self._staff("appr_sci", ["view_examinations", "review_marks"])
        self._assign("hod", science_hod, subject=self.second_subject)
        self.assertEqual(self._code(self._act(science_hod_user, "hod-approve")), "out_of_scope")
        # An expired assignment and one for another year do not cover the paper.
        expired_user, expired = self._staff("appr_old", ["view_examinations", "review_marks"])
        self._assign("hod", expired, subject=self.subject, valid_from=datetime.date(2025, 1, 1), valid_to=datetime.date(2025, 12, 31))
        with tenant_context(self.school):
            other_year = AcademicYear.objects.create(name="2027", start_date=datetime.date(2027, 1, 1), end_date=datetime.date(2027, 12, 31))
        next_year_user, next_year = self._staff("appr_next", ["view_examinations", "review_marks"])
        self._assign("hod", next_year, subject=self.subject, year=other_year)
        for user in (expired_user, next_year_user):
            self.assertEqual(self._code(self._act(user, "hod-approve")), "out_of_scope")
        # Assigned but without the permission: refused.
        self._grant(self.hod_user, ["view_examinations"])
        self.assertEqual(self._code(self._act(self.hod_user, "hod-approve")), "out_of_scope")

    def test_controller_scope_by_level(self):
        with tenant_context(self.school):
            ExamResponsibility.objects.filter(kind="controller").update(is_active=False)
        level_user, level_ctrl = self._staff("appr_lvl", ["view_examinations", "approve_marks"])
        self._assign("controller", level_ctrl, level=self.other_level_subject.level)  # Grade 11 only
        self._act(self.instructor_user, "submit")
        self._act(self.hod_user, "hod-approve")
        self.assertEqual(self._code(self._act(level_user, "controller-approve")), "out_of_scope")
        self._assign("controller", level_ctrl, level=self.level)  # now also Grade 10
        self.assertEqual(self._act(level_user, "controller-approve").status_code, 200)

    def test_unauthorized_callers_learn_nothing_about_the_paper(self):
        self._act(self.instructor_user, "submit")  # submitted, version 1
        for action, version in (("submit", 7), ("submit", 1), ("hod-approve", 7), ("controller-approve", 1), ("reopen", 1)):
            r = self._act(self.other_instructor_user, action, version=version, comment="x")
            self.assertEqual((r.status_code, self._code(r)), (403, "out_of_scope"), action)
            self.assertNotIn("current_state", r.data, action)
            self.assertNotIn("current_version", r.data, action)
        # Without review_marks, a missing HOD assignment is not revealed either.
        with tenant_context(self.school):
            ExamResponsibility.objects.filter(kind="hod").update(is_active=False)
        self._grant(self.hod_user, ["view_examinations"])
        self.assertEqual(self._code(self._act(self.hod_user, "hod-approve")), "out_of_scope")

    def test_teacher_cannot_submit_a_paper_they_do_not_teach(self):
        r = self._act(self.other_instructor_user, "submit")
        self.assertEqual((r.status_code, self._code(r)), (403, "out_of_scope"))


class IntegrityTests(ApprovalFixture, TransactionTestCase):
    def test_missing_marks_need_a_reason_which_reviewers_see(self):
        with tenant_context(self.school):
            ExamMark.objects.filter(pk=self.m2.pk).update(marks_obtained=None)  # present without marks: a gap
        r = self._act(self.instructor_user, "submit")
        self.assertEqual((r.status_code, self._code(r)), (400, "gap_reason_required"))
        self.assertEqual(r.data["missing"], 1)
        self.assertEqual(self._code(self._act(self.instructor_user, "submit", gap_reason="  \n ")), "gap_reason_required")
        self.assertEqual(self._act(self.instructor_user, "submit", gap_reason="Script lost in transit").status_code, 200)
        detail = self._client_as(self.hod_user).get(f"/api/examinations/schedules/{self.paper.id}/submission/", HTTP_HOST=self.DOMAIN).data
        self.assertEqual(detail["submitted_gap_reason"], "Script lost in transit")
        self.assertEqual(len(detail["submitted_gaps"]), 1)
        # Approval never replaces the publish completeness check, nor does that check's reason replace approval.
        self._act(self.hod_user, "hod-approve")
        self._act(self.ctrl_user, "controller-approve")
        self.assertEqual(self._publish().data["code"], "incomplete_marks")
        self.assertEqual(self._publish(incomplete_reason="Script lost").status_code, 200)

    def test_incomplete_marks_reason_never_bypasses_approval(self):
        # Nothing is approved; a reason for missing marks must not open the gate.
        r = self._publish(incomplete_reason="Script lost")
        self.assertEqual(r.data["code"], "approval_incomplete")

    def test_stale_version_and_changed_marks_are_refused(self):
        self._act(self.instructor_user, "submit")
        self.assertEqual(self._code(self._act(self.hod_user, "hod-approve", version=2)), "stale_version")
        self.assertEqual(self._code(self._act(self.hod_user, "hod-approve", version="")), "stale_version")
        with tenant_context(self.school):
            ExamMark.objects.filter(pk=self.m1.pk).update(marks_obtained=D("71"))  # changed outside the workflow
        self.assertEqual(self._code(self._act(self.hod_user, "hod-approve")), "marks_changed")

    def test_publish_refuses_a_paper_changed_after_final_approval(self):
        self._approve_all()
        with tenant_context(self.school):
            ExamMark.objects.filter(pk=self.m1.pk).update(marks_obtained=D("99"))
        r = self._publish()
        self.assertEqual(r.data["code"], "approval_incomplete")
        self.assertEqual(r.data["papers"][0]["reason"], "changed_after_approval")


class EditingLockTests(ApprovalFixture, TransactionTestCase):
    def _post_marks(self, user):
        body = {"records": [{"student": str(self.student.id), "marks_obtained": 75, "is_absent": False}]}
        return self._client_as(user).post(f"/api/examinations/schedules/{self.paper.id}/marks/", body,
                                          HTTP_HOST=self.DOMAIN, format="json")

    def test_every_marks_path_is_closed_under_review(self):
        self._act(self.instructor_user, "submit")
        for user in (self.instructor_user, self.owner_user):  # the owner's manage_marks bypass does not apply
            r = self._post_marks(user)
            self.assertEqual((r.status_code, self._code(r)), (423, "marks_under_review"))
        upload = SimpleUploadedFile("m.csv", b"enrollment_id,marks\nENR-EX-1,10\n", content_type="text/csv")
        r = self._client_as(self.owner_user).post(f"/api/examinations/schedules/{self.paper.id}/marks-import/",
                                                  {"file": upload}, HTTP_HOST=self.DOMAIN)
        self.assertEqual(r.status_code, 423)
        r = self._client_as(self.owner_user).post(f"/api/examinations/schedules/{self.paper.id}/component-marks/",
                                                  {"records": []}, HTTP_HOST=self.DOMAIN, format="json")
        self.assertEqual(r.status_code, 423)
        r = self._client_as(self.owner_user).patch(f"/api/examinations/schedules/{self.paper.id}/", {"max_marks": "80.00"},
                                                   HTTP_HOST=self.DOMAIN, format="json")
        self.assertEqual(r.status_code, 423)
        with tenant_context(self.school):
            self.assertEqual(ExamMark.objects.get(pk=self.m1.pk).marks_obtained, D("70"))

    def test_service_level_guard_also_refuses(self):
        from rest_framework.exceptions import APIException

        from .marks import record_marks

        self._act(self.instructor_user, "submit")
        with tenant_context(self.school):
            with self.assertRaises(APIException):
                record_marks(self.paper, [{"student": str(self.student.id), "marks_obtained": D("1"), "is_absent": False,
                                           "attendance": "present"}], entered_by=None, user_id=None)

    def test_approved_paper_cannot_be_unlocked_with_the_lock_switch(self):
        self._approve_all()
        r = self._client_as(self.owner_user).post(f"/api/examinations/schedules/{self.paper.id}/lock/", {"is_locked": False},
                                                  HTTP_HOST=self.DOMAIN, format="json")
        self.assertEqual((r.status_code, r.data["code"]), (409, "invalid_transition"))

    def test_with_approval_off_marks_editing_is_unchanged(self):
        self._act(self.instructor_user, "submit")
        with tenant_context(self.school):
            ExaminationSettings.objects.filter(singleton=True).update(require_marks_approval=False)
        self.assertEqual(self._post_marks(self.instructor_user).status_code, 200)


class AdjustmentTests(ApprovalFixture, TransactionTestCase):
    def _grace(self, mark, grace, reason="Board moderation"):
        return self._client_as(self.owner_user).post(f"/api/examinations/marks/{mark.id}/grace/",
                                                     {"grace_marks": str(grace), "reason": reason}, HTTP_HOST=self.DOMAIN, format="json")

    def test_adjusting_approved_marks_before_publication_needs_controller_approval_again(self):
        self._approve_all()
        self.assertEqual(self._grace(self.m2, 3).status_code, 200)
        sub = self._sub()
        self.assertEqual((sub.state, sub.version, sub.hod_approved_version), (S.HOD_APPROVED, 2, 2))
        with tenant_context(self.school):
            ev = sub.events.get(action="adjusted")
            self.assertEqual((ev.from_state, ev.to_state), (S.CONTROLLER_APPROVED, S.HOD_APPROVED))
            self.assertEqual(ExamMark.objects.get(pk=self.m2.pk).changes.filter(kind="grace").count(), 1)  # history kept
        self.assertEqual(self._audits("marks_adjusted_after_approval").count(), 1)
        self.assertEqual(self._publish().data["code"], "approval_incomplete")
        self.assertEqual(self._code(self._act(self.hod_user, "controller-approve")), "out_of_scope")
        self.assertEqual(self._act(self.ctrl2_user, "controller-approve").status_code, 200)
        self.assertEqual(self._publish().status_code, 200)

    def test_the_hod_approver_still_cannot_reapprove_as_controller_after_an_adjustment(self):
        self._grant(self.hod_user, ["view_examinations", "review_marks", "approve_marks"])
        self._assign("controller", self.hod)
        self._approve_all()
        self._grace(self.m2, 2)
        self.assertEqual(self._code(self._act(self.hod_user, "controller-approve")), "same_approver")

    def test_moderation_of_approved_marks_also_needs_reapproval(self):
        from .moderation import apply_moderation

        self._approve_all()
        with tenant_context(self.school):
            apply_moderation(self.paper, method="add", value="2", reason="Paper was hard", user_id=self.ctrl_user.id)
        self.assertEqual((self._sub().state, self._sub().version), (S.HOD_APPROVED, 2))

    def test_after_publication_the_result_refreshes_at_once_and_the_controller_only_acknowledges(self):
        self._approve_all()
        self.assertEqual(self._publish().status_code, 200)
        with tenant_context(self.school):
            before = ExamResult.objects.get(student=self.student2).total_marks_obtained
        self.assertEqual(self._grace(self.m2, 4, reason="Board grace").status_code, 200)
        with tenant_context(self.school):
            # Visible immediately: the published result already shows the grace.
            self.assertEqual(ExamResult.objects.get(student=self.student2).total_marks_obtained, before + 4)
            audit = AuditLog.objects.get(action="published_result_refreshed")
            self.assertEqual(audit.changes["previous"]["total_marks_obtained"], str(before))
            self.assertEqual((audit.changes["trigger"]["kind"], audit.changes["reason"]), ("grace", "Board grace"))
            self.assertEqual(audit.actor_id, self.owner_user.id)
        sub = self._sub()
        self.assertEqual((sub.state, sub.needs_acknowledgment), (S.CONTROLLER_APPROVED, True))
        # Not an approval: the teacher and HOD cannot acknowledge; other steps are closed after publication.
        self.assertEqual(self._code(self._act(self.hod_user, "acknowledge")), "out_of_scope")
        self.assertEqual(self._code(self._act(self.ctrl_user, "reopen", comment="x")), "exam_published")
        self.assertEqual(self._act(self.ctrl_user, "acknowledge", comment="Noted").status_code, 200)
        sub = self._sub()
        self.assertFalse(sub.needs_acknowledgment)
        with tenant_context(self.school):
            self.assertEqual(sub.events.filter(action="acknowledge").count(), 1)

    def test_published_result_refresh_rolls_back_when_its_audit_fails(self):
        with tenant_context(self.school):
            ExaminationSettings.objects.filter(singleton=True).update(require_marks_approval=False)
        self.assertEqual(self._publish().status_code, 200)
        with tenant_context(self.school):
            before = ExamResult.objects.get(student=self.student2).total_marks_obtained
        real = __import__("core.audit", fromlist=["log_action_required"]).log_action_required

        def failing(request, action, *a, **k):
            if action == "published_result_refreshed":
                raise RuntimeError("audit down")
            return real(request, action, *a, **k)

        with mock.patch("core.audit.log_action_required", side_effect=failing):
            with self.assertRaises(RuntimeError):
                with tenant_context(self.school):
                    from .marks import apply_grace

                    apply_grace(ExamMark.objects.get(pk=self.m2.pk), D("3"), "Board grace", self.owner_user.id)
        with tenant_context(self.school):
            self.assertEqual(ExamResult.objects.get(student=self.student2).total_marks_obtained, before)
            self.assertEqual(ExamMark.objects.get(pk=self.m2.pk).grace_marks, D("0"))


class InitializationAndApiTests(ApprovalFixture, TransactionTestCase):
    def test_turning_approval_on_starts_drafts_from_current_marks_once(self):
        from .approval import paper_state

        with tenant_context(self.school):
            ExaminationSettings.objects.filter(singleton=True).update(require_marks_approval=False)
        client = self._client_as(self.owner_user)
        url = "/api/examinations/settings/"
        self.assertEqual(client.patch(url, {"require_marks_approval": True}, format="json", HTTP_HOST=self.DOMAIN).status_code, 200)
        sub = self._sub()
        with tenant_context(self.school):
            self.assertEqual((sub.state, sub.version, sub.marks_digest), (S.DRAFT, 1, paper_state(self.paper)[0]))
            self.assertEqual(ExamMark.objects.get(pk=self.m1.pk).marks_obtained, D("70"))
            self.assertEqual(sub.events.count(), 1)
        # Off and on again: nothing is duplicated.
        off = client.patch(url, {"require_marks_approval": False, "reason": "Pausing for the term"}, format="json",
                           HTTP_HOST=self.DOMAIN)
        self.assertEqual(off.status_code, 200, off.data)
        client.patch(url, {"require_marks_approval": True}, format="json", HTTP_HOST=self.DOMAIN)
        with tenant_context(self.school):
            self.assertEqual(MarksSubmission.objects.count(), 1)
            self.assertEqual(MarksSubmissionEvent.objects.count(), 1)
        self.assertEqual(self._audits("marks_approval_initialized").count(), 2)
        self.assertEqual(self._act(self.instructor_user, "submit").status_code, 200)

    def test_empty_papers_and_draft_examinations_can_still_be_deleted(self):
        import datetime as dt

        from .models import ExamType

        empty = self._create_schedule(subject=self.second_subject, date=dt.date(2026, 6, 4))
        with tenant_context(self.school):
            other_exam = Examination.objects.create(academic_year="2026", name="Unit 2",
                                                    exam_type=ExamType.objects.create(name="Unit", order=2),
                                                    start_date=dt.date(2026, 7, 1), end_date=dt.date(2026, 7, 5))
            ExaminationSettings.objects.filter(singleton=True).update(require_marks_approval=False)
        with tenant_context(self.school):
            from .models import ExamSchedule

            ExamSchedule.objects.create(examination=other_exam, academic_year="2026", section=self.section_a,
                                        subject=self.second_subject, date=dt.date(2026, 7, 2),
                                        start_time=dt.time(9, 0), end_time=dt.time(11, 0),
                                        max_marks=D("100"), pass_marks=D("40"))
        owner = self._client_as(self.owner_user)
        owner.patch("/api/examinations/settings/", {"require_marks_approval": True}, format="json", HTTP_HOST=self.DOMAIN)
        with tenant_context(self.school):
            self.assertEqual(MarksSubmission.objects.count(), 3)  # every paper got a draft
        # An empty paper deletes; its untouched draft goes with it, on record.
        self.assertEqual(owner.delete(f"/api/examinations/schedules/{empty.id}/", HTTP_HOST=self.DOMAIN).status_code, 204)
        self.assertEqual(self._audits("marks_approval_draft_discarded").count(), 1)
        # A paper with marks stays protected, and keeps its draft.
        self.assertEqual(owner.delete(f"/api/examinations/schedules/{self.paper.id}/", HTTP_HOST=self.DOMAIN).status_code, 409)
        self.assertIsNotNone(self._sub())
        # A draft examination whose papers are all empty deletes too.
        self.assertEqual(owner.delete(f"/api/examinations/examinations/{other_exam.id}/", HTTP_HOST=self.DOMAIN).status_code, 204)
        with tenant_context(self.school):
            self.assertFalse(Examination.objects.filter(pk=other_exam.pk).exists())
            self.assertEqual(MarksSubmission.objects.count(), 1)

    def test_deleting_staff_or_year_with_assignments_is_a_clear_400(self):
        """M5: PROTECT links from approval records used to surface as a 500."""
        client = self._client_as(self.owner_user)
        with tenant_context(self.school):
            old_year = AcademicYear.objects.create(name="2025", start_date=datetime.date(2025, 1, 1),
                                                   end_date=datetime.date(2025, 12, 31), is_current=False)
        self._assign("controller", self.ctrl2, year=old_year)
        for url in (f"/api/staff/members/{self.hod.id}/", f"/api/academics/academic-years/{old_year.id}/"):
            r = client.delete(url, HTTP_HOST=self.DOMAIN)
            self.assertEqual((r.status_code, r.data.get("code")), (400, "protected"), url)
        with tenant_context(self.school):
            self.assertTrue(StaffMember.objects.filter(pk=self.hod.pk).exists())
            self.assertTrue(AcademicYear.objects.filter(pk=old_year.pk).exists())
            self.assertTrue(ExamResponsibility.objects.filter(pk=self.hod_assignment.pk).exists())

    def test_responsibility_api_validates_and_never_deletes(self):
        client = self._client_as(self.owner_user)
        url = "/api/examinations/responsibilities/"
        base = {"staff_member": str(self.ctrl.id), "academic_year": str(self.year.id), "valid_from": "2026-01-01"}
        self.assertEqual(client.post(url, {**base, "kind": "hod"}, format="json", HTTP_HOST=self.DOMAIN).status_code, 400)
        self.assertEqual(client.post(url, {**base, "kind": "controller", "subject": str(self.subject.id)}, format="json",
                                     HTTP_HOST=self.DOMAIN).status_code, 400)
        self.assertEqual(client.post(url, {**base, "kind": "hod", "subject": str(self.subject.id),
                                           "level": str(self.other_level_subject.level_id)}, format="json", HTTP_HOST=self.DOMAIN).status_code, 400)
        self.assertEqual(client.post(url, {**base, "kind": "controller"}, format="json", HTTP_HOST=self.DOMAIN).status_code, 400)  # duplicate
        created = client.post(url, {**base, "kind": "hod", "subject": str(self.subject.id)}, format="json", HTTP_HOST=self.DOMAIN)
        self.assertEqual(created.status_code, 201, created.data)
        rid = created.data["id"]
        self.assertEqual(client.delete(f"{url}{rid}/", HTTP_HOST=self.DOMAIN).status_code, 405)
        ended = client.post(f"{url}{rid}/deactivate/", HTTP_HOST=self.DOMAIN)
        self.assertEqual((ended.status_code, ended.data["is_active"]), (200, False))
        self.assertEqual(self._audits("exam_responsibility_ended").count(), 1)
        self.assertEqual(self._client_as(self.hod_user).get(url, HTTP_HOST=self.DOMAIN).status_code, 403)

    def test_queues_and_progress_show_only_what_each_person_may_see(self):
        self._act(self.instructor_user, "submit")
        hod_queue = self._client_as(self.hod_user).get("/api/examinations/submissions/?as=hod", HTTP_HOST=self.DOMAIN).data
        self.assertEqual([r["schedule"] for r in hod_queue["results"]], [str(self.paper.id)])
        sci_user, sci = self._staff("appr_sci2", ["view_examinations", "review_marks"])
        self._assign("hod", sci, subject=self.second_subject)
        self.assertEqual(self._client_as(sci_user).get("/api/examinations/submissions/?as=hod", HTTP_HOST=self.DOMAIN).data["count"], 0)
        mine = self._client_as(self.instructor_user).get(
            f"/api/examinations/submissions/?as=teacher&examination={self.examination.id}", HTTP_HOST=self.DOMAIN).data
        self.assertEqual(mine["count"], 1)
        other = self._client_as(self.other_instructor_user)
        self.assertEqual(other.get(f"/api/examinations/submissions/?as=teacher&examination={self.examination.id}",
                                   HTTP_HOST=self.DOMAIN).data["count"], 0)
        self.assertEqual(other.get(f"/api/examinations/schedules/{self.paper.id}/submission/", HTTP_HOST=self.DOMAIN).status_code, 404)
        progress = self._client_as(self.owner_user).get(
            f"/api/examinations/examinations/{self.examination.id}/approval-progress/", HTTP_HOST=self.DOMAIN).data
        self.assertEqual((progress["counts"]["submitted"], progress["ready_to_publish"]), (1, False))

    def test_another_school_cannot_see_this_schools_papers(self):
        school_b = self._build_school(schema_name="exam_test_school_b", domain="examtestb.localhost")
        self.addCleanup(lambda: (connection.set_schema_to_public(), school_b.delete(force_drop=True)))
        owner_b = User.objects.create_user(username="owner_b", email="owner_b@examtest.com", password="Pass1234!")
        with tenant_context(school_b):
            from roles.models import Role, UserRole

            role, _ = Role.objects.get_or_create(slug="owner", defaults={"name": "Owner", "is_system_role": True})
            UserRole.objects.create(user=owner_b, role=role)
        client = APIClient()
        self.assertEqual(client.post("/api/auth/login/", {"username": "owner_b", "password": "Pass1234!"},
                                     HTTP_HOST="examtestb.localhost").status_code, 200)
        r = client.get(f"/api/examinations/schedules/{self.paper.id}/submission/", HTTP_HOST="examtestb.localhost")
        self.assertEqual(r.status_code, 404)
        r = client.post(f"/api/examinations/schedules/{self.paper.id}/submission/submit/", {"expected_version": 1},
                        format="json", HTTP_HOST="examtestb.localhost")
        self.assertEqual(r.status_code, 404)


class ReviewFixTests(ApprovalFixture, TransactionTestCase):
    """Final review fixes: M1 (level-restricted controller uniqueness) and M2 (approval setting changes)."""

    SETTINGS = "/api/examinations/settings/"

    def _patch(self, user, body):
        return self._client_as(user).patch(self.SETTINGS, body, format="json", HTTP_HOST=self.DOMAIN)

    def _approval_on(self):
        with tenant_context(self.school):
            return ExaminationSettings.objects.get(singleton=True).require_marks_approval

    # --- M1 ---------------------------------------------------------------------------------------------------

    def test_duplicate_level_restricted_controller_is_rejected_but_other_levels_are_fine(self):
        from django.db import IntegrityError, transaction

        self._assign("controller", self.ctrl, level=self.level)
        with self.assertRaises(IntegrityError):
            with tenant_context(self.school), transaction.atomic():
                ExamResponsibility.objects.create(kind="controller", staff_member=self.ctrl, level=self.level,
                                                  academic_year=self.year, valid_from=datetime.date(2026, 1, 1))
        # A different level, and an ended duplicate, remain possible.
        self._assign("controller", self.ctrl, level=self.other_level_subject.level)
        with tenant_context(self.school):
            ExamResponsibility.objects.filter(kind="controller", staff_member=self.ctrl, level=self.level).update(is_active=False)
        self._assign("controller", self.ctrl, level=self.level)
        # Through the API the duplicate is a clear 400.
        r = self._client_as(self.owner_user).post("/api/examinations/responsibilities/", {
            "kind": "controller", "staff_member": str(self.ctrl.id), "level": str(self.level.id),
            "academic_year": str(self.year.id), "valid_from": "2026-01-01"}, format="json", HTTP_HOST=self.DOMAIN)
        self.assertEqual(r.status_code, 400)

    # --- M2 ---------------------------------------------------------------------------------------------------

    def test_enabling_writes_a_required_audit(self):
        with tenant_context(self.school):
            ExaminationSettings.objects.filter(singleton=True).update(require_marks_approval=False)
        r = self._patch(self.owner_user, {"require_marks_approval": True})
        self.assertEqual(r.status_code, 200, r.data)
        row = self._audits("marks_approval_setting_changed").get()
        self.assertEqual((row.changes["from"], row.changes["to"], row.actor_id), (False, True, self.owner_user.id))
        self.assertIsNotNone(row.created_at)

    def test_owner_disabling_with_a_reason_writes_a_required_audit(self):
        r = self._patch(self.owner_user, {"require_marks_approval": False, "reason": "  Board exams; approvals paused  "})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertFalse(self._approval_on())
        row = self._audits("marks_approval_setting_changed").get()
        self.assertEqual((row.changes["from"], row.changes["to"], row.changes["reason"]),
                         (True, False, "Board exams; approvals paused"))

    def test_disabling_needs_a_reason(self):
        for body in ({"require_marks_approval": False}, {"require_marks_approval": False, "reason": "   "}):
            r = self._patch(self.owner_user, body)
            self.assertEqual((r.status_code, r.data["code"]), (400, "reason_required"))
        self.assertTrue(self._approval_on())
        self.assertFalse(self._audits("marks_approval_setting_changed").exists())

    def test_only_the_owner_can_disable(self):
        # The instructor role holds manage_examinations: enough for settings, not for switching approval off.
        r = self._patch(self.instructor_user, {"require_marks_approval": False, "reason": "Too slow"})
        self.assertEqual((r.status_code, r.data["code"]), (403, "owner_required"))
        self.assertTrue(self._approval_on())
        # ...while ordinary settings still work for them, unchanged.
        self.assertEqual(self._patch(self.instructor_user, {"show_rank_to_families": True}).status_code, 200)

    def test_unchanged_value_writes_no_change_event(self):
        self.assertEqual(self._patch(self.owner_user, {"require_marks_approval": True}).status_code, 200)
        self.assertFalse(self._audits("marks_approval_setting_changed").exists())

    def test_audit_failure_rolls_the_setting_back(self):
        real = __import__("core.audit", fromlist=["log_action_required"]).log_action_required

        def failing(request, action, *a, **k):
            if action == "marks_approval_setting_changed":
                raise RuntimeError("audit down")
            return real(request, action, *a, **k)

        with mock.patch("core.audit.log_action_required", side_effect=failing):
            with self.assertRaises(RuntimeError):
                self._patch(self.owner_user, {"require_marks_approval": False, "reason": "Pausing"})
        self.assertTrue(self._approval_on())
        self.assertFalse(self._audits("marks_approval_setting_changed").exists())


class ConcurrencyTests(ApprovalFixture, TransactionTestCase):
    def _race(self, calls):
        outcomes, barrier = [], threading.Barrier(len(calls))

        def run(fn):
            try:
                barrier.wait(timeout=10)
                outcomes.append(fn())
            except Exception as exc:  # noqa: BLE001 - recorded for the assertion
                outcomes.append(f"crash: {exc!r}")
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(fn,)) for fn in calls]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        return outcomes

    def test_two_controllers_approving_at_once(self):
        self._act(self.instructor_user, "submit")
        self._act(self.hod_user, "hod-approve")
        c1, c2 = self._client_as(self.ctrl_user), self._client_as(self.ctrl2_user)
        url = f"/api/examinations/schedules/{self.paper.id}/submission/controller-approve/"
        outcomes = self._race([
            lambda c=c: c.post(url, {"expected_version": 1}, format="json", HTTP_HOST=self.DOMAIN).status_code
            for c in (c1, c2)
        ])
        self.assertEqual(sorted(outcomes), [200, 409], outcomes)
        with tenant_context(self.school):
            self.assertEqual(MarksSubmissionEvent.objects.filter(action="controller_approve").count(), 1)

    def test_double_submit(self):
        c = self._client_as(self.instructor_user)
        url = f"/api/examinations/schedules/{self.paper.id}/submission/submit/"
        outcomes = self._race([lambda: c.post(url, {"expected_version": 1}, format="json", HTTP_HOST=self.DOMAIN).status_code] * 2)
        self.assertEqual(sorted(outcomes), [200, 409], outcomes)
        with tenant_context(self.school):
            self.assertEqual(MarksSubmissionEvent.objects.filter(action="submit").count(), 1)

    def test_reopen_and_publish_at_once_never_both_succeed(self):
        self._approve_all()
        owner, ctrl = self._client_as(self.owner_user), self._client_as(self.ctrl2_user)
        outcomes = self._race([
            lambda: ("publish", owner.post(f"/api/examinations/examinations/{self.examination.id}/publish/", {},
                                           format="json", HTTP_HOST=self.DOMAIN).status_code),
            lambda: ("reopen", ctrl.post(f"/api/examinations/schedules/{self.paper.id}/submission/reopen/",
                                         {"expected_version": 1, "comment": "Fix"}, format="json", HTTP_HOST=self.DOMAIN).status_code),
        ])
        results = dict(o for o in outcomes if isinstance(o, tuple))
        self.assertEqual(len(results), 2, outcomes)
        self.assertEqual(sum(1 for code in results.values() if code == 200), 1, outcomes)
        with tenant_context(self.school):
            published = Examination.objects.get(pk=self.examination.pk).is_published
            self.assertEqual(published, results["publish"] == 200)
            if published:
                self.assertEqual(MarksSubmission.objects.get(schedule=self.paper).state, S.CONTROLLER_APPROVED)
