"""
Examination business logic and object-level authorization. All domain rules
live here (never scattered across serializers/views), mirroring the exact
pattern established in attendance/services.py and timetable/services.py.
"""

import logging
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from rest_framework import serializers

logger = logging.getLogger(__name__)


# --- Identity resolution -----------------------------------------------
# Duplicated from attendance/services.py and timetable/services.py rather
# than imported cross-app - all three are peer TENANT_APPS and none should
# depend on another. Consolidate into core only once a 4th module needs the
# same helpers (not before - three independent copies is still cheaper than
# a premature shared abstraction).

def get_profile_for_user(user):
    from profiles.models import Profile

    if not user or not getattr(user, "is_authenticated", False):
        return None
    return Profile.objects.filter(user_id=user.id).first()


def get_student_for_user(user):
    profile = get_profile_for_user(user)
    if not profile:
        return None
    return getattr(profile, "student_record", None)


def get_staff_member_for_user(user):
    profile = get_profile_for_user(user)
    if not profile:
        return None
    return getattr(profile, "staff_record", None)


def get_instructor_for_user(user):
    staff_member = get_staff_member_for_user(user)
    if not staff_member:
        return None
    return getattr(staff_member, "instructor_record", None)


def is_owner(request):
    from roles.models import UserRole

    if getattr(request.user, "is_superuser", False):
        return True
    tenant = getattr(request, "tenant", None)
    if not tenant or tenant.schema_name == "public":
        return False
    return UserRole.objects.filter(user=request.user, role__slug="owner").exists()


# --- Object-level authorization -----------------------------------------

def user_can_access_schedule(request, schedule, *, marks_entry=False):
    """
    - Owner bypasses.
    - An Instructor-record holder may only access a schedule where
      SubjectAssignment(section=schedule.section, subject=schedule.subject,
      instructor=self) exists - an instructor can never touch another
      instructor's schedule, even for the same section (if they don't
      teach that subject there).
    - Everyone else with the relevant permission gets tenant-wide access,
      consistent with the "staff" role treatment in Attendance/Timetable.
    """
    if is_owner(request):
        return True

    instructor = get_instructor_for_user(request.user)
    if instructor is not None:
        from academics.models import SubjectAssignment

        if SubjectAssignment.objects.filter(
            section_id=schedule.section_id, subject_id=schedule.subject_id, instructor=instructor
        ).exists():
            return True
        # BD-C3-1: for marks entry only (marks, import, component marks), the paper's assigned evaluator while they
        # hold its scripts, even if they do not teach it. Never for locking, history, grace or rechecks.
        if not marks_entry:
            return False
        from .evaluation import may_enter_marks

        return may_enter_marks(request.user.id, schedule.pk)

    return True


def user_can_access_student_result(request, student):
    """
    A student may only ever read their own result. Anyone else needs the
    relevant permission (checked separately by the view) plus, if an
    instructor, a SubjectAssignment tying them to at least one of that
    student's current sections - mirroring attendance's exact rule for
    student-record access.
    """
    own_student = get_student_for_user(request.user)
    if own_student is not None:
        return own_student.id == student.id

    if is_owner(request):
        return True

    instructor = get_instructor_for_user(request.user)
    if instructor is not None:
        from academics.models import SubjectAssignment

        current_section_ids = student.enrollments.filter(is_current=True).values_list(
            "section_id", flat=True
        )
        return SubjectAssignment.objects.filter(
            section_id__in=current_section_ids, instructor=instructor
        ).exists()

    return True


def get_section_roster_student_ids(section_id):
    """
    Currently-enrolled, active students for a section - same pattern as
    attendance.services.get_section_roster / timetable's roster resolution.
    Never Student.objects.all().
    """
    from students.models import Student

    return set(
        str(s)
        for s in Student.objects.filter(
            enrollments__section_id=section_id, enrollments__is_current=True, status="active"
        ).values_list("id", flat=True)
    )


# --- ExamSchedule validation ---------------------------------------------

def validate_exam_schedule(*, examination, subject, section, academic_year, date, start_time, end_time, period, room,
                           exclude_id=None, instance=None):
    """
    Runs every "before create/update" rule for an ExamSchedule. Raises
    serializers.ValidationError with a clear, field-scoped message.

    Deliberately does NOT check conflicts against timetable.TimetableEntry -
    regular timetable is not authoritative on examination days (classes are
    commonly suspended), so cross-referencing it would produce false-positive
    conflicts with no calendar context to resolve them.
    """
    if examination.academic_year != academic_year:
        raise serializers.ValidationError(
            {"academic_year": "Schedule academic year must match the examination's academic year."}
        )

    if subject.level_id != section.level_id:
        raise serializers.ValidationError(
            {"subject": "Selected subject does not belong to this section's academic level."}
        )

    if period is not None and period.academic_year != academic_year:
        raise serializers.ValidationError(
            {"period": "Selected period does not belong to this schedule's academic year."}
        )

    if start_time >= end_time:
        raise serializers.ValidationError({"start_time": "Start time must be before end time."})

    if date < examination.start_date or date > examination.end_date:
        raise serializers.ValidationError(
            {"date": "Exam date must fall within the examination's date range."}
        )

    check_schedule_conflicts(
        examination=examination, subject=subject, section=section, date=date, start_time=start_time,
        end_time=end_time, room=room, exclude_id=exclude_id or getattr(instance, "pk", None), instance=instance,
    )


def check_schedule_conflicts(*, examination, subject, section, date, start_time, end_time, room, exclude_id=None,
                             instance=None):
    """The booking rules for a paper: section overlap, room overlap with other papers and with seating, and room
    capacity. Runs once unlocked (for quick, clear errors) and again under lock_schedule_resources()."""
    from . import booking
    from .models import ExamSchedule

    overlap_qs = ExamSchedule.objects.filter(date=date).filter(
        start_time__lt=end_time, end_time__gt=start_time
    )
    if exclude_id:
        overlap_qs = overlap_qs.exclude(id=exclude_id)

    if overlap_qs.filter(section=section).exists():
        raise serializers.ValidationError(
            {"section": "This section already has an overlapping exam scheduled at this time."}
        )

    check_paper_gap(section=section, date=date, start_time=start_time, end_time=end_time, exclude_id=exclude_id,
                    instance=instance)

    if room is None:
        return
    # Papers of the same sitting (same examination, date and start time) may share a room: classes are commonly
    # seated together in one hall. Papers of any other sitting that overlaps in time may not.
    same_sitting = Q(examination_id=examination.pk) & Q(start_time=start_time)
    if overlap_qs.filter(room=room).exclude(same_sitting).exists():
        raise serializers.ValidationError(
            {"room": "This room is already booked for another exam at this time."}
        )
    if booking.rooms_used_by_seating(
        date, start_time, end_time, examination_id=examination.pk, start_time=start_time, room_ids=[room.pk],
        exclude_schedule_id=exclude_id,
    ):
        raise serializers.ValidationError(
            {"room": "This room is in use by another sitting's seating plan at this time."}
        )

    # Capacity: only when the room or the section is new for this paper, so a later time-only edit is not refused
    # because a class has grown. A capacity of 0 means "not set" (seating refuses such rooms anyway). The papers of
    # this sitting that already share the room count too: together they must fit.
    changed = instance is None or instance.room_id != room.pk or instance.section_id != section.pk
    if changed and room.capacity > 0:
        heads = booking.paper_head_count(examination, section, subject)
        sharing = overlap_qs.filter(same_sitting, room=room).select_related("examination", "section", "subject")
        others = sum(booking.paper_head_count(p.examination, p.section, p.subject) for p in sharing)
        if heads + others > room.capacity:
            if others:
                message = (f"{room.name} holds {room.capacity}; other papers of this sitting already put {others} "
                           f"students there, and this paper has {heads}.")
            else:
                message = f"{room.name} holds {room.capacity}; this paper has {heads} students."
            raise serializers.ValidationError({"room": message})


def _shift(day, at, minutes):
    """``at`` on ``day`` moved by ``minutes``, kept within that day (a paper's times never cross midnight)."""
    from datetime import datetime, time, timedelta

    moved = datetime.combine(day, at) + timedelta(minutes=minutes)
    if moved.date() < day:
        return time.min
    if moved.date() > day:
        return time.max
    return moved.time()


def paper_gap_minutes():
    """The school's minimum gap between papers of one section, in minutes, or None while the rule is off. Read
    without a lock: a paper save uses the setting as last committed."""
    from .models import ExaminationSettings

    row = ExaminationSettings.load()
    return row.min_paper_gap_minutes if row.min_paper_gap_enabled else None


def check_paper_gap(*, section, date, start_time, end_time, exclude_id=None, instance=None):
    """The back-to-back rule (when the school turns it on): another paper of the same section on the same day must
    end at least the gap before this one starts, or start at least the gap after it ends. Exactly the gap is
    allowed. It covers every examination, supplementary ones included, like the overlap rule above. It is checked
    only for a new paper or when the date, start time, end time or section changes, so an unrelated edit to a paper
    that was scheduled before the rule was turned on is not refused. The regular timetable is not consulted."""
    from .models import ExamSchedule

    gap = paper_gap_minutes()
    if gap is None:
        return
    if instance is not None and (
        instance.date == date and instance.start_time == start_time and instance.end_time == end_time
        and instance.section_id == section.pk
    ):
        return
    near = ExamSchedule.objects.filter(
        section=section, date=date,
        start_time__lt=_shift(date, end_time, gap), end_time__gt=_shift(date, start_time, -gap),
    )
    if exclude_id:
        near = near.exclude(id=exclude_id)
    other = near.select_related("subject").order_by("start_time").first()
    if other is not None:
        # A list, so the response has the same shape whether this is raised in validation or in the locked re-check.
        raise serializers.ValidationError({"section": [
            f"This section has another paper ({other.subject.name}, {other.start_time:%H:%M}-{other.end_time:%H:%M}) "
            f"on this day. Papers of the same section must be at least {gap} minutes apart."
        ]})


def paper_gap_violations(gap, limit=50):
    """Pairs of existing papers of one section on one day that are closer than ``gap`` minutes (overlaps excluded:
    those were never allowed). For the warning shown when the rule is turned on or tightened; nothing is changed."""
    from .models import ExamSchedule

    papers = (ExamSchedule.objects.select_related("examination", "subject", "section__level")
              .order_by("section_id", "date", "start_time"))
    found, total, previous = [], 0, None
    for paper in papers.iterator():
        if (previous is not None and previous.section_id == paper.section_id and previous.date == paper.date
                and previous.end_time <= paper.start_time < _shift(paper.date, previous.end_time, gap)):
            total += 1
            if len(found) < limit:
                found.append({
                    "section": f"{paper.section.level.name} {paper.section.name}",
                    "date": paper.date.isoformat(),
                    "earlier": {"id": str(previous.id), "examination": previous.examination.name,
                                "subject": previous.subject.name, "end_time": previous.end_time.strftime("%H:%M")},
                    "later": {"id": str(paper.id), "examination": paper.examination.name,
                              "subject": paper.subject.name, "start_time": paper.start_time.strftime("%H:%M")},
                })
        if previous is None or previous.section_id != paper.section_id or previous.date != paper.date \
                or paper.end_time > previous.end_time:
            previous = paper
    return {"count": total, "pairs": found}


def lock_and_recheck_schedule(serializer):
    """Call inside transaction.atomic(), after is_valid() and immediately before save(). Locks the sections and rooms
    the paper uses now and used before (an update can free or move them), then repeats the booking checks under
    the lock, so two simultaneous saves cannot both book the same section or room."""
    from . import booking

    instance = serializer.instance
    data = serializer.validated_data

    def value(field):
        return data[field] if field in data else getattr(instance, field, None)

    # Lock order (booking.py): examination(s), then sittings, then sections, then rooms, then staff.
    examination = value("examination")
    locked_exams = set(booking.lock_examinations([examination.pk, getattr(instance, "examination_id", None)]))
    if instance is not None:
        # Every write to this examination's papers waited on the lock above, so re-read what the paper is now.
        _refresh_paper(instance, locked_exams)
    examination, section, room = value("examination"), value("section"), value("room")
    new_key = (examination.pk, value("date"), value("start_time"))
    old_key = None if instance is None else _schedule_key(instance)
    keys = {new_key} | ({old_key} if old_key else set())
    sittings = booking.lock_sittings_for_keys(keys)
    if instance is not None and old_key != new_key:
        from .models import ExamSeat

        # Approved rule: a seated paper keeps its date and start time; its seats and attendance are never dropped.
        if ExamSeat.objects.filter(schedule_id=instance.pk).exists():
            raise serializers.ValidationError({"non_field_errors": [SEATED_MOVE_MESSAGE]})
    seated_rooms, duty_staff = booking.dependents_of(sittings)
    booking.lock_sections([section.pk, getattr(instance, "section_id", None)])
    booking.lock_rooms([getattr(room, "pk", None), getattr(instance, "room_id", None), *seated_rooms])
    booking.lock_staff(duty_staff)
    if room is not None:
        room.refresh_from_db(fields=["capacity", "name"])
    check_schedule_conflicts(
        examination=examination, subject=value("subject"), section=section, date=value("date"),
        start_time=value("start_time"), end_time=value("end_time"), room=room,
        exclude_id=getattr(instance, "pk", None), instance=instance,
    )
    return keys


SEATED_MOVE_MESSAGE = "Clear this sitting's seating first."


def _schedule_key(schedule):
    return (schedule.examination_id, schedule.date, schedule.start_time)


CHANGED_MESSAGE = "This paper was just changed or removed by someone else. Reload it and try again."


def _refresh_paper(instance, locked_exams):
    """Re-read a paper's own fields after its examination is locked. If it has meanwhile moved to an examination we
    do not hold, or is gone, refuse instead of acting on a stale copy."""
    from .models import ExamSchedule

    fields = ["examination_id", "date", "start_time", "end_time", "section_id", "room_id", "subject_id"]
    current = ExamSchedule.objects.filter(pk=instance.pk).values(*fields).first()
    if current is None or current["examination_id"] not in locked_exams:
        raise serializers.ValidationError({"non_field_errors": [CHANGED_MESSAGE]})
    for field, val in current.items():
        setattr(instance, field, val)


def lock_for_schedule_delete(schedule):
    """Inside transaction.atomic(), before the paper's own row is touched: lock its examination (refusing a
    published one) and its sitting - the sitting before the paper row, so a delete and a seating allocation of the
    same sitting cannot deadlock - and its sitting's seated rooms and duty staff. Refuses a paper whose seats
    already carry hall attendance. Returns the sitting keys to refresh after the delete."""
    from . import booking
    from .models import ExamSeat

    _refresh_paper(schedule, set(booking.lock_examinations([schedule.examination_id])))
    key = _schedule_key(schedule)
    sittings = booking.lock_sittings_for_keys({key})
    if ExamSeat.objects.filter(schedule_id=schedule.pk).exclude(hall_status="").exists():
        raise serializers.ValidationError({"non_field_errors": [
            "Attendance has been recorded in the hall for this paper, so it cannot be deleted."]})
    from .models import ScriptBatchLine

    # Checked under the examination lock, which preparing a handover batch takes before adding its lines.
    if ScriptBatchLine.objects.filter(schedule_id=schedule.pk).exists():
        raise serializers.ValidationError({"non_field_errors": [
            "This paper's answer scripts are in a handover batch, so it cannot be deleted. Custody records are kept."]})
    from .models import PaperEvaluation

    if PaperEvaluation.objects.filter(schedule_id=schedule.pk).exists():
        raise serializers.ValidationError({"non_field_errors": [
            "This paper has an evaluator assigned for its answer scripts, so it cannot be deleted. Custody records are kept."]})
    seated_rooms, duty_staff = booking.dependents_of(sittings)
    booking.lock_rooms(seated_rooms)
    booking.lock_staff(duty_staff)
    return {key}


def refresh_schedule_sittings(keys):
    """After a paper is saved or deleted, in the same transaction: keep its sittings in line. A conflict is a 400 and
    rolls the whole paper change back."""
    from . import booking

    try:
        return booking.refresh_sittings(keys)
    except booking.SittingConflict as exc:
        raise serializers.ValidationError({"non_field_errors": [str(exc)]})


# --- Grading & result calculation -----------------------------------------

def calculate_grade(percentage, academic_year):
    """Returns (grade_label, grade_point) or (None, None) if no boundary matches. See examinations.results."""
    from .results import Grading

    return Grading(academic_year).grade(percentage)


def effective_marks(mark, schedule):
    """Marks that count for a result: obtained plus grace, capped at the maximum; None when not marked or not sat."""
    if mark.marks_obtained is None or mark.is_absent or mark.attendance != "present":
        return None
    return min(mark.marks_obtained + (mark.grace_marks or 0), schedule.max_marks)


def is_exempt(mark):
    """An exempt student's subject counts for nothing: no marks, no maximum, no pass or fail."""
    return mark is not None and mark.attendance == "exempt"


def calculate_subject_result(exam_mark, exam_schedule):
    """Per-subject result for one student, in the snapshot shape. Delegates to examinations.results."""
    from .results import Grading, subject_result

    return subject_result(exam_mark, exam_schedule, Grading(exam_schedule.academic_year))


def calculate_student_examination_result(examination, student):
    """One student's aggregate result, or None. The same engine as publishing (examinations.results)."""
    from .results import result_for

    return result_for(examination, student)


def calculate_examination_results_bulk(examination, students):
    """{student id: result} for many students, loaded once. The same engine as the single-student call."""
    from .results import results_for

    return results_for(examination, students)


def _build_portal_link(path):
    """An absolute link to the tenant's own frontend (see core.links.portal_link)."""
    from core.links import portal_link

    return portal_link(path)


def _resolve_result_notification_recipients(student):
    """
    Returns a list of {"email", "is_parent"} dicts eligible for a
    result-published notification for this one student: their own portal
    account (profiles.Profile.user, the existing soft-link to
    accounts.User) if linked and has an email, plus every parent/guardian
    linked via families.StudentParentRelation whose own portal account
    likewise has an email.

    Deliberately skips anyone with no linked portal account/email rather
    than inventing a new contact concept - "only send to recipients for
    whom the application already has a valid email relationship" is
    exactly what Profile.user_id being unset (common for a Student created
    without ever activating a portal login) already represents.
    """
    recipients = []

    student_user = student.profile.user
    if student_user and student_user.email:
        recipients.append({"email": student_user.email, "is_parent": False})

    from families.models import StudentParentRelation

    parent_links = StudentParentRelation.objects.filter(student=student).select_related("parent__profile")
    for link in parent_links:
        parent_user = link.parent.profile.user
        if parent_user and parent_user.email:
            recipients.append({"email": parent_user.email, "is_parent": True})

    return recipients


def _queue_result_published_notifications(examination, student_ids):
    """
    Queues one result-published email per eligible recipient (see
    _resolve_result_notification_recipients) for every student in
    student_ids, via the existing async outbox (notifications.services.
    queue_email) - the exact same call accounts.views.ForgotPasswordView
    already uses, so no second notification mechanism is introduced.

    Content is deliberately minimal - exam name only, never marks/grades/
    percentage - the recipient must log in to the existing authenticated
    portal (StudentReportCardView / parent_portal's child-results views)
    to see the actual result.

    Idempotency: this is only ever called from inside publish_examination()'s
    own atomic block, which itself can only run once per Examination (see
    the is_published guard below) - so this function can never run twice
    for the same examination, and no separate dedupe key is needed.

    Must NOT be wrapped in a broad except/pass: queue_email() only writes
    an EmailOutboxEvent row and defers a Celery dispatch via
    transaction.on_commit() - it never sends an email synchronously, so
    anything it raises here is a genuine programming/data error (e.g. a
    database problem), not an "email failed to send" case. Letting it
    propagate (and roll back this function's caller's transaction, same as
    any other failure inside that transaction) is correct; actual delivery
    failures happen later, asynchronously, in tasks.send_outbox_email, and
    are handled entirely by its own retry/failure state machine.
    """
    from notifications.services import queue_email
    from students.models import Student

    students_by_id = {s.id: s for s in Student.objects.filter(id__in=student_ids).select_related("profile")}

    for student_id in student_ids:
        student = students_by_id.get(student_id)
        if student is None:
            continue
        full_name = f"{student.profile.first_name} {student.profile.last_name}"

        for recipient in _resolve_result_notification_recipients(student):
            if recipient["is_parent"]:
                subject = f"Examination results available for {full_name}"
                body = (
                    f"The examination results for {full_name} ({examination.name}) are now available.\n\n"
                    f"Please log in to the parent portal to view the results:\n"
                    f"{_build_portal_link('/dashboard/parent-portal/results')}"
                )
            else:
                subject = "Your examination results are available"
                body = (
                    f"Your examination results for {examination.name} are now available.\n\n"
                    f"Please log in to view your results:\n"
                    f"{_build_portal_link('/dashboard/examinations/results')}"
                )

            queue_email(to_email=recipient["email"], subject=subject, body=body)


class IncompleteMarks(serializers.ValidationError):
    """Publishing was refused because some required marks are missing. ``report`` says which."""

    def __init__(self, report):
        self.report = report
        super().__init__({
            "non_field_errors": [
                f"{report['missing']} mark(s) are still missing. Enter them, or mark the student absent, medical "
                "or exempt, before publishing."
            ],
            "code": "incomplete_marks",
            "missing": report["missing"],
            "gaps": report["gaps"][:50],
        })


class ApprovalIncomplete(serializers.ValidationError):
    """Publishing was refused because marks approval is on and some papers are not controller-approved for their
    current marks. ``papers`` says which."""

    def __init__(self, papers):
        self.papers = papers
        super().__init__({
            "non_field_errors": [
                f"{len(papers)} paper(s) are not approved by the examination controller yet. "
                "Every paper needs final approval before results can be published."
            ],
            "code": "approval_incomplete",
            "pending": len(papers),
            "papers": papers[:100],
        })


def publish_examination(examination, *, incomplete_reason="", on_incomplete=None, published_by_user_id=None,
                        on_published=None):
    """
    Atomically snapshots every participating student's result into ExamResult, marks the examination published,
    and queues the result-published notifications, all in one transaction (see _queue_result_published_notifications).

    Before anything is written, every required student must have marks or an explicit status on every paper
    (examinations.results.completeness). If marks are missing, publishing is refused with IncompleteMarks, unless
    ``incomplete_reason`` is given: then the gaps are published as before (the paper does not count for that
    student) and the caller records the reason and the gaps in the audit log. Returns the examination; its ``completeness_report`` says what was missing.

    ``on_incomplete(examination, report, reason)`` is called inside the same transaction, after the results are
    written, whenever marks were missing and a reason allowed publishing. It must record the exception (and raise if
    it cannot): an exception that raises rolls the whole publish back, so results never go out without their record.

    ``published_by_user_id`` is saved together with ``is_published``. ``on_published(examination, result_count)`` is
    called inside the same transaction on every successful publish (after ``on_incomplete``); it records the normal
    publication and, like ``on_incomplete``, rolls everything back if it raises.

    The examination row is locked for the whole publish, so two people publishing at once cannot both succeed:
    the second sees it already published.
    """
    from django.db import IntegrityError
    from django.utils import timezone

    from .models import ExamMark, ExamResult, Examination
    from .results import completeness, results_for

    try:
        with transaction.atomic():
            examination = Examination.objects.select_for_update().get(pk=examination.pk)
            if examination.is_published:
                raise serializers.ValidationError({"non_field_errors": ["This examination is already published."]})

            from .malpractice import undecided_count

            open_cases = undecided_count(examination)
            if open_cases:
                raise serializers.ValidationError(
                    {"non_field_errors": [f"{open_cases} malpractice case(s) are still undecided. Decide them before publishing."]}
                )

            student_ids = list(
                ExamMark.objects.filter(exam_schedule__examination=examination).values_list("student_id", flat=True).distinct()
            )
            if not student_ids:
                raise serializers.ValidationError({"non_field_errors": ["No marks have been entered for this examination yet."]})

            report = completeness(examination)
            reason = (incomplete_reason or "").strip()
            if not report["complete"] and not reason:
                raise IncompleteMarks(report)

            # Marks approval: every paper must be controller-approved for its current marks. A reason for
            # publishing with missing marks never stands in for approval.
            from .approval import enabled as approval_enabled, unapproved_papers

            if approval_enabled():
                pending = unapproved_papers(examination)
                if pending:
                    raise ApprovalIncomplete(pending)

            from students.models import Student

            students = list(Student.objects.filter(id__in=student_ids))
            results_by_student = results_for(examination, students)

            published_student_ids, results_to_create = [], []
            for student in students:
                result = results_by_student.get(student.id)
                if result is None:
                    continue
                results_to_create.append(ExamResult(
                    examination=examination, student=student, academic_year=examination.academic_year,
                    total_marks_obtained=result["total_marks_obtained"], total_max_marks=result["total_max_marks"],
                    percentage=result["percentage"], overall_grade=result["overall_grade"], is_pass=result["is_pass"],
                    subject_breakdown=result["subject_breakdown"],
                ))
                published_student_ids.append(student.id)
            ExamResult.objects.bulk_create(results_to_create)

            examination.is_published = True
            examination.published_at = timezone.now()
            # Who published is saved with the flag itself, so it can never be missing from a published examination.
            examination.published_by_user_id = published_by_user_id
            examination.save(update_fields=["is_published", "published_at", "published_by_user_id", "updated_at"])
            if not report["complete"] and on_incomplete is not None:
                on_incomplete(examination, report, reason)
            if on_published is not None:
                # The normal publication record, in the same transaction: if it cannot be written, nothing is published.
                on_published(examination, len(results_to_create))
            # Only outbox rows are written here; the emails go out after commit (see queue_email).
            _queue_result_published_notifications(examination, published_student_ids)
    except IntegrityError:
        # The transaction is rolled back. Work out why from what is in the database now, outside it.
        logger.exception("Integrity error while publishing examination %s", examination.pk)
        if Examination.objects.filter(pk=examination.pk, is_published=True).exists():
            raise serializers.ValidationError({"non_field_errors": ["These results were just published by someone else."]})
        if ExamResult.objects.filter(examination_id=examination.pk).exists():
            raise serializers.ValidationError({"non_field_errors": [
                "Results already exist for this examination although it is not marked published. Nothing was changed; "
                "ask support to check this examination."
            ]})
        raise serializers.ValidationError({"non_field_errors": ["The results could not be published. Nothing was changed; try again."]})
    examination.completeness_report = report
    return examination


# --- Report Cards, Transcripts & Academic Record Helpers -------------------

def get_institution_summary():
    """
    Returns institutional branding and contact information for the current tenant.
    Combines Organization (public tenant row) and InstitutionProfile (tenant schema).
    """
    from django.db import connection
    from profiles.models import InstitutionProfile

    tenant = getattr(connection, "tenant", None)
    if not tenant or getattr(tenant, "schema_name", None) == "public":
        return {
            "name": "Institution",
            "address": "",
            "phone": "",
            "email": "",
            "website": "",
            "tagline": "",
            "logo_url": None,
        }

    profile = InstitutionProfile.objects.filter(organization_id=tenant.id).first()
    logo_url = None
    if profile and profile.logo:
        try:
            logo_url = profile.logo.url
        except Exception:
            logo_url = None

    return {
        "name": tenant.name,
        "address": getattr(tenant, "address", "") or "",
        "phone": getattr(tenant, "phone", "") or "",
        "email": getattr(tenant, "email", "") or "",
        "website": getattr(profile, "website", "") or "",
        "tagline": getattr(profile, "tagline", "") or "",
        "logo_url": logo_url,
    }


def calculate_gpa(subject_breakdown, academic_year):
    """
    Weighted GPA calculation according to school grading configuration:
    GPA = round(sum(grade_point * credits) / sum(credits), 2)

    Rules:
    - GradeBoundary.grade_point is nullable Decimal.
    - Subject.credits is Decimal (defaults to 1.0).
    - If GradeBoundaries do not exist for the academic year, or ANY boundary in that
      academic year has grade_point is None: return None (GPA is unconfigured).
    - If any graded subject in subject_breakdown has no matching boundary, or its
      matching boundary has grade_point is None: return None.
    - If a subject is marked absent or percentage/marks are None: result is incomplete,
      return None.
    - Never silently treat missing grade points as zero.
    - Returns float rounded to 2 decimal places, or None.
    """
    if not subject_breakdown:
        return None

    from academics.models import Subject
    from .models import GradeBoundary

    boundaries = list(GradeBoundary.objects.filter(academic_year=academic_year).order_by("-min_percentage"))
    if not boundaries:
        return None

    # If school hasn't configured grade_point on all boundaries for this year, GPA is unavailable
    if any(b.grade_point is None for b in boundaries):
        return None

    subject_ids = [s.get("subject") for s in subject_breakdown if s.get("subject")]
    subjects_by_id = {
        str(sub.id): sub for sub in Subject.objects.filter(id__in=subject_ids)
    }

    from .results import round_pct

    weighted_points = Decimal("0")
    total_credits = Decimal("0")

    for item in subject_breakdown:
        if item.get("is_absent") or item.get("percentage") is None or item.get("grade") is None:
            return None

        # Find matching boundary by grade label, or by percentage
        matching_boundary = None
        for b in boundaries:
            if b.grade_label == item.get("grade"):
                matching_boundary = b
                break
        if not matching_boundary:
            exact_pct = Decimal(str(item.get("percentage")))
            for b in boundaries:
                if b.min_percentage <= exact_pct <= b.max_percentage:
                    matching_boundary = b
                    break

        if not matching_boundary or matching_boundary.grade_point is None:
            return None

        sub_obj = subjects_by_id.get(str(item.get("subject")))
        credits = Decimal(str(sub_obj.credits)) if sub_obj and sub_obj.credits is not None else Decimal("1")
        if credits <= 0:
            continue

        weighted_points += Decimal(str(matching_boundary.grade_point)) * credits
        total_credits += credits

    if total_credits == 0:
        return None

    return float(round_pct(weighted_points / total_credits))


def get_student_attendance_summary(student_id, academic_year=None):
    """
    Retrieves student attendance summary and percentage via attendance.services.
    """
    from attendance.models import AttendanceSettings, StudentAttendance
    from attendance.services import calculate_attendance_percentage

    qs = StudentAttendance.objects.filter(student_id=student_id).select_related("session")
    if academic_year:
        qs = qs.filter(session__academic_year=academic_year)

    counts = {}
    total_days = 0
    for row in qs:
        counts[row.status] = counts.get(row.status, 0) + 1
        total_days += 1

    try:
        settings = AttendanceSettings.get_solo()
        percentage = calculate_attendance_percentage(counts, settings)
    except Exception:
        percentage = None

    return {
        "percentage": percentage,
        "total_days": total_days,
        "present_days": counts.get("present", 0),
        "absent_days": counts.get("absent", 0),
        "late_days": counts.get("late", 0),
        "half_days": counts.get("half_day", 0),
        "leave_days": counts.get("leave", 0),
        "status_counts": counts,
    }


def get_student_promotion_summary(student_id, academic_year):
    """
    Returns the latest non-reversed promotion transition record where
    source_academic_year matches the given academic year.
    """
    from students.models import PromotionRecord

    records = (
        PromotionRecord.objects.filter(
            student_id=student_id,
            source_academic_year=academic_year,
        )
        .exclude(action="reversed")
        .select_related("source_level", "target_level", "target_section")
        .order_by("-created_at")
    )
    for rec in records:
        if not hasattr(rec, "reversal"):
            return {
                "action": rec.action,
                "action_display": rec.get_action_display(),
                "source_level": rec.source_level.name if rec.source_level else None,
                "target_level": rec.target_level.name if rec.target_level else None,
                "target_section": rec.target_section.name if rec.target_section else None,
                "target_academic_year": rec.target_academic_year or None,
                "reason": rec.reason or None,
                "date": rec.created_at.date().isoformat() if rec.created_at else None,
            }
    return None


def get_student_remarks(student_id, academic_year):
    """
    Returns remarks entered for the student in this academic year
    (from exam marks or academic records).
    """
    from .models import ExamMark

    marks_with_remarks = (
        ExamMark.objects.filter(
            student_id=student_id,
            exam_schedule__academic_year=academic_year,
        )
        .exclude(remarks="")
        .select_related("exam_schedule__subject", "exam_schedule__examination")
    )

    remarks_list = []
    for mark in marks_with_remarks:
        remarks_list.append({
            "subject": mark.exam_schedule.subject.name,
            "examination": mark.exam_schedule.examination.name,
            "remarks": mark.remarks,
        })
    return remarks_list


def sort_academic_years(year_strings):
    """
    Sorts academic year strings chronologically using academics.AcademicYear.start_date
    with fallback to numeric/lexical sorting.
    """
    from academics.models import AcademicYear
    import re

    years_list = list(set(year_strings))
    ay_map = {ay.name: ay.start_date for ay in AcademicYear.objects.filter(name__in=years_list)}

    def sort_key(y_str):
        if y_str in ay_map and ay_map[y_str]:
            return (0, ay_map[y_str].isoformat())
        match = re.search(r"\d{4}", y_str)
        if match:
            return (1, f"{int(match.group(0)):04d}_{y_str}")
        return (2, y_str)

    return sorted(years_list, key=sort_key)


def user_can_access_student_report(request, student):
    """
    Object-level authorization for Student Report Card and Academic Transcript:
    - Superuser / Owner: True
    - Student: True if viewing their own record
    - Parent: True if caller has parent record linked to this student AND has 'view_child_results' permission
    - Staff: Requires 'view_results' permission. If instructor, requires teaching assignment for one of student's sections.
    """
    if is_owner(request):
        return True

    own_student = get_student_for_user(request.user)
    if own_student is not None:
        return own_student.id == student.id

    from parent_portal.services import get_child_for_parent, get_parent_for_user
    parent = get_parent_for_user(request.user)
    if parent is not None:
        from roles.permissions import HasPermission
        if not HasPermission("view_child_results").has_permission(request, None):
            return False
        return get_child_for_parent(parent, student.id) is not None

    from roles.permissions import HasPermission
    if not HasPermission("view_results").has_permission(request, None):
        return False

    return user_can_access_student_result(request, student)


def get_student_co_scholastic_summary(student_id, academic_year=None):
    """
    Returns co-scholastic grades for a student across all activities and examinations in an academic year.
    """
    from .models import CoScholasticGrade

    qs = CoScholasticGrade.objects.filter(student_id=student_id).select_related(
        "activity", "examination"
    )
    if academic_year:
        qs = qs.filter(examination__academic_year=academic_year)
    qs = qs.order_by("examination__start_date", "activity__order", "activity__name")

    results = []
    for g in qs:
        results.append(
            {
                "id": str(g.id),
                "activity_id": str(g.activity_id),
                "activity_name": g.activity.name,
                "activity_code": g.activity.code,
                "grade": g.grade,
                "remarks": g.remarks,
                "examination_id": str(g.examination_id),
                "examination_name": g.examination.name,
            }
        )
    return results


def get_student_term_weightage_summary(student_id, academic_year, level_id=None):
    """
    Consolidates multiple published examination results for a student according
    to the configured TermWeightage rules for their class level and academic year.
    """
    from .models import ExamResult, GradeBoundary, TermWeightage

    if not level_id:
        return {"is_configured": False, "examinations": [], "subjects": [], "overall": None}

    weightages = list(
        TermWeightage.objects.filter(
            academic_year=academic_year, level_id=level_id
        ).select_related("examination")
    )
    if not weightages:
        return {"is_configured": False, "examinations": [], "subjects": [], "overall": None}

    total_weightage = sum(w.weightage_percentage for w in weightages)

    exam_ids = [w.examination_id for w in weightages]
    results = {
        r.examination_id: r
        for r in ExamResult.objects.filter(
            student_id=student_id, academic_year=academic_year, examination_id__in=exam_ids
        )
    }

    from .results import Grading, dec, round_pct

    grading = Grading(academic_year)

    def grade_for(pct):
        return grading.grade(pct)[0] if pct is not None else None

    subject_map = {}
    exam_info_list = []
    for w in weightages:
        exam = w.examination
        w_pct = float(w.weightage_percentage)
        exam_info_list.append(
            {
                "examination_id": str(exam.id),
                "examination_name": exam.name,
                "weightage_percentage": w_pct,
                "is_published": exam.id in results,
            }
        )
        res = results.get(exam.id)
        if not res:
            continue
        for sub in res.subject_breakdown:
            sub_id = sub.get("subject")
            if not sub_id:
                continue
            if sub_id not in subject_map:
                subject_map[sub_id] = {
                    "subject_id": sub_id,
                    "subject_name": sub.get("subject_name", ""),
                    "terms": [],
                }
            s_pct = sub.get("percentage")
            weighted_pct = (
                float(round_pct(dec(s_pct) * w.weightage_percentage / 100)) if s_pct is not None else None
            )
            subject_map[sub_id]["terms"].append(
                {
                    "examination_id": str(exam.id),
                    "examination_name": exam.name,
                    "weightage": w_pct,
                    "percentage": s_pct,
                    "weighted_percentage": weighted_pct,
                    "is_pass": sub.get("is_pass", False),
                }
            )

    subjects_summary = []
    overall_weighted_sums = []

    for sub_id, data in subject_map.items():
        valid_terms = [t for t in data["terms"] if t["weighted_percentage"] is not None]
        if valid_terms:
            sub_weightage_sum = sum((dec(t["weightage"]) for t in valid_terms), Decimal("0"))
            weighted_total = sum((dec(t["weighted_percentage"]) for t in valid_terms), Decimal("0"))
            consolidated_pct = (
                float(round_pct(weighted_total / sub_weightage_sum * 100))
                if sub_weightage_sum > 0
                else 0.0
            )
            grade = grade_for(consolidated_pct)
            is_pass = all(t["is_pass"] for t in valid_terms) and consolidated_pct >= 33.0
            subjects_summary.append(
                {
                    "subject_id": sub_id,
                    "subject_name": data["subject_name"],
                    "terms": data["terms"],
                    "consolidated_percentage": consolidated_pct,
                    "consolidated_grade": grade,
                    "is_pass": is_pass,
                }
            )
            overall_weighted_sums.append(consolidated_pct)

    overall_pct = (
        float(round_pct(sum((dec(p) for p in overall_weighted_sums), Decimal("0")) / len(overall_weighted_sums)))
        if overall_weighted_sums
        else None
    )
    overall_grade = grade_for(overall_pct)

    return {
        "is_configured": True,
        "total_weightage_configured": float(total_weightage),
        "examinations": exam_info_list,
        "subjects": subjects_summary,
        "overall": {
            "percentage": overall_pct,
            "grade": overall_grade,
        },
    }


def build_student_report_card(student, academic_year=None):
    """
    Builds the complete single-student, single-academic-year Report Card payload.
    Never recalculates published ExamResult snapshots.
    """
    from django.utils import timezone
    from academics.models import Subject
    from .models import ExaminationSettings
    from .models import ExamResult, GradeBoundary

    # Resolve academic year if not provided
    if not academic_year:
        current_enrollment = student.enrollments.filter(is_current=True).first()
        if current_enrollment:
            academic_year = current_enrollment.academic_year
        else:
            latest_result = ExamResult.objects.filter(student=student).order_by("-published_at").first()
            academic_year = latest_result.academic_year if latest_result else "Current"

    enrollment = student.enrollments.filter(academic_year=academic_year).select_related("level", "section").first()
    if not enrollment:
        enrollment = student.enrollments.filter(is_current=True).select_related("level", "section").first()

    results_qs = (
        ExamResult.objects.filter(student=student, academic_year=academic_year)
        .select_related("examination", "examination__exam_type")
        .order_by("examination__start_date")
    )

    boundaries = list(GradeBoundary.objects.filter(academic_year=academic_year).order_by("-min_percentage"))
    has_gp = bool(boundaries) and not any(b.grade_point is None for b in boundaries)

    # Pre-fetch all referenced subjects for credits
    all_subject_ids = set()
    for res in results_qs:
        for item in res.subject_breakdown:
            if item.get("subject"):
                all_subject_ids.add(item["subject"])
    subjects_map = {
        str(sub.id): sub
        for sub in Subject.objects.filter(id__in=all_subject_ids)
    }

    examinations_data = []
    total_obtained_sum = Decimal("0")
    total_max_sum = Decimal("0")
    exam_gpas = []

    for res in results_qs:
        enriched_breakdown = []
        for item in res.subject_breakdown:
            sub_id = str(item.get("subject", ""))
            sub_obj = subjects_map.get(sub_id)
            credits = float(sub_obj.credits) if sub_obj and sub_obj.credits is not None else 1.0

            grade_point = None
            if has_gp and item.get("grade"):
                for b in boundaries:
                    if b.grade_label == item.get("grade"):
                        grade_point = float(b.grade_point)
                        break

            enriched_breakdown.append({
                **item,
                "credits": credits,
                "grade_point": grade_point,
            })

        exam_gpa = calculate_gpa(res.subject_breakdown, academic_year)
        if exam_gpa is not None:
            exam_gpas.append(exam_gpa)

        total_obtained_sum += res.total_marks_obtained
        total_max_sum += res.total_max_marks

        examinations_data.append({
            "id": str(res.id),
            "examination": str(res.examination_id),
            "examination_name": res.examination.name,
            "exam_type": res.examination.exam_type.name if res.examination.exam_type else "",
            "academic_year": res.academic_year,
            "total_marks_obtained": float(res.total_marks_obtained),
            "total_max_marks": float(res.total_max_marks),
            "percentage": float(res.percentage),
            "overall_grade": res.overall_grade,
            "is_pass": res.is_pass,
            "gpa": exam_gpa,
            "subject_breakdown": enriched_breakdown,
            "published_at": res.published_at.isoformat() if res.published_at else None,
        })

    from .results import dec, percent, round_pct

    # Same rounding as published results (examinations.results): Decimal, half up, 2 places.
    overall_pct_exact = percent(total_obtained_sum, total_max_sum) if total_max_sum > 0 else None
    overall_percentage = float(overall_pct_exact) if overall_pct_exact is not None else None
    overall_grade = None
    if overall_pct_exact is not None:
        for b in boundaries:
            if b.min_percentage <= overall_pct_exact <= b.max_percentage:
                overall_grade = b.grade_label
                break

    overall_gpa = None
    if has_gp and exam_gpas and len(exam_gpas) == len(examinations_data):
        overall_gpa = float(round_pct(sum((dec(g) for g in exam_gpas), Decimal("0")) / len(exam_gpas)))

    all_passed = bool(examinations_data) and all(e["is_pass"] for e in examinations_data)

    attendance = get_student_attendance_summary(student.id, academic_year)
    promotion = get_student_promotion_summary(student.id, academic_year)
    remarks = get_student_remarks(student.id, academic_year)
    institution = get_institution_summary()
    co_scholastic = get_student_co_scholastic_summary(student.id, academic_year=academic_year)
    term_weightage = get_student_term_weightage_summary(
        student.id,
        academic_year=academic_year,
        level_id=enrollment.level_id if enrollment else None,
    )

    return {
        "institution": institution,
        "student": {
            "id": str(student.id),
            "full_name": f"{student.profile.first_name} {student.profile.last_name}",
            "enrollment_id": student.enrollment_id,
            "date_of_birth": student.profile.date_of_birth.isoformat() if student.profile.date_of_birth else None,
            "gender": student.profile.gender or None,
            "level": enrollment.level.name if enrollment and enrollment.level else None,
            "section": enrollment.section.name if enrollment and enrollment.section else None,
            "status": student.status,
        },
        "academic_year": academic_year,
        "examinations": examinations_data,
        "summary": {
            "total_marks_obtained": float(total_obtained_sum),
            "total_max_marks": float(total_max_sum),
            "percentage": overall_percentage,
            "overall_grade": overall_grade,
            "gpa": overall_gpa,
            "is_pass": all_passed,
            "total_exams": len(examinations_data),
        },
        "attendance": attendance,
        "promotion": promotion,
        "remarks": remarks,
        "co_scholastic": co_scholastic,
        "term_weightage": term_weightage,
        "card_style": ExaminationSettings.load().report_card_style,
        "generated_at": timezone.now().isoformat(),
    }


def build_student_transcript(student):
    """
    Builds the official multi-year Academic Transcript across all eligible
    academic years where student has enrollments or published results.
    Chronologically ordered from earliest to latest.
    """
    from django.utils import timezone
    from .models import ExamResult

    enrollment_years = list(student.enrollments.values_list("academic_year", flat=True))
    result_years = list(ExamResult.objects.filter(student=student).values_list("academic_year", flat=True))
    all_years = list(set(enrollment_years + result_years))
    sorted_years = sort_academic_years(all_years)

    years_data = []
    total_obtained_all = Decimal("0")
    total_max_all = Decimal("0")
    total_credits_attempted = 0.0
    total_credits_earned = 0.0
    valid_year_gpas = []

    for year in sorted_years:
        report = build_student_report_card(student, academic_year=year)
        summary = report["summary"]
        examinations = report["examinations"]
        enrollment_info = report["student"]
        attendance = report["attendance"]
        promotion = report["promotion"]

        # Track credits
        for exam in examinations:
            for sub in exam.get("subject_breakdown", []):
                cr = float(sub.get("credits", 1.0) or 1.0)
                total_credits_attempted += cr
                if sub.get("is_pass"):
                    total_credits_earned += cr

        total_obtained_all += Decimal(str(summary["total_marks_obtained"]))
        total_max_all += Decimal(str(summary["total_max_marks"]))
        if summary.get("gpa") is not None:
            valid_year_gpas.append(summary["gpa"])

        years_data.append({
            "academic_year": year,
            "level": enrollment_info.get("level"),
            "section": enrollment_info.get("section"),
            "examinations": examinations,
            "summary": summary,
            "attendance": attendance,
            "promotion": promotion,
        })

    from .results import dec, percent, round_pct

    cumulative_percentage = float(percent(total_obtained_all, total_max_all)) if total_max_all > 0 else None

    cgpa = (
        float(round_pct(sum((dec(g) for g in valid_year_gpas), Decimal("0")) / len(valid_year_gpas)))
        if (valid_year_gpas and len(valid_year_gpas) == len(years_data))
        else None
    )

    institution = get_institution_summary()

    return {
        "institution": institution,
        "student": {
            "id": str(student.id),
            "full_name": f"{student.profile.first_name} {student.profile.last_name}",
            "enrollment_id": student.enrollment_id,
            "date_of_birth": student.profile.date_of_birth.isoformat() if student.profile.date_of_birth else None,
            "gender": student.profile.gender or None,
            "admission_date": student.admission_date.isoformat() if student.admission_date else None,
            "status": student.status,
        },
        "years": years_data,
        "cumulative_summary": {
            "total_marks_obtained": float(total_obtained_all),
            "total_max_marks": float(total_max_all),
            "cumulative_percentage": cumulative_percentage,
            "cgpa": cgpa,
            "total_credits_attempted": round(total_credits_attempted, 1),
            "total_credits_earned": round(total_credits_earned, 1),
            "total_years": len(years_data),
            "status": student.status,
        },
        "issuance": {
            "issued_date": timezone.localdate().isoformat(),
            "signatories": [
                {"title": "Class Teacher"},
                {"title": "Academic Coordinator"},
                {"title": "Principal / Head of Institution"},
            ],
        },
        "generated_at": timezone.now().isoformat(),
    }

