from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from core.query_params import model_param, object_or_404, object_param
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.tenant_access import HasAnyPermission
from roles.permissions import HasPermission
from staff.models import StaffMember

from . import allocation
from .models import Examination, ExamInvigilation, ExamSitting


def _bool(value, default):
    if value is None:
        return default
    return str(value).lower() in ("1", "true", "yes", "on")


def _int(value, default):
    try:
        return int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        raise ValidationError("A number was expected.")


def _fail(exc):
    return ValidationError(str(exc))


class ExamSittingViewSet(viewsets.ViewSet):
    """Rooms and invigilators per sitting. Reading needs view_examinations; changing needs manage_exam_allocation."""

    def get_permissions(self):
        write = self.action in ("sync", "allocate_rooms", "allocate_invigilators", "move_seat", "clear_seating")
        return [IsAuthenticated(), HasPermission("manage_exam_allocation" if write else "view_examinations")]

    def _sitting(self, pk):
        return get_object_or_404(ExamSitting.objects.select_related("examination"), pk=pk)

    def list(self, request):
        examination = object_param(request, "examination", Examination)
        return Response([allocation.sitting_summary(s) for s in ExamSitting.objects.filter(examination=examination)])

    @action(detail=False, methods=["post"], url_path="sync")
    def sync(self, request):
        examination = object_or_404(Examination, request.data.get("examination"), "examination")
        try:
            sittings = allocation.sync_sittings(examination, request=request)
        except allocation.AllocationError as exc:
            raise _fail(exc)
        return Response([allocation.sitting_summary(s) for s in sittings])

    def retrieve(self, request, pk=None):
        return Response(allocation.build_sitting_plan(self._sitting(pk)))

    @action(detail=True, methods=["post"], url_path="allocate-rooms")
    def allocate_rooms(self, request, pk=None):
        sitting = self._sitting(pk)
        try:
            result = allocation.allocate_rooms(
                sitting,
                mix=_bool(request.data.get("mix"), True),
                room_ids=request.data.get("rooms") or None,
                request=request,
            )
        except allocation.AllocationError as exc:
            raise _fail(exc)
        return Response({**result, "plan": allocation.build_sitting_plan(sitting)})

    @action(detail=True, methods=["post"], url_path="move-seat")
    def move_seat(self, request, pk=None):
        sitting = self._sitting(pk)
        try:
            allocation.move_seat(
                sitting, request.data.get("student"), request.data.get("room"), _int(request.data.get("seat"), 0), request
            )
        except allocation.AllocationError as exc:
            raise _fail(exc)
        return Response(allocation.build_sitting_plan(sitting))

    @action(detail=True, methods=["post"], url_path="clear-seating")
    def clear_seating(self, request, pk=None):
        """Remove the sitting's seats and duties (refused once the hall has recorded attendance or a room report)."""
        sitting = self._sitting(pk)
        try:
            return Response(allocation.clear_seating(sitting, request=request))
        except allocation.AllocationError as exc:
            raise _fail(exc)

    @action(detail=True, methods=["post"], url_path="allocate-invigilators")
    def allocate_invigilators(self, request, pk=None):
        sitting = self._sitting(pk)
        try:
            staff_ids = allocation.allocate_invigilators(
                sitting,
                per_room=_int(request.data.get("per_room"), 2),
                avoid_own_class=_bool(request.data.get("avoid_own_class"), True),
                staff_ids=request.data.get("staff") or None,
                include_non_teaching=_bool(request.data.get("include_non_teaching"), False),
                request=request,
            )
        except allocation.AllocationError as exc:
            raise _fail(exc)
        if _bool(request.data.get("notify"), True):
            allocation.notify_invigilators(sitting, staff_ids)
        return Response(allocation.build_sitting_plan(sitting))


class ExamInvigilationViewSet(viewsets.ViewSet):
    def get_permissions(self):
        return [IsAuthenticated(), HasPermission("manage_exam_allocation")]

    @action(detail=True, methods=["post"], url_path="replace")
    def replace(self, request, pk=None):
        duty = get_object_or_404(ExamInvigilation.objects.select_related("sitting__examination"), pk=pk)
        staff = object_or_404(StaffMember.objects.select_related("profile"), request.data.get("staff"), "staff")
        try:
            allocation.replace_invigilator(duty, staff, request)
        except allocation.AllocationError as exc:
            raise _fail(exc)
        if _bool(request.data.get("notify"), True):
            allocation.notify_invigilators(duty.sitting, [staff.id])
        return Response(allocation.build_sitting_plan(duty.sitting))


class DutyRosterView(APIView):
    """Every invigilation duty of an examination, for printing the roster."""

    def get_permissions(self):
        return [IsAuthenticated(), HasPermission("view_examinations")]

    def get(self, request):
        examination = object_param(request, "examination", Examination)
        return Response(allocation.duty_rows(ExamInvigilation.objects.filter(sitting__examination=examination)))


class MyDutiesView(APIView):
    """The logged-in staff member's own invigilation duties. No extra permission: it only shows their own."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        staff = StaffMember.objects.filter(profile__user_id=request.user.id).first()
        if staff is None:
            return Response([])
        return Response(allocation.duty_rows(ExamInvigilation.objects.filter(staff=staff)))


class AdmitCardsView(APIView):
    """Admit cards for one section of an examination: each student's papers with room and seat."""

    def get_permissions(self):
        return [IsAuthenticated(), HasPermission("view_examinations")]

    def get(self, request):
        from academics.models import Section

        examination = object_param(request, "examination", Examination)
        section = object_param(request, "section", Section.objects.select_related("level"))
        return Response(allocation.build_admit_cards(examination, section))


class MarksProgressView(APIView):
    """How far marks entry has got for an examination, paper by paper."""

    def get_permissions(self):
        return [IsAuthenticated(), HasPermission("view_examinations")]

    def get(self, request):
        from .progress import schedule_progress

        examination = object_param(request, "examination", Examination)
        return Response(schedule_progress(examination))


class RankListView(APIView):
    """A merit list for one section, or for a whole class, from the published results."""

    def get_permissions(self):
        return [IsAuthenticated(), HasPermission("view_results")]

    def get(self, request):
        from academics.models import AcademicLevel, Section

        from .ranking import rank_list

        examination = object_param(request, "examination", Examination)
        section = (
            object_param(request, "section", Section.objects.select_related("level"), required=False)
        )
        level = object_param(request, "level", AcademicLevel, required=False)
        try:
            return Response(
                rank_list(
                    examination, section=section, level=level,
                    include_failed=_bool(request.query_params.get("include_failed"), False),
                    top=_int(request.query_params.get("top"), 3),
                )
            )
        except allocation.AllocationError as exc:
            raise _fail(exc)


class MyExamsView(APIView):
    """The logged-in student's announced examinations. Only their own, so no permission beyond being a student here."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .self_service import visible_examinations
        from .services import get_student_for_user

        student = get_student_for_user(request.user)
        return Response(visible_examinations(student) if student else [])


class MyAdmitCardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .self_service import admit_card_for
        from .services import get_student_for_user

        student = get_student_for_user(request.user)
        if student is None:
            raise Http404()
        examination = object_param(request, "examination", Examination)
        data = admit_card_for(examination, student)
        if data is None:
            raise Http404()  # not announced yet, or no papers: the same answer, so nothing is revealed
        return Response(data)


def _scope(request):
    """The section or class level a request asks about (exactly one is expected by the callers)."""
    from academics.models import AcademicLevel, Section

    params = request.query_params
    section = object_or_404(Section.objects.select_related("level"), params.get("section"), "section", required=False)
    level = object_or_404(AcademicLevel, params.get("level"), "level", required=False)
    return section, level


class _ReportView(APIView):
    """Examination reports for staff with view_exam_reports."""

    def get_permissions(self):
        return [IsAuthenticated(), HasPermission("view_exam_reports")]

    def _run(self, request, build):
        try:
            return Response(build())
        except allocation.AllocationError as exc:
            raise _fail(exc)


class AnalyticsView(_ReportView):
    def get(self, request):
        from .analytics import exam_analytics

        examination = object_param(request, "examination", Examination)
        section, level = _scope(request)
        return self._run(request, lambda: exam_analytics(examination, section=section, level=level))


class AnalyticsCompareView(_ReportView):
    def get(self, request):
        from .analytics import compare_examinations

        examination = object_param(request, "examination", Examination)
        other = object_param(request, "other", Examination)
        section, level = _scope(request)
        return self._run(request, lambda: compare_examinations(examination, other, section=section, level=level))


class WeakStudentsView(_ReportView):
    def get(self, request):
        from .analytics import weak_students

        examination = object_param(request, "examination", Examination)
        section, level = _scope(request)
        margin = _int(request.query_params.get("margin"), 5)
        return self._run(request, lambda: weak_students(examination, section=section, level=level, margin=margin))


class _ModerationView(APIView):
    def get_permissions(self):
        return [IsAuthenticated(), HasPermission("moderate_exam_marks")]

    def _schedule(self, schedule_id):
        from .models import ExamSchedule

        return get_object_or_404(ExamSchedule.objects.select_related("examination", "subject", "section__level"), pk=schedule_id)

    @staticmethod
    def _options(data):
        return {"method": data.get("method"), "value": data.get("value"), "step": data.get("step", "1"), "below": data.get("below")}


class ModerationPreviewView(_ModerationView):
    """What a moderation would do to this paper's marks. Changes nothing."""

    def post(self, request, schedule_id):
        from .moderation import ModerationError, preview_moderation

        try:
            return Response(preview_moderation(self._schedule(schedule_id), **self._options(request.data)))
        except ModerationError as exc:
            raise _fail(exc)


class ModerationApplyView(_ModerationView):
    """Apply a moderation. Needs a reason; the preview's count guards against marks moving in between."""

    def post(self, request, schedule_id):
        from .moderation import ModerationError, apply_moderation

        data = request.data
        try:
            result = apply_moderation(
                self._schedule(schedule_id), reason=data.get("reason"), user_id=request.user.id, request=request,
                expected_changed=data.get("expected_changed"), **self._options(data),
            )
        except ModerationError as exc:
            raise _fail(exc)
        return Response(result)


class MalpracticeViewSet(viewsets.ViewSet):
    """Malpractice cases. Reporters see and add to the cases they reported; deciders see all and decide."""

    def get_permissions(self):
        if self.action == "decide":
            return [IsAuthenticated(), HasPermission("decide_exam_malpractice")]
        return [IsAuthenticated(), HasAnyPermission("report_exam_malpractice", "decide_exam_malpractice")]

    def _is_decider(self, request):
        return HasPermission("decide_exam_malpractice")().has_permission(request, self)

    def _queryset(self, request):
        from .models import MalpracticeCase

        qs = MalpracticeCase.objects.select_related(
            "examination", "schedule__subject", "schedule__section__level", "student__profile"
        )
        return qs if self._is_decider(request) else qs.filter(reported_by_user_id=request.user.id)

    def list(self, request):
        from .malpractice import case_data

        qs = self._queryset(request)
        examination_id = model_param(request, "examination", Examination)
        if examination_id is not None:
            qs = qs.filter(examination=examination_id)
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response([case_data(c) for c in qs])

    def retrieve(self, request, pk=None):
        from .malpractice import case_data

        return Response(case_data(get_object_or_404(self._queryset(request), pk=pk)))

    def create(self, request):
        from students.models import Student

        from .malpractice import MalpracticeError, case_data, report_case
        from .models import ExamSchedule

        data = request.data
        schedule = object_or_404(ExamSchedule.objects.select_related("examination", "subject", "section__level"), data.get("schedule"), "schedule")
        student = object_or_404(Student.objects.select_related("profile"), data.get("student"), "student")
        try:
            case = report_case(
                schedule, student, description=data.get("description"), evidence_notes=data.get("evidence_notes", ""),
                user=request.user, request=request,
            )
        except MalpracticeError as exc:
            raise _fail(exc)
        return Response(case_data(self._queryset(request).get(pk=case.pk)), status=201)

    def partial_update(self, request, pk=None):
        from .malpractice import MalpracticeError, case_data, update_case

        case = get_object_or_404(self._queryset(request), pk=pk)
        try:
            update_case(
                case, description=request.data.get("description"), evidence_notes=request.data.get("evidence_notes"),
                user=request.user, is_decider=self._is_decider(request), request=request,
            )
        except MalpracticeError as exc:
            raise _fail(exc)
        return Response(case_data(self._queryset(request).get(pk=case.pk)))

    @action(detail=True, methods=["post"], url_path="decide")
    def decide(self, request, pk=None):
        from .malpractice import MalpracticeError, case_data, decide_case

        case = get_object_or_404(self._queryset(request), pk=pk)
        try:
            decide_case(case, decision=request.data.get("decision"), notes=request.data.get("notes"), user=request.user, request=request)
        except MalpracticeError as exc:
            raise _fail(exc)
        return Response(case_data(self._queryset(request).get(pk=case.pk)))


class HallAttendanceView(APIView):
    """Who sat the paper, room by room. For the invigilators on duty in the room, and for exam allocation managers."""

    permission_classes = [IsAuthenticated]

    def _context(self, request, data):
        from timetable.models import Room

        sitting = object_or_404(ExamSitting.objects.select_related("examination"), data.get("sitting"), "sitting")
        room = object_or_404(Room, data.get("room"), "room")
        from .hall import may_mark

        manager = HasPermission("manage_exam_allocation")().has_permission(request, self)
        if not may_mark(request.user, sitting, room, is_manager=manager):
            raise PermissionDenied("You are not on duty in this room.")
        return sitting, room

    def get(self, request):
        from .hall import room_attendance

        sitting, room = self._context(request, request.query_params)
        return Response(room_attendance(sitting, room))

    def post(self, request):
        from .hall import HallError, mark_attendance, room_attendance

        sitting, room = self._context(request, request.data)
        try:
            result = mark_attendance(sitting, room, request.data.get("records") or [], user=request.user, request=request)
        except HallError as exc:
            raise _fail(exc)
        return Response({**result, "attendance": room_attendance(sitting, room)})


class SupplementaryView(APIView):
    """GET ?original=<id> finds the supplementary examination started for it (or says none); GET ?examination=<id>
    lists a supplementary examination's candidates; POST starts one for a published original."""

    def get_permissions(self):
        perm = HasPermission("manage_examinations" if self.request.method == "POST" else "view_examinations")
        return [IsAuthenticated(), perm]

    def get(self, request):
        from .supplementary import candidates_data

        params = request.query_params
        if params.get("original"):
            original = object_or_404(Examination, params["original"], "original")
            found = Examination.objects.filter(supplementary_of=original).first()
            return Response({"supplementary": candidates_data(found) if found else None})
        examination = object_or_404(Examination, params.get("examination"), "examination", supplementary_of__isnull=False)
        return Response(candidates_data(examination))

    def post(self, request):
        from datetime import date

        from .models import ExamType
        from .supplementary import SupplementaryError, candidates_data, start_supplementary

        data = request.data
        original = object_or_404(Examination, data.get("original"), "original")
        exam_type = object_or_404(ExamType, data.get("exam_type"), "exam_type")
        try:
            start, end = (date.fromisoformat(data.get(k) or "") for k in ("start_date", "end_date"))
        except ValueError:
            raise ValidationError("Choose a start date and an end date.")
        try:
            supplementary = start_supplementary(
                original, name=data.get("name"), exam_type=exam_type, start_date=start, end_date=end,
                user=request.user, request=request,
            )
        except SupplementaryError as exc:
            raise _fail(exc)
        return Response(candidates_data(supplementary), status=201)


class RoomReportView(HallAttendanceView):
    """The invigilator's report for a room: scripts collected and incidents. Same people as the attendance list."""

    def get(self, request):
        from .hall import room_report

        sitting, room = self._context(request, request.query_params)
        return Response(room_report(sitting, room))

    def post(self, request):
        from .hall import HallError, submit_room_report

        sitting, room = self._context(request, request.data)
        try:
            data = submit_room_report(
                sitting, room, scripts_collected=request.data.get("scripts_collected"),
                incidents=request.data.get("incidents", ""), user=request.user, request=request,
            )
        except HallError as exc:
            raise _fail(exc)
        return Response(data)


class RoomReportsOverviewView(APIView):
    """Which rooms have reported for an examination, and where the script count does not match."""

    def get_permissions(self):
        return [IsAuthenticated(), HasPermission("manage_exam_allocation")]

    def get(self, request):
        from .hall import room_reports_overview

        examination = object_param(request, "examination", Examination)
        return Response(room_reports_overview(examination))
