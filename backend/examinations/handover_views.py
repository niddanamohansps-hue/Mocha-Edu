"""API for answer-script handover (examinations.handover). All rules live in the service; these views only check
who is asking, parse ids, and turn a HandoverError into its status (400, 403, 404 or 409). Records exist only in the
school's own schema, so another school's id is simply not found (404)."""
import uuid

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.tenant_access import IsTenantMember
from roles.permissions import HasPermission

from . import handover
from .handover import Actor, HandoverError


def _actor(request, view):
    def has(code):
        return HasPermission(code)().has_permission(request, view)

    return Actor(request.user, manager=has("manage_script_handover"), receiver=has("receive_exam_scripts"),
                 viewer=has("view_script_handover"))


def _uuid(value, what):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        raise NotFound(f"This {what} was not found.")


def _answer(exc):
    return Response({"error": str(exc), "code": exc.code}, status=exc.status)


class _SchoolOnly(APIView):
    """Handover records live in a school's schema; outside one there is nothing to find.
    Only members of this school get in (as the default policy would require); each action then checks roles."""

    permission_classes = [IsAuthenticated, IsTenantMember]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        tenant = getattr(request, "tenant", None)
        if tenant is None or tenant.schema_name == "public":
            raise NotFound("Script handover is only available inside a school.")


class ScriptBatchViewSet(_SchoolOnly, viewsets.ViewSet):
    """Room batches. Listing and reading: handover managers, receivers and viewers see every batch; an invigilator
    sees the batches of the rooms they are on duty in. Writing: see examinations.handover."""

    def _visible(self, request, pk):
        actor = _actor(request, self)
        batch = handover.visible_batches(actor).filter(pk=_uuid(pk, "batch")).first()
        if batch is None:
            raise NotFound("This batch was not found.")
        return actor, batch

    def list(self, request):
        actor = _actor(request, self)
        qs = handover.visible_batches(actor)
        if request.query_params.get("examination"):
            qs = qs.filter(examination_id=_uuid(request.query_params["examination"], "examination"))
        if request.query_params.get("state"):
            qs = qs.filter(state__in=request.query_params["state"].split(","))
        qs = handover.with_details(qs).order_by("sitting__date", "sitting__start_time", "room__name")
        return Response([handover.batch_dict(b, actor) for b in qs])

    def retrieve(self, request, pk=None):
        actor, batch = self._visible(request, pk)
        return Response(handover.load_batch(batch.pk, actor))

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        _, batch = self._visible(request, pk)
        return Response(handover.history(batch))

    @action(detail=False, methods=["get", "post"])
    def room(self, request):
        """GET ?sitting=&room=: the room's batch, or what a new one would hold. POST: prepare or change it."""
        from timetable.models import Room

        from .models import ExamSitting, ScriptBatch

        actor = _actor(request, self)
        source = request.query_params if request.method == "GET" else request.data
        sitting = ExamSitting.objects.select_related("examination").filter(pk=_uuid(source.get("sitting"), "sitting")).first()
        room = Room.objects.filter(pk=_uuid(source.get("room"), "room")).first()
        if sitting is None or room is None:
            raise NotFound("This sitting or room was not found.")
        staff = actor.manager or actor.receiver or actor.viewer
        if not (staff or handover.on_duty(actor.id, sitting.pk, room.pk)):
            raise PermissionDenied("Only an invigilator on duty in this room can hand over its scripts.")
        if request.method == "GET":
            batch = ScriptBatch.objects.filter(sitting=sitting, room=room, kind=ScriptBatch.Kind.ROOM).first()
            return Response({
                "enabled": handover.is_enabled(),
                "may_hand_over": actor.manager or handover.on_duty(actor.id, sitting.pk, room.pk),
                "sitting": {"id": str(sitting.pk), "examination": sitting.examination.name, "date": sitting.date,
                            "start_time": sitting.start_time, "end_time": sitting.end_time},
                "room": {"id": str(room.pk), "name": room.name},
                "draft": handover.draft_for_room(sitting, room),
                "batch": handover.load_batch(batch.pk, actor) if batch else None,
            })
        try:
            batch, replayed = handover.prepare(sitting.pk, room.pk, request.data, actor=actor, request=request)
        except HandoverError as exc:
            return _answer(exc)
        return Response({"batch": handover.load_batch(batch.pk, actor), "replayed": replayed})

    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        actor = _actor(request, self)
        try:
            batch, replayed = handover.send(_uuid(pk, "batch"), request.data, actor=actor, request=request)
        except HandoverError as exc:
            return _answer(exc)
        return Response({"batch": handover.load_batch(batch.pk, actor), "replayed": replayed})


class ScriptTransferViewSet(_SchoolOnly, viewsets.ViewSet):
    """Closing a transfer: the Exam Cell receives or refuses it; the sender may cancel it before anyone does."""

    def _close(self, request, pk, fn):
        actor = _actor(request, self)
        try:
            batch, replayed = fn(_uuid(pk, "transfer"), request.data, actor=actor, request=request)
        except HandoverError as exc:
            return _answer(exc)
        return Response({"batch": handover.load_batch(batch.pk, actor), "replayed": replayed})

    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        return self._close(request, pk, handover.receive)

    @action(detail=True, methods=["post"])
    def refuse(self, request, pk=None):
        return self._close(request, pk, handover.refuse)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._close(request, pk, handover.cancel)


class HandoverSummaryView(_SchoolOnly, APIView):
    """C1 dashboard counts. For handover managers, receivers and viewers."""

    def get(self, request):
        actor = _actor(request, self)
        if not (actor.manager or actor.receiver or actor.viewer):
            raise PermissionDenied("You do not have permission to view script handover.")
        exam = request.query_params.get("examination")
        return Response(handover.summary(_uuid(exam, "examination") if exam else None))


class HandoverStatusView(_SchoolOnly, APIView):
    """Is script handover on, and may this person use the Exam Cell screens. Any signed-in member of the school."""

    def get(self, request):
        return Response(handover.status_for(_actor(request, self)))
