from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .approval_views import (
    ApprovalProgressView, ExamResponsibilityViewSet, SubmissionActionView, SubmissionQueueView, SubmissionView,
)
from .evaluation_views import EvaluationStatusView, PaperEvaluationViewSet, ShortfallViewSet
from .handover_views import HandoverStatusView, HandoverSummaryView, ScriptBatchViewSet, ScriptTransferViewSet

from .allocation_views import (
    AdmitCardsView,
    AnalyticsCompareView,
    AnalyticsView,
    DutyRosterView,
    ExamInvigilationViewSet,
    ExamSittingViewSet,
    HallAttendanceView,
    MalpracticeViewSet,
    MarksProgressView,
    MyAdmitCardView,
    MyDutiesView,
    ModerationApplyView,
    ModerationPreviewView,
    MyExamsView,
    RankListView,
    RoomReportsOverviewView,
    RoomReportView,
    SupplementaryView,
    WeakStudentsView,
)
from .views import (
    BelowPassingReportView,
    CoScholasticActivityViewSet,
    CoScholasticGradeViewSet,
    ExamMarkGraceView,
    ExamScheduleComponentViewSet,
    ExamScheduleViewSet,
    ExaminationSettingsView,
    ExaminationViewSet,
    ExamTypeViewSet,
    GradeBoundaryViewSet,
    RecheckViewSet,
    StudentReportCardView,
    StudentResultsView,
    StudentTranscriptView,
    TermWeightageViewSet,
)

router = DefaultRouter()
router.register(r"types", ExamTypeViewSet, basename="exam-type")
router.register(r"examinations", ExaminationViewSet, basename="examination")
router.register(r"schedules", ExamScheduleViewSet, basename="exam-schedule")
router.register(r"components", ExamScheduleComponentViewSet, basename="exam-schedule-component")
router.register(r"term-weightages", TermWeightageViewSet, basename="term-weightage")
router.register(r"co-scholastic/activities", CoScholasticActivityViewSet, basename="coscholastic-activity")
router.register(r"co-scholastic/grades", CoScholasticGradeViewSet, basename="coscholastic-grade")
router.register(r"grading", GradeBoundaryViewSet, basename="grade-boundary")
router.register(r"rechecks", RecheckViewSet, basename="exam-recheck")
# A prefix of its own: "examinations/<anything>/" would be read as an examination id.
router.register(r"exam-sittings", ExamSittingViewSet, basename="exam-sitting")
router.register(r"exam-invigilations", ExamInvigilationViewSet, basename="exam-invigilation")
router.register(r"malpractice", MalpracticeViewSet, basename="exam-malpractice")
router.register(r"responsibilities", ExamResponsibilityViewSet, basename="exam-responsibility")
router.register(r"exam-script-batches", ScriptBatchViewSet, basename="exam-script-batch")
router.register(r"exam-script-transfers", ScriptTransferViewSet, basename="exam-script-transfer")
router.register(r"exam-evaluations", PaperEvaluationViewSet, basename="exam-evaluation")
router.register(r"script-shortfalls", ShortfallViewSet, basename="script-shortfall")

urlpatterns = [
    # Marks approval (examinations.approval). Listed before the router so these paths win.
    path("schedules/<uuid:pk>/submission/", SubmissionView.as_view(), name="exam-marks-submission"),
    path("schedules/<uuid:pk>/submission/<slug:action>/", SubmissionActionView.as_view(), name="exam-marks-submission-action"),
    path("submissions/", SubmissionQueueView.as_view(), name="exam-marks-submissions"),
    path("examinations/<uuid:pk>/approval-progress/", ApprovalProgressView.as_view(), name="exam-approval-progress"),
    path(
        "students/<uuid:student_id>/results/", StudentResultsView.as_view(), name="student-exam-results"
    ),
    path(
        "students/<uuid:student_id>/report-card/",
        StudentReportCardView.as_view(),
        name="student-report-card",
    ),
    path(
        "students/<uuid:student_id>/transcript/",
        StudentTranscriptView.as_view(),
        name="student-transcript",
    ),
    path("marks/<uuid:mark_id>/grace/", ExamMarkGraceView.as_view(), name="exam-mark-grace"),
    path("settings/", ExaminationSettingsView.as_view(), name="examination-settings"),
    path("duty-roster/", DutyRosterView.as_view(), name="exam-duty-roster"),
    path("my-duties/", MyDutiesView.as_view(), name="exam-my-duties"),
    path("admit-cards/", AdmitCardsView.as_view(), name="exam-admit-cards"),
    path("marks-progress/", MarksProgressView.as_view(), name="exam-marks-progress"),
    path("rank-list/", RankListView.as_view(), name="exam-rank-list"),
    path("supplementary/", SupplementaryView.as_view(), name="exam-supplementary"),
    path("hall-attendance/", HallAttendanceView.as_view(), name="exam-hall-attendance"),
    path("room-report/", RoomReportView.as_view(), name="exam-room-report"),
    path("room-reports/", RoomReportsOverviewView.as_view(), name="exam-room-reports"),
    path("exam-script-handover/summary/", HandoverSummaryView.as_view(), name="exam-script-handover-summary"),
    path("exam-script-handover/status/", HandoverStatusView.as_view(), name="exam-script-handover-status"),
    path("exam-evaluations-status/", EvaluationStatusView.as_view(), name="exam-evaluations-status"),
    path("moderation/<uuid:schedule_id>/preview/", ModerationPreviewView.as_view(), name="exam-moderation-preview"),
    path("moderation/<uuid:schedule_id>/apply/", ModerationApplyView.as_view(), name="exam-moderation-apply"),
    path("analytics/", AnalyticsView.as_view(), name="exam-analytics"),
    path("analytics/compare/", AnalyticsCompareView.as_view(), name="exam-analytics-compare"),
    path("weak-students/", WeakStudentsView.as_view(), name="exam-weak-students"),
    path("my-exams/", MyExamsView.as_view(), name="exam-my-exams"),
    path("my-admit-card/", MyAdmitCardView.as_view(), name="exam-my-admit-card"),
    path("reports/below-passing/", BelowPassingReportView.as_view(), name="below-passing-report"),
    path("", include(router.urls)),
]
