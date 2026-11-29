"""One room calendar for exam papers and seating, and the row locks that keep it free of races.

A clash check followed by an insert races: two requests can both see "free" and both insert, because the row that
would clash does not exist yet and cannot be locked. So every writer first locks the *parent* rows the clash is
about (the section, the room, the staff member) with SELECT ... FOR NO KEY UPDATE, then runs its clash check. A
second writer for the same section/room/person waits on that lock; when the first commits, the second's check runs
as a new statement (READ COMMITTED), sees the committed row, and is refused with the normal message.

Lock order, everywhere, to rule out deadlocks:
    Examination  ->  ExamSitting  ->  (the paper's own row)  ->  Section  ->  Room  ->  StaffMember,
each kind in ascending primary key. Callers must already be inside transaction.atomic().

The Examination row is the coordination point for an exam's papers and sittings: paper create/update/delete and
sync_sittings take it FOR NO KEY UPDATE, publishing takes it FOR UPDATE. So a paper write and a publish never
overlap (the later one sees the earlier one's result), and only one writer at a time maintains an exam's sittings.
Seating and duty allocation and clear_seating do not take it: they start at the sitting, which keeps their order a
suffix of this one. Hall attendance takes the examination (its marks write locks it) and then the sitting; a room
report takes the sitting. So hall records cannot appear between a clear's or re-allocation's protected_records()
check and its delete: both sides hold the sitting lock.

NO KEY UPDATE (not plain FOR UPDATE) so that unrelated inserts that merely reference a locked room or section by
foreign key (they take KEY SHARE) are not blocked; it still conflicts with itself, which is what serialises us.
"""
from django.db.models import Q
from rest_framework.exceptions import APIException


def _lock(model, ids):
    ids = sorted({i for i in ids if i is not None}, key=str)
    if ids:
        list(model.objects.select_for_update(no_key=True).filter(pk__in=ids).order_by("pk").values_list("pk", flat=True))
    return ids


def lock_sitting(sitting_id):
    from .models import ExamSitting

    try:
        return ExamSitting.objects.select_for_update(no_key=True).get(pk=sitting_id)
    except ExamSitting.DoesNotExist:
        # Its last paper was deleted or moved while we waited (paper writes now remove empty sittings at once).
        from .allocation import AllocationError

        raise AllocationError("This sitting no longer exists: its papers were changed. Reload and try again.")


def lock_sections(ids):
    from academics.models import Section

    return _lock(Section, ids)


def lock_rooms(ids):
    from timetable.models import Room

    return _lock(Room, ids)


def lock_staff(ids):
    from staff.models import StaffMember

    return _lock(StaffMember, ids)


PUBLISHED_MESSAGE = "This examination is already published and cannot be modified."


def lock_examinations(ids, *, refuse_published=True):
    """Lock the examinations (first in the lock order) and, under the lock, refuse if any is published. The check
    runs as a new statement after the lock is granted, so it sees a publish that committed while we waited."""
    from rest_framework.exceptions import ValidationError

    from .models import Examination

    ids = _lock(Examination, ids)
    if refuse_published and Examination.objects.filter(pk__in=ids, is_published=True).exists():
        raise ValidationError({"non_field_errors": [PUBLISHED_MESSAGE]})
    return ids


def lock_sittings_for_keys(keys):
    """Lock the existing sittings for these (examination_id, date, start_time) keys, in ascending id. A key with no
    sitting yet has nothing to lock; it is protected by the examination lock, which every sitting creator holds."""
    from .models import ExamSitting

    q = Q()
    for exam_id, date, start in keys:
        q |= Q(examination_id=exam_id, date=date, start_time=start)
    if not keys:
        return []
    return list(ExamSitting.objects.select_for_update(no_key=True).filter(q).order_by("pk"))


def dependents_of(sittings):
    """(room ids seated, staff ids on duty) in these sittings: what a longer window must re-check, so callers lock
    them in their Room and StaffMember steps before refresh_sittings() runs."""
    from .models import ExamInvigilation, ExamSeat

    ids = [s.pk for s in sittings]
    if not ids:
        return set(), set()
    rooms = set(ExamSeat.objects.filter(sitting_id__in=ids).values_list("room_id", flat=True))
    staff = set(ExamInvigilation.objects.filter(sitting_id__in=ids).values_list("staff_id", flat=True))
    return rooms, staff


def protected_records(sitting_ids):
    """What must never be deleted along with a sitting's seating: ``{"attendance": seats with hall attendance
    recorded, "room_reports": invigilators' room reports, "script_batches": answer-script handover batches}`` for
    these sittings. Call it after the sitting lock, which hall marking, room reports and handover also take first,
    so the counts cannot change before the caller commits. Any batch counts, prepared ones too: a batch's lines point
    at the seats' papers, and custody records are never deleted."""
    from .models import ExamRoomReport, ExamSeat, ScriptBatch

    ids = [i for i in sitting_ids if i is not None]
    if not ids:
        return {"attendance": 0, "room_reports": 0, "script_batches": 0}
    return {
        "attendance": ExamSeat.objects.filter(sitting_id__in=ids).exclude(hall_status="").count(),
        "room_reports": ExamRoomReport.objects.filter(sitting_id__in=ids).count(),
        "script_batches": ScriptBatch.objects.filter(sitting_id__in=ids).count(),
    }


def describe_protected(found):
    """'3 seats with hall attendance and 1 room report', for refusal messages."""
    parts = []
    if found["attendance"]:
        parts.append(f"{found['attendance']} seat(s) with hall attendance recorded")
    if found["room_reports"]:
        parts.append(f"{found['room_reports']} room report(s) from the invigilators")
    if found.get("script_batches"):
        parts.append(f"{found['script_batches']} answer-script handover batch(es)")
    return " and ".join(parts)


class SittingConflict(Exception):
    """A sitting cannot be brought in line with its papers without invalidating seats or duties."""


def refresh_sittings(keys):
    """Bring the sittings for these keys in line with their papers. Call under the examination lock (and the
    sitting locks), after the papers are saved. A key with papers gets a sitting spanning the latest end among them;
    a key with none loses its sitting together with its invigilator duties (the approved rule) - but never a sitting
    that still has seats. A sitting whose window grows is re-checked: its seated rooms and its invigilators must still
    be free. Returns what changed, for the audit record; raises SittingConflict, changing nothing more, otherwise."""
    from django.db import IntegrityError, transaction
    from django.db.models import Max

    from .models import ExamInvigilation, ExamSchedule, ExamSeat, ExamSitting

    changes = {"created": [], "updated": [], "deleted": []}
    for exam_id, date, start in sorted(set(keys), key=lambda k: (str(k[0]), k[1], k[2])):
        end = ExamSchedule.objects.filter(examination_id=exam_id, date=date, start_time=start).aggregate(
            end=Max("end_time"))["end"]
        sitting = ExamSitting.objects.filter(examination_id=exam_id, date=date, start_time=start).first()
        label = f"{date} {start:%H:%M}"
        if end is None:
            if sitting is None:
                continue
            if ExamSeat.objects.filter(sitting=sitting).exists():
                raise SittingConflict(f"The {label} sitting still has seats. Clear this sitting's seating first.")
            found = protected_records([sitting.pk])
            if found["room_reports"]:
                raise SittingConflict(f"The {label} sitting has room reports from the invigilators, so its last "
                                      f"paper cannot be deleted.")
            if found["script_batches"]:
                raise SittingConflict(f"Answer scripts of the {label} sitting have been handed over, so its last "
                                      f"paper cannot be deleted. Custody records are kept.")
            duties = ExamInvigilation.objects.filter(sitting=sitting).count()
            sitting.delete()
            changes["deleted"].append({"sitting": str(sitting.pk), "slot": label, "duties_removed": duties})
            continue
        if sitting is None:
            try:
                with transaction.atomic():  # savepoint: a unique clash must not break the caller's transaction
                    sitting = ExamSitting.objects.create(examination_id=exam_id, date=date, start_time=start,
                                                         end_time=end)
            except IntegrityError:
                sitting = ExamSitting.objects.select_for_update(no_key=True).get(
                    examination_id=exam_id, date=date, start_time=start)
            else:
                changes["created"].append({"sitting": str(sitting.pk), "slot": label})
                continue
        if sitting.end_time == end:
            continue
        grew, old_end = end > sitting.end_time, sitting.end_time
        sitting.end_time = end
        if grew:
            _check_longer_window(sitting, label)
        sitting.save(update_fields=["end_time"])
        changes["updated"].append({"sitting": str(sitting.pk), "slot": label,
                                   "end_time": [old_end.strftime("%H:%M"), end.strftime("%H:%M")]})
    return changes


def _check_longer_window(sitting, label):
    """A sitting's window is growing (sitting.end_time already set to the new end, unsaved): its seated rooms and
    its invigilators must not be taken by anything else in the longer window."""
    from .allocation import _busy_staff
    from .models import ExamInvigilation, ExamSeat

    seated = set(ExamSeat.objects.filter(sitting=sitting).values_list("room_id", flat=True))
    if seated and rooms_busy_for_sitting(sitting, room_ids=seated):
        raise SittingConflict(
            f"The {label} sitting would run into another exam's room booking. Choose an earlier end time.")
    duty_staff = set(ExamInvigilation.objects.filter(sitting=sitting).values_list("staff_id", flat=True))
    if duty_staff and duty_staff & _busy_staff(sitting):
        raise SittingConflict(
            f"An invigilator of the {label} sitting is on duty elsewhere in the longer time. Choose an earlier end time.")


# --- the room calendar ---------------------------------------------------------------------------------------
# A "sitting key" is (examination_id, date, start_time): every paper with that key and the sitting with that key are
# the same exam activity, so they never conflict with each other.


def _not_same_activity_papers(qs, examination_id, start_time):
    return qs.exclude(Q(examination_id=examination_id) & Q(start_time=start_time))


def rooms_booked_by_papers(date, start, end, *, examination_id, start_time, room_ids=None, exclude_schedule_id=None):
    """Room ids set on papers overlapping [start, end) on date, other than papers of the given sitting key."""
    from .models import ExamSchedule

    qs = ExamSchedule.objects.filter(date=date, start_time__lt=end, end_time__gt=start, room__isnull=False)
    qs = _not_same_activity_papers(qs, examination_id, start_time)
    if exclude_schedule_id:
        qs = qs.exclude(pk=exclude_schedule_id)
    if room_ids is not None:
        qs = qs.filter(room_id__in=room_ids)
    return set(qs.values_list("room_id", flat=True))


def rooms_used_by_seating(date, start, end, *, examination_id, start_time, room_ids=None, exclude_schedule_id=None,
                          exclude_sitting_id=None):
    """Room ids holding seats of sittings overlapping [start, end) on date, other than the given sitting key's own
    sitting and (for a paper) seats that belong to that very paper."""
    from .models import ExamSeat

    qs = ExamSeat.objects.filter(sitting__date=date, sitting__start_time__lt=end, sitting__end_time__gt=start)
    qs = qs.exclude(Q(sitting__examination_id=examination_id) & Q(sitting__start_time=start_time))
    if exclude_sitting_id:
        qs = qs.exclude(sitting_id=exclude_sitting_id)
    if exclude_schedule_id:
        qs = qs.exclude(schedule_id=exclude_schedule_id)
    if room_ids is not None:
        qs = qs.filter(room_id__in=room_ids)
    return set(qs.values_list("room_id", flat=True).distinct())


def rooms_busy_for_sitting(sitting, room_ids=None):
    """Rooms seating may not use for this sitting: seated by an overlapping other sitting, or set on an
    overlapping paper that is not part of this sitting."""
    common = dict(examination_id=sitting.examination_id, start_time=sitting.start_time, room_ids=room_ids)
    return (
        rooms_used_by_seating(sitting.date, sitting.start_time, sitting.end_time, exclude_sitting_id=sitting.pk, **common)
        | rooms_booked_by_papers(sitting.date, sitting.start_time, sitting.end_time, **common)
    )


def paper_head_count(examination, section, subject):
    """How many students sit this paper: the section's current, active students (the seating rule), or for a
    supplementary examination only that subject's re-sit candidates in the section."""
    from students.models import Student

    qs = Student.objects.filter(enrollments__section=section, enrollments__is_current=True, status="active")
    if examination.supplementary_of_id:
        qs = qs.filter(supplementary_candidacies__examination=examination,
                       supplementary_candidacies__subject=subject)
    return qs.distinct().count()


# --- required audit ------------------------------------------------------------------------------------------


class AuditUnavailable(APIException):
    """A booking's audit record could not be written. Raised inside the transaction, so the change rolls back, and
    answered as a 503 so the caller is told nothing was saved."""

    status_code = 503
    default_detail = "Nothing was saved: the change could not be recorded in the audit log. Try again."
    default_code = "audit_unavailable"

    def __init__(self):
        super().__init__()
        self.detail = {"error": str(self.default_detail), "code": self.default_code}


def audit_required(request, action, model_name, object_id=None, changes=None):
    """Write the audit record for a booking change inside its transaction. If the write fails, raise a 503 so the
    whole change rolls back and the caller is told nothing was saved (never a silent success)."""
    from core.audit import log_action_required

    try:
        return log_action_required(request, action, model_name, object_id, changes)
    except Exception as exc:  # noqa: BLE001 - any failure here must abort the change
        raise AuditUnavailable() from exc
