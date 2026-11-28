import uuid

from academics.models import AcademicLevel
from django.db.models import Q
from django.shortcuts import get_object_or_404
from core.query_params import model_param
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.db import models, transaction
from core.pagination import StandardResultsPagination
from roles.permissions import HasPermission
from .serializers import (
    PromotionBatchInputSerializer,
    PromotionRecordSerializer,
    StudentEnrollmentSerializer,
)
from .models import PromotionRecord, Student, StudentLevel
from .services import (
    execute_lifecycle_actions,
    get_exam_warnings_bulk,
    get_fee_warnings_bulk,
    get_next_level,
    get_promotion_candidates,
    get_staff_member_for_user,
    preview_lifecycle_actions,
    reverse_promotion,
)
from accounts.utils.crypto import decrypt_secret
from core.audit import log_action


def mask_identifier(val, visible_trailing=4, prefix="•••• •••• "):
    """Safely masks statutory or sensitive identifiers unless explicit permission is granted."""
    if val is None:
        return ""
    clean = str(val).strip()
    if not clean:
        return ""
    if len(clean) <= visible_trailing:
        return clean
    return f"{prefix}{clean[-visible_trailing:]}"


class StudentEnrollmentView(APIView):
    """
    Unified endpoint for enrolling a new student.
    Handles profile creation, student record, and academic placement.
    """

    permission_classes = [IsAuthenticated, HasPermission("add_student")]

    def post(self, request):
        serializer = StudentEnrollmentSerializer(data=request.data)
        if serializer.is_valid():
            student = serializer.save()
            return Response(
                {
                    "message": "Student enrolled successfully",
                    "enrollment_id": student.enrollment_id,
                    "student_id": student.id,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class StudentListView(APIView):
    """
    Paginated (StandardResultsPagination - page_size=20, max 100 via
    ?page_size=) directory of students. Ordered by name so pagination is
    deterministic across pages (previously unordered, which for a UUID
    primary key has no guaranteed stable order - a latent bug that only
    didn't matter while every row was returned in one response).

    Current enrollment (level/section) is resolved via one bulk query over
    the current PAGE's students, not one query per student - the previous
    version called `s.enrollments.filter(...)` inside the loop, an N+1
    that paginating down to 20 rows/page mostly masks but doesn't excuse.
    """

    permission_classes = [IsAuthenticated, HasPermission("view_student")]
    pagination_class = StandardResultsPagination

    def get(self, request):
        unenrolled_only = request.query_params.get("unenrolled") == "true"

        students = Student.objects.select_related("profile").order_by(
            "profile__first_name", "profile__last_name", "enrollment_id"
        )
        if unenrolled_only:
            students = students.filter(profile__user_id__isnull=True)

        can_view_sensitive = HasPermission("change_student").has_permission(request, self)

        # Optional bounded server-side narrowing (used by pickers): every
        # whitespace-separated term must match a name, enrollment id, or (for authorized staff) PEN/APAAR ID.
        for term in (request.query_params.get("search") or "").split()[:5]:
            clean_term = term.strip()
            term_q = (
                Q(profile__first_name__icontains=clean_term)
                | Q(profile__middle_name__icontains=clean_term)
                | Q(profile__last_name__icontains=clean_term)
                | Q(enrollment_id__icontains=clean_term)
            )
            if can_view_sensitive:
                pen_norm = clean_term.upper()
                pen_q = Q(pen=pen_norm) if pen_norm == clean_term else (Q(pen=pen_norm) | Q(pen=clean_term))
                term_q |= pen_q | Q(apaar_id=clean_term)
            students = students.filter(term_q)
        status_param = request.query_params.get("status")
        if status_param:
            allowed = {choice for choice, _ in Student._meta.get_field("status").choices}
            wanted = [value for value in status_param.split(",") if value in allowed]
            students = students.filter(status__in=wanted) if wanted else students.none()

        # Server-side Academic Level (Grade) and Section filtering before pagination. Both are IDs (level and
        # section names repeat across programs), and both conditions are applied in ONE filter() call so they
        # must hold for the same current enrollment row, never a level from one enrollment and a section from another.
        level_param = request.query_params.get("level")
        section_param = request.query_params.get("section")
        if level_param or section_param:
            enrollment_match = {"enrollments__is_current": True}
            try:
                if level_param:
                    enrollment_match["enrollments__level_id"] = uuid.UUID(level_param)
                if section_param:
                    enrollment_match["enrollments__section_id"] = uuid.UUID(section_param)
            except (ValueError, TypeError, AttributeError):
                students = students.none()  # not an ID: matches nothing rather than guessing by name
            else:
                students = students.filter(**enrollment_match)
            students = students.distinct()

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(students, request, view=self)
        page_students = page if page is not None else students

        current_by_student_id = {
            sl.student_id: sl
            for sl in StudentLevel.objects.filter(
                student_id__in=[s.id for s in page_students], is_current=True
            ).select_related("level", "section")
        }

        data = []
        for s in page_students:
            current = current_by_student_id.get(s.id)
            data.append(
                {
                    "id": s.id,
                    "first_name": s.profile.first_name,
                    "middle_name": s.profile.middle_name,
                    "last_name": s.profile.last_name,
                    "full_name": f"{s.profile.first_name} {s.profile.middle_name + ' ' if s.profile.middle_name else ''}{s.profile.last_name}",
                    "enrollment_id": s.enrollment_id,
                    "level": current.level.name if current and current.level else "N/A",
                    "section": (
                        current.section.name if current and current.section else "N/A"
                    ),
                    "status": s.status,
                    "has_account": s.profile.user_id is not None,
                    "apaar_id": (
                        s.apaar_id
                        if can_view_sensitive
                        else mask_identifier(s.apaar_id, 4, "•••• •••• ")
                    ),
                    "pen": (
                        s.pen
                        if can_view_sensitive
                        else mask_identifier(s.pen, 4, "•••••••")
                    ),
                    # Hidden values are null, never a plausible placeholder ("" / False would read as real data).
                    "caste_category": s.caste_category if can_view_sensitive else None,
                    "is_rte": s.is_rte if can_view_sensitive else None,
                    "sensitive_hidden": not can_view_sensitive,
                }
            )

        if page is not None:
            return paginator.get_paginated_response(data)
        return Response(data)


class StudentStatsView(APIView):
    """
    Tenant-scoped database aggregation for student directory KPI statistics.
    Returns high-level summary counts in a single fast SQL query without
    serializing student records or firing multiple parallel list queries.
    """

    permission_classes = [IsAuthenticated, HasPermission("view_student")]

    def get(self, request):
        counts = Student.objects.aggregate(
            total=models.Count("id"),
            active=models.Count("id", filter=models.Q(status="active")),
            inactive=models.Count("id", filter=models.Q(status="inactive")),
            transferred=models.Count(
                "id", filter=models.Q(status__in=["transferred", "graduated", "withdrawn"])
            ),
        )
        return Response(counts)


class PortalActivationView(APIView):
    """
    Creates user accounts for existing student profiles.
    Expects a list of enrollment objects.
    Gated strictly by 'activate_student_portal' to enforce authorization alignment
    with the frontend portal management console and prevent ordinary admission clerks
    with only 'add_student' from provisioning user accounts.
    """

    permission_classes = [IsAuthenticated, HasPermission("activate_student_portal")]

    @transaction.atomic
    def post(self, request):
        enrollment_list = request.data.get("enrollments", [])
        if not isinstance(enrollment_list, list):
            return Response(
                {"error": "Expected a list of enrollments under the 'enrollments' key"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        results = []
        errors = []

        from .serializers import BulkAccountCreationSerializer

        for index, enrollment_data in enumerate(enrollment_list):
            serializer = BulkAccountCreationSerializer(data=enrollment_data)
            if serializer.is_valid():
                try:
                    user = serializer.save()
                    results.append(
                        {
                            "index": index,
                            "username": user.username,
                            "student_id": enrollment_data["student_id"],
                        }
                    )
                except Exception as e:
                    errors.append({"index": index, "error": str(e)})
            else:
                errors.append({"index": index, "errors": serializer.errors})

        if errors:
            transaction.set_rollback(True)
            return Response(
                {"message": "Portal activation failed", "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "message": f"Successfully activated portal for {len(results)} students",
                "results": results,
            },
            status=status.HTTP_201_CREATED,
        )


class CredentialDistributionView(APIView):
    """
    Lists students who have been activated but haven't changed their password.
    Includes their initial temporary password.
    Optimized to prevent N+1 queries.
    Gated by 'activate_student_portal' to restrict access to authorized credential administrators,
    preventing ordinary view_student users from retrieving plaintext initial passwords.
    """

    permission_classes = [IsAuthenticated, HasPermission("activate_student_portal")]

    def get(self, request):
        from django.apps import apps

        User = apps.get_model("accounts", "User")

        # 1. Fetch Students
        students = Student.objects.filter(
            profile__user_id__isnull=False
        ).select_related("profile")

        # 2. Collect User IDs
        user_ids = [s.profile.user_id for s in students if s.profile.user_id]

        if not user_ids:
            response = Response([])
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response["Pragma"] = "no-cache"
            return response

        # 3. Bulk Fetch Users (1 Query)
        users = User.objects.filter(id__in=user_ids)
        user_map = {u.id: u for u in users}

        data = []
        for s in students:
            user = user_map.get(s.profile.user_id)

            if user and user.needs_password_change and user.initial_password_display:
                data.append(
                    {
                        "id": s.id,
                        "full_name": f"{s.profile.first_name} {s.profile.last_name}",
                        "enrollment_id": s.enrollment_id,
                        "username": s.profile.local_username or user.username,
                        "initial_password": decrypt_secret(user.initial_password_display),
                    }
                )

        if data:
            log_action(
                request,
                action="credentials_viewed",
                model_name="Student",
                object_id=",".join(str(d["id"]) for d in data),
            )

        response = Response(data)
        response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response["Pragma"] = "no-cache"
        return response


class StudentDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ["PUT", "PATCH"]:
            return [IsAuthenticated(), HasPermission("change_student")]
        elif self.request.method == "DELETE":
            return [IsAuthenticated(), HasPermission("delete_student")]
        return [IsAuthenticated(), HasPermission("view_student")]

    def get(self, request, pk):
        try:
            student = Student.objects.select_related("profile").get(id=pk)
        except Student.DoesNotExist:
            return Response(
                {"error": "Student not found"}, status=status.HTTP_404_NOT_FOUND
            )

        can_view_sensitive = HasPermission("change_student").has_permission(request, self)
        can_view_family = HasPermission("view_family").has_permission(request, self)

        current = student.enrollments.filter(is_current=True).first()

        # We need parents for the edit form
        parents_data = []
        relations = student.parent_links.select_related("parent__profile").all()
        for rel in relations:
            p_profile = rel.parent.profile
            parents_data.append(
                {
                    "first_name": p_profile.first_name,
                    "last_name": p_profile.last_name,
                    "phone": (
                        p_profile.phone
                        if (can_view_family or can_view_sensitive)
                        else mask_identifier(p_profile.phone, 4, "••••••")
                    ),
                    "gender": p_profile.gender,
                    "occupation": rel.parent.occupation,
                    "relation": rel.relation_type,
                    "is_primary": rel.is_primary_contact,
                }
            )

        data = {
            "id": student.id,
            "first_name": student.profile.first_name,
            "middle_name": student.profile.middle_name,
            "last_name": student.profile.last_name,
            "enrollment_id": student.enrollment_id,
            "gender": student.profile.gender,
            "date_of_birth": student.profile.date_of_birth,
            "email": student.profile.user.email if student.profile.user_id else None,
            "phone": (
                student.profile.phone
                if (can_view_family or can_view_sensitive)
                else mask_identifier(student.profile.phone, 4, "••••••")
            ),
            "address": (
                student.profile.address
                if (can_view_family or can_view_sensitive)
                else ""
            ),
            # Academic
            "level_id": current.level.id if current and current.level else None,
            "section_id": current.section.id if current and current.section else None,
            "level": (
                current.level.name if current and current.level else ""
            ),  # Keep legacy for display if needed
            "section": current.section.name if current and current.section else "",
            "academic_year": current.academic_year if current else "",
            "admission_date": student.admission_date,
            "apaar_id": (
                student.apaar_id
                if can_view_sensitive
                else mask_identifier(student.apaar_id, 4, "•••• •••• ")
            ),
            "pen": (
                student.pen
                if can_view_sensitive
                else mask_identifier(student.pen, 4, "•••••••")
            ),
            # Hidden values are null, never a plausible placeholder ("" / False would read as real data).
            "caste_category": student.caste_category if can_view_sensitive else None,
            "is_rte": student.is_rte if can_view_sensitive else None,
            "sensitive_hidden": not can_view_sensitive,
            "aadhaar_last_4": (
                student.aadhaar_last_4
                if can_view_sensitive
                else ("••••" if student.aadhaar_last_4 else "")
            ),
            "mother_tongue": student.mother_tongue,
            "social_category": student.social_category if can_view_sensitive else "",
            "religion": student.religion if can_view_sensitive else "",
            "mother_name": student.get_mother_name(),
            "father_name": student.get_father_name(),
            "guardian_name": student.get_guardian_name(),
            "parents": parents_data,  # Include parents for editing
        }

        # Add previous academic history if exists
        history = student.academic_history.first()
        if history:
            data["previous_school"] = history.previous_school
            data["last_grade_passed"] = history.last_grade_passed

        return Response(data)

    def put(self, request, pk):
        try:
            student = Student.objects.select_related("profile").get(id=pk)
        except Student.DoesNotExist:
            return Response(
                {"error": "Student not found"}, status=status.HTTP_404_NOT_FOUND
            )

        serializer = StudentEnrollmentSerializer(
            student, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response({"message": "Student updated successfully"})
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @transaction.atomic
    def delete(self, request, pk):
        try:
            student = Student.objects.select_related("profile").get(id=pk)
        except Student.DoesNotExist:
            return Response(
                {"error": "Student not found"}, status=status.HTTP_404_NOT_FOUND
            )

        profile = student.profile
        user_id = profile.user_id if profile else None

        try:
            student.delete()

            # Profile deletion handling: only delete profile if it is NOT shared with staff or parent entities
            if profile and not hasattr(profile, "staff_record") and not hasattr(profile, "parent_record"):
                profile.delete()

            if user_id:
                from roles.models import UserRole
                from roles.cache import forget_school_permissions
                from django.db import connection

                # Remove student role in THIS tenant's schema
                UserRole.objects.filter(
                    user__id=user_id,
                    role__slug="student",
                ).delete()

                # Invalidate tenant permission cache post-commit
                schema = connection.schema_name
                transaction.on_commit(lambda: forget_school_permissions(schema))

        except models.ProtectedError:
            return Response(
                {
                    "error": "This student cannot be deleted because examination marks, results, fees, payments, "
                             "certificates or other protected records exist. Withdraw or deactivate the student instead."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(status=status.HTTP_204_NO_CONTENT)


# === PROMOTION & TRANSFER ===

def _resolve_promotion_entries(entries_data):
    """
    Resolves student/target_level/target_section UUIDs (from the request
    body) to model instances. Any entry whose student_id doesn't resolve
    to a real Student is reported immediately as a clean per-student skip
    - never passed into the service layer, and never surfaced as a 500.
    """
    from academics.models import Section

    student_ids = {e["student"] for e in entries_data}
    students = {s.id: s for s in Student.objects.filter(id__in=student_ids)}

    level_ids = {e["target_level"] for e in entries_data if e.get("target_level")}
    levels = {lvl.id: lvl for lvl in AcademicLevel.objects.filter(id__in=level_ids)}

    section_ids = {e["target_section"] for e in entries_data if e.get("target_section")}
    sections = {s.id: s for s in Section.objects.filter(id__in=section_ids)}

    resolved = []
    immediate_errors = []

    for e in entries_data:
        student = students.get(e["student"])
        if student is None:
            immediate_errors.append(
                {"student": str(e["student"]), "action": e["action"], "error": "Student not found."}
            )
            continue

        target_level_obj = None
        if e.get("target_level"):
            target_level_obj = levels.get(e["target_level"])
            if target_level_obj is None:
                immediate_errors.append(
                    {"student": str(e["student"]), "action": e["action"], "error": "Target level not found."}
                )
                continue

        target_section_obj = None
        if e.get("target_section"):
            target_section_obj = sections.get(e["target_section"])
            if target_section_obj is None:
                immediate_errors.append(
                    {"student": str(e["student"]), "action": e["action"], "error": "Target section not found."}
                )
                continue

        resolved.append(
            {
                "student": student,
                "action": e["action"],
                "target_academic_year": e.get("target_academic_year", ""),
                "target_level_obj": target_level_obj,
                "target_section_obj": target_section_obj,
                "reason": e.get("reason", ""),
            }
        )

    return resolved, immediate_errors


class PromotionCandidatesView(APIView):
    """GET only - no writes. Only active students appear (get_promotion_candidates
    filters student__status="active")."""

    permission_classes = [IsAuthenticated, HasPermission("manage_student_promotion")]

    def get(self, request):
        academic_year = request.query_params.get("academic_year")
        level_id = model_param(request, "level", StudentLevel, "level")
        section_id = model_param(request, "section", StudentLevel, "section")

        if not academic_year or not level_id:
            return Response(
                {"error": "'academic_year' and 'level' query parameters are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        candidates = list(get_promotion_candidates(academic_year, level_id, section_id))

        # Phase 9E: fee/exam warnings computed in bulk for every candidate at
        # once (same formulas as get_fee_warning()/get_exam_warning(), just
        # evaluated once for the whole page of candidates instead of once
        # per candidate) - this view uses one shared `academic_year` for
        # every candidate, so the same value is looked up for each student_id.
        candidate_students = [sl.student for sl in candidates]
        fee_warnings = get_fee_warnings_bulk(candidate_students)
        exam_warnings = get_exam_warnings_bulk(
            candidate_students, {s.id: academic_year for s in candidate_students}
        )

        data = []
        for sl in candidates:
            student = sl.student
            next_level = get_next_level(sl.level) if sl.level_id else None
            data.append(
                {
                    "student_id": str(student.id),
                    "full_name": f"{student.profile.first_name} {student.profile.last_name}",
                    "enrollment_id": student.enrollment_id,
                    "current_level": str(sl.level_id) if sl.level_id else None,
                    "current_level_name": sl.level.name if sl.level_id else None,
                    "current_section": str(sl.section_id) if sl.section_id else None,
                    "current_section_name": sl.section.name if sl.section_id else None,
                    "default_target_level": str(next_level.id) if next_level else None,
                    "default_target_level_name": next_level.name if next_level else None,
                    "fee_warning": fee_warnings.get(student.id),
                    "exam_warning": exam_warnings.get(student.id),
                }
            )

        return Response(data)


class PromotionPreviewView(APIView):
    """POST - pure computation, no writes."""

    permission_classes = [IsAuthenticated, HasPermission("manage_student_promotion")]

    def post(self, request):
        serializer = PromotionBatchInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        resolved, immediate_errors = _resolve_promotion_entries(serializer.validated_data["entries"])
        results = preview_lifecycle_actions(entries=resolved) if resolved else []

        results += [
            {
                "student": e["student"],
                "action": e["action"],
                "eligible": False,
                "conflicts": [e["error"]],
                "warnings": [],
                "source_academic_year": None,
                "target_academic_year": None,
                "target_level": None,
                "target_section": None,
            }
            for e in immediate_errors
        ]

        return Response(results)


class PromotionExecuteView(APIView):
    """POST - the atomic bulk operation. One invalid student is skipped
    and reported, never aborting the whole batch."""

    permission_classes = [IsAuthenticated, HasPermission("manage_student_promotion")]

    ACTION_EVENT_MAP = {
        "promoted": "student_promoted",
        "retained": "student_retained",
        "transferred": "student_transferred",
        "withdrawn": "student_withdrawn",
        "graduated": "student_graduated",
    }

    def post(self, request):
        serializer = PromotionBatchInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        resolved, immediate_errors = _resolve_promotion_entries(serializer.validated_data["entries"])
        staff_member = get_staff_member_for_user(request.user)

        results = execute_lifecycle_actions(entries=resolved, created_by=staff_member) if resolved else []
        results += [
            {"student": e["student"], "action": e["action"], "status": "skipped", "error": e["error"]}
            for e in immediate_errors
        ]

        successes = [r for r in results if r["status"] == "success"]
        if successes:
            by_action = {}
            for r in successes:
                by_action.setdefault(r["action"], []).append(r["student"])

            for action, student_ids in by_action.items():
                log_action(
                    request,
                    action=self.ACTION_EVENT_MAP.get(action, action),
                    model_name="PromotionRecord",
                    object_id=None,
                    changes={
                        "source_academic_year": serializer.validated_data["source_academic_year"],
                        "student_count": len(student_ids),
                        "student_ids": student_ids,
                    },
                )

        return Response({"results": results})


class PromotionHistoryView(APIView):
    """Paginated (StandardResultsPagination) - this grows by design (one
    row per student per lifecycle event, append-only, never deleted), so
    an unpaginated response here would grow unbounded over the school's
    lifetime even though today's demo dataset is a modest 437 rows."""

    permission_classes = [IsAuthenticated, HasPermission("manage_student_promotion")]
    pagination_class = StandardResultsPagination

    def get(self, request):
        qs = PromotionRecord.objects.select_related(
            "student__profile", "source_level", "target_level", "source_section", "target_section"
        ).order_by("-created_at")
        student_id = request.query_params.get("student")
        academic_year = request.query_params.get("academic_year")
        action = request.query_params.get("action")
        student_id = model_param(request, "student", qs.model, "student")
        if student_id is not None:
            qs = qs.filter(student_id=student_id)
        if academic_year:
            qs = qs.filter(
                Q(source_academic_year=academic_year) | Q(target_academic_year=academic_year)
            )
        if action:
            qs = qs.filter(action=action)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request, view=self)
        if page is not None:
            return paginator.get_paginated_response(PromotionRecordSerializer(page, many=True).data)
        return Response(PromotionRecordSerializer(qs, many=True).data)


class PromotionReverseView(APIView):
    permission_classes = [IsAuthenticated, HasPermission("manage_student_promotion")]

    def post(self, request, record_id):
        record = get_object_or_404(PromotionRecord, id=record_id)
        staff_member = get_staff_member_for_user(request.user)

        reversal = reverse_promotion(record=record, created_by=staff_member)

        log_action(
            request,
            action="promotion_reversed",
            model_name="PromotionRecord",
            object_id=reversal.id,
            changes={"original_promotion_record_id": str(record.id), "student": str(record.student_id)},
        )
        return Response(PromotionRecordSerializer(reversal).data, status=status.HTTP_201_CREATED)


class UdiseExportView(APIView):
    # Carries caste, religion, BPL/CWSN and Aadhaar last 4 for every active student, so it needs more than view_student.
    permission_classes = [IsAuthenticated, HasPermission("change_student")]

    def get(self, request):
        from .exports import export_udise_plus_csv
        log_action(request, action="udise_export", model_name="Student")
        students = Student.objects.filter(status="active").select_related("profile").prefetch_related("enrollments__level", "enrollments__section", "parent_links__parent__profile")
        return export_udise_plus_csv(students)


class CbseLocExportView(APIView):
    permission_classes = [IsAuthenticated, HasPermission("change_student")]

    def get(self, request):
        from .exports import export_cbse_loc_csv
        log_action(request, action="cbse_loc_export", model_name="Student", changes={"level": request.query_params.get("level") or ""})
        level_id = model_param(request, "level", StudentLevel, "level")
        students = Student.objects.filter(status="active").select_related("profile").prefetch_related("enrollments__level__subjects", "enrollments__section", "parent_links__parent__profile")
        if level_id:
            students = students.filter(enrollments__level_id=level_id, enrollments__is_current=True)
        return export_cbse_loc_csv(students)
