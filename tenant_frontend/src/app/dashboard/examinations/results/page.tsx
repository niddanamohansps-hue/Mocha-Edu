"use client";

import { useState } from "react";
import { ArrowRight, Award, CheckCircle2, FileText, Search, TrendingDown, User, X } from "lucide-react";
import { useMe } from "@/hooks/useAuth";
import { useBelowPassingReport, useExaminations, useStudentReportCard, useStudentTranscript } from "@/hooks/useExaminations";
import { useStudents } from "@/hooks/useStudents";
import { usePermissions } from "@/providers/PermissionProvider";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Avatar } from "@/components/ui/avatar";
import { PageHeader } from "@/components/common/PageLayout";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PrintableReportCard } from "@/components/dashboard/examinations/PrintableReportCard";
import { PrintableTranscript } from "@/components/dashboard/examinations/PrintableTranscript";

/** The student whose results are shown: just what the page needs to label them. */
type Picked = { id: string; name: string; enrollment_id: string; section?: string };

type StudentHit = {
    id: string;
    first_name: string;
    last_name: string;
    enrollment_id: string;
    current_section?: { name?: string } | null;
};

export default function ExaminationResultsPage() {
    const { data: user } = useMe();
    const { can, isOwner, activeRole } = usePermissions();
    const isStudent = activeRole === "student";
    const canView = isOwner || can("view_results") || isStudent;
    const canSeeBelow = isOwner || can("view_exam_reports");
    const { selectedYear } = useAcademicYear();

    const [tab, setTab] = useState<"student" | "below">("student");
    const [studentSearch, setStudentSearch] = useState("");
    const [picked, setPicked] = useState<Picked | null>(null);
    const [viewMode, setViewMode] = useState<"report-card" | "transcript">("report-card");

    const q = studentSearch.trim();
    const { data: studentList, isLoading: searchingStudents } = useStudents(q.length >= 2 ? { search: q, pageSize: 8 } : { pageSize: 0 });
    const hits = (studentList?.results ?? []) as StudentHit[];

    const effectiveStudentId = isStudent ? user?.profile?.student_id ?? undefined : picked?.id;

    const { data: reportCard, isLoading: loadingReport, isError: reportError, refetch: refetchReport } = useStudentReportCard(
        effectiveStudentId,
        selectedYear?.name
    );
    const {
        data: transcript,
        isLoading: loadingTranscript,
        isError: transcriptError,
        refetch: refetchTranscript,
    } = useStudentTranscript(viewMode === "transcript" ? effectiveStudentId : undefined);

    const { data: examinations } = useExaminations(selectedYear?.name);
    const published = (examinations ?? []).filter((e) => e.is_published);
    // Until someone picks one, the first published examination is shown.
    const [pickedExam, setReportExamId] = useState<string | null>(null);
    const reportExamId = pickedExam ?? published[0]?.id ?? "";
    const { data: belowPassing, isLoading: loadingBelow } = useBelowPassingReport(canSeeBelow && reportExamId ? reportExamId : undefined);
    const below = [...(belowPassing?.students ?? [])].sort((a, b) => a.percentage - b.percentage);

    if (!canView) return <Unauthorized />;

    const choose = (p: Picked) => {
        setPicked(p);
        setStudentSearch("");
        setViewMode("report-card");
        setTab("student");
    };

    const viewSwitch = effectiveStudentId && (
        <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 dark:border-slate-700 dark:bg-slate-950" role="tablist">
            {(
                [
                    ["report-card", "This year's report card", FileText],
                    ["transcript", "All years (transcript)", Award],
                ] as const
            ).map(([key, label, Icon]) => (
                <button
                    key={key}
                    type="button"
                    role="tab"
                    aria-selected={viewMode === key}
                    onClick={() => setViewMode(key)}
                    className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-semibold cursor-pointer ${
                        viewMode === key ? "bg-white text-sky-700 shadow-sm dark:bg-slate-800 dark:text-sky-300" : "text-slate-600 dark:text-slate-400"
                    }`}
                >
                    <Icon className="h-4 w-4" />
                    {label}
                </button>
            ))}
        </div>
    );

    const results = effectiveStudentId && (
        <>
            <div className="print:hidden">{viewSwitch}</div>
            {viewMode === "report-card" ? (
                <>
                    {loadingReport && <LoadingState className="py-20" />}
                    {reportError && !loadingReport && <ErrorState onRetry={refetchReport} />}
                    {reportCard && <PrintableReportCard reportCard={reportCard} onViewTranscript={() => setViewMode("transcript")} />}
                </>
            ) : (
                <>
                    {loadingTranscript && <LoadingState className="py-20" />}
                    {transcriptError && !loadingTranscript && <ErrorState onRetry={refetchTranscript} />}
                    {transcript && <PrintableTranscript transcript={transcript} onBackToReportCard={() => setViewMode("report-card")} />}
                </>
            )}
        </>
    );

    // A student sees only their own results.
    if (isStudent) {
        return (
            <div className="space-y-5 max-w-5xl mx-auto pb-24">
                <PageHeader
                    className="print:hidden"
                    icon={<Award className="h-6 w-6 text-sky-600 dark:text-sky-400" />}
                    title="My Results"
                    description="Your report card for this year, and your marks across all years."
                />
                {effectiveStudentId ? (
                    results
                ) : (
                    <div className="space-y-2 rounded-2xl border border-dashed border-slate-200 p-8 text-center dark:border-slate-800">
                        <User className="mx-auto h-8 w-8 text-slate-400" />
                        <p className="font-semibold text-slate-800 dark:text-slate-200">Your login is not linked to a student record.</p>
                        <p className="text-sm text-slate-500">Ask the school office to link it.</p>
                    </div>
                )}
            </div>
        );
    }

    return (
        <div className="space-y-5 max-w-6xl mx-auto pb-24">
            <PageHeader
                className="print:hidden"
                icon={<Award className="h-6 w-6 text-sky-600 dark:text-sky-400" />}
                title="Results"
                description="Open any student's report card or transcript, and see who scored below the pass mark."
            />

            {canSeeBelow && (
                <div className="flex gap-1.5 border-b border-slate-200 pb-2 dark:border-slate-800 print:hidden" role="tablist">
                    {(
                        [
                            ["student", "A student's results", User],
                            ["below", `Below pass mark${belowPassing ? ` (${below.length})` : ""}`, TrendingDown],
                        ] as const
                    ).map(([key, label, Icon]) => (
                        <button
                            key={key}
                            type="button"
                            role="tab"
                            aria-selected={tab === key}
                            onClick={() => setTab(key)}
                            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-semibold transition cursor-pointer ${
                                tab === key
                                    ? "border border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300"
                                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
                            }`}
                        >
                            <Icon className="h-4 w-4" />
                            {label}
                        </button>
                    ))}
                </div>
            )}

            {tab === "student" ? (
                <>
                    {/* Find a student */}
                    <div className="print:hidden">
                        {picked ? (
                            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-sky-200 bg-sky-50/60 p-4 dark:border-sky-900 dark:bg-sky-950/30">
                                <div className="flex items-center gap-3">
                                    <Avatar name={picked.name} size="sm" />
                                    <div>
                                        <p className="font-semibold text-slate-900 dark:text-white">{picked.name}</p>
                                        <p className="text-xs text-slate-500">
                                            {picked.enrollment_id}
                                            {picked.section ? ` · Class ${picked.section}` : ""}
                                        </p>
                                    </div>
                                </div>
                                <Button variant="outline" size="sm" className="h-9 cursor-pointer" onClick={() => setPicked(null)}>
                                    Choose another student
                                </Button>
                            </div>
                        ) : (
                            <div className="relative max-w-xl">
                                <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                                <Input
                                    autoFocus
                                    placeholder="Find a student by name or enrolment ID"
                                    aria-label="Find a student"
                                    value={studentSearch}
                                    onChange={(e) => setStudentSearch(e.target.value)}
                                    onKeyDown={(e) => {
                                        if (e.key === "Enter" && hits[0]) {
                                            const st = hits[0];
                                            choose({ id: st.id, name: `${st.first_name} ${st.last_name}`, enrollment_id: st.enrollment_id, section: st.current_section?.name });
                                        }
                                    }}
                                    className="h-11 pl-9 pr-8 text-sm"
                                />
                                {studentSearch && (
                                    <button
                                        type="button"
                                        aria-label="Clear"
                                        onClick={() => setStudentSearch("")}
                                        className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                                    >
                                        <X className="h-4 w-4" />
                                    </button>
                                )}
                                {q.length >= 2 && (
                                    <div className="absolute z-30 left-0 right-0 mt-1 max-h-72 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-xl dark:border-slate-800 dark:bg-slate-900">
                                        {searchingStudents ? (
                                            <p className="p-3 text-center text-sm text-slate-500">Searching…</p>
                                        ) : hits.length === 0 ? (
                                            <p className="p-3 text-center text-sm text-slate-500">No student matches “{q}”.</p>
                                        ) : (
                                            hits.map((st) => (
                                                <button
                                                    key={st.id}
                                                    type="button"
                                                    onClick={() =>
                                                        choose({ id: st.id, name: `${st.first_name} ${st.last_name}`, enrollment_id: st.enrollment_id, section: st.current_section?.name })
                                                    }
                                                    className="flex w-full items-center justify-between gap-3 border-b border-slate-100 p-3 text-left last:border-0 hover:bg-slate-50 cursor-pointer dark:border-slate-800 dark:hover:bg-slate-800"
                                                >
                                                    <span className="flex items-center gap-2.5">
                                                        <Avatar name={`${st.first_name} ${st.last_name}`} size="xs" />
                                                        <span>
                                                            <span className="block text-sm font-semibold text-slate-900 dark:text-white">
                                                                {st.first_name} {st.last_name}
                                                            </span>
                                                            <span className="text-xs text-slate-500">{st.current_section?.name ? `Class ${st.current_section.name}` : ""}</span>
                                                        </span>
                                                    </span>
                                                    <span className="text-xs font-mono text-slate-500">{st.enrollment_id}</span>
                                                </button>
                                            ))
                                        )}
                                    </div>
                                )}
                                {q.length === 1 && <p className="mt-1 text-xs text-slate-500">Keep typing…</p>}
                            </div>
                        )}
                    </div>

                    {picked ? (
                        results
                    ) : (
                        <div className="space-y-2 rounded-2xl border border-dashed border-slate-200 bg-slate-50/50 p-10 text-center dark:border-slate-800 dark:bg-slate-900/30 print:hidden">
                            <User className="mx-auto h-8 w-8 text-slate-400" />
                            <p className="font-semibold text-slate-800 dark:text-slate-200">Find a student to see their report card</p>
                            <p className="text-sm text-slate-500">
                                Type at least two letters of their name or enrolment ID.
                                {canSeeBelow && " Or open the “Below pass mark” tab to start from students who need help."}
                            </p>
                        </div>
                    )}
                </>
            ) : (
                /* Below the pass mark */
                <div className="space-y-4 print:hidden">
                    <div className="flex flex-wrap items-end justify-between gap-3">
                        <label className="space-y-1">
                            <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">Examination (results published)</span>
                            <select
                                className="h-10 w-72 max-w-full rounded-lg border border-slate-200 bg-white px-3 text-sm dark:border-slate-800 dark:bg-slate-950 cursor-pointer"
                                value={reportExamId}
                                onChange={(e) => setReportExamId(e.target.value)}
                            >
                                {published.length === 0 && <option value="">No results published yet</option>}
                                {published.map((e) => (
                                    <option key={e.id} value={e.id}>
                                        {e.name}
                                    </option>
                                ))}
                            </select>
                        </label>
                        {below.length > 0 && <p className="text-sm text-slate-600 dark:text-slate-400">Lowest first. Open a student to see their report card.</p>}
                    </div>

                    {!reportExamId ? (
                        <p className="rounded-2xl border border-dashed border-slate-200 p-8 text-center text-sm text-slate-500 dark:border-slate-800">
                            This list appears once an examination&apos;s results are published.
                        </p>
                    ) : loadingBelow ? (
                        <LoadingState className="py-12" />
                    ) : below.length === 0 ? (
                        <div className="space-y-1 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-8 text-center dark:border-emerald-900/40 dark:bg-emerald-950/10">
                            <CheckCircle2 className="mx-auto h-7 w-7 text-emerald-600" />
                            <p className="font-semibold text-slate-900 dark:text-white">Every student passed this examination.</p>
                        </div>
                    ) : (
                        <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
                            {below.map((s) => (
                                <li key={String(s.student)}>
                                    <button
                                        type="button"
                                        onClick={() => choose({ id: String(s.student), name: s.full_name, enrollment_id: s.enrollment_id })}
                                        className="group flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-slate-50 cursor-pointer dark:hover:bg-slate-800/50"
                                    >
                                        <Avatar name={s.full_name} size="sm" />
                                        <span className="min-w-0 flex-1">
                                            <span className="block truncate font-semibold text-slate-900 dark:text-white">{s.full_name}</span>
                                            <span className="text-xs text-slate-500">{s.enrollment_id}</span>
                                        </span>
                                        <span className="hidden w-40 sm:block" aria-hidden>
                                            <span className="block h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                                                <span className="block h-full rounded-full bg-rose-500" style={{ width: `${Math.max(2, Math.min(100, s.percentage))}%` }} />
                                            </span>
                                        </span>
                                        <span className="w-16 text-right text-lg font-bold tabular-nums text-rose-700 dark:text-rose-400">{s.percentage}%</span>
                                        <ArrowRight className="h-4 w-4 text-slate-300 group-hover:text-sky-600" />
                                    </button>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            )}
        </div>
    );
}
