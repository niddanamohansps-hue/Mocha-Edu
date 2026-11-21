"""HTTP endpoints for marks approval (rules in examinations.approval)."""
import logging

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.audit import log_action_required
from core.query_params import uuid_param
from roles.permissions import HasPermission

from . import approval
from .models import ExamResponsibility, ExamSchedule, Examination, MarksSubmission, MarksSubmissionEvent
from .services import is_owner, user_can_access_schedule

logger = logging.getLogger(__name__)
State = MarksSubmission.State
ACTION_URLS = {
    "submit": MarksSubmissionEvent.Action.SUBMIT,
    "hod-approve": MarksSubmissionEvent.Action.HOD_APPROVE,
    "controller-approve": MarksSubmissionEvent.Action.CONTROLLER_APPROVE,
    "reopen": MarksSubmissionEvent.Action.REOPEN,
    "acknowledge": MarksSubmissionEvent.Action.ACKNOWLEDGE,
}


def _names(ids):
    from .views import _user_names

    return _user_names(ids)


def _covers_me(request, schedule, kind):
    from .services import get_staff_member_for_user

    staff = get_staff_member_for_user(request.user)
    return staff is not None and approval.covering(kind, schedule).filter(staff_member=staff).exists()


def can_see_paper(request, schedule):
    """Who may see a paper's approval status and history: the owner, anyone who may publish, the paper's teacher
    (or staff who are not teachers, as for marks), and HODs / controllers whose assignment covers it."""
    if is_owner(request) or HasPermission("publish_results").has_permission(request, None):
        return True
    if user_can_access_schedule(request, schedule):
        return True
    return _covers_me(request, schedule, ExamResponsibility.Kind.HOD) or _covers_me(
        request, schedule, ExamResponsibility.Kind.CONTROLLER)


def paper_row(schedule, sub, names=None):
    names = names or {}
    state = sub.state if sub else State.DRAFT
    return {
        "schedule": str(schedule.id),
        "examination": str(schedule.examination_id),
        "subject": schedule.subject.name,
        "section": schedule.section.name if schedule.section_id else "",
        "level": schedule.section.level.name if schedule.section_id else "",
        "date": schedule.date,
        "state": state,
        "state_label": MarksSubmission.State(state).label,
        "version": sub.version if sub else 1,
        "is_locked": schedule.is_locked,
        "needs_acknowledgment": bool(sub and sub.needs_acknowledgment),
        "submitted_by": names.get(str(sub.submitted_by_user_id), "") if sub and sub.submitted_by_user_id else "",
        "submitted_by_user_id": str(sub.submitted_by_user_id) if sub and sub.submitted_by_user_id else None,
        "hod_decided_by": names.get(str(sub.hod_decided_by_user_id), "") if sub and sub.hod_decided_by_user_id else "",
        "hod_decided_by_user_id": str(sub.hod_decided_by_user_id) if sub and sub.hod_decided_by_user_id else None,
        "updated_at": sub.updated_at if sub else None,
    }


def _event_row(event, names):
    return {
        "id": str(event.id), "action": event.action, "action_label": event.get_action_display(),
        "from_state": event.from_state, "to_state": event.to_state, "version": event.version,
        "actor": names.get(str(event.actor_user_id), "") if event.actor_user_id else "",
        "actor_capacity": event.actor_capacity, "comment": event.comment, "mark_count": event.mark_count,
        "gaps": event.gaps, "gap_reason": event.gap_reason, "created_at": event.created_at,
    }


class SubmissionView(APIView):
    """GET /schedules/{id}/submission/ - the paper's approval status and full history (read only: a paper with no
    submission yet is reported as a version-1 draft without creating anything)."""

    permission_classes = [IsAuthenticated, HasPermission("view_examinations")]

    def get(self, request, pk):
        schedule = get_object_or_404(ExamSchedule.objects.select_related("examination", "subject", "section__level"), pk=pk)
        if not can_see_paper(request, schedule):
            return Response({"error": "You cannot see this paper."}, status=status.HTTP_404_NOT_FOUND)
        sub = MarksSubmission.objects.filter(schedule=schedule).first()
        events = list(sub.events.order_by("-created_at", "-id")) if sub else []
        ids = [e.actor_user_id for e in events]
        if sub:
            ids += [sub.submitted_by_user_id, sub.hod_decided_by_user_id]
        names = _names(ids)
        latest_submit = next((e for e in events if e.action == MarksSubmissionEvent.Action.SUBMIT), None)
        return Response({
            **paper_row(schedule, sub, names),
            "approval_enabled": approval.enabled(),
            "is_published": schedule.examination.is_published,
            "has_hod": approval.covering(ExamResponsibility.Kind.HOD, schedule).exists(),
            "submitted_gaps": latest_submit.gaps if latest_submit else [],
            "submitted_gap_reason": latest_submit.gap_reason if latest_submit else "",
            "events": [_event_row(e, names) for e in events],
        })


class SubmissionActionView(APIView):
    """POST /schedules/{id}/submission/<action>/ with ``expected_version`` (and ``comment`` / ``gap_reason``).
    Every rule (permission, assignment, identity, version, digest, state) is enforced by approval.transition."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk, action):
        if action == "return":
            sub = MarksSubmission.objects.filter(schedule_id=pk).only("state").first()
            # Who returns depends on where the paper is: the HOD before HOD approval, the controller after it.
            act = (MarksSubmissionEvent.Action.CONTROLLER_RETURN if sub and sub.state == State.HOD_APPROVED
                   else MarksSubmissionEvent.Action.HOD_RETURN)
        elif action in ACTION_URLS:
            act = ACTION_URLS[action]
        else:
            return Response({"error": "Unknown action.", "code": "invalid_transition"}, status=status.HTTP_404_NOT_FOUND)
        schedule = get_object_or_404(ExamSchedule, pk=pk)
        try:
            sub = approval.transition(
                request, schedule.id, act, expected_version=request.data.get("expected_version"),
                comment=request.data.get("comment", ""), gap_reason=request.data.get("gap_reason", ""),
            )
        except APIException:
            raise
        except Exception:
            # The transaction rolled back (for example the required audit record could not be written).
            logger.exception("Marks approval action %s on schedule %s failed", action, pk)
            return Response({"error": "This step could not be saved. Nothing was changed; try again.",
                             "code": "not_saved"}, status=status.HTTP_400_BAD_REQUEST)
        schedule.refresh_from_db()
        return Response(paper_row(ExamSchedule.objects.select_related("subject", "section__level").get(pk=schedule.pk), sub,
                                  _names([sub.submitted_by_user_id, sub.hod_decided_by_user_id])))


class SubmissionQueueView(APIView):
    """GET /submissions/?as=teacher|hod|controller&examination=&state=

    * teacher: the caller's own papers of one examination (all states, drafts included).
    * hod: submitted papers in subjects the caller is HOD for (the owner sees all).
    * controller: HOD-approved papers, and published papers waiting for acknowledgment, in the caller's scope."""

    permission_classes = [IsAuthenticated, HasPermission("view_examinations")]

    def get(self, request):
        role = request.query_params.get("as", "teacher")
        exam_id = uuid_param(request, "examination")
        schedules = ExamSchedule.objects.select_related("examination", "subject", "section__level")
        if exam_id:
            schedules = schedules.filter(examination_id=exam_id)
        owner = is_owner(request)

        if role == "teacher":
            from .views import schedules_visible_to

            if not exam_id:
                return Response({"error": "Choose an examination.", "code": "examination_required"}, status=400)
            scoped = schedules_visible_to(request, schedules)
            schedules = schedules if scoped is None else scoped
        elif role in ("hod", "controller"):
            kind = ExamResponsibility.Kind.HOD if role == "hod" else ExamResponsibility.Kind.CONTROLLER
            perm = "review_marks" if role == "hod" else "approve_marks"
            if not owner:
                if not HasPermission(perm).has_permission(request, None):
                    return Response({"results": [], "count": 0})
                schedules = [s for s in schedules.filter(marks_submission__isnull=False) if _covers_me(request, s, kind)]
            wanted = {State.SUBMITTED} if role == "hod" else {State.HOD_APPROVED}
            state_param = request.query_params.get("state")
            if state_param in State.values:
                wanted = {state_param}
            schedules = list(schedules)
            subs = {s.schedule_id: s for s in MarksSubmission.objects.filter(schedule__in=[s.id for s in schedules])}
            schedules = [
                s for s in schedules if s.id in subs and (
                    subs[s.id].state in wanted or (role == "controller" and subs[s.id].needs_acknowledgment))
            ]
        else:
            return Response({"error": "Unknown queue."}, status=status.HTTP_400_BAD_REQUEST)

        schedules = list(schedules)
        subs = {s.schedule_id: s for s in MarksSubmission.objects.filter(schedule__in=[s.id for s in schedules])}
        names = _names([u for s in subs.values() for u in (s.submitted_by_user_id, s.hod_decided_by_user_id)])
        rows = [paper_row(s, subs.get(s.id), names) for s in sorted(schedules, key=lambda s: (s.date, s.start_time, str(s.id)))]
        return Response({"results": rows, "count": len(rows), "approval_enabled": approval.enabled()})


class ApprovalProgressView(APIView):
    """GET /examinations/{id}/approval-progress/ - counts per state and one row per paper the caller may see."""

    permission_classes = [IsAuthenticated, HasPermission("view_examinations")]

    def get(self, request, pk):
        exam = get_object_or_404(Examination, pk=pk)
        schedules = [
            s for s in ExamSchedule.objects.filter(examination=exam).select_related("examination", "subject", "section__level")
            .order_by("date", "start_time", "id") if can_see_paper(request, s)
        ]
        subs = {s.schedule_id: s for s in MarksSubmission.objects.filter(schedule__in=[s.id for s in schedules])}
        names = _names([u for s in subs.values() for u in (s.submitted_by_user_id, s.hod_decided_by_user_id)])
        rows = [paper_row(s, subs.get(s.id), names) for s in schedules]
        counts = {state: 0 for state in State.values}
        for row in rows:
            counts[row["state"]] += 1
        return Response({
            "approval_enabled": approval.enabled(), "is_published": exam.is_published, "counts": counts,
            "locked": sum(1 for r in rows if r["is_locked"]),
            "needs_acknowledgment": sum(1 for r in rows if r["needs_acknowledgment"]),
            "ready_to_publish": bool(rows) and counts[State.CONTROLLER_APPROVED] == len(rows),
            "papers": rows,
        })


# --- responsibilities ---------------------------------------------------------------------------------------

class ExamResponsibilitySerializer(serializers.ModelSerializer):
    staff_name = serializers.SerializerMethodField()
    subject_name = serializers.CharField(source="subject.name", read_only=True, default=None)
    level_name = serializers.CharField(source="level.name", read_only=True, default=None)
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)

    class Meta:
        model = ExamResponsibility
        fields = [
            "id", "kind", "staff_member", "staff_name", "subject", "subject_name", "level", "level_name",
            "academic_year", "academic_year_name", "valid_from", "valid_to", "is_active", "created_at", "deactivated_at",
        ]
        read_only_fields = ["is_active", "created_at", "deactivated_at"]

    def get_staff_name(self, obj):
        p = obj.staff_member.profile
        return f"{p.first_name} {p.last_name}".strip()

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        subject = attrs.get("subject", getattr(self.instance, "subject", None))
        level = attrs.get("level", getattr(self.instance, "level", None))
        valid_from = attrs.get("valid_from", getattr(self.instance, "valid_from", None))
        valid_to = attrs.get("valid_to", getattr(self.instance, "valid_to", None))
        if kind == ExamResponsibility.Kind.HOD and subject is None:
            raise serializers.ValidationError({"subject": ["Choose the subject this HOD reviews."]})
        if kind == ExamResponsibility.Kind.CONTROLLER and subject is not None:
            raise serializers.ValidationError({"subject": ["A controller is not assigned to a subject."]})
        # A subject belongs to one class level, so a HOD's level (if given) must be that subject's level.
        if kind == ExamResponsibility.Kind.HOD and level is not None and subject.level_id != level.id:
            raise serializers.ValidationError({"level": ["This subject belongs to a different class level."]})
        if valid_from and valid_to and valid_to < valid_from:
            raise serializers.ValidationError({"valid_to": ["The end date is before the start date."]})
        return attrs


class ExamResponsibilityViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                                viewsets.GenericViewSet):
    """HOD and controller assignments. No delete: POST /{id}/deactivate/ ends one and keeps the record."""

    serializer_class = ExamResponsibilitySerializer
    permission_classes = [IsAuthenticated, HasPermission("manage_examinations")]

    def get_queryset(self):
        qs = ExamResponsibility.objects.select_related("staff_member__profile", "subject", "level", "academic_year")
        for param in ("kind", "academic_year", "subject", "staff_member"):
            if self.request.query_params.get(param):
                qs = qs.filter(**{param: self.request.query_params[param]})
        if self.request.query_params.get("active") in ("1", "true"):
            qs = qs.filter(is_active=True)
        return qs

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                row = serializer.save(created_by_user_id=self.request.user.id)
                log_action_required(self.request, "exam_responsibility_assigned", "ExamResponsibility", row.id, {
                    "kind": row.kind, "staff_member": str(row.staff_member_id), "subject": str(row.subject_id or ""),
                    "level": str(row.level_id or ""), "academic_year": str(row.academic_year_id),
                })
        except IntegrityError:
            raise serializers.ValidationError({"non_field_errors": ["This person already has this assignment."]})

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        with transaction.atomic():
            row = ExamResponsibility.objects.select_for_update().get(pk=self.get_object().pk)
            if not row.is_active:
                return Response({"error": "This assignment has already ended."}, status=status.HTTP_400_BAD_REQUEST)
            row.is_active = False
            row.deactivated_by_user_id, row.deactivated_at = request.user.id, timezone.now()
            row.save(update_fields=["is_active", "deactivated_by_user_id", "deactivated_at"])
            log_action_required(request, "exam_responsibility_ended", "ExamResponsibility", row.id,
                                {"kind": row.kind, "staff_member": str(row.staff_member_id)})
        return Response(self.get_serializer(row).data)
