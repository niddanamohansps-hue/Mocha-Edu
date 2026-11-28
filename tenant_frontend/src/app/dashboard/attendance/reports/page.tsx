"use client";

import { ResponsiveList } from "@/components/common/ResponsiveList";
import { useRouter, usePathname, useSearchParams } from "next/navigation";
import { LoaderCircle, BarChart3, Users, AlertTriangle } from "lucide-react";
import { useSections } from "@/hooks/useAcademics";
import { useBelowThresholdReport, useSectionAttendanceSummary, useTenantAttendanceSummary } from "@/hooks/useAttendance";
import { usePermissions } from "@/providers/PermissionProvider";
import { Card, CardContent, StatCard } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { PageHeader } from "@/components/common/PageLayout";
import Unauthorized from "@/components/Unauthorized";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";

export default function AttendanceReportsPage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("view_attendance_reports")) {
        return <Unauthorized />;
    }
    return <AttendanceReportsPageContent />;
}

function AttendanceReportsPageContent() {
    const router = useRouter();
    const pathname = usePathname();
    const searchParams = useSearchParams();

    const { data: sections } = useSections();

    // sectionId is URL state - an absent/empty param means "All sections",
    // the existing default, so it's kept out of the URL at that value.
    const sectionId = searchParams.get("sectionId") || "";

    const updateParams = (updates: Record<string, string | null>) => {
        const params = new URLSearchParams(searchParams.toString());
        for (const [key, value] of Object.entries(updates)) {
            if (value === null || value === "") {
                params.delete(key);
            } else {
                params.set(key, value);
            }
        }
        const query = params.toString();
        router.replace(query ? `${pathname}?${query}` : pathname);
    };

    const { data: tenantSummary, isLoading: loadingTenant } = useTenantAttendanceSummary();
    const { data: sectionSummary, isLoading: loadingSection } = useSectionAttendanceSummary(sectionId || undefined);
    const { data: belowThreshold, isLoading: loadingThreshold, isError: belowThresholdError, refetch: refetchBelowThreshold } = useBelowThresholdReport(sectionId || undefined);

    return (
        <div className="space-y-6">
            <PageHeader
                title="Attendance Reports"
                subtitle="Today's tenant-wide summary, section comparisons, and students below threshold"
                icon={<BarChart3 className="h-6 w-6 text-sky-600" />}
            />

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                <StatCard
                    title="Today's Tenant Attendance"
                    value={
                        loadingTenant
                            ? "..."
                            : tenantSummary?.percentage !== null && tenantSummary?.percentage !== undefined
                            ? `${tenantSummary.percentage}%`
                            : "—"
                    }
                    subtitle="Aggregated across all classes"
                    icon={<Users className="h-4 w-4" />}
                    loading={loadingTenant}
                />

                {sectionId && (
                    <StatCard
                        title="Selected Section Attendance"
                        value={
                            loadingSection
                                ? "..."
                                : sectionSummary?.percentage !== null && sectionSummary?.percentage !== undefined
                                ? `${sectionSummary.percentage}%`
                                : "—"
                        }
                        subtitle="Current active section"
                        icon={<Users className="h-4 w-4" />}
                        loading={loadingSection}
                    />
                )}
            </div>

            <div className="w-72">
                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5 block">Academic Section</label>
                <Select value={sectionId} onValueChange={(v) => updateParams({ sectionId: v })}>
                    <SelectTrigger className="bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
                        <SelectValue placeholder="All sections" />
                    </SelectTrigger>
                    <SelectContent>
                        {sections?.map((s) => (
                            <SelectItem key={s.id} value={s.id}>
                                {s.level_name} - {s.name}
                            </SelectItem>
                        ))}
                    </SelectContent>
                </Select>
            </div>

            <div>
                <h2 className="text-lg font-bold text-slate-900 dark:text-white mb-3">
                    Below Threshold {belowThreshold ? `(< ${belowThreshold.threshold}%)` : ""}
                </h2>
                {loadingThreshold ? (
                    <LoaderCircle className="h-6 w-6 animate-spin text-indigo-600" />
                ) : belowThresholdError ? (
                    <ErrorState onRetry={refetchBelowThreshold} />
                ) : !belowThreshold || belowThreshold.students.length === 0 ? (
                    <EmptyState title="No students are currently below the threshold." className="py-6 text-slate-500 text-sm" />
                ) : (
                        <ResponsiveList
                            rows={belowThreshold.students}
                            rowKey={(s) => String(s.student)}
                            columns={[
                                { key: "c0", header: "Student", primary: true, className: "font-medium", cell: (s) => (<>{s.full_name}</>), },
                                { key: "c1", header: "Enrollment ID", className: "text-slate-500", cell: (s) => (<>{s.enrollment_id}</>), },
                                { key: "c2", header: "Percentage", className: "text-red-600 font-bold", cell: (s) => (<>{s.percentage}%</>), },
                            ]}
                        />
                )}
            </div>
        </div>
    );
}
