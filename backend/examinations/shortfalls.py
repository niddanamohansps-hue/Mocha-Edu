"""Shortfalls (ScriptDiscrepancy) from every stage of script custody, and resolving them (Feature C3).

A shortfall is recorded automatically and never changed: room -> Exam Cell (C1), Exam Cell -> evaluator (C2) and
evaluator -> Exam Cell (C3). Resolving one adds an outcome, a note, who and when beside the record (BD-C3-4: by
anyone who manages script handover). A resolved shortfall stays resolved; a second resolution is refused.
"""
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .handover import HandoverError, _text
from .models import ScriptDiscrepancy

STAGES = {
    "room": "Room to Exam Cell",
    "issue": "Exam Cell to evaluator",
    "return": "Evaluator to Exam Cell",
}


def _stage(d):
    if d.evaluation_return_id:
        return "return"
    if d.evaluation_issue_id:
        return "issue"
    return "room"


def _paper(d):
    if d.line_id:
        s = d.line.schedule
    else:
        s = d.evaluation.schedule
    return {"id": str(s.pk), "subject": s.subject.name, "section": str(s.section), "date": s.date,
            "examination": str(s.examination_id), "examination_name": s.examination.name}


def shortfall_dict(d):
    return {
        "id": str(d.pk), "stage": _stage(d), "stage_label": STAGES[_stage(d)], "paper": _paper(d),
        "category": d.category, "category_label": d.get_category_display(), "should_be": d.should_be,
        "actual": d.actual, "difference": d.difference, "explanation": d.explanation, "recorded_by": d.recorded_by_name,
        "recorded_at": d.created_at, "status": d.status, "resolution": d.resolution,
        "resolution_label": d.get_resolution_display() if d.resolution else "", "resolution_note": d.resolution_note,
        "resolved_by": d.resolved_by_name, "resolved_at": d.resolved_at,
        "room": str(d.batch.room) if d.batch_id else "",
        "evaluator": d.evaluation.evaluator_name if d.evaluation_id else "",
    }


def listing(*, examination_id=None, status=None):
    qs = ScriptDiscrepancy.objects.select_related(
        "line__schedule__subject", "line__schedule__section", "line__schedule__examination", "batch__room",
        "evaluation__schedule__subject", "evaluation__schedule__section", "evaluation__schedule__examination",
    ).order_by("-created_at")
    if examination_id:
        qs = qs.filter(Q(line__schedule__examination_id=examination_id) | Q(evaluation__examination_id=examination_id))
    if status in (ScriptDiscrepancy.Status.OPEN, ScriptDiscrepancy.Status.RESOLVED):
        qs = qs.filter(status=status)
    return qs


@transaction.atomic
def resolve(discrepancy_id, data, *, actor, request=None):
    from . import booking

    if not actor.manager:
        raise HandoverError("Only those who manage script handover can resolve shortfalls.", status=403,
                            code="not_a_manager")
    d = ScriptDiscrepancy.objects.select_for_update().filter(pk=discrepancy_id).first()
    if d is None:
        raise HandoverError("This shortfall was not found.", status=404, code="not_found")
    if d.status == ScriptDiscrepancy.Status.RESOLVED:
        raise HandoverError("This shortfall is already resolved.", status=409, code="already_resolved")
    resolution = str(data.get("resolution") or "")
    if resolution not in ScriptDiscrepancy.Resolution.values:
        raise HandoverError("Choose what happened: found, confirmed missing, or recorded in error.",
                            code="resolution_required")
    note = _text(data.get("note"))
    if not note:
        raise HandoverError("Write a note on how it was resolved.", code="note_required")
    d.status, d.resolution, d.resolution_note = ScriptDiscrepancy.Status.RESOLVED, resolution, note
    d.resolved_by_user_id, d.resolved_by_name, d.resolved_at = actor.id, actor.name, timezone.now()
    d.save()
    booking.audit_required(request, "exam_shortfall_resolved", "ScriptDiscrepancy", str(d.pk),
                           {"category": d.category, "difference": d.difference, "resolution": resolution})
    return d
