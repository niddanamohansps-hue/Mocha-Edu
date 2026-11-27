"""Exam-hall attendance: the invigilator records who sat the paper, room by room.

Marking a student absent also records them as absent on the marks sheet, so the teacher entering marks does not have
to find out. It never overwrites real work: a student who already has a score, was recorded as medical, malpractice
or exempt, or whose paper is locked is reported back as a conflict and left as the marks sheet has them. Marking
someone present again undoes an absence the hall recorded. Nothing can be changed once results are published.

A student marked late sat the paper: the marks sheet treats them exactly like present (the sheet has no "late"), and
they count as an expected script. Late needs the time they arrived, a time of day in the school's timezone within the
sitting's start and end (both included); present and absent carry no time. There is no lateness cutoff.
"""
import re

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_time

from core.audit import log_action

from .marks import record_marks
from .models import ExamInvigilation, ExamMark, ExamMarkChange, ExamSeat, ExamSitting, Examination


HALL_ABSENT_REASON = "Marked absent in the exam hall"
_LOCAL_TIME = re.compile(r"\d{2}:\d{2}(:\d{2})?")  # HH:MM or HH:MM:SS, the school's local time


class HallError(Exception):
    """The request cannot be done. Nothing was changed."""


def may_mark(user, sitting, room, *, is_manager):
    """Whoever manages exam allocation, or a staff member on duty in this room for this sitting."""
    if is_manager:
        return True
    return ExamInvigilation.objects.filter(sitting=sitting, room=room, staff__profile__user_id=user.id).exists()


def room_attendance(sitting, room):
    seats = (
        ExamSeat.objects.filter(sitting=sitting, room=room)
        .select_related("student__profile", "schedule__subject", "schedule__section__level")
        .order_by("seat_number")
    )
    return {
        "sitting": {
            "id": sitting.id,
            "examination": sitting.examination.name,
            "date": sitting.date,
            "start_time": sitting.start_time,
            "end_time": sitting.end_time,
        },
        "room": {"id": room.id, "name": room.name},
        "rows": [
            {
                "student_id": s.student_id,
                "name": f"{s.student.profile.first_name} {s.student.profile.last_name}".strip(),
                "enrollment_id": s.student.enrollment_id,
                "class": f"{s.schedule.section.level.name} {s.schedule.section.name}",
                "subject": s.schedule.subject.name,
                "seat": s.seat_number,
                "status": s.hall_status,
                "arrival_time": s.hall_arrival_time,
            }
            for s in seats
        ],
    }


def _apply_to_marks(seat, absent, user_id):
    """Reflect one student's hall status on the marks sheet. Returns a conflict message, or None."""
    schedule = seat.schedule
    if schedule.is_locked:
        return "This paper is locked, so its marks sheet was not changed."
    mark = ExamMark.objects.filter(exam_schedule=schedule, student=seat.student).first()
    if absent:
        if mark is not None and (mark.marks_obtained is not None or mark.attendance not in ("present", "absent")):
            if mark.attendance == "absent":
                return None
            return "This student already has a score or a recorded status on the marks sheet, which was left as it is."
        record = {"student": str(seat.student_id), "attendance": "absent", "is_absent": True, "marks_obtained": None}
    else:
        if mark is None or mark.attendance != "absent":
            return None  # nothing the hall recorded needs undoing
        last = ExamMarkChange.objects.filter(mark=mark).order_by("-created_at").first()
        if last is None or last.reason != HALL_ABSENT_REASON:
            # The teacher recorded this absence, not the hall, so the hall does not overrule it.
            return "The marks sheet shows this student absent for another reason, which was left as it is."
        record = {"student": str(seat.student_id), "attendance": "present", "is_absent": False, "marks_obtained": None}
    record_marks(
        schedule, [record], entered_by=None, user_id=user_id, kind=ExamMarkChange.Kind.ENTRY,
        reason=HALL_ABSENT_REASON if absent else "Marked present in the exam hall",
    )
    return None


def _lock_sitting(sitting):
    """Take the sitting lock before touching its seats or reports - the protocol clear_seating and allocate_rooms
    follow too, so attendance or a report cannot slip in between their check and their delete."""
    from .allocation import AllocationError
    from .booking import lock_sitting

    try:
        return lock_sitting(sitting.pk)
    except AllocationError as exc:
        raise HallError(str(exc))


@transaction.atomic
def mark_attendance(sitting, room, records, *, user, request=None):
    if Examination.objects.filter(pk=sitting.examination_id, is_published=True).exists():
        raise HallError("The results are published, so attendance can no longer be changed.")
    if not records:
        raise HallError("Choose who was present and who was absent.")

    # Lock order (booking.py): the examination, then the sitting, then its seats. The examination comes first because
    # the marks write below locks it (FOR UPDATE, when marks approval is on); taking it here, in that same mode,
    # keeps hall marking from holding the sitting while waiting on the examination - the reverse of paper writes.
    exam = Examination.objects.select_for_update().only("is_published").get(pk=sitting.examination_id)
    if exam.is_published:  # re-read under the lock: a publish that committed while we waited is seen
        raise HallError("The results are published, so attendance can no longer be changed.")
    sitting = _lock_sitting(sitting)
    seats = {
        str(s.student_id): s
        for s in ExamSeat.objects.select_for_update(of=("self",)).select_related("schedule", "student__profile").filter(sitting=sitting, room=room)
    }
    if not seats:
        # Read after the sitting lock: a seating cleared or re-allocated meanwhile is seen here, never overwritten.
        raise HallError("Nobody is seated in this room for this sitting any more. Reload the seating plan.")
    parsed = []
    for record in records:
        student_id, status = str(record.get("student")), record.get("status")
        if status not in ExamSeat.HallStatus.values:
            raise HallError("Each student must be marked present, late or absent.")
        if student_id not in seats:
            raise HallError("A student in the list is not seated in this room for this sitting.")
        parsed.append((seats[student_id], status, _arrival_time(sitting, status, record.get("arrival_time"))))

    now = timezone.now()
    conflicts, absent_count, late_count = [], 0, 0
    for seat, status, arrival in parsed:
        seat.hall_status, seat.hall_arrival_time = status, arrival
        seat.hall_marked_by_user_id, seat.hall_marked_at = getattr(user, "id", None), now
        seat.save(update_fields=["hall_status", "hall_arrival_time", "hall_marked_by_user_id", "hall_marked_at"])
        absent_count += int(status == "absent")
        late_count += int(status == "late")
        problem = _apply_to_marks(seat, status == "absent", getattr(user, "id", None))
        if problem:
            conflicts.append(
                {
                    "student_id": seat.student_id,
                    "name": f"{seat.student.profile.first_name} {seat.student.profile.last_name}".strip(),
                    "problem": problem,
                }
            )
    log_action(
        request, "exam_hall_attendance_marked", "ExamSitting", str(sitting.id),
        {"room": str(room.id), "students": len(parsed), "absent": absent_count, "late": late_count},
    )
    return {"saved": len(parsed), "absent": absent_count, "late": late_count, "conflicts": conflicts}


def _arrival_time(sitting, status, value):
    """The arrival time to store for one record: required and within the sitting for late, empty for anything else."""
    if status != "late":
        if value not in (None, ""):
            raise HallError("An arrival time is recorded only for a student marked late.")
        return None
    if value in (None, ""):
        raise HallError("Enter the time each late student arrived.")
    # Only a plain local time is accepted: parse_time would quietly drop a timezone offset such as "+05:30".
    arrival = None
    if isinstance(value, str) and _LOCAL_TIME.fullmatch(value.strip()):
        try:
            arrival = parse_time(value.strip())
        except ValueError:
            arrival = None
    if arrival is None:
        raise HallError("Enter the arrival time as hours and minutes, for example 09:20.")
    if not sitting.start_time <= arrival <= sitting.end_time:
        raise HallError(
            f"The arrival time must be between {sitting.start_time:%H:%M} and {sitting.end_time:%H:%M}, "
            "when this sitting runs."
        )
    return arrival


# ---- the room report: scripts collected and incidents -----------------------------------------


def _counts(sitting, room):
    """``(seated, absent, late)`` for a room at a sitting, from the seating plan and the hall attendance. Late students
    sat the paper, so they are not taken off the scripts expected."""
    seats = ExamSeat.objects.filter(sitting=sitting, room=room)
    return seats.count(), seats.filter(hall_status="absent").count(), seats.filter(hall_status="late").count()


def room_report(sitting, room):
    """The report as it stands, with how many scripts were expected: everyone seated except those the hall marked
    absent (someone not yet marked, or marked late, is counted as having sat)."""
    from .models import ExamRoomReport

    seated, absent, late = _counts(sitting, room)
    expected = seated - absent
    report = ExamRoomReport.objects.filter(sitting=sitting, room=room).first()
    return {
        "seated": seated,
        "absent": absent,
        "late": late,
        "expected": expected,
        "submitted": report is not None,
        "scripts_collected": report.scripts_collected if report else None,
        "difference": (report.scripts_collected - expected) if report else None,
        "incidents": report.incidents if report else "",
        "submitted_by": report.submitted_by_name if report else "",
        "submitted_at": report.updated_at if report else None,
        # The handover state that freezes the report (BD9), or null while it can still be changed.
        "frozen_by_handover": _frozen_state(sitting, room),
    }


def _frozen_state(sitting, room):
    from .handover import room_report_frozen

    return room_report_frozen(sitting.pk, room.pk)


@transaction.atomic
def submit_room_report(sitting, room, *, scripts_collected, incidents, user, request=None):
    from .models import ExamRoomReport

    if Examination.objects.filter(pk=sitting.examination_id, is_published=True).exists():
        raise HallError("The results are published, so this report can no longer be changed.")
    # The sitting lock first: a report cannot be inserted between a clear's or re-allocation's check and its delete,
    # and the seat count below is read after any such change has committed.
    sitting = _lock_sitting(sitting)
    # BD9: once the room's scripts have been sent, the report is the record they were counted against. Read under the
    # sitting lock, which sending takes too, so a send and a report change never interleave.
    from .handover import room_report_frozen

    frozen = room_report_frozen(sitting.pk, room.pk)
    if frozen:
        raise HallError("The answer scripts of this room have been handed over to the Exam Cell, so the room report "
                        "is frozen and can no longer be changed.")
    try:
        scripts = int(scripts_collected)
    except (TypeError, ValueError):
        raise HallError("Enter the number of scripts collected.")
    seated, _, _ = _counts(sitting, room)
    if not seated:
        raise HallError("Nobody is seated in this room for this sitting.")
    if scripts < 0 or scripts > seated:
        raise HallError(f"The scripts collected must be between 0 and the {seated} students seated in this room.")

    ExamRoomReport.objects.update_or_create(
        sitting=sitting, room=room,
        defaults={
            "scripts_collected": scripts,
            "incidents": (incidents or "").strip(),
            "submitted_by_user_id": getattr(user, "id", None),
            "submitted_by_name": user.get_username() if getattr(user, "is_authenticated", False) else "",
        },
    )
    log_action(request, "exam_room_report_submitted", "ExamSitting", str(sitting.id),
               {"room": str(room.id), "scripts": scripts, "has_incidents": bool((incidents or "").strip())})
    return room_report(sitting, room)


def room_reports_overview(examination):
    """Every room of every sitting of an examination, with whether it has reported and whether its count matches."""
    from .models import ExamRoomReport

    rows = []
    for sitting in ExamSitting.objects.filter(examination=examination):
        # order_by() clears the model's default ordering, which would otherwise make distinct() return one row per seat
        for room_id in ExamSeat.objects.filter(sitting=sitting).order_by().values_list("room_id", flat=True).distinct():
            seats = ExamSeat.objects.filter(sitting=sitting, room_id=room_id)
            seated = seats.count()
            absent = seats.filter(hall_status="absent").count()
            late = seats.filter(hall_status="late").count()
            report = ExamRoomReport.objects.filter(sitting=sitting, room_id=room_id).select_related("room").first()
            room = report.room if report else seats.select_related("room").first().room
            expected = seated - absent
            rows.append(
                {
                    "sitting": sitting.id,
                    "room_id": room_id,
                    "room": room.name,
                    "date": sitting.date,
                    "start_time": sitting.start_time,
                    "end_time": sitting.end_time,
                    "seated": seated,
                    "absent": absent,
                    "late": late,
                    "expected": expected,
                    "submitted": report is not None,
                    "scripts_collected": report.scripts_collected if report else None,
                    "difference": (report.scripts_collected - expected) if report else None,
                    "has_incidents": bool(report and report.incidents),
                    "incidents": report.incidents if report else "",
                }
            )
    rows.sort(key=lambda r: (r["date"], r["start_time"], r["room"]))
    return rows
