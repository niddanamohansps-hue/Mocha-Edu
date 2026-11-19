"""Phase 1: one result engine, completeness before publishing, protected marks, Decimal rounding."""
import threading
from decimal import Decimal

from django.db import connection
from django.db.models import ProtectedError
from django.test import TransactionTestCase
from django_tenants.utils import tenant_context
from rest_framework.exceptions import ValidationError

from .models import (
    ExamComponentMark, ExamMark, ExamMarkChange, ExamResult, ExamSchedule, ExamScheduleComponent, Examination,
    RecheckRequest,
)
from .tests import ExamFixtureMixin

D = Decimal


class ResultsFixture(ExamFixtureMixin):
    def setUp(self):
        super().setUp()
        import datetime

        self.maths = self._create_schedule(subject=self.subject, date=datetime.date(2026, 6, 2))
        self.science = self._create_schedule(subject=self.second_subject, date=datetime.date(2026, 6, 3))

    def _mark(self, schedule, student, **kw):
        with tenant_context(self.school):
            return ExamMark.objects.create(exam_schedule=schedule, student=student, **kw)

    def _publish(self, **kw):
        from .services import publish_examination

        with tenant_context(self.school):
            return publish_examination(Examination.objects.get(id=self.examination.id), **kw)

    def _result(self, student):
        with tenant_context(self.school):
            return ExamResult.objects.get(examination=self.examination, student=student)

    def _complete_marks(self):
        for s in (self.student, self.student2):
            self._mark(self.maths, s, marks_obtained=D("70"))
            self._mark(self.science, s, marks_obtained=D("60"))


class CompletenessTests(ResultsFixture, TransactionTestCase):
    def test_1_missing_mark_blocks_publication(self):
        self._mark(self.maths, self.student, marks_obtained=D("80"))
        self._mark(self.science, self.student, marks_obtained=D("60"))
        self._mark(self.maths, self.student2, marks_obtained=D("50"))  # no Science row for student2
        from .services import IncompleteMarks

        with self.assertRaises(IncompleteMarks) as ctx:
            self._publish()
        self.assertEqual(ctx.exception.report["missing"], 1)
        gap = ctx.exception.report["gaps"][0]
        self.assertEqual((gap["student"], gap["subject"], gap["reason"]), (str(self.student2.id), "Science", "no mark entered"))
        with tenant_context(self.school):
            self.assertFalse(Examination.objects.get(id=self.examination.id).is_published)
            self.assertFalse(ExamResult.objects.exists())

    def test_present_without_marks_is_missing(self):
        self._complete_marks()
        with tenant_context(self.school):
            ExamMark.objects.filter(exam_schedule=self.maths, student=self.student2).update(marks_obtained=None)
        from .services import IncompleteMarks

        with self.assertRaises(IncompleteMarks) as ctx:
            self._publish()
        self.assertEqual(ctx.exception.report["gaps"][0]["reason"], "marks not filled in")

    def test_2_explicit_statuses_complete_the_paper(self):
        self._mark(self.maths, self.student, marks_obtained=D("80"))
        self._mark(self.science, self.student, attendance="exempt")
        self._mark(self.maths, self.student2, is_absent=True, attendance="absent")
        self._mark(self.science, self.student2, is_absent=True, attendance="medical")
        self._publish()
        mine = self._result(self.student)
        self.assertEqual([s["subject_name"] for s in mine.subject_breakdown], ["Math"])  # exempt does not count
        self.assertEqual((mine.total_max_marks, mine.percentage, mine.is_pass), (D("100"), D("80.00"), True))
        other = self._result(self.student2)
        self.assertEqual(other.total_marks_obtained, D("0"))
        self.assertFalse(other.is_pass)  # absent and medical are not passes
        self.assertEqual(len(other.subject_breakdown), 2)

    def test_3_zero_is_a_mark_not_a_gap(self):
        self._complete_marks()
        with tenant_context(self.school):
            ExamMark.objects.filter(exam_schedule=self.maths, student=self.student2).update(marks_obtained=D("0"))
        self._publish()
        item = next(s for s in self._result(self.student2).subject_breakdown if s["subject_name"] == "Math")
        self.assertEqual((item["marks_obtained"], item["percentage"], item["is_pass"]), (0.0, 0.0, False))

    def test_exception_with_reason_publishes_and_needs_the_reason(self):
        self._mark(self.maths, self.student, marks_obtained=D("80"))
        self._mark(self.science, self.student, marks_obtained=D("60"))
        self._mark(self.maths, self.student2, marks_obtained=D("50"))
        published = self._publish(incomplete_reason="Science paper of student 2 lost; board informed")
        self.assertEqual(published.completeness_report["missing"], 1)
        self.assertEqual(len(self._result(self.student2).subject_breakdown), 1)

    def test_exception_is_audited_through_the_api(self):
        from core.models import AuditLog

        self._mark(self.maths, self.student, marks_obtained=D("80"))
        self._mark(self.science, self.student, marks_obtained=D("60"))
        self._mark(self.maths, self.student2, marks_obtained=D("50"))
        client = self._client_as(self.owner_user)
        url = f"/api/examinations/examinations/{self.examination.id}/publish/"
        refused = client.post(url, {}, format="json", HTTP_HOST=self.DOMAIN)
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(refused.data["code"], "incomplete_marks")
        check = client.get(f"/api/examinations/examinations/{self.examination.id}/marks-completeness/", HTTP_HOST=self.DOMAIN)
        self.assertEqual((check.status_code, check.data["missing"]), (200, 1))
        ok = client.post(url, {"incomplete_reason": "Paper lost in transit"}, format="json", HTTP_HOST=self.DOMAIN)
        self.assertEqual(ok.status_code, 200, ok.data)
        with tenant_context(self.school):
            entry = AuditLog.objects.get(action="results_published_with_missing_marks")
            self.assertEqual(entry.changes["reason"], "Paper lost in transit")
            self.assertEqual(entry.changes["missing"], 1)

    def test_supplementary_requires_only_candidates(self):
        from .results import required_student_ids
        from .models import SupplementaryCandidate

        with tenant_context(self.school):
            exam = Examination.objects.get(id=self.examination.id)
            supp = Examination.objects.create(
                academic_year="2026", name="Re-sit", exam_type=exam.exam_type, start_date=exam.start_date,
                end_date=exam.end_date, supplementary_of=exam,
            )
            SupplementaryCandidate.objects.create(examination=supp, student=self.student2, subject=self.subject, reason="failed")
            schedule = ExamSchedule.objects.get(id=self.maths.id)
            self.assertEqual(required_student_ids(supp, schedule), {str(self.student2.id)})


class EngineTests(ResultsFixture, TransactionTestCase):
    def test_4_bulk_and_single_are_identical(self):
        from .services import calculate_examination_results_bulk, calculate_student_examination_result

        self._mark(self.maths, self.student, marks_obtained=D("73.5"), grace_marks=D("2"))
        self._mark(self.science, self.student, is_absent=True, attendance="medical")
        self._mark(self.maths, self.student2, marks_obtained=D("39.99"))
        self._mark(self.science, self.student2, attendance="exempt")
        with tenant_context(self.school):
            exam = Examination.objects.get(id=self.examination.id)
            bulk = calculate_examination_results_bulk(exam, [self.student, self.student2])
            for s in (self.student, self.student2):
                self.assertEqual(bulk[s.id], calculate_student_examination_result(exam, s))

    def test_5_component_paper(self):
        with tenant_context(self.school):
            theory = ExamScheduleComponent.objects.create(exam_schedule=self.maths, name="Theory", code="T",
                                                          max_marks=D("80"), pass_marks=D("27"), requires_separate_pass=True)
            practical = ExamScheduleComponent.objects.create(exam_schedule=self.maths, name="Practical", code="P",
                                                             max_marks=D("20"), pass_marks=D("7"))
        m1 = self._mark(self.maths, self.student, marks_obtained=D("65"))
        m2 = self._mark(self.maths, self.student2, marks_obtained=D("45"))
        with tenant_context(self.school):
            for m, t, p in ((m1, "50", "15"), (m2, "26", "19")):
                ExamComponentMark.objects.create(mark=m, component=theory, marks_obtained=D(t))
                ExamComponentMark.objects.create(mark=m, component=practical, marks_obtained=D(p))
        for s in (self.student, self.student2):
            self._mark(self.science, s, marks_obtained=D("50"))
        self._publish()
        a = next(x for x in self._result(self.student).subject_breakdown if x["subject_name"] == "Math")
        b = next(x for x in self._result(self.student2).subject_breakdown if x["subject_name"] == "Math")
        self.assertEqual((a["marks_obtained"], a["max_marks"], a["is_pass"]), (65.0, 100.0, True))
        # 26 + 19 = 45 is above the paper's pass mark, but theory (26 < 27) must be passed on its own.
        self.assertEqual((b["marks_obtained"], b["is_pass"]), (45.0, False))

    def test_component_paper_missing_a_part_blocks_publication(self):
        with tenant_context(self.school):
            theory = ExamScheduleComponent.objects.create(exam_schedule=self.maths, name="Theory", code="T",
                                                          max_marks=D("80"), pass_marks=D("27"))
            ExamScheduleComponent.objects.create(exam_schedule=self.maths, name="Practical", code="P",
                                                 max_marks=D("20"), pass_marks=D("7"))
        self._complete_marks()
        with tenant_context(self.school):
            m = ExamMark.objects.get(exam_schedule=self.maths, student=self.student)
            ExamComponentMark.objects.create(mark=m, component=theory, marks_obtained=D("50"))  # practical not entered
        from .services import IncompleteMarks

        with self.assertRaises(IncompleteMarks):
            self._publish()

    def test_7_decimal_rounding_at_boundaries(self):
        from .results import Grading, percent

        # Exactly half way onto a grade edge: 179.99 / 200 = 89.995 -> 90.00 (A+), 79.99 / 200 = 39.995 -> 40.00.
        self.assertEqual(percent(D("179.99"), D("200")), D("90.00"))
        self.assertEqual(percent(D("79.99"), D("200")), D("40.00"))
        # Half way where float rounding went the other way: 70.02 / 80 = 87.525 exactly.
        self.assertEqual(percent(D("70.02"), D("80")), D("87.53"))
        self.assertEqual(round(float(D("70.02") / D("80")) * 100, 2), 87.52)  # the old result, for the record
        self.assertEqual(percent(D("1"), D("3")), D("33.33"))
        self.assertEqual(percent(D("2"), D("3")), D("66.67"))
        self.assertEqual(percent(D("0"), D("100")), D("0.00"))
        with tenant_context(self.school):
            g = Grading("2026")
            self.assertEqual(g.grade(D("90.00"))[0], "A+")
            self.assertEqual(g.grade(D("89.99"))[0], "B")
            self.assertEqual(g.grade(D("40"))[0], "B")
            self.assertEqual(g.grade(D("39.99"))[0], "F")
            self.assertEqual(g.grade(D("100"))[0], "A+")

    def test_rounding_reaches_the_published_grade(self):
        import datetime

        with tenant_context(self.school):
            ExamSchedule.objects.filter(id__in=[self.maths.id, self.science.id]).delete()
        paper = self._create_schedule(subject=self.subject, date=datetime.date(2026, 6, 5), max_marks=D("200"), pass_marks=D("80"))
        self._mark(paper, self.student, marks_obtained=D("179.99"))
        self._mark(paper, self.student2, marks_obtained=D("100"))
        self._publish()
        r = self._result(self.student)
        self.assertEqual((r.percentage, r.overall_grade), (D("90.00"), "A+"))


class CorrectionTests(ResultsFixture, TransactionTestCase):
    def _published_with(self, maths=D("70")):
        self._complete_marks()
        with tenant_context(self.school):
            ExamMark.objects.filter(exam_schedule=self.maths, student=self.student).update(marks_obtained=maths)
        self._publish()

    def test_6_grace_refresh_matches_a_fresh_calculation(self):
        from .marks import apply_grace
        from .services import calculate_student_examination_result

        self._published_with(D("38"))
        with tenant_context(self.school):
            mark = ExamMark.objects.get(exam_schedule=self.maths, student=self.student)
            apply_grace(mark, D("2"), "Moderation board", self.owner_user.id)
            stored = ExamResult.objects.get(examination=self.examination, student=self.student)
            fresh = calculate_student_examination_result(Examination.objects.get(id=self.examination.id), self.student)
            self.assertEqual(stored.subject_breakdown, fresh["subject_breakdown"])
            self.assertEqual(stored.percentage, fresh["percentage"])
            maths = next(x for x in stored.subject_breakdown if x["subject_name"] == "Math")
            self.assertEqual((maths["marks_obtained"], maths["is_pass"]), (40.0, True))

    def test_6_recheck_refresh_matches_a_fresh_calculation(self):
        from .marks import decide_recheck, request_recheck
        from .services import calculate_student_examination_result

        self._published_with(D("70"))
        with tenant_context(self.school):
            mark = ExamMark.objects.get(exam_schedule=self.maths, student=self.student)
            rc = request_recheck(mark, "Question 4 not counted", self.student_user.id)
            decide_recheck(rc, accept=True, revised_marks=D("76"), comment="Q4 added", user_id=self.owner_user.id)
            stored = ExamResult.objects.get(examination=self.examination, student=self.student)
            fresh = calculate_student_examination_result(Examination.objects.get(id=self.examination.id), self.student)
            self.assertEqual(stored.subject_breakdown, fresh["subject_breakdown"])
            self.assertEqual(stored.total_marks_obtained, D("136"))

    def test_recheck_of_a_paper_in_parts_is_refused(self):
        from .marks import request_recheck

        with tenant_context(self.school):
            comp = ExamScheduleComponent.objects.create(exam_schedule=self.maths, name="Theory", code="T",
                                                        max_marks=D("100"), pass_marks=D("40"))
        self._complete_marks()
        with tenant_context(self.school):
            for m in ExamMark.objects.filter(exam_schedule=self.maths):
                ExamComponentMark.objects.create(mark=m, component=comp, marks_obtained=D("70"))
        self._publish()
        with tenant_context(self.school):
            mark = ExamMark.objects.get(exam_schedule=self.maths, student=self.student)
            with self.assertRaises(ValidationError):
                request_recheck(mark, "please recheck", self.student_user.id)

    def test_8_published_results_unchanged_unless_corrected(self):
        self._published_with(D("70"))
        before = {s.id: self._result(s) for s in (self.student, self.student2)}
        # Grade boundaries edited after publishing do not touch stored results.
        with tenant_context(self.school):
            from .models import GradeBoundary

            GradeBoundary.objects.filter(grade_label="B").update(grade_label="B-renamed")
        for sid, old in before.items():
            now = ExamResult.objects.none()
            with tenant_context(self.school):
                now = ExamResult.objects.get(id=old.id)
            self.assertEqual((now.percentage, now.overall_grade, now.subject_breakdown),
                             (old.percentage, old.overall_grade, old.subject_breakdown))


class ProtectionTests(ResultsFixture, TransactionTestCase):
    def test_9_marks_and_history_cannot_be_deleted_by_cascade(self):
        from .marks import record_marks

        with tenant_context(self.school):
            record_marks(ExamSchedule.objects.get(id=self.maths.id),
                         [{"student": self.student.id, "marks_obtained": D("50"), "is_absent": False, "attendance": "present"}],
                         entered_by=None, user_id=self.owner_user.id)
            self.assertEqual(ExamMarkChange.objects.count(), 1)
            with self.assertRaises(ProtectedError):
                ExamSchedule.objects.get(id=self.maths.id).delete()
            with self.assertRaises(ProtectedError):
                Examination.objects.get(id=self.examination.id).delete()
            with self.assertRaises(ProtectedError):
                ExamMark.objects.get(exam_schedule=self.maths).delete()
            self.assertEqual((ExamMark.objects.count(), ExamMarkChange.objects.count()), (1, 1))

    def test_delete_endpoints_refuse_clearly(self):
        self._mark(self.maths, self.student, marks_obtained=D("50"))
        client = self._client_as(self.owner_user)
        r = client.delete(f"/api/examinations/schedules/{self.maths.id}/", HTTP_HOST=self.DOMAIN)
        self.assertEqual(r.status_code, 409)
        self.assertIn("cannot be deleted", r.data["error"])
        r2 = client.delete(f"/api/examinations/examinations/{self.examination.id}/", HTTP_HOST=self.DOMAIN)
        self.assertEqual(r2.status_code, 400)
        with tenant_context(self.school):
            self.assertTrue(ExamMark.objects.exists())

    def test_paper_without_marks_can_still_be_deleted(self):
        client = self._client_as(self.owner_user)
        r = client.delete(f"/api/examinations/schedules/{self.science.id}/", HTTP_HOST=self.DOMAIN)
        self.assertEqual(r.status_code, 204)

    def test_recheck_rows_protect_their_mark(self):
        self._complete_marks()
        self._publish()
        from .marks import request_recheck

        with tenant_context(self.school):
            mark = ExamMark.objects.get(exam_schedule=self.maths, student=self.student)
            request_recheck(mark, "please", self.student_user.id)
            with self.assertRaises(ProtectedError):
                mark.delete()
            self.assertEqual(RecheckRequest.objects.count(), 1)


class ConcurrencyTests(ResultsFixture, TransactionTestCase):
    def test_10_two_simultaneous_publishes(self):
        from .services import publish_examination

        self._complete_marks()
        outcomes, barrier = [], threading.Barrier(2)

        def publish():
            try:
                with tenant_context(self.school):
                    barrier.wait(timeout=10)
                    publish_examination(Examination.objects.get(id=self.examination.id))
                outcomes.append("ok")
            except ValidationError as exc:
                outcomes.append(str(exc.detail))
            except Exception as exc:  # noqa: BLE001 - recorded so the assertion shows it
                outcomes.append(f"crash: {exc!r}")
            finally:
                connection.close()

        threads = [threading.Thread(target=publish) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(outcomes.count("ok"), 1, outcomes)
        self.assertTrue(any("already published" in o or "just published" in o for o in outcomes), outcomes)
        with tenant_context(self.school):
            self.assertEqual(ExamResult.objects.filter(examination=self.examination).count(), 2)

    def test_no_raw_database_error_reaches_the_user(self):
        from .services import publish_examination

        self._complete_marks()
        with tenant_context(self.school):
            # A result row already there (as if another publish committed it) makes the insert collide.
            ExamResult.objects.create(examination=self.examination, student=self.student, academic_year="2026",
                                      total_marks_obtained=1, total_max_marks=1, percentage=1, is_pass=True)
            with self.assertRaises(ValidationError) as ctx:
                publish_examination(Examination.objects.get(id=self.examination.id))
            # Not a concurrent publish (nothing is marked published): an inconsistency, reported as such.
            self.assertIn("Results already exist for this examination", str(ctx.exception.detail))
            self.assertNotIn("duplicate key", str(ctx.exception.detail))
            self.assertFalse(Examination.objects.get(id=self.examination.id).is_published)



# --- Phase 1 hardening --------------------------------------------------------------------------------------

class ReasonValidationTests(ResultsFixture, TransactionTestCase):
    URL = "/api/examinations/examinations/{}/publish/"

    def _incomplete(self):
        self._mark(self.maths, self.student, marks_obtained=D("80"))
        self._mark(self.science, self.student, marks_obtained=D("60"))
        self._mark(self.maths, self.student2, marks_obtained=D("50"))  # Science missing for student2

    def _post(self, client, body):
        return client.post(self.URL.format(self.examination.id), body, format="json", HTTP_HOST=self.DOMAIN)

    def test_blank_and_whitespace_reasons_are_refused_and_publish_nothing(self):
        from core.models import AuditLog

        self._incomplete()
        client = self._client_as(self.owner_user)
        for body in ({}, {"incomplete_reason": ""}, {"incomplete_reason": "    "}, {"incomplete_reason": "\t\n  \r\n"}):
            resp = self._post(client, body)
            self.assertEqual(resp.status_code, 400, body)
            self.assertEqual(resp.data["code"], "incomplete_marks", body)
        with tenant_context(self.school):
            self.assertFalse(Examination.objects.get(id=self.examination.id).is_published)
            self.assertFalse(ExamResult.objects.exists())
            self.assertFalse(AuditLog.objects.filter(action__startswith="results_published").exists())

    def test_valid_reason_is_trimmed_and_recorded_once(self):
        from core.models import AuditLog

        self._incomplete()
        resp = self._post(self._client_as(self.owner_user), {"incomplete_reason": "  Script lost in transit \n"})
        self.assertEqual(resp.status_code, 200, resp.data)
        with tenant_context(self.school):
            rows = AuditLog.objects.filter(action="results_published_with_missing_marks")
            self.assertEqual(rows.count(), 1)
            self.assertEqual(rows.get().changes["reason"], "Script lost in transit")
            self.assertEqual(AuditLog.objects.filter(action="results_published").count(), 1)

    def test_a_valid_reason_does_not_skip_the_two_person_rule(self):
        from .models import ExaminationSettings

        self._incomplete()
        with tenant_context(self.school):
            settings = ExaminationSettings.load()
            settings.require_separate_publisher = True
            settings.save()
        resp = self._post(self._client_as(self.owner_user), {"incomplete_reason": "Script lost"})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Ask for publication first", resp.data["error"])
        with tenant_context(self.school):
            self.assertFalse(ExamResult.objects.exists())

    def test_a_valid_reason_does_not_skip_the_permission(self):
        self._incomplete()
        resp = self._post(self._client_as(self.instructor_user), {"incomplete_reason": "Script lost"})
        self.assertEqual(resp.status_code, 403)
        with tenant_context(self.school):
            self.assertFalse(ExamResult.objects.exists())


class AuditRollbackTests(ResultsFixture, TransactionTestCase):
    def test_audit_write_failure_rolls_the_publish_back(self):
        from unittest import mock

        from core.models import AuditLog
        from notifications.models import EmailOutboxEvent

        self._mark(self.maths, self.student, marks_obtained=D("80"))
        self._mark(self.science, self.student, marks_obtained=D("60"))
        self._mark(self.maths, self.student2, marks_obtained=D("50"))
        client = self._client_as(self.owner_user)
        url = f"/api/examinations/examinations/{self.examination.id}/publish/"
        with mock.patch("core.audit.log_action_required", side_effect=RuntimeError("audit table unavailable: secret detail")):
            resp = client.post(url, {"incomplete_reason": "Script lost"}, format="json", HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("could not be published", str(resp.data))
        self.assertNotIn("secret detail", str(resp.data))
        with tenant_context(self.school):
            exam = Examination.objects.get(id=self.examination.id)
            self.assertFalse(exam.is_published)
            self.assertIsNone(exam.published_at)
            self.assertFalse(ExamResult.objects.exists())
            self.assertFalse(AuditLog.objects.filter(action__startswith="results_published").exists())
            self.assertFalse(EmailOutboxEvent.objects.exists())
        # The same request works once the audit log can be written.
        ok = client.post(url, {"incomplete_reason": "Script lost"}, format="json", HTTP_HOST=self.DOMAIN)
        self.assertEqual(ok.status_code, 200, ok.data)

    def test_complete_publish_does_not_need_the_strict_audit(self):
        from unittest import mock

        self._complete_marks()
        with mock.patch("core.audit.log_action_required", side_effect=AssertionError("must not be called")):
            resp = self._client_as(self.owner_user).post(
                f"/api/examinations/examinations/{self.examination.id}/publish/", {}, format="json", HTTP_HOST=self.DOMAIN)
        self.assertEqual(resp.status_code, 200, resp.data)


class IntegrityClassificationTests(ResultsFixture, TransactionTestCase):
    def test_unexpected_integrity_error_is_not_called_a_concurrent_publish(self):
        from unittest import mock

        from django.db import IntegrityError

        from .services import publish_examination

        self._complete_marks()
        with tenant_context(self.school):
            with mock.patch.object(ExamResult.objects, "bulk_create", side_effect=IntegrityError("violates check constraint x")):
                with self.assertLogs("examinations.services", level="ERROR"):
                    with self.assertRaises(ValidationError) as ctx:
                        publish_examination(Examination.objects.get(id=self.examination.id))
            text = str(ctx.exception.detail)
            self.assertIn("could not be published", text)
            self.assertNotIn("someone else", text)
            self.assertNotIn("check constraint", text)
            self.assertFalse(Examination.objects.get(id=self.examination.id).is_published)


class MedicalWithPartsTests(ResultsFixture, TransactionTestCase):
    def test_part_marks_of_a_medical_student_do_not_count(self):
        from .results import completeness, mark_status
        from .services import build_student_report_card

        with tenant_context(self.school):
            theory = ExamScheduleComponent.objects.create(exam_schedule=self.maths, name="Theory", code="T",
                                                          max_marks=D("80"), pass_marks=D("27"))
            practical = ExamScheduleComponent.objects.create(exam_schedule=self.maths, name="Practical", code="P",
                                                             max_marks=D("20"), pass_marks=D("7"))
        sick = self._mark(self.maths, self.student, is_absent=True, attendance="medical")
        well = self._mark(self.maths, self.student2, marks_obtained=D("60"))
        with tenant_context(self.school):
            # Part marks left on the medical student's row (entered before the status was set).
            ExamComponentMark.objects.create(mark=sick, component=theory, marks_obtained=D("70"))
            ExamComponentMark.objects.create(mark=sick, component=practical, marks_obtained=D("18"))
            ExamComponentMark.objects.create(mark=well, component=theory, marks_obtained=D("45"))
            ExamComponentMark.objects.create(mark=well, component=practical, marks_obtained=D("15"))
        for s in (self.student, self.student2):
            self._mark(self.science, s, marks_obtained=D("50"))

        with tenant_context(self.school):
            exam = Examination.objects.get(id=self.examination.id)
            sick_row = ExamMark.objects.get(id=sick.id)
            self.assertEqual(mark_status(sick_row, ExamSchedule.objects.get(id=self.maths.id)), "medical")
            self.assertTrue(completeness(exam)["complete"])  # medical is an explicit status, not a gap
        self._publish()  # no reason needed

        result = self._result(self.student)
        maths = next(x for x in result.subject_breakdown if x["subject_name"] == "Math")
        self.assertEqual((maths["marks_obtained"], maths["percentage"], maths["is_pass"]), (None, None, False))
        self.assertEqual(maths["attendance"], "medical")
        self.assertEqual(result.total_marks_obtained, D("50"))  # Science only; Maths counts as not sat
        self.assertEqual(result.total_max_marks, D("200"))
        self.assertFalse(result.is_pass)
        with tenant_context(self.school):
            card = build_student_report_card(self.student, "2026")
        self.assertEqual(card["summary"]["percentage"], float(result.percentage))
        self.assertEqual(card["summary"]["is_pass"], result.is_pass)


class ReportRoundingTests(ResultsFixture, TransactionTestCase):
    def test_report_card_and_transcript_round_like_results(self):
        import datetime

        from .services import build_student_report_card, build_student_transcript

        with tenant_context(self.school):
            ExamSchedule.objects.filter(id__in=[self.maths.id, self.science.id]).delete()
        paper = self._create_schedule(subject=self.subject, date=datetime.date(2026, 6, 5), max_marks=D("80"), pass_marks=D("27"))
        self._mark(paper, self.student, marks_obtained=D("70.02"))   # 87.525 % exactly
        self._mark(paper, self.student2, marks_obtained=D("40"))
        self._publish()
        stored = self._result(self.student)
        self.assertEqual(stored.percentage, D("87.53"))
        with tenant_context(self.school):
            card = build_student_report_card(self.student, "2026")
            transcript = build_student_transcript(self.student)
        self.assertEqual(card["examinations"][0]["percentage"], 87.53)
        self.assertEqual(card["summary"]["percentage"], 87.53)
        self.assertEqual(card["summary"]["overall_grade"], "B")
        self.assertEqual(transcript["cumulative_summary"]["cumulative_percentage"], 87.53)

    def test_gpa_average_rounds_half_up(self):
        from .results import dec, round_pct

        # (3.25 + 3.26) / 2 = 3.255: half up gives 3.26.
        self.assertEqual(float(round_pct((dec(3.25) + dec(3.26)) / 2)), 3.26)
        self.assertEqual(round_pct(D("2.345")), D("2.35"))
