"""Evaluator assignment and the Exam Cell -> evaluator custody step (Feature C2, with the C2 corrections).

One PaperEvaluation per paper (examination + section + subject); its scripts reach the evaluator in one or more
EvaluationIssue rows:

    assign    an assigner (``assign_evaluators`` or a handover manager) names one active staff member with an active
              login as the paper's evaluator (BD-C2-2, M3). The subject teacher is suggested (BD-C2-1). Conflicts are
              warnings with the time they were checked, never refusals (BD-C2-3, M4). The evaluator can be changed
              only while no issue is open or acknowledged.
    issue     the assigner issues the scripts the Exam Cell holds and has not issued yet ("outstanding"). The first
              live issue is the original; one made after it, for scripts received later, is supplementary (H2). At
              most one issue waits for acknowledgment at a time. Every room batch holding the paper must have been
              received; open shortfalls or rooms with no batch need the warnings confirmed (BD-C2-5). Conflicts are
              checked again and recorded with the issue. The issuer cannot be the evaluator.
    cancel    before the evaluator acknowledges it, an assigner other than the evaluator (M2) cancels the open issue,
              with a reason. Only that issue changes; its scripts become outstanding again.
    acknowledge  only the evaluator, by their current login (M6), with counts for the open issue, each at most what
              it handed over. A shortfall needs a note and records one ``evaluator_missing_*`` discrepancy per short
              class against that issue (BD-C2-6), left open for C3. Missing scripts stay counted as issued, so they
              are never issued again.

    return    (C3) only the evaluator, by their current login, hands back everything they hold, in one return per
              paper (a supplementary one after a later issue). Each class at most what they hold; fewer needs a note.
              A return always closes their custody (it records what they held), and while it waits they may cancel it
              with a reason. They can enter the paper's marks while they hold scripts (BD-C3-1).
    receive   (C3) an assigner other than the evaluator receives the open return with the counts that arrived, each at
              most what was returned; a difference needs a note. Shortfalls are recorded then, against that return:
              ``return_short_*`` (held, not returned) and ``return_missing_*`` (returned, not received).

The evaluation's ``state`` summarises its live (not cancelled) issues and returns: none -> assigned; one open issue
-> issued; an open return -> returned; scripts all returned and received -> received_back; else
partially_acknowledged if any issue came up short, otherwise acknowledged. Its ``issued`` / ``acknowledged`` fields
describe the original issue only (older clients) and are never added to.

Locks, every write: settings (FOR SHARE) -> Examination -> PaperEvaluation; an issue then takes every ScriptBatch
holding the paper FOR SHARE in id order before it counts (H1). C1 receive/send/refuse/cancel hold a batch FOR UPDATE
and never wait for an Examination or a PaperEvaluation, and C1 prepare takes the Examination before any batch, so the
order has no cycle. Request keys (M1): permission first, then the key; a key already used for the same action on the
same record replays it, any other use of it is refused with 409.
"""
from django.db import connection, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from . import booking
from .handover import CLASSES, HandoverError, _count, _key, _lock_settings_enabled, _text, _version
from .models import (
    EvaluationEvent, EvaluationIssue, EvaluationReturn, ExamInvigilation, ExamSchedule, ExamSeat, PaperEvaluation,
    ScriptBatch,
    ScriptBatchLine, ScriptDiscrepancy,
)

RECEIVED_STATES = (ScriptBatch.State.RECEIVED, ScriptBatch.State.PARTIALLY_RECEIVED)
ACK_STATES = (EvaluationIssue.State.ACKNOWLEDGED, EvaluationIssue.State.PARTIALLY_ACKNOWLEDGED)
CONFIRM_CODES = ("open_discrepancies", "rooms_without_batch")


class Actor:
    def __init__(self, user, *, assigner=False, manager=False, viewer=False):
        self.user = user
        self.id = getattr(user, "id", None)
        self.name = user.get_username() if getattr(user, "is_authenticated", False) else ""
        self.assigner = assigner or manager
        self.manager = manager
        self.viewer = viewer or self.assigner


def _zero():
    return {c: 0 for c in CLASSES}


# --- reading ---------------------------------------------------------------------------------------------------


def _share_lock_batches(schedule_id):
    """H1: FOR SHARE on every batch holding this paper, in id order. A receipt (FOR UPDATE on its batch) that is
    under way finishes first; one that starts later waits for us. New batches need the Examination lock we hold."""
    b = connection.ops.quote_name(ScriptBatch._meta.db_table)
    l = connection.ops.quote_name(ScriptBatchLine._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT id FROM {b} WHERE id IN (SELECT batch_id FROM {l} WHERE schedule_id = %s) "
                       f"ORDER BY id FOR SHARE", [schedule_id])
        cursor.fetchall()


def held(schedule_id, *, lock=False):
    """What the Exam Cell holds for a paper, and what still stands in the way of issuing it.

    ``counts``: received scripts per class over the paper's received batch lines; ``pending_batches``: lines in a
    batch not received yet - both from one query. ``rooms_without_batch``: seated rooms with no batch.
    ``open_discrepancies``: C1 shortfalls on the paper's lines. With ``lock`` (issue), the batches are share-locked
    first, so all four describe the same moment."""
    if lock:
        _share_lock_batches(schedule_id)
    received = Q(batch__state__in=RECEIVED_STATES)
    agg = ScriptBatchLine.objects.filter(schedule_id=schedule_id).aggregate(
        pending=Count("pk", filter=~received),
        **{c: Sum(f"received_{c}", filter=received) for c in CLASSES})
    counts = {c: agg[c] or 0 for c in CLASSES}
    seated = set(ExamSeat.objects.filter(schedule_id=schedule_id).values_list("sitting_id", "room_id").distinct())
    batched = set(ScriptBatchLine.objects.filter(schedule_id=schedule_id)
                  .values_list("batch__sitting_id", "batch__room_id"))
    open_disc = ScriptDiscrepancy.objects.filter(line__schedule_id=schedule_id,
                                                 status=ScriptDiscrepancy.Status.OPEN).count()
    return {"counts": counts, "total": sum(counts.values()), "pending_batches": agg["pending"],
            "rooms_without_batch": len(seated - batched), "open_discrepancies": open_disc}


def issued_totals(ev):
    """Scripts handed over in live issues, per class. Missing ones stay counted: they are never issued again."""
    out = _zero()
    if ev is None:
        return out
    for counts in ev.issues.exclude(state=EvaluationIssue.State.CANCELLED).values_list("counts", flat=True):
        for c in CLASSES:
            out[c] += int(counts.get(c, 0))
    return out


def outstanding(ev, held_counts):
    """Received by the Exam Cell and not yet issued to the evaluator, per class."""
    issued = issued_totals(ev)
    return {c: max(0, held_counts[c] - issued[c]) for c in CLASSES}


def acknowledged_totals(ev):
    """What the evaluator acknowledged receiving, over live issues."""
    out = _zero()
    for got in ev.issues.filter(state__in=ACK_STATES).values_list("acknowledged", flat=True):
        for c in CLASSES:
            out[c] += int((got or {}).get(c, 0))
    return out


def returned_held(ev):
    """What live returns closed: each records everything the evaluator held when they returned."""
    out = _zero()
    for held_counts in ev.returns.exclude(state=EvaluationReturn.State.CANCELLED).values_list("held", flat=True):
        for c in CLASSES:
            out[c] += int(held_counts.get(c, 0))
    return out


def holding(ev):
    """C3: scripts the evaluator holds now - acknowledged and not yet handed back in a live return."""
    if ev is None:
        return _zero()
    acked, closed = acknowledged_totals(ev), returned_held(ev)
    return {c: max(0, acked[c] - closed[c]) for c in CLASSES}


def summary_state(ev):
    live = [s for s in ev.issues.values_list("state", flat=True) if s != EvaluationIssue.State.CANCELLED]
    if EvaluationIssue.State.ISSUED in live:
        return PaperEvaluation.State.ISSUED
    if not live:
        return PaperEvaluation.State.ASSIGNED
    returns = [s for s in ev.returns.values_list("state", flat=True) if s != EvaluationReturn.State.CANCELLED]
    if EvaluationReturn.State.RETURNED in returns:
        return PaperEvaluation.State.RETURNED
    if returns and not sum(holding(ev).values()):
        return PaperEvaluation.State.RECEIVED_BACK
    if EvaluationIssue.State.PARTIALLY_ACKNOWLEDGED in live:
        return PaperEvaluation.State.PARTIALLY_ACKNOWLEDGED
    return PaperEvaluation.State.ACKNOWLEDGED


def suggested_evaluator(schedule):
    """BD-C2-1: the paper's subject teacher in that section, when there is one."""
    from academics.models import SubjectAssignment

    a = (SubjectAssignment.objects.filter(section_id=schedule.section_id, subject_id=schedule.subject_id,
                                          instructor__isnull=False)
         .select_related("instructor__staff_member__profile").first())
    return a.instructor.staff_member if a else None


def _staff_name(staff):
    p = staff.profile
    name = f"{getattr(p, 'first_name', '') or ''} {getattr(p, 'last_name', '') or ''}".strip()
    return name or staff.employee_id


def _login(staff):
    """M6: the evaluator's login as it is now - (user id, whether staff and login are both active)."""
    user_id = getattr(staff.profile, "user_id", None)
    user = staff.profile.user if user_id else None
    return user_id, bool(staff.is_active and user is not None and user.is_active)


def conflicts(staff, schedule, *, when=None):
    """BD-C2-3 warnings (never refusals) for naming ``staff`` the evaluator of ``schedule``, stamped with the time
    they were checked (M4)."""
    checked = (when or timezone.now()).isoformat()
    out = []
    rooms = ExamSeat.objects.filter(schedule=schedule).values_list("sitting_id", "room_id").distinct()
    duty = Q(pk__in=[])
    for sitting_id, room_id in rooms:
        duty |= Q(sitting_id=sitting_id, room_id=room_id)
    if ExamInvigilation.objects.filter(duty, staff=staff).exists():
        out.append({"code": "invigilated", "message": "This person invigilated a room where this paper was written.",
                    "checked_at": checked})
    from families.models import StudentParentRelation

    students = ExamSeat.objects.filter(schedule=schedule).values_list("student_id", flat=True)
    if StudentParentRelation.objects.filter(parent__profile_id=staff.profile_id, student_id__in=students).exists():
        out.append({"code": "guardian", "message": "This person is a guardian of a student who sat this paper.",
                    "checked_at": checked})
    return out


def _person(staff):
    return {"id": str(staff.pk), "name": _staff_name(staff), "employee_id": staff.employee_id} if staff else None


def issue_dict(i):
    return {
        "id": str(i.pk), "number": i.number, "kind": i.kind, "state": i.state, "version": i.version,
        "counts": i.counts, "warnings": i.warnings, "issued_by": i.issued_by_name, "issued_at": i.issued_at,
        "acknowledged": i.acknowledged, "acknowledgment_note": i.acknowledgment_note,
        "acknowledged_by": i.acknowledged_by_name, "acknowledged_at": i.acknowledged_at,
        "cancellation_reason": i.cancellation_reason, "cancelled_by": i.cancelled_by_name,
        "cancelled_at": i.cancelled_at,
    }


def return_dict(r):
    return {
        "id": str(r.pk), "number": r.number, "kind": r.kind, "state": r.state, "version": r.version,
        "held": r.held, "counts": r.counts, "note": r.note, "returned_by": r.returned_by_name, "returned_at": r.returned_at,
        "received": r.received, "receipt_note": r.receipt_note, "received_by": r.received_by_name,
        "received_at": r.received_at, "cancellation_reason": r.cancellation_reason, "cancelled_by": r.cancelled_by_name,
        "cancelled_at": r.cancelled_at,
    }


def _is_evaluator(actor, ev):
    if not actor or not actor.id:
        return False
    current = getattr(ev.evaluator.profile, "user_id", None)
    return actor.id == current or actor.id == ev.evaluator_user_id


def evaluation_dict(ev, actor=None, held_counts=None):
    if ev is None:
        return None
    issues = list(ev.issues.order_by("number"))
    live = [i for i in issues if i.state != EvaluationIssue.State.CANCELLED]
    issued, acked = _zero(), _zero()
    for i in live:
        for c in CLASSES:
            issued[c] += int(i.counts.get(c, 0))
            if i.acknowledged:
                acked[c] += int(i.acknowledged.get(c, 0))
    open_issue = next((i for i in issues if i.state == EvaluationIssue.State.ISSUED), None)
    returns = list(ev.returns.order_by("number"))
    open_return = next((r for r in returns if r.state == EvaluationReturn.State.RETURNED), None)
    current = getattr(ev.evaluator.profile, "user_id", None)
    body = {
        "id": str(ev.pk), "schedule": str(ev.schedule_id), "state": ev.state, "version": ev.version,
        "evaluator": {"id": str(ev.evaluator_id), "name": ev.evaluator_name},
        "evaluator_login_changed": bool(ev.evaluator_user_id and current != ev.evaluator_user_id),
        "assignment_warnings": ev.assignment_warnings,
        "assigned_by": ev.assigned_by_name, "assigned_at": ev.assigned_at,
        # The original issue, as before (older clients). ``issues`` has every issue.
        "issued": ev.issued, "issue_warnings": ev.issue_warnings, "issued_by": ev.issued_by_name,
        "issued_at": ev.issued_at, "acknowledged": ev.acknowledged, "acknowledgment_note": ev.acknowledgment_note,
        "acknowledged_at": ev.acknowledged_at,
        "issues": [issue_dict(i) for i in issues],
        "open_issue": str(open_issue.pk) if open_issue else None,
        "returns": [return_dict(r) for r in returns],
        "open_return": str(open_return.pk) if open_return else None,
        "holding": holding(ev),
        "issued_total": issued, "acknowledged_total": acked,
        "you_are_evaluator": _is_evaluator(actor, ev),
    }
    if held_counts is not None:
        body["outstanding"] = {c: max(0, held_counts[c] - issued[c]) for c in CLASSES}
    return body


def _paper_info(s):
    return {"id": str(s.pk), "subject": s.subject.name, "section": str(s.section), "date": s.date,
            "examination": str(s.examination_id), "examination_name": s.examination.name,
            "examination_published": bool(s.examination.is_published)}


def _with_issues(qs):
    return qs.select_related("evaluator__profile").prefetch_related("issues", "returns")


def marking(schedule_id):
    """C3: marks entered for a paper (a mark or marked absent) against the students seated for it."""
    from .models import ExamMark

    expected = ExamSeat.objects.filter(schedule_id=schedule_id).values("student_id").distinct().count()
    entered = ExamMark.objects.filter(exam_schedule_id=schedule_id).filter(
        Q(marks_obtained__isnull=False) | Q(is_absent=True)).count()
    return {"entered": entered, "expected": expected}


def papers(examination_id, actor):
    """The Exam Cell view: every paper of the examination, what is held for it, the suggestion and the evaluation."""
    out = []
    schedules = (ExamSchedule.objects.filter(examination_id=examination_id)
                 .select_related("subject", "section", "examination").order_by("date", "subject__name"))
    evaluations = {e.schedule_id: e for e in _with_issues(PaperEvaluation.objects.filter(examination_id=examination_id))}
    with_lines = set(ScriptBatchLine.objects.filter(schedule__examination_id=examination_id)
                     .values_list("schedule_id", flat=True))
    for s in schedules:
        if s.pk not in with_lines and s.pk not in evaluations:
            continue  # no scripts have entered handover for this paper yet
        h = held(s.pk)
        ev = evaluations.get(s.pk)
        out.append({"paper": _paper_info(s), "held": h, "suggested": _person(suggested_evaluator(s)),
                    "outstanding": outstanding(ev, h["counts"]),
                    "evaluation": evaluation_dict(ev, actor, h["counts"])})
    return out


def _mine_qs(actor):
    if not actor.id:
        return PaperEvaluation.objects.none()
    return PaperEvaluation.objects.filter(evaluator__profile__user_id=actor.id)


def mine(actor):
    qs = _with_issues(_mine_qs(actor).select_related("schedule__subject", "schedule__section",
                                                       "schedule__examination")).order_by("-assigned_at")
    return [{"paper": _paper_info(e.schedule), "marking": marking(e.schedule_id),
             "evaluation": evaluation_dict(e, actor, held(e.schedule_id)["counts"])} for e in qs]


def waiting_for(actor):
    return EvaluationIssue.objects.filter(evaluation__in=_mine_qs(actor), state=EvaluationIssue.State.ISSUED).count()


def for_schedule(schedule_id):
    """For the marks page (BD-C2-4): who is assigned, if anyone, and (C3) whether scripts are still with them."""
    ev = PaperEvaluation.objects.filter(schedule_id=schedule_id).first()
    if ev is None:
        return None
    return {"evaluator": ev.evaluator_name, "state": ev.state, "scripts_with_evaluator": sum(holding(ev).values()),
            "return_waiting": ev.returns.filter(state=EvaluationReturn.State.RETURNED).exists()}


def may_enter_marks(user_id, schedule_id):
    """BD-C3-1: the paper's assigned evaluator (by their current and recorded login) while they hold its scripts."""
    if not user_id:
        return False
    ev = (PaperEvaluation.objects.filter(schedule_id=schedule_id, evaluator__profile__user_id=user_id,
                                         evaluator_user_id=user_id).prefetch_related("issues", "returns").first())
    return ev is not None and sum(holding(ev).values()) > 0


def evaluator_schedule_ids(user_id):
    """Papers whose scripts this person holds as evaluator now (for their paper list)."""
    if not user_id:
        return []
    out = []
    for ev in PaperEvaluation.objects.filter(evaluator__profile__user_id=user_id, evaluator_user_id=user_id,
                                             state__in=["acknowledged", "partially_acknowledged", "issued"]):
        if sum(holding(ev).values()):
            out.append(ev.schedule_id)
    return out


def history(ev):
    return [
        {"action": e.action, "from_state": e.from_state, "to_state": e.to_state, "version": e.version,
         "issue": str(e.issue_id) if e.issue_id else None, "actor": e.actor_name, "at": e.created_at,
         "note": e.note, "metadata": e.metadata}
        for e in EvaluationEvent.objects.filter(evaluation=ev).order_by("created_at", "version")
    ]


def visible(actor):
    qs = _with_issues(PaperEvaluation.objects.all())
    return qs if actor.viewer else qs.filter(Q(evaluator__profile__user_id=actor.id) | Q(evaluator_user_id=actor.id))


def open_issue_count():
    return EvaluationIssue.objects.filter(state=EvaluationIssue.State.ISSUED).count()


def open_return_count():
    """C3: returns sent by an evaluator and not yet received or cancelled. Switching handover off would strand them."""
    return EvaluationReturn.objects.filter(state=EvaluationReturn.State.RETURNED).count()


def publication_counts(examination_id):
    """M7 (BD10: information only): papers whose received scripts are not all issued, and issues still waiting for
    the evaluator's acknowledgment."""
    unissued = 0
    evaluations = {e.schedule_id: e for e in PaperEvaluation.objects.filter(examination_id=examination_id)}
    papers_ = set(ScriptBatchLine.objects.filter(schedule__examination_id=examination_id)
                  .values_list("schedule_id", flat=True))
    for schedule_id in papers_:
        h = held(schedule_id)
        if sum(outstanding(evaluations.get(schedule_id), h["counts"]).values()):
            unissued += 1
    waiting = EvaluationIssue.objects.filter(evaluation__examination_id=examination_id,
                                             state=EvaluationIssue.State.ISSUED).count()
    # C3 (warnings only): papers whose scripts are not back with the Exam Cell, and shortfalls still open.
    not_back = sum(1 for ev in evaluations.values()
                   if ev.state == PaperEvaluation.State.RETURNED or sum(holding(ev).values()))
    from .models import ScriptDiscrepancy

    open_shortfalls = ScriptDiscrepancy.objects.filter(
        Q(evaluation__examination_id=examination_id) | Q(line__schedule__examination_id=examination_id),
        status=ScriptDiscrepancy.Status.OPEN).count()
    return {"papers_not_fully_issued": unissued, "issues_awaiting_acknowledgment": waiting,
            "papers_scripts_not_returned": not_back, "open_shortfalls": open_shortfalls}


# --- writes -----------------------------------------------------------------------------------------------------


def _lock(evaluation_id=None, schedule=None):
    """settings -> Examination -> PaperEvaluation. Returns (schedule, evaluation or None)."""
    _lock_settings_enabled()
    if evaluation_id is not None:
        found = PaperEvaluation.objects.filter(pk=evaluation_id).values_list("examination_id", flat=True).first()
        if found is None:
            raise HandoverError("This evaluation was not found.", status=404, code="not_found")
        booking.lock_examinations([found], refuse_published=False)
        ev = (PaperEvaluation.objects.select_for_update(of=("self",))
              .select_related("schedule", "evaluator__profile").filter(pk=evaluation_id).first())
        if ev is None:
            raise HandoverError("This evaluation was not found.", status=404, code="not_found")
        return ev.schedule, ev
    booking.lock_examinations([schedule.examination_id], refuse_published=False)
    if not ExamSchedule.objects.filter(pk=schedule.pk).exists():
        raise HandoverError("This paper no longer exists.", status=404, code="not_found")
    return schedule, (PaperEvaluation.objects.select_for_update(of=("self",)).select_related("evaluator__profile")
                      .filter(schedule=schedule).first())


def _replayed(ev, key, actions, issue_id=None, return_id=None):
    """M1: True when ``key`` already did this action on this record (answer from it); 409 when it was used for
    anything else - another action, another issue or return, or another evaluation. Call after the permission check."""
    used = (EvaluationEvent.objects.filter(request_key=key)
            .values("evaluation_id", "action", "issue_id", "evaluation_return_id").first())
    if used is None:
        return False
    if (ev is None or used["evaluation_id"] != ev.pk or used["action"] not in actions
            or (issue_id is not None and used["issue_id"] != issue_id)
            or (return_id is not None and used["evaluation_return_id"] != return_id)):
        raise HandoverError("This request key was already used for a different request. Reload and try again.",
                            status=409, code="request_key_reused")
    return True


def _check_version(ev, version):
    if ev.version != version:
        raise HandoverError("Someone else changed this evaluation since you opened it. Reload it and try again.",
                            status=409, code="stale_version")


def _must_assign(actor):
    if not actor.assigner:
        raise HandoverError("You do not have permission to assign evaluators or issue scripts.", status=403,
                            code="not_an_assigner")


def _event(ev, action, from_state, *, actor, key, issue=None, ret=None, note="", metadata=None):
    EvaluationEvent.objects.create(
        evaluation=ev, issue=issue, evaluation_return=ret, action=action, from_state=from_state, to_state=ev.state,
        version=ev.version,
        request_key=key, actor_user_id=actor.id, actor_name=actor.name, note=note, metadata=metadata or {},
    )


def _audit(request, action, ev, changes):
    booking.audit_required(request, action, "PaperEvaluation", str(ev.pk), changes)


def _return_id(data):
    raw = data.get("return")
    if raw in (None, ""):
        return None
    if not _is_uuid(raw):
        raise HandoverError("This return was not found.", status=404, code="not_found")
    import uuid

    return uuid.UUID(str(raw))


def _open_return(ev, return_id):
    r = ev.returns.filter(state=EvaluationReturn.State.RETURNED).first()
    if r is None:
        return None
    if return_id is not None and r.pk != return_id:
        raise HandoverError("That return is no longer waiting for the Exam Cell. Reload and try again.", status=409,
                            code="invalid_state")
    return r


def _must_be_evaluator(actor, ev, verb):
    current, _active = _login(ev.evaluator)
    if not actor.id or actor.id not in (current, ev.evaluator_user_id):
        raise HandoverError(f"Only the assigned evaluator can {verb}.", status=403, code="not_the_evaluator")
    if current != ev.evaluator_user_id:  # M6
        raise HandoverError("The evaluator's login has changed since they were assigned. Ask the Exam Cell to "
                            "assign the evaluator again.", status=409, code="evaluator_login_changed")


def _issue_id(data):
    raw = data.get("issue")
    if raw in (None, ""):
        return None
    if not _is_uuid(raw):
        raise HandoverError("This issue was not found.", status=404, code="not_found")
    import uuid

    return uuid.UUID(str(raw))


def _open_issue(ev, issue_id):
    i = ev.issues.filter(state=EvaluationIssue.State.ISSUED).first()
    if i is None:
        return None
    if issue_id is not None and i.pk != issue_id:
        raise HandoverError("That issue is no longer waiting for acknowledgment. Reload and try again.", status=409,
                            code="invalid_state")
    return i


@transaction.atomic
def assign(schedule_id, data, *, actor, request=None):
    from staff.models import StaffMember

    key = _key(data.get("request_key"))
    schedule = ExamSchedule.objects.filter(pk=schedule_id).first()
    if schedule is None:
        raise HandoverError("This paper was not found.", status=404, code="not_found")
    schedule, ev = _lock(schedule=schedule)
    _must_assign(actor)
    if _replayed(ev, key, (EvaluationEvent.Action.ASSIGNED, EvaluationEvent.Action.REASSIGNED)):
        return ev, True
    staff = StaffMember.objects.select_related("profile").filter(pk=data.get("staff")).first() \
        if _is_uuid(data.get("staff")) else None
    if staff is None:
        raise HandoverError("Choose a staff member as the evaluator.", code="staff_required")
    user_id, active = _login(staff)
    if not user_id:
        raise HandoverError("This staff member has no login, so they cannot acknowledge scripts.", code="no_login")
    if not active:
        raise HandoverError("This staff member or their login is inactive.", code="staff_inactive")
    now = timezone.now()
    warnings = conflicts(staff, schedule, when=now)
    if ev is None:
        ev = PaperEvaluation.objects.create(
            examination_id=schedule.examination_id, schedule=schedule, evaluator=staff, evaluator_user_id=user_id,
            evaluator_name=_staff_name(staff), assignment_warnings=warnings, assigned_by_user_id=actor.id,
            assigned_by_name=actor.name, assigned_at=now,
        )
        _event(ev, EvaluationEvent.Action.ASSIGNED, "", actor=actor, key=key,
               metadata={"evaluator": str(staff.pk), "warnings": warnings})
        _audit(request, "exam_evaluator_assigned", ev, {"paper": str(schedule.pk), "evaluator": str(staff.pk),
                                                         "warnings": [w["code"] for w in warnings]})
        return ev, False
    _check_version(ev, _version(data.get("version")))
    # Once scripts are out the evaluator cannot change - except to re-link the same evaluator whose login was changed
    # (M6), which is the only way they can acknowledge or return what they hold. That needs a reason.
    relink = ev.evaluator_id == staff.pk and ev.evaluator_user_id != user_id
    if summary_state(ev) != PaperEvaluation.State.ASSIGNED and not relink:
        raise HandoverError("The scripts have already been issued, so the evaluator cannot be changed.", status=409,
                            code="invalid_state")
    if relink and summary_state(ev) != PaperEvaluation.State.ASSIGNED and not _text(data.get("reason")):
        raise HandoverError("Say why the evaluator's login is being re-linked.", code="reason_required")
    if ev.evaluator_id == staff.pk and ev.evaluator_user_id == user_id:
        raise HandoverError("This person is already the evaluator.", code="unchanged")
    previous = str(ev.evaluator_id)
    ev.evaluator, ev.evaluator_user_id, ev.evaluator_name = staff, user_id, _staff_name(staff)
    ev.assignment_warnings = warnings
    ev.assigned_by_user_id, ev.assigned_by_name, ev.assigned_at = actor.id, actor.name, now
    ev.version += 1
    ev.save()
    note = _text(data.get("reason"))
    _event(ev, EvaluationEvent.Action.REASSIGNED, ev.state, actor=actor, key=key, note=note,
           metadata={"from": previous, "to": str(staff.pk), "warnings": warnings})
    _audit(request, "exam_evaluator_reassigned", ev, {"from": previous, "to": str(staff.pk), "reason": note,
                                                      "warnings": [w["code"] for w in warnings]})
    return ev, False


def _is_uuid(value):
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except (TypeError, ValueError):
        return False


@transaction.atomic
def issue(evaluation_id, data, *, actor, request=None):
    key = _key(data.get("request_key"))
    version = _version(data.get("version"))
    schedule, ev = _lock(evaluation_id=evaluation_id)
    _must_assign(actor)
    if _replayed(ev, key, (EvaluationEvent.Action.ISSUED,)):
        return ev, True
    _check_version(ev, version)
    if ev.issues.filter(state=EvaluationIssue.State.ISSUED).exists():
        raise HandoverError("The last issue is still waiting for the evaluator's acknowledgment.", status=409,
                            code="invalid_state")
    current, active = _login(ev.evaluator)
    if actor.id and actor.id in (current, ev.evaluator_user_id):
        raise HandoverError("You are the evaluator, so someone else must issue the scripts to you.", status=403,
                            code="evaluator_cannot_issue")
    if not active:
        raise HandoverError("The evaluator or their login is inactive. Assign another evaluator first.", status=409,
                            code="evaluator_inactive")
    if current != ev.evaluator_user_id:
        raise HandoverError("The evaluator's login has changed since they were assigned. Assign them again first.",
                            status=409, code="evaluator_login_changed")
    h = held(schedule.pk, lock=True)  # H1: batches share-locked, one consistent count
    if h["pending_batches"]:
        raise HandoverError("Some rooms' scripts for this paper have not reached the Exam Cell yet.", status=409,
                            code="scripts_not_received")
    counts = outstanding(ev, h["counts"])
    if not sum(counts.values()):
        raise HandoverError("The Exam Cell holds no scripts for this paper that have not been issued.", status=409,
                            code="nothing_held")
    now = timezone.now()
    warnings = []
    if h["open_discrepancies"]:
        warnings.append({"code": "open_discrepancies",
                         "message": f"{h['open_discrepancies']} shortfall(s) on this paper are still open."})
    if h["rooms_without_batch"]:
        warnings.append({"code": "rooms_without_batch",
                         "message": f"{h['rooms_without_batch']} room(s) where this paper was written have not "
                                    "handed over any scripts."})
    if warnings and data.get("confirm_warnings") is not True:
        raise HandoverError("Confirm the warnings to issue these scripts.", status=409, code="confirm_warnings")
    warnings += conflicts(ev.evaluator, schedule, when=now)  # M4: checked again now, recorded, never a refusal
    live = ev.issues.exclude(state=EvaluationIssue.State.CANCELLED).exists()
    kind = EvaluationIssue.Kind.SUPPLEMENTARY if live else EvaluationIssue.Kind.ORIGINAL
    new = EvaluationIssue.objects.create(
        evaluation=ev, number=ev.issues.count() + 1, kind=kind, counts=counts, warnings=warnings,
        issued_by_user_id=actor.id, issued_by_name=actor.name, issued_at=now, request_key=key,
    )
    from_state = ev.state
    ev.state, ev.version = PaperEvaluation.State.ISSUED, ev.version + 1
    if kind == EvaluationIssue.Kind.ORIGINAL:
        ev.issued, ev.issue_warnings = counts, warnings
        ev.issued_by_user_id, ev.issued_by_name, ev.issued_at = actor.id, actor.name, now
    ev.save()
    codes = [w["code"] for w in warnings]
    _event(ev, EvaluationEvent.Action.ISSUED, from_state, actor=actor, key=key, issue=new,
           metadata={"issued": counts, "warnings": codes, "kind": kind, "number": new.number})
    _audit(request, "exam_scripts_issued", ev, {"issue": str(new.pk), "kind": kind, "number": new.number,
                                                "issued": counts, "evaluator": str(ev.evaluator_id),
                                                "warnings": codes})
    return ev, False


@transaction.atomic
def cancel_issue(evaluation_id, data, *, actor, request=None):
    key = _key(data.get("request_key"))
    version = _version(data.get("version"))
    issue_id = _issue_id(data)
    _, ev = _lock(evaluation_id=evaluation_id)
    _must_assign(actor)
    if _is_evaluator(actor, ev):  # M2
        raise HandoverError("You are the evaluator, so someone else must cancel an issue made to you.", status=403,
                            code="evaluator_cannot_cancel")
    if _replayed(ev, key, (EvaluationEvent.Action.ISSUE_CANCELLED,), issue_id):
        return ev, True
    _check_version(ev, version)
    target = _open_issue(ev, issue_id)
    if target is None:
        raise HandoverError("Only an issue the evaluator has not acknowledged can be cancelled.", status=409,
                            code="invalid_state")
    reason = _text(data.get("reason"))
    if not reason:
        raise HandoverError("Say why the issue is cancelled.", code="reason_required")
    now = timezone.now()
    target.state, target.version = EvaluationIssue.State.CANCELLED, target.version + 1
    target.cancellation_reason, target.cancelled_by_user_id, target.cancelled_by_name, target.cancelled_at = (
        reason, actor.id, actor.name, now)
    target.save()
    from_state = ev.state
    ev.state, ev.version = summary_state(ev), ev.version + 1
    if target.kind == EvaluationIssue.Kind.ORIGINAL:
        ev.issued, ev.issue_warnings = None, []
        ev.issued_by_user_id, ev.issued_by_name, ev.issued_at = None, "", None
    ev.save()
    _event(ev, EvaluationEvent.Action.ISSUE_CANCELLED, from_state, actor=actor, key=key, issue=target, note=reason,
           metadata={"issued": target.counts, "number": target.number})
    _audit(request, "exam_script_issue_cancelled", ev, {"issue": str(target.pk), "number": target.number,
                                                        "issued": target.counts, "reason": reason})
    return ev, False


@transaction.atomic
def acknowledge(evaluation_id, data, *, actor, request=None):
    key = _key(data.get("request_key"))
    version = _version(data.get("version"))
    issue_id = _issue_id(data)
    _, ev = _lock(evaluation_id=evaluation_id)
    current, _active = _login(ev.evaluator)
    if not actor.id or actor.id not in (current, ev.evaluator_user_id):
        raise HandoverError("Only the assigned evaluator can acknowledge these scripts.", status=403,
                            code="not_the_evaluator")
    if current != ev.evaluator_user_id:  # M6: the copied login no longer matches the person's login
        raise HandoverError("The evaluator's login has changed since they were assigned. Ask the Exam Cell to "
                            "assign the evaluator again.", status=409, code="evaluator_login_changed")
    if _replayed(ev, key, (EvaluationEvent.Action.ACKNOWLEDGED, EvaluationEvent.Action.PARTIALLY_ACKNOWLEDGED),
                 issue_id):
        return ev, True
    _check_version(ev, version)
    target = _open_issue(ev, issue_id)
    if target is None:
        raise HandoverError("There are no issued scripts waiting for your acknowledgment.", status=409,
                            code="invalid_state")
    raw = data.get("counts")
    if not isinstance(raw, dict):
        raise HandoverError("Give the counts you received for each class of script.")
    got = {c: _count(raw.get(c), f"The {c} count") for c in CLASSES}
    short = []
    for c in CLASSES:
        if got[c] > target.counts[c]:
            raise HandoverError(f"More {c} scripts are counted than were issued ({target.counts[c]}).",
                                code="over_issued")
        if got[c] < target.counts[c]:
            short.append(c)
    note = _text(data.get("note"))
    if short and not note:
        raise HandoverError("Some scripts are missing. Explain the difference to acknowledge in part.",
                            code="explanation_required")
    now = timezone.now()
    target.state = EvaluationIssue.State.PARTIALLY_ACKNOWLEDGED if short else EvaluationIssue.State.ACKNOWLEDGED
    target.version += 1
    target.acknowledged, target.acknowledgment_note, target.acknowledged_at = got, note, now
    target.acknowledged_by_user_id, target.acknowledged_by_name = actor.id, actor.name
    target.save()
    from_state = ev.state
    ev.state, ev.version = summary_state(ev), ev.version + 1
    if target.kind == EvaluationIssue.Kind.ORIGINAL:
        ev.acknowledged, ev.acknowledgment_note, ev.acknowledged_at = got, note, now
    ev.save()
    for c in short:
        ScriptDiscrepancy.objects.create(
            evaluation=ev, evaluation_issue=target, category=f"evaluator_missing_{c}", should_be=target.counts[c],
            actual=got[c], difference=target.counts[c] - got[c], explanation=note, recorded_by_user_id=actor.id,
            recorded_by_name=actor.name,
        )
    action = (EvaluationEvent.Action.PARTIALLY_ACKNOWLEDGED if short else EvaluationEvent.Action.ACKNOWLEDGED)
    _event(ev, action, from_state, actor=actor, key=key, issue=target, note=note,
           metadata={"issued": target.counts, "acknowledged": got, "missing_classes": len(short),
                     "number": target.number})
    _audit(request, f"exam_scripts_{action}", ev, {"issue": str(target.pk), "number": target.number,
                                                    "issued": target.counts, "acknowledged": got,
                                                    "missing_classes": len(short)})
    return ev, False


# --- C3: returning scripts to the Exam Cell ---------------------------------------------------------------------


@transaction.atomic
def return_scripts(evaluation_id, data, *, actor, request=None):
    """The evaluator hands back everything they hold, in one return (supplementary after a later issue)."""
    key = _key(data.get("request_key"))
    version = _version(data.get("version"))
    _, ev = _lock(evaluation_id=evaluation_id)
    _must_be_evaluator(actor, ev, "return these scripts")
    if _replayed(ev, key, (EvaluationEvent.Action.RETURNED,)):
        return ev, True
    _check_version(ev, version)
    if ev.issues.filter(state=EvaluationIssue.State.ISSUED).exists():
        raise HandoverError("Acknowledge the scripts waiting for you before returning any.", status=409,
                            code="invalid_state")
    if ev.returns.filter(state=EvaluationReturn.State.RETURNED).exists():
        raise HandoverError("Your last return is still waiting for the Exam Cell.", status=409, code="invalid_state")
    holds = holding(ev)
    if not sum(holds.values()):
        raise HandoverError("You hold no scripts for this paper.", status=409, code="nothing_held")
    raw = data.get("counts")
    if not isinstance(raw, dict):
        raise HandoverError("Give the number of scripts you are returning in each class.")
    counts = {c: _count(raw.get(c), f"The {c} count") for c in CLASSES}
    for c in CLASSES:
        if counts[c] > holds[c]:
            raise HandoverError(f"More {c} scripts are returned than you hold ({holds[c]}).", code="over_held")
    if not sum(counts.values()):
        raise HandoverError("Return at least one script, or ask the Exam Cell how to record scripts that are lost.",
                            code="nothing_returned")
    note = _text(data.get("note"))
    if any(counts[c] < holds[c] for c in CLASSES) and not note:
        raise HandoverError("You are returning fewer scripts than you hold. Explain the difference.",
                            code="explanation_required")
    now = timezone.now()
    live = ev.returns.exclude(state=EvaluationReturn.State.CANCELLED).exists()
    kind = EvaluationReturn.Kind.SUPPLEMENTARY if live else EvaluationReturn.Kind.ORIGINAL
    new = EvaluationReturn.objects.create(
        evaluation=ev, number=ev.returns.count() + 1, kind=kind, held=holds, counts=counts, note=note,
        returned_by_user_id=actor.id, returned_by_name=actor.name, returned_at=now, request_key=key,
    )
    from_state = ev.state
    ev.state, ev.version = summary_state(ev), ev.version + 1
    ev.save()
    _event(ev, EvaluationEvent.Action.RETURNED, from_state, actor=actor, key=key, ret=new, note=note,
           metadata={"held": holds, "returned": counts, "kind": kind, "number": new.number})
    _audit(request, "exam_scripts_returned", ev, {"return": str(new.pk), "kind": kind, "number": new.number,
                                                  "held": holds, "returned": counts})
    return ev, False


@transaction.atomic
def cancel_return(evaluation_id, data, *, actor, request=None):
    """The evaluator takes back a return the Exam Cell has not received, with a reason."""
    key = _key(data.get("request_key"))
    version = _version(data.get("version"))
    return_id = _return_id(data)
    _, ev = _lock(evaluation_id=evaluation_id)
    _must_be_evaluator(actor, ev, "cancel this return")
    if _replayed(ev, key, (EvaluationEvent.Action.RETURN_CANCELLED,), return_id=return_id):
        return ev, True
    _check_version(ev, version)
    target = _open_return(ev, return_id)
    if target is None:
        raise HandoverError("Only a return the Exam Cell has not received can be cancelled.", status=409,
                            code="invalid_state")
    reason = _text(data.get("reason"))
    if not reason:
        raise HandoverError("Say why the return is cancelled.", code="reason_required")
    now = timezone.now()
    target.state, target.version = EvaluationReturn.State.CANCELLED, target.version + 1
    target.cancellation_reason, target.cancelled_by_user_id, target.cancelled_by_name, target.cancelled_at = (
        reason, actor.id, actor.name, now)
    target.save()
    from_state = ev.state
    ev.state, ev.version = summary_state(ev), ev.version + 1
    ev.save()
    _event(ev, EvaluationEvent.Action.RETURN_CANCELLED, from_state, actor=actor, key=key, ret=target, note=reason,
           metadata={"returned": target.counts, "number": target.number})
    _audit(request, "exam_script_return_cancelled", ev, {"return": str(target.pk), "number": target.number,
                                                         "reason": reason})
    return ev, False


@transaction.atomic
def receive_return(evaluation_id, data, *, actor, request=None):
    """The Exam Cell (not the evaluator) counts what arrived. Shortfalls are recorded against the return."""
    key = _key(data.get("request_key"))
    version = _version(data.get("version"))
    return_id = _return_id(data)
    _, ev = _lock(evaluation_id=evaluation_id)
    _must_assign(actor)
    if _is_evaluator(actor, ev):
        raise HandoverError("You are the evaluator, so someone else in the Exam Cell must receive your return.",
                            status=403, code="evaluator_cannot_receive")
    if _replayed(ev, key, (EvaluationEvent.Action.RETURN_RECEIVED, EvaluationEvent.Action.RETURN_PARTIALLY_RECEIVED),
                 return_id=return_id):
        return ev, True
    _check_version(ev, version)
    target = _open_return(ev, return_id)
    if target is None:
        raise HandoverError("There is no return waiting to be received.", status=409, code="invalid_state")
    raw = data.get("counts")
    if not isinstance(raw, dict):
        raise HandoverError("Give the number of scripts that arrived in each class.")
    got = {c: _count(raw.get(c), f"The {c} count") for c in CLASSES}
    for c in CLASSES:
        if got[c] > target.counts[c]:
            raise HandoverError(f"More {c} scripts are counted than were returned ({target.counts[c]}).",
                                code="over_returned")
    missing = [c for c in CLASSES if got[c] < target.counts[c]]
    note = _text(data.get("note"))
    if missing and not note:
        raise HandoverError("Fewer scripts arrived than were returned. Explain the difference.",
                            code="explanation_required")
    now = timezone.now()
    target.state = EvaluationReturn.State.PARTIALLY_RECEIVED if missing else EvaluationReturn.State.RECEIVED
    target.version += 1
    target.received, target.receipt_note, target.received_at = got, note, now
    target.received_by_user_id, target.received_by_name = actor.id, actor.name
    target.save()
    from_state = ev.state
    ev.state, ev.version = summary_state(ev), ev.version + 1
    ev.save()
    shortfalls = 0
    for c in CLASSES:
        held_c, returned_c = int(target.held.get(c, 0)), int(target.counts.get(c, 0))
        if returned_c < held_c:
            ScriptDiscrepancy.objects.create(
                evaluation=ev, evaluation_return=target, category=f"return_short_{c}", should_be=held_c,
                actual=returned_c, difference=held_c - returned_c, explanation=target.note,
                recorded_by_user_id=target.returned_by_user_id, recorded_by_name=target.returned_by_name)
            shortfalls += 1
        if got[c] < returned_c:
            ScriptDiscrepancy.objects.create(
                evaluation=ev, evaluation_return=target, category=f"return_missing_{c}", should_be=returned_c,
                actual=got[c], difference=returned_c - got[c], explanation=note, recorded_by_user_id=actor.id,
                recorded_by_name=actor.name)
            shortfalls += 1
    action = (EvaluationEvent.Action.RETURN_PARTIALLY_RECEIVED if missing else EvaluationEvent.Action.RETURN_RECEIVED)
    _event(ev, action, from_state, actor=actor, key=key, ret=target, note=note,
           metadata={"returned": target.counts, "received": got, "shortfalls": shortfalls, "number": target.number})
    _audit(request, f"exam_scripts_{action}", ev, {"return": str(target.pk), "number": target.number,
                                                    "returned": target.counts, "received": got,
                                                    "shortfalls": shortfalls})
    return ev, False
