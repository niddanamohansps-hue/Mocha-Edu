# Frontend–Backend Integration Audit — Progress Record

**State: not yet feature-complete.** Previous architecture documentation inventoried Next.js apps, Axios clients and hooks. This audit has not yet traced feature payloads/response shapes or verified page-to-endpoint compatibility.

## Cross-cutting auth integration reviewed

- Both apps use Axios `withCredentials: true` and a refresh queue.
- Tenant app uses same-origin `/api` in production or school-subdomain port 8000 in local mode (`tenant_frontend/src/lib/apiBase.ts`).
- Tenant app handles 402 subscription lockout; after refresh failure it clears `active_role` and redirects for protected pages, while exempting public routes.
- Platform app uses `NEXT_PUBLIC_API_URL`; its refresh failure rejects but does not redirect in the client reviewed.
- `active_role` is a UI context hint; backend permissions use query param `active_role` where supplied. Backend's default when absent is union of all roles. This behavior needs full frontend request audit to determine whether active role is consistently sent and whether any UI assumes role-specific server enforcement.
- Auth response data comes from `MeView`; role aggregation currently includes inactive UserRole rows (DB-001).

## Integration matrix

Rows marked partial have only the specific source comparisons stated; all other domain rows remain **pending** until pages/hooks and backend serializers are compared:

| Feature | Frontend areas to trace | Backend areas | Status |
|---|---|---|---|
| Academic structure/calendar | `tenant_frontend/src/hooks/useAcademics.ts`, `useCalendarEvents.ts`, `types/Academics.ts`, `types/Calendar.ts`, dashboard academics/calendar pages and components | `academics.urls`, `calendar_urls`, ViewSets, serializers, AcademicYear and CalendarEvent models | Partial: hook paths align with route families; calendar request normalization accepts lowercase, but responses are uppercase while TS/UI compare lowercase (`EXAMINATION` vs `exam`, `PUBLISHED` vs `published`, `STUDENTS` vs `students_parents`). `audience` is sent as a list/upcoming filter but is absent from backend filter definitions and the upcoming action ignores it. Full component/action contract and pagination handling remain to check |
| Signup/login/password | `frontend/src/app/get-started`, tenant auth pages/hooks | accounts, payments, billing, organizations | Auth/signup partial |
| Admissions/student | `tenant_frontend/src/hooks/useAdmissions.ts`, admissions page/drawer, public `/apply` and `/admissions/status` pages | `students.admissions_urls`, selected admissions views/token services | Partial: hook endpoint strings compared with routes; serializer shape, permissions, page journeys, errors, cache invalidation and upload/download contract remain pending |
| Staff/roles | staff/family hooks and activation flows | staff/families credential views and activation serializers | Partial: `useStudents.ts`, `useStaff.ts`, `useFamilies.ts` call the three plaintext credential endpoints; full role-aware component review remains pending |
| Academics/attendance/timetable | dashboard pages/hooks/types | academics, attendance, timetable | Partial: academics hooks/types were compared for calendar enum/filter mismatches; attendance backend is source-reviewed, but its frontend path is not yet traced; timetable backend remains pending |
| Course/homework/exams/question bank | page trees/hooks/types | matching backend apps | Partial: course_content backend contract and file-download authorization reviewed; matching frontend calls remain untraced. Homework backend reviewed, other listed backends and their frontend integration remain incomplete |
| Fees/parent payments | `tenant_frontend/src/hooks/useFees.ts`, `/pay/[token]`, parent payment flows | fees/parent_portal/gateways | Partial: initiate/verify and bearer pay-link flow identified; full request/response contract and auth conditions remain pending |
| SaaS billing | dashboard/billing, signup UI | billing APIs/autopay | Backend partial |
| Recruitment | `tenant_frontend/src/app/careers/page.tsx`, `careers/status/page.tsx`, HR recruitment page | `recruitment.urls`, public views, applicant/interview ViewSets | Partial: public openings/apply/status payload routes match; apply returns reference/access_code displayed once and status sends both in POST JSON. Status shows interview location/URL. Full dashboard CRUD/action payload mapping and captcha config alignment pending; AUTH-006 token lifecycle noted |
| Parent portal | Parent dashboard pages/hooks and selected-child requests | `parent_portal.urls`, views/services; attendance, timetable, examinations, fees | Partial: backend rechecks authenticated parent + linked child before sensitive query; all response contracts and page flows pending |
| Announcements | `tenant_frontend/src/hooks/useAnnouncements.ts`, `types/Announcements.ts`, `/dashboard/announcements/*` pages and announcement components | `announcements.urls`, `AnnouncementViewSet`, serializers/services/tasks, recipient snapshot | Partial: hook paths and TS response fields match backend serializers; admin pages hide controls by `usePermissions`, while backend independently checks each permission. Recipient pages call `mine`/`mine/<id>` and backend scopes to request user. Full form/action/detail component review remains pending |
| Front office | Gate pass, visitor and postal frontend paths not yet traced | `front_office.urls`, ViewSets/serializers and transition actions | Backend source complete; frontend compatibility and whether any client writes `status` directly remain pending |
| Hostel | Hostel/room management, allocation and parent student-room pages not yet fully traced | `hostel.urls`, ViewSets/services and parent relation check | Backend source complete; UI contracts and whether it uses explicit fee-charge preview/commit remain pending |
| PTM | Parent booking, teacher schedule and session/slot management pages not yet located/traced | `ptm.urls`, ViewSets, services and serializers | Backend source complete; frontend call chain pending. Parent availability accepts a published same-tenant session UUID without applying child level/section until booking; verify whether UI can surface this metadata and whether policy permits it |
| Notifications/push | Notification inbox, settings and browser-push hooks | `notifications.urls`, views, push views/tasks | Partial: inbox/read routes self-scope by user; push uses registered endpoint later in worker; frontend payload and provider endpoint contract pending; AUTH-007 potential SSRF |
| Remaining operations | inventory, library, payroll, transport, hostel, health, expenses, notifications, certificates | matching backend apps | Pending |

### Public admissions capability flow

The generated application link carries the one-time token in a URL fragment (`tenant_frontend/src/apply/page.tsx:307`), which is not sent in the initial HTTP request. The status page reads the fragment, then removes it from browser history (`tenant_frontend/src/app/admissions/status/page.tsx:76-99`); its hooks send the token in `X-Application-Token`. However, the page supports legacy query-string tokens (`page.tsx:45-46,84-99`) and backend status/upload/download endpoints accept query fallbacks. Nginx access logging records `$request`, including those query values. See AUTH-004.

## Verification approach

### Confirmed cross-layer call chains in this continuation

- Student/staff/parent credential display hooks call `/students/credentials/` (`useStudents.ts:132`), `/staff/credential-distribution/` (`useStaff.ts:243`) and `/families/credentials-parents/` (`useFamilies.ts:233`). Backend handlers return decrypted `initial_password` under `view_student`, `view_staff` and `view_family`; the credential UI is therefore connected to the broad-permission issue AUTH-002. Component-level gating does not change the API permission requirement.
- Admissions hook paths were compared to `students/admissions_urls.py`: management list/detail/status/decision/enroll/document/interview/follow-up/seats/report calls match declared route families; public info/enquiry/application/status/upload/token-rotation calls also have declared route families. Exact serializers, response contracts and several method combinations remain unverified, so this is route-string matching only.
- Fee hook uses `/fees/online/initiate/` and `/fees/online/verify/`; public pay page performs verify with the API client (`tenant_frontend/src/app/pay/[token]/page.tsx:56`). Server-side callback authenticity and settlement logic is described in `PAYMENT_SECURITY_AUDIT.md`; the browser/backend payload contract still needs field-by-field review.

Compare exact serialized field names, optional/null semantics, enum/status values, pagination envelopes, upload multipart shape, HTTP verbs and error handling. Inspect React Query query keys/invalidation, duplicate requests, refresh retries and cache clearing on logout/tenant switch. No browser automation or live API was run.
# Attendance integration slice (backend complete; frontend partial)

Backend contract reviewed: roster GET returns date, section, optional session and student rows with `existing`; session POST accepts `{section,date,records:[{student,status,remarks?}]}`; detail PATCH accepts `{records:[...]}`; lock POST accepts `is_locked`; reports return counts/percentage; staff bulk accepts date and staff/status records. Server-side serializers and view permissions are authoritative for roster, instructor assignment and active enrollment.

The full frontend path (page/component/hook/client) has not yet been read, so no claim is made that the UI contract is compatible. Verify lock sends a JSON boolean, exact attendance status literals, report query parameters, and whether all error states (400 invalid roster, 403 assignment/permission, 423 locked, 404 session) are handled. Settings endpoint uses the institution-profile read/change permissions rather than attendance-specific codenames. Frontend permission gates must be treated as presentation only.

