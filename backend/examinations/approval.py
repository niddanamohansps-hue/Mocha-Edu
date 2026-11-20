"""
Marks approval: teacher -> HOD -> examination controller, for schools that turn it on
(ExaminationSettings.require_marks_approval). With the setting off nothing here runs, except
``audit_published_result_refresh`` (called by marks.refresh_published_result), which records a published result
before it changes.

State machine (MarksSubmission.state), one submission per paper (ExamSchedule):

    draft / returned --submit--> submitted --hod_approve--> hod_approved --controller_approve--> controller_approved
    submitted --hod_return--> returned           hod_approved --controller_return--> returned
    controller_approved --reopen--> returned     (unpublished examinations only)
    adjusted (grace / moderation / recheck on submitted or approved marks):
        before publication: controller_approved -> hod_approved (the controller must approve again);
                            submitted / hod_approved keep their state with the new marks
        after publication:  state unchanged; the result was already refreshed and is visible. The paper is flagged
                            for the controller's acknowledgment, which never gates or hides anything.

Version rules: ``submit`` from returned and every ``adjusted`` add 1; nothing else changes the version.
After ``adjusted`` the HOD approval carries to the new version, so the HOD approver can never be the controller.

Lock order, everywhere: Examination -> MarksSubmission -> ExamMark -> ExamResult. Publishing, transitions,
marks entry and adjustments all take the examination row first, so they cannot interleave.

Identity rules apply to everyone, the owner included: nobody reviews a paper they submitted, and the HOD who
approved a version is never its controller approver. The owner may act as HOD or controller without an
assignment; everyone else needs both the permission and an active assignment covering the paper.
"""
import hashlib
import json
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from .models import (
    ExamComponentMark, ExamMark, ExamResponsibility, ExamSchedule, Examination, ExaminationSettings,
    MarksSubmission, MarksSubmissionEvent,
)

State = MarksSubmission.State
Action = MarksSubmissionEvent.Action
Capacity = MarksSubmissionEvent.Capacity
UNDER_REVIEW = (State.SUBMITTED, State.HOD_APPROVED, State.CONTROLLER_APPROVED)
REASON_MAX = 500


class ApprovalError(APIException):
    """A refused approval action. The body carries a stable ``code`` for the client."""

    def __init__(self, code, message, http_status=status.HTTP_409_CONFLICT, **extra):
        self.status_code = http_status
        super().__init__(detail=message, code=code)
        # Keep native types in the body (numbers stay numbers, gap lists stay objects); APIException would
        # otherwise turn every value into a string.
        self.detail = {"error": message, "code": code, **extra}
        self.error_code = code


def enabled():
    return ExaminationSettings.load().require_marks_approval


# --- identity and scope ---------------------------------------------------------------------------------------

def _is_owner(request):
    from .services import is_owner

    return is_owner(request)


def _staff(request):
    from .services import get_staff_member_for_user

    return get_staff_member_for_user(request.user)


def _has(request, codename):
    from roles.permissions import HasPermission

    return HasPermission(codename).has_permission(request, None)


def _year_q(examination):
    """Responsibilities for the examination's academic year (by reference, or by name for older examinations)."""
    q = Q(academic_year__name=examination.academic_year)
    if examination.academic_year_ref_id:
        q |= Q(academic_year_id=examination.academic_year_ref_id)
    return q


def _valid_today():
    today = timezone.localdate()
    return Q(is_active=True, valid_from__lte=today) & (Q(valid_to__isnull=True) | Q(valid_to__gte=today))


def covering(kind, schedule):
    """Active, currently valid responsibilities of ``kind`` covering this paper."""
    qs = ExamResponsibility.objects.filter(_valid_today(), _year_q(schedule.examination), kind=kind)
    level_id = schedule.section.level_id
    if kind == ExamResponsibility.Kind.HOD:
        qs = qs.filter(subject_id=schedule.subject_id)
    return qs.filter(Q(level__isnull=True) | Q(level_id=level_id))


def _capacity_for(request, schedule, kind, permission):
    """The capacity the user acts in as HOD or controller, or an ApprovalError. Owners act without an assignment."""
    if _is_owner(request):
        return Capacity.OWNER
    out_of_scope = ApprovalError("out_of_scope", "You are not assigned to review this paper.", status.HTTP_403_FORBIDDEN)
    # The permission first: someone without it learns nothing about the paper (not even whether a HOD exists).
    if not _has(request, permission):
        raise out_of_scope
    covers = covering(kind, schedule)
    if kind == ExamResponsibility.Kind.HOD and not covers.exists():
        raise ApprovalError(
            "no_hod_assigned",
            f"No HOD is assigned for {schedule.subject.name}, {schedule.section.level.name}. "
            "An authorized HOD must be assigned before these marks can be reviewed.",
        )
    staff = _staff(request)
    if staff is None or not covers.filter(staff_member=staff).exists():
        raise out_of_scope
    return Capacity.HOD if kind == ExamResponsibility.Kind.HOD else Capacity.CONTROLLER


# --- marks fingerprint --------------------------------------------------------------------------------------

def _num(value):
    return None if value is None else format(Decimal(value).quantize(Decimal("0.01")), "f")


def paper_state(schedule):
    """A deterministic description of everything the paper's result depends on, its SHA-256, and the mark count."""
    components = list(schedule.components.order_by("id"))
    marks = list(ExamMark.objects.filter(exam_schedule=schedule).order_by("student_id"))
    parts = {}
    for cm in ExamComponentMark.objects.filter(mark__exam_schedule=schedule).order_by("mark_id", "component_id"):
        parts.setdefault(cm.mark_id, []).append([str(cm.component_id), _num(cm.marks_obtained), cm.is_absent])
    doc = {
        "paper": [str(schedule.id), _num(schedule.max_marks), _num(schedule.pass_marks)],
        "components": [[str(c.id), _num(c.max_marks), _num(c.pass_marks), c.requires_separate_pass] for c in components],
        "marks": [
            [str(m.student_id), _num(m.marks_obtained), m.is_absent, m.attendance, _num(m.grace_marks), parts.get(m.id, [])]
            for m in marks
        ],
    }
    raw = json.dumps(doc, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest(), len(marks), doc


def _gaps(schedule):
    from .results import completeness

    return completeness(schedule.examination, schedule_ids={schedule.id})["gaps"]


# --- rows and locks --------------------------------------------------------------------------------------------

def _lock_examination(examination_id):
    return Examination.objects.select_for_update().get(pk=examination_id)


def _ensure_submission(schedule, *, actor_user_id=None, request=None):
    """The paper's submission row, locked. Created as a draft from the current marks, with an ``initialized``
    event, the first time it is needed (idempotent: the examination lock is held by every caller)."""
    sub = MarksSubmission.objects.select_for_update().filter(schedule=schedule).first()
    if sub is not None:
        return sub
    digest, count, _ = paper_state(schedule)
    sub = MarksSubmission.objects.create(schedule=schedule, state=State.DRAFT, version=1, marks_digest=digest)
    MarksSubmissionEvent.objects.create(
        submission=sub, version=1, action=Action.INITIALIZED, from_state="", to_state=State.DRAFT,
        actor_user_id=actor_user_id, actor_capacity=Capacity.SYSTEM, marks_digest=digest, mark_count=count,
    )
    return MarksSubmission.objects.select_for_update().get(pk=sub.pk)


def initialize_examinations(request):
    """Turning approval on: every paper of every unpublished examination gets a draft submission built from its
    current marks. Nothing is submitted or approved on anyone's behalf, no mark changes, and running it again
    creates nothing new."""
    from core.audit import log_action_required

    created = 0
    with transaction.atomic():
        for exam_id in Examination.objects.filter(is_published=False).order_by("id").values_list("id", flat=True):
            exam = _lock_examination(exam_id)
            for schedule in ExamSchedule.objects.filter(examination=exam).select_related("examination").order_by("id"):
                if MarksSubmission.objects.filter(schedule=schedule).exists():
                    continue
                _ensure_submission(schedule, actor_user_id=getattr(request.user, "id", None))
                created += 1
        log_action_required(request, "marks_approval_initialized", "ExaminationSettings", None,
                            {"papers_initialized": created})
    return created


# --- transitions ---------------------------------------------------------------------------------------------

TRANSITIONS = {
    # action: (allowed from-states, to-state)
    Action.SUBMIT: ((State.DRAFT, State.RETURNED), State.SUBMITTED),
    Action.HOD_APPROVE: ((State.SUBMITTED,), State.HOD_APPROVED),
    Action.HOD_RETURN: ((State.SUBMITTED,), State.RETURNED),
    Action.CONTROLLER_APPROVE: ((State.HOD_APPROVED,), State.CONTROLLER_APPROVED),
    Action.CONTROLLER_RETURN: ((State.HOD_APPROVED,), State.RETURNED),
    Action.REOPEN: ((State.CONTROLLER_APPROVED,), State.RETURNED),
}
NEEDS_COMMENT = {Action.HOD_RETURN, Action.CONTROLLER_RETURN, Action.REOPEN}
AUDIT_ACTION = {
    Action.SUBMIT: "marks_submitted_for_review",
    Action.HOD_APPROVE: "marks_hod_approved",
    Action.HOD_RETURN: "marks_returned",
    Action.CONTROLLER_APPROVE: "marks_controller_approved",
    Action.CONTROLLER_RETURN: "marks_returned",
    Action.REOPEN: "marks_reopened",
    Action.ACKNOWLEDGE: "marks_adjustment_acknowledged",
}


def _clean(text):
    return str(text or "").strip()[:REASON_MAX]


def _parse_version(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def transition(request, schedule_id, action, *, expected_version=None, comment="", gap_reason=""):
    """Moves one paper through the workflow. Everything (state, history, audit, the paper's lock) is written in
    one transaction, after the locks are taken and every check is repeated on the locked rows."""
    from core.audit import log_action_required
    from .services import user_can_access_schedule

    if not enabled():
        raise ApprovalError("approval_not_enabled", "Marks approval is not turned on for this school.")
    if action not in TRANSITIONS and action != Action.ACKNOWLEDGE:
        raise ApprovalError("invalid_transition", "Unknown action.", status.HTTP_400_BAD_REQUEST)
    comment, gap_reason = _clean(comment), _clean(gap_reason)

    with transaction.atomic():
        schedule = ExamSchedule.objects.select_related("examination", "subject", "section__level").get(pk=schedule_id)
        exam = _lock_examination(schedule.examination_id)
        schedule.examination = exam
        sub = _ensure_submission(schedule, actor_user_id=request.user.id)

        # Authorization first: someone who may not act on this paper learns nothing about it (state or version).
        if action == Action.SUBMIT:
            if not (_is_owner(request) or (_has(request, "enter_marks") and user_can_access_schedule(request, schedule))):
                raise ApprovalError("out_of_scope", "You cannot submit marks for this paper.", status.HTTP_403_FORBIDDEN)
            capacity = Capacity.OWNER if _is_owner(request) else Capacity.TEACHER
        elif action in (Action.HOD_APPROVE, Action.HOD_RETURN):
            capacity = _capacity_for(request, schedule, ExamResponsibility.Kind.HOD, "review_marks")
        else:
            capacity = _capacity_for(request, schedule, ExamResponsibility.Kind.CONTROLLER, "approve_marks")

        version = _parse_version(expected_version)
        if version is None or version != sub.version:
            raise ApprovalError("stale_version", "These marks changed while you were looking at them. Reload and try again.",
                                current_version=sub.version, current_state=sub.state)

        if action == Action.ACKNOWLEDGE:
            if not exam.is_published or not sub.needs_acknowledgment:
                raise ApprovalError("invalid_transition", "There is no post-publication adjustment to acknowledge.",
                                    current_state=sub.state)
        elif exam.is_published:
            raise ApprovalError("exam_published", "These results are published. Approval steps no longer apply.")

        if action != Action.ACKNOWLEDGE:
            allowed_from, to_state = TRANSITIONS[action]
            if sub.state not in allowed_from:
                raise ApprovalError("invalid_transition", f"This paper is {sub.get_state_display().lower()}; "
                                    "that step is not possible now.", current_state=sub.state)
        else:
            to_state = sub.state
        if action in NEEDS_COMMENT and not comment:
            raise ApprovalError("comment_required", "Say what needs correcting.", status.HTTP_400_BAD_REQUEST)

        me = request.user.id
        digest, count, doc = paper_state(schedule)
        gaps = []

        if action == Action.SUBMIT:
            gaps = _gaps(schedule)
            if gaps and not gap_reason:
                raise ApprovalError("gap_reason_required",
                                    f"{len(gaps)} mark(s) are missing. Enter them, or give a reason for submitting without them.",
                                    status.HTTP_400_BAD_REQUEST, gaps=gaps[:50], missing=len(gaps))
        else:
            # Reviewers never act on marks that changed after they were submitted (or approved).
            if digest != sub.marks_digest:
                raise ApprovalError("marks_changed", "The marks changed after they were submitted. They must be submitted again.")
            if me == sub.submitted_by_user_id:
                raise ApprovalError("self_approval", "You submitted these marks, so someone else must review them.",
                                    status.HTTP_403_FORBIDDEN)
            if (action == Action.CONTROLLER_APPROVE and sub.hod_approved_version == sub.version
                    and me == sub.hod_decided_by_user_id):
                raise ApprovalError("same_approver", "You approved these marks as HOD; a different person must give the final approval.",
                                    status.HTTP_403_FORBIDDEN)

        from_state, now = sub.state, timezone.now()
        if action == Action.SUBMIT:
            if from_state == State.RETURNED:
                sub.version += 1
            sub.submitted_by_user_id, sub.submitted_at = me, now
            sub.hod_approved_version = sub.hod_decided_by_user_id = sub.hod_decided_at = None
            sub.controller_decided_by_user_id = sub.controller_decided_at = None
        elif action in (Action.HOD_APPROVE, Action.HOD_RETURN):
            sub.hod_decided_by_user_id, sub.hod_decided_at = me, now
            sub.hod_approved_version = sub.version if action == Action.HOD_APPROVE else None
        elif action in (Action.CONTROLLER_APPROVE, Action.CONTROLLER_RETURN, Action.REOPEN):
            sub.controller_decided_by_user_id, sub.controller_decided_at = me, now
        elif action == Action.ACKNOWLEDGE:
            sub.needs_acknowledgment = False
            sub.acknowledged_by_user_id, sub.acknowledged_at = me, now
        sub.state = to_state
        sub.marks_digest = digest
        sub.save()

        # Final approval locks the paper; reopening or returning an approved paper unlocks it for correction.
        if action == Action.CONTROLLER_APPROVE and not schedule.is_locked:
            ExamSchedule.objects.filter(pk=schedule.pk).update(is_locked=True, locked_at=now)
        elif action == Action.REOPEN:
            ExamSchedule.objects.filter(pk=schedule.pk).update(is_locked=False, locked_at=None)

        MarksSubmissionEvent.objects.create(
            submission=sub, version=sub.version, action=action, from_state=from_state, to_state=to_state,
            actor_user_id=me, actor_capacity=capacity, comment=comment, marks_digest=digest, mark_count=count,
            gaps=gaps, gap_reason=gap_reason if gaps else "",
            snapshot=doc["marks"] if action == Action.CONTROLLER_APPROVE else None,
        )
        log_action_required(request, AUDIT_ACTION[action], "ExamSchedule", schedule.id, {
            "examination": str(exam.id), "from": from_state, "to": to_state, "version": sub.version,
            "capacity": capacity, "comment": comment, "missing": len(gaps), "gap_reason": gap_reason if gaps else "",
        })
    return sub


def release_empty_drafts(schedules, request=None):
    """Before deleting papers (or their examination): a paper with no marks at all has nothing to protect, so its
    untouched draft submission (created when approval was turned on) is removed, with a required audit record.
    Papers with marks, or with any submission beyond the initial draft, keep their history and stay protected.
    Call inside the deleting transaction, so a refused delete keeps the drafts."""
    from core.audit import log_action_required

    for schedule in schedules:
        sub = MarksSubmission.objects.select_for_update().filter(schedule=schedule).first()
        if sub is None or sub.state != State.DRAFT or ExamMark.objects.filter(exam_schedule=schedule).exists():
            continue
        if sub.events.exclude(action=Action.INITIALIZED).exists():
            continue
        log_action_required(request, "marks_approval_draft_discarded", "ExamSchedule", schedule.id,
                            {"examination": str(schedule.examination_id), "submission": str(sub.id)})
        # Queryset deletes: the append-only guard on the model protects history, not these empty drafts.
        MarksSubmissionEvent.objects.filter(submission=sub).delete()
        MarksSubmission.objects.filter(pk=sub.pk).delete()


# --- guards used by the marks paths ----------------------------------------------------------------------------

def assert_marks_editable(schedule):
    """Called inside the marks-writing transaction. With approval on, marks under review are not edited directly
    (not even with manage_marks): the paper must be returned first."""
    if not enabled():
        return
    _lock_examination(schedule.examination_id)
    sub = MarksSubmission.objects.select_for_update().filter(schedule=schedule).first()
    if sub is not None and sub.state in UNDER_REVIEW:
        raise ApprovalError(
            "marks_under_review",
            f"These marks are {sub.get_state_display().lower()}. Ask for them to be returned before changing them.",
            status.HTTP_423_LOCKED, current_state=sub.state,
        )


def refuse_if_under_review(schedule):
    """Changing a paper's structure (maximum, pass marks, parts) while its marks are under review is refused."""
    if not enabled():
        return
    sub = MarksSubmission.objects.filter(schedule=schedule).only("state").first()
    if sub is not None and sub.state in UNDER_REVIEW:
        raise ApprovalError("marks_under_review", "This paper's marks are under review. Ask for them to be returned first.",
                            status.HTTP_423_LOCKED, current_state=sub.state)


def lock_for_adjustment(schedule):
    """Called first in a grace / recheck / moderation transaction: takes the examination and submission locks in
    the standard order, before the adjustment locks the marks."""
    if not enabled():
        return
    _lock_examination(schedule.examination_id)
    MarksSubmission.objects.select_for_update().filter(schedule=schedule).first()


def record_adjustment(schedule, *, request=None, user_id=None, kind="", ref_id="", reason=""):
    """After an authorized grace / moderation / recheck changed marks, inside the same transaction. Approved marks
    never keep an approval that no longer matches them."""
    from core.audit import log_action_required

    if not enabled():
        return
    sub = MarksSubmission.objects.select_for_update().filter(schedule=schedule).first()
    if sub is None or sub.state not in UNDER_REVIEW:
        return  # draft / returned marks are reviewed from scratch when they are submitted
    exam = Examination.objects.get(pk=schedule.examination_id)
    digest, count, _ = paper_state(schedule)
    from_state = sub.state
    sub.version += 1
    sub.marks_digest = digest
    if exam.is_published:
        # The refreshed result is already visible to families; this only asks the controller to take note.
        sub.needs_acknowledgment = True
        sub.acknowledged_by_user_id = sub.acknowledged_at = None
    elif sub.state == State.CONTROLLER_APPROVED:
        sub.state = State.HOD_APPROVED  # policy "controller": the controller approves the adjusted marks again
        sub.controller_decided_by_user_id = sub.controller_decided_at = None
    if sub.hod_approved_version is not None:
        # The HOD approval carries to the adjusted version, so that HOD can still never be the controller approver.
        sub.hod_approved_version = sub.version
    sub.save()
    actor = user_id if user_id is not None else getattr(getattr(request, "user", None), "id", None)
    MarksSubmissionEvent.objects.create(
        submission=sub, version=sub.version, action=Action.ADJUSTED, from_state=from_state, to_state=sub.state,
        actor_user_id=actor, actor_capacity=Capacity.SYSTEM, comment=_clean(f"{kind}: {reason}"),
        marks_digest=digest, mark_count=count,
    )
    log_action_required(request, "marks_adjusted_after_approval", "ExamSchedule", schedule.id, {
        "examination": str(exam.id), "kind": kind, "reference": str(ref_id), "reason": _clean(reason),
        "from": from_state, "to": sub.state, "version": sub.version, "published": exam.is_published,
        "actor_user_id": str(actor) if actor else None,
    })


# --- publication gate ------------------------------------------------------------------------------------------

def unapproved_papers(examination):
    """Inside the publish transaction (examination already locked): locks the submissions in id order and lists
    every paper that is not controller-approved for its current marks."""
    subs = {
        s.schedule_id: s
        for s in MarksSubmission.objects.select_for_update(of=("self",)).filter(schedule__examination=examination).order_by("id")
    }
    pending = []
    for schedule in ExamSchedule.objects.filter(examination=examination).select_related("subject", "section").order_by("date", "start_time", "id"):
        sub = subs.get(schedule.id)
        state = sub.state if sub else State.DRAFT
        reason = None
        if state != State.CONTROLLER_APPROVED:
            reason = state
        elif paper_state(schedule)[0] != sub.marks_digest:
            reason = "changed_after_approval"
        if reason:
            pending.append({"schedule": str(schedule.id), "subject": schedule.subject.name,
                            "section": schedule.section.name if schedule.section_id else "", "state": state, "reason": reason})
    return pending


# --- published result history (D5) ----------------------------------------------------------------------------

def audit_published_result_refresh(result, *, request=None, user_id=None, kind="", ref_id="", reason=""):
    """Required record of a published result's previous values, written before it is refreshed (same transaction)."""
    from core.audit import log_action_required

    log_action_required(request, "published_result_refreshed", "ExamResult", result.id, {
        "examination": str(result.examination_id), "student": str(result.student_id),
        "previous": {
            "total_marks_obtained": str(result.total_marks_obtained), "total_max_marks": str(result.total_max_marks),
            "percentage": str(result.percentage), "overall_grade": result.overall_grade, "is_pass": result.is_pass,
            "subject_breakdown": result.subject_breakdown,
        },
        "trigger": {"kind": kind, "reference": str(ref_id)}, "reason": _clean(reason),
        "actor_user_id": str(user_id) if user_id else None,
    })
