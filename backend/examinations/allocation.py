"""Exam-day logistics: which room each student sits in, and which staff invigilate each room.

A *sitting* is every paper of one examination that starts at the same date and time (several classes usually sit
together). Seats are allocated per sitting: students of all its papers are interleaved so neighbours are from
different papers where possible, then placed in rooms. Invigilators are then chosen for the rooms in use.

Students have no roll number in this system, so within a paper they are ordered by enrollment id.
"""
import uuid
from collections import defaultdict

from django.db import transaction

from . import booking
from .models import ExamInvigilation, ExamSchedule, ExamSeat, ExamSitting


class AllocationError(Exception):
    """The request cannot be satisfied (not enough seats or staff, a clash). Nothing was changed."""


# --- sittings --------------------------------------------------------------------------------


@transaction.atomic
def sync_sittings(examination, request=None):
    """Make the sittings match the examination's papers: one per distinct (date, start time), spanning the latest
    end time among its papers. A sitting left with no papers is removed along with its invigilator duties; one that
    still holds seats is never removed (AllocationError). Paper writes keep sittings in step themselves, so this is
    a repair: running it again changes nothing. Allowed on a published examination (approved: unchanged).

    Locks the examination first (the same lock paper writes take), so two syncs, or a sync and a paper write, run
    one after the other, then the exam's sittings and what they depend on. Changes are audited (required); if the
    record cannot be written, nothing is changed."""
    booking.lock_examinations([examination.pk], refuse_published=False)
    keys = {(examination.pk, d, s) for d, s in
            ExamSchedule.objects.filter(examination=examination).values_list("date", "start_time")}
    keys |= {(examination.pk, d, s) for d, s in
             ExamSitting.objects.filter(examination=examination).values_list("date", "start_time")}
    sittings = booking.lock_sittings_for_keys(keys)
    rooms, staff = booking.dependents_of(sittings)
    booking.lock_rooms(rooms)
    booking.lock_staff(staff)
    try:
        changes = booking.refresh_sittings(keys)
    except booking.SittingConflict as exc:
        raise AllocationError(str(exc))
    if any(changes.values()):
        booking.audit_required(request, "exam_sittings_synced", "Examination", str(examination.pk), changes)
    return list(ExamSitting.objects.filter(examination=examination))


def sitting_schedules(sitting):
    return list(
        ExamSchedule.objects.filter(examination=sitting.examination, date=sitting.date, start_time=sitting.start_time)
        .select_related("subject", "section__level")
        .order_by("section__level__name", "section__name", "subject__name")
    )


def _roster(section_id):
    from students.models import Student

    return list(
        Student.objects.filter(
            enrollments__section_id=section_id, enrollments__is_current=True, status="active"
        )
        .select_related("profile")
        .order_by("enrollment_id")
        .distinct()
    )


def sitting_roster(sitting):
    """``[(student, schedule)]`` for everyone sitting this sitting, in a stable order."""
    pairs, seen = [], {}
    for schedule in sitting_schedules(sitting):
        for student in _roster(schedule.section_id):
            if student.id in seen:
                raise AllocationError(
                    f"{student.profile.first_name} {student.profile.last_name} is in two papers at the same time "
                    f"({seen[student.id]} and {schedule.subject.name}); fix the exam schedule first."
                )
            seen[student.id] = schedule.subject.name
            pairs.append((student, schedule))
    return pairs


def _overlapping(sitting):
    """Other sittings (any examination) on the same day whose time overlaps this one."""
    return ExamSitting.objects.filter(
        date=sitting.date, start_time__lt=sitting.end_time, end_time__gt=sitting.start_time
    ).exclude(pk=sitting.pk)


# --- rooms -----------------------------------------------------------------------------------


def _interleave(groups):
    """Round-robin across the papers, so neighbouring seats are from different papers while more than one paper
    still has students. Each group is a list; larger groups go first so the tail is as short as possible."""
    queues = [list(g) for g in sorted(groups, key=len, reverse=True) if g]
    out = []
    while queues:
        for queue in list(queues):
            out.append(queue.pop(0))
            if not queue:
                queues.remove(queue)
    return out


@transaction.atomic
def allocate_rooms(sitting, *, mix=True, room_ids=None, request=None):
    """Seat every student of the sitting. Replaces any earlier seating of it. Raises AllocationError, changing
    nothing, when the available rooms cannot hold everyone."""
    from timetable.models import Room

    # Lock order (see booking.py): this sitting, then every candidate room, then the busy check.
    sitting = booking.lock_sitting(sitting.pk)
    # Re-seating deletes every seat of the sitting: never once the hall has recorded attendance or a room report.
    # Checked under the sitting lock, which hall marking and room reports take first too.
    found = booking.protected_records([sitting.pk])
    if any(found.values()):
        raise AllocationError(
            f"This sitting already has {booking.describe_protected(found)}, so its rooms cannot be re-allocated. "
            "Move individual students instead."
        )
    pairs = sitting_roster(sitting)
    if not pairs:
        raise AllocationError("No students are enrolled in the papers of this sitting.")

    candidates = Room.objects.filter(capacity__gt=0)
    booking.lock_rooms(candidates.values_list("pk", flat=True))
    # One room calendar: rooms seated by an overlapping sitting or set on an overlapping paper are taken.
    busy = booking.rooms_busy_for_sitting(sitting)
    rooms = candidates.exclude(pk__in=busy)
    if room_ids:
        try:
            wanted = [uuid.UUID(str(i)) for i in room_ids]
        except ValueError:
            raise AllocationError("A chosen room is not valid.")
        by_id = {r.id: r for r in rooms.filter(pk__in=wanted)}
        if any(i not in by_id for i in wanted):
            raise AllocationError("Some chosen rooms are unknown, have no capacity, or are in use at that time.")
        ordered = [by_id[i] for i in wanted]
    else:
        ordered = sorted(rooms, key=lambda r: (-r.capacity, r.name))

    total = len(pairs)
    available = sum(r.capacity for r in ordered)
    if available < total:
        raise AllocationError(
            f"Not enough seats: {total} students but only {available} seats in the available rooms "
            f"(short by {total - available}). Add rooms or free some capacity."
        )

    if mix:
        groups = defaultdict(list)
        for student, schedule in pairs:
            groups[schedule.id].append((student, schedule))
        sequence = _interleave(groups.values())
    else:
        sequence = pairs

    ExamSeat.objects.filter(sitting=sitting).delete()
    seats, index = [], 0
    for room in ordered:
        if index >= total:
            break
        for number in range(1, room.capacity + 1):
            if index >= total:
                break
            student, schedule = sequence[index]
            seats.append(ExamSeat(sitting=sitting, room=room, student=student, schedule=schedule, seat_number=number))
            index += 1
    ExamSeat.objects.bulk_create(seats)

    used = {s.room_id for s in seats}
    # Duties in rooms that are no longer used would point at empty rooms.
    dropped = ExamInvigilation.objects.filter(sitting=sitting).exclude(room_id__in=used).delete()[0]
    booking.audit_required(
        request, "exam_rooms_allocated", "ExamSitting", str(sitting.id),
        {"students": total, "rooms": len(used), "mixed": bool(mix), "duties_dropped": dropped},
    )
    return {"students": total, "rooms": len(used), "duties_dropped": dropped}


@transaction.atomic
def move_seat(sitting, student_id, room_id, seat_number, request=None):
    """Put a student in a specific seat. If someone is there, the two swap seats."""
    from timetable.models import Room

    try:
        room_id = uuid.UUID(str(room_id))
    except ValueError:
        raise AllocationError("That seat does not exist in that room.")
    # Lock order (see booking.py): this sitting, then the target room, then the seats and the busy check.
    sitting = booking.lock_sitting(sitting.pk)
    booking.lock_rooms([room_id])
    mine = ExamSeat.objects.select_for_update().filter(sitting=sitting, student_id=student_id).first()
    if mine is None:
        raise AllocationError("That student has no seat in this sitting.")
    room = Room.objects.filter(pk=room_id).first()
    if room is None or not 1 <= seat_number <= room.capacity:
        raise AllocationError("That seat does not exist in that room.")
    if booking.rooms_busy_for_sitting(sitting, room_ids=[room.pk]):
        raise AllocationError("That room is in use by another sitting or paper at this time.")

    other = ExamSeat.objects.select_for_update().filter(sitting=sitting, room=room, seat_number=seat_number).first()
    if other is not None and other.pk == mine.pk:
        return mine
    old_room, old_number = mine.room_id, mine.seat_number
    if other is not None:
        # Free the target seat first so the unique (room, seat) constraint is never violated mid-swap.
        other.seat_number = 0
        other.save(update_fields=["seat_number"])
    mine.room, mine.seat_number = room, seat_number
    mine.save(update_fields=["room", "seat_number"])
    if other is not None:
        other.room_id, other.seat_number = old_room, old_number
        other.save(update_fields=["room", "seat_number"])
    booking.audit_required(
        request, "exam_seat_moved", "ExamSitting", str(sitting.id),
        {"student": str(student_id), "room": str(room_id), "seat": seat_number, "swapped": other is not None},
    )
    return mine


@transaction.atomic
def clear_seating(sitting, request=None):
    """Remove a sitting's seating plan and its invigilation duties, so its papers can be rescheduled or seated
    afresh. The sitting itself, its papers, students, attendance and room reports are never touched: the clear is
    refused (AllocationError) while any seat has hall attendance or any room report exists. Nothing to clear is a
    no-op with no audit record; otherwise the record is required, so a failed write undoes everything (503).

    Lock order (booking.py): the sitting, then the rooms of its seats, then the staff on its duties; the protected
    records are counted only after the sitting lock, which hall marking and room reports take first as well."""
    sitting = booking.lock_sitting(sitting.pk)
    seats = ExamSeat.objects.filter(sitting=sitting)
    duties = ExamInvigilation.objects.filter(sitting=sitting)
    booking.lock_rooms(set(seats.values_list("room_id", flat=True)) | set(duties.values_list("room_id", flat=True)))
    booking.lock_staff(set(duties.values_list("staff_id", flat=True)))
    found = booking.protected_records([sitting.pk])
    if any(found.values()):
        raise AllocationError(
            f"This sitting has {booking.describe_protected(found)}, so its seating cannot be cleared."
        )
    # Counted rows of each model (delete()'s total would also count any cascaded rows of other models).
    duties_removed, seats_removed = duties.count(), seats.count()
    duties.delete()
    seats.delete()
    result = {"seats_removed": seats_removed, "duties_removed": duties_removed}
    if seats_removed or duties_removed:
        booking.audit_required(request, "exam_seating_cleared", "ExamSitting", str(sitting.id), result)
    return result


# --- invigilators ----------------------------------------------------------------------------


def _on_leave(date):
    """Staff with an approved leave covering the date (a half day counts as unavailable: it is safer to ask
    someone else than to leave a room uncovered)."""
    from staff.models import LeaveApplication

    return set(
        LeaveApplication.objects.filter(status="approved", start_date__lte=date, end_date__gte=date)
        .values_list("staff_id", flat=True)
    )


def _busy_staff(sitting):
    return set(
        ExamInvigilation.objects.filter(sitting__in=_overlapping(sitting)).values_list("staff_id", flat=True)
    )


def _teaching_sections(examination):
    """``{staff_id: {section_id}}`` from the timetable, for the examination's academic year."""
    from timetable.models import TimetableEntry

    out = defaultdict(set)
    rows = TimetableEntry.objects.filter(academic_year=examination.academic_year).values_list(
        "instructor__staff_member_id", "section_id"
    )
    for staff_id, section_id in rows:
        if staff_id:
            out[staff_id].add(section_id)
    return out


def _staff_name(staff):
    return f"{staff.profile.first_name} {staff.profile.last_name}".strip()


@transaction.atomic
def allocate_invigilators(sitting, *, per_room=2, avoid_own_class=True, staff_ids=None, include_non_teaching=False,
                          request=None):
    """Choose invigilators for every room in use. The first in each room is the chief. Nobody is picked who is on
    approved leave that day, already on duty at an overlapping time, or (optionally) who teaches a class sitting
    in that room. Duties are spread by giving the next place to whoever has the fewest so far in this examination.
    Replaces earlier duties of the sitting; raises AllocationError, changing nothing, when there are too few staff."""
    from staff.models import StaffMember

    if not 1 <= per_room <= 4:
        raise AllocationError("Invigilators per room must be between 1 and 4.")
    sitting = booking.lock_sitting(sitting.pk)
    seats = list(ExamSeat.objects.filter(sitting=sitting).select_related("room", "schedule"))
    if not seats:
        raise AllocationError("Allocate rooms for this sitting first.")

    room_sections = defaultdict(set)
    rooms = {}
    for seat in seats:
        rooms[seat.room_id] = seat.room
        room_sections[seat.room_id].add(seat.schedule.section_id)
    ordered_rooms = sorted(rooms.values(), key=lambda r: (-sum(1 for s in seats if s.room_id == r.id), r.name))

    candidates = StaffMember.objects.filter(is_active=True).select_related("profile")
    if staff_ids:
        candidates = candidates.filter(pk__in=staff_ids)
    elif not include_non_teaching:
        candidates = candidates.filter(instructor_record__isnull=False)
    # Lock every candidate before reading who is busy, so two sittings at the same time cannot both pick one person.
    booking.lock_staff(candidates.values_list("pk", flat=True))
    unavailable = _on_leave(sitting.date) | _busy_staff(sitting)
    pool = [s for s in candidates.order_by("employee_id") if s.id not in unavailable]

    teaching = _teaching_sections(sitting.examination) if avoid_own_class else {}
    duties = defaultdict(int)
    for staff_id in ExamInvigilation.objects.filter(sitting__examination=sitting.examination).exclude(
        sitting=sitting
    ).values_list("staff_id", flat=True):
        duties[staff_id] += 1

    chosen, taken, short = [], set(), []
    for room in ordered_rooms:
        sections = room_sections[room.id]
        picked = []
        for _ in range(per_room):
            options = [
                s for s in pool
                if s.id not in taken and not (teaching.get(s.id, set()) & sections)
            ]
            if not options:
                break
            best = min(options, key=lambda s: (duties[s.id], s.employee_id))
            taken.add(best.id)
            duties[best.id] += 1
            picked.append(best)
        if len(picked) < per_room:
            short.append(f"{room.name} (needs {per_room}, found {len(picked)})")
        for index, staff in enumerate(picked):
            chosen.append((room, staff, ExamInvigilation.Role.CHIEF if index == 0 else ExamInvigilation.Role.INVIGILATOR))
    if short:
        raise AllocationError(
            "Not enough available staff for: " + "; ".join(short)
            + ". Staff on leave, already on duty at that time, or teaching those classes are skipped."
        )

    ExamInvigilation.objects.filter(sitting=sitting).delete()
    created_by = getattr(getattr(request, "user", None), "id", None)
    ExamInvigilation.objects.bulk_create(
        [ExamInvigilation(sitting=sitting, room=room, staff=staff, role=role, created_by_id=created_by)
         for room, staff, role in chosen]
    )
    booking.audit_required(request, "exam_invigilators_allocated", "ExamSitting", str(sitting.id),
               {"rooms": len(ordered_rooms), "per_room": per_room, "staff": len(chosen)})
    return [staff.id for _, staff, _ in chosen]


@transaction.atomic
def replace_invigilator(invigilation, new_staff, request=None):
    """Swap the person on a duty (someone fell ill). The replacement must be free: not on leave, not already on
    duty at an overlapping time, not already on this sitting."""
    # Lock order (see booking.py): the sitting, then the new staff member, then the duty row.
    booking.lock_sitting(invigilation.sitting_id)
    booking.lock_staff([new_staff.pk])
    invigilation = ExamInvigilation.objects.select_for_update().select_related("sitting").get(pk=invigilation.pk)
    sitting = invigilation.sitting
    if not new_staff.is_active:
        raise AllocationError("That staff member is not active.")
    if new_staff.id in _on_leave(sitting.date):
        raise AllocationError("That staff member is on approved leave that day.")
    if new_staff.id in _busy_staff(sitting):
        raise AllocationError("That staff member is on duty at an overlapping time.")
    if ExamInvigilation.objects.filter(sitting=sitting, staff=new_staff).exclude(pk=invigilation.pk).exists():
        raise AllocationError("That staff member is already on this sitting.")
    old = invigilation.staff_id
    invigilation.staff = new_staff
    invigilation.save(update_fields=["staff"])
    booking.audit_required(request, "exam_invigilator_replaced", "ExamInvigilation", str(invigilation.id),
               {"from": str(old), "to": str(new_staff.id)})
    return invigilation


def notify_invigilators(sitting, staff_ids):
    """An in-app notice to each assigned staff member who has a login."""
    from notifications.services import notify_many
    from staff.models import StaffMember

    rooms = {i.staff_id: i.room.name for i in ExamInvigilation.objects.filter(sitting=sitting, staff_id__in=staff_ids)
             .select_related("room")}
    for staff in StaffMember.objects.filter(pk__in=staff_ids).select_related("profile"):
        user_id = staff.profile.user_id
        if not user_id:
            continue
        notify_many(
            recipient_user_ids=[user_id],
            title=f"Exam duty: {sitting.examination.name}",
            body=(f"{sitting.date:%d %b %Y}, {sitting.start_time:%H:%M}-{sitting.end_time:%H:%M}, "
                  f"room {rooms.get(staff.id, '-')}."),
            category="exam_duty",
            link="/dashboard/examinations/duties",
        )


# --- read models -----------------------------------------------------------------------------


def _student_name(student):
    return f"{student.profile.first_name} {student.profile.last_name}".strip()


def build_sitting_plan(sitting):
    seats = list(
        ExamSeat.objects.filter(sitting=sitting)
        .select_related("room", "student__profile", "schedule__subject", "schedule__section__level")
        .order_by("room__name", "seat_number")
    )
    duties = list(
        ExamInvigilation.objects.filter(sitting=sitting).select_related("room", "staff__profile").order_by("room__name", "role")
    )
    rooms = {}
    for seat in seats:
        entry = rooms.setdefault(
            seat.room_id,
            {"room": {"id": seat.room_id, "name": seat.room.name, "capacity": seat.room.capacity},
             "seats": [], "invigilators": []},
        )
        entry["seats"].append(
            {
                "seat": seat.seat_number,
                "student_id": seat.student_id,
                "student": _student_name(seat.student),
                "enrollment_id": seat.student.enrollment_id,
                "class": f"{seat.schedule.section.level.name} {seat.schedule.section.name}",
                "subject": seat.schedule.subject.name,
            }
        )
    for duty in duties:
        if duty.room_id in rooms:
            rooms[duty.room_id]["invigilators"].append(
                {"id": duty.id, "staff_id": duty.staff_id, "name": _staff_name(duty.staff),
                 "employee_id": duty.staff.employee_id, "role": duty.role}
            )
    seated = {s.student_id for s in seats}
    try:
        expected = {s.id for s, _ in sitting_roster(sitting)}
    except AllocationError:
        expected = set()
    return {
        "sitting": sitting_summary(sitting),
        "rooms": list(rooms.values()),
        "unseated": len(expected - seated),
    }


def sitting_summary(sitting):
    return {
        "id": sitting.id,
        "examination": sitting.examination_id,
        "date": sitting.date,
        "start_time": sitting.start_time,
        "end_time": sitting.end_time,
        "papers": [
            {"schedule": s.id, "subject": s.subject.name, "class": f"{s.section.level.name} {s.section.name}"}
            for s in sitting_schedules(sitting)
        ],
        "seated": ExamSeat.objects.filter(sitting=sitting).count(),
        "rooms_used": ExamSeat.objects.filter(sitting=sitting).values("room_id").distinct().count(),
        "invigilators": ExamInvigilation.objects.filter(sitting=sitting).count(),
    }


def duty_rows(queryset):
    rows = []
    for duty in queryset.select_related("sitting__examination", "room", "staff__profile").order_by(
        "sitting__date", "sitting__start_time", "room__name"
    ):
        rows.append(
            {
                "id": duty.id,
                "staff_id": duty.staff_id,
                "staff": _staff_name(duty.staff),
                "employee_id": duty.staff.employee_id,
                "examination": duty.sitting.examination.name,
                "date": duty.sitting.date,
                "start_time": duty.sitting.start_time,
                "end_time": duty.sitting.end_time,
                "room": duty.room.name,
                "role": duty.role,
                "sitting": duty.sitting_id,
                "room_id": duty.room_id,
            }
        )
    return rows


def build_admit_cards(examination, section, only_student=None):
    """One admit card per student of the section: their papers in date order, each with the room and seat from the
    seating plan. A paper with no seat yet falls back to the room set on the paper itself, then to blank."""
    schedules = list(
        ExamSchedule.objects.filter(examination=examination, section=section)
        .select_related("subject", "room")
        .order_by("date", "start_time")
    )
    students = _roster(section.id)
    if only_student is not None:
        students = [s for s in students if s.id == only_student.id]
    seats = {}
    for seat in ExamSeat.objects.filter(
        sitting__examination=examination, student__in=students
    ).select_related("room", "sitting"):
        seats[(seat.student_id, seat.sitting.date, seat.sitting.start_time)] = seat

    cards = []
    for student in students:
        papers = []
        for schedule in schedules:
            seat = seats.get((student.id, schedule.date, schedule.start_time))
            papers.append(
                {
                    "subject": schedule.subject.name,
                    "date": schedule.date,
                    "start_time": schedule.start_time,
                    "end_time": schedule.end_time,
                    "room": seat.room.name if seat else (schedule.room.name if schedule.room else ""),
                    "seat": seat.seat_number if seat else None,
                }
            )
        cards.append(
            {
                "student_id": student.id,
                "name": _student_name(student),
                "enrollment_id": student.enrollment_id,
                "class": f"{section.level.name} {section.name}",
                "papers": papers,
            }
        )
    return {
        "examination": {
            "id": examination.id,
            "name": examination.name,
            "start_date": examination.start_date,
            "end_date": examination.end_date,
        },
        "class": f"{section.level.name} {section.name}",
        "cards": cards,
    }
