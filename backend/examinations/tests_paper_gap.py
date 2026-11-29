"""Group 2, Feature A1: the minimum gap between papers of the same section on the same day (off by default)."""
import datetime
import threading
import time
from unittest import mock

from django_tenants.utils import tenant_context
from rest_framework.test import force_authenticate

from core.models import AuditLog

from .models import ExamSchedule, Examination, ExaminationSettings, SupplementaryCandidate
from .tests_allocation import DAY2
from .tests_scheduling import SchedulingBase, _broken_audit
from .tests_sitting_consistency import HOLD, _held, _run_named
from .views import ExaminationSettingsView


def t(text):
    return datetime.time(*map(int, text.split(":")))


class GapBase(SchedulingBase):
    """Class C has nothing on DAY2; each test puts its papers there."""

    def _settings(self, enabled=True, minutes=30):
        with tenant_context(self.school):
            ExaminationSettings.objects.update_or_create(
                singleton=True, defaults={"min_paper_gap_enabled": enabled, "min_paper_gap_minutes": minutes})

    def _at(self, subject, start, end, section=None, exam=None):
        """Create through the API (the full create path, locks included). Returns the response."""
        return self._create(self._body(subject, section or self.section_c, DAY2, t(start), t(end), exam=exam))

    def _direct(self, subject, start, end, section=None, exam=None):
        """A paper put in place without the API, as if scheduled before the rule was turned on."""
        with tenant_context(self.school):
            return self._paper(subject, section or self.section_c, DAY2, t(start), t(end), exam=exam)

    def _patch_settings(self, data, user=None):
        with tenant_context(self.school):
            request = self.factory.patch("/x/", data, format="json")
            request.tenant = self.school
            force_authenticate(request, user=user or self.owner)
            return ExaminationSettingsView.as_view()(request)

    def _get_view(self):
        request = self.factory.get("/x/")
        request.tenant = self.school
        force_authenticate(request, user=self.owner)
        return ExaminationSettingsView.as_view()(request)

    def _gap_error(self, response):
        self.assertEqual(response.status_code, 400, response.data)
        return str(response.data["section"][0])

    def _settings_row(self):
        with tenant_context(self.school):
            return ExaminationSettings.load()

    def _gap_audits(self):
        with tenant_context(self.school):
            return list(AuditLog.objects.filter(action="exam_paper_gap_setting_changed").order_by("created_at"))


class GapRuleTests(GapBase):
    def setUp(self):
        super().setUp()
        self._settings(enabled=True, minutes=30)

    def test_example_a_exactly_the_gap_is_allowed(self):
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        self.assertEqual(self._at(self.english, "10:30", "12:00").status_code, 201)

    def test_example_b_a_shorter_gap_is_refused(self):
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        message = self._gap_error(self._at(self.english, "10:15", "12:00"))
        self.assertEqual(message, "This section has another paper (Math, 09:00-10:00) on this day. "
                                  "Papers of the same section must be at least 30 minutes apart.")
        with tenant_context(self.school):
            self.assertEqual(ExamSchedule.objects.filter(section=self.section_c).count(), 1)

    def test_one_minute_short_of_the_gap_is_refused(self):
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        self._gap_error(self._at(self.english, "10:29", "12:00"))

    def test_the_gap_is_checked_in_both_directions(self):
        # The later paper exists first; the new one is earlier and ends too close to it.
        self.assertEqual(self._at(self.math, "11:00", "12:00").status_code, 201)
        self.assertIn("(Math, 11:00-12:00)", self._gap_error(self._at(self.english, "09:00", "10:45")))
        self.assertEqual(self._at(self.english, "09:00", "10:30").status_code, 201)  # exactly 30 before

    def test_example_c_other_sections_are_not_checked(self):
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        self.assertEqual(self._at(self.english, "10:15", "12:00", section=self.section_a).status_code, 201)

    def test_other_days_are_not_checked(self):
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        r = self._create(self._body(self.english, self.section_c, datetime.date(2026, 6, 2), t("10:05"), t("11:00")))
        self.assertEqual(r.status_code, 201, r.data)

    def test_a_school_chosen_gap_is_used(self):
        self._settings(enabled=True, minutes=60)
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        self.assertIn("at least 60 minutes", self._gap_error(self._at(self.english, "10:45", "12:00")))
        self.assertEqual(self._at(self.english, "11:00", "12:00").status_code, 201)

    def test_papers_of_another_examination_count(self):
        self.assertEqual(self._at(self.math, "09:00", "10:00", exam=self.other_exam).status_code, 201)
        self._gap_error(self._at(self.english, "10:15", "12:00"))

    def test_supplementary_papers_count(self):
        with tenant_context(self.school):
            supp = Examination.objects.create(
                academic_year="2026", name="Re-sit", exam_type=self.exam_type, start_date=self.exam.start_date,
                end_date=self.exam.end_date, supplementary_of=self.exam,
            )
            SupplementaryCandidate.objects.create(examination=supp, student=self.students_c[0], subject=self.english,
                                                  reason="failed")
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        self._gap_error(self._at(self.english, "10:15", "12:00", exam=supp))
        # And the other way round: a regular paper too close to a supplementary one.
        self.assertEqual(self._at(self.english, "13:00", "14:00", exam=supp).status_code, 201)
        self._gap_error(self._at(self.english, "14:10", "15:00", exam=self.other_exam))

    def test_an_overlap_still_gets_the_overlap_message(self):
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        self.assertEqual(self._gap_error(self._at(self.english, "09:30", "11:00")),
                         "This section already has an overlapping exam scheduled at this time.")

    def test_an_unrelated_edit_to_a_paper_already_too_close_is_allowed(self):
        self._direct(self.math, "09:00", "10:00")
        later = self._direct(self.english, "10:15", "12:00")  # scheduled before the rule was on
        r = self._patch(later, {"max_marks": "90", "pass_marks": "30"})
        self.assertEqual(r.status_code, 200, r.data)
        r = self._patch(later, {"room": str(self.room_big.id)})
        self.assertEqual(r.status_code, 200, r.data)

    def test_changing_date_start_end_or_section_is_checked(self):
        earlier = self._direct(self.math, "09:00", "10:00")
        later = self._direct(self.english, "10:15", "12:00")
        self._gap_error(self._patch(later, {"end_time": "11:30"}))
        self._gap_error(self._patch(later, {"start_time": "10:20"}))
        self._gap_error(self._patch(earlier, {"end_time": "09:50"}))  # still only 25 minutes before the later one
        with tenant_context(self.school):
            self._paper(self.math, self.section_a, DAY2, t("13:00"), t("14:00"), exam=self.other_exam)
        self._gap_error(self._patch(later, {"section": str(self.section_a.id), "start_time": "14:10",
                                            "end_time": "15:00"}))
        # A change that makes room is accepted.
        self.assertEqual(self._patch(later, {"start_time": "10:30"}).status_code, 200)

    def test_moving_the_earlier_papers_end_later_protects_the_next_paper(self):
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        self.assertEqual(self._at(self.english, "10:30", "12:00").status_code, 201)
        with tenant_context(self.school):
            earlier = ExamSchedule.objects.get(section=self.section_c, subject=self.math)
        self.assertIn("(English, 10:30-12:00)", self._gap_error(self._patch(earlier, {"end_time": "10:10"})))
        with tenant_context(self.school):
            self.assertEqual(ExamSchedule.objects.get(pk=earlier.pk).end_time, t("10:00"))


class GapOffTests(GapBase):
    def test_example_d_off_by_default_back_to_back_papers_are_allowed(self):
        self.assertTrue(self._settings_row()._state.adding)  # no settings row: the defaults
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        self.assertEqual(self._at(self.english, "10:00", "11:00").status_code, 201)

    def test_turned_off_the_kept_minutes_do_nothing(self):
        self._settings(enabled=False, minutes=120)
        self.assertEqual(self._at(self.math, "09:00", "10:00").status_code, 201)
        self.assertEqual(self._at(self.english, "10:05", "11:00").status_code, 201)


class GapSettingsTests(GapBase):
    def test_defaults_are_off_and_thirty_minutes(self):
        got = self._get_view_in_school()
        self.assertEqual((got.status_code, got.data["min_paper_gap_enabled"], got.data["min_paper_gap_minutes"]),
                         (200, False, 30))
        self.assertNotIn("paper_gap_warnings", got.data)

    def _get_view_in_school(self):
        with tenant_context(self.school):
            return self._get_view()

    def test_turning_on_and_changing_the_gap(self):
        r = self._patch_settings({"min_paper_gap_enabled": True})
        self.assertEqual((r.status_code, r.data["min_paper_gap_enabled"], r.data["min_paper_gap_minutes"]),
                         (200, True, 30))
        self.assertEqual(r.data["paper_gap_warnings"], {"count": 0, "pairs": []})
        for minutes in (5, 240, 45):
            r = self._patch_settings({"min_paper_gap_minutes": minutes})
            self.assertEqual((r.status_code, r.data["min_paper_gap_minutes"]), (200, minutes), r.data)
        row = self._settings_row()
        self.assertEqual((row.min_paper_gap_enabled, row.min_paper_gap_minutes), (True, 45))
        r = self._patch_settings({"min_paper_gap_enabled": False})
        self.assertEqual((r.data["min_paper_gap_enabled"], r.data["min_paper_gap_minutes"]), (False, 45))
        self.assertNotIn("paper_gap_warnings", r.data)

    def test_invalid_values_are_refused_and_nothing_changes(self):
        for bad in ({"min_paper_gap_minutes": 4}, {"min_paper_gap_minutes": 241}, {"min_paper_gap_minutes": 0},
                    {"min_paper_gap_minutes": -30}, {"min_paper_gap_minutes": "30"},
                    {"min_paper_gap_minutes": 30.5}, {"min_paper_gap_minutes": True},
                    {"min_paper_gap_minutes": None}, {"min_paper_gap_enabled": "yes"},
                    {"min_paper_gap_enabled": 1}, {"min_paper_gap_enabled": True, "other": 1}):
            r = self._patch_settings(bad)
            self.assertEqual(r.status_code, 400, (bad, r.data))
        r = self._patch_settings({"min_paper_gap_minutes": 4})
        self.assertEqual(str(r.data["min_paper_gap_minutes"][0]),
                         "The gap between papers must be a whole number of minutes from 5 to 240.")
        self.assertTrue(self._settings_row()._state.adding)  # nothing was saved
        self.assertEqual(self._gap_audits(), [])

    def test_only_examination_managers_can_change_it(self):
        self.assertEqual(self._patch_settings({"min_paper_gap_enabled": True}, user=self.clerk).status_code, 403)
        self.assertFalse(self._settings_row().min_paper_gap_enabled)

    def test_a_change_writes_the_required_audit_record(self):
        self._patch_settings({"min_paper_gap_enabled": True})
        self._patch_settings({"min_paper_gap_minutes": 60})
        audits = self._gap_audits()
        self.assertEqual([a.changes for a in audits], [
            {"enabled": [False, True], "minutes": [30, 30]},
            {"enabled": [True, True], "minutes": [30, 60]},
        ])
        self.assertEqual(audits[0].actor_id, self.owner.id)

    def test_no_gap_audit_when_the_gap_does_not_change(self):
        self._patch_settings({"show_rank_to_families": True})
        self._patch_settings({"min_paper_gap_minutes": 30})  # the value it already has
        self.assertEqual(self._gap_audits(), [])

    def test_if_the_audit_cannot_be_written_nothing_changes(self):
        with mock.patch("core.audit._write", side_effect=_broken_audit):
            r = self._patch_settings({"min_paper_gap_enabled": True, "min_paper_gap_minutes": 45})
        self.assertEqual((r.status_code, r.data["code"]), (503, "audit_unavailable"), r.data)
        row = self._settings_row()
        self.assertTrue(row._state.adding)  # the row created in the transaction was rolled back too
        self.assertEqual(self._gap_audits(), [])
        self._settings(enabled=False, minutes=30)  # an existing row is left unchanged as well
        with mock.patch("core.audit._write", side_effect=_broken_audit):
            self.assertEqual(self._patch_settings({"min_paper_gap_enabled": True}).status_code, 503)
        self.assertFalse(self._settings_row().min_paper_gap_enabled)

    def test_turning_on_reports_existing_papers_that_are_too_close_without_changing_them(self):
        self._direct(self.math, "09:00", "10:00")
        self._direct(self.english, "10:15", "12:00")
        self._direct(self.math, "13:00", "14:00", exam=self.other_exam)  # 60 minutes after: fine at 30
        with tenant_context(self.school):
            before = sorted(ExamSchedule.objects.values_list("id", "date", "start_time", "end_time", "section_id"))
        r = self._patch_settings({"min_paper_gap_enabled": True})
        self.assertEqual(r.status_code, 200, r.data)
        warnings = r.data["paper_gap_warnings"]
        self.assertEqual(warnings["count"], 1)
        pair = warnings["pairs"][0]
        self.assertEqual((pair["section"], pair["date"], pair["earlier"]["subject"], pair["earlier"]["end_time"],
                          pair["later"]["subject"], pair["later"]["start_time"]),
                         ("Grade 10 C", "2026-06-03", "Math", "10:00", "English", "10:15"))
        # Tightening to 90 minutes also catches the 13:00 paper (60 minutes after 12:00).
        r = self._patch_settings({"min_paper_gap_minutes": 90})
        self.assertEqual(r.data["paper_gap_warnings"]["count"], 2)
        with tenant_context(self.school):
            self.assertEqual(sorted(ExamSchedule.objects.values_list("id", "date", "start_time", "end_time",
                                                                      "section_id")), before)

    def test_overlapping_papers_are_not_reported_as_gap_warnings(self):
        self._direct(self.math, "09:00", "10:00")
        self._direct(self.english, "09:30", "11:00")  # an overlap, which the overlap rule handles
        r = self._patch_settings({"min_paper_gap_enabled": True})
        self.assertEqual(r.data["paper_gap_warnings"]["count"], 0)

    def test_the_database_refuses_an_out_of_range_gap(self):
        from django.db import IntegrityError, transaction

        with tenant_context(self.school):
            with self.assertRaises(IntegrityError), transaction.atomic():
                ExaminationSettings.objects.create(min_paper_gap_minutes=241)


class GapRaceTests(GapBase):
    def setUp(self):
        super().setUp()
        self._settings(enabled=True, minutes=30)

    def test_two_papers_too_close_created_at_once(self):
        outcomes = self._race([
            lambda: self._at(self.math, "09:00", "10:00").status_code,
            lambda: self._at(self.english, "10:15", "11:00").status_code,
        ])
        self.assertEqual(sorted(outcomes, key=str), [201, 400], outcomes)
        with tenant_context(self.school):
            self.assertEqual(ExamSchedule.objects.filter(section=self.section_c, date=DAY2).count(), 1)

    def _ordered(self, first, second):
        """``first`` takes the section lock and holds it; ``second`` starts meanwhile and must wait, then see it."""
        from . import booking

        ready, boxes = threading.Event(), ({}, {})
        with mock.patch.object(booking, "lock_sections", _held(booking.lock_sections, "first", ready)):
            one = _run_named(self.school, first, boxes[0], "first")
            self.assertTrue(ready.wait(30))
            started = time.monotonic()
            two = _run_named(self.school, second, boxes[1], "second")
            one.join(60)
            two.join(60)
        return boxes[0]["out"], boxes[1]["out"], time.monotonic() - started

    def test_the_earlier_paper_first_then_the_later_one_waits_and_is_refused(self):
        one, two, waited = self._ordered(lambda: self._at(self.math, "09:00", "10:00"),
                                         lambda: self._at(self.english, "10:15", "11:00"))
        self.assertEqual(one.status_code, 201, one.data)
        self.assertEqual(two.status_code, 400, two.data)
        self.assertIn("at least 30 minutes", str(two.data["section"][0]))
        self.assertGreaterEqual(waited, HOLD * 0.5)

    def test_the_later_paper_first_then_the_earlier_one_waits_and_is_refused(self):
        one, two, _ = self._ordered(lambda: self._at(self.english, "10:15", "11:00"),
                                    lambda: self._at(self.math, "09:00", "10:00"))
        self.assertEqual(one.status_code, 201, one.data)
        self.assertEqual(two.status_code, 400, two.data)
        with tenant_context(self.school):
            self.assertEqual(ExamSchedule.objects.filter(section=self.section_c, date=DAY2).count(), 1)

    def test_a_move_and_a_create_at_once(self):
        paper = self._direct(self.math, "13:00", "14:00")
        one, two, _ = self._ordered(lambda: self._patch(paper, {"start_time": "09:00", "end_time": "10:00"}),
                                    lambda: self._at(self.english, "10:15", "11:00"))
        self.assertEqual((one.status_code, two.status_code), (200, 400), (one.data, two.data))

    def test_across_examinations_the_section_lock_still_serialises(self):
        one, two, _ = self._ordered(lambda: self._at(self.math, "09:00", "10:00", exam=self.other_exam),
                                    lambda: self._at(self.english, "10:15", "11:00"))
        self.assertEqual((one.status_code, two.status_code), (201, 400), (one.data, two.data))
