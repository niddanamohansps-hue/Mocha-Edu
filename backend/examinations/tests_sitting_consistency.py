"""Group 1.1: sittings kept in step with papers, safe sync, and paper writes that cannot slip past a publish."""
import datetime
import threading
import time
import uuid
from unittest import mock

from django.db import connection
from django_tenants.utils import tenant_context

from core.models import AuditLog
from organizations.models import Domain, Organization

from . import allocation, booking
from .allocation import AllocationError
from .allocation_views import ExamSittingViewSet
from .booking import AuditUnavailable
from .models import ExamInvigilation, ExamMark, ExamSchedule, ExamSeat, ExamSitting, Examination
from .services import publish_examination
from .tests_allocation import DAY1, DAY2, NINE, NOON
from .tests_scheduling import ELEVEN, TEN, THREE_PM, TWO_PM, SchedulingBase, _broken_audit
from .views import ExamScheduleViewSet

ONE_PM, HALF_TWELVE, HALF_ONE = datetime.time(13, 0), datetime.time(12, 30), datetime.time(13, 30)
HOLD = 2.0  # seconds a transaction keeps its lock in the ordering tests


class ConsistencyBase(SchedulingBase):
    def setUp(self):
        super().setUp()
        with tenant_context(self.school):  # the fixture's own sync is audited too; tests count only their own rows
            self._audits_before = set(AuditLog.objects.values_list("id", flat=True))

    def _delete(self, schedule):
        with tenant_context(self.school):
            return self._call(ExamScheduleViewSet, {"delete": "destroy"}, "delete", self.owner, pk=schedule.pk)

    def _sync_view(self, exam=None):
        with tenant_context(self.school):
            return self._call(ExamSittingViewSet, {"post": "sync"}, "post", self.owner,
                              {"examination": str((exam or self.exam).pk)})

    def _broken(self):
        return mock.patch("core.audit._write", side_effect=_broken_audit)

    def _sittings(self, exam=None):
        with tenant_context(self.school):
            return sorted((s.date, s.start_time, s.end_time)
                          for s in ExamSitting.objects.filter(examination=exam or self.exam))

    def _audits(self, action):
        with tenant_context(self.school):
            return list(AuditLog.objects.filter(action=action).exclude(id__in=self._audits_before)
                        .order_by("created_at"))

    def _state(self):
        with tenant_context(self.school):
            return (
                sorted(ExamSchedule.objects.values_list("id", "date", "start_time", "end_time", "room_id")),
                sorted(ExamSitting.objects.values_list("id", "date", "start_time", "end_time")),
                sorted(ExamSeat.objects.values_list("sitting_id", "student_id", "room_id", "seat_number", "hall_status")),
                sorted(ExamInvigilation.objects.values_list("sitting_id", "room_id", "staff_id")),
            )

    def _seat_sitting(self, sitting, rooms=None, duties=False):
        with tenant_context(self.school):
            allocation.allocate_rooms(sitting, room_ids=rooms)
            if duties:
                allocation.allocate_invigilators(sitting, per_room=1, avoid_own_class=False)

    def _assert_seats_match_sittings(self):
        """Every seat sits in the sitting of its own paper: same examination, date and start time."""
        with tenant_context(self.school):
            for seat in ExamSeat.objects.select_related("sitting", "schedule"):
                self.assertEqual(
                    (seat.sitting.examination_id, seat.sitting.date, seat.sitting.start_time),
                    (seat.schedule.examination_id, seat.schedule.date, seat.schedule.start_time))
            for sitting in ExamSitting.objects.all():
                ends = list(ExamSchedule.objects.filter(examination_id=sitting.examination_id, date=sitting.date,
                                                        start_time=sitting.start_time).values_list("end_time", flat=True))
                self.assertTrue(ends, f"sitting {sitting} has no papers")
                self.assertEqual(sitting.end_time, max(ends))

    def _in_thread(self, fn):
        """Run fn on its own database connection inside the school; returns (thread, box) with box['out']."""
        box = {}

        def run():
            try:
                with tenant_context(self.school):
                    box["out"] = fn()
            except Exception as exc:  # noqa: BLE001 - recorded, asserted by the test
                box["out"] = exc
            finally:
                connection.close()

        thread = threading.Thread(target=run)
        thread.start()
        return thread, box


# --- A. sync -----------------------------------------------------------------------------------------------------


class SyncTests(ConsistencyBase):
    def test_sync_is_idempotent_and_audits_only_real_changes(self):
        before = self._sittings()
        self.assertEqual(self._sync_view().status_code, 200)
        self.assertEqual(self._sittings(), before)
        self.assertEqual(self._audits("exam_sittings_synced"), [])  # nothing changed, nothing recorded
        with tenant_context(self.school):  # data changed behind the API's back (e.g. an old edit before this fix)
            ExamSchedule.objects.filter(pk=self.paper_a.pk).update(end_time=ONE_PM)
        r = self._sync_view()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self._sittings(), [(DAY1, NINE, ONE_PM), (DAY2, NINE, NOON)])
        [audit] = self._audits("exam_sittings_synced")
        self.assertEqual(audit.changes["updated"][0]["end_time"], ["12:00", "13:00"])
        self.assertEqual(self._sync_view().status_code, 200)
        self.assertEqual(len(self._audits("exam_sittings_synced")), 1)

    def test_sync_creates_a_missing_sitting_and_removes_an_empty_one_with_its_duties(self):
        self._seat_sitting(self.sitting2, duties=True)
        with tenant_context(self.school):
            self.assertTrue(ExamInvigilation.objects.filter(sitting=self.sitting2).exists())
            self.paper_b2.delete()  # its seats go with it (ORM, outside the API)
            ExamSitting.objects.filter(pk=self.sitting1.pk).delete()  # a sitting missing for papers that exist
        r = self._sync_view()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self._sittings(), [(DAY1, NINE, NOON)])
        with tenant_context(self.school):
            self.assertFalse(ExamInvigilation.objects.exists())
        [audit] = self._audits("exam_sittings_synced")
        self.assertEqual(len(audit.changes["created"]), 1)
        self.assertEqual(audit.changes["deleted"][0]["duties_removed"], 1)

    def test_sync_never_drops_a_sitting_that_still_has_seats(self):
        self._seat_sitting(self.sitting1)
        with tenant_context(self.school):  # seated papers moved behind the API's back
            ExamSchedule.objects.filter(pk__in=[self.paper_a.pk, self.paper_b.pk]).update(start_time=TEN)
        before = self._state()
        r = self._sync_view()
        self.assertEqual(r.status_code, 400)
        self.assertIn("Clear this sitting's seating first", str(r.data))
        self.assertEqual(self._state(), before)  # no 10:00 sitting was half-created

    def test_a_failed_sync_audit_rolls_everything_back(self):
        with tenant_context(self.school):
            ExamSchedule.objects.filter(pk=self.paper_a.pk).update(end_time=ONE_PM)
            ExamSitting.objects.filter(pk=self.sitting2.pk).delete()
        before = self._state()
        with self._broken(), tenant_context(self.school):
            with self.assertRaises(AuditUnavailable):
                allocation.sync_sittings(self.exam)
        self.assertEqual(self._state(), before)

    def test_sync_still_runs_on_a_published_examination(self):
        with tenant_context(self.school):
            Examination.objects.filter(pk=self.exam.pk).update(is_published=True)
            ExamSchedule.objects.filter(pk=self.paper_a.pk).update(end_time=ONE_PM)
        self.assertEqual(self._sync_view().status_code, 200)
        self.assertEqual(self._sittings()[0], (DAY1, NINE, ONE_PM))

    def test_two_syncs_at_once_make_one_sitting_and_no_error(self):
        with tenant_context(self.school):  # papers whose sitting does not exist yet
            self._paper(self.math, self.section_c, DAY2, TWO_PM, THREE_PM)
            self._paper(self.english, self.section_c, DAY1, TWO_PM, THREE_PM)
        exam = self.exam
        outcomes = self._race([lambda: len(allocation.sync_sittings(exam)), lambda: len(allocation.sync_sittings(exam))])
        self.assertEqual(outcomes, [4, 4])
        self.assertEqual(len(self._sittings()), 4)
        self.assertEqual(len(self._audits("exam_sittings_synced")), 1)  # the second found nothing to do
        self._assert_seats_match_sittings()


# --- B. paper times ----------------------------------------------------------------------------------------------


class PaperTimeTests(ConsistencyBase):
    def test_a_new_paper_gets_its_sitting_at_once(self):
        r = self._create(self._body(self.math, self.section_c, DAY2, TWO_PM, THREE_PM))
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIn((DAY2, TWO_PM, THREE_PM), self._sittings())
        [audit] = self._audits("exam_schedule_created")
        self.assertEqual(len(audit.changes["sittings"]["created"]), 1)
        self._assert_seats_match_sittings()

    def test_end_time_stretches_and_shrinks_to_the_latest_remaining_paper(self):
        self.assertEqual(self._patch(self.paper_a, {"end_time": "13:00"}).status_code, 200)
        self.assertIn((DAY1, NINE, ONE_PM), self._sittings())
        self.assertEqual(self._patch(self.paper_a, {"end_time": "11:00"}).status_code, 200)
        self.assertIn((DAY1, NINE, NOON), self._sittings())  # paper B still ends at 12:00
        self._assert_seats_match_sittings()

    def test_start_time_change_moves_an_unseated_paper_to_its_new_sitting(self):
        r = self._patch(self.paper_b2, {"start_time": "10:00"})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self._sittings(), [(DAY1, NINE, NOON), (DAY2, TEN, NOON)])  # the empty 09:00 one is gone
        self._assert_seats_match_sittings()

    def test_date_change_moves_an_unseated_paper_to_its_new_sitting(self):
        r = self._patch(self.paper_b2, {"date": str(DAY1), "start_time": "13:00", "end_time": "14:00"})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self._sittings(), [(DAY1, NINE, NOON), (DAY1, ONE_PM, TWO_PM)])
        self._assert_seats_match_sittings()

    def test_a_seated_paper_keeps_its_date_and_start_time(self):
        self._seat_sitting(self.sitting1)
        before = self._state()
        for body in ({"start_time": "10:00"}, {"date": str(DAY2), "start_time": "13:00", "end_time": "14:00"}):
            r = self._patch(self.paper_a, body)
            self.assertEqual(r.status_code, 400)
            self.assertEqual(str(r.data["non_field_errors"][0]), "Clear this sitting's seating first.")
        self.assertEqual(self._state(), before)

    def test_a_seated_paper_may_end_later_while_its_rooms_stay_free(self):
        self._seat_sitting(self.sitting1, rooms=[self.room_big.id])
        r = self._patch(self.paper_a, {"end_time": "13:00"})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIn((DAY1, NINE, ONE_PM), self._sittings())
        with tenant_context(self.school):
            self.assertEqual(ExamSeat.objects.filter(sitting=self.sitting1).count(), 7)
        self._assert_seats_match_sittings()

    def test_ending_later_is_refused_when_a_seated_room_is_booked_after(self):
        self._seat_sitting(self.sitting1, rooms=[self.room_big.id])
        with tenant_context(self.school):  # another exam takes the Hall from 12:30
            p = self._paper(self.math, self.section_c, DAY1, HALF_TWELVE, HALF_ONE, exam=self.other_exam)
            ExamSchedule.objects.filter(pk=p.pk).update(room=self.room_big)
        before = self._state()
        r = self._patch(self.paper_a, {"end_time": "13:00"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("another exam's room booking", str(r.data))
        self.assertEqual(self._state(), before)

    def test_ending_later_is_refused_when_an_invigilator_is_on_duty_after(self):
        self._seat_sitting(self.sitting1, rooms=[self.room_big.id], duties=True)
        with tenant_context(self.school):
            duty = ExamInvigilation.objects.get(sitting=self.sitting1)
            self._paper(self.math, self.section_c, DAY1, HALF_TWELVE, HALF_ONE, exam=self.other_exam)
            other = allocation.sync_sittings(self.other_exam)[0]
            ExamInvigilation.objects.create(sitting=other, room=self.room_small, staff_id=duty.staff_id)
        before = self._state()
        r = self._patch(self.paper_a, {"end_time": "13:00"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("invigilator", str(r.data))
        self.assertEqual(self._state(), before)

    def test_a_time_change_is_checked_against_the_room_calendar(self):
        self.assertEqual(self._patch(self.paper_b2, {"room": str(self.room_small.id)}).status_code, 200)
        r = self._create(self._body(self.math, self.section_c, DAY2, ONE_PM, TWO_PM, self.room_small, exam=self.other_exam))
        self.assertEqual(r.status_code, 201, r.data)
        r = self._patch(self.paper_b2, {"end_time": "13:30"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(str(r.data["room"][0]), "This room is already booked for another exam at this time.")
        self.assertIn((DAY2, NINE, NOON), self._sittings())

    def test_deleting_a_sittings_last_paper_removes_the_sitting_and_its_duties_on_record(self):
        self._seat_sitting(self.sitting2, duties=True)
        r = self._delete(self.paper_b2)
        self.assertEqual(r.status_code, 204, getattr(r, "data", None))
        self.assertEqual(self._sittings(), [(DAY1, NINE, NOON)])
        with tenant_context(self.school):
            self.assertFalse(ExamInvigilation.objects.filter(sitting_id=self.sitting2.pk).exists())
            self.assertFalse(ExamSeat.objects.filter(sitting_id=self.sitting2.pk).exists())
        [audit] = self._audits("exam_schedule_deleted")
        self.assertEqual(audit.changes["seats_removed"], 3)
        self.assertEqual(audit.changes["sittings"]["deleted"][0]["duties_removed"], 1)

    def test_a_paper_with_hall_attendance_cannot_be_deleted(self):
        self._seat_sitting(self.sitting2)
        with tenant_context(self.school):
            ExamSeat.objects.filter(schedule=self.paper_b2).update(hall_status="present")
        before = self._state()
        r = self._delete(self.paper_b2)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Attendance has been recorded", str(r.data))
        self.assertEqual(self._state(), before)

    def test_a_failed_delete_audit_rolls_back_paper_sitting_seats_and_duties(self):
        self._seat_sitting(self.sitting2, duties=True)
        before = self._state()
        with self._broken():
            r = self._delete(self.paper_b2)
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.data["code"], "audit_unavailable")
        self.assertEqual(self._state(), before)

    def test_a_failed_update_audit_rolls_back_the_sitting_change_too(self):
        before = self._state()
        with self._broken():
            r = self._patch(self.paper_a, {"end_time": "13:00"})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self._state(), before)

    def test_a_time_change_racing_a_seating_of_its_sitting(self):
        paper, sitting = self.paper_a, self.sitting1
        outcomes = self._race([
            lambda: self._patch(paper, {"start_time": "10:00"}).status_code,
            lambda: allocation.allocate_rooms(sitting)["students"],
        ])
        self.assertNotIn(None, outcomes)
        self.assertFalse(any(isinstance(o, str) and o.startswith("crash") for o in outcomes), outcomes)
        # Either the move went first (200; the seating then seats paper B's 3) or the seating did (move refused).
        self.assertIn(outcomes, ([200, 3], [400, 7]))
        self._assert_seats_match_sittings()

    def test_a_delete_racing_a_seating_of_its_sitting_neither_deadlocks_nor_strands_seats(self):
        paper, sitting = self.paper_b2, self.sitting2
        outcomes = self._race([
            lambda: self._delete(paper).status_code,
            lambda: allocation.allocate_rooms(sitting)["students"],
        ])
        self.assertFalse(any(isinstance(o, str) and o.startswith("crash") for o in outcomes), outcomes)
        self.assertEqual(outcomes[0], 204)
        # The seating went first (3 seated, then removed with the paper) or found its sitting already gone.
        self.assertIn(outcomes[1], (3, "refused"))
        self.assertEqual(self._sittings(), [(DAY1, NINE, NOON)])
        with tenant_context(self.school):
            self.assertFalse(ExamSeat.objects.filter(sitting_id=sitting.pk).exists())
        self._assert_seats_match_sittings()


# --- C. publication --------------------------------------------------------------------------------------------


class PublicationBase(ConsistencyBase):
    def setUp(self):
        super().setUp()
        with tenant_context(self.school):  # one mark, so the examination can be published (with a stated reason)
            ExamMark.objects.create(exam_schedule=self.paper_a, student=self.students_a[0], marks_obtained=50)

    def _publish(self, hold=0.0, locked=None):
        def on_published(exam, count):
            if locked is not None:
                locked.set()
            time.sleep(hold)  # still inside the publish transaction, holding the examination lock

        return publish_examination(Examination.objects.get(pk=self.exam.pk), incomplete_reason="test",
                                   on_published=on_published)

    def _published_at(self):
        with tenant_context(self.school):
            return Examination.objects.get(pk=self.exam.pk).published_at

    def _while_publishing(self, write):
        """Start a publish that holds its lock for HOLD seconds, then run write() in this thread meanwhile."""
        locked = threading.Event()
        thread, box = self._in_thread(lambda: self._publish(HOLD, locked))
        self.assertTrue(locked.wait(30), "publish never took its lock")
        started = time.monotonic()
        response = write()
        waited = time.monotonic() - started
        thread.join(60)
        self.assertIsInstance(box.get("out"), Examination, box.get("out"))
        return response, waited

class PublicationRaceTests(PublicationBase):
    def test_papers_can_change_before_publication_and_not_after(self):
        self.assertEqual(self._create(self._body(self.math, self.section_c, DAY2, TWO_PM, THREE_PM)).status_code, 201)
        with tenant_context(self.school):
            self._publish()
        before = self._state()
        r = self._create(self._body(self.english, self.section_c, DAY2, TEN, ELEVEN))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self._patch(self.paper_b2, {"end_time": "11:00"}).status_code, 400)
        self.assertEqual(self._delete(self.paper_b2).status_code, 400)
        self.assertEqual(self._state(), before)
        # Only this examination is frozen: another one's papers still change.
        r = self._create(self._body(self.english, self.section_c, DAY2, TEN, ELEVEN, exam=self.other_exam))
        self.assertEqual(r.status_code, 201, r.data)

    def test_a_create_during_publication_waits_and_is_refused(self):
        r, waited = self._while_publishing(lambda: self._create(self._body(self.math, self.section_c, DAY2, TWO_PM, THREE_PM)))
        self.assertGreater(waited, HOLD / 2)  # it waited for the publish lock instead of passing a stale check
        self.assertEqual(r.status_code, 400, r.data)
        self.assertIn("already published", str(r.data))
        with tenant_context(self.school):
            self.assertFalse(ExamSchedule.objects.filter(section=self.section_c, examination=self.exam).exists())

    def test_an_update_during_publication_waits_and_is_refused(self):
        before = self._state()
        r, waited = self._while_publishing(lambda: self._patch(self.paper_b2, {"end_time": "11:00"}))
        self.assertGreater(waited, HOLD / 2)
        self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(self._state(), before)

    def test_a_delete_during_publication_waits_and_is_refused(self):
        before = self._state()
        r, waited = self._while_publishing(lambda: self._delete(self.paper_b2))
        self.assertGreater(waited, HOLD / 2)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self._state(), before)

    def test_a_publish_during_a_paper_write_waits_for_it(self):
        locked, original = threading.Event(), booking.audit_required

        def slow_audit(*args, **kwargs):
            out = original(*args, **kwargs)
            locked.set()
            time.sleep(HOLD)  # the paper write still holds the examination lock
            return out

        with mock.patch.object(booking, "audit_required", side_effect=slow_audit):
            thread, box = self._in_thread(
                lambda: self._call(ExamScheduleViewSet, {"post": "create"}, "post", self.owner,
                                   self._body(self.math, self.section_c, DAY2, TWO_PM, THREE_PM)))
            self.assertTrue(locked.wait(30), "the paper write never reached its audit")
            started = time.monotonic()
            with tenant_context(self.school):
                self._publish()
            waited = time.monotonic() - started
            thread.join(60)
        self.assertEqual(box["out"].status_code, 201, box["out"])
        self.assertGreater(waited, HOLD / 2)
        with tenant_context(self.school):
            paper = ExamSchedule.objects.get(pk=box["out"].data["id"])
        self.assertLess(paper.created_at, self._published_at())  # the publish saw the finished paper set

    def test_writes_need_permission_and_another_school_is_not_blocked(self):
        with tenant_context(self.school):
            from django.contrib.auth import get_user_model
            from roles.models import Role, UserRole

            nobody = get_user_model().objects.create_user(username=f"nobody_{uuid.uuid4().hex[:6]}@s.com",
                                                          password="Password123!")
            UserRole.objects.create(user=nobody, role=Role.objects.create(name="No perms", slug="no-perms",
                                                                          is_system_role=False))
            before = self._state()
            for call in (lambda: self._call(ExamScheduleViewSet, {"delete": "destroy"}, "delete", nobody,
                                            pk=self.paper_b2.pk),
                         lambda: self._call(ExamScheduleViewSet, {"patch": "partial_update"}, "patch", nobody,
                                            {"end_time": "11:00"}, pk=self.paper_b2.pk),
                         lambda: self._call(ExamSittingViewSet, {"post": "sync"}, "post", nobody,
                                            {"examination": str(self.exam.pk)})):
                self.assertEqual(call().status_code, 403)
        self.assertEqual(self._state(), before)
        # A second school with the same layout: holding this school's examination lock does not touch it.
        suffix = uuid.uuid4().hex[:8]
        connection.set_schema_to_public()
        school2 = Organization.objects.create(schema_name=f"alloc2_{suffix}", name="Second School")
        Domain.objects.create(domain=f"alloc2-{suffix}.localhost", tenant=school2, is_primary=True)
        try:
            with tenant_context(school2):
                exam2 = Examination.objects.create(academic_year="2026", name="Term 1", exam_type=self._type2(),
                                                   start_date=DAY1, end_date=DAY2)
            locked = threading.Event()
            thread, box = self._in_thread(lambda: self._publish(HOLD, locked))
            self.assertTrue(locked.wait(30))
            started = time.monotonic()
            with tenant_context(school2):
                self.assertEqual(allocation.sync_sittings(exam2), [])
                self.assertFalse(Examination.objects.filter(is_published=True).exists())
            self.assertLess(time.monotonic() - started, HOLD / 2)
            thread.join(60)
        finally:
            connection.set_schema_to_public()
            school2.delete(force_drop=True)

    def _type2(self):
        from .models import ExamType

        return ExamType.objects.create(name="Term", order=1)


# --- Group 1.1 gap closure: the orderings not covered above ------------------------------------------------------


def _held(original, holder, ready):
    """Wrap a function so that, only in the thread named ``holder``, it signals ``ready`` and then sleeps HOLD seconds
    after running - inside its transaction, still holding every lock taken so far. Other threads run it untouched."""
    def wrapper(*args, **kwargs):
        out = original(*args, **kwargs)
        if threading.current_thread().name == holder:
            ready.set()
            time.sleep(HOLD)
        return out
    return wrapper


def _run_named(school, fn, box, name):
    """Start fn in a thread with that name, on its own database connection, inside the school."""
    def run():
        try:
            with tenant_context(school):
                box["out"] = fn()
        except Exception as exc:  # noqa: BLE001 - recorded, asserted by the test
            box["out"] = exc
        finally:
            connection.close()

    thread = threading.Thread(target=run, name=name)
    thread.start()
    return thread


class SyncVersusPaperUpdateTests(ConsistencyBase):
    """sync_sittings and a paper-time update of the same examination coordinate through the Examination row lock:
    whichever gets it first finishes, the other waits and then works on the committed state."""

    def setUp(self):
        super().setUp()
        self._seat_sitting(self.sitting1, rooms=[self.room_big.id], duties=True)
        with tenant_context(self.school):
            # Real work for the sync: the DAY1 09:00 sitting is stale (a paper end changed outside the API).
            ExamSchedule.objects.filter(pk=self.paper_b.pk).update(end_time=HALF_TWELVE)
            self.seats_before = sorted(ExamSeat.objects.values_list("sitting_id", "student_id", "room_id", "seat_number"))
            self.duties_before = sorted(ExamInvigilation.objects.values_list("sitting_id", "room_id", "staff_id"))

    def _run(self, first):
        """``first`` ('sync' or 'update') takes the examination lock and holds it; the other starts meanwhile."""
        ready = threading.Event()
        exam_id, paper_id, owner = self.exam.pk, self.paper_b2.pk, self.owner

        def sync():
            return allocation.sync_sittings(Examination.objects.get(pk=exam_id))

        def update():
            return self._call(ExamScheduleViewSet, {"patch": "partial_update"}, "patch", owner,
                              {"start_time": "10:00", "end_time": "12:30"}, pk=paper_id)

        # Both paths call booking.refresh_sittings under the examination lock; only the first thread holds there.
        box_first, box_second = {}, {}
        with mock.patch.object(booking, "refresh_sittings", _held(booking.refresh_sittings, "first", ready)):
            t1 = _run_named(self.school, sync if first == "sync" else update, box_first, "first")
            self.assertTrue(ready.wait(30), "the first operation never took the examination lock")
            started = time.monotonic()
            t2 = _run_named(self.school, update if first == "sync" else sync, box_second, "second")
            t2.join(60)
            waited = time.monotonic() - started
            t1.join(60)
        return box_first["out"], box_second["out"], waited

    def _assert_final_state(self, update_response):
        self.assertEqual(update_response.status_code, 200, getattr(update_response, "data", update_response))
        # Sittings are exactly what the final papers say: nothing stale left, nothing missing.
        self.assertEqual(self._sittings(), [(DAY1, NINE, HALF_TWELVE), (DAY2, TEN, HALF_TWELVE)])
        self._assert_seats_match_sittings()
        with tenant_context(self.school):
            self.assertEqual(sorted(ExamSeat.objects.values_list("sitting_id", "student_id", "room_id", "seat_number")),
                             self.seats_before)
            self.assertEqual(sorted(ExamInvigilation.objects.values_list("sitting_id", "room_id", "staff_id")),
                             self.duties_before)

    def test_sync_first_then_paper_update(self):
        sync_out, update_out, waited = self._run("sync")
        self.assertIsInstance(sync_out, list, sync_out)
        self.assertGreater(waited, HOLD / 2)  # the update waited for the sync's examination lock
        self._assert_final_state(update_out)

    def test_paper_update_first_then_sync(self):
        update_out, sync_out, waited = self._run("update")
        self.assertIsInstance(sync_out, list, sync_out)
        self.assertGreater(waited, HOLD / 2)  # the sync waited for the update's examination lock
        # The sync ran on the committed update: it returns the moved sitting, not the old 09:00 one.
        self.assertEqual(sorted((s.date, s.start_time, s.end_time) for s in sync_out),
                         [(DAY1, NINE, HALF_TWELVE), (DAY2, TEN, HALF_TWELVE)])
        self._assert_final_state(update_out)


class PaperWriteBeforePublicationTests(PublicationBase):
    """A paper update or delete that already holds the examination lock: publication waits for it to commit and
    then publishes from the committed paper set."""

    def _write_then_publish(self, write):
        ready, box = threading.Event(), {}
        # The write holds after its audit record, at the very end of its transaction, with every lock still held.
        with mock.patch.object(booking, "audit_required", _held(booking.audit_required, "writer", ready)):
            thread = _run_named(self.school, write, box, "writer")
            self.assertTrue(ready.wait(30), "the paper write never reached its audit")
            self.mid_write_state = self._state()  # read from this connection while the write is uncommitted
            started = time.monotonic()
            with tenant_context(self.school):
                published = self._publish()
            waited = time.monotonic() - started
            thread.join(60)
        return box["out"], published, waited

    def test_publication_waits_for_an_update_and_publishes_its_committed_marks(self):
        before = self._state()
        paper_id, owner = self.paper_a.pk, self.owner
        response, published, waited = self._write_then_publish(lambda: self._call(
            ExamScheduleViewSet, {"patch": "partial_update"}, "patch", owner,
            {"max_marks": "50", "pass_marks": "20", "end_time": "11:00"}, pk=paper_id))
        self.assertEqual(response.status_code, 200, getattr(response, "data", response))
        self.assertEqual(self.mid_write_state, before)  # nothing of the update was visible before it committed
        self.assertGreater(waited, HOLD / 2)
        self.assertTrue(published.is_published)
        with tenant_context(self.school):
            from .models import ExamResult

            result = ExamResult.objects.get(examination=self.exam, student=self.students_a[0])
            # 50 out of the updated 50, not out of the old 100: the publish used the committed paper.
            self.assertEqual(result.total_max_marks, 50)
            self.assertEqual(result.total_marks_obtained, 50)
            self.assertLess(AuditLog.objects.get(action="exam_schedule_updated").created_at,
                            Examination.objects.get(pk=self.exam.pk).published_at)
        self.assertIn((DAY1, NINE, NOON), self._sittings())  # paper B still ends at 12:00

    def test_publication_waits_for_a_delete_and_publishes_the_remaining_papers(self):
        self._seat_sitting(self.sitting1, rooms=[self.room_big.id], duties=True)
        self._seat_sitting(self.sitting2, duties=True)
        with tenant_context(self.school):
            ExamSeat.objects.filter(sitting=self.sitting1, student=self.students_a[0]).update(hall_status="present")
            keep_seats = sorted(ExamSeat.objects.filter(sitting=self.sitting1)
                                .values_list("student_id", "room_id", "seat_number", "hall_status"))
            keep_duties = sorted(ExamInvigilation.objects.filter(sitting=self.sitting1).values_list("room_id", "staff_id"))
        before = self._state()
        paper_id, owner = self.paper_b2.pk, self.owner
        response, published, waited = self._write_then_publish(lambda: self._call(
            ExamScheduleViewSet, {"delete": "destroy"}, "delete", owner, pk=paper_id))
        self.assertEqual(response.status_code, 204, getattr(response, "data", response))
        self.assertEqual(self.mid_write_state, before)  # no partial delete was visible
        self.assertGreater(waited, HOLD / 2)
        # The publish saw the remaining set: the deleted paper is not among the papers it reported on.
        reported = {g["schedule"] for g in published.completeness_report["gaps"]}
        self.assertNotIn(str(self.paper_b2.pk), reported)
        self.assertIn(str(self.paper_b.pk), reported)  # still there, still without marks
        with tenant_context(self.school):
            self.assertFalse(ExamSchedule.objects.filter(pk=self.paper_b2.pk).exists())
            self.assertFalse(ExamSitting.objects.filter(pk=self.sitting2.pk).exists())
            self.assertFalse(ExamSeat.objects.filter(sitting_id=self.sitting2.pk).exists())
            self.assertFalse(ExamInvigilation.objects.filter(sitting_id=self.sitting2.pk).exists())
            # The other sitting's seats, attendance and duties are untouched.
            self.assertEqual(sorted(ExamSeat.objects.filter(sitting=self.sitting1)
                                    .values_list("student_id", "room_id", "seat_number", "hall_status")), keep_seats)
            self.assertEqual(sorted(ExamInvigilation.objects.filter(sitting=self.sitting1)
                                    .values_list("room_id", "staff_id")), keep_duties)
            audit = AuditLog.objects.get(action="exam_schedule_deleted")
            self.assertEqual(audit.changes["seats_removed"], 3)
            self.assertEqual(audit.changes["sittings"]["deleted"][0]["duties_removed"], 1)
            self.assertLess(audit.created_at, Examination.objects.get(pk=self.exam.pk).published_at)
