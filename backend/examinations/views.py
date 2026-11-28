import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from core.query_params import object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.audit import log_action
from core.pagination import StandardResultsPagination
from roles.permissions import HasPermission

from .models import (
    CoScholasticActivity,
    CoScholasticGrade,
    ExamResult,
    ExamSchedule,
    ExamScheduleComponent,
    Examination,
    ExamType,
    GradeBoundary,
    TermWeightage,
)
from .serializers import (
    BulkCoScholasticGradeEntrySerializer,
    CoScholasticActivitySerializer,
    CoScholasticGradeSerializer,
    ExamMarkBulkSerializer,
    ExamResultSerializer,
    ExamScheduleComponentSerializer,
    ExamScheduleCreateUpdateSerializer,
    ExamScheduleSerializer,
    ExaminationSerializer,
    ExamTypeSerializer,
    GradeBoundarySerializer,
    TermWeightageSerializer,
)
from .services import (
    get_instructor_for_user,
    get_staff_member_for_user,
    get_student_for_user,
    is_owner,
    publish_examination,
    user_can_access_schedule,
    user_can_access_student_result,
)

logger = logging.getLogger(__name__)


class ExamTypeViewSet(viewsets.ModelViewSet):
    queryset = ExamType.objects.all()
    serializer_class = ExamTypeSerializer

    def get_permissions(self):
        perm = HasPermission("view_examinations" if self.action in ("list", "retrieve") else "manage_examinations")
        return [IsAuthenticated(), perm]


class ExaminationViewSet(viewsets.ModelViewSet):
    queryset = Examination.objects.select_related("exam_type")
    serializer_class = ExaminationSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["academic_year", "exam_type", "is_published"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            perm = HasPermission("view_examinations")
        elif self.action == "publish":
            perm = HasPermission("publish_results")
        elif self.action == "marks_completeness":
            perm = HasPermission("view_examinations")
        elif self.action == "request_publication":
            perm = HasPermission("manage_examinations")
        else:
            perm = HasPermission("manage_examinations")
        return [IsAuthenticated(), perm]

    def perform_create(self, serializer):
        examination = serializer.save()
        log_action(
            self.request, action="examination_created", model_name="Examination", object_id=examination.id,
            changes={"name": examination.name, "academic_year": examination.academic_year},
        )

    def perform_update(self, serializer):
        instance = self.get_object()
        if instance.is_published:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"non_field_errors": ["A published examination cannot be edited."]})
        examination = serializer.save()
        log_action(
            self.request, action="examination_updated", model_name="Examination", object_id=examination.id,
            changes={"name": examination.name},
        )

    def perform_destroy(self, instance):
        if instance.is_published:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"non_field_errors": ["A published examination cannot be deleted."]})
        exam_id, name = instance.id, instance.name
        from .approval import release_empty_drafts

        with transaction.atomic():
            # The examination first (the lock order's head): preparing a script batch takes it too, so a batch made
            # while this delete waits is seen below, and one made later finds the examination gone.
            from rest_framework.exceptions import ValidationError

            from .models import Examination, PaperEvaluation, ScriptBatch

            if not list(Examination.objects.select_for_update().filter(pk=exam_id).values_list("pk", flat=True)):
                raise ValidationError({"non_field_errors": ["This examination was already deleted."]})
            if ScriptBatch.objects.filter(examination_id=exam_id).exists():
                raise ValidationError({"non_field_errors": [
                    "Answer scripts of this examination have been handed over, so it cannot be deleted. "
                    "Custody records are kept."]})
            if PaperEvaluation.objects.filter(examination_id=exam_id).exists():
                raise ValidationError({"non_field_errors": [
                    "Evaluators are assigned to papers of this examination, so it cannot be deleted. "
                    "Custody records are kept."]})
            # Empty papers' untouched approval drafts must not block deleting a draft examination.
            release_empty_drafts(list(instance.schedules.select_for_update()), request=self.request)
            _delete_or_refuse(instance, "examination")
        log_action(self.request, action="examination_deleted", model_name="Examination", object_id=exam_id, changes={"name": name})

    @action(detail=True, methods=["post"], url_path="request-publication")
    def request_publication(self, request, pk=None):
        """Ask for the results to be published. With two-person publishing on, someone else then publishes."""
        from django.utils import timezone

        examination = self.get_object()
        if examination.is_published:
            return Response({"error": "This examination is already published."}, status=status.HTTP_400_BAD_REQUEST)
        examination.publication_requested_by_user_id = request.user.id
        examination.publication_requested_at = timezone.now()
        examination.save(update_fields=["publication_requested_by_user_id", "publication_requested_at", "updated_at"])
        log_action(request, action="results_publication_requested", model_name="Examination", object_id=examination.id)
        _tell_publishers(examination, exclude=request.user.id)
        return Response(ExaminationSerializer(examination).data)

    @action(detail=True, methods=["post"], url_path="remind-marks")
    def remind_marks(self, request, pk=None):
        """Send each assigned teacher who has papers left to finish a reminder."""
        from .progress import remind_pending_marks

        examination = self.get_object()
        if examination.is_published:
            return Response({"error": "Results are already published."}, status=status.HTTP_400_BAD_REQUEST)
        result = remind_pending_marks(examination)
        log_action(request, action="marks_reminders_sent", model_name="Examination", object_id=examination.id,
                   changes=result)
        return Response(result)

    @action(detail=True, methods=["post"], url_path="publish-date-sheet")
    def publish_date_sheet(self, request, pk=None):
        """Tell the students and parents of every class sitting this examination that the date sheet is out."""
        from rest_framework.exceptions import ValidationError

        from .allocation import AllocationError
        from .date_sheet import publish_date_sheet

        examination = self.get_object()
        try:
            publish_date_sheet(examination, request)
        except AllocationError as exc:
            raise ValidationError(str(exc))
        examination.refresh_from_db()
        return Response(ExaminationSerializer(examination).data)

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        examination = self.get_object()
        from .models import ExaminationSettings

        if ExaminationSettings.load().require_separate_publisher:
            requester = examination.publication_requested_by_user_id
            if requester is None:
                return Response({"error": "Ask for publication first; a different person then publishes the results."},
                                status=status.HTTP_400_BAD_REQUEST)
            if requester == request.user.id:
                return Response({"error": "You asked for these results to be published, so someone else must publish them."},
                                status=status.HTTP_400_BAD_REQUEST)
        # Publishing with marks still missing needs a stated reason; it is written to the audit log with the gaps.
        incomplete_reason = str(request.data.get("incomplete_reason") or "").strip()[:500]

        def record_exception(exam, report, reason):
            # Inside the publish transaction: if this record cannot be written, nothing is published.
            from core.audit import log_action_required

            log_action_required(
                request, action="results_published_with_missing_marks", model_name="Examination", object_id=exam.id,
                changes={"reason": reason, "missing": report["missing"],
                         "gaps": [{k: g[k] for k in ("schedule", "subject", "student", "reason")} for g in report["gaps"][:200]]},
            )

        def record_publication(exam, result_count):
            # Inside the publish transaction: the normal publication record is required, exactly once.
            from core.audit import log_action_required

            log_action_required(
                request, action="results_published", model_name="Examination", object_id=exam.id,
                changes={"name": exam.name, "result_count": result_count},
            )

        try:
            publish_examination(
                examination, incomplete_reason=incomplete_reason, on_incomplete=record_exception,
                published_by_user_id=request.user.id, on_published=record_publication,
            )
        except Exception as exc:
            from rest_framework.exceptions import ValidationError

            if isinstance(exc, ValidationError):
                raise
            logger.exception("Publishing examination %s failed", examination.pk)
            raise ValidationError({"non_field_errors": ["The results could not be published. Nothing was changed; try again."]})

        examination.refresh_from_db()
        data = ExaminationSerializer(examination).data
        # BD10: scripts still on their way, or discrepancies still open, are reported - never a reason to refuse.
        from .handover import publication_warnings

        warnings = publication_warnings(examination)
        if warnings:
            data = {**data, "script_handover": warnings}
        return Response(data)

    @action(detail=True, methods=["get"], url_path="marks-completeness")
    def marks_completeness(self, request, pk=None):
        """Which required marks are still missing (read only). Publishing is refused while any are.

        Scoped like the schedule list: a teacher sees only the papers (section and subject) they teach, so no
        names or gaps from other classes; the owner and non-teaching staff with this permission see every paper.
        Anyone who may publish results (publish_results) sees every paper too, even if they also teach: they are
        deciding about the whole examination. The publish gate itself always checks every paper.
        """
        from .results import completeness

        examination = self.get_object()
        if HasPermission("publish_results").has_permission(request, self):
            report = completeness(examination)
            from .handover import publication_warnings

            warnings = publication_warnings(examination)  # BD10: shown before publishing, never a blocker
            if warnings:
                report = {**report, "script_handover": warnings}
            return Response(report)
        visible = schedules_visible_to(request, ExamSchedule.objects.filter(examination=examination))
        if visible is None:
            return Response(completeness(examination))
        report = completeness(examination, schedule_ids={s for s in visible.values_list("id", flat=True)})
        report["scope"] = "assigned_papers"
        return Response(report)


def schedules_visible_to(request, qs):
    """The papers ``request.user`` may see: ``None`` means all of them (the owner, or staff who are not teachers);
    otherwise ``qs`` narrowed to the exact (section, subject) pairs the teacher is assigned. Used by the schedule list
    and by the marks-completeness report, so both follow one rule."""
    if is_owner(request) or get_instructor_for_user(request.user) is None:
        return None

    instructor = get_instructor_for_user(request.user)
    from academics.models import SubjectAssignment

    pairs = set(SubjectAssignment.objects.filter(instructor=instructor).values_list("section_id", "subject_id"))
    # BD-C3-1: and the papers whose scripts they hold as evaluator.
    from .evaluation import evaluator_schedule_ids

    evaluating = evaluator_schedule_ids(request.user.id)
    if not pairs and not evaluating:
        return qs.none()
    # Exact (section, subject) pairs: teaching Maths in A and Science in B must not show Science in A.
    from django.db.models import Q

    match = Q(pk__in=evaluating)
    for section_id, subject_id in pairs:
        match |= Q(section_id=section_id, subject_id=subject_id)
    return qs.filter(match)


def _delete_or_refuse(instance, what, as_response=False):
    """Deletes, unless marks (protected evidence) depend on it. Then nothing is deleted and the user is told why."""
    from django.db.models import ProtectedError
    from rest_framework.exceptions import ValidationError

    try:
        with transaction.atomic():
            instance.delete()
    except ProtectedError:
        message = "Marks have been entered for this {0}, so it cannot be deleted. Marks and their history are kept as a record.".format(what)
        if as_response:
            return Response({"error": message}, status=status.HTTP_409_CONFLICT)
        raise ValidationError({"non_field_errors": [message]})
    return None


def _marks_blocked(request, schedule):
    """Marks of a published examination change only through a recheck or grace marks; a locked schedule only by
    someone with manage_marks."""
    if schedule.examination.is_published:
        return Response({"error": "Results of this examination are published. Change a mark through a recheck or grace marks."},
                        status=status.HTTP_423_LOCKED)
    from .approval import refuse_if_under_review

    refuse_if_under_review(schedule)  # marks approval: no direct edits under review, not even with manage_marks
    if schedule.is_locked and not HasPermission("manage_marks").has_permission(request, None):
        return Response({"error": "This exam schedule is locked."}, status=status.HTTP_423_LOCKED)
    return None


def _user_names(user_ids):
    """{user id: display name} from the tenant's profiles; blank for anyone without a profile."""
    from profiles.models import Profile

    ids = {i for i in user_ids if i}
    return {
        str(p.user_id): f"{p.first_name} {p.last_name}".strip()
        for p in Profile.objects.filter(user_id__in=ids)
    }


def _tell_publishers(examination, exclude=None):
    """In-app notice to everyone who may publish results (except the requester), after the request commits."""
    from django.db import transaction
    from django.db.models import Q

    from roles.models import UserRole

    ids = set(UserRole.objects.filter(Q(role__slug="owner") | Q(role__permissions__codename="publish_results"))
              .values_list("user_id", flat=True)) - {exclude}
    if not ids:
        return

    def send():
        from notifications.services import notify_many

        try:
            notify_many(recipient_user_ids=list(ids), title=f"Results ready to publish: {examination.name}",
                        body="Marks are in and publication has been requested.", category="examinations",
                        link="/dashboard/examinations")
        except Exception:  # pragma: no cover - best effort
            pass

    transaction.on_commit(send)


class ExaminationSettingsView(APIView):
    """GET/PATCH /api/examinations/settings/ - the school's examination rules."""

    http_method_names = ["get", "patch", "head", "options"]

    def get_permissions(self):
        perm = HasPermission("view_examinations" if self.request.method in ("GET", "HEAD", "OPTIONS") else "manage_examinations")
        return [IsAuthenticated(), perm]

    def _payload(self, row):
        return {
            "require_separate_publisher": row.require_separate_publisher,
            "show_rank_to_families": row.show_rank_to_families,
            "report_card_style": row.report_card_style,
            "recheck_fee": str(row.recheck_fee),
            "require_marks_approval": row.require_marks_approval,
            "reapproval_after_adjustment": row.reapproval_after_adjustment,
            "min_paper_gap_enabled": row.min_paper_gap_enabled,
            "min_paper_gap_minutes": row.min_paper_gap_minutes,
            "script_handover_enabled": row.script_handover_enabled,
            "is_default": row._state.adding,
        }

    def get(self, request):
        from .models import ExaminationSettings

        return Response(self._payload(ExaminationSettings.load()))

    def patch(self, request):
        from rest_framework.exceptions import ValidationError

        from .models import ExaminationSettings

        data = dict(request.data)
        # Why marks approval is being switched (required to switch it off); not a setting itself.
        reason = str(data.pop("reason", "") or "").strip()[:500]
        unknown = set(data) - set(ExaminationSettings.EDITABLE_FIELDS)
        styles = {key for key, _ in ExaminationSettings.REPORT_CARD_STYLES}
        if "recheck_fee" in data:
            from decimal import Decimal, InvalidOperation

            try:
                fee = Decimal(str(data["recheck_fee"])).quantize(Decimal("0.01"))
            except (InvalidOperation, ValueError, TypeError):
                raise ValidationError({"recheck_fee": ["Enter the fee as a number."]})
            if isinstance(data["recheck_fee"], bool) or not fee.is_finite() or fee < 0 or fee > Decimal("100000"):
                raise ValidationError({"recheck_fee": ["The fee must be between 0 and 100000."]})
            data["recheck_fee"] = fee
        low, high = ExaminationSettings.MIN_PAPER_GAP_RANGE
        if "min_paper_gap_minutes" in data:
            minutes = data["min_paper_gap_minutes"]
            if isinstance(minutes, bool) or not isinstance(minutes, int) or not low <= minutes <= high:
                raise ValidationError({"min_paper_gap_minutes": [
                    f"The gap between papers must be a whole number of minutes from {low} to {high}."]})

        def valid(key, value):
            if key == "report_card_style":
                return isinstance(value, str) and value in styles
            if key in ("recheck_fee", "min_paper_gap_minutes"):
                return True
            return isinstance(value, bool)

        if not data or unknown or not all(valid(k, v) for k, v in data.items()):
            raise ValidationError({"non_field_errors": ["Send true or false for the settings you change, and a known report card style."]})
        with transaction.atomic():
            row, _ = ExaminationSettings.objects.select_for_update().get_or_create(singleton=True)
            approval_from = row.require_marks_approval
            approval_to = data.get("require_marks_approval", approval_from)
            turning_on = approval_to is True and not approval_from
            turning_off = approval_to is False and approval_from
            if turning_off:
                # Switching approval off lets results be published without it: the owner only, with a stated reason.
                if not is_owner(request):
                    return Response({"error": "Only the school owner can turn off marks approval.", "code": "owner_required"},
                                    status=status.HTTP_403_FORBIDDEN)
                if not reason:
                    return Response({"error": "Say why marks approval is being turned off.", "code": "reason_required"},
                                    status=status.HTTP_400_BAD_REQUEST)
            gap_before = (row.min_paper_gap_enabled, row.min_paper_gap_minutes)
            handover_before = row.script_handover_enabled
            if handover_before and data.get("script_handover_enabled") is False:
                # Under this row's lock, which every handover write holds (shared) for its whole transaction: no
                # batch can be sent between this count and the switch going off.
                from .handover import open_transfer_count

                in_transit = open_transfer_count()
                if in_transit:
                    raise ValidationError({"script_handover_enabled": [
                        f"{in_transit} answer-script batch(es) are on their way to the Exam Cell. Receive, refuse or "
                        "cancel them before switching script handover off."]})
                from .evaluation import open_issue_count

                issued = open_issue_count()
                if issued:
                    raise ValidationError({"script_handover_enabled": [
                        f"{issued} paper(s) have scripts issued to an evaluator who has not acknowledged them yet. "
                        "Have them acknowledged, or cancel the issue, before switching script handover off."]})
                from .evaluation import open_return_count

                returning = open_return_count()
                if returning:
                    raise ValidationError({"script_handover_enabled": [
                        f"{returning} return(s) of answer scripts from an evaluator are waiting for the Exam Cell. "
                        "Receive or cancel them before switching script handover off."]})
            changes = {}
            for field, value in data.items():
                changes[field] = [str(getattr(row, field)), str(value)]
                setattr(row, field, value)
            row.updated_by_user_id = request.user.id
            row.save()
            gap_after = (row.min_paper_gap_enabled, row.min_paper_gap_minutes)
            if gap_after != gap_before:
                # Required record, same transaction: if it cannot be written, the setting does not change (503).
                from .booking import audit_required

                audit_required(request, "exam_paper_gap_setting_changed", "ExaminationSettings", row.id, {
                    "enabled": [gap_before[0], gap_after[0]], "minutes": [gap_before[1], gap_after[1]],
                })
            if row.script_handover_enabled != handover_before:
                from .booking import audit_required

                audit_required(request, "exam_script_handover_setting_changed", "ExaminationSettings", row.id, {
                    "enabled": [handover_before, row.script_handover_enabled],
                })
            if turning_on:
                # Existing papers start as drafts built from their current marks; nothing is submitted for anyone.
                from .approval import initialize_examinations

                changes["papers_initialized"] = initialize_examinations(request)
            if turning_on or turning_off:
                # Required record, same transaction: if it cannot be written, the setting does not change.
                from core.audit import log_action_required

                log_action_required(request, "marks_approval_setting_changed", "ExaminationSettings", row.id, {
                    "from": approval_from, "to": approval_to, "reason": reason,
                })
        log_action(request, action="examination_settings_changed", model_name="ExaminationSettings", object_id=row.id,
                   changes=changes)
        payload = self._payload(row)
        if row.min_paper_gap_enabled and gap_after != gap_before:
            # Turned on or changed: existing papers already closer than the gap are reported, never changed or blocked.
            from .services import paper_gap_violations

            payload["paper_gap_warnings"] = paper_gap_violations(row.min_paper_gap_minutes)
        return Response(payload)


class ExamScheduleViewSet(viewsets.ModelViewSet):
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["examination", "section", "subject", "academic_year"]
    pagination_class = StandardResultsPagination

    def get_permissions(self):
        # A custom get_permissions() override shadows @action's own
        # permission_classes kwarg entirely (DRF only auto-applies it when
        # the viewset relies on the default get_permissions()), so every
        # action - including the two custom ones below - must be handled
        # explicitly here rather than assumed to come from the decorator.
        if self.action in ("list", "retrieve"):
            perm = HasPermission("view_examinations")
        elif self.action in ("marks", "marks_import", "component_marks"):
            perm = HasPermission("enter_marks")
        elif self.action in ("history",):
            perm = HasPermission("view_examinations")
        elif self.action == "lock":
            perm = HasPermission("manage_marks")
        elif self.action == "components":
            perm = HasPermission("view_examinations" if self.request.method == "GET" else "manage_examinations")
        else:
            perm = HasPermission("manage_examinations")
        return [IsAuthenticated(), perm]

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return ExamScheduleCreateUpdateSerializer
        return ExamScheduleSerializer

    def get_queryset(self):
        qs = ExamSchedule.objects.select_related("examination", "subject", "section", "room", "period")
        scoped = schedules_visible_to(self.request, qs)
        return qs if scoped is None else scoped

    def create(self, request, *args, **kwargs):
        from .booking import audit_required
        from .services import lock_and_recheck_schedule, refresh_schedule_sittings

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        section = serializer.validated_data["section"]
        subject = serializer.validated_data["subject"]
        instructor = get_instructor_for_user(request.user)
        if instructor is not None and not is_owner(request):
            from academics.models import SubjectAssignment

            if not SubjectAssignment.objects.filter(section=section, subject=subject, instructor=instructor).exists():
                return Response(
                    {"error": "You are not assigned to teach this subject for this section."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        # Lock the section and room, re-check the booking under the lock, save and audit: one transaction.
        with transaction.atomic():
            keys = lock_and_recheck_schedule(serializer)
            schedule = serializer.save()
            sittings = refresh_schedule_sittings(keys)
            audit_required(
                request, action="exam_schedule_created", model_name="ExamSchedule", object_id=schedule.id,
                changes={"examination": str(schedule.examination_id), "section": str(schedule.section_id),
                         "subject": str(schedule.subject_id), "sittings": sittings},
            )
        return Response(ExamScheduleSerializer(schedule).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        if not user_can_access_schedule(request, instance):
            return Response({"error": "You are not authorized to modify this schedule."}, status=status.HTTP_403_FORBIDDEN)
        from .approval import refuse_if_under_review

        refuse_if_under_review(instance)

        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        instructor = get_instructor_for_user(request.user)
        if instructor is not None and not is_owner(request):
            from academics.models import SubjectAssignment

            section = serializer.validated_data.get("section", instance.section)
            subject = serializer.validated_data.get("subject", instance.subject)
            if not SubjectAssignment.objects.filter(section=section, subject=subject, instructor=instructor).exists():
                return Response(
                    {"error": "You are not assigned to teach this subject for this section."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        from .booking import audit_required
        from .services import lock_and_recheck_schedule, refresh_schedule_sittings

        with transaction.atomic():
            keys = lock_and_recheck_schedule(serializer)
            schedule = serializer.save()
            sittings = refresh_schedule_sittings(keys)
            audit_required(
                request, action="exam_schedule_updated", model_name="ExamSchedule", object_id=schedule.id,
                changes={"examination": str(schedule.examination_id), "sittings": sittings},
            )
        return Response(ExamScheduleSerializer(schedule).data)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if not user_can_access_schedule(request, instance):
            return Response({"error": "You are not authorized to modify this schedule."}, status=status.HTTP_403_FORBIDDEN)
        published = Response(
            {"error": "Cannot delete a schedule for a published examination."}, status=status.HTTP_400_BAD_REQUEST
        )
        if instance.examination.is_published:
            return published

        schedule_id, examination_id = instance.id, instance.examination_id
        from .approval import release_empty_drafts
        from .booking import audit_required, lock_examinations
        from .models import ExamSeat, Examination
        from .services import lock_for_schedule_delete, refresh_schedule_sittings

        # One transaction: examination lock (re-checks publication), sitting lock before the paper row, the delete,
        # the sitting refresh and the required audit record. If any of them fails, nothing is deleted.
        with transaction.atomic():
            lock_examinations([examination_id], refuse_published=False)
            if Examination.objects.filter(pk=examination_id, is_published=True).exists():
                transaction.set_rollback(True)
                return published
            keys = lock_for_schedule_delete(instance)
            seats = ExamSeat.objects.filter(schedule_id=schedule_id).count()
            release_empty_drafts([instance], request=request)
            refused = _delete_or_refuse(instance, "paper", as_response=True)
            if refused:
                transaction.set_rollback(True)  # keep the draft if the paper itself stays
                return refused
            sittings = refresh_schedule_sittings(keys)
            audit_required(
                request, action="exam_schedule_deleted", model_name="ExamSchedule", object_id=schedule_id,
                changes={"examination": str(examination_id), "seats_removed": seats, "sittings": sittings},
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get", "post"])
    def marks(self, request, pk=None):
        schedule = get_object_or_404(ExamSchedule.objects.select_related("examination"), pk=pk)

        if not user_can_access_schedule(request, schedule, marks_entry=True):
            return Response({"error": "You are not authorized to enter marks for this schedule."}, status=status.HTTP_403_FORBIDDEN)

        if request.method == "GET":
            from .models import ExamMark
            from .serializers import ExamMarkSerializer

            rows = ExamMark.objects.filter(exam_schedule=schedule).select_related("student__profile")
            from .evaluation import for_schedule

            from attendance.services import get_section_roster

            return Response({
                "is_published": schedule.examination.is_published,
                "marks": ExamMarkSerializer(rows, many=True).data,
                # C3: the paper's students, so an evaluator who does not teach the section can enter its marks.
                "students": [
                    {"student": str(s.pk), "full_name": f"{s.profile.first_name} {s.profile.last_name}",
                     "enrollment_id": s.enrollment_id}
                    for s in get_section_roster(schedule.section_id).order_by("profile__first_name")
                ],
                # BD-C2-4: who evaluates this paper's scripts, for information; marks entry is not restricted by it.
                "evaluator": for_schedule(schedule.pk),
            })

        blocked = _marks_blocked(request, schedule)
        if blocked:
            return blocked

        serializer = ExamMarkBulkSerializer(data=request.data, exam_schedule=schedule)
        serializer.is_valid(raise_exception=True)

        entered_by = get_staff_member_for_user(request.user)
        summary = serializer.save(entered_by=entered_by, user_id=request.user.id, require_reason=schedule.is_locked)

        log_action(
            request, action="marks_submitted", model_name="ExamSchedule", object_id=schedule.id,
            changes={
                "examination": str(schedule.examination_id), "schedule": str(schedule.id),
                "total_records": summary["total"], "absent": summary["absent"],
                "created": summary["created"], "updated": summary["updated"],
            },
        )
        return Response(ExamScheduleSerializer(schedule).data)

    @action(detail=True, methods=["post"], url_path="marks-import")
    def marks_import(self, request, pk=None):
        """Marks from a CSV file (enrollment_id, marks, optional attendance and remarks). With dry_run=true it only
        checks the file and returns a preview; otherwise it saves all rows, or none if any row is wrong."""
        from .marks import parse_marks_csv, record_marks
        from .models import ExamMarkChange

        schedule = get_object_or_404(ExamSchedule.objects.select_related("examination"), pk=pk)
        if not user_can_access_schedule(request, schedule, marks_entry=True):
            return Response({"error": "You are not authorized to enter marks for this schedule."}, status=status.HTTP_403_FORBIDDEN)
        blocked = _marks_blocked(request, schedule)
        if blocked:
            return blocked
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"error": "Choose a CSV file."}, status=status.HTTP_400_BAD_REQUEST)
        records, rows, errors = parse_marks_csv(schedule, upload)
        if errors:
            return Response({"errors": errors, "rows": rows}, status=status.HTTP_400_BAD_REQUEST)
        dry_run = str(request.data.get("dry_run", "")).lower() in ("1", "true", "yes")
        if dry_run:
            return Response({"dry_run": True, "rows": rows, "total": len(rows)})
        summary = record_marks(
            schedule, records, entered_by=get_staff_member_for_user(request.user), user_id=request.user.id,
            kind=ExamMarkChange.Kind.IMPORT, reason=str(request.data.get("reason", ""))[:500],
            require_reason=schedule.is_locked,
        )
        log_action(
            request, action="marks_imported", model_name="ExamSchedule", object_id=schedule.id,
            changes={"examination": str(schedule.examination_id), **summary},
        )
        return Response({"dry_run": False, **summary})

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        """Every entry and change of this schedule's marks, newest first."""
        from .models import ExamMarkChange
        from .serializers import ExamMarkChangeSerializer

        schedule = get_object_or_404(ExamSchedule, pk=pk)
        if not user_can_access_schedule(request, schedule):
            return Response({"error": "You are not authorized to see this schedule's marks."}, status=status.HTTP_403_FORBIDDEN)
        changes = list(
            ExamMarkChange.objects.filter(mark__exam_schedule=schedule).select_related("mark__student__profile")[:500]
        )
        return Response(ExamMarkChangeSerializer(changes, many=True, context={"names": _user_names(c.changed_by_user_id for c in changes)}).data)

    @action(detail=True, methods=["post"])
    def lock(self, request, pk=None):
        schedule = self.get_object()
        if not user_can_access_schedule(request, schedule):
            return Response({"error": "You are not authorized to lock this schedule."}, status=status.HTTP_403_FORBIDDEN)
        from django.utils import timezone

        lock_value = request.data.get("is_locked", True)
        if not bool(lock_value):
            from .approval import enabled
            from .models import MarksSubmission

            if enabled() and MarksSubmission.objects.filter(
                schedule=schedule, state=MarksSubmission.State.CONTROLLER_APPROVED
            ).exists():
                return Response({"error": "These marks are approved. The controller reopens them to allow changes.",
                                 "code": "invalid_transition"}, status=status.HTTP_409_CONFLICT)
        schedule.is_locked = bool(lock_value)
        schedule.locked_at = timezone.now() if schedule.is_locked else None
        schedule.save(update_fields=["is_locked", "locked_at", "updated_at"])

        log_action(
            request, action="marks_locked" if schedule.is_locked else "marks_unlocked",
            model_name="ExamSchedule", object_id=schedule.id, changes={"examination": str(schedule.examination_id)},
        )
        return Response(ExamScheduleSerializer(schedule).data)

    @action(detail=True, methods=["get", "post"], url_path="components")
    def components(self, request, pk=None):
        schedule = self.get_object()
        if request.method == "GET":
            return Response(ExamScheduleComponentSerializer(schedule.components.all(), many=True).data)

        if schedule.examination.is_published:
            return Response({"error": "Cannot modify components of a published examination."}, status=status.HTTP_400_BAD_REQUEST)
        from .approval import refuse_if_under_review

        refuse_if_under_review(schedule)

        serializer = ExamScheduleComponentSerializer(data={**request.data, "exam_schedule": str(schedule.id)})
        serializer.is_valid(raise_exception=True)
        comp = serializer.save()
        log_action(
            request, action="exam_component_created", model_name="ExamScheduleComponent",
            object_id=comp.id, changes={"schedule": str(schedule.id), "name": comp.name},
        )
        return Response(ExamScheduleComponentSerializer(comp).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get", "post"], url_path="component-marks")
    def component_marks(self, request, pk=None):
        schedule = get_object_or_404(ExamSchedule.objects.select_related("examination"), pk=pk)
        if not user_can_access_schedule(request, schedule, marks_entry=True):
            return Response({"error": "You are not authorized to enter marks for this schedule."}, status=status.HTTP_403_FORBIDDEN)

        if request.method == "GET":
            from .models import ExamMark
            from .serializers import ExamMarkSerializer
            rows = ExamMark.objects.filter(exam_schedule=schedule).select_related("student__profile").prefetch_related("component_marks__component")
            return Response({
                "is_published": schedule.examination.is_published,
                "components": ExamScheduleComponentSerializer(schedule.components.all(), many=True).data,
                "marks": ExamMarkSerializer(rows, many=True).data,
            })

        blocked = _marks_blocked(request, schedule)
        if blocked:
            return blocked

        serializer = ExamMarkBulkSerializer(data=request.data, exam_schedule=schedule)
        serializer.is_valid(raise_exception=True)

        entered_by = get_staff_member_for_user(request.user)
        summary = serializer.save(entered_by=entered_by, user_id=request.user.id, require_reason=schedule.is_locked)

        log_action(
            request, action="component_marks_submitted", model_name="ExamSchedule", object_id=schedule.id,
            changes={
                "examination": str(schedule.examination_id), "schedule": str(schedule.id),
                "total_records": summary["total"], "absent": summary["absent"],
                "created": summary["created"], "updated": summary["updated"],
            },
        )
        return Response(ExamScheduleSerializer(schedule).data)


class GradeBoundaryViewSet(viewsets.ModelViewSet):
    queryset = GradeBoundary.objects.all()
    serializer_class = GradeBoundarySerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["academic_year"]

    def get_permissions(self):
        perm = HasPermission("view_examinations" if self.action in ("list", "retrieve") else "manage_grading")
        return [IsAuthenticated(), perm]

    def perform_create(self, serializer):
        boundary = serializer.save()
        log_action(
            self.request, action="grading_config_changed", model_name="GradeBoundary", object_id=boundary.id,
            changes={"grade_label": boundary.grade_label, "range": [str(boundary.min_percentage), str(boundary.max_percentage)]},
        )

    def perform_update(self, serializer):
        boundary = serializer.save()
        log_action(
            self.request, action="grading_config_changed", model_name="GradeBoundary", object_id=boundary.id,
            changes={"grade_label": boundary.grade_label, "range": [str(boundary.min_percentage), str(boundary.max_percentage)]},
        )

    def perform_destroy(self, instance):
        boundary_id, label = instance.id, instance.grade_label
        instance.delete()
        log_action(
            self.request, action="grading_config_changed", model_name="GradeBoundary", object_id=boundary_id,
            changes={"deleted": label},
        )


class ExamScheduleComponentViewSet(viewsets.ModelViewSet):
    queryset = ExamScheduleComponent.objects.select_related("exam_schedule__examination")
    serializer_class = ExamScheduleComponentSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["exam_schedule"]

    def get_permissions(self):
        perm = HasPermission(
            "view_examinations" if self.action in ("list", "retrieve") else "manage_examinations"
        )
        return [IsAuthenticated(), perm]

    def perform_create(self, serializer):
        schedule = serializer.validated_data["exam_schedule"]
        if schedule.examination.is_published:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({"non_field_errors": ["Cannot add components to a published examination."]})
        from .approval import refuse_if_under_review

        refuse_if_under_review(schedule)
        comp = serializer.save()
        log_action(
            self.request, action="exam_component_created", model_name="ExamScheduleComponent",
            object_id=comp.id, changes={"schedule": str(schedule.id), "name": comp.name, "max_marks": str(comp.max_marks)},
        )

    def perform_update(self, serializer):
        instance = self.get_object()
        if instance.exam_schedule.examination.is_published:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({"non_field_errors": ["Cannot modify components of a published examination."]})
        from .approval import refuse_if_under_review

        refuse_if_under_review(instance.exam_schedule)
        comp = serializer.save()
        log_action(
            self.request, action="exam_component_updated", model_name="ExamScheduleComponent",
            object_id=comp.id, changes={"name": comp.name, "max_marks": str(comp.max_marks)},
        )

    def perform_destroy(self, instance):
        if instance.exam_schedule.examination.is_published:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({"non_field_errors": ["Cannot delete components of a published examination."]})
        from .approval import refuse_if_under_review

        refuse_if_under_review(instance.exam_schedule)
        comp_id, name = instance.id, instance.name
        _delete_or_refuse(instance, "part of the paper")
        log_action(
            self.request, action="exam_component_deleted", model_name="ExamScheduleComponent",
            object_id=comp_id, changes={"name": name},
        )


class TermWeightageViewSet(viewsets.ModelViewSet):
    queryset = TermWeightage.objects.select_related("level", "examination")
    serializer_class = TermWeightageSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["academic_year", "level", "examination"]

    def get_permissions(self):
        perm = HasPermission(
            "view_examinations" if self.action in ("list", "retrieve") else "manage_examinations"
        )
        return [IsAuthenticated(), perm]

    def perform_create(self, serializer):
        tw = serializer.save()
        log_action(
            self.request, action="term_weightage_created", model_name="TermWeightage",
            object_id=tw.id, changes={
                "academic_year": tw.academic_year,
                "level": str(tw.level_id),
                "examination": str(tw.examination_id),
                "weightage_percentage": str(tw.weightage_percentage),
            },
        )

    def perform_update(self, serializer):
        tw = serializer.save()
        log_action(
            self.request, action="term_weightage_updated", model_name="TermWeightage",
            object_id=tw.id, changes={"weightage_percentage": str(tw.weightage_percentage)},
        )

    def perform_destroy(self, instance):
        tw_id = instance.id
        instance.delete()
        log_action(
            self.request, action="term_weightage_deleted", model_name="TermWeightage",
            object_id=tw_id, changes={},
        )


class CoScholasticActivityViewSet(viewsets.ModelViewSet):
    queryset = CoScholasticActivity.objects.all()
    serializer_class = CoScholasticActivitySerializer

    def get_permissions(self):
        perm = HasPermission(
            "view_examinations" if self.action in ("list", "retrieve") else "manage_examinations"
        )
        return [IsAuthenticated(), perm]

    def perform_create(self, serializer):
        act = serializer.save()
        log_action(
            self.request, action="co_scholastic_activity_created", model_name="CoScholasticActivity",
            object_id=act.id, changes={"name": act.name, "code": act.code},
        )

    def perform_update(self, serializer):
        act = serializer.save()
        log_action(
            self.request, action="co_scholastic_activity_updated", model_name="CoScholasticActivity",
            object_id=act.id, changes={"name": act.name},
        )

    def perform_destroy(self, instance):
        act_id, name = instance.id, instance.name
        instance.delete()
        log_action(
            self.request, action="co_scholastic_activity_deleted", model_name="CoScholasticActivity",
            object_id=act_id, changes={"name": name},
        )


class CoScholasticGradeViewSet(viewsets.ModelViewSet):
    queryset = CoScholasticGrade.objects.select_related("student__profile", "examination", "activity")
    serializer_class = CoScholasticGradeSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["examination", "student", "activity"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            perm = HasPermission("view_examinations")
        else:
            perm = HasPermission("enter_marks")
        return [IsAuthenticated(), perm]

    def perform_create(self, serializer):
        staff = get_staff_member_for_user(self.request.user)
        grade = serializer.save(recorded_by=staff)
        log_action(
            self.request, action="co_scholastic_grade_recorded", model_name="CoScholasticGrade",
            object_id=grade.id, changes={"grade": grade.grade},
        )

    def perform_update(self, serializer):
        staff = get_staff_member_for_user(self.request.user)
        grade = serializer.save(recorded_by=staff)
        log_action(
            self.request, action="co_scholastic_grade_updated", model_name="CoScholasticGrade",
            object_id=grade.id, changes={"grade": grade.grade},
        )

    @action(detail=False, methods=["post"], url_path="bulk")
    def bulk_entry(self, request):
        serializer = BulkCoScholasticGradeEntrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        exam_id = serializer.validated_data["examination"]
        records = serializer.validated_data["records"]
        examination = get_object_or_404(Examination, pk=exam_id)

        staff = get_staff_member_for_user(request.user)

        with transaction.atomic():
            saved_count = 0
            for item in records:
                student_id = item["student"]
                activity_id = item["activity"]
                grade_val = item["grade"].strip()
                remarks_val = item.get("remarks", "").strip()

                CoScholasticGrade.objects.update_or_create(
                    examination=examination,
                    student_id=student_id,
                    activity_id=activity_id,
                    defaults={
                        "grade": grade_val,
                        "remarks": remarks_val,
                        "recorded_by": staff,
                    },
                )
                saved_count += 1

        log_action(
            request, action="co_scholastic_grades_bulk_recorded", model_name="CoScholasticGrade",
            object_id=examination.id, changes={"count": saved_count, "examination": str(exam_id)},
        )
        return Response({"status": "success", "saved": saved_count})


class StudentResultsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, student_id):
        from students.models import Student

        student = get_object_or_404(Student.objects.select_related("profile"), id=student_id)

        own_student = get_student_for_user(request.user)
        if own_student is None or own_student.id != student.id:
            if not HasPermission("view_results").has_permission(request, None):
                return Response({"error": "You do not have permission to view results."}, status=status.HTTP_403_FORBIDDEN)
            if not user_can_access_student_result(request, student):
                return Response({"error": "You are not authorized to view this student's results."}, status=status.HTTP_403_FORBIDDEN)

        results = ExamResult.objects.filter(student=student).select_related("examination")
        academic_year = request.query_params.get("academic_year")
        if academic_year:
            results = results.filter(academic_year=academic_year)

        return Response(ExamResultSerializer(results, many=True).data)


class StudentReportCardView(APIView):
    """
    Renders every published ExamResult for the student within one academic year,
    along with school branding, attendance summary, GPA, promotion status and remarks.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, student_id):
        from students.models import Student
        from .services import build_student_report_card, user_can_access_student_report

        student = get_object_or_404(Student.objects.select_related("profile"), id=student_id)

        if not user_can_access_student_report(request, student):
            return Response(
                {"error": "You are not authorized to view this student's results."},
                status=status.HTTP_403_FORBIDDEN,
            )

        academic_year = request.query_params.get("academic_year")
        report_card = build_student_report_card(student, academic_year=academic_year)
        # The student seeing their own card gets their rank when the school shows ranks to families.
        own = get_student_for_user(request.user)
        if own is not None and own.id == student.id:
            from .self_service import family_ranks

            report_card["ranks"] = family_ranks(student, academic_year)
        return Response(report_card)


class StudentTranscriptView(APIView):
    """
    Renders multi-year academic transcript for the student across all eligible
    academic years in chronological order.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, student_id):
        from students.models import Student
        from .services import build_student_transcript, user_can_access_student_report

        student = get_object_or_404(Student.objects.select_related("profile"), id=student_id)

        if not user_can_access_student_report(request, student):
            return Response(
                {"error": "You are not authorized to view this student's transcript."},
                status=status.HTTP_403_FORBIDDEN,
            )

        transcript_data = build_student_transcript(student)
        return Response(transcript_data)



class BelowPassingReportView(APIView):
    permission_classes = [IsAuthenticated, HasPermission("view_exam_reports")]

    def get(self, request):
        examination_id = request.query_params.get("examination")
        if not examination_id:
            return Response({"error": "examination query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

        examination = object_or_404(Examination, examination_id, "examination")
        results = ExamResult.objects.filter(examination=examination, is_pass=False).select_related(
            "student__profile"
        )

        return Response(
            {
                "examination": str(examination.id),
                "students": [
                    {
                        "student": str(r.student_id),
                        "full_name": f"{r.student.profile.first_name} {r.student.profile.last_name}",
                        "enrollment_id": r.student.enrollment_id,
                        "percentage": float(r.percentage),
                    }
                    for r in results
                ],
            }
        )


class ExamMarkGraceView(APIView):
    """POST /api/examinations/marks/<id>/grace/ {grace_marks, reason} - sets grace marks on one mark."""

    permission_classes = [IsAuthenticated, HasPermission("manage_marks")]

    def post(self, request, mark_id):
        from decimal import Decimal, InvalidOperation

        from .marks import apply_grace
        from .models import ExamMark
        from .serializers import ExamMarkSerializer

        mark = get_object_or_404(ExamMark.objects.select_related("exam_schedule"), pk=mark_id)
        if not user_can_access_schedule(request, mark.exam_schedule):
            return Response({"error": "You are not authorized to change this mark."}, status=status.HTTP_403_FORBIDDEN)
        try:
            grace = Decimal(str(request.data.get("grace_marks", ""))).quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            return Response({"grace_marks": ["Enter grace marks as a number."]}, status=status.HTTP_400_BAD_REQUEST)
        before = mark.grace_marks
        mark = apply_grace(mark, grace, request.data.get("reason", ""), request.user.id, request=request)
        log_action(
            request, action="grace_marks_set", model_name="ExamMark", object_id=mark.id,
            changes={"from": str(before), "to": str(mark.grace_marks)},
        )
        return Response(ExamMarkSerializer(mark).data)


class RecheckViewSet(viewsets.GenericViewSet):
    """Recheck requests. A student asks about their own mark; staff with view_results or manage_marks ask for any
    mark they can see. Only manage_marks decides. Lists show everything to manage_marks, and otherwise only the
    requests the person made."""

    permission_classes = [IsAuthenticated]
    pagination_class = StandardResultsPagination

    def get_queryset(self):
        from .models import RecheckRequest

        qs = RecheckRequest.objects.select_related(
            "mark__student__profile", "mark__exam_schedule__subject", "mark__exam_schedule__examination"
        )
        if not HasPermission("manage_marks").has_permission(self.request, None):
            qs = qs.filter(requested_by_user_id=self.request.user.id)
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs

    def list(self, request):
        from .serializers import RecheckRequestSerializer

        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(RecheckRequestSerializer(page, many=True).data)

    def create(self, request):
        from .marks import request_recheck
        from .models import ExamMark
        from .serializers import RecheckRequestSerializer

        own = get_student_for_user(request.user)
        marks = ExamMark.objects.select_related("student", "exam_schedule")
        try:
            if request.data.get("mark"):
                mark = marks.get(pk=request.data["mark"])
            else:
                # From a result page: examination + subject, and the student (staff) or oneself (a student).
                mark = marks.get(
                    exam_schedule__examination_id=request.data.get("examination"),
                    exam_schedule__subject_id=request.data.get("subject"),
                    student_id=own.id if own is not None else request.data.get("student"),
                )
        except (ExamMark.DoesNotExist, ExamMark.MultipleObjectsReturned, ValueError, DjangoValidationError):
            return Response({"error": "That mark was not found."}, status=status.HTTP_404_NOT_FOUND)
        if own is not None:
            if own.id != mark.student_id:
                return Response({"error": "You can ask for a recheck of your own marks only."}, status=status.HTTP_403_FORBIDDEN)
        elif not (HasPermission("view_results").has_permission(request, None) or HasPermission("manage_marks").has_permission(request, None)):
            return Response({"error": "You do not have permission to ask for a recheck."}, status=status.HTTP_403_FORBIDDEN)
        elif not user_can_access_student_result(request, mark.student):
            return Response({"error": "You are not authorized to see this student's marks."}, status=status.HTTP_403_FORBIDDEN)
        recheck = request_recheck(mark, request.data.get("reason", ""), request.user.id)
        log_action(request, action="recheck_requested", model_name="RecheckRequest", object_id=recheck.id,
                   changes={"mark": str(mark.id)})
        _tell_markers(recheck)
        return Response(RecheckRequestSerializer(recheck).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="collect-fee")
    def collect_fee(self, request, pk=None):
        from .marks import collect_recheck_fee
        from .models import RecheckRequest
        from .serializers import RecheckRequestSerializer

        if not HasPermission("manage_marks").has_permission(request, None):
            return Response({"error": "You do not have permission to collect the recheck fee."}, status=status.HTTP_403_FORBIDDEN)
        recheck = get_object_or_404(RecheckRequest.objects.select_related("mark__exam_schedule"), pk=pk)
        if not user_can_access_schedule(request, recheck.mark.exam_schedule):
            return Response({"error": "You are not authorized to change this mark."}, status=status.HTTP_403_FORBIDDEN)
        recheck = collect_recheck_fee(recheck, user_id=request.user.id, reference=request.data.get("reference", ""))
        log_action(request, action="recheck_fee_collected", model_name="RecheckRequest", object_id=recheck.id,
                   changes={"amount": str(recheck.fee_amount)})
        return Response(RecheckRequestSerializer(recheck).data)

    @action(detail=True, methods=["post"], url_path="refund-fee")
    def refund_fee(self, request, pk=None):
        from .marks import refund_recheck_fee
        from .models import RecheckRequest
        from .serializers import RecheckRequestSerializer

        if not HasPermission("manage_marks").has_permission(request, None):
            return Response({"error": "You do not have permission to refund the recheck fee."}, status=status.HTTP_403_FORBIDDEN)
        recheck = get_object_or_404(RecheckRequest.objects.select_related("mark__exam_schedule"), pk=pk)
        if not user_can_access_schedule(request, recheck.mark.exam_schedule):
            return Response({"error": "You are not authorized to change this mark."}, status=status.HTTP_403_FORBIDDEN)
        recheck = refund_recheck_fee(recheck, reference=request.data.get("reference", ""))
        log_action(request, action="recheck_fee_refunded", model_name="RecheckRequest", object_id=recheck.id,
                   changes={"amount": str(recheck.fee_amount)})
        return Response(RecheckRequestSerializer(recheck).data)

    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        from decimal import Decimal, InvalidOperation

        from .marks import decide_recheck
        from .models import RecheckRequest
        from .serializers import RecheckRequestSerializer

        if not HasPermission("manage_marks").has_permission(request, None):
            return Response({"error": "You do not have permission to decide rechecks."}, status=status.HTTP_403_FORBIDDEN)
        recheck = get_object_or_404(RecheckRequest.objects.select_related("mark__exam_schedule"), pk=pk)
        if not user_can_access_schedule(request, recheck.mark.exam_schedule):
            return Response({"error": "You are not authorized to change this mark."}, status=status.HTTP_403_FORBIDDEN)
        decision = request.data.get("decision")
        if decision not in ("accept", "reject"):
            return Response({"decision": ["Choose accept or reject."]}, status=status.HTTP_400_BAD_REQUEST)
        revised = request.data.get("revised_marks")
        if decision == "accept" and revised not in (None, ""):
            try:
                revised = Decimal(str(revised)).quantize(Decimal("0.01"))
            except (InvalidOperation, ValueError):
                return Response({"revised_marks": ["Enter the marks as a number."]}, status=status.HTTP_400_BAD_REQUEST)
        else:
            revised = None
        recheck = decide_recheck(recheck, accept=decision == "accept", revised_marks=revised,
                                 comment=request.data.get("decision_comment", ""), user_id=request.user.id,
                                 request=request)
        log_action(request, action=f"recheck_{recheck.status}", model_name="RecheckRequest", object_id=recheck.id,
                   changes={"original": str(recheck.original_marks), "revised": str(recheck.revised_marks)})
        _tell_requester(recheck)
        return Response(RecheckRequestSerializer(RecheckRequest.objects.get(pk=recheck.pk)).data)


def _notify_after_commit(user_ids, title, body, link):
    from django.db import transaction

    ids = [i for i in set(user_ids) if i]
    if not ids:
        return

    def send():
        from notifications.services import notify_many

        try:
            notify_many(recipient_user_ids=ids, title=title[:200], body=body[:500], category="examinations", link=link)
        except Exception:  # pragma: no cover - best effort
            pass

    transaction.on_commit(send)


def _tell_markers(recheck):
    from django.db.models import Q

    from roles.models import UserRole

    ids = set(UserRole.objects.filter(Q(role__slug="owner") | Q(role__permissions__codename="manage_marks"))
              .values_list("user_id", flat=True)) - {recheck.requested_by_user_id}
    schedule = recheck.mark.exam_schedule
    _notify_after_commit(ids, f"Recheck asked: {schedule.subject.name}",
                         f"{recheck.mark.student.enrollment_id}: {recheck.reason}", "/dashboard/examinations/rechecks")


def _tell_requester(recheck):
    word = "accepted" if recheck.status == "accepted" else "rejected"
    _notify_after_commit([recheck.requested_by_user_id], f"Your recheck was {word}",
                         recheck.decision_comment or f"Marks: {recheck.revised_marks}", "/dashboard/examinations/rechecks")
