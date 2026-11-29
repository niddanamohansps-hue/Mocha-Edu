"""Late hall attendance: a student who arrived late sat the paper. They count as present on the marks sheet and as an
expected script, carry the time they arrived (within the sitting), and protect the seating like any attendance."""
import datetime

from django.db import IntegrityError, transaction
from django_tenants.utils import tenant_context
from rest_framework.test import force_authenticate

from . import allocation, booking, hall
from .allocation import AllocationError
from .hall import HallError
from .marks import record_marks
from .models import ExamInvigilation, ExamMark, ExamMarkChange, ExamSeat, ExamSitting, Examination
from .tests_allocation import AllocationBase
from .tests_seating_protection import ProtectionBase


def t(text):
    return datetime.time.fromisoformat(text)


class LateBase(AllocationBase):
    """Class A and B sit together in the Hall at the first sitting (09:00-12:00); one teacher is on duty there."""

    def setUp(self):
        super().setUp()
        with tenant_context(self.school):
            allocation.allocate_rooms(self.sitting1)  # all seven students in the Hall
            self.invigilator = self._teacher("T9", login=True)
            ExamInvigilation.objects.create(sitting=self.sitting1, room=self.room_big, staff=self.invigilator)
            self.kid = self.students_a[0]
            self.sitting1.refresh_from_db()

    def _post(self, *records, user=None):
        from .allocation_views import HallAttendanceView

        body = {"sitting": str(self.sitting1.pk), "room": str(self.room_big.pk), "records": list(records)}
        request = self.factory.post("/x/", body, format="json")
        request.tenant = self.school
        force_authenticate(request, user=user or self.invigilator.login_user)
        return HallAttendanceView.as_view()(request)

    def _get(self, view_name, params):
        from . import allocation_views

        request = self.factory.get("/x/", params)
        request.tenant = self.school
        force_authenticate(request, user=self.owner)
        return getattr(allocation_views, view_name).as_view()(request)

    @staticmethod
    def _rec(student, status, arrival=None):
        record = {"student": str(student.pk), "status": status}
        if arrival is not None:
            record["arrival_time"] = arrival
        return record

    def _seat(self, student=None):
        return ExamSeat.objects.get(sitting=self.sitting1, student=student or self.kid)

    def _mark(self, student=None):
        return ExamMark.objects.filter(exam_schedule=self.paper_a, student=student or self.kid).first()


class LateMarkingTests(LateBase):
    def test_late_with_an_arrival_time_is_saved_and_listed(self):
        with tenant_context(self.school):
            r = self._post(self._rec(self.kid, "late", "09:20"))
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual((r.data["saved"], r.data["absent"], r.data["late"], r.data["conflicts"]), (1, 0, 1, []))
            seat = self._seat()
            self.assertEqual((seat.hall_status, seat.hall_arrival_time), ("late", t("09:20")))
            row = next(x for x in r.data["attendance"]["rows"] if x["student_id"] == self.kid.pk)
            self.assertEqual((row["status"], row["arrival_time"]), ("late", t("09:20")))
            listed = self._get("HallAttendanceView", {"sitting": str(self.sitting1.pk), "room": str(self.room_big.pk)})
            row = next(x for x in listed.data["rows"] if x["student_id"] == self.kid.pk)
            self.assertEqual((row["status"], row["arrival_time"]), ("late", t("09:20")))
            self.assertIsNone(self._mark())  # like present: no marks row, the teacher enters the score

    def test_late_without_an_arrival_time_is_refused_and_nothing_is_saved(self):
        with tenant_context(self.school):
            for record in (self._rec(self.kid, "late"), self._rec(self.kid, "late", ""), self._rec(self.kid, "late", None) | {"arrival_time": None}):
                r = self._post(self._rec(self.students_a[1], "present"), record)
                self.assertEqual(r.status_code, 400, record)
                self.assertIn("time each late student arrived", str(r.data))
            self.assertEqual(ExamSeat.objects.filter(sitting=self.sitting1).exclude(hall_status="").count(), 0)

    def test_an_arrival_time_with_present_or_absent_is_refused(self):
        with tenant_context(self.school):
            for status in ("present", "absent"):
                r = self._post(self._rec(self.kid, status, "09:20"))
                self.assertEqual(r.status_code, 400, status)
                self.assertIn("only for a student marked late", str(r.data))
            self.assertEqual(self._seat().hall_status, "")

    def test_changing_late_to_present_or_absent_clears_the_arrival_time(self):
        with tenant_context(self.school):
            other = self.students_a[1]
            self._post(self._rec(self.kid, "late", "09:20"), self._rec(other, "late", "10:05"))
            r = self._post(self._rec(self.kid, "present"), self._rec(other, "absent"))
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual((self._seat().hall_status, self._seat().hall_arrival_time), ("present", None))
            self.assertEqual((self._seat(other).hall_status, self._seat(other).hall_arrival_time), ("absent", None))
            rows = {x["student_id"]: x for x in r.data["attendance"]["rows"]}
            self.assertIsNone(rows[self.kid.pk]["arrival_time"])
            self.assertIsNone(rows[other.pk]["arrival_time"])

    def test_the_arrival_must_fall_within_the_sitting_both_ends_included(self):
        with tenant_context(self.school):
            self.assertEqual((self.sitting1.start_time, self.sitting1.end_time), (t("09:00"), t("12:00")))
            for early_or_late in ("08:59", "12:01", "23:30"):
                r = self._post(self._rec(self.kid, "late", early_or_late))
                self.assertEqual(r.status_code, 400, early_or_late)
                self.assertIn("between 09:00 and 12:00", str(r.data))
            self.assertEqual(self._seat().hall_status, "")
            for edge in ("09:00", "12:00", "12:00:00"):
                r = self._post(self._rec(self.kid, "late", edge))
                self.assertEqual(r.status_code, 200, (edge, r.data))
                self.assertEqual(self._seat().hall_arrival_time, t(edge))

    def test_an_unreadable_or_zoned_arrival_time_is_refused(self):
        with tenant_context(self.school):
            for bad in ("9.20", "quarter past", "25:00", 920, "09:20+05:30", "09:20Z", "2026-06-01T09:20"):
                r = self._post(self._rec(self.kid, "late", bad))
                self.assertEqual(r.status_code, 400, bad)
            self.assertEqual(self._seat().hall_status, "")

    def test_there_is_no_lateness_cutoff_from_the_paper_start(self):
        with tenant_context(self.school):
            r = self._post(self._rec(self.kid, "late", "11:59"))
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(self._seat().hall_status, "late")

    def test_one_bad_record_in_a_batch_saves_nothing(self):
        with tenant_context(self.school):
            r = self._post(self._rec(self.students_a[1], "absent"), self._rec(self.kid, "late", "08:00"))
            self.assertEqual(r.status_code, 400)
            self.assertEqual(ExamSeat.objects.filter(sitting=self.sitting1).exclude(hall_status="").count(), 0)
            self.assertIsNone(self._mark(self.students_a[1]))

    def test_present_absent_and_blank_still_work_and_carry_no_time(self):
        with tenant_context(self.school):
            present, absent = self.students_a[1], self.kid
            r = self._post(self._rec(present, "present"), self._rec(absent, "absent"))
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual((r.data["absent"], r.data["late"]), (1, 0))
            statuses = dict(ExamSeat.objects.filter(sitting=self.sitting1).values_list("student_id", "hall_status"))
            self.assertEqual((statuses[present.pk], statuses[absent.pk]), ("present", "absent"))
            self.assertEqual(sum(1 for s in statuses.values() if s == ""), 5)
            self.assertFalse(ExamSeat.objects.filter(sitting=self.sitting1, hall_arrival_time__isnull=False).exists())
            self.assertEqual(self._mark(absent).attendance, "absent")
            self.assertIsNone(self._mark(present))

    def test_the_database_refuses_late_without_a_time_and_a_time_without_late(self):
        with tenant_context(self.school):
            seat = self._seat()
            for status, arrival in (("late", None), ("present", t("09:20")), ("", t("09:20"))):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    ExamSeat.objects.filter(pk=seat.pk).update(hall_status=status, hall_arrival_time=arrival)
            self.assertEqual(ExamSeat.objects.get(pk=seat.pk).hall_status, "")

    def test_late_is_refused_once_results_are_published(self):
        with tenant_context(self.school):
            Examination.objects.filter(pk=self.exam.pk).update(is_published=True)
            r = self._post(self._rec(self.kid, "late", "09:20"))
            self.assertEqual(r.status_code, 400)
            self.assertIn("published", str(r.data))
            self.assertEqual(self._seat().hall_status, "")

    def test_the_marks_sheet_has_no_late_status(self):
        self.assertNotIn("late", ExamMark.Attendance.values)
        self.assertEqual(ExamSeat.ATTENDED, ("present", "late"))


class LateMarksSheetTests(LateBase):
    def test_late_undoes_an_absence_the_hall_recorded(self):
        with tenant_context(self.school):
            self._post(self._rec(self.kid, "absent"))
            self.assertEqual(self._mark().attendance, "absent")
            r = self._post(self._rec(self.kid, "late", "09:40"))
            self.assertEqual(r.data["conflicts"], [])
            self.assertEqual((self._mark().attendance, self._mark().is_absent, self._mark().marks_obtained), ("present", False, None))
            last = ExamMarkChange.objects.filter(mark=self._mark()).order_by("-created_at").first()
            self.assertEqual(last.reason, "Marked present in the exam hall")

    def test_late_does_not_overrule_an_absence_a_teacher_recorded(self):
        with tenant_context(self.school):
            record_marks(self.paper_a, [{"student": str(self.kid.pk), "attendance": "absent", "is_absent": True, "marks_obtained": None}],
                         entered_by=None, user_id=None, reason="")
            r = self._post(self._rec(self.kid, "late", "09:40"))
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(len(r.data["conflicts"]), 1)
            self.assertIn("absent for another reason", r.data["conflicts"][0]["problem"])
            self.assertEqual(self._mark().attendance, "absent")
            self.assertEqual(self._seat().hall_status, "late")  # the hall record itself is still saved


class LateCountTests(LateBase):
    def test_late_students_count_as_expected_scripts_in_the_report_and_overview(self):
        with tenant_context(self.school):
            other = self.students_a[1]
            self._post(self._rec(self.kid, "absent"), self._rec(other, "late", "09:15"), self._rec(self.students_a[2], "present"))
            report = self._get("RoomReportView", {"sitting": str(self.sitting1.pk), "room": str(self.room_big.pk)})
            self.assertEqual(report.status_code, 200, report.data)
            self.assertEqual((report.data["seated"], report.data["absent"], report.data["late"], report.data["expected"]), (7, 1, 1, 6))
            overview = self._get("RoomReportsOverviewView", {"examination": str(self.exam.pk)})
            row = next(x for x in overview.data if x["sitting"] == self.sitting1.pk)
            self.assertEqual((row["seated"], row["absent"], row["late"], row["expected"]), (7, 1, 1, 6))

    def test_a_report_counting_the_late_student_matches(self):
        with tenant_context(self.school):
            self._post(self._rec(self.kid, "late", "10:00"))
            done = hall.submit_room_report(ExamSitting.objects.get(pk=self.sitting1.pk), self.room_big,
                                           scripts_collected=7, incidents="", user=self.owner)
            self.assertEqual((done["late"], done["expected"], done["difference"]), (1, 7, 0))


class LateProtectionTests(ProtectionBase):
    """Sitting 2: class B's Math, three students in R1. A late record protects it like present or absent."""

    def _late(self, students=None):
        with tenant_context(self.school):
            sitting = ExamSitting.objects.get(pk=self.sitting2.pk)
            seated = students or list(ExamSeat.objects.filter(sitting=sitting, room=self.room_small).values_list("student_id", flat=True))
            arrival = (datetime.datetime.combine(sitting.date, sitting.start_time) + datetime.timedelta(minutes=10)).time()
            records = [{"student": str(getattr(s, "pk", s)), "status": "late", "arrival_time": arrival.strftime("%H:%M")} for s in seated]
            return hall.mark_attendance(sitting, self.room_small, records, user=self.owner)

    def test_clear_seating_is_refused_once_someone_is_marked_late(self):
        self.assertEqual(self._late([self.students_b[0]])["late"], 1)
        before = self._full_state()
        r = self._clear_view()
        self.assertEqual(r.status_code, 400)
        self.assertIn("1 seat(s) with hall attendance recorded", str(r.data))
        self.assertEqual(self._full_state(), before)

    def test_reallocation_is_refused_once_someone_is_marked_late(self):
        self._late([self.students_b[0]])
        before = self._full_state()
        r = self._allocate_view()
        self.assertEqual(r.status_code, 400)
        self.assertIn("hall attendance recorded", str(r.data))
        self.assertEqual(self._full_state(), before)

    def test_a_paper_with_late_attendance_cannot_be_deleted(self):
        self._late([self.students_b[0]])
        before = self._state()
        r = self._delete(self.paper_b2)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Attendance has been recorded", str(r.data))
        self.assertEqual(self._state(), before)

    def test_protected_records_count_late_seats(self):
        self._late()
        with tenant_context(self.school):
            self.assertEqual(booking.protected_records([self.sitting2.pk])["attendance"], 3)


class LateRaceTests(ProtectionBase):
    """Two connections, as in the seating-protection race tests: the first holds its locks, the second must wait."""

    def _late_known(self, students):
        with tenant_context(self.school):
            sitting = ExamSitting.objects.get(pk=self.sitting2.pk)
            records = [{"student": str(s.pk), "status": "late", "arrival_time": sitting.start_time.strftime("%H:%M")} for s in students]
            return hall.mark_attendance(sitting, self.room_small, records, user=self.owner)

    def _clear(self):
        return allocation.clear_seating(ExamSitting.objects.get(pk=self.sitting2.pk))

    def test_late_marking_first_then_clear_waits_and_refuses(self):
        from .tests_sitting_consistency import HOLD

        marked, cleared, took = self._first_then_second(lambda: self._late_known(self.students_b), self._clear, hall, "log_action")
        self.assertEqual((marked["saved"], marked["late"]), (3, 3), marked)
        self.assertGreater(took, HOLD / 2, "the clear did not wait for the hall marking's sitting lock")
        self.assertIsInstance(cleared, AllocationError)
        self.assertIn("hall attendance recorded", str(cleared))
        self.assertEqual(self._counts(), (3, 1))
        with tenant_context(self.school):
            self.assertEqual(ExamSeat.objects.filter(sitting=self.sitting2, hall_status="late").count(), 3)

    def test_clear_first_then_late_marking_waits_and_finds_no_seats(self):
        from .tests_sitting_consistency import HOLD

        cleared, marked, took = self._first_then_second(
            self._clear, lambda: self._late_known(self.students_b), booking, "audit_required")
        self.assertEqual(cleared, {"seats_removed": 3, "duties_removed": 1})
        self.assertGreater(took, HOLD / 2, "the hall marking did not wait for the clear's sitting lock")
        self.assertIsInstance(marked, HallError)
        self.assertIn("Nobody is seated in this room for this sitting any more", str(marked))
        self.assertEqual(self._counts(), (0, 0))
