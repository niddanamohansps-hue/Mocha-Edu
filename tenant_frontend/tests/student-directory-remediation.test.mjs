import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const PAGE_PATH = path.resolve(import.meta.dirname, "../src/app/dashboard/students/page.tsx");
const TABLE_PATH = path.resolve(import.meta.dirname, "../src/components/dashboard/students/StudentTableDesktop.tsx");
const CARDS_PATH = path.resolve(import.meta.dirname, "../src/components/dashboard/students/StudentCardsMobile.tsx");
const STATS_CARDS_PATH = path.resolve(import.meta.dirname, "../src/components/dashboard/students/StudentStatsCards.tsx");
const STATUS_TABS_PATH = path.resolve(import.meta.dirname, "../src/components/dashboard/students/StudentStatusTabs.tsx");
const FILTERS_PATH = path.resolve(import.meta.dirname, "../src/components/dashboard/students/StudentFilters.tsx");
const ROW_ACTIONS_PATH = path.resolve(import.meta.dirname, "../src/components/dashboard/students/StudentRowActions.tsx");
const HOOKS_PATH = path.resolve(import.meta.dirname, "../src/hooks/useStudents.ts");
const BACKEND_VIEWS_PATH = path.resolve(import.meta.dirname, "../../backend/students/views.py");
const BACKEND_URLS_PATH = path.resolve(import.meta.dirname, "../../backend/students/urls.py");
const BACKEND_PERMS_PATH = path.resolve(import.meta.dirname, "../../backend/roles/permissions.py");
const DETAIL_PAGE_PATH = path.resolve(import.meta.dirname, "../src/app/dashboard/students/[id]/page.tsx");

describe("Student Directory Post-Audit Remediation Verification Suite", () => {
    const pageSrc = fs.readFileSync(PAGE_PATH, "utf8");
    const tableSrc = fs.readFileSync(TABLE_PATH, "utf8");
    const cardsSrc = fs.readFileSync(CARDS_PATH, "utf8");
    const statsCardsSrc = fs.readFileSync(STATS_CARDS_PATH, "utf8");
    const statusTabsSrc = fs.readFileSync(STATUS_TABS_PATH, "utf8");
    const filtersSrc = fs.readFileSync(FILTERS_PATH, "utf8");
    const rowActionsSrc = fs.readFileSync(ROW_ACTIONS_PATH, "utf8");
    const hooksSrc = fs.readFileSync(HOOKS_PATH, "utf8");
    const backendViewsSrc = fs.readFileSync(BACKEND_VIEWS_PATH, "utf8");
    const backendUrlsSrc = fs.readFileSync(BACKEND_URLS_PATH, "utf8");
    const backendPermsSrc = fs.readFileSync(BACKEND_PERMS_PATH, "utf8");

    describe("1. Phase 1 — Student Privacy & PII Protection (PRIV-01, PRIV-02, PRIV-03)", () => {
        it("removes caste category badges from StudentTableDesktop and StudentCardsMobile", () => {
            assert.doesNotMatch(tableSrc, /caste_category/, "StudentTableDesktop must not render caste category badges");
            assert.doesNotMatch(cardsSrc, /caste_category/, "StudentCardsMobile must not render caste category badges");
        });

        it("removes RTE 25% quota badges from StudentTableDesktop and StudentCardsMobile", () => {
            assert.doesNotMatch(tableSrc, /is_rte/, "StudentTableDesktop must not render RTE 25% badges");
            assert.doesNotMatch(cardsSrc, /is_rte/, "StudentCardsMobile must not render RTE 25% badges");
        });

        it("masks APAAR and PEN identifiers by default with authorized reveal mechanism", () => {
            assert.match(tableSrc, /maskApaar/, "StudentTableDesktop must define APAAR masking helper");
            assert.match(tableSrc, /maskPen/, "StudentTableDesktop must define PEN masking helper");
            assert.match(tableSrc, /canEdit.*toggleReveal/s, "Authorized reveal toggle must be restricted to canEdit");
            assert.match(cardsSrc, /maskPen/, "StudentCardsMobile must define PEN masking helper");
            assert.match(cardsSrc, /canEdit.*toggleReveal/s, "Authorized reveal in mobile cards must be restricted to canEdit");
        });
    });

    describe("2. Phase 2 — Server-side Grade and Section Filtering (LOGIC-01)", () => {
        it("implements level and section query parameters on backend StudentListView", () => {
            assert.match(backendViewsSrc, /level_param = request\.query_params\.get\("level"\)/, "Backend must accept level param");
            assert.match(backendViewsSrc, /section_param = request\.query_params\.get\("section"\)/, "Backend must accept section param");
            assert.match(backendViewsSrc, /enrollments__is_current=True/, "Backend must filter by current enrollment");
            assert.match(backendViewsSrc, /students\.distinct\(\)/, "Backend must enforce distinct rows when joining enrollments");
        });

        it("forwards level and section query parameters in useStudents hook", () => {
            assert.match(hooksSrc, /level\?: string/, "useStudents options must include level");
            assert.match(hooksSrc, /section\?: string/, "useStudents options must include section");
            assert.match(hooksSrc, /queryKey: \["students", \{[^}]*level, section[^}]*\}\]/s, "queryKey must include level and section");
        });

        it("populates grade and section filter options from authoritative database models, not paginated rows", () => {
            assert.match(pageSrc, /useAcademicLevels/, "page.tsx must import and use useAcademicLevels");
            assert.match(pageSrc, /useSections/, "page.tsx must import and use useSections");
            assert.doesNotMatch(pageSrc, /students\.forEach\(.*s\.level/, "Must not extract available grades from paginated student slice");
            assert.match(pageSrc, /const displayedStudents = data\?\.results \|\| \[\];?|const students = data\?\.results \|\| \[\];?/, "Must use server-filtered students directly without client-side slicing");
        });
    });

    describe("3. Phase 3 — Student Status Semantics & Taxonomy (SEM-01)", () => {
        it("defines consistent categories across All, Active, Inactive, and Alumni/Transferred", () => {
            assert.match(statusTabsSrc, /id: "all"/, "Status tabs must include All Students");
            assert.match(statusTabsSrc, /id: "active"/, "Status tabs must include Active");
            assert.match(statusTabsSrc, /id: "inactive"/, "Status tabs must include Inactive");
            assert.match(statusTabsSrc, /id: "transferred,graduated,withdrawn"/, "Status tabs must include Alumni & Transferred combining all departed statuses");
        });

        it("aligns KPI cards with identical status query categories", () => {
            assert.match(statsCardsSrc, /id: "transferred,graduated,withdrawn"/, "KPI cards must query all departed statuses");
            assert.match(statsCardsSrc, /Alumni & Transferred/, "KPI card label must reflect both Alumni and Transferred");
        });
    });

    describe("4. Phase 4 — RBAC & UI Authorization Consistency (AUTH-01, AUTH-02)", () => {
        it("guards statutory exports (UDISE+ / CBSE LOC) with canEdit (change_student)", () => {
            assert.match(pageSrc, /\{canEdit && \(\s*<DropdownMenu>\s*<DropdownMenuTrigger asChild>\s*<Button[^>]*>\s*<Download/s, "Export Data menu must be guarded by canEdit");
        });

        it("guards Collect Fees action in row actions with canCollectFees", () => {
            assert.match(rowActionsSrc, /canCollectFees = false/, "StudentRowActions must accept canCollectFees prop");
            assert.match(rowActionsSrc, /\{canCollectFees && \(\s*<DropdownMenuItem[^>]*onClick=\{[^}]*fees\/collect/, "Collect fees must be conditionally rendered");
        });

        it("strictly restricts canCollectFees to isOwner or collect_payments, excluding view_fees (PERM-01)", () => {
            assert.match(pageSrc, /const canCollectFees = isOwner \|\| can\("collect_payments"\);/, "canCollectFees must strictly check isOwner or collect_payments");
            assert.doesNotMatch(pageSrc, /canCollectFees =.*can\("view_fees"\)/, "canCollectFees must NOT grant permission based on view_fees");
        });

        it("guards Parents Directory in row actions and table cells with canViewFamily", () => {
            assert.match(rowActionsSrc, /canViewFamily = false/, "StudentRowActions must accept canViewFamily prop");
            assert.match(rowActionsSrc, /\{canViewFamily && \(\s*<DropdownMenuItem[^>]*onClick=\{[^}]*students\/parents/, "Parents & Guardians action must be conditionally rendered");
            assert.match(tableSrc, /canViewFamily \? \(\s*<button/s, "Table parent link must require canViewFamily");
        });
    });

    describe("5. Phase 5 — Identifier Search Index Optimization & Backend Masking (CRIT-01, SEC-01, SEC-02)", () => {
        it("gates CredentialDistributionView behind activate_student_portal, removing view_student access (SEC-01)", () => {
            assert.match(backendViewsSrc, /class CredentialDistributionView\(APIView\):[^}]+permission_classes = \[IsAuthenticated, HasPermission\("activate_student_portal"\)\]/s, "CredentialDistributionView must strictly require activate_student_portal");
            assert.doesNotMatch(backendViewsSrc, /class CredentialDistributionView\(APIView\):[^}]+HasPermission\("view_student"\)/s, "CredentialDistributionView must not allow view_student");
        });

        it("protects CredentialDistributionView responses with strict no-store cache headers", () => {
            assert.match(backendViewsSrc, /response\["Cache-Control"\] = "no-store, no-cache, must-revalidate, private"/, "Must set Cache-Control no-store");
            assert.match(backendViewsSrc, /response\["Pragma"\] = "no-cache"/, "Must set Pragma no-cache");
        });

        it("enforces fail-closed active_role validation in HasPermission, preventing privilege broadening", () => {
            assert.match(backendPermsSrc, /if requested_active_role is not None and str\(requested_active_role\)\.strip\(\) != "":/, "Must check if active_role is explicitly supplied");
            assert.match(backendPermsSrc, /if cleaned_role not in granted:\s*return False/, "Must fail closed if active_role is not held");
            assert.match(backendPermsSrc, /# Ambient fallback when active_role is genuinely omitted or empty:/, "Must preserve ambient fallback only when omitted");
        });

        it("aligns PortalActivationView backend authorization with frontend RBAC, strictly requiring activate_student_portal", () => {
            assert.match(backendViewsSrc, /class PortalActivationView\(APIView\):[^}]+permission_classes = \[IsAuthenticated, HasPermission\("activate_student_portal"\)\]/s, "PortalActivationView must strictly require activate_student_portal");
            assert.doesNotMatch(backendViewsSrc, /class PortalActivationView\(APIView\):[^}]+permission_classes = \[IsAuthenticated, HasPermission\([^\]]*"add_student"[^\]]*\)\]/s, "PortalActivationView must NOT allow add_student alone to activate accounts");
            assert.match(backendViewsSrc, /class StudentEnrollmentView\(APIView\):[^}]+permission_classes = \[IsAuthenticated, HasPermission\("add_student"\)\]/s, "StudentEnrollmentView must preserve add_student permission");
        });

        it("restricts PEN and APAAR ID search to authorized change_student users using B-tree index-compatible exact match (SEC-02)", () => {
            assert.match(backendViewsSrc, /can_view_sensitive = HasPermission\("change_student"\)\.has_permission\(request, self\)/, "Must check change_student permission");
            assert.match(backendViewsSrc, /pen_norm = clean_term\.upper\(\)/, "Must normalize PEN search to uppercase");
            assert.match(backendViewsSrc, /term_q \|= pen_q \| Q\(apaar_id=clean_term\)/, "Must use exact equality matching for PEN and APAAR ID");
            assert.doesNotMatch(backendViewsSrc, /Q\(pen__iexact=/, "Must not use table-scanning iexact for PEN");
            assert.doesNotMatch(backendViewsSrc, /Q\(apaar_id__iexact=/, "Must not use table-scanning iexact for APAAR ID");
            assert.doesNotMatch(backendViewsSrc, /Q\(pen__icontains=/, "Must not allow unanchored icontains substring enumeration on PEN");
            assert.doesNotMatch(backendViewsSrc, /Q\(apaar_id__icontains=/, "Must not allow unanchored icontains substring enumeration on APAAR ID");
        });

        it("masks APAAR, PEN, caste, and RTE in StudentListView for unauthorized users", () => {
            assert.match(backendViewsSrc, /"apaar_id":\s*\(\s*s\.apaar_id\s*if can_view_sensitive\s*else mask_identifier\(s\.apaar_id,\s*4,\s*"•••• •••• "\)\s*\)/, "Must mask APAAR ID in list");
            assert.match(backendViewsSrc, /"pen":\s*\(\s*s\.pen\s*if can_view_sensitive\s*else mask_identifier\(s\.pen,\s*4,\s*"•••••••"\)\s*\)/, "Must mask PEN in list");
            assert.match(backendViewsSrc, /"caste_category":\s*s\.caste_category if can_view_sensitive else None/, "Hidden caste_category must be null in list");
            assert.match(backendViewsSrc, /"is_rte":\s*s\.is_rte if can_view_sensitive else None/, "Hidden is_rte must be null in list");
            assert.doesNotMatch(backendViewsSrc, /is_rte if can_view_sensitive else False/, "A hidden RTE must never be sent as False");
            assert.doesNotMatch(backendViewsSrc, /caste_category if can_view_sensitive else ""/, "A hidden caste must never be sent as an empty string");
            assert.match(backendViewsSrc, /"sensitive_hidden": not can_view_sensitive/, "Responses must say when fields were withheld");
        });

        it("masks statutory IDs, contact details, and parent phones in StudentDetailView", () => {
            assert.match(backendViewsSrc, /"phone":\s*\(\s*student\.profile\.phone\s*if \(can_view_family or can_view_sensitive\)\s*else mask_identifier\(student\.profile\.phone,\s*4,\s*"••••••"\)\s*\)/, "Must mask student phone in detail");
            assert.match(backendViewsSrc, /"address":\s*\(\s*student\.profile\.address\s*if \(can_view_family or can_view_sensitive\)\s*else ""\s*\)/, "Must redact student address in detail");
            assert.match(backendViewsSrc, /"phone":\s*\(\s*p_profile\.phone\s*if \(can_view_family or can_view_sensitive\)\s*else mask_identifier\(p_profile\.phone,\s*4,\s*"••••••"\)\s*\)/, "Must mask parent phone in detail");
        });

        it("accurately advertises supported search fields in filter placeholder", () => {
            assert.match(filtersSrc, /placeholder="Search student by name, enrollment ID \(e\.g\. SV\/2025\/0012\), PEN or APAAR\.\.\."/, "Placeholder must match backend search capabilities");
        });
    });

    describe("6. Phase 6 — Statistics Aggregation & Performance (PERF-01)", () => {
        it("defines dedicated tenant-scoped StudentStatsView executing single-query DB aggregation", () => {
            assert.match(backendViewsSrc, /class StudentStatsView\(APIView\):/, "Backend must define StudentStatsView");
            assert.match(backendViewsSrc, /Student\.objects\.aggregate\(/, "Must use database aggregation");
            assert.match(backendViewsSrc, /transferred=models\.Count\(\s*"id",\s*filter=models\.Q\(status__in=\["transferred",\s*"graduated",\s*"withdrawn"\]\)\s*\)/, "Must aggregate all alumni/transferred statuses");
            assert.match(backendUrlsSrc, /path\("stats\/", StudentStatsView\.as_view\(\)/, "Must expose stats/ endpoint in students urls");
        });

        it("refactors useStudentStats to consume /students/stats/ with complete loading and error handling", () => {
            assert.match(hooksSrc, /axiosInstance\.get\("\/students\/stats\/"\)/, "useStudentStats must query /students/stats/");
            assert.match(hooksSrc, /isLoading: query\.isLoading/, "Must expose accurate loading flag");
            assert.match(hooksSrc, /isError: query\.isError/, "Must expose isError flag");
        });

        it("invalidates student-stats query cache on enrollment, update, and deletion", () => {
            assert.match(hooksSrc, /invalidateQueries\(\{ queryKey: \["student-stats"\] \}\)/, "Must invalidate student-stats cache on student mutation");
        });
    });

    describe("7. Phase 7 — Accessibility & Error Handling (A11Y-01, UX-01)", () => {
        it("provides >= 44px touch targets on mobile interactive elements", () => {
            assert.match(cardsSrc, /min-h-\[44px\]/, "Mobile 360 link must have min-h-[44px]");
            assert.match(rowActionsSrc, /min-h-\[44px\] min-w-\[44px\]/, "Row action button must have min-h-[44px] min-w-[44px] on mobile");
        });

        it("implements WAI-ARIA arrow-key navigation on status tabs", () => {
            assert.match(statusTabsSrc, /handleKeyDown.*ArrowRight.*ArrowLeft/s, "Status tabs must handle ArrowRight and ArrowLeft keyboard navigation");
            assert.match(statusTabsSrc, /tabIndex=\{isActive \? 0 : -1\}/, "Inactive tabs must have tabIndex -1");
        });

        it("extracts database deletion errors cleanly from data.error", () => {
            assert.match(hooksSrc, /error\.response\?\.data\?\.error \|\|/, "useDeleteStudent must check data.error before generic fallback");
        });
    });

    describe("7. Review fixes — null for hidden values, ID-based filters", () => {
        const detailSrc = fs.readFileSync(DETAIL_PAGE_PATH, "utf8");

        it("shows hidden RTE and category as Hidden on the student page, not No or General", () => {
            assert.match(detailSrc, /student\.is_rte == null \? "Hidden"/, "A null RTE must read Hidden");
            assert.match(detailSrc, /student\.sensitive_hidden \? "Hidden" : student\.social_category/, "A hidden category must read Hidden");
            assert.match(hooksSrc, /is_rte\?: boolean \| null;/, "The Student type must allow null RTE");
            assert.match(hooksSrc, /caste_category\?: string \| null;/, "The Student type must allow null caste");
        });

        it("filters send level and section IDs, labelled for people", () => {
            assert.match(filtersSrc, /export interface FilterOption \{\s*value: string;\s*label: string;\s*\}/, "Options carry an ID value and a label");
            assert.match(filtersSrc, /<option key=\{g\.value\} value=\{g\.value\}>/, "Grade options use the level ID");
            assert.match(filtersSrc, /<option key=\{s\.value\} value=\{s\.value\}>/, "Section options use the section ID");
            assert.match(pageSrc, /value: l\.id,/, "Grade options are built from level IDs");
            assert.match(pageSrc, /value: s\.id,/, "Section options are built from section IDs");
            assert.match(pageSrc, /academicLevels\.find\(\(l\) => l\.id === gradeFilter\)/, "The selected grade is looked up by ID");
            assert.match(pageSrc, /\$\{l\.name\} \(\$\{l\.program_name\}\)/, "Repeated level names are told apart by program");
            assert.match(pageSrc, /availableGrades\.some\(\(o\) => o\.value === gradeFilter\)/, "Only known level IDs are sent");
        });

        it("the backend accepts IDs only and matches level and section on one enrollment", () => {
            assert.doesNotMatch(backendViewsSrc, /enrollments__level__name__iexact/, "No ambiguous level-name fallback");
            assert.doesNotMatch(backendViewsSrc, /enrollments__section__name__iexact/, "No ambiguous section-name fallback");
            assert.match(backendViewsSrc, /students = students\.filter\(\*\*enrollment_match\)/, "Level and section in one filter() call");
        });
    });
});
