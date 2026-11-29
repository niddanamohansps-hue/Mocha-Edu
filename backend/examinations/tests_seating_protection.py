"""Seating protection: hall attendance and room reports are never deleted along with seats or sittings, the Clear
Seating action, and the sitting-level locking that hall writes now share with clear / re-allocate."""
import threading
import time
from unittest import mock

from django.db import connection
from django_tenants.utils import tenant_context

from . import allocation, booking, hall
from .allocation import AllocationError
from .allocation_views import ExamSittingViewSet
from .booking import AuditUnavailable
from .hall import HallError
from .models import ExamInvigilation, ExamRoomReport, ExamSchedule, ExamSeat, ExamSitting, ExaminationSettings
from .tests_allocation import DAY1, DAY2, NINE, NOON
from .tests_sitting_consistency import HOLD, ConsistencyBase, _held, _run_named


class ProtectionBase(ConsistencyBase):
    def setUp(self):
        super().setUp()
        # Sitting 2 (DAY2: class B's Math, the sitting's only paper): three students seated in R1, one invigilator.
        self._seat_sitting(self.sitting2, rooms=[self.room_small.id], duties=True)

    def _full_state(self):
        with tenant_context(self.school):
            return self._state() + (
                sorted(ExamRoomReport.objects.values_list("sitting_id", "room_id", "scripts_collected", "incidents")),
            )

    def _mark(self, sitting=None, room=None, status="present"):
        sitting, room = sitting or self.sitting2, room or self.room_small
        with tenant_context(self.school):
            records = [{"student": str(s), "status": status}
                       for s in ExamSeat.objects.filter(sitting=sitting, room=room).values_list("student_id", flat=True)]
            return hall.mark_attendance(ExamSitting.objects.get(pk=sitting.pk), room, records, user=self.owner)

    def _report(self, sitting=None, room=None, scripts=3):
        sitting, room = sitting or self.sitting2, room or self.room_small
        with tenant_context(self.school):
            return hall.submit_room_report(ExamSitting.objects.get(pk=sitting.pk), room, scripts_collected=scripts,
                                           incidents="", user=self.owner)

    def _clear_view(self, user=None, sitting=None):
        with tenant_context(self.school):
            return self._call(ExamSittingViewSet, {"post": "clear_seating"}, "post", user or self.owner, {},
                              pk=str((sitting or self.sitting2).pk))

    def _allocate_view(self, sitting=None):
        with tenant_context(self.school):
            return self._call(ExamSittingViewSet, {"post": "allocate_rooms"}, "post", self.owner,
                              {"rooms": [str(self.room_small.id)]}, pk=str((sitting or self.sitting2).pk))

    def _counts(self, sitting=None):
        sitting = sitting or self.sitting2
        with tenant_context(self.school):
            return (ExamSeat.objects.filter(sitting_id=sitting.pk).count(),
                    ExamInvigilation.objects.filter(sitting_id=sitting.pk).count())

    def _first_then_second(self, first, second, hold_target, hold_attr):
        """Run ``first`` in a thread that pauses for HOLD seconds inside its transaction (in ``hold_target.hold_attr``,
        still holding its locks); start ``second`` on another connection meanwhile. Returns both outcomes and how
        long the second one took."""
        ready, a, b = threading.Event(), {}, {}
        with mock.patch.object(hold_target, hold_attr, _held(getattr(hold_target, hold_attr), "first", ready)):
            t1 = _run_named(self.school, first, a, "first")
            self.assertTrue(ready.wait(30), "the first operation never reached its hold point")
            started = time.monotonic()
            t2 = _run_named(self.school, second, b, "second")
            t2.join(60)
            took = time.monotonic() - started
            t1.join(60)
        return a.get("out"), b.get("out"), took


# --- 1-5: deleting a sitting's last paper, and sync -------------------------------------------------------------


class SittingRemovalTests(ProtectionBase):
    def test_last_paper_delete_is_refused_while_room_reports_exist_and_nothing_changes(self):
        self._report()
        before = self._full_state()
        r = self._delete(self.paper_b2)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(
            str(r.data["non_field_errors"][0]),
            f"The {DAY2} 09:00 sitting has room reports from the invigilators, so its last paper cannot be deleted.")
        self.assertEqual(self._full_state(), before)  # paper, sitting, seats, duties and the report all still there
        self.assertEqual(self._audits("exam_schedule_deleted"), [])

    def test_last_paper_delete_still_works_without_reports_or_attendance(self):
        r = self._delete(self.paper_b2)
        self.assertEqual(r.status_code, 204, getattr(r, "data", None))
        self.assertEqual(self._sittings(), [(DAY1, NINE, NOON)])
        self.assertEqual(self._counts(), (0, 0))
        [audit] = self._audits("exam_schedule_deleted")
        self.assertEqual(audit.changes["seats_removed"], 3)

    def test_sync_refuses_to_remove_an_empty_sitting_that_has_room_reports(self):
        self._report()
        with tenant_context(self.school):  # its paper moved outside the API, its seats were cleared
            ExamSchedule.objects.filter(pk=self.paper_b2.pk).update(start_time=NOON, end_time=datetime_time(13))
            ExamSeat.objects.filter(sitting=self.sitting2).delete()
        before = self._full_state()
        r = self._sync_view()
        self.assertEqual(r.status_code, 400)
        self.assertIn("has room reports from the invigilators", str(r.data))
        self.assertEqual(self._full_state(), before)  # the new 12:00 sitting was not left half-made either
        self.assertEqual(self._audits("exam_sittings_synced"), [])

    def test_a_failed_delete_audit_still_rolls_everything_back(self):
        before = self._full_state()
        with self._broken():
            r = self._delete(self.paper_b2)
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self._full_state(), before)


def datetime_time(hour):
    import datetime

    return datetime.time(hour, 0)


# --- 6-14: Clear Seating ----------------------------------------------------------------------------------------


class ClearSeatingTests(ProtectionBase):
    def test_clear_removes_only_this_sittings_seats_and_duties_and_audits_the_counts(self):
        self._seat_sitting(self.sitting1, rooms=[self.room_big.id], duties=True)
        other_before = self._counts(self.sitting1)
        r = self._clear_view()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data, {"seats_removed": 3, "duties_removed": 1})
        self.assertEqual(self._counts(), (0, 0))
        self.assertEqual(self._counts(self.sitting1), other_before)  # another sitting is untouched
        with tenant_context(self.school):
            self.assertTrue(ExamSitting.objects.filter(pk=self.sitting2.pk).exists())  # the sitting stays
            self.assertTrue(ExamSchedule.objects.filter(pk=self.paper_b2.pk).exists())  # and its paper
            self.assertEqual(len(self.students_b), 3)
        [audit] = self._audits("exam_seating_cleared")
        self.assertEqual(audit.changes, {"seats_removed": 3, "duties_removed": 1})
        self.assertEqual(audit.object_id, str(self.sitting2.pk))

    def test_clear_is_refused_while_attendance_is_recorded(self):
        self._mark()
        before = self._full_state()
        r = self._clear_view()
        self.assertEqual(r.status_code, 400)
        self.assertIn("3 seat(s) with hall attendance recorded", str(r.data))
        self.assertEqual(self._full_state(), before)
        self.assertEqual(self._audits("exam_seating_cleared"), [])

    def test_clear_is_refused_while_a_room_report_exists(self):
        self._report()
        before = self._full_state()
        r = self._clear_view()
        self.assertEqual(r.status_code, 400)
        self.assertIn("1 room report(s) from the invigilators", str(r.data))
        self.assertEqual(self._full_state(), before)

    def test_a_failed_clear_audit_rolls_back_and_answers_503(self):
        before = self._full_state()
        with self._broken():
            r = self._clear_view()
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.data["code"], "audit_unavailable")
        self.assertEqual(self._full_state(), before)

    def test_clearing_an_empty_sitting_is_a_quiet_no_op(self):
        self.assertEqual(self._clear_view().data, {"seats_removed": 3, "duties_removed": 1})
        before = self._full_state()
        r = self._clear_view()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, {"seats_removed": 0, "duties_removed": 0})
        self.assertEqual(self._full_state(), before)
        self.assertEqual(len(self._audits("exam_seating_cleared")), 1)  # only the real clear was recorded

    def test_only_allocation_managers_may_clear(self):
        before = self._full_state()
        for user in (self.clerk, self._user_with_view_only()):
            self.assertEqual(self._clear_view(user=user).status_code, 403)
        self.assertEqual(self._full_state(), before)

    def test_after_a_clear_a_seated_paper_may_move(self):
        self.assertEqual(self._patch(self.paper_b2, {"start_time": "10:00"}).status_code, 400)  # seated
        self._clear_view()
        r = self._patch(self.paper_b2, {"start_time": "10:00"})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self._sittings(), [(DAY1, NINE, NOON), (DAY2, datetime_time(10), NOON)])

    def _user_with_view_only(self):
        import uuid

        from django.contrib.auth import get_user_model

        from roles.models import Permission, Role, UserRole

        with tenant_context(self.school):
            user = get_user_model().objects.create_user(username=f"viewer_{uuid.uuid4().hex[:6]}@s.com",
                                                        password="Password123!")
            role = Role.objects.create(name="Viewer", slug=f"viewer-{uuid.uuid4().hex[:6]}", is_system_role=False)
            role.permissions.set(Permission.objects.filter(codename="view_examinations"))
            UserRole.objects.create(user=user, role=role)
            return user


# --- 15-18: re-allocation ---------------------------------------------------------------------------------------


class ReallocationProtectionTests(ProtectionBase):
    def test_reallocation_is_refused_once_attendance_is_recorded(self):
        self._mark()
        before = self._full_state()
        r = self._allocate_view()
        self.assertEqual(r.status_code, 400)
        self.assertIn("hall attendance recorded", str(r.data))
        self.assertIn("cannot be re-allocated", str(r.data))
        self.assertEqual(self._full_state(), before)

    def test_reallocation_is_refused_once_a_room_report_exists(self):
        self._report()
        before = self._full_state()
        r = self._allocate_view()
        self.assertEqual(r.status_code, 400)
        self.assertIn("room report", str(r.data))
        self.assertEqual(self._full_state(), before)

    def test_the_service_itself_refuses_not_only_the_view(self):
        self._mark()
        before = self._full_state()
        with tenant_context(self.school), self.assertRaises(AllocationError):
            allocation.allocate_rooms(self.sitting2)
        self.assertEqual(self._full_state(), before)

    def test_reallocation_still_works_without_protected_records(self):
        r = self._call_allocate_big()
        self.assertEqual(r.status_code, 200, r.data)
        with tenant_context(self.school):
            self.assertEqual(set(ExamSeat.objects.filter(sitting=self.sitting2).values_list("room__name", flat=True)),
                             {"Hall"})

    def _call_allocate_big(self):
        with tenant_context(self.school):
            return self._call(ExamSittingViewSet, {"post": "allocate_rooms"}, "post", self.owner,
                              {"rooms": [str(self.room_big.id)]}, pk=str(self.sitting2.pk))


# --- 19-23: concurrency -----------------------------------------------------------------------------------------


class ProtectionRaceTests(ProtectionBase):
    """Each pair runs on two connections. The first pauses inside its transaction, holding its locks; the second
    must wait for it (measured) and then act on what the first committed."""

    def _clear(self):
        return allocation.clear_seating(ExamSitting.objects.get(pk=self.sitting2.pk))

    def _assert_waited(self, took):
        self.assertGreater(took, HOLD / 2, "the second operation did not wait for the first one's sitting lock")

    def test_marking_first_then_clear_waits_and_refuses(self):
        marked, cleared, took = self._first_then_second(self._mark, self._clear, hall, "log_action")
        self.assertEqual(marked["saved"], 3, marked)
        self._assert_waited(took)
        self.assertIsInstance(cleared, AllocationError)
        self.assertIn("hall attendance recorded", str(cleared))
        self.assertEqual(self._counts(), (3, 1))
        with tenant_context(self.school):
            self.assertEqual(ExamSeat.objects.filter(sitting=self.sitting2).exclude(hall_status="").count(), 3)

    def test_clear_first_then_marking_waits_and_finds_no_seats(self):
        cleared, marked, took = self._first_then_second(
            self._clear, lambda: self._mark_known(self.students_b), booking, "audit_required")
        self.assertEqual(cleared, {"seats_removed": 3, "duties_removed": 1})
        self._assert_waited(took)
        self.assertIsInstance(marked, HallError)
        self.assertIn("Nobody is seated in this room for this sitting any more", str(marked))
        self.assertEqual(self._counts(), (0, 0))

    def test_report_first_then_clear_waits_and_refuses_keeping_the_report(self):
        reported, cleared, took = self._first_then_second(self._report, self._clear, hall, "log_action")
        self.assertTrue(reported["submitted"], reported)
        self._assert_waited(took)
        self.assertIsInstance(cleared, AllocationError)
        self.assertIn("room report", str(cleared))
        with tenant_context(self.school):
            self.assertEqual(ExamRoomReport.objects.filter(sitting=self.sitting2).count(), 1)
        self.assertEqual(self._counts(), (3, 1))

    def test_clear_first_then_report_waits_and_is_refused_leaving_the_sitting(self):
        cleared, reported, took = self._first_then_second(self._clear, self._report, booking, "audit_required")
        self.assertEqual(cleared["seats_removed"], 3)
        self._assert_waited(took)
        self.assertIsInstance(reported, HallError)
        self.assertIn("Nobody is seated in this room", str(reported))
        with tenant_context(self.school):
            self.assertFalse(ExamRoomReport.objects.exists())
            self.assertTrue(ExamSitting.objects.filter(pk=self.sitting2.pk).exists())

    def test_marking_first_then_reallocation_waits_and_keeps_the_attendance(self):
        marked, result, took = self._first_then_second(
            self._mark, lambda: allocation.allocate_rooms(ExamSitting.objects.get(pk=self.sitting2.pk)),
            hall, "log_action")
        self.assertEqual(marked["saved"], 3)
        self._assert_waited(took)
        self.assertIsInstance(result, AllocationError)
        with tenant_context(self.school):
            self.assertEqual(ExamSeat.objects.filter(sitting=self.sitting2).exclude(hall_status="").count(), 3)

    def test_reallocation_first_then_marking_waits_and_marks_the_new_seats(self):
        result, marked, took = self._first_then_second(
            lambda: allocation.allocate_rooms(ExamSitting.objects.get(pk=self.sitting2.pk),
                                              room_ids=[self.room_small2.id]),
            lambda: self._mark_known(self.students_b, room=self.room_small2), booking, "audit_required")
        self.assertEqual(result["students"], 3)
        self._assert_waited(took)
        self.assertEqual(marked["saved"], 3, marked)  # marked on the committed new seating, nothing deleted after
        with tenant_context(self.school):
            self.assertEqual(ExamSeat.objects.filter(sitting=self.sitting2, room=self.room_small2)
                             .exclude(hall_status="").count(), 3)

    def test_clear_and_last_paper_delete_at_once_neither_deadlocks_nor_corrupts(self):
        paper = self.paper_b2
        outcomes = self._race([lambda: self._clear(), lambda: self._delete(paper).status_code])
        self.assertFalse(any(isinstance(o, str) and o.startswith("crash") for o in outcomes), outcomes)
        # The clear ran first (3 and 1 removed) or found the sitting already gone with its paper; the delete always wins.
        self.assertIn(outcomes[0], ({"seats_removed": 3, "duties_removed": 1}, "refused"))
        self.assertEqual(outcomes[1], 204)
        with tenant_context(self.school):
            self.assertFalse(ExamSitting.objects.filter(pk=self.sitting2.pk).exists())
            self.assertFalse(ExamSeat.objects.filter(sitting_id=self.sitting2.pk).exists())
            self.assertFalse(ExamInvigilation.objects.filter(sitting_id=self.sitting2.pk).exists())

    def test_hall_marking_and_a_paper_delete_of_its_sitting_follow_one_lock_order_with_approval_on(self):
        # With marks approval on, the hall's marks write locks the Examination row. Hall marking now takes it before
        # the sitting, like paper writes do; the reverse order used to be able to deadlock against a paper delete.
        self._seat_sitting(self.sitting1, rooms=[self.room_big.id])
        with tenant_context(self.school):
            settings = ExaminationSettings.load()
            settings.require_marks_approval = True
            settings.save()
        paper_b = self.paper_b
        outcomes = self._race([
            lambda: self._mark_known(self.students_a, sitting=self.sitting1, room=self.room_big)["saved"],
            lambda: self._delete(paper_b).status_code,
        ])
        self.assertFalse(any(isinstance(o, str) and "eadlock" in o for o in outcomes), outcomes)
        self.assertFalse(any(isinstance(o, str) and o.startswith("crash") for o in outcomes), outcomes)
        self.assertEqual(outcomes, [4, 204])
        with tenant_context(self.school):
            self.assertEqual(ExamSeat.objects.filter(sitting=self.sitting1).exclude(hall_status="").count(), 4)

    def _mark_known(self, students, sitting=None, room=None):
        """Mark these students present, naming them up front (as the hall screen does) rather than reading the
        current seats - so a seating cleared meanwhile is met, not avoided."""
        sitting, room = sitting or self.sitting2, room or self.room_small
        records = [{"student": str(s.id), "status": "present"} for s in students]
        with tenant_context(self.school):
            return hall.mark_attendance(ExamSitting.objects.get(pk=sitting.pk), room, records, user=self.owner)
