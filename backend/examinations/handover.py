"""Answer-script handover, room to Exam Cell (Feature C1).

After a sitting, the invigilator of each room prepares one batch (BD1) with a line per paper seated in the room, and
sends it to the Exam Cell. A different person (BD4) with ``receive_exam_scripts`` counts and receives it, in full or
in part (BD5), or refuses it. The sender may cancel a transfer that nobody has received yet.

Counts, per paper line - nothing is ever inferred by dividing a room total:
    expected E  = seats for this paper in this room at this sitting, minus seats the hall marked absent
                  (present, late and not-yet-marked students are expected to have written a script)
    declared D  = Do + Dd + Dm: ordinary, damaged and malpractice-seized scripts. Each physical script is in exactly
                  one class, so damaged and seized scripts are part of the paper's scripts, never extra students.
    received R  = Ro + Rd + Rm, counted by the Exam Cell in the same three classes.
Rules:
    D <= E. D < E needs the invigilator's explanation, and on sending becomes a ``short_at_send`` discrepancy.
    Ro <= Do, Rd <= Dd, Rm <= Dm. C1 has no flow for extra or reclassified scripts, so more than declared in any
    class is refused rather than absorbed.
    R == D in every class: received. Otherwise partially received, with an explanation, and one ``missing_*``
    discrepancy per short class. Counts are never adjusted to make them match.

States (batch):  prepared -> sent -> received | partially_received
                                  -> refused -> (edit) prepared | (send again) sent
                  sent -> (sender cancels) prepared
received and partially_received are final in C1. A refusal or cancellation closes that transfer and keeps it; sending
again opens a new transfer that points at the previous one. The scripts are with the invigilator until a receiver
acknowledges them; only then does the Exam Cell hold them.

Every write: ``transaction.atomic``; locks in the booking.py order, with the school's examination settings first
(FOR SHARE, so switching the feature off - which takes the row FOR UPDATE - waits for handover writes and they wait
for it); the state, version and permissions re-checked under the locks; then the change, its history event and a
required audit record (AuditUnavailable, 503, rolls everything back). Every write carries a request key: a retry
with a key this batch has already seen returns the batch as it is, recording nothing again.

    prepare:                settings -> Examination -> ExamSitting -> ScriptBatch
    send:                   settings -> ExamSitting -> ScriptBatch
    receive/refuse/cancel:  settings -> ScriptBatch -> ScriptTransfer
The Examination lock on prepare makes a new batch and an examination delete or paper delete wait for each other; the
sitting lock makes sending and a room report, a clear or a re-allocation of that sitting wait for each other.
"""
import re

from django.db import connection, transaction
from django.db.models import Count, Q
from django.utils import timezone

from . import booking
from .models import (
    ExaminationSettings, ExamSeat, ExamSchedule, ExamSitting, MalpracticeCase, ScriptBatch,
    ScriptBatchLine, ScriptDiscrepancy, ScriptHandoverEvent, ScriptTransfer,
)

MAX_COUNT = 10000
_KEY = re.compile(r"[A-Za-z0-9_-]{8,64}")
CLASSES = ("ordinary", "damaged", "malpractice")
IN_CUSTODY_OF_INVIGILATOR = (ScriptBatch.State.PREPARED, ScriptBatch.State.REFUSED, ScriptBatch.State.SENT)


class HandoverError(Exception):
    """Refused; nothing was changed. ``status`` is the HTTP status to answer with (400, 403, 404 or 409)."""

    def __init__(self, message, status=400, code="invalid"):
        super().__init__(message)
        self.status, self.code = status, code


class Actor:
    """Who is acting, with the permissions the view checked. The services re-check duty and state under their locks."""

    def __init__(self, user, *, manager=False, receiver=False, viewer=False):
        self.user = user
        self.id = getattr(user, "id", None)
        self.name = user.get_username() if getattr(user, "is_authenticated", False) else ""
        self.manager, self.receiver, self.viewer = manager, receiver, viewer


# --- reading ---------------------------------------------------------------------------------------------------


def is_enabled():
    return bool(ExaminationSettings.load().script_handover_enabled)


def status_for(actor):
    """For the navigation: is the feature on, and is there any custody history an administrator may still need."""
    staff = actor.manager or actor.receiver or actor.viewer
    return {
        "enabled": is_enabled(),
        "has_history": staff and ScriptBatch.objects.exists(),
        "can_receive": actor.manager or actor.receiver,
        "can_manage": actor.manager,
    }


def on_duty(user_id, sitting_id, room_id):
    from .models import ExamInvigilation

    return ExamInvigilation.objects.filter(sitting_id=sitting_id, room_id=room_id, staff__profile__user_id=user_id).exists()


def visible_batches(actor):
    """Every batch for those who manage, receive or view handovers; otherwise only the rooms the actor has a duty in."""
    qs = ScriptBatch.objects.select_related("examination", "sitting", "room")
    if actor.manager or actor.receiver or actor.viewer:
        return qs
    from .models import ExamInvigilation

    duties = ExamInvigilation.objects.filter(staff__profile__user_id=actor.id).values_list("sitting_id", "room_id")
    match = Q(pk__in=[])
    for sitting_id, room_id in duties:
        match |= Q(sitting_id=sitting_id, room_id=room_id)
    return qs.filter(match)


def with_details(qs):
    return qs.prefetch_related(
        "lines__schedule__subject", "lines__schedule__section__level", "transfers",
    ).annotate(open_discrepancies=Count("discrepancies", filter=Q(discrepancies__status="open"), distinct=True))


def expected_by_paper(sitting, room):
    """``{schedule_id: expected}`` from the seats: everyone seated for the paper except those the hall marked absent."""
    rows = (
        ExamSeat.objects.filter(sitting=sitting, room=room)
        .values("schedule_id")
        .annotate(seated=Count("id"), absent=Count("id", filter=Q(hall_status=ExamSeat.HallStatus.ABSENT)))
    )
    return {r["schedule_id"]: r["seated"] - r["absent"] for r in rows}


def draft_for_room(sitting, room):
    """What a new batch for this room would hold: one line per paper seated here, with its expected count and the
    number of malpractice cases reported for its students in this room (shown, never used to fill counts in)."""
    expected = expected_by_paper(sitting, room)
    students = ExamSeat.objects.filter(sitting=sitting, room=room).values_list("student_id", flat=True)
    cases = dict(
        MalpracticeCase.objects.filter(schedule_id__in=list(expected), student_id__in=students)
        .values_list("schedule_id").annotate(n=Count("id")).values_list("schedule_id", "n")
    )
    papers = ExamSchedule.objects.filter(pk__in=list(expected)).select_related("subject", "section__level")
    return [
        {
            "schedule": str(p.pk), "subject": p.subject.name, "class": f"{p.section.level.name} {p.section.name}",
            "expected": expected[p.pk], "malpractice_cases": cases.get(p.pk, 0),
        }
        for p in sorted(papers, key=lambda p: (p.subject.name, p.section.level.name, p.section.name))
    ]


def _transfer_dict(t):
    if t is None:
        return None
    return {
        "id": str(t.pk), "state": t.state, "previous": str(t.previous_id) if t.previous_id else None,
        "sent_by": t.sent_by_name, "sent_by_user_id": str(t.sent_by_user_id), "sent_at": t.sent_at,
        "declared": t.declared, "received": t.received,
        "received_by": t.received_by_name, "received_at": t.received_at, "receipt_note": t.receipt_note,
        "refusal_reason": t.refusal_reason, "cancellation_reason": t.cancellation_reason,
        "closed_by": t.closed_by_name, "closed_at": t.closed_at,
    }


def batch_dict(batch, actor=None):
    lines = list(batch.lines.all())
    transfers = sorted(batch.transfers.all(), key=lambda t: t.sent_at)
    current = next((t for t in transfers if t.state == ScriptTransfer.State.SENT), None)
    last = transfers[-1] if transfers else None
    data = {
        "id": str(batch.pk), "kind": batch.kind, "state": batch.state, "version": batch.version,
        "examination": {"id": str(batch.examination_id), "name": batch.examination.name},
        "sitting": {"id": str(batch.sitting_id), "date": batch.sitting.date, "start_time": batch.sitting.start_time,
                    "end_time": batch.sitting.end_time},
        "room": {"id": str(batch.room_id), "name": batch.room.name},
        "holder": {"kind": batch.holder_kind, "name": batch.holder_name},
        "shortfall_note": batch.shortfall_note,
        "created_by": batch.created_by_name, "created_at": batch.created_at, "updated_at": batch.updated_at,
        "open_discrepancies": getattr(batch, "open_discrepancies", None),
        "lines": [
            {
                "id": str(line.pk), "schedule": str(line.schedule_id), "subject": line.schedule.subject.name,
                "class": f"{line.schedule.section.level.name} {line.schedule.section.name}",
                "expected": line.expected_count,
                "declared": {"ordinary": line.declared_ordinary, "damaged": line.declared_damaged,
                             "malpractice": line.declared_malpractice},
                "received": None if line.received_ordinary is None else {
                    "ordinary": line.received_ordinary, "damaged": line.received_damaged,
                    "malpractice": line.received_malpractice},
            }
            for line in sorted(lines, key=lambda l: (l.schedule.subject.name, l.schedule.section.level.name, l.schedule.section.name))
        ],
        "open_transfer": _transfer_dict(current),
        "last_transfer": _transfer_dict(last),
    }
    if actor is not None:
        data["you_sent_it"] = bool(current and actor.id and current.sent_by_user_id == actor.id)
    return data


def load_batch(pk, actor=None):
    batch = with_details(ScriptBatch.objects.select_related("examination", "sitting", "room")).filter(pk=pk).first()
    return batch_dict(batch, actor) if batch else None


def history(batch):
    return [
        {
            "id": str(e.pk), "action": e.action, "from_state": e.from_state, "to_state": e.to_state,
            "version": e.batch_version, "actor": e.actor_name, "at": e.created_at, "note": e.note,
            "transfer": str(e.transfer_id) if e.transfer_id else None,
            "counts_before": e.counts_before, "counts_after": e.counts_after, "metadata": e.metadata,
        }
        for e in ScriptHandoverEvent.objects.filter(batch=batch).order_by("created_at", "batch_version")
    ]


def summary(examination_id=None):
    """C1 counts for the dashboard: batches by state and open discrepancies."""
    batches = ScriptBatch.objects.all()
    discrepancies = ScriptDiscrepancy.objects.filter(status=ScriptDiscrepancy.Status.OPEN)
    if examination_id:
        batches = batches.filter(examination_id=examination_id)
        discrepancies = discrepancies.filter(Q(batch__examination_id=examination_id)
                                             | Q(evaluation__examination_id=examination_id))
    by_state = dict(batches.values_list("state").annotate(n=Count("id")).values_list("state", "n"))
    return {
        "prepared": by_state.get("prepared", 0), "in_transit": by_state.get("sent", 0),
        "refused": by_state.get("refused", 0), "received": by_state.get("received", 0),
        "partially_received": by_state.get("partially_received", 0),
        "open_discrepancies": discrepancies.count(),
    }


def publication_warnings(examination):
    """BD10: what is still outstanding when results are published. Information only - never a reason to refuse."""
    if not ScriptBatch.objects.filter(examination=examination).exists():
        return None
    from .evaluation import publication_counts

    counts = summary(examination.pk)
    outstanding = counts["prepared"] + counts["in_transit"] + counts["refused"]
    evaluation = publication_counts(examination.pk)  # M7: C2 custody still open, shown, never a blocker
    return {**counts, **evaluation, "outstanding_batches": outstanding,
            "has_warnings": bool(outstanding or counts["open_discrepancies"]
                                 or evaluation["papers_not_fully_issued"] or evaluation["issues_awaiting_acknowledgment"]
                                 or evaluation["papers_scripts_not_returned"] or evaluation["open_shortfalls"])}


# --- validation helpers -----------------------------------------------------------------------------------------


def _key(value):
    key = str(value or "").strip()
    if not _KEY.fullmatch(key):
        raise HandoverError("Every request needs a request key of 8 to 64 letters, digits, hyphens or underscores.",
                            code="request_key_required")
    return key


def _version(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise HandoverError("Send the batch version you are looking at.", code="version_required")
    return value


def _count(value, label):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_COUNT:
        raise HandoverError(f"{label} must be a whole number from 0 to {MAX_COUNT}.")
    return value


def _text(value, limit=500):
    return str(value or "").strip()[:limit]


def _parse_lines(raw, papers, what):
    """``{schedule_id: (ordinary, damaged, malpractice)}``: exactly one entry for each of ``papers``. One bad line
    refuses the whole request."""
    if not isinstance(raw, list) or not raw:
        raise HandoverError(f"Give the {what} counts for every paper in the room.")
    wanted = {str(p): p for p in papers}
    out = {}
    for entry in raw:
        if not isinstance(entry, dict):
            raise HandoverError(f"Each paper's {what} counts must be an object.")
        schedule = str(entry.get("schedule") or "")
        if schedule not in wanted:
            raise HandoverError("A paper in the list is not seated in this room at this sitting.", code="wrong_paper")
        if wanted[schedule] in out:
            raise HandoverError("A paper appears twice in the list.", code="duplicate_paper")
        out[wanted[schedule]] = tuple(_count(entry.get(c), f"The {c} count") for c in CLASSES)
    if len(out) != len(wanted):
        raise HandoverError(f"Give the {what} counts for every paper in the room.", code="missing_paper")
    return out


def _counts_of(lines, side):
    return [
        {"schedule": str(l.schedule_id), **{c: getattr(l, f"{side}_{c}") for c in CLASSES}}
        | ({"expected": l.expected_count} if side == "declared" else {})
        for l in sorted(lines, key=lambda l: str(l.schedule_id))
    ]


# --- locking ----------------------------------------------------------------------------------------------------


def _lock_settings_enabled():
    """FOR SHARE on the settings row: handover writes run side by side, but switching the feature off (FOR UPDATE)
    waits for them, and they wait for it. No row means the defaults: the feature is off."""
    table = connection.ops.quote_name(ExaminationSettings._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT script_handover_enabled FROM {table} WHERE singleton FOR SHARE")
        row = cursor.fetchone()
    if not (row and row[0]):
        raise HandoverError("Script handover is switched off for this school.", code="feature_disabled")


def _lock_sitting(pk):
    """The sitting lock, as hall marking, room reports, clear and re-allocation take it. A sitting deleted while we
    waited (its examination was deleted) is simply not found."""
    from .allocation import AllocationError

    try:
        return booking.lock_sitting(pk)
    except AllocationError:
        raise HandoverError("This sitting no longer exists.", status=404, code="not_found")


def _lock_batch(pk):
    batch = ScriptBatch.objects.select_for_update(of=("self",)).select_related("sitting", "room", "examination").filter(pk=pk).first()
    if batch is None:
        raise HandoverError("This batch was not found.", status=404, code="not_found")
    return batch


def _replayed(batch, key, actions, transfer=None):
    """True when ``key`` already did one of ``actions`` on this batch (and transfer): the request is answered from
    it. A key used for anything else - another action, transfer or batch - is refused with 409, never answered as
    if it had worked. Callers check permission first, so a replay never skips it."""
    used = (ScriptHandoverEvent.objects.filter(request_key=key)
            .values("batch_id", "action", "transfer_id").first())
    if used is None:
        return False
    if (batch is None or used["batch_id"] != batch.pk or used["action"] not in actions
            or (transfer is not None and used["transfer_id"] != transfer.pk)):
        raise HandoverError("This request key was already used for a different request. Reload and try again.",
                            status=409, code="request_key_reused")
    return True


def _check_version(batch, version):
    if batch.version != version:
        raise HandoverError("Someone else changed this batch since you opened it. Reload it and try again.",
                            status=409, code="stale_version")


def _may_handle_room(actor, sitting_id, room_id):
    if not (actor.manager or on_duty(actor.id, sitting_id, room_id)):
        raise HandoverError("Only an invigilator on duty in this room can hand over its scripts.", status=403,
                            code="not_on_duty")


def _event(batch, action, from_state, *, actor, key, transfer=None, note="", before=None, after=None, metadata=None):
    ScriptHandoverEvent.objects.create(
        batch=batch, transfer=transfer, action=action, from_state=from_state, to_state=batch.state,
        batch_version=batch.version, request_key=key, actor_user_id=actor.id, actor_name=actor.name,
        note=note, counts_before=before, counts_after=after, metadata=metadata or {},
    )


def _audit(request, action, batch, changes):
    booking.audit_required(request, action, "ScriptBatch", str(batch.pk), changes)


# --- writes -----------------------------------------------------------------------------------------------------


@transaction.atomic
def prepare(sitting_id, room_id, data, *, actor, request=None):
    """Create the room's batch, or change the declared counts of one that is prepared or was refused."""
    key = _key(data.get("request_key"))
    _lock_settings_enabled()
    sitting = ExamSitting.objects.filter(pk=sitting_id).first()
    if sitting is None:
        raise HandoverError("This sitting was not found.", status=404, code="not_found")
    from timetable.models import Room

    room = Room.objects.filter(pk=room_id).first()
    if room is None:
        raise HandoverError("This room was not found.", status=404, code="not_found")
    _may_handle_room(actor, sitting.pk, room.pk)

    # Lock order: the examination (an examination or paper delete waits, and sees the batch), then the sitting.
    # Handover goes on after results are published (BD10), so a published examination is not refused here.
    booking.lock_examinations([sitting.examination_id], refuse_published=False)
    sitting = _lock_sitting(sitting.pk)
    existing = ScriptBatch.objects.select_for_update().filter(sitting=sitting, room=room, kind=ScriptBatch.Kind.ROOM).first()
    if _replayed(existing, key, (ScriptHandoverEvent.Action.PREPARED, ScriptHandoverEvent.Action.UPDATED)):
        return existing, True

    expected = expected_by_paper(sitting, room)
    if not expected:
        raise HandoverError("Nobody is seated in this room for this sitting.", code="no_seats")
    counts = _parse_lines(data.get("lines"), list(expected), "declared")
    note = _text(data.get("shortfall_note"))
    for paper, declared in counts.items():
        if sum(declared) > expected[paper]:
            raise HandoverError(
                f"More scripts are declared for a paper than its {expected[paper]} expected. Damaged and "
                "malpractice-seized scripts are part of the paper's scripts, not extra ones.", code="over_expected")
    short = any(sum(declared) < expected[paper] for paper, declared in counts.items())
    if short and not note:
        raise HandoverError("Fewer scripts are declared than expected. Say why.", code="shortfall_note_required")

    if existing is None:
        batch = ScriptBatch.objects.create(
            kind=ScriptBatch.Kind.ROOM, examination_id=sitting.examination_id, sitting=sitting, room=room,
            holder_kind=ScriptBatch.Holder.INVIGILATOR, holder_user_id=actor.id, holder_name=actor.name,
            shortfall_note=note if short else "", created_by_user_id=actor.id, created_by_name=actor.name,
        )
        ScriptBatchLine.objects.bulk_create([
            ScriptBatchLine(batch=batch, schedule_id=paper, expected_count=expected[paper],
                            declared_ordinary=o, declared_damaged=d, declared_malpractice=m)
            for paper, (o, d, m) in counts.items()
        ])
        after = _counts_of(batch.lines.all(), "declared")
        _event(batch, ScriptHandoverEvent.Action.PREPARED, "", actor=actor, key=key, note=batch.shortfall_note, after=after)
        _audit(request, "exam_script_batch_prepared", batch, {"sitting": str(sitting.pk), "room": str(room.pk), "lines": after})
        return batch, False

    if data.get("version") is None:
        # The caller saw no batch yet, but someone else prepared one meanwhile: a conflict, so the screen reloads.
        raise HandoverError("Someone else prepared this room's batch since you opened it. Reload it and try again.",
                            status=409, code="stale_version")
    _check_version(existing, _version(data.get("version")))
    if existing.state not in (ScriptBatch.State.PREPARED, ScriptBatch.State.REFUSED):
        raise HandoverError("This batch has been sent, so its counts can no longer be changed here.", status=409,
                            code="invalid_state")
    lines = {l.schedule_id: l for l in existing.lines.select_for_update()}
    if set(lines) != set(expected):
        raise HandoverError("The papers seated in this room changed since the batch was prepared.", status=409,
                            code="papers_changed")
    before = _counts_of(lines.values(), "declared")
    for paper, (o, d, m) in counts.items():
        line = lines[paper]
        line.expected_count, line.declared_ordinary, line.declared_damaged, line.declared_malpractice = expected[paper], o, d, m
        line.save(update_fields=["expected_count", "declared_ordinary", "declared_damaged", "declared_malpractice"])
    from_state = existing.state
    existing.state, existing.version = ScriptBatch.State.PREPARED, existing.version + 1
    existing.shortfall_note = note if short else ""
    existing.holder_kind, existing.holder_user_id, existing.holder_name = ScriptBatch.Holder.INVIGILATOR, actor.id, actor.name
    existing.save(update_fields=["state", "version", "shortfall_note", "holder_kind", "holder_user_id", "holder_name", "updated_at"])
    after = _counts_of(lines.values(), "declared")
    _event(existing, ScriptHandoverEvent.Action.UPDATED, from_state, actor=actor, key=key, note=existing.shortfall_note,
           before=before, after=after)
    _audit(request, "exam_script_batch_prepared", existing, {"updated": True, "before": before, "after": after})
    return existing, False


@transaction.atomic
def send(batch_id, data, *, actor, request=None):
    key = _key(data.get("request_key"))
    _lock_settings_enabled()
    found = ScriptBatch.objects.filter(pk=batch_id).values("sitting_id", "room_id").first()
    if found is None:
        raise HandoverError("This batch was not found.", status=404, code="not_found")
    _may_handle_room(actor, found["sitting_id"], found["room_id"])
    sitting = _lock_sitting(found["sitting_id"])  # a room report or a clear of this sitting waits for us
    batch = _lock_batch(batch_id)
    if _replayed(batch, key, (ScriptHandoverEvent.Action.SENT,)):
        return batch, True
    _check_version(batch, _version(data.get("version")))
    if batch.state not in (ScriptBatch.State.PREPARED, ScriptBatch.State.REFUSED):
        raise HandoverError("This batch has already been sent.", status=409, code="invalid_state")

    lines = list(batch.lines.select_for_update())
    expected = expected_by_paper(sitting, batch.room)
    if set(expected) != {l.schedule_id for l in lines}:
        raise HandoverError("The papers seated in this room changed since the batch was prepared.", status=409,
                            code="papers_changed")
    for line in lines:  # attendance may have changed since preparing: compare with the seats as they are now
        if line.declared_total > expected[line.schedule_id]:
            raise HandoverError("Hall attendance changed since the counts were entered, and a paper now has more "
                                "scripts declared than expected. Update the counts first.", status=409,
                                code="attendance_changed")
        if line.expected_count != expected[line.schedule_id]:
            line.expected_count = expected[line.schedule_id]
            line.save(update_fields=["expected_count"])
    short = [l for l in lines if l.declared_total < l.expected_count]
    if short and not batch.shortfall_note:
        raise HandoverError("Fewer scripts are declared than expected. Edit the batch and say why.",
                            code="shortfall_note_required")

    previous = batch.transfers.order_by("-sent_at").first()
    from_state = batch.state
    batch.state, batch.version = ScriptBatch.State.SENT, batch.version + 1
    batch.holder_kind, batch.holder_user_id, batch.holder_name = ScriptBatch.Holder.INVIGILATOR, actor.id, actor.name
    batch.save(update_fields=["state", "version", "holder_kind", "holder_user_id", "holder_name", "updated_at"])
    declared = _counts_of(lines, "declared")
    transfer = ScriptTransfer.objects.create(
        batch=batch, previous=previous, batch_version=batch.version, request_key=key, sent_by_user_id=actor.id,
        sent_by_name=actor.name, sent_at=timezone.now(), declared=declared,
    )
    for line in short:
        # Sent again after a refusal or cancel with the same shortfall: the open record already says so. Counting it
        # twice would ask for two resolutions of the same missing scripts.
        if ScriptDiscrepancy.objects.filter(
            line=line, category=ScriptDiscrepancy.Category.SHORT_AT_SEND, status=ScriptDiscrepancy.Status.OPEN,
            should_be=line.expected_count, actual=line.declared_total,
        ).exists():
            continue
        ScriptDiscrepancy.objects.create(
            batch=batch, line=line, transfer=transfer, category=ScriptDiscrepancy.Category.SHORT_AT_SEND,
            should_be=line.expected_count, actual=line.declared_total, difference=line.expected_count - line.declared_total,
            explanation=batch.shortfall_note, recorded_by_user_id=actor.id, recorded_by_name=actor.name,
        )
    _event(batch, ScriptHandoverEvent.Action.SENT, from_state, actor=actor, key=key, transfer=transfer,
           note=batch.shortfall_note, after=declared, metadata={"short_papers": len(short)})
    _audit(request, "exam_script_batch_sent", batch, {"transfer": str(transfer.pk), "declared": declared,
                                                       "short_papers": len(short)})
    return batch, False


def _lock_open_transfer(transfer_id, data):
    key = _key(data.get("request_key"))
    version = _version(data.get("version"))
    _lock_settings_enabled()
    found = ScriptTransfer.objects.filter(pk=transfer_id).values_list("batch_id", flat=True).first()
    if found is None:
        raise HandoverError("This transfer was not found.", status=404, code="not_found")
    batch = _lock_batch(found)
    transfer = ScriptTransfer.objects.select_for_update().get(pk=transfer_id)
    return batch, transfer, key, version


def _closing_check(batch, transfer, key, version, *, verb, actions):
    if _replayed(batch, key, actions, transfer):
        return True
    _check_version(batch, version)
    if transfer.state != ScriptTransfer.State.SENT:
        raise HandoverError(f"This transfer is already {transfer.get_state_display().lower()}, so it cannot be {verb}.",
                            status=409, code="invalid_state")
    return False


def _may_receive(actor, transfer, verb):
    if not (actor.manager or actor.receiver):
        raise HandoverError(f"You do not have permission to {verb} scripts for the Exam Cell.", status=403,
                            code="not_a_receiver")
    if actor.id == transfer.sent_by_user_id:
        raise HandoverError(f"You sent these scripts, so someone else must {verb} them.", status=403,
                            code="sender_cannot_receive")


@transaction.atomic
def receive(transfer_id, data, *, actor, request=None):
    batch, transfer, key, version = _lock_open_transfer(transfer_id, data)
    _may_receive(actor, transfer, "receive")  # permission before any replay (M1)
    if _closing_check(batch, transfer, key, version, verb="received",
                      actions=(ScriptHandoverEvent.Action.RECEIVED, ScriptHandoverEvent.Action.PARTIALLY_RECEIVED)):
        return batch, True
    lines = {l.schedule_id: l for l in batch.lines.select_for_update()}
    counts = _parse_lines(data.get("lines"), list(lines), "received")
    note = _text(data.get("note"))
    shortfalls = []
    for paper, received in counts.items():
        line = lines[paper]
        declared = (line.declared_ordinary, line.declared_damaged, line.declared_malpractice)
        for cls, got, sent in zip(CLASSES, received, declared):
            if got > sent:
                raise HandoverError(
                    f"More {cls} scripts are counted for a paper than were sent ({sent}). Extra or reclassified "
                    "scripts cannot be received here; refuse the batch and say why.", code="over_declared")
            if got < sent:
                shortfalls.append((line, cls, sent, got))
    if shortfalls and not note:
        raise HandoverError("Some scripts are missing. Explain the difference to receive the batch in part.",
                            code="explanation_required")

    for paper, (o, d, m) in counts.items():
        line = lines[paper]
        line.received_ordinary, line.received_damaged, line.received_malpractice = o, d, m
        line.save(update_fields=["received_ordinary", "received_damaged", "received_malpractice"])
    partial = bool(shortfalls)
    now = timezone.now()
    received = _counts_of(lines.values(), "received")
    transfer.state = ScriptTransfer.State.PARTIALLY_RECEIVED if partial else ScriptTransfer.State.RECEIVED
    transfer.received, transfer.receipt_note = received, note
    transfer.received_by_user_id, transfer.received_by_name, transfer.received_at = actor.id, actor.name, now
    transfer.closed_by_user_id, transfer.closed_by_name, transfer.closed_at = actor.id, actor.name, now
    transfer.save()
    from_state = batch.state
    batch.state = ScriptBatch.State.PARTIALLY_RECEIVED if partial else ScriptBatch.State.RECEIVED
    batch.version += 1
    batch.holder_kind, batch.holder_user_id, batch.holder_name = ScriptBatch.Holder.EXAM_CELL, actor.id, actor.name
    batch.save(update_fields=["state", "version", "holder_kind", "holder_user_id", "holder_name", "updated_at"])
    for line, cls, sent, got in shortfalls:
        ScriptDiscrepancy.objects.create(
            batch=batch, line=line, transfer=transfer, category=f"missing_{cls}", should_be=sent, actual=got,
            difference=sent - got, explanation=note, recorded_by_user_id=actor.id, recorded_by_name=actor.name,
        )
    action = ScriptHandoverEvent.Action.PARTIALLY_RECEIVED if partial else ScriptHandoverEvent.Action.RECEIVED
    _event(batch, action, from_state, actor=actor, key=key, transfer=transfer, note=note,
           before=transfer.declared, after=received, metadata={"missing_classes": len(shortfalls)})
    _audit(request, f"exam_script_batch_{action}", batch,
           {"transfer": str(transfer.pk), "declared": transfer.declared, "received": received,
            "missing_classes": len(shortfalls)})
    return batch, False


@transaction.atomic
def refuse(transfer_id, data, *, actor, request=None):
    batch, transfer, key, version = _lock_open_transfer(transfer_id, data)
    _may_receive(actor, transfer, "refuse")
    if _closing_check(batch, transfer, key, version, verb="refused", actions=(ScriptHandoverEvent.Action.REFUSED,)):
        return batch, True
    reason = _text(data.get("reason"))
    if not reason:
        raise HandoverError("Say why the batch is refused.", code="reason_required")
    now = timezone.now()
    transfer.state, transfer.refusal_reason = ScriptTransfer.State.REFUSED, reason
    transfer.closed_by_user_id, transfer.closed_by_name, transfer.closed_at = actor.id, actor.name, now
    transfer.save()
    from_state = batch.state
    # The scripts go back to the person who sent them.
    batch.state, batch.version = ScriptBatch.State.REFUSED, batch.version + 1
    batch.holder_kind, batch.holder_user_id, batch.holder_name = (ScriptBatch.Holder.INVIGILATOR, transfer.sent_by_user_id,
                                                                  transfer.sent_by_name)
    batch.save(update_fields=["state", "version", "holder_kind", "holder_user_id", "holder_name", "updated_at"])
    _event(batch, ScriptHandoverEvent.Action.REFUSED, from_state, actor=actor, key=key, transfer=transfer, note=reason)
    _audit(request, "exam_script_batch_refused", batch, {"transfer": str(transfer.pk), "reason": reason})
    return batch, False


@transaction.atomic
def cancel(transfer_id, data, *, actor, request=None):
    """The sender (or a handover manager) takes back a transfer nobody has received. A receipt is never undone."""
    batch, transfer, key, version = _lock_open_transfer(transfer_id, data)
    if not (actor.manager or actor.id == transfer.sent_by_user_id):
        raise HandoverError("Only the person who sent these scripts, or a handover manager, can cancel the transfer.",
                            status=403, code="not_the_sender")
    if _closing_check(batch, transfer, key, version, verb="cancelled", actions=(ScriptHandoverEvent.Action.CANCELLED,)):
        return batch, True
    reason = _text(data.get("reason"))
    if not reason:
        raise HandoverError("Say why the transfer is cancelled.", code="reason_required")
    now = timezone.now()
    transfer.state, transfer.cancellation_reason = ScriptTransfer.State.CANCELLED, reason
    transfer.closed_by_user_id, transfer.closed_by_name, transfer.closed_at = actor.id, actor.name, now
    transfer.save()
    from_state = batch.state
    batch.state, batch.version = ScriptBatch.State.PREPARED, batch.version + 1
    batch.holder_kind, batch.holder_user_id, batch.holder_name = (ScriptBatch.Holder.INVIGILATOR, transfer.sent_by_user_id,
                                                                  transfer.sent_by_name)
    batch.save(update_fields=["state", "version", "holder_kind", "holder_user_id", "holder_name", "updated_at"])
    _event(batch, ScriptHandoverEvent.Action.CANCELLED, from_state, actor=actor, key=key, transfer=transfer, note=reason)
    _audit(request, "exam_script_batch_cancelled", batch, {"transfer": str(transfer.pk), "reason": reason})
    return batch, False


# --- used by the rest of the examinations app -------------------------------------------------------------------


def room_report_frozen(sitting_id, room_id):
    """BD9: the room report is frozen once the room's scripts have left prepared: sent, refused (until the batch is
    prepared again) or received. Returns the batch state that freezes it, or None."""
    state = (ScriptBatch.objects.filter(sitting_id=sitting_id, room_id=room_id, kind=ScriptBatch.Kind.ROOM)
             .values_list("state", flat=True).first())
    return state if state and state != ScriptBatch.State.PREPARED else None


def open_transfer_count():
    return ScriptTransfer.objects.filter(state=ScriptTransfer.State.SENT).count()
