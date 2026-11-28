# Database Schema and Relationships

## Physical organization

PostgreSQL is configured with `django_tenants.postgresql_backend` and `TenantSyncRouter` in `backend/config/settings.py`. Shared apps are synced to `public`; tenant apps are synced into each school's schema. `organizations.Organization` extends `TenantMixin`, creates a schema automatically, and `organizations.Domain` maps hostnames to organizations. The database therefore holds repeated tenant tables under schemas rather than a single tenant-id column design.

```mermaid
erDiagram
  ORGANIZATION ||--o{ DOMAIN : resolves_host
  USER ||..o{ PROFILE : soft_link_user_id
  USER ||..o{ USER_ROLE : soft_link_user_id
  ROLE ||--o{ USER_ROLE : assigned
  ROLE }o--o{ PERMISSION : grants
  STUDENT ||--o{ STUDENT_LEVEL : enrolled
  ACADEMIC_LEVEL ||--o{ STUDENT_LEVEL : groups
  SECTION ||--o{ STUDENT_LEVEL : places
  STUDENT ||--o{ STUDENT_PARENT_RELATION : linked
  PARENT ||--o{ STUDENT_PARENT_RELATION : guardian
  STUDENT ||--o{ STUDENT_FEE : charged
  FEE_STRUCTURE ||--o{ STUDENT_FEE : defines
  STUDENT_FEE ||--o{ PAYMENT_ALLOCATION : allocated
  PAYMENT ||--o{ PAYMENT_ALLOCATION : settles
  EXAMINATION ||--o{ EXAM_SCHEDULE : schedules
  EXAM_SCHEDULE ||--o{ EXAM_MARK : records
  STUDENT ||--o{ EXAM_MARK : receives
  STAFF_MEMBER ||--o{ PAYSLIP : paid
  PAYROLL_RUN ||--o{ PAYSLIP : groups
```

Dashed conceptual links indicate UUID soft links across schemas; solid links represent typical tenant-schema FK relationships. The diagram is intentionally a domain map: exact `ForeignKey`, `OneToOne`, `ManyToMany`, nullable and delete policies must be read from the named app model definitions.

## Public/shared schema

- `accounts.User`: UUID primary key, unique username/email, Django password hash and account flags. Global authentication identity.
- `organizations.Organization` and `Domain`: school tenant identity, schema name and hostname mapping.
- `payments.Payment`: signup payment lifecycle and provider data.
- `billing.Plan`, `Subscription`, `Invoice`, `InvoiceCounter`: SaaS plan selection and billing state. Subscriptions refer to organization via shared-schema FK; invoices/counters maintain billing records.

These models are in `backend/accounts/models.py`, `organizations/models.py`, `payments/models.py`, `billing/models.py`.

## Tenant-schema domains

### Identity and people

`profiles.Profile` is a tenant profile with `user_id` UUID soft link to shared `accounts.User`; `roles.UserRole` likewise links shared user UUID to local role. This permits a global identity across schools and avoids impossible cross-schema foreign keys. Referential integrity is application-managed; audit commands find orphaned/unlinked references. `students.Student` relates to academic placement through `StudentLevel` / academic structure and has histories/promotion records. `families.Parent` connects to students through `StudentParentRelation` (many-to-many with relationship metadata). `staff.StaffMember` and `Instructor` model staff and teaching assignments. Admissions use enquiry/application/document/interview/activity/seat-limit/required-document records.

### Academic and learning

`academics.Program`, `AcademicLevel`, `Section`, `Subject`, `SubjectAssignment`, `AcademicYear`, `CalendarEvent` form the school academic structure/calendar. `course_content.CourseContent` and `SubjectEnrollment` connect learning materials to subject/academic scope; `Assignment` and `AssignmentSubmission` track assessment submissions. `homework.Homework`, `HomeworkAttachment`, `HomeworkProgress` manage homework and completion. Attendance stores sessions and student/staff attendance. Timetable uses periods, rooms, entries and substitutions.

### Exams

`examinations` has exam type/examination/schedule/component/mark/result/grading and settings models, plus moderation (`ExamMarkChange`), rechecks, co-scholastic grades, exam seating/invigilation, malpractice, supplementary candidates and room reports. `question_bank` organizes chapters/topics/questions, versions/reviews, paper sections, blueprint rules, paper-question associations and access logs.

### Finance and operations

Fees have `FeeHead`, `FeeStructure`, `StudentFee`, `Payment`, `PaymentAllocation`, online gateway configuration/order, installment/concession and call note models. Expenses/cashbook represent disbursements and accounts. Payroll represents salary components, staff salary, runs, payslips/lines and adjustments. Inventory has item categories/location/items/stock balances/movements, supplier purchases/lines and asset assignment/maintenance/event models. Transport has vehicle/driver/route/stops/student assignment/transport bills. Library has books/copies, loans/fines and settings. Hostel tracks hostel, rooms and allocations. Health stores student health profile/incidents. Front office records visitor/gate/postal events. PTM holds sessions/slots. Recruitment includes jobs/applicants/events/interviews/panelists.

### Cross-cutting records

`core.AuditLog` records actions; notifications contain in-app notifications, email/WhatsApp outbox events, settings, alert logs and web push subscriptions; announcements and recipients model broadcast targeting; certificates include sequences/settings/issued certificate and ID-card tokens.

## Constraints, migrations and uncertainty

Model class names above were enumerated from `models.py` files. Exact field/constraint detail lives in each model and the app `migrations/`. A database dump or live introspection was not performed, so the deployed schema may differ from checked-in migrations. In particular, an unrun migration or operational drift cannot be ruled out. Existing migration history and academic-year mapping notes under root `PHASE_1_*` documents are useful context but are not evidence of production data state.
