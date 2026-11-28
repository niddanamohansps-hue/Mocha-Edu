# Effective API Route Inventory

Generated from Django URL resolver expansion on 2026-11-14. This is a source-derived route map, not an authorization review.

Both tenant (`config.urls`) and public (`config.public_urls`) URLConfs are included separately because shared prefixes may dispatch differently by schema. Router registrations and `@action` routes are expanded by Django. Method pairs are documented callback handlers, including HEAD/OPTIONS where declared; response-time method rejection is not tested. The function health view is documented as GET but currently has no method guard. Admin and static/media URLs are excluded; API paths only are listed.

No endpoint was invoked and no database query was executed by this route enumeration. Django setup needed `DEBUG=true` because the process environment supplied a non-boolean DEBUG value and production settings require an encryption key; this override applied only to this read-only process. Runtime host, middleware, tenant selection, and permission behavior are not verified here.

**Counts (Phase 2.6.2 Verified Baseline):** 753 API path patterns; 1,709 documented path/method pairs across the two URLConfs:
- **Canonical Endpoints (549 routes, 1,246 method pairs):**
  - **Actual Business Operations:** **863 pairs** (356 GET, 276 POST, 72 PUT, 84 PATCH, 75 DELETE).
  - **Framework-Generated Methods on Canonical Routes:** **383 pairs** (145 HEAD, 238 OPTIONS).
  - *Mathematical Check:* $863 \text{ (Business)} + 383 \text{ (Framework)} = \mathbf{1,246\text{ Canonical Route-Method Pairs}}$.
- **ViewSet Format Suffix Aliases (`\.(?P<format>[a-z0-9]+)/?$`):** 170 routes, 361 method pairs (182 business + 179 format HEAD/OPTIONS).
- **Router Root Endpoints (`APIRootView` / `api-root`):** 34 routes, 102 method pairs (17 non-format roots with 51 pairs + 17 format suffix roots with 51 pairs).
- **Mutually Exclusive Verb Classification (Total = 1,709):**
  - Standard DRF ViewSet CRUD actions: 740 pairs (271 GET [137 list + 134 retrieve], 128 POST [create], 110 PUT [update], 115 PATCH [partial_update], 116 DELETE [destroy]).
  - Custom DRF `@action` methods: 208 pairs (61 GET, 146 POST, 1 DELETE [`remove_question`]).
  - Raw APIView / function route declarations: 310 pairs (181 GET [179 raw GET + 2 health GET], 101 POST, 7 PUT, 16 PATCH, 5 DELETE).
  - Framework-generated methods: 451 pairs (272 OPTIONS CORS/schema discovery, 179 HEAD header inspection).
  - Base Verb Sums: `GET`: 513 ($271+61+181$), `POST`: 375 ($128+146+101$), `PUT`: 117 ($110+0+7$), `PATCH`: 131 ($115+0+16$), `DELETE`: 122 ($116+1+5$), `OPTIONS`: 272, `HEAD`: 179 ($740 + 208 + 310 + 451 = 1,709$).
  - *Historical Label Note:* In earlier reports, 179 raw APIView GET and 101 raw APIView POST were grouped inside "Standard CRUD" alongside ViewSet actions (yielding the historical counts of 450 GET and 229 POST). Phase 2.4 strictly disentangles ViewSet CRUD from raw APIView declarations.

| URLConf | Route pattern | Methods / ViewSet actions | Callback | URL name |
|---|---|---|---|---|
| config.urls | `api/health/` | GET (documented; function has no method guard) | `config.health.health` | `health` |
| config.urls | `api/billing/my/` | GET, HEAD, OPTIONS | `billing.school_views.MyBillingView` | `billing-my` |
| config.urls | `api/billing/my/autopay/` | OPTIONS, POST | `billing.school_views.AutopayStartView` | `billing-autopay` |
| config.urls | `api/billing/my/autopay/cancel/` | OPTIONS, POST | `billing.school_views.AutopayCancelView` | `billing-autopay-cancel` |
| config.urls | `api/billing/my/gst/` | OPTIONS, PUT | `billing.school_views.GstDetailsView` | `billing-gst` |
| config.urls | `api/billing/my/pay/` | OPTIONS, POST | `billing.school_views.PayNowView` | `billing-pay` |
| config.urls | `api/billing/my/pay/confirm/` | OPTIONS, POST | `billing.school_views.PayNowConfirmView` | `billing-pay-confirm` |
| config.urls | `api/billing/my/invoices/<uuid:invoice_id>/pdf/` | GET, HEAD, OPTIONS | `billing.school_views.InvoicePdfView` | `billing-invoice-pdf` |
| config.urls | `api/homework/` | GET, HEAD, OPTIONS, POST | `homework.views.HomeworkListCreateView` | `homework-list` |
| config.urls | `api/homework/my/` | GET, HEAD, OPTIONS | `homework.views.MyHomeworkView` | `homework-my` |
| config.urls | `api/homework/overview/` | GET, HEAD, OPTIONS | `homework.views.OverviewView` | `homework-overview` |
| config.urls | `api/homework/options/` | GET, HEAD, OPTIONS | `homework.views.OptionsView` | `homework-options` |
| config.urls | `api/homework/<uuid:pk>/` | OPTIONS, PATCH | `homework.views.HomeworkDetailView` | `homework-detail` |
| config.urls | `api/homework/<uuid:pk>/cancel/` | OPTIONS, POST | `homework.views.HomeworkCancelView` | `homework-cancel` |
| config.urls | `api/homework/<uuid:pk>/progress/` | GET, HEAD, OPTIONS | `homework.views.ProgressView` | `homework-progress` |
| config.urls | `api/homework/<uuid:pk>/mark/` | OPTIONS, POST | `homework.views.MarkView` | `homework-mark` |
| config.urls | `api/homework/<uuid:pk>/attachments/` | DELETE, GET, HEAD, OPTIONS, POST | `homework.views.AttachmentView` | `homework-attachments` |
| config.urls | `api/homework/<uuid:pk>/attachments/<uuid:attachment_id>/` | DELETE, GET, HEAD, OPTIONS, POST | `homework.views.AttachmentView` | `homework-attachment` |
| config.urls | `api/imports/<str:kind>/template/` | GET, HEAD, OPTIONS | `core.import_views.ImportTemplateView` | `import-template` |
| config.urls | `api/imports/<str:kind>/` | OPTIONS, POST | `core.import_views.ImportView` | `import` |
| config.urls | `api/system-health/` | GET, HEAD, OPTIONS | `core.system_health.SystemHealthView` | `system-health` |
| config.urls | `api/auth/login/` | OPTIONS, POST | `accounts.views.LoginView` | `login` |
| config.urls | `api/auth/logout/` | OPTIONS, POST | `accounts.views.LogoutView` | `logout` |
| config.urls | `api/auth/refresh/` | OPTIONS, POST | `accounts.views.TokenRefreshView` | `token-refresh` |
| config.urls | `api/auth/me/` | GET, HEAD, OPTIONS | `accounts.views.MeView` | `me` |
| config.urls | `api/auth/verify-account/` | OPTIONS, POST | `accounts.views.VerifyAccountView` | `verify-account` |
| config.urls | `api/auth/change-password/` | OPTIONS, POST | `accounts.views.ChangePasswordView` | `change-password` |
| config.urls | `api/auth/forgot-password/` | OPTIONS, POST | `accounts.views.ForgotPasswordView` | `forgot-password` |
| config.urls | `api/auth/reset-password-confirm/` | OPTIONS, POST | `accounts.views.ResetPasswordConfirmView` | `reset-password-confirm` |
| config.urls | `api/payments/init/` | OPTIONS, POST | `payments.views.InitPaymentView` | `init_payment` |
| config.urls | `api/payments/verify/` | GET, HEAD, OPTIONS | `payments.views.VerifyPaymentView` | `verify_payment` |
| config.urls | `api/organizations/check-domain/` | GET, HEAD, OPTIONS | `organizations.views.CheckDomainView` | `check-domain` |
| config.urls | `api/profiles/me/` | GET, HEAD, OPTIONS, PATCH | `profiles.views.MyProfileView` | `my-profile` |
| config.urls | `api/profiles/institution/` | GET, HEAD, OPTIONS, PATCH | `profiles.views.InstitutionProfileView` | `institution-profile` |
| config.urls | `api/roles/permissions/` | GET, HEAD, OPTIONS | `roles.views.PermissionListView` | `list-permissions` |
| config.urls | `api/roles/^$` | GET (list), POST (create) | `roles.views.RoleViewSet` | `roles-list` |
| config.urls | `api/roles/^\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `roles.views.RoleViewSet` | `roles-list` |
| config.urls | `api/roles/^(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `roles.views.RoleViewSet` | `roles-detail` |
| config.urls | `api/roles/^(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `roles.views.RoleViewSet` | `roles-detail` |
| config.urls | `api/roles/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/roles/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/students/enroll/` | OPTIONS, POST | `students.views.StudentEnrollmentView` | `student-enroll` |
| config.urls | `api/students/portal-activation/` | OPTIONS, POST | `students.views.PortalActivationView` | `student-portal-activation` |
| config.urls | `api/students/list/` | GET, HEAD, OPTIONS | `students.views.StudentListView` | `student-list` |
| config.urls | `api/students/credentials/` | GET, HEAD, OPTIONS | `students.views.CredentialDistributionView` | `student-credentials` |
| config.urls | `api/students/detail/<uuid:pk>/` | DELETE, GET, HEAD, OPTIONS, PUT | `students.views.StudentDetailView` | `student-detail` |
| config.urls | `api/students/promotion/candidates/` | GET, HEAD, OPTIONS | `students.views.PromotionCandidatesView` | `promotion-candidates` |
| config.urls | `api/students/promotion/preview/` | OPTIONS, POST | `students.views.PromotionPreviewView` | `promotion-preview` |
| config.urls | `api/students/promotion/execute/` | OPTIONS, POST | `students.views.PromotionExecuteView` | `promotion-execute` |
| config.urls | `api/students/promotion/history/` | GET, HEAD, OPTIONS | `students.views.PromotionHistoryView` | `promotion-history` |
| config.urls | `api/students/promotion/<uuid:record_id>/reverse/` | OPTIONS, POST | `students.views.PromotionReverseView` | `promotion-reverse` |
| config.urls | `api/students/export/udise/` | GET, HEAD, OPTIONS | `students.views.UdiseExportView` | `student-export-udise` |
| config.urls | `api/students/export/cbse-loc/` | GET, HEAD, OPTIONS | `students.views.CbseLocExportView` | `student-export-cbse-loc` |
| config.urls | `api/staff/onboard-instructor/` | OPTIONS, POST | `staff.views.InstructorOnboardingView` | `instructor-onboard` |
| config.urls | `api/staff/activate-instructor/` | OPTIONS, POST | `staff.views.InstructorActivationView` | `instructor-activate` |
| config.urls | `api/staff/onboard-staff/` | OPTIONS, POST | `staff.views.StaffOnboardingView` | `staff-onboard` |
| config.urls | `api/staff/activate-staff/` | OPTIONS, POST | `staff.views.StaffActivationView` | `staff-activate` |
| config.urls | `api/staff/credential-distribution/` | GET, HEAD, OPTIONS | `staff.views.CredentialDistributionView` | `instructor-credentials` |
| config.urls | `api/staff/document-types/` | GET, HEAD, OPTIONS, POST | `staff.documents.DocumentTypesView` | `staff-document-types` |
| config.urls | `api/staff/document-types/<uuid:pk>/` | OPTIONS, PATCH | `staff.documents.DocumentTypeDetailView` | `staff-document-type` |
| config.urls | `api/staff/document-checklists/` | GET, HEAD, OPTIONS | `staff.documents.ChecklistOverviewView` | `staff-document-checklists` |
| config.urls | `api/staff/member-documents/<uuid:staff_id>/` | GET, HEAD, OPTIONS, POST | `staff.documents.StaffDocumentsView` | `staff-member-documents` |
| config.urls | `api/staff/document-items/<uuid:pk>/` | GET, HEAD, OPTIONS, PATCH, POST | `staff.documents.DocumentItemView` | `staff-document-item` |
| config.urls | `api/staff/leaves/balances/my/` | GET, HEAD, OPTIONS | `staff.leave_views.StaffLeaveBalanceMyView` | `staff-leave-balance-my` |
| config.urls | `api/staff/leaves/balances/` | GET, HEAD, OPTIONS | `staff.leave_views.StaffLeaveBalanceListView` | `staff-leave-balance-list` |
| config.urls | `api/staff/leaves/balances/adjust/` | OPTIONS, POST | `staff.leave_views.StaffLeaveBalanceAdjustView` | `staff-leave-balance-adjust` |
| config.urls | `api/staff/leaves/applications/my/` | GET, HEAD, OPTIONS | `staff.leave_views.LeaveApplicationMyListView` | `staff-leave-application-my` |
| config.urls | `api/staff/leaves/applications/` | OPTIONS, POST | `staff.leave_views.LeaveApplicationCreateView` | `staff-leave-application-create` |
| config.urls | `api/staff/leaves/applications/<uuid:pk>/` | GET, HEAD, OPTIONS | `staff.leave_views.LeaveApplicationDetailView` | `staff-leave-application-detail` |
| config.urls | `api/staff/leaves/applications/<uuid:pk>/cancel/` | OPTIONS, POST | `staff.leave_views.LeaveApplicationCancelView` | `staff-leave-application-cancel` |
| config.urls | `api/staff/leaves/applications/<uuid:pk>/approve/` | OPTIONS, POST | `staff.leave_views.LeaveApplicationApproveView` | `staff-leave-application-approve` |
| config.urls | `api/staff/leaves/applications/<uuid:pk>/reject/` | OPTIONS, POST | `staff.leave_views.LeaveApplicationRejectView` | `staff-leave-application-reject` |
| config.urls | `api/staff/leaves/applications/<uuid:pk>/document/` | GET, HEAD, OPTIONS | `staff.leave_views.LeaveApplicationDocumentDownloadView` | `staff-leave-application-document` |
| config.urls | `api/staff/leaves/applications/<uuid:pk>/affected-periods/` | GET, HEAD, OPTIONS | `staff.leave_views.LeaveApplicationAffectedPeriodsView` | `staff-leave-application-affected-periods` |
| config.urls | `api/staff/leaves/approvals/inbox/` | GET, HEAD, OPTIONS | `staff.leave_views.ApproverInboxView` | `staff-leave-approver-inbox` |
| config.urls | `api/staff/leaves/substitutions/assign/` | OPTIONS, POST | `staff.leave_views.AssignLeaveSubstitutionView` | `staff-leave-substitutions-assign` |
| config.urls | `api/staff/leaves/^types/$` | GET (list), POST (create) | `staff.leave_views.LeaveTypeViewSet` | `leave-type-list` |
| config.urls | `api/staff/leaves/^types\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `staff.leave_views.LeaveTypeViewSet` | `leave-type-list` |
| config.urls | `api/staff/leaves/^types/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `staff.leave_views.LeaveTypeViewSet` | `leave-type-detail` |
| config.urls | `api/staff/leaves/^types/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `staff.leave_views.LeaveTypeViewSet` | `leave-type-detail` |
| config.urls | `api/staff/leaves/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/staff/leaves/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/staff/^members/$` | GET (list), POST (create) | `staff.views.StaffMemberViewSet` | `staffmember-list` |
| config.urls | `api/staff/^members\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `staff.views.StaffMemberViewSet` | `staffmember-list` |
| config.urls | `api/staff/^members/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `staff.views.StaffMemberViewSet` | `staffmember-detail` |
| config.urls | `api/staff/^members/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `staff.views.StaffMemberViewSet` | `staffmember-detail` |
| config.urls | `api/staff/^instructors/$` | GET (list), POST (create) | `staff.views.InstructorViewSet` | `instructor-list` |
| config.urls | `api/staff/^instructors\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `staff.views.InstructorViewSet` | `instructor-list` |
| config.urls | `api/staff/^instructors/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `staff.views.InstructorViewSet` | `instructor-detail` |
| config.urls | `api/staff/^instructors/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `staff.views.InstructorViewSet` | `instructor-detail` |
| config.urls | `api/staff/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/staff/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/families/activate-parent/` | OPTIONS, POST | `families.views.ParentPortalActivationView` | `parent-portal-activation` |
| config.urls | `api/families/credentials-parents/` | GET, HEAD, OPTIONS | `families.views.ParentCredentialDistributionView` | `parent-credentials` |
| config.urls | `api/families/^parents/$` | GET (list), POST (create) | `families.views.ParentViewSet` | `parent-list` |
| config.urls | `api/families/^parents\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `families.views.ParentViewSet` | `parent-list` |
| config.urls | `api/families/^parents/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `families.views.ParentViewSet` | `parent-detail` |
| config.urls | `api/families/^parents/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `families.views.ParentViewSet` | `parent-detail` |
| config.urls | `api/families/^relations/$` | GET (list), POST (create) | `families.views.StudentParentRelationViewSet` | `studentparentrelation-list` |
| config.urls | `api/families/^relations\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `families.views.StudentParentRelationViewSet` | `studentparentrelation-list` |
| config.urls | `api/families/^relations/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `families.views.StudentParentRelationViewSet` | `studentparentrelation-detail` |
| config.urls | `api/families/^relations/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `families.views.StudentParentRelationViewSet` | `studentparentrelation-detail` |
| config.urls | `api/families/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/families/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/academics/^programs/$` | GET (list), POST (create) | `academics.views.ProgramViewSet` | `program-list` |
| config.urls | `api/academics/^programs\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `academics.views.ProgramViewSet` | `program-list` |
| config.urls | `api/academics/^programs/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.ProgramViewSet` | `program-detail` |
| config.urls | `api/academics/^programs/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.ProgramViewSet` | `program-detail` |
| config.urls | `api/academics/^levels/$` | GET (list), POST (create) | `academics.views.AcademicLevelViewSet` | `academiclevel-list` |
| config.urls | `api/academics/^levels\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `academics.views.AcademicLevelViewSet` | `academiclevel-list` |
| config.urls | `api/academics/^levels/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.AcademicLevelViewSet` | `academiclevel-detail` |
| config.urls | `api/academics/^levels/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.AcademicLevelViewSet` | `academiclevel-detail` |
| config.urls | `api/academics/^sections/$` | GET (list), POST (create) | `academics.views.SectionViewSet` | `section-list` |
| config.urls | `api/academics/^sections\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `academics.views.SectionViewSet` | `section-list` |
| config.urls | `api/academics/^sections/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.SectionViewSet` | `section-detail` |
| config.urls | `api/academics/^sections/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.SectionViewSet` | `section-detail` |
| config.urls | `api/academics/^subjects/$` | GET (list), POST (create) | `academics.views.SubjectViewSet` | `subject-list` |
| config.urls | `api/academics/^subjects\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `academics.views.SubjectViewSet` | `subject-list` |
| config.urls | `api/academics/^subjects/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.SubjectViewSet` | `subject-detail` |
| config.urls | `api/academics/^subjects/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.SubjectViewSet` | `subject-detail` |
| config.urls | `api/academics/^assignments/$` | GET (list), POST (create) | `academics.views.SubjectAssignmentViewSet` | `assignment-list` |
| config.urls | `api/academics/^assignments\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `academics.views.SubjectAssignmentViewSet` | `assignment-list` |
| config.urls | `api/academics/^assignments/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.SubjectAssignmentViewSet` | `assignment-detail` |
| config.urls | `api/academics/^assignments/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.SubjectAssignmentViewSet` | `assignment-detail` |
| config.urls | `api/academics/^academic-years/$` | GET (list), POST (create) | `academics.views.AcademicYearViewSet` | `academic-year-list` |
| config.urls | `api/academics/^academic-years\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `academics.views.AcademicYearViewSet` | `academic-year-list` |
| config.urls | `api/academics/^academic-years/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.AcademicYearViewSet` | `academic-year-detail` |
| config.urls | `api/academics/^academic-years/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.AcademicYearViewSet` | `academic-year-detail` |
| config.urls | `api/academics/^academic-years/(?P<pk>[^/.]+)/set-current/$` | POST (set_current) | `academics.views.AcademicYearViewSet` | `academic-year-set-current` |
| config.urls | `api/academics/^academic-years/(?P<pk>[^/.]+)/set-current\.(?P<format>[a-z0-9]+)/?$` | POST (set_current) | `academics.views.AcademicYearViewSet` | `academic-year-set-current` |
| config.urls | `api/academics/^calendar-events/$` | GET (list), POST (create) | `academics.views.CalendarEventViewSet` | `calendar-event-list` |
| config.urls | `api/academics/^calendar-events\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `academics.views.CalendarEventViewSet` | `calendar-event-list` |
| config.urls | `api/academics/^calendar-events/holidays/$` | GET (holidays) | `academics.views.CalendarEventViewSet` | `calendar-event-holidays` |
| config.urls | `api/academics/^calendar-events/holidays\.(?P<format>[a-z0-9]+)/?$` | GET (holidays) | `academics.views.CalendarEventViewSet` | `calendar-event-holidays` |
| config.urls | `api/academics/^calendar-events/upcoming/$` | GET (upcoming) | `academics.views.CalendarEventViewSet` | `calendar-event-upcoming` |
| config.urls | `api/academics/^calendar-events/upcoming\.(?P<format>[a-z0-9]+)/?$` | GET (upcoming) | `academics.views.CalendarEventViewSet` | `calendar-event-upcoming` |
| config.urls | `api/academics/^calendar-events/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.CalendarEventViewSet` | `calendar-event-detail` |
| config.urls | `api/academics/^calendar-events/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.CalendarEventViewSet` | `calendar-event-detail` |
| config.urls | `api/academics/^calendar-events/(?P<pk>[^/.]+)/cancel/$` | POST (cancel) | `academics.views.CalendarEventViewSet` | `calendar-event-cancel` |
| config.urls | `api/academics/^calendar-events/(?P<pk>[^/.]+)/cancel\.(?P<format>[a-z0-9]+)/?$` | POST (cancel) | `academics.views.CalendarEventViewSet` | `calendar-event-cancel` |
| config.urls | `api/academics/^calendar-events/(?P<pk>[^/.]+)/publish/$` | POST (publish) | `academics.views.CalendarEventViewSet` | `calendar-event-publish` |
| config.urls | `api/academics/^calendar-events/(?P<pk>[^/.]+)/publish\.(?P<format>[a-z0-9]+)/?$` | POST (publish) | `academics.views.CalendarEventViewSet` | `calendar-event-publish` |
| config.urls | `api/academics/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/academics/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/course-content/^content/$` | GET (list), POST (create) | `course_content.views.CourseContentViewSet` | `content-list` |
| config.urls | `api/course-content/^content\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `course_content.views.CourseContentViewSet` | `content-list` |
| config.urls | `api/course-content/^content/my_content/$` | GET (my_content) | `course_content.views.CourseContentViewSet` | `content-my-content` |
| config.urls | `api/course-content/^content/my_content\.(?P<format>[a-z0-9]+)/?$` | GET (my_content) | `course_content.views.CourseContentViewSet` | `content-my-content` |
| config.urls | `api/course-content/^content/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `course_content.views.CourseContentViewSet` | `content-detail` |
| config.urls | `api/course-content/^content/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `course_content.views.CourseContentViewSet` | `content-detail` |
| config.urls | `api/course-content/^content/(?P<pk>[^/.]+)/download/$` | GET (download) | `course_content.views.CourseContentViewSet` | `content-download` |
| config.urls | `api/course-content/^content/(?P<pk>[^/.]+)/download\.(?P<format>[a-z0-9]+)/?$` | GET (download) | `course_content.views.CourseContentViewSet` | `content-download` |
| config.urls | `api/course-content/^subject-enrollments/$` | GET (list), POST (create) | `course_content.views.SubjectEnrollmentViewSet` | `subject-enrollment-list` |
| config.urls | `api/course-content/^subject-enrollments\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `course_content.views.SubjectEnrollmentViewSet` | `subject-enrollment-list` |
| config.urls | `api/course-content/^subject-enrollments/bulk_enroll/$` | POST (bulk_enroll) | `course_content.views.SubjectEnrollmentViewSet` | `subject-enrollment-bulk-enroll` |
| config.urls | `api/course-content/^subject-enrollments/bulk_enroll\.(?P<format>[a-z0-9]+)/?$` | POST (bulk_enroll) | `course_content.views.SubjectEnrollmentViewSet` | `subject-enrollment-bulk-enroll` |
| config.urls | `api/course-content/^subject-enrollments/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve) | `course_content.views.SubjectEnrollmentViewSet` | `subject-enrollment-detail` |
| config.urls | `api/course-content/^subject-enrollments/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve) | `course_content.views.SubjectEnrollmentViewSet` | `subject-enrollment-detail` |
| config.urls | `api/course-content/^assignments/$` | GET (list), POST (create) | `course_content.views.AssignmentViewSet` | `assignment-list` |
| config.urls | `api/course-content/^assignments\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `course_content.views.AssignmentViewSet` | `assignment-list` |
| config.urls | `api/course-content/^assignments/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `course_content.views.AssignmentViewSet` | `assignment-detail` |
| config.urls | `api/course-content/^assignments/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `course_content.views.AssignmentViewSet` | `assignment-detail` |
| config.urls | `api/course-content/^submissions/$` | GET (list) | `course_content.views.AssignmentSubmissionViewSet` | `submission-list` |
| config.urls | `api/course-content/^submissions\.(?P<format>[a-z0-9]+)/?$` | GET (list) | `course_content.views.AssignmentSubmissionViewSet` | `submission-list` |
| config.urls | `api/course-content/^submissions/(?P<pk>[^/.]+)/$` | GET (retrieve) | `course_content.views.AssignmentSubmissionViewSet` | `submission-detail` |
| config.urls | `api/course-content/^submissions/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | GET (retrieve) | `course_content.views.AssignmentSubmissionViewSet` | `submission-detail` |
| config.urls | `api/course-content/^submissions/(?P<pk>[^/.]+)/download/$` | GET (download) | `course_content.views.AssignmentSubmissionViewSet` | `submission-download` |
| config.urls | `api/course-content/^submissions/(?P<pk>[^/.]+)/download\.(?P<format>[a-z0-9]+)/?$` | GET (download) | `course_content.views.AssignmentSubmissionViewSet` | `submission-download` |
| config.urls | `api/course-content/^submissions/(?P<pk>[^/.]+)/grade/$` | POST (grade) | `course_content.views.AssignmentSubmissionViewSet` | `submission-grade` |
| config.urls | `api/course-content/^submissions/(?P<pk>[^/.]+)/grade\.(?P<format>[a-z0-9]+)/?$` | POST (grade) | `course_content.views.AssignmentSubmissionViewSet` | `submission-grade` |
| config.urls | `api/course-content/^submissions/(?P<pk>[^/.]+)/submit/$` | POST (submit) | `course_content.views.AssignmentSubmissionViewSet` | `submission-submit` |
| config.urls | `api/course-content/^submissions/(?P<pk>[^/.]+)/submit\.(?P<format>[a-z0-9]+)/?$` | POST (submit) | `course_content.views.AssignmentSubmissionViewSet` | `submission-submit` |
| config.urls | `api/course-content/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/course-content/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/attendance/sections/<uuid:section_id>/roster/` | GET, HEAD, OPTIONS | `attendance.views.SectionRosterView` | `attendance-section-roster` |
| config.urls | `api/attendance/sections/<uuid:section_id>/summary/` | GET, HEAD, OPTIONS | `attendance.views.SectionAttendanceSummaryView` | `attendance-section-summary` |
| config.urls | `api/attendance/students/<uuid:student_id>/history/` | GET, HEAD, OPTIONS | `attendance.views.StudentAttendanceHistoryView` | `attendance-student-history` |
| config.urls | `api/attendance/reports/below-threshold/` | GET, HEAD, OPTIONS | `attendance.views.BelowThresholdReportView` | `attendance-below-threshold` |
| config.urls | `api/attendance/reports/tenant-summary/` | GET, HEAD, OPTIONS | `attendance.views.TenantAttendanceSummaryView` | `attendance-tenant-summary` |
| config.urls | `api/attendance/staff-sessions/` | OPTIONS, POST | `attendance.views.StaffAttendanceBulkView` | `attendance-staff-sessions` |
| config.urls | `api/attendance/staff/<uuid:staff_id>/history/` | GET, HEAD, OPTIONS | `attendance.views.StaffAttendanceHistoryView` | `attendance-staff-history` |
| config.urls | `api/attendance/settings/` | GET, HEAD, OPTIONS, PATCH | `attendance.views.AttendanceSettingsView` | `attendance-settings` |
| config.urls | `api/attendance/^sessions/$` | POST (create) | `attendance.views.AttendanceSessionViewSet` | `attendance-session-list` |
| config.urls | `api/attendance/^sessions\.(?P<format>[a-z0-9]+)/?$` | POST (create) | `attendance.views.AttendanceSessionViewSet` | `attendance-session-list` |
| config.urls | `api/attendance/^sessions/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update) | `attendance.views.AttendanceSessionViewSet` | `attendance-session-detail` |
| config.urls | `api/attendance/^sessions/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update) | `attendance.views.AttendanceSessionViewSet` | `attendance-session-detail` |
| config.urls | `api/attendance/^sessions/(?P<pk>[^/.]+)/lock/$` | POST (lock) | `attendance.views.AttendanceSessionViewSet` | `attendance-session-lock` |
| config.urls | `api/attendance/^sessions/(?P<pk>[^/.]+)/lock\.(?P<format>[a-z0-9]+)/?$` | POST (lock) | `attendance.views.AttendanceSessionViewSet` | `attendance-session-lock` |
| config.urls | `api/attendance/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/attendance/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/timetable/sections/<uuid:section_id>/timetable/` | GET, HEAD, OPTIONS | `timetable.views.SectionTimetableView` | `section-timetable` |
| config.urls | `api/timetable/instructors/<int:instructor_id>/timetable/` | GET, HEAD, OPTIONS | `timetable.views.InstructorTimetableView` | `instructor-timetable` |
| config.urls | `api/timetable/my-timetable/` | GET, HEAD, OPTIONS | `timetable.views.MyTimetableView` | `my-timetable` |
| config.urls | `api/timetable/^periods/$` | GET (list), POST (create) | `timetable.views.PeriodViewSet` | `period-list` |
| config.urls | `api/timetable/^periods\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `timetable.views.PeriodViewSet` | `period-list` |
| config.urls | `api/timetable/^periods/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `timetable.views.PeriodViewSet` | `period-detail` |
| config.urls | `api/timetable/^periods/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `timetable.views.PeriodViewSet` | `period-detail` |
| config.urls | `api/timetable/^rooms/$` | GET (list), POST (create) | `timetable.views.RoomViewSet` | `room-list` |
| config.urls | `api/timetable/^rooms\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `timetable.views.RoomViewSet` | `room-list` |
| config.urls | `api/timetable/^rooms/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `timetable.views.RoomViewSet` | `room-detail` |
| config.urls | `api/timetable/^rooms/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `timetable.views.RoomViewSet` | `room-detail` |
| config.urls | `api/timetable/^entries/$` | GET (list), POST (create) | `timetable.views.TimetableEntryViewSet` | `timetable-entry-list` |
| config.urls | `api/timetable/^entries\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `timetable.views.TimetableEntryViewSet` | `timetable-entry-list` |
| config.urls | `api/timetable/^entries/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `timetable.views.TimetableEntryViewSet` | `timetable-entry-detail` |
| config.urls | `api/timetable/^entries/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `timetable.views.TimetableEntryViewSet` | `timetable-entry-detail` |
| config.urls | `api/timetable/^entries/(?P<pk>[^/.]+)/substitute/$` | POST (substitute) | `timetable.views.TimetableEntryViewSet` | `timetable-entry-substitute` |
| config.urls | `api/timetable/^entries/(?P<pk>[^/.]+)/substitute\.(?P<format>[a-z0-9]+)/?$` | POST (substitute) | `timetable.views.TimetableEntryViewSet` | `timetable-entry-substitute` |
| config.urls | `api/timetable/^substitutions/$` | GET (list), POST (create) | `timetable.views.TimetableSubstitutionViewSet` | `timetable-substitution-list` |
| config.urls | `api/timetable/^substitutions\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `timetable.views.TimetableSubstitutionViewSet` | `timetable-substitution-list` |
| config.urls | `api/timetable/^substitutions/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `timetable.views.TimetableSubstitutionViewSet` | `timetable-substitution-detail` |
| config.urls | `api/timetable/^substitutions/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `timetable.views.TimetableSubstitutionViewSet` | `timetable-substitution-detail` |
| config.urls | `api/timetable/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/timetable/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/examinations/students/<uuid:student_id>/results/` | GET, HEAD, OPTIONS | `examinations.views.StudentResultsView` | `student-exam-results` |
| config.urls | `api/examinations/students/<uuid:student_id>/report-card/` | GET, HEAD, OPTIONS | `examinations.views.StudentReportCardView` | `student-report-card` |
| config.urls | `api/examinations/students/<uuid:student_id>/transcript/` | GET, HEAD, OPTIONS | `examinations.views.StudentTranscriptView` | `student-transcript` |
| config.urls | `api/examinations/marks/<uuid:mark_id>/grace/` | OPTIONS, POST | `examinations.views.ExamMarkGraceView` | `exam-mark-grace` |
| config.urls | `api/examinations/settings/` | GET, HEAD, OPTIONS, PATCH | `examinations.views.ExaminationSettingsView` | `examination-settings` |
| config.urls | `api/examinations/duty-roster/` | GET, HEAD, OPTIONS | `examinations.allocation_views.DutyRosterView` | `exam-duty-roster` |
| config.urls | `api/examinations/my-duties/` | GET, HEAD, OPTIONS | `examinations.allocation_views.MyDutiesView` | `exam-my-duties` |
| config.urls | `api/examinations/admit-cards/` | GET, HEAD, OPTIONS | `examinations.allocation_views.AdmitCardsView` | `exam-admit-cards` |
| config.urls | `api/examinations/marks-progress/` | GET, HEAD, OPTIONS | `examinations.allocation_views.MarksProgressView` | `exam-marks-progress` |
| config.urls | `api/examinations/rank-list/` | GET, HEAD, OPTIONS | `examinations.allocation_views.RankListView` | `exam-rank-list` |
| config.urls | `api/examinations/supplementary/` | GET, HEAD, OPTIONS, POST | `examinations.allocation_views.SupplementaryView` | `exam-supplementary` |
| config.urls | `api/examinations/hall-attendance/` | GET, HEAD, OPTIONS, POST | `examinations.allocation_views.HallAttendanceView` | `exam-hall-attendance` |
| config.urls | `api/examinations/room-report/` | GET, HEAD, OPTIONS, POST | `examinations.allocation_views.RoomReportView` | `exam-room-report` |
| config.urls | `api/examinations/room-reports/` | GET, HEAD, OPTIONS | `examinations.allocation_views.RoomReportsOverviewView` | `exam-room-reports` |
| config.urls | `api/examinations/moderation/<uuid:schedule_id>/preview/` | OPTIONS, POST | `examinations.allocation_views.ModerationPreviewView` | `exam-moderation-preview` |
| config.urls | `api/examinations/moderation/<uuid:schedule_id>/apply/` | OPTIONS, POST | `examinations.allocation_views.ModerationApplyView` | `exam-moderation-apply` |
| config.urls | `api/examinations/analytics/` | GET, HEAD, OPTIONS | `examinations.allocation_views.AnalyticsView` | `exam-analytics` |
| config.urls | `api/examinations/analytics/compare/` | GET, HEAD, OPTIONS | `examinations.allocation_views.AnalyticsCompareView` | `exam-analytics-compare` |
| config.urls | `api/examinations/weak-students/` | GET, HEAD, OPTIONS | `examinations.allocation_views.WeakStudentsView` | `exam-weak-students` |
| config.urls | `api/examinations/my-exams/` | GET, HEAD, OPTIONS | `examinations.allocation_views.MyExamsView` | `exam-my-exams` |
| config.urls | `api/examinations/my-admit-card/` | GET, HEAD, OPTIONS | `examinations.allocation_views.MyAdmitCardView` | `exam-my-admit-card` |
| config.urls | `api/examinations/reports/below-passing/` | GET, HEAD, OPTIONS | `examinations.views.BelowPassingReportView` | `below-passing-report` |
| config.urls | `api/examinations/^types/$` | GET (list), POST (create) | `examinations.views.ExamTypeViewSet` | `exam-type-list` |
| config.urls | `api/examinations/^types\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.views.ExamTypeViewSet` | `exam-type-list` |
| config.urls | `api/examinations/^types/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.ExamTypeViewSet` | `exam-type-detail` |
| config.urls | `api/examinations/^types/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.ExamTypeViewSet` | `exam-type-detail` |
| config.urls | `api/examinations/^examinations/$` | GET (list), POST (create) | `examinations.views.ExaminationViewSet` | `examination-list` |
| config.urls | `api/examinations/^examinations\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.views.ExaminationViewSet` | `examination-list` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.ExaminationViewSet` | `examination-detail` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.ExaminationViewSet` | `examination-detail` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)/publish/$` | POST (publish) | `examinations.views.ExaminationViewSet` | `examination-publish` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)/publish\.(?P<format>[a-z0-9]+)/?$` | POST (publish) | `examinations.views.ExaminationViewSet` | `examination-publish` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)/publish-date-sheet/$` | POST (publish_date_sheet) | `examinations.views.ExaminationViewSet` | `examination-publish-date-sheet` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)/publish-date-sheet\.(?P<format>[a-z0-9]+)/?$` | POST (publish_date_sheet) | `examinations.views.ExaminationViewSet` | `examination-publish-date-sheet` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)/remind-marks/$` | POST (remind_marks) | `examinations.views.ExaminationViewSet` | `examination-remind-marks` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)/remind-marks\.(?P<format>[a-z0-9]+)/?$` | POST (remind_marks) | `examinations.views.ExaminationViewSet` | `examination-remind-marks` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)/request-publication/$` | POST (request_publication) | `examinations.views.ExaminationViewSet` | `examination-request-publication` |
| config.urls | `api/examinations/^examinations/(?P<pk>[^/.]+)/request-publication\.(?P<format>[a-z0-9]+)/?$` | POST (request_publication) | `examinations.views.ExaminationViewSet` | `examination-request-publication` |
| config.urls | `api/examinations/^schedules/$` | GET (list), POST (create) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-list` |
| config.urls | `api/examinations/^schedules\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-list` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-detail` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-detail` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/component-marks/$` | GET (component_marks), POST (component_marks) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-component-marks` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/component-marks\.(?P<format>[a-z0-9]+)/?$` | GET (component_marks), POST (component_marks) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-component-marks` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/components/$` | GET (components), POST (components) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-components` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/components\.(?P<format>[a-z0-9]+)/?$` | GET (components), POST (components) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-components` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/history/$` | GET (history) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-history` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/history\.(?P<format>[a-z0-9]+)/?$` | GET (history) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-history` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/lock/$` | POST (lock) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-lock` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/lock\.(?P<format>[a-z0-9]+)/?$` | POST (lock) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-lock` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/marks/$` | GET (marks), POST (marks) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-marks` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/marks\.(?P<format>[a-z0-9]+)/?$` | GET (marks), POST (marks) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-marks` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/marks-import/$` | POST (marks_import) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-marks-import` |
| config.urls | `api/examinations/^schedules/(?P<pk>[^/.]+)/marks-import\.(?P<format>[a-z0-9]+)/?$` | POST (marks_import) | `examinations.views.ExamScheduleViewSet` | `exam-schedule-marks-import` |
| config.urls | `api/examinations/^components/$` | GET (list), POST (create) | `examinations.views.ExamScheduleComponentViewSet` | `exam-schedule-component-list` |
| config.urls | `api/examinations/^components\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.views.ExamScheduleComponentViewSet` | `exam-schedule-component-list` |
| config.urls | `api/examinations/^components/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.ExamScheduleComponentViewSet` | `exam-schedule-component-detail` |
| config.urls | `api/examinations/^components/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.ExamScheduleComponentViewSet` | `exam-schedule-component-detail` |
| config.urls | `api/examinations/^term-weightages/$` | GET (list), POST (create) | `examinations.views.TermWeightageViewSet` | `term-weightage-list` |
| config.urls | `api/examinations/^term-weightages\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.views.TermWeightageViewSet` | `term-weightage-list` |
| config.urls | `api/examinations/^term-weightages/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.TermWeightageViewSet` | `term-weightage-detail` |
| config.urls | `api/examinations/^term-weightages/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.TermWeightageViewSet` | `term-weightage-detail` |
| config.urls | `api/examinations/^co-scholastic/activities/$` | GET (list), POST (create) | `examinations.views.CoScholasticActivityViewSet` | `coscholastic-activity-list` |
| config.urls | `api/examinations/^co-scholastic/activities\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.views.CoScholasticActivityViewSet` | `coscholastic-activity-list` |
| config.urls | `api/examinations/^co-scholastic/activities/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.CoScholasticActivityViewSet` | `coscholastic-activity-detail` |
| config.urls | `api/examinations/^co-scholastic/activities/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.CoScholasticActivityViewSet` | `coscholastic-activity-detail` |
| config.urls | `api/examinations/^co-scholastic/grades/$` | GET (list), POST (create) | `examinations.views.CoScholasticGradeViewSet` | `coscholastic-grade-list` |
| config.urls | `api/examinations/^co-scholastic/grades\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.views.CoScholasticGradeViewSet` | `coscholastic-grade-list` |
| config.urls | `api/examinations/^co-scholastic/grades/bulk/$` | POST (bulk_entry) | `examinations.views.CoScholasticGradeViewSet` | `coscholastic-grade-bulk-entry` |
| config.urls | `api/examinations/^co-scholastic/grades/bulk\.(?P<format>[a-z0-9]+)/?$` | POST (bulk_entry) | `examinations.views.CoScholasticGradeViewSet` | `coscholastic-grade-bulk-entry` |
| config.urls | `api/examinations/^co-scholastic/grades/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.CoScholasticGradeViewSet` | `coscholastic-grade-detail` |
| config.urls | `api/examinations/^co-scholastic/grades/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.CoScholasticGradeViewSet` | `coscholastic-grade-detail` |
| config.urls | `api/examinations/^grading/$` | GET (list), POST (create) | `examinations.views.GradeBoundaryViewSet` | `grade-boundary-list` |
| config.urls | `api/examinations/^grading\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.views.GradeBoundaryViewSet` | `grade-boundary-list` |
| config.urls | `api/examinations/^grading/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.GradeBoundaryViewSet` | `grade-boundary-detail` |
| config.urls | `api/examinations/^grading/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `examinations.views.GradeBoundaryViewSet` | `grade-boundary-detail` |
| config.urls | `api/examinations/^rechecks/$` | GET (list), POST (create) | `examinations.views.RecheckViewSet` | `exam-recheck-list` |
| config.urls | `api/examinations/^rechecks\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.views.RecheckViewSet` | `exam-recheck-list` |
| config.urls | `api/examinations/^rechecks/(?P<pk>[^/.]+)/collect-fee/$` | POST (collect_fee) | `examinations.views.RecheckViewSet` | `exam-recheck-collect-fee` |
| config.urls | `api/examinations/^rechecks/(?P<pk>[^/.]+)/collect-fee\.(?P<format>[a-z0-9]+)/?$` | POST (collect_fee) | `examinations.views.RecheckViewSet` | `exam-recheck-collect-fee` |
| config.urls | `api/examinations/^rechecks/(?P<pk>[^/.]+)/decide/$` | POST (decide) | `examinations.views.RecheckViewSet` | `exam-recheck-decide` |
| config.urls | `api/examinations/^rechecks/(?P<pk>[^/.]+)/decide\.(?P<format>[a-z0-9]+)/?$` | POST (decide) | `examinations.views.RecheckViewSet` | `exam-recheck-decide` |
| config.urls | `api/examinations/^rechecks/(?P<pk>[^/.]+)/refund-fee/$` | POST (refund_fee) | `examinations.views.RecheckViewSet` | `exam-recheck-refund-fee` |
| config.urls | `api/examinations/^rechecks/(?P<pk>[^/.]+)/refund-fee\.(?P<format>[a-z0-9]+)/?$` | POST (refund_fee) | `examinations.views.RecheckViewSet` | `exam-recheck-refund-fee` |
| config.urls | `api/examinations/^exam-sittings/$` | GET (list) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-list` |
| config.urls | `api/examinations/^exam-sittings\.(?P<format>[a-z0-9]+)/?$` | GET (list) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-list` |
| config.urls | `api/examinations/^exam-sittings/sync/$` | POST (sync) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-sync` |
| config.urls | `api/examinations/^exam-sittings/sync\.(?P<format>[a-z0-9]+)/?$` | POST (sync) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-sync` |
| config.urls | `api/examinations/^exam-sittings/(?P<pk>[^/.]+)/$` | GET (retrieve) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-detail` |
| config.urls | `api/examinations/^exam-sittings/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | GET (retrieve) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-detail` |
| config.urls | `api/examinations/^exam-sittings/(?P<pk>[^/.]+)/allocate-invigilators/$` | POST (allocate_invigilators) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-allocate-invigilators` |
| config.urls | `api/examinations/^exam-sittings/(?P<pk>[^/.]+)/allocate-invigilators\.(?P<format>[a-z0-9]+)/?$` | POST (allocate_invigilators) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-allocate-invigilators` |
| config.urls | `api/examinations/^exam-sittings/(?P<pk>[^/.]+)/allocate-rooms/$` | POST (allocate_rooms) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-allocate-rooms` |
| config.urls | `api/examinations/^exam-sittings/(?P<pk>[^/.]+)/allocate-rooms\.(?P<format>[a-z0-9]+)/?$` | POST (allocate_rooms) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-allocate-rooms` |
| config.urls | `api/examinations/^exam-sittings/(?P<pk>[^/.]+)/move-seat/$` | POST (move_seat) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-move-seat` |
| config.urls | `api/examinations/^exam-sittings/(?P<pk>[^/.]+)/move-seat\.(?P<format>[a-z0-9]+)/?$` | POST (move_seat) | `examinations.allocation_views.ExamSittingViewSet` | `exam-sitting-move-seat` |
| config.urls | `api/examinations/^exam-invigilations/(?P<pk>[^/.]+)/replace/$` | POST (replace) | `examinations.allocation_views.ExamInvigilationViewSet` | `exam-invigilation-replace` |
| config.urls | `api/examinations/^exam-invigilations/(?P<pk>[^/.]+)/replace\.(?P<format>[a-z0-9]+)/?$` | POST (replace) | `examinations.allocation_views.ExamInvigilationViewSet` | `exam-invigilation-replace` |
| config.urls | `api/examinations/^malpractice/$` | GET (list), POST (create) | `examinations.allocation_views.MalpracticeViewSet` | `exam-malpractice-list` |
| config.urls | `api/examinations/^malpractice\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `examinations.allocation_views.MalpracticeViewSet` | `exam-malpractice-list` |
| config.urls | `api/examinations/^malpractice/(?P<pk>[^/.]+)/$` | GET (retrieve), PATCH (partial_update) | `examinations.allocation_views.MalpracticeViewSet` | `exam-malpractice-detail` |
| config.urls | `api/examinations/^malpractice/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | GET (retrieve), PATCH (partial_update) | `examinations.allocation_views.MalpracticeViewSet` | `exam-malpractice-detail` |
| config.urls | `api/examinations/^malpractice/(?P<pk>[^/.]+)/decide/$` | POST (decide) | `examinations.allocation_views.MalpracticeViewSet` | `exam-malpractice-decide` |
| config.urls | `api/examinations/^malpractice/(?P<pk>[^/.]+)/decide\.(?P<format>[a-z0-9]+)/?$` | POST (decide) | `examinations.allocation_views.MalpracticeViewSet` | `exam-malpractice-decide` |
| config.urls | `api/examinations/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/examinations/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/parent-portal/me/` | GET, HEAD, OPTIONS | `parent_portal.views.ParentMeView` | `parent-portal-me` |
| config.urls | `api/parent-portal/children/` | GET, HEAD, OPTIONS | `parent_portal.views.LinkedChildrenView` | `parent-portal-children` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/attendance/` | GET, HEAD, OPTIONS | `parent_portal.views.ChildAttendanceView` | `parent-portal-child-attendance` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/timetable/` | GET, HEAD, OPTIONS | `parent_portal.views.ChildTimetableView` | `parent-portal-child-timetable` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/results/` | GET, HEAD, OPTIONS | `parent_portal.views.ChildResultsView` | `parent-portal-child-results` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/upcoming-exams/` | GET, HEAD, OPTIONS | `parent_portal.views.ChildUpcomingExamsView` | `parent-portal-child-upcoming-exams` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/exams/` | GET, HEAD, OPTIONS | `parent_portal.views.ChildExamsView` | `parent-portal-child-exams` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/admit-card/` | GET, HEAD, OPTIONS | `parent_portal.views.ChildAdmitCardView` | `parent-portal-child-admit-card` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/report-card/` | GET, HEAD, OPTIONS | `parent_portal.views.ChildReportCardView` | `parent-portal-child-report-card` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/transcript/` | GET, HEAD, OPTIONS | `parent_portal.views.ChildTranscriptView` | `parent-portal-child-transcript` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/fees/` | GET, HEAD, OPTIONS | `parent_portal.views.ChildFeesView` | `parent-portal-child-fees` |
| config.urls | `api/parent-portal/children/<uuid:student_id>/pay-fees/` | OPTIONS, POST | `parent_portal.views.ChildPayFeeView` | `parent-portal-child-pay-fees` |
| config.urls | `api/fees/pay-link/<str:token>/` | GET, HEAD, OPTIONS | `fees.paylink_views.PayLinkDetailView` | `fees-pay-link` |
| config.urls | `api/fees/pay-link/<str:token>/start/` | OPTIONS, POST | `fees.paylink_views.PayLinkStartView` | `fees-pay-link-start` |
| config.urls | `api/fees/gateways/` | GET, HEAD, OPTIONS | `fees.gateway_views.GatewayListView` | `payment-gateway-list` |
| config.urls | `api/fees/gateways/<str:gateway>/` | OPTIONS, PUT | `fees.gateway_views.GatewayDetailView` | `payment-gateway-detail` |
| config.urls | `api/fees/gateways/<str:gateway>/test/` | OPTIONS, POST | `fees.gateway_views.GatewayTestView` | `payment-gateway-test` |
| config.urls | `api/fees/online/gateways/` | GET, HEAD, OPTIONS | `fees.gateway_views.PayableGatewaysView` | `online-payment-gateways` |
| config.urls | `api/fees/online/webhook/razorpay/` | OPTIONS, POST | `fees.gateway_views.RazorpayWebhookView` | `online-payment-webhook-razorpay` |
| config.urls | `api/fees/online/initiate/` | OPTIONS, POST | `fees.views.OnlinePaymentInitiateView` | `online-payment-initiate` |
| config.urls | `api/fees/online/verify/` | GET, HEAD, OPTIONS, POST | `fees.views.OnlinePaymentVerifyView` | `online-payment-verify` |
| config.urls | `api/fees/online/callback/` | GET, HEAD, OPTIONS, POST | `fees.views.OnlinePaymentCallbackView` | `online-payment-callback` |
| config.urls | `api/fees/online/orders/` | GET, HEAD, OPTIONS | `fees.views.OnlinePaymentOrderListView` | `online-payment-order-list` |
| config.urls | `api/fees/online/orders/<uuid:order_id>/` | GET, HEAD, OPTIONS | `fees.views.OnlinePaymentOrderDetailView` | `online-payment-order-detail` |
| config.urls | `api/fees/online/orders/<uuid:order_id>/reconcile/` | OPTIONS, POST | `fees.views.OnlinePaymentOrderReconcileView` | `online-payment-order-reconcile` |
| config.urls | `api/fees/students/<uuid:student_id>/` | GET, HEAD, OPTIONS | `fees.views.StudentFeesView` | `student-fees` |
| config.urls | `api/fees/students/<uuid:student_id>/assign/` | OPTIONS, POST | `fees.views.AssignStudentFeeView` | `student-fee-assign` |
| config.urls | `api/fees/students/<uuid:student_id>/fees/<uuid:fee_id>/` | OPTIONS, PATCH | `fees.views.StudentFeeUpdateView` | `student-fee-update` |
| config.urls | `api/fees/students/<uuid:student_id>/cancel/<uuid:fee_id>/` | OPTIONS, POST | `fees.views.CancelStudentFeeView` | `student-fee-cancel` |
| config.urls | `api/fees/students/<uuid:student_id>/payments/` | GET, HEAD, OPTIONS | `fees.views.StudentPaymentsView` | `student-payments` |
| config.urls | `api/fees/payments/` | OPTIONS, POST | `fees.views.RecordPaymentView` | `record-payment` |
| config.urls | `api/fees/payments/<uuid:payment_id>/receipt/` | GET, HEAD, OPTIONS | `fees.views.PaymentReceiptView` | `payment-receipt` |
| config.urls | `api/fees/payments/<uuid:payment_id>/reverse/` | OPTIONS, POST | `fees.views.ReversePaymentView` | `payment-reverse` |
| config.urls | `api/fees/reports/outstanding/` | GET, HEAD, OPTIONS | `fees.views.OutstandingReportView` | `outstanding-report` |
| config.urls | `api/fees/reports/dues/` | GET, HEAD, OPTIONS | `fees.views.DuesByStudentView` | `dues-by-student` |
| config.urls | `api/fees/reports/follow-ups/` | GET, HEAD, OPTIONS | `fees.views.FollowUpDeskView` | `fee-follow-up-desk` |
| config.urls | `api/fees/reports/collection/` | GET, HEAD, OPTIONS | `fees.views.CollectionSummaryView` | `fee-collection-summary` |
| config.urls | `api/fees/students/<uuid:student_id>/calls/` | GET, HEAD, OPTIONS, POST | `fees.views.StudentCallsView` | `student-fee-calls` |
| config.urls | `api/fees/structures/<uuid:structure_id>/installments/` | GET, HEAD, OPTIONS, PUT | `fees.charging_views.InstallmentPlanView` | `fee-structure-installments` |
| config.urls | `api/fees/structures/<uuid:structure_id>/charge/` | GET, HEAD, OPTIONS, POST | `fees.charging_views.ChargeStructureView` | `fee-structure-charge` |
| config.urls | `api/fees/^heads/$` | GET (list), POST (create) | `fees.views.FeeHeadViewSet` | `fee-head-list` |
| config.urls | `api/fees/^heads\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `fees.views.FeeHeadViewSet` | `fee-head-list` |
| config.urls | `api/fees/^heads/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `fees.views.FeeHeadViewSet` | `fee-head-detail` |
| config.urls | `api/fees/^heads/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `fees.views.FeeHeadViewSet` | `fee-head-detail` |
| config.urls | `api/fees/^structures/$` | GET (list), POST (create) | `fees.views.FeeStructureViewSet` | `fee-structure-list` |
| config.urls | `api/fees/^structures\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `fees.views.FeeStructureViewSet` | `fee-structure-list` |
| config.urls | `api/fees/^structures/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `fees.views.FeeStructureViewSet` | `fee-structure-detail` |
| config.urls | `api/fees/^structures/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `fees.views.FeeStructureViewSet` | `fee-structure-detail` |
| config.urls | `api/fees/^concession-types/$` | GET (list), POST (create) | `fees.charging_views.ConcessionTypeViewSet` | `concession-type-list` |
| config.urls | `api/fees/^concession-types\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `fees.charging_views.ConcessionTypeViewSet` | `concession-type-list` |
| config.urls | `api/fees/^concession-types/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `fees.charging_views.ConcessionTypeViewSet` | `concession-type-detail` |
| config.urls | `api/fees/^concession-types/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `fees.charging_views.ConcessionTypeViewSet` | `concession-type-detail` |
| config.urls | `api/fees/^concessions/$` | GET (list), POST (create) | `fees.charging_views.StudentConcessionViewSet` | `student-concession-list` |
| config.urls | `api/fees/^concessions\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `fees.charging_views.StudentConcessionViewSet` | `student-concession-list` |
| config.urls | `api/fees/^concessions/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `fees.charging_views.StudentConcessionViewSet` | `student-concession-detail` |
| config.urls | `api/fees/^concessions/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `fees.charging_views.StudentConcessionViewSet` | `student-concession-detail` |
| config.urls | `api/fees/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/fees/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/notifications/` | GET, HEAD, OPTIONS | `notifications.views.NotificationListView` | `notification-list` |
| config.urls | `api/notifications/unread-count/` | GET, HEAD, OPTIONS | `notifications.views.UnreadCountView` | `notification-unread-count` |
| config.urls | `api/notifications/<uuid:notification_id>/read/` | OPTIONS, POST | `notifications.views.MarkNotificationReadView` | `notification-read` |
| config.urls | `api/notifications/mark-all-read/` | OPTIONS, POST | `notifications.views.MarkAllNotificationsReadView` | `notification-mark-all-read` |
| config.urls | `api/notifications/settings/` | GET, HEAD, OPTIONS, PATCH | `notifications.views.NotificationSettingsView` | `notification-settings` |
| config.urls | `api/notifications/alert-log/` | GET, HEAD, OPTIONS | `notifications.views.AlertLogListView` | `notification-alert-log` |
| config.urls | `api/notifications/push/key/` | GET, HEAD, OPTIONS | `notifications.push_views.PushKeyView` | `push-key` |
| config.urls | `api/notifications/push/` | DELETE, OPTIONS, POST | `notifications.push_views.PushSubscriptionView` | `push-subscription` |
| config.urls | `api/notifications/push/test/` | OPTIONS, POST | `notifications.push_views.PushTestView` | `push-test` |
| config.urls | `api/announcements/^$` | GET (list), POST (create) | `announcements.views.AnnouncementViewSet` | `announcement-list` |
| config.urls | `api/announcements/^mine/$` | GET (mine) | `announcements.views.AnnouncementViewSet` | `announcement-mine` |
| config.urls | `api/announcements/^mine/(?P<announcement_id>[0-9a-fA-F-]{36})/$` | GET (mine_detail) | `announcements.views.AnnouncementViewSet` | `announcement-mine-detail` |
| config.urls | `api/announcements/^(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `announcements.views.AnnouncementViewSet` | `announcement-detail` |
| config.urls | `api/announcements/^(?P<pk>[^/.]+)/archive/$` | POST (archive) | `announcements.views.AnnouncementViewSet` | `announcement-archive` |
| config.urls | `api/announcements/^(?P<pk>[^/.]+)/cancel/$` | POST (cancel) | `announcements.views.AnnouncementViewSet` | `announcement-cancel` |
| config.urls | `api/announcements/^(?P<pk>[^/.]+)/publish/$` | POST (publish) | `announcements.views.AnnouncementViewSet` | `announcement-publish` |
| config.urls | `api/announcements/^(?P<pk>[^/.]+)/recipients/$` | GET (recipients) | `announcements.views.AnnouncementViewSet` | `announcement-recipients` |
| config.urls | `api/announcements/^(?P<pk>[^/.]+)/schedule/$` | POST (schedule) | `announcements.views.AnnouncementViewSet` | `announcement-schedule` |
| config.urls | `api/certificates/settings/` | GET, HEAD, OPTIONS, PATCH | `certificates.views.CertificateSettingsView` | `certificate-settings` |
| config.urls | `api/certificates/verify/certificate/<str:verification_id>/` | GET, HEAD, OPTIONS | `certificates.views.PublicCertificateVerifyView` | `certificate-verify` |
| config.urls | `api/certificates/verify/id/<str:token>/` | GET, HEAD, OPTIONS | `certificates.views.PublicIdCardVerifyView` | `id-card-verify` |
| config.urls | `api/certificates/^id-cards/student/(?P<record_id>[0-9a-fA-F-]{36})/$` | GET, HEAD, OPTIONS | `certificates.views.StudentIdCardData` | `student-id-card` |
| config.urls | `api/certificates/^id-cards/student/(?P<record_id>[0-9a-fA-F-]{36})/pdf/$` | GET, HEAD, OPTIONS | `certificates.views.StudentIdCardPdf` | `student-id-card-pdf` |
| config.urls | `api/certificates/^id-cards/student/(?P<record_id>[0-9a-fA-F-]{36})/rotate/$` | OPTIONS, POST | `certificates.views.StudentIdCardRotate` | `student-id-card-rotate` |
| config.urls | `api/certificates/^id-cards/staff/(?P<record_id>[0-9a-fA-F-]{36})/rotate/$` | OPTIONS, POST | `certificates.views.StaffIdCardRotate` | `staff-id-card-rotate` |
| config.urls | `api/certificates/^id-cards/staff/(?P<record_id>[0-9a-fA-F-]{36})/$` | GET, HEAD, OPTIONS | `certificates.views.StaffIdCardData` | `staff-id-card` |
| config.urls | `api/certificates/^id-cards/staff/(?P<record_id>[0-9a-fA-F-]{36})/pdf/$` | GET, HEAD, OPTIONS | `certificates.views.StaffIdCardPdf` | `staff-id-card-pdf` |
| config.urls | `api/certificates/^$` | GET (list), POST (create) | `certificates.views.CertificateViewSet` | `certificate-list` |
| config.urls | `api/certificates/^(?P<pk>[^/.]+)/$` | GET (retrieve) | `certificates.views.CertificateViewSet` | `certificate-detail` |
| config.urls | `api/certificates/^(?P<pk>[^/.]+)/cancel/$` | POST (cancel) | `certificates.views.CertificateViewSet` | `certificate-cancel` |
| config.urls | `api/certificates/^(?P<pk>[^/.]+)/pdf/$` | GET (download_pdf) | `certificates.views.CertificateViewSet` | `certificate-download-pdf` |
| config.urls | `api/certificates/^(?P<pk>[^/.]+)/reissue/$` | POST (reissue) | `certificates.views.CertificateViewSet` | `certificate-reissue` |
| config.urls | `api/inventory/^categories/$` | GET (list), POST (create) | `inventory.views.ItemCategoryViewSet` | `inventory-category-list` |
| config.urls | `api/inventory/^categories/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `inventory.views.ItemCategoryViewSet` | `inventory-category-detail` |
| config.urls | `api/inventory/^locations/$` | GET (list), POST (create) | `inventory.views.StockLocationViewSet` | `inventory-location-list` |
| config.urls | `api/inventory/^locations/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `inventory.views.StockLocationViewSet` | `inventory-location-detail` |
| config.urls | `api/inventory/^items/$` | GET (list), POST (create) | `inventory.views.ItemViewSet` | `inventory-item-list` |
| config.urls | `api/inventory/^items/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `inventory.views.ItemViewSet` | `inventory-item-detail` |
| config.urls | `api/inventory/^stock/$` | GET (list) | `inventory.views.StockLevelViewSet` | `inventory-stock-list` |
| config.urls | `api/inventory/^stock/(?P<pk>[^/.]+)/$` | GET (retrieve) | `inventory.views.StockLevelViewSet` | `inventory-stock-detail` |
| config.urls | `api/inventory/^suppliers/$` | GET (list), POST (create) | `inventory.views.SupplierViewSet` | `inventory-supplier-list` |
| config.urls | `api/inventory/^suppliers/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `inventory.views.SupplierViewSet` | `inventory-supplier-detail` |
| config.urls | `api/inventory/^purchases/$` | GET (list), POST (create) | `inventory.views.PurchaseViewSet` | `inventory-purchase-list` |
| config.urls | `api/inventory/^purchases/(?P<pk>[^/.]+)/$` | GET (retrieve) | `inventory.views.PurchaseViewSet` | `inventory-purchase-detail` |
| config.urls | `api/inventory/^purchases/(?P<pk>[^/.]+)/cancel/$` | POST (cancel) | `inventory.views.PurchaseViewSet` | `inventory-purchase-cancel` |
| config.urls | `api/inventory/^asset-categories/$` | GET (list), POST (create) | `inventory.views.AssetCategoryViewSet` | `inventory-asset-category-list` |
| config.urls | `api/inventory/^asset-categories/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `inventory.views.AssetCategoryViewSet` | `inventory-asset-category-detail` |
| config.urls | `api/inventory/^assets/$` | GET (list), POST (create) | `inventory.views.AssetViewSet` | `inventory-asset-list` |
| config.urls | `api/inventory/^assets/summary/$` | GET (summary) | `inventory.views.AssetViewSet` | `inventory-asset-summary` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/$` | GET (retrieve), PATCH (partial_update), PUT (update) | `inventory.views.AssetViewSet` | `inventory-asset-detail` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/assign/$` | POST (assign) | `inventory.views.AssetViewSet` | `inventory-asset-assign` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/assignments/$` | GET (assignments) | `inventory.views.AssetViewSet` | `inventory-asset-assignments` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/complete-repair/$` | POST (complete_repair) | `inventory.views.AssetViewSet` | `inventory-asset-complete-repair` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/dispose/$` | POST (dispose) | `inventory.views.AssetViewSet` | `inventory-asset-dispose` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/found/$` | POST (found) | `inventory.views.AssetViewSet` | `inventory-asset-found` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/history/$` | GET (history) | `inventory.views.AssetViewSet` | `inventory-asset-history` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/lost/$` | POST (lost) | `inventory.views.AssetViewSet` | `inventory-asset-lost` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/maintenance/$` | GET (maintenance) | `inventory.views.AssetViewSet` | `inventory-asset-maintenance` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/move/$` | POST (move) | `inventory.views.AssetViewSet` | `inventory-asset-move` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/repair/$` | POST (repair) | `inventory.views.AssetViewSet` | `inventory-asset-repair` |
| config.urls | `api/inventory/^assets/(?P<pk>[^/.]+)/return/$` | POST (return_asset) | `inventory.views.AssetViewSet` | `inventory-asset-return-asset` |
| config.urls | `api/inventory/^movements/$` | GET (list) | `inventory.views.StockMovementViewSet` | `inventory-movement-list` |
| config.urls | `api/inventory/^movements/adjust/$` | POST (adjust) | `inventory.views.StockMovementViewSet` | `inventory-movement-adjust` |
| config.urls | `api/inventory/^movements/issue/$` | POST (issue) | `inventory.views.StockMovementViewSet` | `inventory-movement-issue` |
| config.urls | `api/inventory/^movements/receive/$` | POST (receive) | `inventory.views.StockMovementViewSet` | `inventory-movement-receive` |
| config.urls | `api/inventory/^movements/return/$` | POST (return_stock) | `inventory.views.StockMovementViewSet` | `inventory-movement-return-stock` |
| config.urls | `api/inventory/^movements/transfer/$` | POST (transfer) | `inventory.views.StockMovementViewSet` | `inventory-movement-transfer` |
| config.urls | `api/inventory/^movements/write-off/$` | POST (write_off) | `inventory.views.StockMovementViewSet` | `inventory-movement-write-off` |
| config.urls | `api/inventory/^movements/(?P<pk>[^/.]+)/$` | GET (retrieve) | `inventory.views.StockMovementViewSet` | `inventory-movement-detail` |
| config.urls | `api/inventory/^movements/(?P<pk>[^/.]+)/reverse/$` | POST (reverse) | `inventory.views.StockMovementViewSet` | `inventory-movement-reverse` |
| config.urls | `api/payroll/settings/` | GET, HEAD, OPTIONS, PATCH | `payroll.views.PayrollSettingsView` | `payroll-settings` |
| config.urls | `api/payroll/^components/$` | GET (list), POST (create) | `payroll.views.SalaryComponentViewSet` | `payroll-component-list` |
| config.urls | `api/payroll/^components/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `payroll.views.SalaryComponentViewSet` | `payroll-component-detail` |
| config.urls | `api/payroll/^salaries/$` | GET (list), POST (create) | `payroll.views.StaffSalaryViewSet` | `payroll-salary-list` |
| config.urls | `api/payroll/^salaries/history/$` | GET (history) | `payroll.views.StaffSalaryViewSet` | `payroll-salary-history` |
| config.urls | `api/payroll/^salaries/structure/$` | GET (structure) | `payroll.views.StaffSalaryViewSet` | `payroll-salary-structure` |
| config.urls | `api/payroll/^staff-components/$` | GET (list), POST (create) | `payroll.views.StaffSalaryComponentViewSet` | `payroll-staff-component-list` |
| config.urls | `api/payroll/^staff-components/(?P<pk>[^/.]+)/end/$` | POST (end) | `payroll.views.StaffSalaryComponentViewSet` | `payroll-staff-component-end` |
| config.urls | `api/payroll/^runs/$` | GET (list), POST (create) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-list` |
| config.urls | `api/payroll/^runs/(?P<pk>[^/.]+)/$` | GET (retrieve) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-detail` |
| config.urls | `api/payroll/^runs/(?P<pk>[^/.]+)/adjustments/$` | GET (adjustments) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-adjustments` |
| config.urls | `api/payroll/^runs/(?P<pk>[^/.]+)/approve/$` | POST (approve) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-approve` |
| config.urls | `api/payroll/^runs/(?P<pk>[^/.]+)/calculate/$` | POST (calculate) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-calculate` |
| config.urls | `api/payroll/^runs/(?P<pk>[^/.]+)/cancel/$` | POST (cancel) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-cancel` |
| config.urls | `api/payroll/^runs/(?P<pk>[^/.]+)/export/$` | GET (export) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-export` |
| config.urls | `api/payroll/^runs/(?P<pk>[^/.]+)/pay/$` | POST (pay) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-pay` |
| config.urls | `api/payroll/^runs/(?P<pk>[^/.]+)/payslips/$` | GET (payslips) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-payslips` |
| config.urls | `api/payroll/^runs/(?P<pk>[^/.]+)/summary/$` | GET (summary) | `payroll.run_views.PayrollRunViewSet` | `payroll-run-summary` |
| config.urls | `api/payroll/^payslips/$` | GET (list) | `payroll.run_views.PayslipViewSet` | `payroll-payslip-list` |
| config.urls | `api/payroll/^payslips/(?P<pk>[^/.]+)/$` | GET (retrieve) | `payroll.run_views.PayslipViewSet` | `payroll-payslip-detail` |
| config.urls | `api/payroll/^payslips/(?P<pk>[^/.]+)/pdf/$` | GET (pdf) | `payroll.run_views.PayslipViewSet` | `payroll-payslip-pdf` |
| config.urls | `api/payroll/^my-payslips/$` | GET (list) | `payroll.my_views.MyPayslipViewSet` | `payroll-my-payslip-list` |
| config.urls | `api/payroll/^my-payslips/(?P<pk>[^/.]+)/$` | GET (retrieve) | `payroll.my_views.MyPayslipViewSet` | `payroll-my-payslip-detail` |
| config.urls | `api/payroll/^my-payslips/(?P<pk>[^/.]+)/pdf/$` | GET (pdf) | `payroll.my_views.MyPayslipViewSet` | `payroll-my-payslip-pdf` |
| config.urls | `api/payroll/^adjustments/$` | POST (create) | `payroll.run_views.PayrollAdjustmentViewSet` | `payroll-adjustment-list` |
| config.urls | `api/payroll/^adjustments/(?P<pk>[^/.]+)/$` | DELETE (destroy) | `payroll.run_views.PayrollAdjustmentViewSet` | `payroll-adjustment-detail` |
| config.urls | `api/transport/expiring/` | GET, HEAD, OPTIONS | `transport.views.ExpiringDocumentsView` | `transport-expiring` |
| config.urls | `api/transport/^vehicles/$` | GET (list), POST (create) | `transport.views.VehicleViewSet` | `transport-vehicle-list` |
| config.urls | `api/transport/^vehicles/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `transport.views.VehicleViewSet` | `transport-vehicle-detail` |
| config.urls | `api/transport/^drivers/$` | GET (list), POST (create) | `transport.views.DriverViewSet` | `transport-driver-list` |
| config.urls | `api/transport/^drivers/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `transport.views.DriverViewSet` | `transport-driver-detail` |
| config.urls | `api/transport/^routes/$` | GET (list), POST (create) | `transport.views.RouteViewSet` | `transport-route-list` |
| config.urls | `api/transport/^routes/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `transport.views.RouteViewSet` | `transport-route-detail` |
| config.urls | `api/transport/^routes/(?P<pk>[^/.]+)/students/$` | GET (students) | `transport.views.RouteViewSet` | `transport-route-students` |
| config.urls | `api/transport/^stops/$` | GET (list), POST (create) | `transport.views.RouteStopViewSet` | `transport-stop-list` |
| config.urls | `api/transport/^stops/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `transport.views.RouteStopViewSet` | `transport-stop-detail` |
| config.urls | `api/transport/^seats/$` | GET (list), POST (create) | `transport.views.StudentTransportViewSet` | `transport-seat-list` |
| config.urls | `api/transport/^seats/(?P<pk>[^/.]+)/$` | GET (retrieve) | `transport.views.StudentTransportViewSet` | `transport-seat-detail` |
| config.urls | `api/transport/^seats/(?P<pk>[^/.]+)/end/$` | POST (end) | `transport.views.StudentTransportViewSet` | `transport-seat-end` |
| config.urls | `api/transport/^bills/$` | GET (list) | `transport.views.TransportBillViewSet` | `transport-bill-list` |
| config.urls | `api/transport/^bills/run/$` | POST (run) | `transport.views.TransportBillViewSet` | `transport-bill-run` |
| config.urls | `api/health-records/students/<uuid:student_id>/` | GET, HEAD, OPTIONS, PUT | `health.views.StudentHealthView` | `student-health` |
| config.urls | `api/health-records/students/<uuid:student_id>/incidents/` | OPTIONS, POST | `health.views.StudentIncidentsView` | `student-health-incidents` |
| config.urls | `api/health-records/incidents/` | GET, HEAD, OPTIONS | `health.views.IncidentLogView` | `health-incident-log` |
| config.urls | `api/health-records/incidents/<uuid:incident_id>/` | OPTIONS, PATCH | `health.views.IncidentDetailView` | `health-incident-detail` |
| config.urls | `api/health-records/alerts/` | GET, HEAD, OPTIONS | `health.views.HealthAlertsView` | `health-alerts` |
| config.urls | `api/hostel/allocations/` | OPTIONS, POST | `hostel.views.AllocateView` | `hostel-allocate` |
| config.urls | `api/hostel/allocations/<uuid:allocation_id>/vacate/` | OPTIONS, POST | `hostel.views.VacateView` | `hostel-vacate` |
| config.urls | `api/hostel/students/<uuid:student_id>/` | GET, HEAD, OPTIONS | `hostel.views.StudentHostelView` | `hostel-student` |
| config.urls | `api/hostel/^hostels/$` | GET (list), POST (create) | `hostel.views.HostelViewSet` | `hostel-list` |
| config.urls | `api/hostel/^hostels\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `hostel.views.HostelViewSet` | `hostel-list` |
| config.urls | `api/hostel/^hostels/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `hostel.views.HostelViewSet` | `hostel-detail` |
| config.urls | `api/hostel/^hostels/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `hostel.views.HostelViewSet` | `hostel-detail` |
| config.urls | `api/hostel/^hostels/(?P<pk>[^/.]+)/charge/$` | GET (charge), POST (charge) | `hostel.views.HostelViewSet` | `hostel-charge` |
| config.urls | `api/hostel/^hostels/(?P<pk>[^/.]+)/charge\.(?P<format>[a-z0-9]+)/?$` | GET (charge), POST (charge) | `hostel.views.HostelViewSet` | `hostel-charge` |
| config.urls | `api/hostel/^rooms/$` | GET (list), POST (create) | `hostel.views.RoomViewSet` | `hostel-room-list` |
| config.urls | `api/hostel/^rooms\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `hostel.views.RoomViewSet` | `hostel-room-list` |
| config.urls | `api/hostel/^rooms/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `hostel.views.RoomViewSet` | `hostel-room-detail` |
| config.urls | `api/hostel/^rooms/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `hostel.views.RoomViewSet` | `hostel-room-detail` |
| config.urls | `api/hostel/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/hostel/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/library/settings/` | GET, HEAD, OPTIONS, PATCH | `library.views.LibrarySettingsView` | `library-settings` |
| config.urls | `api/library/summary/` | GET, HEAD, OPTIONS | `library.views.LibrarySummaryView` | `library-summary` |
| config.urls | `api/library/^categories/$` | GET (list), POST (create) | `library.views.BookCategoryViewSet` | `library-category-list` |
| config.urls | `api/library/^categories/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `library.views.BookCategoryViewSet` | `library-category-detail` |
| config.urls | `api/library/^books/$` | GET (list), POST (create) | `library.views.BookViewSet` | `library-book-list` |
| config.urls | `api/library/^books/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `library.views.BookViewSet` | `library-book-detail` |
| config.urls | `api/library/^copies/$` | GET (list), POST (create) | `library.views.BookCopyViewSet` | `library-copy-list` |
| config.urls | `api/library/^copies/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `library.views.BookCopyViewSet` | `library-copy-detail` |
| config.urls | `api/library/^loans/$` | GET (list), POST (create) | `library.views.LoanViewSet` | `library-loan-list` |
| config.urls | `api/library/^loans/(?P<pk>[^/.]+)/$` | GET (retrieve) | `library.views.LoanViewSet` | `library-loan-detail` |
| config.urls | `api/library/^loans/(?P<pk>[^/.]+)/lost/$` | POST (lost) | `library.views.LoanViewSet` | `library-loan-lost` |
| config.urls | `api/library/^loans/(?P<pk>[^/.]+)/renew/$` | POST (renew) | `library.views.LoanViewSet` | `library-loan-renew` |
| config.urls | `api/library/^loans/(?P<pk>[^/.]+)/return/$` | POST (return_book) | `library.views.LoanViewSet` | `library-loan-return-book` |
| config.urls | `api/library/^fines/$` | GET (list) | `library.views.FineViewSet` | `library-fine-list` |
| config.urls | `api/library/^fines/(?P<pk>[^/.]+)/$` | GET (retrieve) | `library.views.FineViewSet` | `library-fine-detail` |
| config.urls | `api/library/^fines/(?P<pk>[^/.]+)/bill/$` | POST (bill) | `library.views.FineViewSet` | `library-fine-bill` |
| config.urls | `api/library/^fines/(?P<pk>[^/.]+)/collect/$` | POST (collect) | `library.views.FineViewSet` | `library-fine-collect` |
| config.urls | `api/library/^fines/(?P<pk>[^/.]+)/waive/$` | POST (waive) | `library.views.FineViewSet` | `library-fine-waive` |
| config.urls | `api/question-bank/my-scope/` | GET, HEAD, OPTIONS | `question_bank.views.MyScopeView` | `qb-my-scope` |
| config.urls | `api/question-bank/^chapters/$` | GET (list), POST (create) | `question_bank.views.ChapterViewSet` | `qb-chapter-list` |
| config.urls | `api/question-bank/^chapters/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `question_bank.views.ChapterViewSet` | `qb-chapter-detail` |
| config.urls | `api/question-bank/^topics/$` | GET (list), POST (create) | `question_bank.views.TopicViewSet` | `qb-topic-list` |
| config.urls | `api/question-bank/^topics/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `question_bank.views.TopicViewSet` | `qb-topic-detail` |
| config.urls | `api/question-bank/^reviewers/$` | GET (list), POST (create) | `question_bank.views.SubjectReviewerViewSet` | `qb-reviewer-list` |
| config.urls | `api/question-bank/^reviewers/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `question_bank.views.SubjectReviewerViewSet` | `qb-reviewer-detail` |
| config.urls | `api/question-bank/^questions/$` | GET (list), POST (create) | `question_bank.views.QuestionViewSet` | `qb-question-list` |
| config.urls | `api/question-bank/^questions/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update) | `question_bank.views.QuestionViewSet` | `qb-question-detail` |
| config.urls | `api/question-bank/^questions/(?P<pk>[^/.]+)/archive/$` | POST (archive) | `question_bank.views.QuestionViewSet` | `qb-question-archive` |
| config.urls | `api/question-bank/^questions/(?P<pk>[^/.]+)/history/$` | GET (history) | `question_bank.views.QuestionViewSet` | `qb-question-history` |
| config.urls | `api/question-bank/^questions/(?P<pk>[^/.]+)/review/$` | POST (review) | `question_bank.views.QuestionViewSet` | `qb-question-review` |
| config.urls | `api/question-bank/^questions/(?P<pk>[^/.]+)/submit/$` | POST (submit) | `question_bank.views.QuestionViewSet` | `qb-question-submit` |
| config.urls | `api/question-bank/^papers/$` | GET (list), POST (create) | `question_bank.paper_views.PaperViewSet` | `qb-paper-list` |
| config.urls | `api/question-bank/^papers/choices/$` | GET (choices) | `question_bank.paper_views.PaperViewSet` | `qb-paper-choices` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `question_bank.paper_views.PaperViewSet` | `qb-paper-detail` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/access-log/$` | GET (access_log) | `question_bank.paper_views.PaperViewSet` | `qb-paper-access-log` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/questions/$` | POST (add_question) | `question_bank.paper_views.PaperViewSet` | `qb-paper-add-question` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/answer-key/$` | GET (answer_key) | `question_bank.paper_views.PaperViewSet` | `qb-paper-answer-key` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/approve/$` | POST (approve) | `question_bank.paper_views.PaperViewSet` | `qb-paper-approve` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/autofill/$` | POST (autofill) | `question_bank.paper_views.PaperViewSet` | `qb-paper-autofill` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/candidates/$` | GET (candidates) | `question_bank.paper_views.PaperViewSet` | `qb-paper-candidates` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/printable/$` | GET (printable) | `question_bank.paper_views.PaperViewSet` | `qb-paper-printable` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/release/$` | POST (release) | `question_bank.paper_views.PaperViewSet` | `qb-paper-release` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/questions/(?P<item_id>[^/.]+)/$` | DELETE (remove_question) | `question_bank.paper_views.PaperViewSet` | `qb-paper-remove-question` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/schedule/$` | POST (schedule) | `question_bank.paper_views.PaperViewSet` | `qb-paper-schedule` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/send-back/$` | POST (send_back) | `question_bank.paper_views.PaperViewSet` | `qb-paper-send-back` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/submit/$` | POST (submit) | `question_bank.paper_views.PaperViewSet` | `qb-paper-submit` |
| config.urls | `api/question-bank/^papers/(?P<pk>[^/.]+)/withdraw/$` | POST (withdraw) | `question_bank.paper_views.PaperViewSet` | `qb-paper-withdraw` |
| config.urls | `api/question-bank/^paper-sections/$` | POST (create) | `question_bank.paper_views.PaperSectionViewSet` | `qb-paper-section-list` |
| config.urls | `api/question-bank/^paper-sections/(?P<pk>[^/.]+)/$` | DELETE (destroy), PATCH (partial_update), PUT (update) | `question_bank.paper_views.PaperSectionViewSet` | `qb-paper-section-detail` |
| config.urls | `api/question-bank/^blueprint-rules/$` | POST (create) | `question_bank.paper_views.BlueprintRuleViewSet` | `qb-blueprint-rule-list` |
| config.urls | `api/question-bank/^blueprint-rules/(?P<pk>[^/.]+)/$` | DELETE (destroy) | `question_bank.paper_views.BlueprintRuleViewSet` | `qb-blueprint-rule-detail` |
| config.urls | `api/dashboard/summary/` | GET, HEAD, OPTIONS | `dashboard.views.DashboardSummaryView` | `dashboard-summary` |
| config.urls | `api/audit-logs/^$` | GET (list) | `core.views.AuditLogViewSet` | `audit-log-list` |
| config.urls | `api/audit-logs/^\.(?P<format>[a-z0-9]+)/?$` | GET (list) | `core.views.AuditLogViewSet` | `audit-log-list` |
| config.urls | `api/audit-logs/^metadata/$` | GET (metadata) | `core.views.AuditLogViewSet` | `audit-log-metadata` |
| config.urls | `api/audit-logs/^metadata\.(?P<format>[a-z0-9]+)/?$` | GET (metadata) | `core.views.AuditLogViewSet` | `audit-log-metadata` |
| config.urls | `api/audit-logs/^(?P<pk>[^/.]+)/$` | GET (retrieve) | `core.views.AuditLogViewSet` | `audit-log-detail` |
| config.urls | `api/audit-logs/^(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | GET (retrieve) | `core.views.AuditLogViewSet` | `audit-log-detail` |
| config.urls | `api/audit-logs/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/audit-logs/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/calendar-events/^$` | GET (list), POST (create) | `academics.views.CalendarEventViewSet` | `calendar-events-root-list` |
| config.urls | `api/calendar-events/^\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `academics.views.CalendarEventViewSet` | `calendar-events-root-list` |
| config.urls | `api/calendar-events/^holidays/$` | GET (holidays) | `academics.views.CalendarEventViewSet` | `calendar-events-root-holidays` |
| config.urls | `api/calendar-events/^holidays\.(?P<format>[a-z0-9]+)/?$` | GET (holidays) | `academics.views.CalendarEventViewSet` | `calendar-events-root-holidays` |
| config.urls | `api/calendar-events/^upcoming/$` | GET (upcoming) | `academics.views.CalendarEventViewSet` | `calendar-events-root-upcoming` |
| config.urls | `api/calendar-events/^upcoming\.(?P<format>[a-z0-9]+)/?$` | GET (upcoming) | `academics.views.CalendarEventViewSet` | `calendar-events-root-upcoming` |
| config.urls | `api/calendar-events/^(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.CalendarEventViewSet` | `calendar-events-root-detail` |
| config.urls | `api/calendar-events/^(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `academics.views.CalendarEventViewSet` | `calendar-events-root-detail` |
| config.urls | `api/calendar-events/^(?P<pk>[^/.]+)/cancel/$` | POST (cancel) | `academics.views.CalendarEventViewSet` | `calendar-events-root-cancel` |
| config.urls | `api/calendar-events/^(?P<pk>[^/.]+)/cancel\.(?P<format>[a-z0-9]+)/?$` | POST (cancel) | `academics.views.CalendarEventViewSet` | `calendar-events-root-cancel` |
| config.urls | `api/calendar-events/^(?P<pk>[^/.]+)/publish/$` | POST (publish) | `academics.views.CalendarEventViewSet` | `calendar-events-root-publish` |
| config.urls | `api/calendar-events/^(?P<pk>[^/.]+)/publish\.(?P<format>[a-z0-9]+)/?$` | POST (publish) | `academics.views.CalendarEventViewSet` | `calendar-events-root-publish` |
| config.urls | `api/calendar-events/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/calendar-events/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/admissions/public/info/` | GET, HEAD, OPTIONS | `students.admissions_views.PublicAdmissionsInfoView` | `public-admissions-info` |
| config.urls | `api/admissions/public/enquiries/` | OPTIONS, POST | `students.admissions_views.PublicAdmissionEnquiryCreateView` | `public-admissions-enquiry-create` |
| config.urls | `api/admissions/public/applications/` | OPTIONS, POST | `students.admissions_views.PublicAdmissionApplicationCreateView` | `public-admissions-application-create` |
| config.urls | `api/admissions/public/applications/<str:application_number>/status/` | GET, HEAD, OPTIONS | `students.admissions_views.PublicApplicationStatusView` | `public-admissions-application-status` |
| config.urls | `api/admissions/public/applications/<str:application_number>/documents/` | OPTIONS, POST | `students.admissions_views.PublicAdmissionDocumentUploadView` | `public-admissions-document-upload` |
| config.urls | `api/admissions/public/applications/<str:application_number>/documents/<uuid:document_id>/download/` | GET, HEAD, OPTIONS | `students.admissions_views.PublicAdmissionDocumentDownloadView` | `public-admissions-document-download` |
| config.urls | `api/admissions/public/applications/<str:application_number>/rotate-token/` | OPTIONS, POST | `students.admissions_views.PublicApplicationTokenRotateView` | `public-admissions-token-rotate` |
| config.urls | `api/admissions/dashboard/` | GET, HEAD, OPTIONS | `students.admissions_views.AdmissionDashboardStatsView` | `admissions-dashboard-stats` |
| config.urls | `api/admissions/seats/` | GET, HEAD, OPTIONS, PUT | `students.admissions_views.AdmissionSeatsView` | `admissions-seats` |
| config.urls | `api/admissions/report/` | GET, HEAD, OPTIONS | `students.admissions_views.AdmissionReportView` | `admissions-report` |
| config.urls | `api/admissions/required-documents/` | GET, HEAD, OPTIONS, PUT | `students.admissions_views.RequiredDocumentsView` | `admissions-required-documents` |
| config.urls | `api/admissions/enquiries/` | GET, HEAD, OPTIONS, POST | `students.admissions_views.AdmissionEnquiryListView` | `admissions-enquiry-list` |
| config.urls | `api/admissions/enquiries/follow-ups/` | GET, HEAD, OPTIONS | `students.admissions_views.FollowUpDeskView` | `admissions-followup-desk` |
| config.urls | `api/admissions/enquiries/<uuid:pk>/follow-up/` | OPTIONS, POST | `students.admissions_views.FollowUpRecordView` | `admissions-followup-record` |
| config.urls | `api/admissions/enquiries/<uuid:pk>/` | DELETE, GET, HEAD, OPTIONS, PATCH | `students.admissions_views.AdmissionEnquiryDetailView` | `admissions-enquiry-detail` |
| config.urls | `api/admissions/enquiries/<uuid:pk>/convert/` | OPTIONS, POST | `students.admissions_views.AdmissionEnquiryConvertView` | `admissions-enquiry-convert` |
| config.urls | `api/admissions/applications/` | GET, HEAD, OPTIONS, POST | `students.admissions_views.AdmissionApplicationListView` | `admissions-application-list` |
| config.urls | `api/admissions/applications/<uuid:pk>/` | GET, HEAD, OPTIONS, PATCH | `students.admissions_views.AdmissionApplicationDetailView` | `admissions-application-detail` |
| config.urls | `api/admissions/applications/<uuid:pk>/rotate-token/` | OPTIONS, POST | `students.admissions_views.AdmissionApplicationTokenRotateView` | `admissions-token-rotate` |
| config.urls | `api/admissions/applications/<uuid:pk>/revoke-token/` | OPTIONS, POST | `students.admissions_views.AdmissionApplicationTokenRevokeView` | `admissions-token-revoke` |
| config.urls | `api/admissions/applications/<uuid:pk>/status/` | OPTIONS, POST | `students.admissions_views.AdmissionApplicationStatusView` | `admissions-application-status` |
| config.urls | `api/admissions/applications/<uuid:pk>/assign/` | OPTIONS, POST | `students.admissions_views.AdmissionApplicationAssignView` | `admissions-application-assign` |
| config.urls | `api/admissions/applications/<uuid:pk>/decide/` | OPTIONS, POST | `students.admissions_views.AdmissionApplicationDecisionView` | `admissions-application-decision` |
| config.urls | `api/admissions/applications/<uuid:pk>/decision-notice/` | OPTIONS, POST | `students.admissions_views.AdmissionDecisionNoticeView` | `admissions-decision-notice` |
| config.urls | `api/admissions/applications/<uuid:pk>/enroll/` | OPTIONS, POST | `students.admissions_views.AdmissionApplicationEnrollView` | `admissions-application-enroll` |
| config.urls | `api/admissions/applications/<uuid:pk>/documents/` | OPTIONS, POST | `students.admissions_views.AdmissionDocumentUploadView` | `admissions-document-upload` |
| config.urls | `api/admissions/applications/<uuid:pk>/interviews/` | OPTIONS, POST | `students.admissions_views.AdmissionInterviewListCreateView` | `admissions-interview-create` |
| config.urls | `api/admissions/documents/<uuid:pk>/verify/` | OPTIONS, POST | `students.admissions_views.AdmissionDocumentVerifyView` | `admissions-document-verify` |
| config.urls | `api/admissions/documents/<uuid:pk>/reject/` | OPTIONS, POST | `students.admissions_views.AdmissionDocumentRejectView` | `admissions-document-reject` |
| config.urls | `api/admissions/documents/<uuid:pk>/download/` | GET, HEAD, OPTIONS | `students.admissions_views.AdmissionDocumentDownloadView` | `admissions-document-download` |
| config.urls | `api/admissions/interviews/<uuid:pk>/` | OPTIONS, PATCH | `students.admissions_views.AdmissionInterviewDetailView` | `admissions-interview-detail` |
| config.urls | `api/expenses/cashbook/day-book/` | GET, HEAD, OPTIONS | `expenses.views.CashbookDayBookView` | `cashbook-day-book` |
| config.urls | `api/expenses/reports/summary/` | GET, HEAD, OPTIONS | `expenses.views.IncomeVsExpenseSummaryView` | `expense-income-summary` |
| config.urls | `api/expenses/reports/export/` | GET, HEAD, OPTIONS | `expenses.views.ExpenseExportCsvView` | `expense-export-csv` |
| config.urls | `api/expenses/^categories/$` | GET (list), POST (create) | `expenses.views.ExpenseCategoryViewSet` | `expense-categories-list` |
| config.urls | `api/expenses/^categories\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `expenses.views.ExpenseCategoryViewSet` | `expense-categories-list` |
| config.urls | `api/expenses/^categories/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `expenses.views.ExpenseCategoryViewSet` | `expense-categories-detail` |
| config.urls | `api/expenses/^categories/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `expenses.views.ExpenseCategoryViewSet` | `expense-categories-detail` |
| config.urls | `api/expenses/^accounts/$` | GET (list), POST (create) | `expenses.views.PaymentAccountViewSet` | `payment-accounts-list` |
| config.urls | `api/expenses/^accounts\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `expenses.views.PaymentAccountViewSet` | `payment-accounts-list` |
| config.urls | `api/expenses/^accounts/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `expenses.views.PaymentAccountViewSet` | `payment-accounts-detail` |
| config.urls | `api/expenses/^accounts/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `expenses.views.PaymentAccountViewSet` | `payment-accounts-detail` |
| config.urls | `api/expenses/^vouchers/$` | GET (list), POST (create) | `expenses.views.ExpenseViewSet` | `expenses-list` |
| config.urls | `api/expenses/^vouchers\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `expenses.views.ExpenseViewSet` | `expenses-list` |
| config.urls | `api/expenses/^vouchers/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `expenses.views.ExpenseViewSet` | `expenses-detail` |
| config.urls | `api/expenses/^vouchers/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `expenses.views.ExpenseViewSet` | `expenses-detail` |
| config.urls | `api/expenses/^vouchers/(?P<pk>[^/.]+)/approve/$` | POST (approve) | `expenses.views.ExpenseViewSet` | `expenses-approve` |
| config.urls | `api/expenses/^vouchers/(?P<pk>[^/.]+)/approve\.(?P<format>[a-z0-9]+)/?$` | POST (approve) | `expenses.views.ExpenseViewSet` | `expenses-approve` |
| config.urls | `api/expenses/^vouchers/(?P<pk>[^/.]+)/cancel/$` | POST (cancel) | `expenses.views.ExpenseViewSet` | `expenses-cancel` |
| config.urls | `api/expenses/^vouchers/(?P<pk>[^/.]+)/cancel\.(?P<format>[a-z0-9]+)/?$` | POST (cancel) | `expenses.views.ExpenseViewSet` | `expenses-cancel` |
| config.urls | `api/expenses/^vouchers/(?P<pk>[^/.]+)/receipt/$` | GET (receipt) | `expenses.views.ExpenseViewSet` | `expenses-receipt` |
| config.urls | `api/expenses/^vouchers/(?P<pk>[^/.]+)/receipt\.(?P<format>[a-z0-9]+)/?$` | GET (receipt) | `expenses.views.ExpenseViewSet` | `expenses-receipt` |
| config.urls | `api/expenses/^cashbook/entries/$` | GET (list), POST (create) | `expenses.views.CashbookEntryViewSet` | `cashbook-entries-list` |
| config.urls | `api/expenses/^cashbook/entries\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `expenses.views.CashbookEntryViewSet` | `cashbook-entries-list` |
| config.urls | `api/expenses/^cashbook/entries/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `expenses.views.CashbookEntryViewSet` | `cashbook-entries-detail` |
| config.urls | `api/expenses/^cashbook/entries/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `expenses.views.CashbookEntryViewSet` | `cashbook-entries-detail` |
| config.urls | `api/expenses/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/expenses/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/front-office/overview/` | GET, HEAD, OPTIONS | `front_office.views.FrontOfficeOverviewView` | `front-office-overview` |
| config.urls | `api/front-office/^visitors/$` | GET (list), POST (create) | `front_office.views.VisitorLogViewSet` | `visitors-list` |
| config.urls | `api/front-office/^visitors\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `front_office.views.VisitorLogViewSet` | `visitors-list` |
| config.urls | `api/front-office/^visitors/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `front_office.views.VisitorLogViewSet` | `visitors-detail` |
| config.urls | `api/front-office/^visitors/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `front_office.views.VisitorLogViewSet` | `visitors-detail` |
| config.urls | `api/front-office/^visitors/(?P<pk>[^/.]+)/check_out/$` | POST (check_out) | `front_office.views.VisitorLogViewSet` | `visitors-check-out` |
| config.urls | `api/front-office/^visitors/(?P<pk>[^/.]+)/check_out\.(?P<format>[a-z0-9]+)/?$` | POST (check_out) | `front_office.views.VisitorLogViewSet` | `visitors-check-out` |
| config.urls | `api/front-office/^gate-passes/$` | GET (list), POST (create) | `front_office.views.StudentGatePassViewSet` | `gate-passes-list` |
| config.urls | `api/front-office/^gate-passes\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `front_office.views.StudentGatePassViewSet` | `gate-passes-list` |
| config.urls | `api/front-office/^gate-passes/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `front_office.views.StudentGatePassViewSet` | `gate-passes-detail` |
| config.urls | `api/front-office/^gate-passes/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `front_office.views.StudentGatePassViewSet` | `gate-passes-detail` |
| config.urls | `api/front-office/^gate-passes/(?P<pk>[^/.]+)/cancel/$` | POST (cancel) | `front_office.views.StudentGatePassViewSet` | `gate-passes-cancel` |
| config.urls | `api/front-office/^gate-passes/(?P<pk>[^/.]+)/cancel\.(?P<format>[a-z0-9]+)/?$` | POST (cancel) | `front_office.views.StudentGatePassViewSet` | `gate-passes-cancel` |
| config.urls | `api/front-office/^gate-passes/(?P<pk>[^/.]+)/confirm_exit/$` | POST (confirm_exit) | `front_office.views.StudentGatePassViewSet` | `gate-passes-confirm-exit` |
| config.urls | `api/front-office/^gate-passes/(?P<pk>[^/.]+)/confirm_exit\.(?P<format>[a-z0-9]+)/?$` | POST (confirm_exit) | `front_office.views.StudentGatePassViewSet` | `gate-passes-confirm-exit` |
| config.urls | `api/front-office/^postal/$` | GET (list), POST (create) | `front_office.views.PostalRecordViewSet` | `postal-list` |
| config.urls | `api/front-office/^postal\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `front_office.views.PostalRecordViewSet` | `postal-list` |
| config.urls | `api/front-office/^postal/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `front_office.views.PostalRecordViewSet` | `postal-detail` |
| config.urls | `api/front-office/^postal/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `front_office.views.PostalRecordViewSet` | `postal-detail` |
| config.urls | `api/front-office/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/front-office/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/ptm/^sessions/$` | GET (list), POST (create) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-list` |
| config.urls | `api/ptm/^sessions\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-list` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-detail` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-detail` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)/cancel_session/$` | POST (cancel_session) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-cancel-session` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)/cancel_session\.(?P<format>[a-z0-9]+)/?$` | POST (cancel_session) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-cancel-session` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)/generate_slots/$` | POST (generate_slots) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-generate-slots` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)/generate_slots\.(?P<format>[a-z0-9]+)/?$` | POST (generate_slots) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-generate-slots` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)/publish/$` | POST (publish) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-publish` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)/publish\.(?P<format>[a-z0-9]+)/?$` | POST (publish) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-publish` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)/roster/$` | GET (roster) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-roster` |
| config.urls | `api/ptm/^sessions/(?P<pk>[^/.]+)/roster\.(?P<format>[a-z0-9]+)/?$` | GET (roster) | `ptm.views.PTMSessionViewSet` | `ptm-sessions-roster` |
| config.urls | `api/ptm/^slots/$` | GET (list) | `ptm.views.PTMSlotViewSet` | `ptm-slots-list` |
| config.urls | `api/ptm/^slots\.(?P<format>[a-z0-9]+)/?$` | GET (list) | `ptm.views.PTMSlotViewSet` | `ptm-slots-list` |
| config.urls | `api/ptm/^slots/(?P<pk>[^/.]+)/$` | GET (retrieve) | `ptm.views.PTMSlotViewSet` | `ptm-slots-detail` |
| config.urls | `api/ptm/^slots/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | GET (retrieve) | `ptm.views.PTMSlotViewSet` | `ptm-slots-detail` |
| config.urls | `api/ptm/^slots/(?P<pk>[^/.]+)/block/$` | POST (block) | `ptm.views.PTMSlotViewSet` | `ptm-slots-block` |
| config.urls | `api/ptm/^slots/(?P<pk>[^/.]+)/block\.(?P<format>[a-z0-9]+)/?$` | POST (block) | `ptm.views.PTMSlotViewSet` | `ptm-slots-block` |
| config.urls | `api/ptm/^slots/(?P<pk>[^/.]+)/feedback/$` | POST (feedback) | `ptm.views.PTMSlotViewSet` | `ptm-slots-feedback` |
| config.urls | `api/ptm/^slots/(?P<pk>[^/.]+)/feedback\.(?P<format>[a-z0-9]+)/?$` | POST (feedback) | `ptm.views.PTMSlotViewSet` | `ptm-slots-feedback` |
| config.urls | `api/ptm/^slots/(?P<pk>[^/.]+)/unblock/$` | POST (unblock) | `ptm.views.PTMSlotViewSet` | `ptm-slots-unblock` |
| config.urls | `api/ptm/^slots/(?P<pk>[^/.]+)/unblock\.(?P<format>[a-z0-9]+)/?$` | POST (unblock) | `ptm.views.PTMSlotViewSet` | `ptm-slots-unblock` |
| config.urls | `api/ptm/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/ptm/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/ptm/my-schedule/` | GET, HEAD, OPTIONS | `ptm.views.TeacherScheduleView` | `ptm-teacher-schedule` |
| config.urls | `api/ptm/parent/sessions/` | GET, HEAD, OPTIONS | `ptm.views.ParentPTMSessionsView` | `ptm-parent-sessions` |
| config.urls | `api/ptm/parent/available-slots/` | GET, HEAD, OPTIONS | `ptm.views.ParentAvailableSlotsView` | `ptm-parent-available-slots` |
| config.urls | `api/ptm/parent/book/` | OPTIONS, POST | `ptm.views.ParentBookSlotView` | `ptm-parent-book` |
| config.urls | `api/ptm/parent/cancel/` | OPTIONS, POST | `ptm.views.ParentCancelBookingView` | `ptm-parent-cancel` |
| config.urls | `api/ptm/parent/my-bookings/` | GET, HEAD, OPTIONS | `ptm.views.ParentMyBookingsView` | `ptm-parent-my-bookings` |
| config.urls | `api/recruitment/summary/` | GET, HEAD, OPTIONS | `recruitment.views.RecruitmentSummaryView` | `recruitment-summary` |
| config.urls | `api/recruitment/panel-options/` | GET, HEAD, OPTIONS | `recruitment.views.PanelOptionsView` | `recruitment-panel-options` |
| config.urls | `api/recruitment/panel-conflicts/` | GET, HEAD, OPTIONS | `recruitment.views.PanelConflictsView` | `recruitment-panel-conflicts` |
| config.urls | `api/recruitment/public/openings/` | GET, HEAD, OPTIONS | `recruitment.views.PublicOpeningsView` | `recruitment-public-openings` |
| config.urls | `api/recruitment/public/apply/` | OPTIONS, POST | `recruitment.views.PublicApplyView` | `recruitment-public-apply` |
| config.urls | `api/recruitment/public/status/` | OPTIONS, POST | `recruitment.views.PublicStatusView` | `recruitment-public-status` |
| config.urls | `api/recruitment/^openings/$` | GET (list), POST (create) | `recruitment.views.JobOpeningViewSet` | `recruitment-openings-list` |
| config.urls | `api/recruitment/^openings\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `recruitment.views.JobOpeningViewSet` | `recruitment-openings-list` |
| config.urls | `api/recruitment/^openings/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `recruitment.views.JobOpeningViewSet` | `recruitment-openings-detail` |
| config.urls | `api/recruitment/^openings/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `recruitment.views.JobOpeningViewSet` | `recruitment-openings-detail` |
| config.urls | `api/recruitment/^openings/(?P<pk>[^/.]+)/close/$` | POST (close) | `recruitment.views.JobOpeningViewSet` | `recruitment-openings-close` |
| config.urls | `api/recruitment/^openings/(?P<pk>[^/.]+)/close\.(?P<format>[a-z0-9]+)/?$` | POST (close) | `recruitment.views.JobOpeningViewSet` | `recruitment-openings-close` |
| config.urls | `api/recruitment/^openings/(?P<pk>[^/.]+)/publish/$` | POST (publish) | `recruitment.views.JobOpeningViewSet` | `recruitment-openings-publish` |
| config.urls | `api/recruitment/^openings/(?P<pk>[^/.]+)/publish\.(?P<format>[a-z0-9]+)/?$` | POST (publish) | `recruitment.views.JobOpeningViewSet` | `recruitment-openings-publish` |
| config.urls | `api/recruitment/^applicants/$` | GET (list), POST (create) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-list` |
| config.urls | `api/recruitment/^applicants\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-list` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-detail` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-detail` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/hire/$` | POST (hire) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-hire` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/hire\.(?P<format>[a-z0-9]+)/?$` | POST (hire) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-hire` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/history/$` | GET (history) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-history` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/history\.(?P<format>[a-z0-9]+)/?$` | GET (history) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-history` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/letter/$` | GET (letter) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-letter` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/letter\.(?P<format>[a-z0-9]+)/?$` | GET (letter) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-letter` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/move/$` | POST (move) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-move` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/move\.(?P<format>[a-z0-9]+)/?$` | POST (move) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-move` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/offer/$` | POST (offer) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-offer` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/offer\.(?P<format>[a-z0-9]+)/?$` | POST (offer) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-offer` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/resume/$` | GET (resume) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-resume` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/resume\.(?P<format>[a-z0-9]+)/?$` | GET (resume) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-resume` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/send-offer/$` | POST (send_offer) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-send-offer` |
| config.urls | `api/recruitment/^applicants/(?P<pk>[^/.]+)/send-offer\.(?P<format>[a-z0-9]+)/?$` | POST (send_offer) | `recruitment.views.ApplicantViewSet` | `recruitment-applicants-send-offer` |
| config.urls | `api/recruitment/^interviews/$` | GET (list), POST (create) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-list` |
| config.urls | `api/recruitment/^interviews\.(?P<format>[a-z0-9]+)/?$` | GET (list), POST (create) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-list` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)/$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-detail` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$` | DELETE (destroy), GET (retrieve), PATCH (partial_update), PUT (update) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-detail` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)/cancel/$` | POST (cancel) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-cancel` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)/cancel\.(?P<format>[a-z0-9]+)/?$` | POST (cancel) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-cancel` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)/complete/$` | POST (complete) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-complete` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)/complete\.(?P<format>[a-z0-9]+)/?$` | POST (complete) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-complete` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)/feedback/$` | POST (feedback) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-feedback` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)/feedback\.(?P<format>[a-z0-9]+)/?$` | POST (feedback) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-feedback` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)/resume/$` | GET (resume) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-resume` |
| config.urls | `api/recruitment/^interviews/(?P<pk>[^/.]+)/resume\.(?P<format>[a-z0-9]+)/?$` | GET (resume) | `recruitment.views.InterviewViewSet` | `recruitment-interviews-resume` |
| config.urls | `api/recruitment/` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.urls | `api/recruitment/<drf_format_suffix:format>` | GET, HEAD, OPTIONS | `rest_framework.routers.APIRootView` | `api-root` |
| config.public_urls | `api/health/` | GET (documented; function has no method guard) | `config.health.health` | `health` |
| config.public_urls | `api/auth/login/` | OPTIONS, POST | `accounts.views.LoginView` | `login` |
| config.public_urls | `api/auth/logout/` | OPTIONS, POST | `accounts.views.LogoutView` | `logout` |
| config.public_urls | `api/auth/refresh/` | OPTIONS, POST | `accounts.views.TokenRefreshView` | `token-refresh` |
| config.public_urls | `api/auth/me/` | GET, HEAD, OPTIONS | `accounts.views.MeView` | `me` |
| config.public_urls | `api/auth/verify-account/` | OPTIONS, POST | `accounts.views.VerifyAccountView` | `verify-account` |
| config.public_urls | `api/auth/change-password/` | OPTIONS, POST | `accounts.views.ChangePasswordView` | `change-password` |
| config.public_urls | `api/auth/forgot-password/` | OPTIONS, POST | `accounts.views.ForgotPasswordView` | `forgot-password` |
| config.public_urls | `api/auth/reset-password-confirm/` | OPTIONS, POST | `accounts.views.ResetPasswordConfirmView` | `reset-password-confirm` |
| config.public_urls | `api/payments/init/` | OPTIONS, POST | `payments.views.InitPaymentView` | `init_payment` |
| config.public_urls | `api/payments/verify/` | GET, HEAD, OPTIONS | `payments.views.VerifyPaymentView` | `verify_payment` |
| config.public_urls | `api/organizations/check-domain/` | GET, HEAD, OPTIONS | `organizations.views.CheckDomainView` | `check-domain` |
| config.public_urls | `api/billing/plans/` | GET, HEAD, OPTIONS | `billing.views.PublicPlansView` | `billing-plans` |
| config.public_urls | `api/billing/signup/` | OPTIONS, POST | `billing.views.PlanSignupView` | `billing-signup` |
| config.public_urls | `api/billing/signup/confirm/` | OPTIONS, POST | `billing.views.PlanSignupConfirmView` | `billing-signup-confirm` |
| config.public_urls | `api/billing/webhook/razorpay/` | OPTIONS, POST | `billing.school_views.PlatformWebhookView` | `billing-webhook-razorpay` |
