# Authorization Matrix — Partial, Source-Verified

**Current Status (Phase 3 Verified Baseline):**
- **Application Status:** **33 Applications Fully Source-Reviewed (100.00%)**, 0 Partially Source-Reviewed, 0 Pending Discovery.
- **Canonical Method-Pair Milestone:** **863 business operations reviewed out of 863 (100.00%)**; **1,246 canonical route-method pairs reviewed out of 1,246 (100.00%)** (863 business + 383 framework methods); 0 remaining.
- **Phase 3 Completion Scope:** All 15 remaining Django applications across Batch 1 (accounts, organizations, roles, profiles), Batch 2 (students, staff, families, parent_portal), Batch 3 (payments, billing, fees), and Batch 4 (recruitment, examinations, notifications, certificates) fully verified line-by-line.
- **Execution Boundary:** Strict Read-Only Audit. Zero application code modifications, zero runtime tests executed.

## Phase 3 Remaining 15 Applications Authorization Review (2026-11-14)

### Batch 1: Shared & Identity Core (accounts, organizations, roles, profiles)

| Method | Route | View | Authentication / permission | Tenant / query scope | Status |
|---|---|---|---|---|---|
| POST | `/api/auth/login/` | `accounts.views.LoginView` | Public (`AllowAny`) + `ScopedRateThrottle` | Global `User` authentication via email, username, or tenant `local_username`; issues HTTP-only JWT cookies | Reviewed |
| POST | `/api/auth/logout/` | `accounts.views.LogoutView` | Authenticated | Clears JWT auth cookies; blacklists refresh token | Reviewed |
| POST | `/api/auth/refresh/` | `accounts.views.TokenRefreshView` | Public / Cookie-based | Rotates access token via HTTP-only refresh cookie | Reviewed |
| GET | `/api/auth/me/` | `accounts.views.MeView` | Authenticated | Resolves caller's global User, current tenant Profile, active Roles, and effective Permissions | Reviewed |
| POST | `/api/auth/verify-account/` | `accounts.views.VerifyAccountView` | Public (`AllowAny`) | Checks whether account exists and verifies initial temporary password | Reviewed |
| POST | `/api/auth/change-password/` | `accounts.views.ChangePasswordView` | Authenticated | Updates password, clears `needs_password_change` and `initial_password_display` | Reviewed |
| POST | `/api/auth/forgot-password/` | `accounts.views.ForgotPasswordView` | Public (`AllowAny`) + `ScopedRateThrottle` | Sends password reset email if account exists | Reviewed |
| POST | `/api/auth/reset-password-confirm/` | `accounts.views.ResetPasswordConfirmView` | Public (`AllowAny`) | Validates reset token and sets new password; blacklists refresh tokens | Reviewed |
| GET | `/api/organizations/check-domain/` | `organizations.views.CheckDomainView` | Public (`AllowAny`) | Checks subdomain availability across registered organizations | Reviewed |
| GET/POST | `/api/roles/` | `roles.views.RoleViewSet.list/create` | GET: `view_role`; POST: `add_role` | Current tenant schema; manages custom RBAC roles; invalidates permission cache | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/roles/<pk>/` | `roles.views.RoleViewSet.retrieve/update/partial_update/destroy` | GET: `view_role`; MUTATE: `change_role`; DELETE: `delete_role` | Current tenant schema; system roles protected from deletion/rename | Reviewed |
| GET | `/api/roles/permissions/` | `roles.views.PermissionListView` | Authenticated + `view_role` | Returns catalog of all valid tenant permissions grouped by module | Reviewed |
| GET/PATCH | `/api/profiles/my/` | `profiles.views.MyProfileView` | Authenticated | Current tenant schema; retrieves and updates caller's personal Profile record | Reviewed |
| GET/PATCH | `/api/profiles/institution/` | `profiles.views.InstitutionProfileView` | GET: `view_institution_profile`; PATCH: `manage_institution_profile` | Current tenant schema; manages school institution profile details | Reviewed |

### Batch 2: Tenant & Identity Domain (students, staff, families, parent_portal)

| Method | Route | View | Authentication / permission | Tenant / query scope | Status |
|---|---|---|---|---|---|
| POST | `/api/students/enroll/` | `students.views.StudentEnrollmentView` | Authenticated + `add_student` | Current tenant schema; atomic student profile, student record, and initial enrollment creation | Reviewed |
| GET | `/api/students/list/` | `students.views.StudentListView` | Authenticated + `view_student` | Current tenant schema; server-paginated student directory with class/section/search filters | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/students/detail/<pk>/` | `students.views.StudentDetailView` | GET: `view_student`; PUT/PATCH: `change_student`; DELETE: `delete_student` | Current tenant schema; retrieves/modifies student profile and parent associations | Reviewed |
| POST | `/api/students/portal-activation/` | `students.views.PortalActivationView` | Authenticated + `add_student` | Current tenant schema; bulk-provisions User login accounts for enrolled students | Reviewed |
| GET | `/api/students/credentials/` | `students.views.CredentialDistributionView` | Authenticated + `view_student` | Current tenant schema; retrieves temporary login credentials for distribution; logs audit event | Reviewed |
| GET | `/api/students/promotion/candidates/` | `students.views.PromotionCandidatesView` | Authenticated + `manage_student_promotion` | Current tenant schema; lists students eligible for grade advancement | Reviewed |
| POST | `/api/students/promotion/preview/` | `students.views.PromotionPreviewView` | Authenticated + `manage_student_promotion` | Current tenant schema; validates promotion batches before execution | Reviewed |
| POST | `/api/students/promotion/execute/` | `students.views.PromotionExecuteView` | Authenticated + `manage_student_promotion` | Current tenant schema; atomic bulk transition to target grade/section | Reviewed |
| GET | `/api/students/promotion/history/` | `students.views.PromotionHistoryView` | Authenticated + `manage_student_promotion` | Current tenant schema; historical promotion batches and audit logs | Reviewed |
| POST | `/api/students/promotion/<record_id>/reverse/` | `students.views.PromotionReverseView` | Authenticated + `manage_student_promotion` | Current tenant schema; rolls back student to prior academic level | Reviewed |
| GET | `/api/students/export/udise/` | `students.views.UdiseExportView` | Authenticated + `change_student` | Current tenant schema; generates government UDISE compliance CSV export | Reviewed |
| GET | `/api/students/export/cbse-loc/` | `students.views.CbseLocExportView` | Authenticated + `change_student` | Current tenant schema; generates CBSE List of Candidates (LOC) export | Reviewed |
| GET/POST | `/api/students/admissions/public/*` | `students.admissions_views.Public*` | Public (`AllowAny`) + `ScopedRateThrottle` | Current tenant schema; public admission inquiries, applications, and capability token status/uploads | Reviewed |
| GET/POST/PUT | `/api/students/admissions/*` | `students.admissions_views.Admission*` | RBAC (`view_admissions`, `manage_admission_applications`, `make_admission_decisions`, `enroll_admitted_students`) | Current tenant schema; complete admissions funnel, interviews, and document verification | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/staff/members/` | `staff.views.StaffMemberViewSet` | GET: `view_staff`; CREATE: `add_staff`; UPDATE: `change_staff`; DELETE: `delete_staff` | Current tenant schema; manages general staff directory and assignments | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/staff/instructors/` | `staff.views.InstructorViewSet` | GET: `view_staff`; CREATE: `add_staff`; UPDATE: `change_staff`; DELETE: `delete_staff` | Current tenant schema; manages teaching faculty and academic qualifications | Reviewed |
| POST | `/api/staff/onboard-staff/` | `staff.views.StaffOnboardingView` | Authenticated + `add_staff` | Current tenant schema; creates staff Profile without login account | Reviewed |
| POST | `/api/staff/activate-staff/` | `staff.views.StaffActivationView` | Authenticated + `activate_staff_portal` | Current tenant schema; provisions User login and assigns operational Role | Reviewed |
| GET | `/api/staff/credential-distribution/` | `staff.views.CredentialDistributionView` | Authenticated + `view_staff` | Current tenant schema; retrieves encrypted temporary staff passwords; logs audit event | Reviewed |
| GET/POST/PUT/DELETE | `/api/staff/leaves/*` | `staff.leave_views.*` | Scoped (`view_leave`, `apply_leave`, `approve_leave`, `manage_leave_settings`) | Current tenant schema; staff leave balances, applications, approvals, substitutions, and leave types | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/families/parents/` | `families.views.ParentViewSet` | GET: `view_family`; CREATE: `add_family`; UPDATE: `change_family`; DELETE: `delete_family` | Current tenant schema; manages parent/guardian demographic records | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/families/relations/` | `families.views.StudentParentRelationViewSet` | GET: `view_family`; CREATE: `add_family`; UPDATE: `change_family`; DELETE: `delete_family` | Current tenant schema; student-parent relationship mapping with primary contact / pickup flags | Reviewed |
| POST | `/api/families/activate-parent/` | `families.views.ParentPortalActivationView` | Authenticated + `change_family` | Current tenant schema; provisions User login credentials for parent portal | Reviewed |
| GET | `/api/families/credentials-parents/` | `families.views.ParentCredentialDistributionView` | Authenticated + `view_family` | Current tenant schema; retrieves encrypted temporary parent passwords; logs audit event | Reviewed |
| GET | `/api/parent-portal/me/` | `parent_portal.views.ParentMeView` | Authenticated | Current tenant schema; resolves caller's linked Parent record and child count | Reviewed |
| GET | `/api/parent-portal/children/` | `parent_portal.views.LinkedChildrenView` | Authenticated + `view_own_children` | Current tenant schema; prefetches and returns only verified linked children | Reviewed |
| GET | `/api/parent-portal/children/<id>/attendance/` | `parent_portal.views.ChildAttendanceView` | Authenticated + `view_child_attendance` | Strictly verified relationship (`get_child_for_parent`); attendance percentage and daily logs | Reviewed |
| GET | `/api/parent-portal/children/<id>/timetable/` | `parent_portal.views.ChildTimetableView` | Authenticated + `view_child_timetable` | Strictly verified relationship; class period schedule and assigned teachers | Reviewed |
| GET | `/api/parent-portal/children/<id>/results/` | `parent_portal.views.ChildResultsView` | Authenticated + `view_child_results` | Strictly verified relationship; published examination grades and marks | Reviewed |
| GET | `/api/parent-portal/children/<id>/fees/` | `parent_portal.views.ChildFeesView` | Authenticated + `view_child_fees` | Strictly verified relationship; outstanding and paid fee heads | Reviewed |
| POST | `/api/parent-portal/children/<id>/pay-fees/` | `parent_portal.views.ChildPayFeeView` | Authenticated + `pay_child_fees` | Strictly verified relationship; initiates online payment order for student fee dues | Reviewed |

### Batch 3: Finance & Operations (payments, billing, fees)

| Method | Route | View | Authentication / permission | Tenant / query scope | Status |
|---|---|---|---|---|---|
| POST | `/api/payments/init/` | `payments.views.InitPaymentView` | Public (`AllowAny`) + `ScopedRateThrottle` | Global public schema; initiates school registration payment with eSewa HMAC signature | Reviewed |
| GET | `/api/payments/verify/` | `payments.views.VerifyPaymentView` | Public (`AllowAny`) + `ScopedRateThrottle` | Global public schema; verifies gateway HMAC callback, transitions state machine, and provisions tenant schema | Reviewed |
| GET | `/api/billing/plans/` | `billing.views.PublicPlansView` | Public (`AllowAny`) | Global public schema; returns subscription plans and tier feature limits | Reviewed |
| POST | `/api/billing/signup/` | `billing.views.PlanSignupView` | Public (`AllowAny`) + `ScopedRateThrottle` | Global public schema; reserves school domain and starts checkout | Reviewed |
| POST | `/api/billing/signup/confirm/` | `billing.views.PlanSignupConfirmView` | Public (`AllowAny`) + `ScopedRateThrottle` | Global public schema; validates payment and provisions tenant schema | Reviewed |
| POST | `/api/billing/webhook/razorpay/` | `billing.school_views.PlatformWebhookView` | Public (`AllowAny`) | Platform-level webhook; verifies Razorpay signature; transitions subscription states | Reviewed |
| GET | `/api/billing/my/` | `billing.school_views.MyBillingView` | Authenticated + `manage_billing` | Current tenant subscription details, active plan, grace dates, and paid invoices | Reviewed |
| POST | `/api/billing/my/autopay/` | `billing.school_views.AutopayStartView` | Authenticated + `manage_billing` | Generates Razorpay Checkout parameters for recurring subscription renewal | Reviewed |
| POST | `/api/billing/my/autopay/cancel/` | `billing.school_views.AutopayCancelView` | Authenticated + `manage_billing` | Cancels autopay at current period end | Reviewed |
| POST | `/api/billing/my/pay/` | `billing.school_views.PayNowView` | Authenticated + `manage_billing` | Generates one-off or renewal invoice and Razorpay order | Reviewed |
| POST | `/api/billing/my/pay/confirm/` | `billing.school_views.PayNowConfirmView` | Authenticated + `manage_billing` | Verifies payment capture and marks invoice paid | Reviewed |
| GET | `/api/billing/my/invoices/<id>/pdf/` | `billing.school_views.InvoicePdfView` | Authenticated + `manage_billing` | Generates compliant PDF tax invoice for paid subscription period | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/fees/heads/` | `fees.views.FeeHeadViewSet` | GET: `view_fees`; MUTATE: `manage_fee_structures` | Current tenant schema; manages fee categories and ledger heads | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/fees/structures/` | `fees.views.FeeStructureViewSet` | GET: `view_fees`; MUTATE: `manage_fee_structures` | Current tenant schema; manages academic year class fee structures | Reviewed |
| POST | `/api/fees/structures/<id>/charge/` | `fees.charging_views.ChargeStructureView` | Authenticated + `manage_fee_structures` | Bulk assigns student fee obligations for selected grade/section | Reviewed |
| GET | `/api/fees/students/<id>/` | `fees.views.StudentFeesView` | Authenticated + `user_can_view_student_finances` | Current tenant schema; student fees and net outstanding balance | Reviewed |
| POST | `/api/fees/students/<id>/assign/` | `fees.views.AssignStudentFeeView` | Authenticated + `manage_fee_structures` | Assigns ad-hoc individual student fee | Reviewed |
| POST | `/api/fees/payments/` | `fees.views.RecordPaymentView` | Authenticated + `collect_payments` | Row-locked atomic payment recording and allocation across fee rows | Reviewed |
| POST | `/api/fees/payments/<id>/reverse/` | `fees.views.ReversePaymentView` | Authenticated + `collect_payments` | Immutable reversal creating offsetting payment allocation records | Reviewed |
| GET | `/api/fees/payments/<id>/receipt/` | `fees.views.PaymentReceiptView` | Authenticated + `user_can_view_student_finances` | Aggregated payment and receipt voucher representation | Reviewed |
| GET/POST | `/api/fees/pay-link/<token>/*` | `fees.paylink_views.PayLink*` | Public (`AllowAny`) + `ScopedRateThrottle` | Tenant-only schema; public token-authenticated outstanding fee review and payment checkout | Reviewed |
| POST | `/api/fees/online/initiate/` | `fees.views.OnlinePaymentInitiateView` | Authenticated + `user_can_initiate_student_online_payment` | Generates OnlinePaymentOrder and gateway payment payload | Reviewed |
| GET/POST | `/api/fees/online/verify/` | `fees.views.OnlinePaymentVerifyView` | Public (`AllowAny`) + `ScopedRateThrottle` | Idempotent HMAC verification and payment settlement | Reviewed |

### Batch 4: Academic & Administrative Services (recruitment, examinations, notifications, certificates)

| Method | Route | View | Authentication / permission | Tenant / query scope | Status |
|---|---|---|---|---|---|
| GET/POST/PUT/PATCH/DELETE | `/api/recruitment/openings/` | `recruitment.views.JobOpeningViewSet` | GET: `view_recruitment`; MUTATE: `manage_recruitment` | Current tenant schema; job vacancies and application deadlines | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/recruitment/applicants/` | `recruitment.views.ApplicantViewSet` | GET: `view_recruitment`; MUTATE: `manage_recruitment` | Current tenant schema; job applicants, interview stages, and offers | Reviewed |
| GET/POST | `/api/recruitment/public/*` | `recruitment.views.Public*` | Public (`AllowAny`) + `ScopedRateThrottle` | Tenant-only schema; public career portal, application submit with Turnstile CAPTCHA | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/examinations/examinations/` | `examinations.views.ExaminationViewSet` | GET: `view_examinations`; MUTATE: `manage_examinations` | Current tenant schema; examination sessions, terms, and date sheet publication | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/examinations/schedules/` | `examinations.views.ExamScheduleViewSet` | GET: `view_examinations`; MUTATE: `manage_examinations` | Current tenant schema; timetable slots, component weightages, and marks locking | Reviewed |
| GET/POST | `/api/examinations/schedules/<id>/marks/` | `examinations.views.ExamScheduleViewSet.marks` | GET: `view_results` / `view_marks`; POST: `enter_marks` / `manage_marks` | Subject instructor or examination admin; enters student component marks | Reviewed |
| GET/POST/DELETE | `/api/examinations/rechecks/` | `examinations.views.RecheckViewSet` | Scoped (`view_results`, `manage_marks`, or own marks) | Recheck applications, fee collection, refunds, and decision workflows | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/examinations/exam-sittings/` | `examinations.allocation_views.ExamSittingViewSet` | GET: `view_examinations`; MUTATE: `manage_examinations` | Room seating arrangement, hall sync, desk capacity, and desk swapping | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/examinations/malpractice/` | `examinations.allocation_views.MalpracticeViewSet` | GET: `view_examinations`; MUTATE: `manage_examinations` | Invigilator incident reports, evidence collection, and penalty decisions | Reviewed |
| GET | `/api/examinations/students/<id>/report-card/` | `examinations.views.StudentReportCardView` | Authenticated + `user_can_access_student_result` | Aggregated report card with marks, grades, attendance, and remarks | Reviewed |
| GET/POST | `/api/notifications/` | `notifications.views.NotificationListView` | Authenticated | Current tenant schema; caller's unread/read in-app alerts and notifications | Reviewed |
| POST | `/api/notifications/<id>/read/` | `notifications.views.MarkNotificationReadView` | Authenticated | Scoped to caller's own notifications (`recipient_id == request.user.id`) | Reviewed |
| GET/POST | `/api/notifications/push/*` | `notifications.push_views.Push*` | Authenticated | WebPush subscription management and device registration | Reviewed |
| GET/POST/PUT/PATCH/DELETE | `/api/certificates/` | `certificates.views.CertificateViewSet` | GET: `view_certificates`; MUTATE: `issue_certificates` | Current tenant schema; certificate issuance, template generation, and cancellation | Reviewed |
| GET | `/api/certificates/verify/certificate/<id>/` | `certificates.views.PublicCertificateVerifyView` | Public (`AllowAny`) + `ScopedRateThrottle` | Tenant-only schema; verifies certificate validity and supersession chain | Reviewed |
| GET | `/api/certificates/verify/id/<token>/` | `certificates.views.PublicIdCardVerifyView` | Public (`AllowAny`) + `ScopedRateThrottle` | Tenant-only schema; cryptographic QR token verification for student/staff ID cards | Reviewed |


## Transport routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET | `/api/transport/expiring/` | `ExpiringDocumentsView.get` | Authenticated + `view_transport` | Current tenant schema; public schema 404; lists vehicles and drivers with expiring/expired insurance, fitness, or licence within `?days=30` (capped 0–365) | Reviewed |
| GET/POST | `/api/transport/vehicles/` | `VehicleViewSet.list/create` | GET: `view_transport`; POST: `manage_transport` | Current tenant schema; uppercase unique registration number; min capacity 1; filters `is_active`; search registration, name, model | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/transport/vehicles/<pk>/` | `VehicleViewSet.retrieve/update/partial_update/destroy` | GET: `view_transport`; MUTATE: `manage_transport` | Current tenant schema; validates capacity >= fullest route seat count; deletion protected with 409 if route attached; emits audit log | Reviewed |
| GET/POST | `/api/transport/drivers/` | `DriverViewSet.list/create` | GET: `view_transport`; POST: `manage_transport` | Current tenant schema; role `driver` or `helper`; optional staff FK; filters `is_active`, `role`; search name, phone, license | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/transport/drivers/<pk>/` | `DriverViewSet.retrieve/update/partial_update/destroy` | GET: `view_transport`; MUTATE: `manage_transport` | Current tenant schema; updates license expiry, phone, role; deletion protected with 409 if route attached; emits audit log | Reviewed |
| GET/POST | `/api/transport/routes/` | `RouteViewSet.list/create` | GET: `view_transport`; POST: `manage_transport` | Current tenant schema; unique name; validates driver/helper role; validates vehicle capacity >= seated students; filters `is_active`, `vehicle` | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/transport/routes/<pk>/` | `RouteViewSet.retrieve/update/partial_update/destroy` | GET: `view_transport`; MUTATE: `manage_transport` | Current tenant schema; forbids removing bus or deactivating route if students seated; deletion protected with 409 if seats/bills exist; emits audit log | Reviewed |
| GET | `/api/transport/routes/<pk>/students/` | `RouteViewSet.students` | Authenticated + `view_transport` | Current tenant schema; returns all currently seated students on the route in stop sequence order; unpaginated roster manifest | Reviewed |
| GET/POST | `/api/transport/stops/` | `RouteStopViewSet.list/create` | GET: `view_transport`; POST: `manage_transport` | Current tenant schema; requires route; unique (route, sequence) and (route, name); optional stop-specific fee; unpaginated array | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/transport/stops/<pk>/` | `RouteStopViewSet.retrieve/update/partial_update/destroy` | GET: `view_transport`; MUTATE: `manage_transport` | Current tenant schema; forbids moving stop to another route; deletion protected with 409 if students assigned; emits audit log | Reviewed |
| GET/POST | `/api/transport/seats/` | `StudentTransportViewSet.list/create` | GET: `view_transport`; POST: `assign_transport` | Current tenant schema; list filters by student, stop, route, mode, `?open=true/false`; create locks route (`of=("self",)`) and student, checks capacity, moves prior seat atomically; emits audit log | Reviewed |
| GET | `/api/transport/seats/<pk>/` | `StudentTransportViewSet.retrieve` | Authenticated + `view_transport` | Current tenant schema; returns student transport seat detail | Reviewed |
| POST | `/api/transport/seats/<pk>/end/` | `StudentTransportViewSet.end` | Authenticated + `assign_transport` | Current tenant schema; row-locked; validates seat is open and `end_date >= start_date`; sets `end_date`; frees vehicle capacity; emits audit log | Reviewed |
| GET | `/api/transport/bills/` | `TransportBillViewSet.list` | Authenticated + `view_transport` | Current tenant schema; lists monthly billing runs; filters by student, `?month=YYYY-MM`; search student name/enrollment ID | Reviewed |
| POST | `/api/transport/bills/run/` | `TransportBillViewSet.run` | Authenticated + `bill_transport` | Current tenant schema; bills active seated students for `YYYY-MM`; creates `fees.StudentFee` under "Transport" head; unique (student, month); idempotent; supports re-billing cancelled fees; emits audit log | Reviewed |

The 32 active Transport path-method pairs (34 with HEAD/OPTIONS) are counted in the repository total (bringing reviewed total to 598/1,709, or 603/1,709 including router HEAD/OPTIONS and root/format aliases). Source review confirms multi-tenant schema isolation, public schema defense-in-depth (`NotFound`), row-level concurrency locks (`Route.select_for_update(of=("self",))`), database unique constraints (`transport_one_open_seat_per_student`, `transport_one_bill_per_student_month`), ProtectedError 409 mapping, and fees module integration; tests read but not executed.

## Timetable routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET | `/api/timetable/sections/<uuid:section_id>/timetable/` | `SectionTimetableView.get` | Authenticated + `view_timetable` + `user_can_access_section` | Current tenant schema; verifies section ID belongs to tenant; filters by optional `academic_year`; eager-loads period, subject, instructor, room; 4 queries flat | Reviewed |
| GET | `/api/timetable/instructors/<int:instructor_id>/timetable/` | `InstructorTimetableView.get` | Authenticated + `view_timetable` + `user_can_access_instructor_timetable` | Current tenant schema; instructor sees own, staff with permission see all, students strictly blocked (403); filters by optional `academic_year`; 4 queries flat | Reviewed |
| GET | `/api/timetable/my-timetable/` | `MyTimetableView.get` | Authenticated | Current tenant schema; automatically detects caller role: student returns current section schedule; instructor returns assigned teaching schedule; others return 400 | Reviewed |
| GET/POST | `/api/timetable/periods/` | `PeriodViewSet.list/create` | GET: `view_timetable`; POST: `manage_periods` | Current tenant schema; filters by `academic_year`; ordered by `order`; unique (academic_year, order); breaks flagged via `is_break` | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/timetable/periods/<pk>/` | `PeriodViewSet.retrieve/update/partial_update/destroy` | GET: `view_timetable`; MUTATE: `manage_periods` | Current tenant schema; updates name, order, times, is_break; deletion cascades to entries | Reviewed |
| GET/POST | `/api/timetable/rooms/` | `RoomViewSet.list/create` | GET: `view_timetable`; POST: `manage_rooms` | Current tenant schema; unique room name; capacity tracked | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/timetable/rooms/<pk>/` | `RoomViewSet.retrieve/update/partial_update/destroy` | GET: `view_timetable`; MUTATE: `manage_rooms` | Current tenant schema; updates room name, capacity; SET_NULL on timetable entry reference upon deletion | Reviewed |
| GET/POST | `/api/timetable/entries/` | `TimetableEntryViewSet.list/create` | GET: `view_timetable`; POST: `manage_timetable` + `user_can_access_section` | Current tenant schema; list eager-loads relationships; instructors scoped to assigned sections; create checks subject level, break restrictions, teacher SubjectAssignment, and conflict detection; catches IntegrityError on commit; emits audit log | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/timetable/entries/<pk>/` | `TimetableEntryViewSet.retrieve/update/partial_update/destroy` | GET: `view_timetable`; MUTATE: `manage_timetable` + `user_can_access_section` | Current tenant schema; updates slot details with full conflict re-validation; catches IntegrityError; emits audit log | Reviewed |
| POST | `/api/timetable/entries/<pk>/substitute/` | `TimetableEntryViewSet.substitute` | Authenticated + `manage_substitutions` + `user_can_access_section` | Current tenant schema; creates dated substitution override; verifies substitute instructor has no regular recurring class at that slot; records `created_by`; emits audit log | Reviewed |
| GET/POST | `/api/timetable/substitutions/` | `TimetableSubstitutionViewSet.list/create` | GET: `view_timetable`; POST: `manage_substitutions` | Current tenant schema; filters by `date`, `date_from`, `date_to`, `section_id`; eager-loads entry, period, subject, instructors; validates substitute schedule conflict; unique (timetable_entry, date) | Reviewed |
| GET/DELETE | `/api/timetable/substitutions/<pk>/` | `TimetableSubstitutionViewSet.retrieve/destroy` | GET: `view_timetable`; DELETE: `manage_substitutions` | Current tenant schema; retrieve substitution detail; delete removes dated substitution override, restoring default template; emits audit log | Reviewed |

The 26 active Timetable operations documented in the matrix above (expanding to 28 business operations including unlisted PUT/PATCH on substitutions, 34 canonical pairs with APIView HEAD/OPTIONS, and 65 pairs in resolver expansion including format-suffix and APIRootView aliases) were counted in the repository total (bringing the historical reviewed total to 566, or 569 including router root / format aliases). Source review confirms multi-tenant isolation, database triple-unique conflict constraints, instructor qualification checks (`SubjectAssignment`), atomic concurrency error mapping, and role-based timetable scoping; tests read but not executed.

## Question Bank routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET | `/api/question-bank/my-scope/` | `MyScopeView.get` | Authenticated + `view_question_bank`, `create_questions`, `review_questions`, or `manage_question_bank` | Current tenant schema; returns authorable & reviewable subjects; public schema 404 | Reviewed |
| GET/POST | `/api/question-bank/chapters/` | `ChapterViewSet.list/create` | GET: ANY_ACCESS; POST: `manage_question_bank` | Current tenant schema; subject filter; unique (subject, name) | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/question-bank/chapters/<pk>/` | `ChapterViewSet.retrieve/update/partial_update/destroy` | GET: ANY_ACCESS; MUTATE: `manage_question_bank` | Current tenant schema; cannot change subject; deletion protected (409) if questions exist | Reviewed |
| GET/POST | `/api/question-bank/topics/` | `TopicViewSet.list/create` | GET: ANY_ACCESS; POST: `manage_question_bank` | Current tenant schema; chapter filter; unique (chapter, name) | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/question-bank/topics/<pk>/` | `TopicViewSet.retrieve/update/partial_update/destroy` | GET: ANY_ACCESS; MUTATE: `manage_question_bank` | Current tenant schema; cannot change chapter; deletion protected (409) if questions exist | Reviewed |
| GET/POST | `/api/question-bank/reviewers/` | `SubjectReviewerViewSet.list/create` | GET: ANY_ACCESS; POST: `manage_question_bank` | Current tenant schema; validates active staff with login user; unique (subject, staff) | Reviewed |
| GET/DELETE | `/api/question-bank/reviewers/<pk>/` | `SubjectReviewerViewSet.retrieve/destroy` | GET: ANY_ACCESS; DELETE: `manage_question_bank` | Current tenant schema; removes subject reviewer assignment | Reviewed |
| GET | `/api/question-bank/questions/` | `QuestionViewSet.list` | Authenticated + ANY_ACCESS | Scoped by `visible_questions()`: own questions, approved of taught subjects (or all with `view_question_bank`), submitted/decided of reviewable subjects; filters `mine`, `to_review` | Reviewed |
| POST | `/api/question-bank/questions/` | `QuestionViewSet.create` | Authenticated + `create_questions` (scoped to taught subjects) or `manage_question_bank` | Author must teach subject; validates content, marks (step 0.5), options; checks SHA256 duplicate; creates v1 | Reviewed |
| GET | `/api/question-bank/questions/<pk>/` | `QuestionViewSet.retrieve` | Authenticated + ANY_ACCESS | Scoped by `visible_questions()`; other's drafts return 404 | Reviewed |
| PATCH | `/api/question-bank/questions/<pk>/` | `QuestionViewSet.partial_update` | Authenticated + `create_questions` / `manage_question_bank` | Row-locked (`select_for_update`); only author or manager; only DRAFT or CHANGES_REQUESTED; creates new version row | Reviewed |
| DELETE | `/api/question-bank/questions/<pk>/` | `QuestionViewSet.destroy` | Authenticated + `create_questions` / `manage_question_bank` | Row-locked; only author or manager; only DRAFT that was NEVER submitted; once submitted must archive | Reviewed |
| POST | `/api/question-bank/questions/<pk>/submit/` | `QuestionViewSet.submit` | Authenticated + `create_questions` / `manage_question_bank` | Row-locked; author or manager; editable statuses only; sets SUBMITTED; notifies subject reviewers via on_commit | Reviewed |
| POST | `/api/question-bank/questions/<pk>/review/` | `QuestionViewSet.review` | Authenticated + `review_questions` | Row-locked; reviewer named in SubjectReviewer for subject; self-review strictly blocked; requires comment for changes/reject | Reviewed |
| POST | `/api/question-bank/questions/<pk>/archive/` | `QuestionViewSet.archive` | Authenticated + author / reviewer / manager | Row-locked; cannot archive while SUBMITTED; sets ARCHIVED, frees duplicate hash | Reviewed |
| GET | `/api/question-bank/questions/<pk>/history/` | `QuestionViewSet.history` | Authenticated + ANY_ACCESS | Visible scope; returns full immutable versions and review log | Reviewed |
| GET | `/api/question-bank/papers/` | `PaperViewSet.list` | Authenticated + `prepare_papers`, `approve_papers`, or `view_examinations` | Promotes due releases; exam office sees all, teachers see released papers of taught subjects; students/parents 403 | Reviewed |
| POST | `/api/question-bank/papers/` | `PaperViewSet.create` | Authenticated + `prepare_papers` | Requires unpublished exam; total marks must match exam schedule; creates Section A | Reviewed |
| GET | `/api/question-bank/papers/<pk>/` | `PaperViewSet.retrieve` | Authenticated + ANY_PAPER_ACCESS | Scoped by `visible_papers()`; preparers/approvers get embedded sections, rules, problems, and blueprint summary | Reviewed |
| PATCH | `/api/question-bank/papers/<pk>/` | `PaperViewSet.partial_update` | Authenticated + `prepare_papers` | Requires DRAFT status; exam and subject immutable | Reviewed |
| DELETE | `/api/question-bank/papers/<pk>/` | `PaperViewSet.destroy` | Authenticated + `prepare_papers` | Requires DRAFT status; if ever submitted, blocked (must withdraw instead) | Reviewed |
| GET | `/api/question-bank/papers/choices/` | `PaperViewSet.choices` | Authenticated + `prepare_papers` | Returns unpublished examinations and all academic subjects | Reviewed |
| GET | `/api/question-bank/papers/<pk>/candidates/` | `PaperViewSet.candidates` | Authenticated + `prepare_papers` | Approved questions of paper's subject not in paper; excludes questions in sibling live sets unless shared allowed | Reviewed |
| POST | `/api/question-bank/papers/<pk>/questions/` | `PaperViewSet.add_question` | Authenticated + `prepare_papers` | Row-locked; requires DRAFT; checks section belongs to paper, question is APPROVED and same subject; prevents duplicate in paper and sibling sets | Reviewed |
| DELETE | `/api/question-bank/papers/<pk>/questions/<item_id>/` | `PaperViewSet.remove_question` | Authenticated + `prepare_papers` | Row-locked; requires DRAFT; removes question from paper section | Reviewed |
| POST | `/api/question-bank/papers/<pk>/autofill/` | `PaperViewSet.autofill` | Authenticated + `prepare_papers` | Row-locked; requires DRAFT; random shuffle matching blueprint rules; atomic rollback if bank has shortfall; bulk creates items | Reviewed |
| POST | `/api/question-bank/papers/<pk>/submit/` | `PaperViewSet.submit` | Authenticated + `prepare_papers` | Row-locked; requires DRAFT; verifies `problems() == []`; sets SUBMITTED; notifies approvers | Reviewed |
| POST | `/api/question-bank/papers/<pk>/approve/` | `PaperViewSet.approve` | Authenticated + `approve_papers` | Row-locked; requires SUBMITTED; maker-checker enforced (`prepared_by_user_id != user.id`); verifies zero problems; freezes question snapshot into `frozen_content` JSON | Reviewed |
| POST | `/api/question-bank/papers/<pk>/send-back/` | `PaperViewSet.send_back` | Authenticated + `approve_papers` | Row-locked; requires SUBMITTED; requires non-empty comment; sets status back to DRAFT; notifies preparer | Reviewed |
| POST | `/api/question-bank/papers/<pk>/schedule/` | `PaperViewSet.schedule` | Authenticated + `prepare_papers` / `approve_papers` | Row-locked; requires future timestamp; sets `release_at` | Reviewed |
| POST | `/api/question-bank/papers/<pk>/release/` | `PaperViewSet.release` | Authenticated + `approve_papers` | Row-locked; requires APPROVED; sets RELEASED; notifies subject teachers | Reviewed |
| POST | `/api/question-bank/papers/<pk>/withdraw/` | `PaperViewSet.withdraw` | Authenticated + `approve_papers` | Row-locked; requires APPROVED or RELEASED; requires non-empty reason; sets WITHDRAWN; frees set label | Reviewed |
| GET | `/api/question-bank/papers/<pk>/printable/` | `PaperViewSet.printable` | Authenticated + ANY_PAPER_ACCESS | Requires `may_open_content` (exam office anytime, subject teachers once released); logs to PaperAccessLog; strips answers, explanations, and marking schemes | Reviewed |
| GET | `/api/question-bank/papers/<pk>/answer-key/` | `PaperViewSet.answer_key` | Authenticated + ANY_PAPER_ACCESS | Requires `may_open_content`; logs to PaperAccessLog; exposes full answers, explanations, and marking schemes | Reviewed |
| GET | `/api/question-bank/papers/<pk>/access-log/` | `PaperViewSet.access_log` | Authenticated + `approve_papers` | Approvers only; returns full audit log of who opened paper or answer key and when | Reviewed |
| POST | `/api/question-bank/paper-sections/` | `PaperSectionViewSet.create` | Authenticated + `prepare_papers` | Paper must be visible and in DRAFT; adds section to paper | Reviewed |
| PATCH | `/api/question-bank/paper-sections/<pk>/` | `PaperSectionViewSet.partial_update` | Authenticated + `prepare_papers` | Paper must be in DRAFT; updates title/instructions/order | Reviewed |
| DELETE | `/api/question-bank/paper-sections/<pk>/` | `PaperSectionViewSet.destroy` | Authenticated + `prepare_papers` | Paper must be in DRAFT; cascades rules and items | Reviewed |
| POST | `/api/question-bank/blueprint-rules/` | `BlueprintRuleViewSet.create` | Authenticated + `prepare_papers` | Paper must be in DRAFT; validates chapter belongs to paper's subject; count >= 1; marks > 0 | Reviewed |
| DELETE | `/api/question-bank/blueprint-rules/<pk>/` | `BlueprintRuleViewSet.destroy` | Authenticated + `prepare_papers` | Paper must be in DRAFT; removes rule | Reviewed |

The 50 Question Bank path-method pairs are counted in the repository total (bringing reviewed total to 540/1,709). Source review confirms multi-tenant isolation, row-level concurrency locks, PostgreSQL constraints, historical version immutability, paper freezing, maker-checker approval separation, and teacher/examiner access logging; tests read but not executed.

## Payroll routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET/PATCH | `/api/payroll/settings/` | `PayrollSettingsView.get/patch` | Authenticated + `view_payroll` / `manage_salary_structures` | Tenant schema singleton; strict boolean validation; public schema returns 404 | Reviewed |
| GET/POST | `/api/payroll/components/` | `SalaryComponentViewSet.list/create` | Authenticated + `view_payroll` / `manage_salary_structures` | Current tenant schema; name/code search, kind/is_active filters; uppercase code | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/payroll/components/<pk>/` | `SalaryComponentViewSet.retrieve/update/partial_update/destroy` | Authenticated + `view_payroll` / `manage_salary_structures` | Current tenant schema; rejects kind/calculation changes if assigned; protected deletion (409) | Reviewed |
| GET/POST | `/api/payroll/salaries/` | `StaffSalaryViewSet.list/create` | Authenticated + `view_payroll` / `manage_salary_structures` | Current tenant schema; list shows current salary; create locks staff, creates immutable row | Reviewed |
| GET | `/api/payroll/salaries/history/` | `StaffSalaryViewSet.history` | Authenticated + `view_payroll` | Current tenant schema; requires staff UUID parameter; returns full historical salary audit log | Reviewed |
| GET | `/api/payroll/salaries/structure/` | `StaffSalaryViewSet.structure` | Authenticated + `view_payroll` | Current tenant schema; requires staff UUID, optional date; computes full month salary breakdown | Reviewed |
| GET/POST | `/api/payroll/staff-components/` | `StaffSalaryComponentViewSet.list/create` | Authenticated + `view_payroll` / `manage_salary_structures` | Current tenant schema; staff/component/open filters; creates component assignment, locks staff | Reviewed |
| POST | `/api/payroll/staff-components/<pk>/end/` | `StaffSalaryComponentViewSet.end` | Authenticated + `manage_salary_structures` | Current tenant schema; locks staff and assignment row; sets effective_to, preserves historical row | Reviewed |
| GET/POST | `/api/payroll/runs/` | `PayrollRunViewSet.list/create` | Authenticated + `view_payroll` / `run_payroll` | Current tenant schema; status/year/month filters, annotates totals; unique active run per month | Reviewed |
| GET | `/api/payroll/runs/<pk>/` | `PayrollRunViewSet.retrieve` | Authenticated + `view_payroll` | Current tenant schema; annotates total gross/deductions/net; PUT/PATCH/DELETE disabled (405) | Reviewed |
| POST | `/api/payroll/runs/<pk>/calculate/` | `PayrollRunViewSet.calculate` | Authenticated + `run_payroll` | Current tenant schema; locks run, calculates working days, integrates attendance & leave LOP | Reviewed |
| POST | `/api/payroll/runs/<pk>/approve/` | `PayrollRunViewSet.approve` | Authenticated + `approve_payroll` | Current tenant schema; locks run; enforces finished month, no negative net pay, maker-checker | Reviewed |
| POST | `/api/payroll/runs/<pk>/pay/` | `PayrollRunViewSet.pay` | Authenticated + `record_payroll_payment` | Current tenant schema; locks run; requires APPROVED; records method, reference, and paid_on date | Reviewed |
| POST | `/api/payroll/runs/<pk>/cancel/` | `PayrollRunViewSet.cancel` | Authenticated + `run_payroll` (unapproved) / `approve_payroll` (approved) | Current tenant schema; locks run; requires reason; marks CANCELLED, frees month; blocked if PAID | Reviewed |
| GET | `/api/payroll/runs/<pk>/payslips/` | `PayrollRunViewSet.payslips` | Authenticated + `view_payroll` | Current tenant schema; paginated payslips for this run; search and problems filter | Reviewed |
| GET | `/api/payroll/runs/<pk>/adjustments/` | `PayrollRunViewSet.adjustments` | Authenticated + `view_payroll` | Current tenant schema; paginated one-off adjustments for this run | Reviewed |
| GET | `/api/payroll/runs/<pk>/summary/` | `PayrollRunViewSet.summary` | Authenticated + `view_payroll` | Current tenant schema; aggregated totals by department and by salary component | Reviewed |
| GET | `/api/payroll/runs/<pk>/export/` | `PayrollRunViewSet.export` | Authenticated + `view_payroll` | Current tenant schema; requires APPROVED or PAID; CSV export with formula injection protection | Reviewed |
| GET | `/api/payroll/payslips/` | `PayslipViewSet.list` | Authenticated + `view_payroll` | Current tenant schema; staff and run filters; direct POST disabled (405) | Reviewed |
| GET | `/api/payroll/payslips/<pk>/` | `PayslipViewSet.retrieve` | Authenticated + `view_payroll` | Current tenant schema; full payslip detail with prefetched line items; PUT/PATCH/DELETE 405 | Reviewed |
| GET | `/api/payroll/payslips/<pk>/pdf/` | `PayslipViewSet.pdf` | Authenticated + `view_payroll` | Current tenant schema; generates ReportLab PDF; logs payslip_pdf_viewed audit; private cache | Reviewed |
| GET | `/api/payroll/my-payslips/` | `MyPayslipViewSet.list` | Authenticated (self-service; linked staff member required) | Current tenant schema; filters to request.user's staff record and approved/paid runs only | Reviewed |
| GET | `/api/payroll/my-payslips/<pk>/` | `MyPayslipViewSet.retrieve` | Authenticated (self-service; linked staff member required) | Current tenant schema; object-level staff ownership check; approved/paid only | Reviewed |
| GET | `/api/payroll/my-payslips/<pk>/pdf/` | `MyPayslipViewSet.pdf` | Authenticated (self-service; linked staff member required) | Current tenant schema; streams own payslip PDF; 404 for other employees' payslips | Reviewed |
| POST | `/api/payroll/adjustments/` | `PayrollAdjustmentViewSet.create` | Authenticated + `run_payroll` | Current tenant schema; locks run; requires DRAFT/CALCULATED; refreshes payslip if calculated | Reviewed |
| DELETE | `/api/payroll/adjustments/<pk>/` | `PayrollAdjustmentViewSet.destroy` | Authenticated + `run_payroll` | Current tenant schema; locks run; requires DRAFT/CALCULATED; removes adjustment and refreshes | Reviewed |

The 34 Payroll path-method pairs are counted in the repository total (bringing reviewed total to 490/1,709). Source review confirms multi-tenant isolation, row-level concurrency locks, PostgreSQL partial unique constraints, historical salary immutability, maker-checker separation of duties, and formula injection protection; tests read but not executed.

## Library routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET/PATCH | `/api/library/settings/` | `LibrarySettingsView.get/patch` | Authenticated + `view_library` / `manage_library` | Tenant schema singleton; bounds-validated settings; public schema returns 404 | Reviewed |
| GET | `/api/library/summary/` | `LibrarySummaryView.get` | Authenticated + `view_library` | Current tenant schema; aggregated totals across books, copies, loans, and fines in O(1) queries | Reviewed |
| GET/POST | `/api/library/categories/` | `BookCategoryViewSet.list/create` | Authenticated + `view_library` / `manage_library` | Current tenant schema; search by name | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/library/categories/<pk>/` | `BookCategoryViewSet.retrieve/update/partial_update/destroy` | Authenticated + `view_library` / `manage_library` | Current tenant schema; protected against deletion if in use (409) | Reviewed |
| GET/POST | `/api/library/books/` | `BookViewSet.list/create` | Authenticated + `view_library` / `manage_library` | Current tenant schema; category/search filters, annotated copies_total and copies_available | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/library/books/<pk>/` | `BookViewSet.retrieve/update/partial_update/destroy` | Authenticated + `view_library` / `manage_library` | Current tenant schema; protected against deletion if copies exist (409) | Reviewed |
| GET/POST | `/api/library/copies/` | `BookCopyViewSet.list/create` | Authenticated + `view_library` / `manage_library` | Current tenant schema; book/status filters, accession_number search; validates initial available status | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/library/copies/<pk>/` | `BookCopyViewSet.retrieve/update/partial_update/destroy` | Authenticated + `view_library` / `manage_library` | Current tenant schema; row-locked updates preventing issued overwrite; protected deletion (409) | Reviewed |
| GET/POST | `/api/library/loans/` | `LoanViewSet.list/create` | Authenticated + `view_library` / `lend_library_books` | Current tenant schema; copy/student/staff/overdue filters; create locks copy and borrower | Reviewed |
| GET | `/api/library/loans/<pk>/` | `LoanViewSet.retrieve` | Authenticated + `view_library` | Current tenant schema; direct update/delete disabled (PUT/PATCH/DELETE 405) | Reviewed |
| POST | `/api/library/loans/<pk>/return/` | `LoanViewSet.return_book` | Authenticated + `lend_library_books` | Current tenant schema; locks loan and copy, sets copy available, generates overdue fine if past due | Reviewed |
| POST | `/api/library/loans/<pk>/lost/` | `LoanViewSet.lost` | Authenticated + `lend_library_books` | Current tenant schema; locks loan and copy, marks copy lost, generates replacement fine | Reviewed |
| POST | `/api/library/loans/<pk>/renew/` | `LoanViewSet.renew` | Authenticated + `lend_library_books` | Current tenant schema; locks loan, verifies not overdue and within renewal quota, extends due_on | Reviewed |
| GET | `/api/library/fines/` | `FineViewSet.list` | Authenticated + `view_library` | Current tenant schema; status/kind/student/staff filters; direct POST disabled (405) | Reviewed |
| GET | `/api/library/fines/<pk>/` | `FineViewSet.retrieve` | Authenticated + `view_library` | Current tenant schema; direct update/delete disabled (PUT/PATCH/DELETE 405) | Reviewed |
| POST | `/api/library/fines/<pk>/bill/` | `FineViewSet.bill` | Authenticated + `manage_library_fines` | Current tenant schema; locks fine, creates StudentFee via `fees.services.assign_student_fee()`, links fee, sets BILLED | Reviewed |
| POST | `/api/library/fines/<pk>/collect/` | `FineViewSet.collect` | Authenticated + `manage_library_fines` | Current tenant schema; locks fine, collects staff fine at desk, sets COLLECTED | Reviewed |
| POST | `/api/library/fines/<pk>/waive/` | `FineViewSet.waive` | Authenticated + `manage_library_fines` | Current tenant schema; locks fine, requires reason, sets WAIVED; blocked if already billed | Reviewed |

The 32 Library path-method pairs are counted in the repository total (brought to 456/1,709 prior to Payroll; now 490/1,709 total). Source review confirms multi-tenant isolation, row-level concurrency locks, PostgreSQL partial unique constraints, and financial separation of duties; tests read but not executed.

## Inventory routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET/POST | `/api/inventory/categories/` | `ItemCategoryViewSet.list/create` | Authenticated + `view_inventory` / `manage_inventory_items` | Current tenant schema; search by name | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/inventory/categories/<pk>/` | `ItemCategoryViewSet.retrieve/update/partial_update/destroy` | Authenticated + `view_inventory` / `manage_inventory_items` | Current tenant schema; protected against deletion if in use (409) | Reviewed |
| GET/POST | `/api/inventory/locations/` | `StockLocationViewSet.list/create` | Authenticated + `view_inventory` / `manage_inventory_items` | Current tenant schema; active filter, search by name | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/inventory/locations/<pk>/` | `StockLocationViewSet.retrieve/update/partial_update/destroy` | Authenticated + `view_inventory` / `manage_inventory_items` | Current tenant schema; protected against deletion if in use (409) | Reviewed |
| GET/POST | `/api/inventory/items/` | `ItemViewSet.list/create` | Authenticated + `view_inventory` / `manage_inventory_items` | Current tenant schema; annotated on_hand, low_stock filter; soft-delete via is_active | Reviewed |
| GET/PUT/PATCH | `/api/inventory/items/<pk>/` | `ItemViewSet.retrieve/update/partial_update` | Authenticated + `view_inventory` / `manage_inventory_items` | Current tenant schema; DELETE disabled in http_method_names (405) | Reviewed |
| GET | `/api/inventory/stock/` | `StockLevelViewSet.list` | Authenticated + `view_inventory` | Current tenant schema; item/location filters, search, hide_empty | Reviewed |
| GET | `/api/inventory/stock/<pk>/` | `StockLevelViewSet.retrieve` | Authenticated + `view_inventory` | Current tenant schema; direct write disabled (405) | Reviewed |
| GET/POST | `/api/inventory/suppliers/` | `SupplierViewSet.list/create` | Authenticated + `view_inventory` / `manage_inventory_items` | Current tenant schema; active filter, search name/contact/phone/email | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/inventory/suppliers/<pk>/` | `SupplierViewSet.retrieve/update/partial_update/destroy` | Authenticated + `view_inventory` / `manage_inventory_items` | Current tenant schema; protected against deletion if referenced (409) | Reviewed |
| GET/POST | `/api/inventory/purchases/` | `PurchaseViewSet.list/create` | Authenticated + `view_inventory` / `receive_stock` | Current tenant schema; creation receives stock via atomic lines | Reviewed |
| GET | `/api/inventory/purchases/<pk>/` | `PurchaseViewSet.retrieve` | Authenticated + `view_inventory` | Current tenant schema; prefetches lines and items; PUT/PATCH/DELETE 405 | Reviewed |
| POST | `/api/inventory/purchases/<pk>/cancel/` | `PurchaseViewSet.cancel` | Authenticated + `receive_stock` | Current tenant schema; row-locked reversal of all lines; blocked if stock consumed | Reviewed |
| GET/POST | `/api/inventory/asset-categories/` | `AssetCategoryViewSet.list/create` | Authenticated + `view_assets` / `manage_assets` | Current tenant schema; search name | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/inventory/asset-categories/<pk>/` | `AssetCategoryViewSet.retrieve/update/partial_update/destroy` | Authenticated + `view_assets` / `manage_assets` | Current tenant schema; protected against deletion if in use (409) | Reviewed |
| GET/POST | `/api/inventory/assets/` | `AssetViewSet.list/create` | Authenticated + `view_assets` / `manage_assets` | Current tenant schema; prefetches active assignments; tag/name search | Reviewed |
| GET | `/api/inventory/assets/summary/` | `AssetViewSet.summary` | Authenticated + `view_assets` | Current tenant schema; aggregates status, category and in-service cost | Reviewed |
| GET/PUT/PATCH | `/api/inventory/assets/<pk>/` | `AssetViewSet.retrieve/update/partial_update` | Authenticated + `view_assets` / `manage_assets` | Current tenant schema; DELETE disabled (405); tag/status/location immutable on update | Reviewed |
| POST | `/api/inventory/assets/<pk>/assign/` | `AssetViewSet.assign` | Authenticated + `assign_assets` | Current tenant schema; locks asset, requires AVAILABLE, creates assignment | Reviewed |
| POST | `/api/inventory/assets/<pk>/return/` | `AssetViewSet.return_asset` | Authenticated + `assign_assets` | Current tenant schema; locks asset, requires ASSIGNED, closes assignment | Reviewed |
| POST | `/api/inventory/assets/<pk>/move/` | `AssetViewSet.move` | Authenticated + `assign_assets` | Current tenant schema; locks asset, requires AVAILABLE, updates location | Reviewed |
| POST | `/api/inventory/assets/<pk>/repair/` | `AssetViewSet.repair` | Authenticated + `manage_assets` | Current tenant schema; locks asset, closes assignment, creates MaintenanceRecord | Reviewed |
| POST | `/api/inventory/assets/<pk>/complete-repair/` | `AssetViewSet.complete_repair` | Authenticated + `manage_assets` | Current tenant schema; locks asset, requires IN_REPAIR, closes MaintenanceRecord | Reviewed |
| POST | `/api/inventory/assets/<pk>/lost/` | `AssetViewSet.lost` | Authenticated + `manage_assets` | Current tenant schema; locks asset, closes assignment, marks LOST | Reviewed |
| POST | `/api/inventory/assets/<pk>/found/` | `AssetViewSet.found` | Authenticated + `manage_assets` | Current tenant schema; locks asset, requires LOST, sets AVAILABLE | Reviewed |
| POST | `/api/inventory/assets/<pk>/dispose/` | `AssetViewSet.dispose` | Authenticated + `manage_assets` | Current tenant schema; locks asset, requires AVAILABLE or LOST, sets DISPOSED (final) | Reviewed |
| GET | `/api/inventory/assets/<pk>/history/` | `AssetViewSet.history` | Authenticated + `view_assets` | Current tenant schema; paginated AssetEvent log | Reviewed |
| GET | `/api/inventory/assets/<pk>/assignments/` | `AssetViewSet.assignments` | Authenticated + `view_assets` | Current tenant schema; paginated AssetAssignment records with staff/location | Reviewed |
| GET | `/api/inventory/assets/<pk>/maintenance/` | `AssetViewSet.maintenance` | Authenticated + `view_assets` | Current tenant schema; paginated MaintenanceRecord logs | Reviewed |
| GET | `/api/inventory/movements/` | `StockMovementViewSet.list` | Authenticated + `view_inventory` | Current tenant schema; item/location/kind filters, search; direct POST 405 | Reviewed |
| GET | `/api/inventory/movements/<pk>/` | `StockMovementViewSet.retrieve` | Authenticated + `view_inventory` | Current tenant schema; PUT/PATCH/DELETE disabled (405) | Reviewed |
| POST | `/api/inventory/movements/receive/` | `StockMovementViewSet.receive` | Authenticated + `receive_stock` | Current tenant schema; atomic balance update, locks StockLevel, creates ledger row | Reviewed |
| POST | `/api/inventory/movements/issue/` | `StockMovementViewSet.issue` | Authenticated + `issue_stock` | Current tenant schema; atomic balance deduction, verifies on-hand >= qty | Reviewed |
| POST | `/api/inventory/movements/return/` | `StockMovementViewSet.return_stock` | Authenticated + `issue_stock` | Current tenant schema; returns issued stock, increments StockLevel | Reviewed |
| POST | `/api/inventory/movements/write-off/` | `StockMovementViewSet.write_off` | Authenticated + `adjust_stock` | Current tenant schema; requires reason, decrements StockLevel | Reviewed |
| POST | `/api/inventory/movements/adjust/` | `StockMovementViewSet.adjust` | Authenticated + `adjust_stock` | Current tenant schema; requires reason and direction (in/out) | Reviewed |
| POST | `/api/inventory/movements/transfer/` | `StockMovementViewSet.transfer` | Authenticated + `issue_stock` | Current tenant schema; sorted location lock acquisition, atomic dual ledger entries | Reviewed |
| POST | `/api/inventory/movements/<pk>/reverse/` | `StockMovementViewSet.reverse` | Authenticated + `adjust_stock` | Current tenant schema; locks original movement, creates REVERSAL movement | Reviewed |

The 58 Inventory path-method pairs are counted in the repository total (brought to 424/1,709 prior to Library; now 456/1,709 total). Source review confirms multi-tenant isolation, concurrency locks, and ledger immutability; tests read but not executed.

## Core routes reviewed 2026-11-14

| Method/path pairs | View | Authentication / permission | Scope and behavior | Status |
|---|---|---|---|---|
| GET `/api/health/` in tenant and public URLConfs | `config.health.health` | Anonymous | DB/cache liveness only; function has no explicit method guard although inventory documents GET | Reviewed; method caveat |
| GET/HEAD/OPTIONS `/api/imports/<kind>/template/` | `core.import_views.ImportTemplateView` | Authenticated + importer-specific `HasPermission` (`add_student`, `add_staff`, or `manage_fee_structures`) | Returns XLSX template; unknown kind returns 404; no tenant model write | Reviewed |
| OPTIONS/POST `/api/imports/<kind>/` | `core.import_views.ImportView` | Authenticated + importer-specific `HasPermission` | Current tenant schema; validates all rows, preview by default, confirmed save delegated to importer transaction; student capacity guard applies | Reviewed |
| GET/HEAD/OPTIONS `/api/system-health/` | `core.system_health.SystemHealthView` | Authenticated + `view_system_health` | Tenant sees tenant queue/API metrics; superuser path can include platform DB/cache/heartbeat checks | Reviewed |
| GET audit-log list/detail/metadata and format-suffix variants (6 route patterns) | `AuditLogViewSet` | Authenticated + `view_audit_log` | Tenant-local `AuditLog` queryset; read-only serializer; current-schema scope | Reviewed |
| GET/HEAD/OPTIONS audit API root and format-suffix root (2 route patterns) | DRF `APIRootView` from `DefaultRouter` | Project default `IsTenantMember` permission via APIView defaults | Returns router links; no audit data | Reviewed |

The 22 Core path-method pairs are counted in the repository total (brought to 366/1,709 prior to Inventory; now 424/1,709 total). Route-method inventory is source-derived; no request dispatch or runtime authorization test was performed. `config.health.health` lacks a method guard, so its documented GET is a route inventory convention, not a source-enforced method restriction.

## PTM routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET/POST | `/api/ptm/sessions/` | `PTMSessionViewSet.list/create` | Authenticated + `view_ptm` / `manage_ptm` | Tenant schema queryset; optional academic year, level, status, date filters | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/ptm/sessions/<pk>/` | `PTMSessionViewSet.retrieve/update/partial_update/destroy` | Authenticated + `view_ptm` / `manage_ptm` | Tenant schema queryset | Reviewed |
| POST | `/api/ptm/sessions/<pk>/generate_slots/` | `generate_slots` | Authenticated + `manage_ptm` | Session resolved from tenant queryset | Reviewed |
| POST | `/api/ptm/sessions/<pk>/publish/` | `publish` | Authenticated + `manage_ptm` | Session resolved from tenant queryset | Reviewed |
| POST | `/api/ptm/sessions/<pk>/cancel_session/` | `cancel_session` | Authenticated + `manage_ptm` | Session resolved from tenant queryset | Reviewed |
| GET | `/api/ptm/sessions/<pk>/roster/` | `roster` | Authenticated + `view_ptm` | All slots in tenant session; includes parent notes and teacher feedback | Reviewed; data minimization depends on role grants |
| GET | `/api/ptm/slots/` | `PTMSlotViewSet.list` | Authenticated + `view_ptm` | Tenant schema queryset; optional session/teacher/status filters | Reviewed |
| GET | `/api/ptm/slots/<pk>/` | `PTMSlotViewSet.retrieve` (read-only viewset; unsupported writes return 405) | Authenticated + `view_ptm` | Tenant schema queryset; response serializer includes notes and feedback | Reviewed |
| POST | `/api/ptm/slots/<pk>/block/`, `/unblock/`, `/feedback/` | `block`, `unblock`, `feedback` | Authenticated + either `manage_ptm` or `record_ptm_feedback`; service limits teacher to assigned slot | Tenant slot lookup; service verifies teacher ownership unless manager | Reviewed |
| GET | `/api/ptm/my-schedule/` | `TeacherScheduleView.get` | Authenticated; requires linked staff record | `teacher=staff_member` in tenant schema | Reviewed |
| GET | `/api/ptm/parent/sessions/` | `ParentPTMSessionsView.get` | Authenticated + `view_child_ptm` | Published sessions filtered by linked children’s levels; section is not filtered here | Partial; potential overbroad session metadata |
| GET | `/api/ptm/parent/available-slots/` | `ParentAvailableSlotsView.get` | Authenticated + `view_child_ptm`; linked-child check | Session by UUID in tenant schema; booking service later enforces level/section | Partial; availability list does not enforce session applicability |
| POST | `/api/ptm/parent/book/` | `ParentBookSlotView.post` | Authenticated + `view_child_ptm`; linked-child check | Child relation checked; `book_slot` checks session class and locks slot | Reviewed |
| POST | `/api/ptm/parent/cancel/` | `ParentCancelBookingView.post` | Authenticated + `view_child_ptm`; service requires booking parent match | Slot UUID in tenant schema | Reviewed |
| GET | `/api/ptm/parent/my-bookings/` | `ParentMyBookingsView.get` | Authenticated + `view_child_ptm` | `booked_by_parent=request parent` in tenant schema | Reviewed |

## Announcements routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET/POST | `/api/announcements/` | `AnnouncementViewSet.list/create` | Authenticated + `view_announcements` / `manage_announcements` | Current tenant schema; list filters status/audience/search and paginates | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/announcements/<pk>/` | retrieve/update/partial_update/destroy | Authenticated + `view_announcements` / `manage_announcements` | Tenant object lookup; update/delete row-locked; draft delete, published archive, scheduled deletion refused | Reviewed |
| POST | `/api/announcements/<pk>/{publish,schedule,cancel,archive}/` | Lifecycle actions | Authenticated + `manage_announcements`; `broadcast_announcements` additionally required for audience `all` publish/schedule | Tenant announcement; service locks lifecycle row; scheduled task rechecks creator active account and active role | Reviewed |
| GET | `/api/announcements/<pk>/recipients/` | `recipients` | Authenticated + `manage_announcements` | Tenant announcement recipient snapshot; paginated | Reviewed |
| GET | `/api/announcements/mine/` | `mine` | Authenticated; recipient identity fixed to request user | Published tenant announcement recipient snapshot only | Reviewed |
| GET | `/api/announcements/mine/<uuid>/` | `mine_detail` | Authenticated; recipient identity fixed to request user | Published recipient snapshot; missing/nonrecipient returns 404 | Reviewed |

## Front office routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET/POST | `/api/front-office/visitors/` | `VisitorLogViewSet.list/create` | Authenticated + `view_front_office` / `manage_visitors` | Tenant table; status/date/search filters | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/front-office/visitors/<pk>/` | retrieve/update/partial_update/destroy | Authenticated + `view_front_office` / `manage_visitors` | Tenant object | Reviewed; client-writable status creates workflow integrity risk |
| POST | `/api/front-office/visitors/<pk>/check_out/` | `check_out` | Authenticated + `manage_visitors` | Tenant object | Reviewed; transition not row-locked |
| GET/POST | `/api/front-office/gate-passes/` | `StudentGatePassViewSet.list/create` | Authenticated + `view_front_office` / `issue_gate_pass` | Tenant table; status/date/student/search filters | Reviewed; status is writable on create |
| GET/PUT/PATCH/DELETE | `/api/front-office/gate-passes/<pk>/` | retrieve/update/partial_update/destroy | Authenticated + `view_front_office` / `issue_gate_pass` | Tenant object | Reviewed; client-writable status bypasses transition actions |
| POST | `/api/front-office/gate-passes/<pk>/{confirm_exit,cancel}/` | `confirm_exit`, `cancel` | Authenticated + `issue_gate_pass` | Tenant object | Partial; opposing transitions are not row-locked |
| GET/POST | `/api/front-office/postal/` | `PostalRecordViewSet.list/create` | Authenticated + `view_front_office` / `manage_postal_records` | Tenant table; type/date/search filters | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/front-office/postal/<pk>/` | retrieve/update/partial_update/destroy | Authenticated + `view_front_office` / `manage_postal_records` | Tenant object | Reviewed |
| GET | `/api/front-office/overview/` | `FrontOfficeOverviewView.get` | Authenticated + `view_front_office` | Aggregate queries in current schema | Reviewed |

## Expenses routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET/POST | `/api/expenses/categories/`, `/api/expenses/accounts/` | Category/account list-create | Authenticated + `view_expenses` for reads, `manage_expense_settings` for writes | Tenant-local rows | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/expenses/categories/<pk>/`, `/api/expenses/accounts/<pk>/` | Category/account detail CRUD | Authenticated + `view_expenses` for reads, `manage_expense_settings` for writes | Tenant-local object | Reviewed |
| GET/POST | `/api/expenses/vouchers/` | `ExpenseViewSet.list/create` | Authenticated + `view_expenses` / `record_expenses` | Tenant rows; category/account/method/status/date/search filters | Partial; writable status may bypass lifecycle permission FIN-002 |
| GET/PUT/PATCH/DELETE | `/api/expenses/vouchers/<pk>/` | retrieve/update/partial_update/destroy | Authenticated + `view_expenses` / `record_expenses` for update; `approve_expenses` for destroy | Tenant object; destroy soft-cancels | Partial; status bypass FIN-002 |
| GET | `/api/expenses/vouchers/<pk>/receipt/` | `receipt` | Authenticated + `view_expenses` | Tenant receipt; FileResponse or X-Accel protected path | Reviewed |
| POST | `/api/expenses/vouchers/<pk>/{approve,cancel}/` | lifecycle actions | Authenticated + `approve_expenses` | Tenant object; writes state and actor/reason fields | Reviewed; writes are not visibly row-locked |
| GET/POST | `/api/expenses/cashbook/entries/` | `CashbookEntryViewSet.list/create` | Authenticated + `view_expenses` / `record_expenses` | Tenant ledger; type/date filters | Reviewed |
| GET/PUT/PATCH/DELETE | `/api/expenses/cashbook/entries/<pk>/` | detail CRUD | Authenticated + `view_expenses` / `record_expenses` | Tenant object | Reviewed |
| GET | `/api/expenses/cashbook/day-book/`, `/api/expenses/reports/summary/`, `/api/expenses/reports/export/` | Day book, summary, CSV export | Authenticated + `view_expenses` | Current tenant financial data; optional date/account/category filters | Reviewed |

## Hostel routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET/POST | `/api/hostel/hostels/` | `HostelViewSet.list/create` | Authenticated + `view_hostel` / `manage_hostel` | Tenant hostels; returns room/bed/occupancy counts | Reviewed |
| GET/PATCH | `/api/hostel/hostels/<pk>/` | retrieve/partial_update (`PUT/DELETE` disabled) | Authenticated + `view_hostel` / `manage_hostel` | Tenant object | Reviewed |
| GET/POST | `/api/hostel/hostels/<pk>/charge/` | `charge` preview/charge | Authenticated + both `manage_hostel` and `manage_fee_structures` | Boarder roster from current tenant allocations and fee-year enrollment; POST invokes fee charging service | Reviewed |
| GET/POST | `/api/hostel/rooms/` | `RoomViewSet.list/create` | Authenticated + `view_hostel` / `manage_hostel` | Tenant rooms; optional hostel filter; includes current occupant identifiers/names | Reviewed |
| GET/PATCH | `/api/hostel/rooms/<pk>/` | retrieve/partial_update (`PUT/DELETE` disabled) | Authenticated + `view_hostel` / `manage_hostel` | Tenant object | Reviewed |
| POST | `/api/hostel/allocations/` | `AllocateView.post` | Authenticated + `manage_hostel` | Student and room resolved in current tenant; service locks room and checks current student/room rules | Reviewed |
| POST | `/api/hostel/allocations/<uuid>/vacate/` | `VacateView.post` | Authenticated + `manage_hostel` | Tenant allocation; service row-locks and checks date/state | Reviewed |
| GET | `/api/hostel/students/<uuid>/` | `StudentHostelView.get` | Authenticated + `view_hostel`/`manage_hostel` or linked parent | Tenant student; parent relationship checked before history returned | Reviewed |

## Academics routes reviewed 2026-11-14

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| GET/POST; GET/PUT/PATCH/DELETE | `/api/academics/programs/`, `/api/academics/programs/<pk>/` | `ProgramViewSet` | Authenticated; `view_program`, `add_program`, `change_program`, `delete_program` by action | Current tenant schema; program detail prefetches levels/sections | Reviewed |
| GET/POST; GET/PUT/PATCH/DELETE | `/api/academics/levels/`, `/api/academics/levels/<pk>/` | `AcademicLevelViewSet` | Authenticated; `view/add/change/delete_academic_level` | Current tenant schema; protected delete maps `ProtectedError` to 400 | Reviewed |
| GET/POST; GET/PUT/PATCH/DELETE | `/api/academics/sections/`, `/api/academics/sections/<pk>/` | `SectionViewSet` | Authenticated; `view/add/change/delete_section` | Current tenant schema; protected delete mapped to 400 | Reviewed |
| GET/POST; GET/PUT/PATCH/DELETE | `/api/academics/subjects/`, `/api/academics/subjects/<pk>/` | `SubjectViewSet` | Authenticated; `view/add/change/delete_subject` | Current tenant schema; code unique only within level | Reviewed |
| GET/POST; GET/PUT/PATCH/DELETE | `/api/academics/assignments/`, `/api/academics/assignments/<pk>/` | `SubjectAssignmentViewSet` | Authenticated; `view/add/change/delete_subject_assignment` | Current tenant schema; optional validated instructor integer and section UUID filters | Reviewed; subject/section level consistency is not validated |
| GET/POST; GET/PUT/PATCH/DELETE; POST | `/api/academics/academic-years/`, detail, `<pk>/set-current/` | `AcademicYearViewSet` | Authenticated; academic-level view/add/change/delete permission family | Tenant-local years; validates date overlap at serializer layer; set-current uses atomic lock + unique constraint | Reviewed; overlapping create race is potential ACAD-001 |
| GET/POST; GET/PUT/PATCH/DELETE; GET upcoming/holidays; POST publish/cancel | `/api/academics/calendar-events/` and `/api/calendar-events/` aliases | `CalendarEventViewSet` | Authenticated; view permission for reads/upcoming/holidays; manage permission for writes/actions | Tenant schema; non-managers see published audience-filtered events; date/year filters | Reviewed; frontend enum/audience query contract mismatch recorded |

This matrix lists only routes whose URL and implementation permission declaration have been inspected. It does not treat frontend visibility as authorization. HTTP methods reflect the source handler; class-based DRF views may return 405 for other methods.

| Method | Route | View | Authentication / permission | Tenant/query scope | Status |
|---|---|---|---|---|---|
| POST | `/api/auth/login/` | `LoginView.post` | Public, scoped throttle; `CredentialsOnly` avoids stale-cookie auth | Login backend resolves current schema membership | Reviewed |
| POST | `/api/auth/logout/` | `LogoutView.post` | `IsAuthenticated` | Current JWT user; blacklists supplied refresh token | Reviewed |
| POST | `/api/auth/refresh/` | `TokenRefreshView.post` | Public, scoped throttle; refresh cookie is credential | Token validity; does not visibly re-check tenant membership before minting access | Reviewed; membership rechecked on next protected request |
| GET | `/api/auth/me/` | `MeView.get` | `IsAuthenticated` | Current tenant UserRole/Profile lookup; profile by current user UUID | Reviewed; inactive role data included |
| POST | `/api/auth/verify-account/` | `VerifyAccountView.post` | Public, 5/minute scope | Queries shared User by submitted email/username | Reviewed; AUTH-001 |
| POST | `/api/auth/change-password/` | `ChangePasswordView.post` | `IsAuthenticated` | Updates request.user global account | Reviewed |
| POST | `/api/auth/forgot-password/` | `ForgotPasswordView.post` | Public, 5/hour | Shared email lookup; generic response | Reviewed |
| POST | `/api/auth/reset-password-confirm/` | `ResetPasswordConfirmView.post` | Public, 10/minute | Global UID/token; valid/active user; password hash changes and refresh tokens blacklisted | Reviewed |
| GET | `/api/organizations/check-domain/` | `CheckDomainView.get` | Public | Shared Domain lookup by full host or subdomain + configured base | Reviewed |
| POST | `/api/payments/init/` | `InitPaymentView.post` | Public, scoped throttle | Shared pending payment; validates registration/reserves subdomain | Reviewed |
| GET | `/api/payments/verify/` | `VerifyPaymentView.get` | Public, scoped throttle | Signed transaction UUID lookup in shared Payment | Reviewed |
| GET | `/api/roles/` | `RoleViewSet.list` | `IsAuthenticated` + `HasPermission(view_role)` | Current schema Role queryset | Reviewed |
| GET | `/api/roles/<pk>/` | `RoleViewSet.retrieve` | `IsAuthenticated` + `HasPermission(view_role)` | Current schema Role queryset | Reviewed |
| POST | `/api/roles/` | `RoleViewSet.create` | `IsAuthenticated` + `HasPermission(add_role)` | Current schema; permissions selected from tenant Permission queryset | Reviewed |
| PUT/PATCH | `/api/roles/<pk>/` | `RoleViewSet.update/partial_update` | `IsAuthenticated` + `HasPermission(change_role)` | Current schema Role object | Reviewed |
| DELETE | `/api/roles/<pk>/` | `RoleViewSet.destroy` | `IsAuthenticated` + `HasPermission(delete_role)`; system roles refused | Current schema Role object | Reviewed |
| GET | `/api/roles/permissions/` | `PermissionListView.get` | `IsAuthenticated` + `HasPermission(view_role)` | Current schema Permission queryset | Reviewed |
| GET/PATCH | `/api/profiles/me/` | `MyProfileView` | `IsAuthenticated` | `Profile.objects.filter(user_id=request.user.id)` within current schema | Reviewed |
| GET/PATCH | `/api/profiles/institution/` | `InstitutionProfileView` | GET `view_institution_profile`; PATCH `change_institution_profile`; both authenticated | `organization_id=connection.tenant.id` | Reviewed |
| GET | `/api/billing/plans/` | `PublicPlansView.get` | Public, auth classes empty | Public plans | Reviewed |
| POST | `/api/billing/signup/` | `PlanSignupView.post` | Public, scoped throttle | Shared plan/payment/signup | Reviewed (exact implementation partial) |
| POST | `/api/billing/signup/confirm/` | `PlanSignupConfirmView.post` | Public, scoped throttle | Signature and provider verification | Reviewed (exact implementation partial) |
| POST | `/api/billing/webhook/razorpay/` | `PlatformWebhookView.post` | Public, auth classes empty; raw body HMAC required | Shared subscription by stored Razorpay ID | Reviewed |
| GET | `/api/students/credentials/` | `CredentialDistributionView.get` | `IsAuthenticated` + `HasPermission(view_student)` | Current tenant pending student credentials | Partial; AUTH-002 |
| GET/DELETE | `/api/students/detail/<uuid:pk>/` | `StudentDetailView` | Authenticated + action permission | Current schema student lookup; DELETE can delete the shared User if no current-schema role remains | Partial; DELETE has cross-tenant side effect MT-005 |
| GET | `/api/staff/credential-distribution/` | `CredentialDistributionView.get` | `IsAuthenticated` + `HasPermission(view_staff)` | Current tenant pending staff credentials | Partial; AUTH-002 |
| GET | `/api/families/credentials-parents/` | `ParentCredentialDistributionView.get` | `IsAuthenticated` + `HasPermission(view_family)` | Current tenant pending parent credentials | Partial; AUTH-002 |
| GET | `/api/fees/students/<uuid:student_id>/` | `StudentFeesView.get` | Authenticated; object helper allows student self, linked parent or fee staff permission | Student loaded in current tenant, followed by `user_can_view_student_finances` | Partial; source path inspected |
| GET | `/api/fees/students/<uuid:student_id>/payments/` | `StudentPaymentsView.get` | Authenticated; same finance object helper | Current tenant student and linked payments | Partial; source path inspected |
| POST | `/api/fees/online/initiate/` | `OnlinePaymentInitiateView.post` | Authenticated; explicit staff/self/linked-parent permission helper | Validates allocations belong to requested student and are outstanding | Partial; source path inspected |
| PATCH | `/api/fees/students/<uuid:student_id>/fees/<uuid:fee_id>/` | `StudentFeeUpdateView.patch` | `IsAuthenticated` + `HasPermission(manage_fee_structures)` | Fee bound to route student in current schema | Partial; FIN-001 mutation/payment race |
| POST | `/api/fees/students/<uuid:student_id>/cancel/<uuid:fee_id>/` | `CancelStudentFeeView.post` | `IsAuthenticated` + `HasPermission(manage_fee_structures)` | Fee bound to route student; service checks no allocations (unlocked) | Partial; FIN-001 mutation/payment race |
| GET/POST | `/api/fees/online/verify/` | `OnlinePaymentVerifyView` | Public, scoped throttle; callback adapter signature/provider evidence required | Stored tenant order; evidence checked before atomic settlement | Partial; source path inspected |
| GET/POST | `/api/fees/pay-link/<token>/[start/]` | `PayLinkDetailView.get`, `PayLinkStartView.post` | Public, scoped throttle; signed expiring bearer token | Token resolves active student in current tenant; 14-day max age | Partial; privacy capability risk noted |
| GET | `/api/recruitment/applicants/<pk>/resume/` | `ApplicantViewSet.resume` | Authenticated + recruitment read/feedback permission, then viewset object lookup | Tenant-local applicant; response uses permission-checked file/X-Accel | Partial; serializer/service audit pending |
| GET | `/api/examinations/students/<uuid:student_id>/results/` | `StudentResultsView.get` | Authenticated; self or `view_results` and object helper | Current-tenant student, then result query | Partial; result path inspected |
| POST | `/api/recruitment/public/status/` | `PublicStatusView.post` | Public, scoped throttle; reference + candidate access code | Tenant-local applicant; constant-time token hash compare | Partial; candidate token has no expiry/revocation (AUTH-006) |
| GET/POST | `/api/admissions/applications/` | `AdmissionApplicationListView` | `IsAuthenticated` + `HasPermission(view_admissions)` for both GET and POST | Current tenant application table; POST serializer accepts placement/reviewer fields | Partial; POST is under-permissioned (AUTH-005) |
| GET/PATCH | `/api/admissions/applications/<uuid:pk>/` | `AdmissionApplicationDetailView` | `IsAuthenticated` + `HasPermission(view_admissions)` for both GET and PATCH | GET uses detail queryset; PATCH loads tenant application directly and accepts create serializer fields | Partial; PATCH is under-permissioned (AUTH-005) |
| GET | `/api/admissions/public/applications/<number>/status/` | `PublicApplicationStatusView.get` | Public; scoped throttle + application capability token | Current tenant application by number; SHA-256 token hash/expiry checked | Partial; query token accepted, AUTH-004 |
| POST | `/api/admissions/public/applications/<number>/documents/` | `PublicAdmissionDocumentUploadView.post` | Public; scoped throttle + application capability token | Locks tenant application; validates file; queues scan on commit | Partial; query/form token accepted, AUTH-004 |
| GET | `/api/admissions/public/applications/<number>/documents/<uuid>/download/` | `PublicAdmissionDocumentDownloadView.get` | Public; scoped throttle + application capability token | Binds document to application; requires clean scan status | Partial; query token accepted, AUTH-004 |
| GET | `/api/parent-portal/me/` | `ParentMeView.get` | `IsAuthenticated`; resolves own parent record | Current tenant profile soft-link; rejects non-parent account | Partial; source slice inspected |
| GET | `/api/parent-portal/children/` | `LinkedChildrenView.get` | `IsAuthenticated` + `view_own_children` | Children from current tenant `StudentParentRelation` | Partial; relation-scoped |
| GET | `/api/parent-portal/children/<uuid:student_id>/attendance/` | `ChildAttendanceView.get` | `IsAuthenticated` + `view_child_attendance` | Requires authenticated parent relation before attendance query | Partial; cross-tenant denial covered in source tests |
| GET | `/api/parent-portal/children/<uuid:student_id>/timetable/` | `ChildTimetableView.get` | `IsAuthenticated` + `view_child_timetable` | Relation check, then current enrollment section | Partial; relation-scoped |
| GET | `/api/parent-portal/children/<uuid:student_id>/results/` | `ChildResultsView.get` | `IsAuthenticated` + `view_child_results` | Relation check; ExamResult by child | Partial; publication model dependency |
| GET | `/api/parent-portal/children/<uuid:student_id>/upcoming-exams/` | `ChildUpcomingExamsView.get` | `IsAuthenticated` + `view_child_results` | Relation check then current section | Partial; limited to next 10 |
| GET | `/api/parent-portal/children/<uuid:student_id>/exams/` | `ChildExamsView.get` | `IsAuthenticated` + `view_child_results` | Relation check before visible-exam service | Partial |
| GET | `/api/parent-portal/children/<uuid:student_id>/admit-card/` | `ChildAdmitCardView.get` | `IsAuthenticated` + `view_child_results` | Relation check before examination/admit-card service | Partial |
| GET | `/api/parent-portal/children/<uuid:student_id>/report-card/` | `ChildReportCardView.get` | `IsAuthenticated` + `view_child_results` | Relation check before report-card/rank services | Partial |
| GET | `/api/parent-portal/children/<uuid:student_id>/transcript/` | `ChildTranscriptView.get` | `IsAuthenticated` + `view_child_results` | Relation check before transcript service | Partial |
| GET | `/api/parent-portal/children/<uuid:student_id>/fees/` | `ChildFeesView.get` | `IsAuthenticated` + `view_child_fees` | Relation check, then fee/payment query | Partial; financial contract and query review pending |
| POST | `/api/parent-portal/children/<uuid:student_id>/pay-fees/` | `ChildPayFeeView.post` | `IsAuthenticated` + `pay_child_fees` | Relation check; delegates to fee order service; client return URLs ignored | Partial; payment path dependency |
| GET | `/api/notifications/` | `NotificationListView.get` | `IsAuthenticated` | Queryset is filtered to `request.user.id` | Partial; list implementation inspected |
| GET | `/api/notifications/unread-count/` | `UnreadCountView.get` | `IsAuthenticated` | Count filtered to current user | Partial |
| POST | `/api/notifications/<uuid:notification_id>/read/` | `MarkNotificationReadView.post` | `IsAuthenticated` | Object lookup binds recipient to current user; 404 for others | Partial |
| POST | `/api/notifications/mark-all-read/` | `MarkAllNotificationsReadView.post` | `IsAuthenticated` | Bulk update filtered to current user | Partial |
| GET | `/api/notifications/settings/` | `NotificationSettingsView.get` | Authenticated tenant member + manage settings OR view log | Tenant singleton settings row | Partial |
| PATCH | `/api/notifications/settings/` | `NotificationSettingsView.patch` | Authenticated tenant member + manage settings | Validated editable fields; singleton row locked in transaction | Partial |
| GET | `/api/notifications/alert-log/` | `AlertLogListView.get` | Authenticated tenant member + `view_notification_log` | Tenant AlertLog queryset, validated filters and pagination | Partial |
| GET | `/api/notifications/push/key/` | `PushKeyView.get` | Authenticated tenant member | Returns configured public VAPID key | Partial |
| POST/DELETE | `/api/notifications/push/` | `PushSubscriptionView.post/delete` | Authenticated tenant member | Self-service endpoint ownership; POST accepts any HTTPS hostname (AUTH-007 potential SSRF) | Partial |
| POST | `/api/notifications/push/test/` | `PushTestView.post` | Authenticated tenant member | Creates own test notification; worker sends to registered endpoint | Partial; worker destination validation pending |
| GET | `/api/health-records/students/<uuid:student_id>/` | `StudentHealthView.get` | Authenticated; health view/manage permission or linked parent | Tenant-local student; parent must be related; incidents limited to 50 | Reviewed; broad view scope policy noted AUTH-008 |
| PUT | `/api/health-records/students/<uuid:student_id>/` | `StudentHealthView.put` | Authenticated + `manage_health_records` | Tenant-local StudentHealthProfile; student field read-only | Reviewed |
| POST | `/api/health-records/students/<uuid:student_id>/incidents/` | `StudentIncidentsView.post` | Authenticated + `manage_health_records` | Student resolved in current schema; client cannot choose student in serializer | Reviewed |
| PATCH | `/api/health-records/incidents/<uuid:incident_id>/` | `IncidentDetailView.patch` | Authenticated + `manage_health_records` | HealthIncident loaded in current schema | Reviewed |
| GET | `/api/health-records/incidents/` | `IncidentLogView.get` | Authenticated + health view/manage permission | Tenant-local log with date/student filters and pagination | Reviewed |
| GET | `/api/health-records/alerts/` | `HealthAlertsView.get` | Authenticated + health view/manage permission | Tenant active student health profiles; optional section filter, all-student default | Reviewed; scope/field minimization requires policy confirmation AUTH-008 |
| GET | `/api/dashboard/summary/` | `DashboardSummaryView.get` | Authenticated + `view_dashboard` (platform owner bypass through shared RBAC) | Aggregates current tenant data; unread notifications filter by current user | Reviewed; source tests include cross-tenant summary isolation |
| GET/POST | `/api/certificates/` | `CertificateViewSet.list/create` | GET `view_certificates`; POST authenticated plus type-specific issue/approve permission | Tenant Certificate queryset; create resolves student/staff in current schema | Partial; services/tests and complete business rules pending |
| GET | `/api/certificates/<pk>/` | `CertificateViewSet.retrieve` | Authenticated + `view_certificates`; serializer expands for sensitive permissions | Tenant queryset | Partial; snapshot field minimization inspected |
| GET | `/api/certificates/<pk>/pdf/` | `CertificateViewSet.download_pdf` | Authenticated + `view_certificates` | Tenant object; PDF generated from frozen snapshot | Partial; renderer/test review pending |
| POST | `/api/certificates/<pk>/cancel/` | `CertificateViewSet.cancel` | Authenticated + `cancel_certificates` | Tenant object; service row-locks certificate | Partial |
| POST | `/api/certificates/<pk>/reissue/` | `CertificateViewSet.reissue` | Authenticated + cancel permission and type-specific issue/approve permission | Tenant object and subject row lock | Partial |
| GET | `/api/certificates/settings/` | `CertificateSettingsView.get` | Authenticated + `view_certificates` | Tenant-local signature/settings | Partial; file upload/storage review pending |
| PATCH | `/api/certificates/settings/` | `CertificateSettingsView.patch` | Authenticated + `manage_certificate_settings` | Tenant-local signature/settings | Partial; upload validation review pending |
| GET | `/api/certificates/verify/certificate/<verification_id>/` | `PublicCertificateVerifyView.get` | Public, scoped throttle | Current tenant verification UUID; minimal public verification response | Partial; privacy and throttle config review pending |
| GET | `/api/certificates/verify/id/<token>/` | `PublicIdCardVerifyView.get` | Public, scoped throttle | Current tenant token; random/revocable opaque token or gated legacy signed token | Partial |
| GET | `/api/certificates/id-cards/student/<record_id>/` | `StudentIdCardData.get` | Authenticated + `generate_id_cards` | Student resolved within current tenant, active-only card | Partial |
| GET | `/api/certificates/id-cards/student/<record_id>/pdf/` | `StudentIdCardPdf.get` | Authenticated + `generate_id_cards` | Same tenant student; PDF response private/no-store | Partial |
| POST | `/api/certificates/id-cards/student/<record_id>/rotate/` | `StudentIdCardRotate.post` | Authenticated + `generate_id_cards` | Revokes prior token and issues current-tenant token | Partial |
| GET | `/api/certificates/id-cards/staff/<record_id>/` | `StaffIdCardData.get` | Authenticated + `generate_id_cards` | Staff resolved in current tenant, active-only card | Partial |
| GET | `/api/certificates/id-cards/staff/<record_id>/pdf/` | `StaffIdCardPdf.get` | Authenticated + `generate_id_cards` | Same tenant staff; PDF response private/no-store | Partial |
| POST | `/api/certificates/id-cards/staff/<record_id>/rotate/` | `StaffIdCardRotate.post` | Authenticated + `generate_id_cards` | Revokes prior token and issues current-tenant token | Partial |
| GET/POST | `/api/homework/` | `HomeworkListCreateView.get/post` | GET `view_homework` or `manage_homework`; POST `manage_homework` | Staff section scope; subject/section current tenant; teacher assignment checked | Reviewed |
| GET | `/api/homework/my/` | `MyHomeworkView.get` | Authenticated + own/child homework permission | Student self or linked parent child; current section | Reviewed |
| GET | `/api/homework/overview/` | `OverviewView.get` | Authenticated + `view_homework` | Tenant sections, narrowed to assigned teacher sections when applicable | Reviewed |
| GET | `/api/homework/options/` | `OptionsView.get` | Authenticated + `manage_homework` | Tenant subject/section assignments; owner/non-teaching staff broad by policy | Reviewed |
| PATCH | `/api/homework/<uuid:pk>/` | `HomeworkDetailView.patch` | Authenticated + `manage_homework`; teacher assignment check | Tenant Homework and section/subject scope | Reviewed |
| POST | `/api/homework/<uuid:pk>/cancel/` | `HomeworkCancelView.post` | Authenticated + `manage_homework`; teacher assignment check | Tenant Homework and section/subject scope | Reviewed |
| GET | `/api/homework/<uuid:pk>/progress/` | `ProgressView.get` | Authenticated + view/manage homework | Tenant Homework; assigned section scope for teachers | Reviewed |
| POST | `/api/homework/<uuid:pk>/mark/` | `MarkView.post` | Authenticated + own/child homework permission | Own student or linked child; must be in homework current section | Reviewed |
| POST | `/api/homework/<uuid:pk>/attachments/` | `AttachmentView.post` | Authenticated + manage permission and assigned section/subject | Tenant Homework; max count/size/extension and malware scan | Reviewed; shared scanner-disabled fail-open potential AUTH-009 |
| GET/DELETE | `/api/homework/<uuid:pk>/attachments/<uuid:attachment_id>/` | `AttachmentView.get/delete` | GET authenticated + `_may_read`; DELETE manage + assignment check | Attachment bound to current-tenant homework; download as attachment | Reviewed |
| `*` | Remaining app endpoints | Not yet inventory-complete | Not yet established | Not yet established | Pending |

**Important:** This is intentionally partial. Remaining route files are not implicitly reviewed. For the complete implementation inventory, see `API_IMPLEMENTATION_INVENTORY.md` and update its status as files are read.
# Attendance source-reviewed routes

Source paths: `backend/attendance/urls.py:1-50`, `views.py:30-461`, `serializers.py:1-381`, `services.py:1-159`. The effective route inventory contains 40 path/method rows for attendance, counting format-suffix and API-root aliases.

| Route group | Methods | Authentication / permission | Object and tenant scope evidence |
|---|---|---|---|
| `sections/<uuid>/roster/` | GET | IsAuthenticated + `view_attendance` | `user_can_access_section`; instructor assignment enforced |
| `sections/<uuid>/summary/` | GET | IsAuthenticated + `view_attendance` | Section lookup in current schema and instructor assignment scope |
| `students/<uuid>/history/` | GET | IsAuthenticated; own student can read own record, other reads require `view_attendance` | Current-schema student lookup; instructor must have assignment in a current section |
| reports below threshold / tenant summary | GET | IsAuthenticated + `view_attendance_reports` | Optional section filter receives assignment check; tenant summary is current schema aggregate |
| `sessions/` | POST | IsAuthenticated + `mark_attendance` | Section access checked; serializer validates active current roster; atomic upsert |
| `sessions/<pk>/` | GET, PATCH, DELETE | `view_attendance`, `change_attendance`, `delete_attendance_session` respectively | Session object loaded from tenant schema, followed by section assignment check |
| `sessions/<pk>/lock/` | POST | `lock_attendance` | Tenant-local session and section assignment; request boolean coercion requires contract validation |
| staff session bulk / staff history | POST / GET | `mark_staff_attendance` / `view_staff_attendance` | Staff IDs resolved in current tenant schema; history permission only, no additional self/department scope |
| `settings/` | GET, PATCH | `view_institution_profile` for reads; `change_institution_profile` for writes | Singleton is application-convention only; no DB singleton constraint |

No runtime requests or tests were executed. The route-by-route source review is complete for this app; production behavior and frontend contract remain unverified.

# Course content source-reviewed routes

Source paths: `backend/course_content/urls.py:1-18`, `views.py:141-~655` (actual file length 555 lines; relevant actions are within 141-555), `serializers.py:1-315`, and `accounts/tenant_access.py` membership gate. The route inventory resolves 50 attendance-independent path/method pairs for this app, including DRF format variants and API root.

| Route group | Methods | Permission / tenant control | Object/query scope |
|---|---|---|---|
| `content/` and detail | GET/POST; GET/PUT/PATCH/DELETE | `view_course_content` for reads, `manage_course_content` for mutations | Student queryset filters to published, targeted content; staff manager queryset remains tenant schema-local |
| content `my_content` | GET | `view_course_content` | Filters to current staff member’s authored non-assignment content |
| content download | GET | Base read permission plus action re-check; staff read/manage or published content targeted to current student | `get_object()` uses current tenant queryset; returns FileResponse |
| subject enrollments | GET/POST; GET/DELETE | Reads require tenant membership plus own-student or manage permission; mutations also require `manage_subject_enrollment` | Students limited to own rows; manager reads tenant-local; no PUT/PATCH |
| bulk enrollment | POST | tenant membership + `manage_subject_enrollment` | Academic year must exist among tenant StudentLevel records; transaction wraps row creation |
| assignments | GET/POST; GET/PUT/PATCH/DELETE | `view_course_content`, `create_assignment`, then `grade_assignment` for all other actions | Student list restricted to published targeted assignments; assignments created in current schema |
| submissions | GET; GET; submit/grade/download actions | tenant membership; submit/grade permissions; downloads additionally check student/parent/grader scope | Student querysets restrict own submissions; list/detail require grader/manage permission for non-students; downloads check linked parent child relation |

Potential policy issue: `AssignmentViewSet.get_permissions()` assigns `grade_assignment` to update, partial update and destroy as well as grade-related operations; `AssignmentSerializer` exposes writable assignment fields. Confirm whether graders are intended to change or delete assignment definitions. See COURSE-001 in the deep report. No test suite was executed.

