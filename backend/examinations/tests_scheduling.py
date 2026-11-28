"""Group 1: one room calendar for papers and seating, race protection, and room capacity on papers."""
import datetime
import threading
from unittest import mock

from django.db import connection
from django_tenants.utils import tenant_context

from students.models import Student
from timetable.models import Room

from . import allocation
from .allocation import AllocationError
from .models import ExamInvigilation, ExamSchedule, ExamSeat, Examination, SupplementaryCandidate
from .tests_allocation import DAY1, DAY2, NINE, NOON, AllocationBase
from .allocation_views import ExamSittingViewSet
from .booking import AuditUnavailable
from .views import ExamScheduleViewSet

TEN, ELEVEN, TWO_PM, THREE_PM = (datetime.time(h, 0) for h in (10, 11, 14, 15))


class SchedulingBase(AllocationBase):
    def setUp(self):
        super().setUp()
        with tenant_context(self.school):
            self.section_c = self.section_a.__class__.objects.create(level=self.section_a.level, name="C", capacity=40)
            self.students_c = [self._student(f"C{i}", self.section_c, self.section_a.level) for i in range(1, 3)]
            self.other_exam = Examination.objects.create(
                academic_year="2026", name="Unit test", exam_type=self.exam_type, start_date=DAY1, end_date=DAY2
            )

    def _body(self, subject, section, date=DAY2, start=TWO_PM, end=THREE_PM, room=None, exam=None):
        body = {"examination": str((exam or self.exam).id), "academic_year": "2026", "subject": str(subject.id),
                "section": str(section.id), "date": str(date), "start_time": start.strftime("%H:%M"),
                "end_time": end.strftime("%H:%M"), "max_marks": "100", "pass_marks": "35"}
        if room is not None:
            body["room"] = str(room.id)
        return body

    def _create(self, body):
        with tenant_context(self.school):
            return self._call(ExamScheduleViewSet, {"post": "create"}, "post", self.owner, body)

    def _patch(self, schedule, body):
        with tenant_context(self.school):
            return self._call(ExamScheduleViewSet, {"patch": "partial_update"}, "patch", self.owner, body,
                              pk=schedule.pk)

    def _race(self, calls):
        """Run the calls at the same moment, each on its own database connection, inside the school."""
        outcomes, barrier = [None] * len(calls), threading.Barrier(len(calls))

        def run(i, fn):
            try:
                with tenant_context(self.school):
                    barrier.wait(timeout=10)
                    outcomes[i] = fn()
            except AllocationError:
                outcomes[i] = "refused"
            except Exception as exc:  # noqa: BLE001 - a crash or deadlock must fail the assertion, not hang
                outcomes[i] = f"crash: {exc!r}"
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(i, fn)) for i, fn in enumerate(calls)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        return outcomes


class UnifiedRoomCalendarTests(SchedulingBase):
    def test_a_paper_cannot_take_a_room_another_exams_seating_uses(self):
        with tenant_context(self.school):
            allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])  # Hall, DAY1 09:00-12:00
        r = self._create(self._body(self.math, self.section_c, DAY1, TEN, ELEVEN, self.room_big, exam=self.other_exam))
        self.assertEqual(r.status_code, 400, r.data)
        self.assertIn("seating plan", str(r.data["room"]))

    def test_a_papers_own_seating_is_not_a_conflict(self):
        with tenant_context(self.school):
            allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])
        # Same examination, same date and start time: the same sitting, so the Hall is its own room.
        r = self._create(self._body(self.math, self.section_c, DAY1, NINE, NOON, self.room_big))
        self.assertEqual(r.status_code, 201, r.data)
        r = self._patch(self.paper_a, {"room": str(self.room_big.id)})  # a paper already seated in that room
        self.assertEqual(r.status_code, 200, r.data)

    def test_seating_skips_a_room_set_on_another_exams_paper(self):
        with tenant_context(self.school):
            self._paper(self.math, self.section_c, DAY1, TEN, ELEVEN, exam=self.other_exam)
            ExamSchedule.objects.filter(examination=self.other_exam).update(room=self.room_big)
            allocation.allocate_rooms(self.sitting1)
            self.assertNotIn("Hall", set(ExamSeat.objects.filter(sitting=self.sitting1).values_list("room__name", flat=True)))
            with self.assertRaises(AllocationError):
                allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])

    def test_seating_may_use_a_room_set_on_its_own_paper(self):
        with tenant_context(self.school):
            ExamSchedule.objects.filter(pk=self.paper_a.pk).update(room=self.room_big)
            result = allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])
            self.assertEqual(result["students"], 7)

    def test_a_seat_cannot_be_moved_into_a_room_another_exams_paper_holds(self):
        with tenant_context(self.school):
            allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])
            self._paper(self.math, self.section_c, DAY1, TEN, ELEVEN, exam=self.other_exam)
            ExamSchedule.objects.filter(examination=self.other_exam).update(room=self.room_small)
            with self.assertRaises(AllocationError) as caught:
                allocation.move_seat(self.sitting1, self.students_a[0].id, self.room_small.id, 1)
            self.assertIn("in use", str(caught.exception))
            seat = ExamSeat.objects.get(sitting=self.sitting1, student=self.students_a[0])
            self.assertEqual(seat.room_id, self.room_big.id)  # unchanged

    def test_papers_of_different_sittings_still_clash_on_a_room(self):
        self.assertEqual(self._create(self._body(self.math, self.section_c, room=self.room_small)).status_code, 201)
        # Same examination and day, but starting 14:30: a different sitting that overlaps, so it may not share.
        r = self._create(self._body(self.english, self.section_a, start=datetime.time(14, 30),
                                    end=datetime.time(15, 30), room=self.room_small))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(str(r.data["room"][0]), "This room is already booked for another exam at this time.")
        r = self._create(self._body(self.english, self.section_b, room=self.room_small, exam=self.other_exam))
        self.assertEqual(str(r.data["room"][0]), "This room is already booked for another exam at this time.")
        r = self._create(self._body(self.english, self.section_c))
        self.assertEqual(str(r.data["section"][0]), "This section already has an overlapping exam scheduled at this time.")

    def test_papers_of_one_sitting_share_a_room_while_they_fit_together(self):
        first = self._create(self._body(self.math, self.section_c, room=self.room_small))  # class C: 2 of 4
        self.assertEqual(first.status_code, 201, first.data)
        r = self._create(self._body(self.english, self.section_a, room=self.room_small))  # class A adds 4: 6 > 4
        self.assertEqual(r.status_code, 400)
        self.assertEqual(str(r.data["room"][0]),
                         "R1 holds 4; other papers of this sitting already put 2 students there, and this paper has 4.")
        r = self._create(self._body(self.english, self.section_a, room=self.room_big))  # the Hall: 4 of 10
        self.assertEqual(r.status_code, 201, r.data)
        with tenant_context(self.school):
            paper_c = ExamSchedule.objects.get(pk=first.data["id"])
        r = self._patch(paper_c, {"room": str(self.room_big.id)})  # joins class A in the Hall: 6 of 10
        self.assertEqual(r.status_code, 200, r.data)
        with tenant_context(self.school):
            self.assertEqual(ExamSchedule.objects.filter(room=self.room_big, date=DAY2).count(), 2)


class RoomCapacityTests(SchedulingBase):
    def setUp(self):
        super().setUp()
        with tenant_context(self.school):
            self.room_3 = Room.objects.create(name="Tiny", capacity=3)
            self.room_unset = Room.objects.create(name="Unmeasured", capacity=0)

    def test_too_small_is_refused_and_an_exact_fit_is_allowed(self):
        r = self._create(self._body(self.english, self.section_a, room=self.room_3))  # class A has 4 students
        self.assertEqual(r.status_code, 400)
        self.assertEqual(str(r.data["room"][0]), "Tiny holds 3; this paper has 4 students.")
        self.assertEqual(self._create(self._body(self.english, self.section_a, room=self.room_small)).status_code, 201)

    def test_capacity_zero_means_not_set_and_is_not_checked(self):
        self.assertEqual(self._create(self._body(self.english, self.section_a, room=self.room_unset)).status_code, 201)

    def test_inactive_and_former_students_are_not_counted(self):
        with tenant_context(self.school):
            Student.objects.filter(pk=self.students_a[0].pk).update(status="inactive")
        self.assertEqual(self._create(self._body(self.english, self.section_a, room=self.room_3)).status_code, 201)

    def test_update_checks_capacity_only_when_room_or_section_changes(self):
        with tenant_context(self.school):
            paper = self._paper(self.english, self.section_a, DAY2, TWO_PM, THREE_PM)
            ExamSchedule.objects.filter(pk=paper.pk).update(room=self.room_3)  # already too small (old data)
        self.assertEqual(self._patch(paper, {"end_time": "15:30"}).status_code, 200)  # time-only edit is allowed
        r = self._patch(paper, {"section": str(self.section_c.id)})
        self.assertEqual(r.status_code, 200, r.data)  # class C (2 students) fits Tiny
        r = self._patch(paper, {"section": str(self.section_a.id)})
        self.assertEqual(r.status_code, 400)  # back to class A (4): the section changed, so it is checked
        with tenant_context(self.school):
            other = self._paper(self.math, self.section_c, DAY2, datetime.time(16, 0), datetime.time(17, 0))
        self.assertEqual(self._patch(other, {"room": str(self.room_3.id)}).status_code, 200)  # 2 of 3

    def test_a_supplementary_paper_counts_only_its_candidates(self):
        with tenant_context(self.school):
            supp = Examination.objects.create(
                academic_year="2026", name="Re-sit", exam_type=self.exam_type, start_date=DAY1, end_date=DAY2,
                supplementary_of=self.exam,
            )
            SupplementaryCandidate.objects.create(examination=supp, student=self.students_a[0], subject=self.english,
                                                  reason="failed")
        r = self._create(self._body(self.english, self.section_a, room=self.room_3, exam=supp))
        self.assertEqual(r.status_code, 201, r.data)  # one candidate, not the class of four


class DuplicatePaperTests(SchedulingBase):
    def test_moving_a_paper_onto_an_existing_one_is_a_clear_400(self):
        # Class B's Math moved to class A, which already has a Math paper in this examination.
        r = self._patch(self.paper_b2, {"section": str(self.section_a.id)})
        self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(str(r.data["non_field_errors"][0]),
                         "A schedule already exists for this examination/subject/section.")
        with tenant_context(self.school):
            self.assertEqual(ExamSchedule.objects.get(pk=self.paper_b2.pk).section_id, self.section_b.id)


class BookingRaceTests(SchedulingBase):
    def _status(self, body):
        return lambda: self._create(body).status_code

    def test_two_papers_for_one_section_at_once(self):
        outcomes = self._race([self._status(self._body(self.english, self.section_c)),
                               self._status(self._body(self.math, self.section_c))])
        self.assertEqual(sorted(outcomes, key=str), [201, 400], outcomes)
        with tenant_context(self.school):
            self.assertEqual(ExamSchedule.objects.filter(section=self.section_c, date=DAY2).count(), 1)

    def test_two_papers_of_different_sittings_for_one_room_at_once(self):
        outcomes = self._race([
            self._status(self._body(self.english, self.section_a, room=self.room_big)),
            self._status(self._body(self.english, self.section_c, room=self.room_big, exam=self.other_exam)),
        ])
        self.assertEqual(sorted(outcomes, key=str), [201, 400], outcomes)
        with tenant_context(self.school):
            self.assertEqual(ExamSchedule.objects.filter(room=self.room_big, date=DAY2).count(), 1)

    def test_two_papers_of_one_sitting_cannot_overfill_a_shared_room_at_once(self):
        # R1 holds 4: class A (4) and class C (2) of the same sitting would fit alone but not together.
        outcomes = self._race([self._status(self._body(self.english, self.section_a, room=self.room_small)),
                               self._status(self._body(self.math, self.section_c, room=self.room_small))])
        self.assertEqual(sorted(outcomes, key=str), [201, 400], outcomes)
        with tenant_context(self.school):
            self.assertEqual(ExamSchedule.objects.filter(room=self.room_small, date=DAY2).count(), 1)

    def test_two_updates_moving_papers_into_one_slot(self):
        with tenant_context(self.school):
            p1 = self._paper(self.english, self.section_c, DAY2, datetime.time(16, 0), datetime.time(17, 0))
            p2 = self._paper(self.math, self.section_c, DAY1, datetime.time(16, 0), datetime.time(17, 0))
        target = {"date": str(DAY2), "start_time": "14:00", "end_time": "15:00"}
        outcomes = self._race([lambda: self._patch(p1, target).status_code,
                               lambda: self._patch(p2, target).status_code])
        self.assertEqual(sorted(outcomes, key=str), [200, 400], outcomes)

    def test_unrelated_sections_and_rooms_do_not_block_each_other(self):
        outcomes = self._race([self._status(self._body(self.english, self.section_a, room=self.room_small)),
                               self._status(self._body(self.english, self.section_c, room=self.room_small2))])
        self.assertEqual(outcomes, [201, 201], outcomes)

    def test_two_seatings_for_one_room_at_once(self):
        with tenant_context(self.school):
            self._paper(self.math, self.section_c, DAY1, TEN, ELEVEN, exam=self.other_exam)
            clash = allocation.sync_sittings(self.other_exam)[0]
        outcomes = self._race([
            lambda: allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])["students"],
            lambda: allocation.allocate_rooms(clash, room_ids=[self.room_big.id])["students"],
        ])
        self.assertEqual(sorted(outcomes, key=str), [2, "refused"] if outcomes.count(2) else [7, "refused"], outcomes)
        with tenant_context(self.school):
            sittings = set(ExamSeat.objects.filter(room=self.room_big).values_list("sitting_id", flat=True))
            self.assertEqual(len(sittings), 1)

    def test_a_paper_and_a_seating_for_one_room_at_once(self):
        paper = self._body(self.math, self.section_c, DAY1, TEN, ELEVEN, self.room_big, exam=self.other_exam)
        for _ in range(3):  # run it a few times: either side may win, but never both
            with tenant_context(self.school):
                ExamSeat.objects.all().delete()
                ExamSchedule.objects.filter(examination=self.other_exam).delete()
            outcomes = self._race([
                lambda: allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])["students"],
                self._status(paper),
            ])
            self.assertIn(outcomes, ([7, 400], ["refused", 201]), outcomes)
            with tenant_context(self.school):
                seated = ExamSeat.objects.filter(room=self.room_big).exists()
                booked = ExamSchedule.objects.filter(examination=self.other_exam, room=self.room_big).exists()
                self.assertTrue(seated != booked, (seated, booked))

    def test_two_duty_allocations_for_one_person_at_once(self):
        with tenant_context(self.school):
            self._paper(self.math, self.section_c, DAY1, TEN, ELEVEN, exam=self.other_exam)
            clash = allocation.sync_sittings(self.other_exam)[0]
            allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])
            allocation.allocate_rooms(clash, room_ids=[self.room_small.id])
        one = [self.teachers[5].id]
        outcomes = self._race([
            lambda: len(allocation.allocate_invigilators(self.sitting1, per_room=1, staff_ids=one, avoid_own_class=False)),
            lambda: len(allocation.allocate_invigilators(clash, per_room=1, staff_ids=one, avoid_own_class=False)),
        ])
        self.assertEqual(sorted(outcomes, key=str), [1, "refused"], outcomes)
        with tenant_context(self.school):
            self.assertEqual(ExamInvigilation.objects.filter(staff_id=one[0]).count(), 1)


def _broken_audit(*args, **kwargs):
    """A real database failure inside the transaction (it aborts it), then the error, like a failed audit insert."""
    from django.db import DatabaseError

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1/0")
    except DatabaseError:
        raise
    raise DatabaseError("audit insert failed")


class AuditFailureRollsBackTests(SchedulingBase):
    """If the audit record cannot be written, the whole change rolls back and the caller is told (503)."""

    def _broken(self):
        return mock.patch("core.audit._write", side_effect=_broken_audit)

    def _snapshot(self):
        with tenant_context(self.school):
            return (
                sorted(ExamSchedule.objects.values_list("id", "section_id", "room_id", "date", "start_time", "end_time")),
                sorted(ExamSeat.objects.values_list("sitting_id", "student_id", "room_id", "seat_number")),
                sorted(ExamInvigilation.objects.values_list("sitting_id", "room_id", "staff_id", "role")),
            )

    def _assert_unavailable(self, response):
        self.assertEqual(response.status_code, 503, getattr(response, "data", response))
        self.assertEqual(response.data["code"], "audit_unavailable")

    def test_schedule_create(self):
        before = self._snapshot()
        with self._broken():
            self._assert_unavailable(self._create(self._body(self.english, self.section_c, room=self.room_small)))
        self.assertEqual(self._snapshot(), before)

    def test_schedule_update(self):
        before = self._snapshot()
        with self._broken():
            self._assert_unavailable(self._patch(self.paper_b2, {"room": str(self.room_small.id), "end_time": "11:00"}))
        self.assertEqual(self._snapshot(), before)

    def test_allocate_rooms(self):
        before = self._snapshot()
        with self._broken(), tenant_context(self.school):
            r = self._call(ExamSittingViewSet, {"post": "allocate_rooms"}, "post", self.owner, {}, pk=str(self.sitting1.pk))
        self._assert_unavailable(r)
        self.assertEqual(self._snapshot(), before)

    def test_move_seat(self):
        with tenant_context(self.school):
            allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])
        before = self._snapshot()
        with self._broken(), tenant_context(self.school):
            with self.assertRaises(AuditUnavailable):
                allocation.move_seat(self.sitting1, self.students_a[0].id, self.room_small.id, 1)
        self.assertEqual(self._snapshot(), before)

    def test_allocate_invigilators(self):
        with tenant_context(self.school):
            allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])
            allocation.allocate_invigilators(self.sitting1, per_room=1, avoid_own_class=False)
        before = self._snapshot()
        with self._broken(), tenant_context(self.school):
            with self.assertRaises(AuditUnavailable):
                allocation.allocate_invigilators(self.sitting1, per_room=2, avoid_own_class=False)
        self.assertEqual(self._snapshot(), before)  # the earlier duty is still there, unchanged

    def test_replace_invigilator(self):
        with tenant_context(self.school):
            allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])
            allocation.allocate_invigilators(self.sitting1, per_room=1, avoid_own_class=False)
            duty = ExamInvigilation.objects.get(sitting=self.sitting1)
            spare = next(t for t in self.teachers if t.id != duty.staff_id)
        before = self._snapshot()
        with self._broken(), tenant_context(self.school):
            with self.assertRaises(AuditUnavailable):
                allocation.replace_invigilator(duty, spare)
        self.assertEqual(self._snapshot(), before)
