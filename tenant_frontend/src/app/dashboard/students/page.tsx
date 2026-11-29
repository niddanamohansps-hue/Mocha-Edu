"use client";

import React, { useState, useMemo, useEffect } from "react";
import { useRouter, usePathname, useSearchParams } from "next/navigation";
import axiosInstance from "@/lib/axios";
import { toast } from "sonner";
import {
    useStudents,
    useDeleteStudent,
    useStudentStats,
    type Student,
} from "@/hooks/useStudents";
import { useAcademicLevels, useSections } from "@/hooks/useAcademics";
import { usePermissions } from "@/providers/PermissionProvider";
import { Button } from "@/components/ui/button";
import {
    UserPlus,
    Users,
    Download,
    MoreHorizontal,
    FileSpreadsheet,
    FileText,
    ChevronDown,
    Lock,
    GraduationCap,
} from "lucide-react";
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuItem,
    DropdownMenuLabel,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Pagination } from "@/components/ui/pagination";
import { TableShell } from "@/components/common/table/TableShell";
import { PageHeader } from "@/components/common/PageLayout";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { ErrorState } from "@/components/feedback/ErrorState";
import Unauthorized from "@/components/Unauthorized";

import { StudentIDCardModal } from "@/components/dashboard/students/StudentIDCardModal";
import { StudentStatsCards } from "@/components/dashboard/students/StudentStatsCards";
import { StudentStatusTabs } from "@/components/dashboard/students/StudentStatusTabs";
import { StudentFilters, type FilterOption } from "@/components/dashboard/students/StudentFilters";
import { StudentTableDesktop } from "@/components/dashboard/students/StudentTableDesktop";
import { StudentCardsMobile } from "@/components/dashboard/students/StudentCardsMobile";

const PAGE_SIZE = 20;

export default function StudentsPage() {
    const { can, isOwner } = usePermissions();
    const router = useRouter();
    const pathname = usePathname();
    const searchParams = useSearchParams();

    const pageParam = Number(searchParams.get("page"));
    const page = Number.isInteger(pageParam) && pageParam >= 1 ? pageParam : 1;

    // Filters state from URL
    const [searchQuery, setSearchQuery] = useState(searchParams.get("search") || "");
    const [debouncedSearch, setDebouncedSearch] = useState(searchQuery);
    const [statusFilter, setStatusFilter] = useState(searchParams.get("status") || "all");
    const [gradeFilter, setGradeFilter] = useState(searchParams.get("level") || "all");
    const [sectionFilter, setSectionFilter] = useState(searchParams.get("section") || "all");

    // Modal & Export States
    const [studentToDelete, setStudentToDelete] = useState<string | null>(null);
    const [idCardStudent, setIdCardStudent] = useState<Student | null>(null);
    const [exportingUdise, setExportingUdise] = useState(false);
    const [exportingCbseLoc, setExportingCbseLoc] = useState(false);

    // Debounce search query (300ms)
    useEffect(() => {
        const handler = setTimeout(() => {
            setDebouncedSearch(searchQuery);
        }, 300);
        return () => clearTimeout(handler);
    }, [searchQuery]);

    // Update URL when search or filters change
    useEffect(() => {
        const params = new URLSearchParams(searchParams.toString());
        if (debouncedSearch) {
            params.set("search", debouncedSearch);
        } else {
            params.delete("search");
        }

        if (statusFilter !== "all") {
            params.set("status", statusFilter);
        } else {
            params.delete("status");
        }

        if (gradeFilter !== "all") {
            params.set("level", gradeFilter);
        } else {
            params.delete("level");
        }

        if (sectionFilter !== "all") {
            params.set("section", sectionFilter);
        } else {
            params.delete("section");
        }

        // Back to page 1 only when a filter really changed: on opening the page (or pressing Back) the URL already
        // holds these filters, and its ?page= must be kept.
        const current = new URLSearchParams(searchParams.toString());
        const filterChanged = ["search", "status", "level", "section"].some((k) => current.get(k) !== params.get(k));
        if (!filterChanged) return;
        params.delete("page");
        router.replace(`${pathname}?${params.toString()}`);
    }, [debouncedSearch, statusFilter, gradeFilter, sectionFilter]);

    // Authoritative Academic Levels & Sections from database
    const { data: academicLevels = [] } = useAcademicLevels();
    const { data: allSections = [] } = useSections();

    // Filters send IDs: level and section names repeat across programs, so a name alone is ambiguous.
    const availableGrades = useMemo<FilterOption[]>(() => {
        const nameCount = new Map<string, number>();
        academicLevels.forEach((l) => nameCount.set(l.name, (nameCount.get(l.name) ?? 0) + 1));
        return academicLevels
            .filter((l) => l.id && l.name)
            .map((l) => ({
                value: l.id,
                label: (nameCount.get(l.name) ?? 0) > 1 && l.program_name ? `${l.name} (${l.program_name})` : l.name,
            }))
            .sort((a, b) => a.label.localeCompare(b.label));
    }, [academicLevels]);

    const availableSections = useMemo<FilterOption[]>(() => {
        if (gradeFilter !== "all") {
            const selectedLevel = academicLevels.find((l) => l.id === gradeFilter);
            if (selectedLevel?.sections && selectedLevel.sections.length > 0) {
                return selectedLevel.sections
                    .map((s) => ({ value: s.id, label: `Section ${s.name}` }))
                    .sort((a, b) => a.label.localeCompare(b.label));
            }
        }
        return allSections
            .filter((s) => s.id && s.name)
            .map((s) => ({
                value: s.id,
                label: s.level_name ? `${s.level_name}${s.program_name ? ` (${s.program_name})` : ""} · Section ${s.name}` : `Section ${s.name}`,
            }))
            .sort((a, b) => a.label.localeCompare(b.label));
    }, [allSections, academicLevels, gradeFilter]);

    // Real-time student statistics (Tenant-scoped DB aggregation)
    const stats = useStudentStats();

    // Student directory query (Server-side paginated & filtered)
    const { data, isLoading, isError, refetch } = useStudents({
        page,
        pageSize: PAGE_SIZE,
        search: debouncedSearch,
        status: statusFilter !== "all" ? statusFilter : undefined,
        // Only known IDs are sent (an old bookmarked name, or an ID from another school, is ignored).
        level: gradeFilter !== "all" && availableGrades.some((o) => o.value === gradeFilter) ? gradeFilter : undefined,
        section: sectionFilter !== "all" && availableSections.some((o) => o.value === sectionFilter) ? sectionFilter : undefined,
    });

    const students = data?.results || [];
    const { mutate: deleteStudent } = useDeleteStudent();

    const hasActiveFilters = Boolean(
        searchQuery ||
        gradeFilter !== "all" ||
        sectionFilter !== "all" ||
        statusFilter !== "all"
    );

    const activeFilterCount =
        (searchQuery ? 1 : 0) +
        (gradeFilter !== "all" ? 1 : 0) +
        (sectionFilter !== "all" ? 1 : 0) +
        (statusFilter !== "all" ? 1 : 0);

    const handleResetFilters = () => {
        setSearchQuery("");
        setDebouncedSearch("");
        setGradeFilter("all");
        setSectionFilter("all");
        setStatusFilter("all");
    };

    const handleExportUdise = async () => {
        try {
            setExportingUdise(true);
            const response = await axiosInstance.get("/students/export/udise/", { responseType: "blob" });
            const url = window.URL.createObjectURL(new Blob([response.data]));
            const link = document.createElement("a");
            link.href = url;
            link.setAttribute("download", `udise_plus_sdms_${new Date().toISOString().split("T")[0]}.csv`);
            document.body.appendChild(link);
            link.click();
            link.remove();
            toast.success("UDISE+ SDMS export downloaded successfully");
        } catch {
            toast.error("Failed to export UDISE+ data");
        } finally {
            setExportingUdise(false);
        }
    };

    const handleExportCbseLoc = async () => {
        try {
            setExportingCbseLoc(true);
            const response = await axiosInstance.get("/students/export/cbse-loc/", { responseType: "blob" });
            const url = window.URL.createObjectURL(new Blob([response.data]));
            const link = document.createElement("a");
            link.href = url;
            link.setAttribute("download", `cbse_loc_candidates_${new Date().toISOString().split("T")[0]}.csv`);
            document.body.appendChild(link);
            link.click();
            link.remove();
            toast.success("CBSE LOC candidate export downloaded successfully");
        } catch {
            toast.error("Failed to export CBSE LOC data");
        } finally {
            setExportingCbseLoc(false);
        }
    };

    const handlePageChange = (nextPage: number) => {
        const params = new URLSearchParams(searchParams.toString());
        if (nextPage <= 1) {
            params.delete("page");
        } else {
            params.set("page", String(nextPage));
        }
        router.replace(`${pathname}?${params.toString()}`);
    };

    // RBAC Permissions
    const canView = isOwner || can("view_student");
    const canEdit = isOwner || can("change_student");
    const canDelete = isOwner || can("delete_student");
    const canCollectFees = isOwner || can("collect_payments");
    const canViewFamily = isOwner || can("view_family");

    if (!canView) {
        return <Unauthorized />;
    }

    if (isError) {
        return <ErrorState onRetry={refetch} className="m-6" />;
    }

    const totalCount = data?.count ?? 0;

    return (
        <div className="space-y-4 sm:space-y-5 max-w-7xl mx-auto pb-12 animate-in fade-in duration-300">
            {/* 1. Header (Title, Description, and Responsive Actions Strip) */}
            <PageHeader
                title={
                    <span className="flex items-center gap-2.5">
                        Student Directory
                        <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700">
                            {stats.total.toLocaleString()} Students
                        </span>
                    </span>
                }
                description="Manage enrolled students, admission profiles and school records."
                icon={<GraduationCap className="w-5 h-5 text-sky-600 dark:text-sky-400" />}
                actions={
                    <div className="flex flex-wrap items-center gap-2 sm:gap-2.5 shrink-0">
                        {/* Compliance Exports Dropdown (Protected by change_student permission) */}
                        {canEdit && (
                            <DropdownMenu>
                                <DropdownMenuTrigger asChild>
                                    <Button
                                        variant="outline"
                                        size="sm"
                                        className="h-9 px-3 gap-1.5 text-xs font-medium rounded-lg"
                                    >
                                        <Download className="h-3.5 w-3.5 text-slate-500" />
                                        <span>Export Data</span>
                                        <ChevronDown className="h-3 w-3 text-slate-400" />
                                    </Button>
                                </DropdownMenuTrigger>
                                <DropdownMenuContent align="end" className="w-56 p-1.5 rounded-xl shadow-lg border-slate-200/80 dark:border-slate-800">
                                    <DropdownMenuLabel className="text-[11px] font-semibold text-slate-400 px-2 py-1">
                                        Statutory & Board Exports
                                    </DropdownMenuLabel>
                                    <DropdownMenuItem
                                        onClick={handleExportUdise}
                                        disabled={exportingUdise}
                                        className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs"
                                    >
                                        <FileSpreadsheet className="h-4 w-4 text-emerald-600 shrink-0" />
                                        <div className="flex-1 min-w-0">
                                            <p className="font-medium text-slate-800 dark:text-slate-200 truncate">UDISE+ SDMS Export</p>
                                            <p className="text-[10px] text-slate-400">Ministry of Education (.csv)</p>
                                        </div>
                                    </DropdownMenuItem>
                                    <DropdownMenuItem
                                        onClick={handleExportCbseLoc}
                                        disabled={exportingCbseLoc}
                                        className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs"
                                    >
                                        <FileText className="h-4 w-4 text-sky-600 shrink-0" />
                                        <div className="flex-1 min-w-0">
                                            <p className="font-medium text-slate-800 dark:text-slate-200 truncate">CBSE LOC Candidates</p>
                                            <p className="text-[10px] text-slate-400">Class 10 & 12 Roster (.csv)</p>
                                        </div>
                                    </DropdownMenuItem>
                                </DropdownMenuContent>
                            </DropdownMenu>
                        )}

                        {/* Parents Directory Link (Protected by view_family permission) */}
                        {canViewFamily && (
                            <Button
                                onClick={() => router.push("/dashboard/students/parents")}
                                variant="outline"
                                size="sm"
                                className="h-9 px-3 gap-1.5 text-xs font-medium rounded-lg"
                            >
                                <Users className="h-3.5 w-3.5 text-slate-500" />
                                <span className="hidden sm:inline">Parents Directory</span>
                                <span className="sm:hidden">Parents</span>
                            </Button>
                        )}

                        {/* Secondary Operations Dropdown */}
                        {(isOwner || can("add_student")) && (
                            <DropdownMenu>
                                <DropdownMenuTrigger asChild>
                                    <Button
                                        variant="outline"
                                        size="sm"
                                        className="h-9 w-9 p-0 rounded-lg"
                                        title="More Options"
                                        aria-label="Additional actions"
                                    >
                                        <MoreHorizontal className="h-4 w-4 text-slate-600 dark:text-slate-300" />
                                    </Button>
                                </DropdownMenuTrigger>
                                <DropdownMenuContent align="end" className="w-56 p-1.5 rounded-xl shadow-lg border-slate-200/80 dark:border-slate-800">
                                    {/* The portal-access page and its API need activate_student_portal, not add_student. */}
                                    {(isOwner || can("activate_student_portal")) && (
                                        <DropdownMenuItem
                                            onClick={() => router.push("/dashboard/portal-access/students")}
                                            className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs"
                                        >
                                            <Lock className="h-4 w-4 text-slate-500 shrink-0" />
                                            <span>Portal Access Activation</span>
                                        </DropdownMenuItem>
                                    )}
                                    <DropdownMenuItem
                                        onClick={() => router.push("/dashboard/students/promotion")}
                                        className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs"
                                    >
                                        <GraduationCap className="h-4 w-4 text-slate-500 shrink-0" />
                                        <span>Promotion & Transfer Hub</span>
                                    </DropdownMenuItem>
                                </DropdownMenuContent>
                            </DropdownMenu>
                        )}

                        {/* Primary Hero CTA Button */}
                        {(isOwner || can("add_student")) && (
                            <Button
                                onClick={() => router.push("/dashboard/students/admissions")}
                                size="sm"
                                className="h-9 px-3.5 gap-1.5 text-xs font-semibold rounded-lg bg-sky-600 hover:bg-sky-500 text-white shadow-2xs"
                            >
                                <UserPlus className="h-3.5 w-3.5 stroke-[2.5]" />
                                <span>New Admission</span>
                            </Button>
                        )}
                    </div>
                }
            />

            {/* 2. Compact Statistics Cards */}
            <StudentStatsCards
                total={stats.total}
                active={stats.active}
                inactive={stats.inactive}
                transferred={stats.transferred}
                currentStatus={statusFilter}
                onStatusSelect={(selected) => setStatusFilter(selected)}
                isLoading={stats.isLoading}
                isError={stats.isError}
            />

            {/* 3. Status Navigation Tabs */}
            <StudentStatusTabs
                currentStatus={statusFilter}
                onStatusChange={(status) => setStatusFilter(status)}
                totalCount={stats.total}
                activeCount={stats.active}
                inactiveCount={stats.inactive}
                transferredCount={stats.transferred}
            />

            {/* 4. Search and Filters Toolbar */}
            <StudentFilters
                searchQuery={searchQuery}
                onSearchChange={setSearchQuery}
                gradeFilter={gradeFilter}
                onGradeChange={setGradeFilter}
                sectionFilter={sectionFilter}
                onSectionChange={setSectionFilter}
                availableGrades={availableGrades}
                availableSections={availableSections}
                onReset={handleResetFilters}
                hasActiveFilters={hasActiveFilters}
                activeFilterCount={activeFilterCount}
            />

            {/* 5. Student List: Desktop Table View (>= 768px) */}
            <div className="hidden md:block">
                <TableShell
                    footer={
                        totalCount > 0 && (
                            <Pagination
                                page={page}
                                pageSize={PAGE_SIZE}
                                count={totalCount}
                                onPageChange={handlePageChange}
                            />
                        )
                    }
                >
                    <StudentTableDesktop
                        students={students}
                        isLoading={isLoading}
                        canEdit={canEdit}
                        canDelete={canDelete}
                        canCollectFees={canCollectFees}
                        canViewFamily={canViewFamily}
                        onPrintIDCard={setIdCardStudent}
                        onDelete={setStudentToDelete}
                        onResetFilters={handleResetFilters}
                    />
                </TableShell>
            </div>

            {/* 6. Student List: Mobile Cards View (< 768px) */}
            <div className="block md:hidden space-y-4">
                <StudentCardsMobile
                    students={students}
                    isLoading={isLoading}
                    canEdit={canEdit}
                    canDelete={canDelete}
                    canCollectFees={canCollectFees}
                    canViewFamily={canViewFamily}
                    onPrintIDCard={setIdCardStudent}
                    onDelete={setStudentToDelete}
                    onResetFilters={handleResetFilters}
                />

                {/* Mobile Pagination */}
                {totalCount > PAGE_SIZE && (
                    <div className="p-3 bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 rounded-xl shadow-2xs">
                        <Pagination
                            page={page}
                            pageSize={PAGE_SIZE}
                            count={totalCount}
                            onPageChange={handlePageChange}
                        />
                    </div>
                )}
            </div>

            {/* 7. Delete Confirmation Dialog */}
            <ConfirmationDialog
                open={Boolean(studentToDelete)}
                onOpenChange={(open) => !open && setStudentToDelete(null)}
                title="Delete Student Record?"
                description="This will permanently delete the student profile and their academic enrollments. This action cannot be reversed."
                confirmLabel="Delete Student"
                onConfirm={() => {
                    if (studentToDelete) {
                        deleteStudent(studentToDelete);
                        setStudentToDelete(null);
                        stats.refetch();
                    }
                }}
                contentClassName="rounded-2xl"
                cancelClassName="rounded-lg h-9 text-xs"
                confirmClassName="rounded-lg h-9 text-xs bg-rose-600 hover:bg-rose-500"
            />

            {/* 8. Student ID Card Modal */}
            <StudentIDCardModal
                isOpen={Boolean(idCardStudent)}
                onClose={() => setIdCardStudent(null)}
                student={idCardStudent}
            />
        </div>
    );
}
