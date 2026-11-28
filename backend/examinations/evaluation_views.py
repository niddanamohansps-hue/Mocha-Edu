"""API for evaluator assignment and script issue (examinations.evaluation). Rules live in the service; these views
check who is asking, parse ids, and turn a HandoverError into its status."""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from roles.permissions import HasPermission

from . import evaluation, shortfalls
from .evaluation import Actor
from .handover import HandoverError, is_enabled
from .handover_views import _SchoolOnly, _answer, _uuid


def _actor(request, view):
    def has(code):
        return HasPermission(code)().has_permission(request, view)

    return Actor(request.user, assigner=has("assign_evaluators"), manager=has("manage_script_handover"),
                 viewer=has("view_script_handover"))


def _payload(ev, actor, replayed=False):
    ev.refresh_from_db()
    body = evaluation.evaluation_dict(ev, actor, evaluation.held(ev.schedule_id)["counts"])
    body["replayed"] = replayed
    return Response(body)


class PaperEvaluationViewSet(_SchoolOnly, viewsets.ViewSet):
    """GET ?examination=<id>: the Exam Cell's paper list (assigners and viewers). GET mine/: the evaluator's own
    papers. Writes: assign (POST, by paper), issue (original or supplementary), cancel-issue and acknowledge (the
    open issue; an optional ``issue`` id must name it)."""

    def list(self, request):
        actor = _actor(request, self)
        if not actor.viewer:
            return Response({"error": "You do not have permission to see evaluator assignments."}, status=403)
        exam = request.query_params.get("examination")
        if not exam:
            return Response({"error": "Choose an examination."}, status=400)
        return Response(evaluation.papers(_uuid(exam, "examination"), actor))

    @action(detail=False, methods=["get"])
    def mine(self, request):
        return Response(evaluation.mine(_actor(request, self)))

    def _visible(self, request, pk):
        actor = _actor(request, self)
        ev = evaluation.visible(actor).filter(pk=_uuid(pk, "evaluation")).first()
        if ev is None:
            raise NotFound("This evaluation was not found.")
        return actor, ev

    def retrieve(self, request, pk=None):
        actor, ev = self._visible(request, pk)
        return Response(evaluation.evaluation_dict(ev, actor, evaluation.held(ev.schedule_id)["counts"]))

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        _, ev = self._visible(request, pk)
        return Response(evaluation.history(ev))

    @action(detail=False, methods=["post"])
    def assign(self, request):
        actor = _actor(request, self)
        try:
            ev, replayed = evaluation.assign(_uuid(request.data.get("schedule"), "paper"), request.data,
                                             actor=actor, request=request)
        except HandoverError as exc:
            return _answer(exc)
        return _payload(ev, actor, replayed)

    def _write(self, request, pk, fn):
        actor = _actor(request, self)
        try:
            ev, replayed = fn(_uuid(pk, "evaluation"), request.data, actor=actor, request=request)
        except HandoverError as exc:
            return _answer(exc)
        return _payload(ev, actor, replayed)

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        return self._write(request, pk, evaluation.issue)

    @action(detail=True, methods=["post"], url_path="cancel-issue")
    def cancel_issue(self, request, pk=None):
        return self._write(request, pk, evaluation.cancel_issue)

    @action(detail=True, methods=["post"])
    def acknowledge(self, request, pk=None):
        return self._write(request, pk, evaluation.acknowledge)

    # C3: the evaluator returns the scripts; the Exam Cell receives them.
    @action(detail=True, methods=["post"], url_path="return")
    def return_scripts(self, request, pk=None):
        return self._write(request, pk, evaluation.return_scripts)

    @action(detail=True, methods=["post"], url_path="cancel-return")
    def cancel_return(self, request, pk=None):
        return self._write(request, pk, evaluation.cancel_return)

    @action(detail=True, methods=["post"], url_path="receive-return")
    def receive_return(self, request, pk=None):
        return self._write(request, pk, evaluation.receive_return)


class ShortfallViewSet(_SchoolOnly, viewsets.ViewSet):
    """C3: every recorded shortfall (rooms, issue and return), for those who see script handover; resolving one is
    for those who manage it. GET ?examination=&status=open|resolved; POST <id>/resolve/ {resolution, note}."""

    def list(self, request):
        actor = _actor(request, self)
        if not actor.viewer:
            return Response({"error": "You do not have permission to see script shortfalls."}, status=403)
        exam = request.query_params.get("examination")
        rows = shortfalls.listing(examination_id=_uuid(exam, "examination") if exam else None,
                                  status=request.query_params.get("status") or None)
        return Response({"can_resolve": actor.manager, "results": [shortfalls.shortfall_dict(d) for d in rows[:500]]})

    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        actor = _actor(request, self)
        try:
            d = shortfalls.resolve(_uuid(pk, "shortfall"), request.data, actor=actor, request=request)
        except HandoverError as exc:
            return _answer(exc)
        return Response(shortfalls.shortfall_dict(d))


class EvaluationStatusView(_SchoolOnly, APIView):
    """For the navigation: may this user assign, and do they have papers to evaluate."""

    def get(self, request):
        actor = _actor(request, self)
        return Response({
            "enabled": is_enabled(),
            "can_assign": actor.assigner,
            "can_view": actor.viewer,
            # M6: by the evaluator's current login, not the one copied at assignment.
            "assigned_to_me": evaluation._mine_qs(actor).count(),
            "waiting_for_me": evaluation.waiting_for(actor),
        })
