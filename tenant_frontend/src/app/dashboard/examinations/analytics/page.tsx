"use client";

import { useState } from "react";
import Link from "next/link";
import { AlertTriangle, BarChart3, CheckCircle2, Download, Printer } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { useAcademicLevels, useSections } from "@/hooks/useAcademics";
import { useExaminations } from "@/hooks/useExaminations";
import { useExamAnalytics, useExamComparison, useWeakStudents } from "@/hooks/useExamAllocation";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";
import { downloadCsv } from "@/lib/csv";
import type { ExamAnalytics, ExamComparison } from "@/types/ExamAllocation";

const selectClass =
    "h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-200 cursor-pointer";

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "–" : `${v}%`);

/*
 * Chart colours (validated with the data-viz palette checker, light and dark):
 * one blue for single-series charts; blue vs orange when two examinations are compared.
 */
const SERIES_1 = "bg-[#2a78d6] dark:bg-[#3987e5]";
const SERIES_2 = "bg-[#eb6834] dark:bg-[#d95926]";

/** A hover/focus tooltip for one chart mark. */
function Tip({ text }: { text: string }) {
    return (
        <span
            role="tooltip"
            className="pointer-events-none absolute bottom-full left-1/2 z-20 mb-1.5 hidden -translate-x-1/2 whitespace-nowrap rounded-md bg-slate-900 px-2 py-1 text-xs font-medium text-white shadow-lg group-hover:block group-focus-visible:block dark:bg-white dark:text-slate-900"
        >
            {text}
        </span>
    );
}

function Card({ title, subtitle, children, actions }: { title: string; subtitle?: string; children: React.ReactNode; actions?: React.ReactNode }) {
    return (
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                    <h3 className="font-semibold text-slate-900 dark:text-white">{title}</h3>
                    {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
                </div>
                {actions}
            </div>
            {children}
        </section>
    );
}

/** The same numbers as a plain table, for reading exact values and for screen readers. */
function TableView({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
    return (
        <details className="text-sm no-print">
            <summary className="cursor-pointer text-xs font-semibold text-sky-700 dark:text-sky-300">Show as a table</summary>
            <div className="mt-2 overflow-x-auto">
                <table className="w-full text-left">
                    <thead>
                        <tr className="border-b border-slate-200 text-xs text-slate-500 dark:border-slate-800">
                            {head.map((h) => (
                                <th key={h} className="py-1.5 pr-4 font-semibold">
                                    {h}
                                </th>
                            ))}
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {rows.map((r, i) => (
                            <tr key={i}>
                                {r.map((c, j) => (
                                    <td key={j} className={`py-1.5 pr-4 tabular-nums ${j === 0 ? "font-medium text-slate-900 dark:text-white" : "text-slate-600 dark:text-slate-400"}`}>
                                        {c}
                                    </td>
                                ))}
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </details>
    );
}

/** Horizontal bars on a 0–100% scale, one per row, with the value written beside each bar. */
function PercentBars({ rows }: { rows: { label: string; value: number | null; note?: string; tip: string }[] }) {
    return (
        <div className="space-y-2.5">
            {rows.map((r) => (
                <div key={r.label} className="grid grid-cols-[minmax(6rem,10rem)_1fr_3.5rem] items-center gap-3 text-sm">
                    <span className="truncate text-slate-700 dark:text-slate-300" title={r.label}>
                        {r.label}
                        {r.note && <span className="ml-1 text-xs text-slate-400">{r.note}</span>}
                    </span>
                    <div className="relative h-5">
                        <div className="absolute inset-y-0 left-0 right-0 border-l border-slate-300 dark:border-slate-700" aria-hidden />
                        {r.value !== null && (
                            <button
                                type="button"
                                aria-label={r.tip}
                                className={`group absolute inset-y-0.5 left-0 rounded-r-[4px] ${SERIES_1} cursor-default focus:outline-none`}
                                style={{ width: `${Math.max(0.5, Math.min(100, r.value))}%` }}
                            >
                                <Tip text={r.tip} />
                            </button>
                        )}
                    </div>
                    <span className="text-right font-semibold tabular-nums text-slate-900 dark:text-white">{pct(r.value)}</span>
                </div>
            ))}
            <div className="grid grid-cols-[minmax(6rem,10rem)_1fr_3.5rem] gap-3 text-[10px] text-slate-400" aria-hidden>
                <span />
                <span className="flex justify-between">
                    <span>0%</span>
                    <span>50%</span>
                    <span>100%</span>
                </span>
                <span />
            </div>
        </div>
    );
}

export default function ExamAnalyticsPage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("view_exam_reports")) return <Unauthorized />;
    return <AnalyticsContent />;
}

function AnalyticsContent() {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    const { data: sections = [] } = useSections();
    const { data: levels = [] } = useAcademicLevels();

    // Until someone picks, sensible first choices are shown.
    const [pickedExam, setExaminationId] = useState<string | null>(null);
    const examinationId = pickedExam ?? (examinations.find((e) => e.is_published) ?? examinations[0])?.id ?? "";
    const [scope, setScope] = useState<"section" | "level">("level");
    const [pickedTarget, setTarget] = useState<string | null>(null);
    const target = pickedTarget ?? (scope === "level" ? levels[0]?.id : sections[0]?.id) ?? "";
    const [pickedOther, setOtherId] = useState<string | null>(null);
    const otherId = pickedOther ?? examinations.find((e) => e.id !== examinationId && e.is_published)?.id ?? "";
    const [margin, setMargin] = useState("5");
    const [tab, setTab] = useState<"overview" | "compare" | "weak">("overview");

    const examination = examinations.find((e) => e.id === examinationId);
    const published = !!examination?.is_published;
    const other = examinations.find((e) => e.id === otherId);

    const analytics = useExamAnalytics(examinationId || undefined, scope, target || undefined, published);
    const comparison = useExamComparison(examinationId || undefined, otherId || undefined, scope, target || undefined, published && !!other?.is_published);
    const weak = useWeakStudents(examinationId || undefined, scope, target || undefined, Number(margin) || 5, published);

    const tabs: { key: typeof tab; label: string }[] = [
        { key: "overview", label: "How the class did" },
        { key: "compare", label: "Compare with another exam" },
        { key: "weak", label: `Students who need help${weak.data ? ` (${weak.data.rows.length})` : ""}` },
    ];

    return (
        <div className="max-w-5xl mx-auto space-y-5 pb-20">
            <style jsx global>{`
                @media print {
                    @page { size: A4 landscape; margin: 10mm; }
                    body { background: white !important; color: black !important; }
                    nav, header, aside, .no-print { display: none !important; }
                }
            `}</style>

            <PageHeader
                className="no-print"
                icon={<BarChart3 className="h-6 w-6 text-sky-600 dark:text-sky-400" />}
                title="Exam Analytics"
                description="How a class or grade did in an examination: pass rate, score spread, subject by subject, and who needs help."
            />

            {/* Pickers */}
            <div className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-[1fr_auto_1fr] sm:items-end no-print">
                <label className="space-y-1">
                    <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Examination</span>
                    <select aria-label="Examination" className={selectClass} value={examinationId} onChange={(e) => setExaminationId(e.target.value)}>
                        <option value="">Choose an examination</option>
                        {examinations.map((exam) => (
                            <option key={exam.id} value={exam.id}>
                                {exam.name}
                                {exam.is_published ? "" : " (results not out yet)"}
                            </option>
                        ))}
                    </select>
                </label>
                <div className="space-y-1">
                    <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Look at</span>
                    <div className="inline-flex h-10 w-full rounded-lg border border-slate-200 bg-slate-50 p-0.5 dark:border-slate-700 dark:bg-slate-950" role="radiogroup" aria-label="Look at">
                        {(
                            [
                                ["level", "Whole grade"],
                                ["section", "One section"],
                            ] as const
                        ).map(([key, label]) => (
                            <button
                                key={key}
                                type="button"
                                role="radio"
                                aria-checked={scope === key}
                                onClick={() => {
                                    setScope(key);
                                    setTarget(null);
                                }}
                                className={`flex-1 whitespace-nowrap rounded-md px-3 text-sm font-semibold cursor-pointer ${
                                    scope === key ? "bg-white text-sky-700 shadow-sm dark:bg-slate-800 dark:text-sky-300" : "text-slate-600 dark:text-slate-400"
                                }`}
                            >
                                {label}
                            </button>
                        ))}
                    </div>
                </div>
                <label className="space-y-1">
                    <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">{scope === "section" ? "Section" : "Grade"}</span>
                    <select aria-label={scope === "section" ? "Section" : "Class"} className={selectClass} value={target} onChange={(e) => setTarget(e.target.value)}>
                        <option value="">{scope === "section" ? "Choose a section" : "Choose a grade"}</option>
                        {scope === "section"
                            ? sections.map((s) => (
                                  <option key={s.id} value={s.id}>
                                      {s.level_name} - {s.name}
                                  </option>
                              ))
                            : levels.map((l) => (
                                  <option key={l.id} value={l.id}>
                                      {l.name}
                                  </option>
                              ))}
                    </select>
                </label>
            </div>

            {!examinationId || !target ? (
                <EmptyState title="Choose an examination and a class" description="The analysis appears here." />
            ) : !published ? (
                <div className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50/60 p-5 dark:border-amber-900/40 dark:bg-amber-950/20">
                    <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                    <div className="space-y-1 text-sm">
                        <p className="font-semibold text-slate-900 dark:text-white">Analytics appear once this examination&apos;s results are published.</p>
                        <p className="text-slate-600 dark:text-slate-400">
                            See how marking is going in{" "}
                            <Link href="/dashboard/examinations/marks-progress" className="font-semibold text-sky-600 hover:underline dark:text-sky-400">
                                Marks Progress
                            </Link>
                            .
                        </p>
                    </div>
                </div>
            ) : (
                <>
                    <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2 dark:border-slate-800 no-print" role="tablist">
                        {tabs.map((t) => (
                            <button
                                key={t.key}
                                type="button"
                                role="tab"
                                aria-selected={tab === t.key}
                                onClick={() => setTab(t.key)}
                                className={`rounded-lg px-3.5 py-2 text-sm font-semibold transition cursor-pointer ${
                                    tab === t.key
                                        ? "border border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300"
                                        : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
                                }`}
                            >
                                {t.label}
                            </button>
                        ))}
                    </div>

                    {tab === "overview" &&
                        (analytics.isLoading || !analytics.data ? (
                            <LoadingState className="py-20" />
                        ) : analytics.data.overall.students === 0 ? (
                            <EmptyState title="No marks for this class" description="No student in this class has published marks in this examination." />
                        ) : (
                            <Overview data={analytics.data} />
                        ))}

                    {tab === "compare" && (
                        <div className="space-y-4">
                            <label className="flex flex-wrap items-center gap-2 text-sm text-slate-700 dark:text-slate-300 no-print">
                                Compare <b>{examination?.name}</b> with
                                <select aria-label="Compare with" className={`${selectClass} w-auto`} value={otherId} onChange={(e) => setOtherId(e.target.value)}>
                                    <option value="">another examination…</option>
                                    {examinations
                                        .filter((e) => e.id !== examinationId && e.is_published)
                                        .map((exam) => (
                                            <option key={exam.id} value={exam.id}>
                                                {exam.name}
                                            </option>
                                        ))}
                                </select>
                            </label>
                            {!otherId ? (
                                <EmptyState title="No other examination to compare with" description="Comparison needs a second examination with published results." />
                            ) : comparison.isLoading || !comparison.data ? (
                                <LoadingState className="py-20" />
                            ) : (
                                <Comparison data={comparison.data} />
                            )}
                        </div>
                    )}

                    {tab === "weak" && (
                        <div className="space-y-4">
                            <div className="flex flex-wrap items-center justify-between gap-3 no-print">
                                <label className="flex flex-wrap items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
                                    Students who failed a subject, and those who passed it by less than
                                    <Input className="h-9 w-16 text-center font-semibold" type="number" min={0} max={30} value={margin} onChange={(e) => setMargin(e.target.value)} />
                                    points
                                </label>
                                <div className="flex gap-2">
                                    <Button variant="outline" size="sm" disabled={!weak.data?.rows.length} onClick={() => window.print()} className="h-9 gap-1.5 cursor-pointer">
                                        <Printer className="h-4 w-4" /> Print
                                    </Button>
                                    <Button
                                        variant="outline"
                                        size="sm"
                                        disabled={!weak.data?.rows.length}
                                        onClick={() =>
                                            weak.data &&
                                            downloadCsv("students-needing-help.csv", [
                                                ["Student", "Enrollment ID", "Class", "Overall %", "Attendance %", "Weak Subjects"],
                                                ...weak.data.rows.map((r) => [
                                                    r.name,
                                                    r.enrollment_id,
                                                    r.class,
                                                    r.percentage,
                                                    r.attendance_percentage,
                                                    r.weak_subjects.map((w) => `${w.subject} (${w.status}${w.percentage !== null ? ` ${w.percentage}%` : ""})`).join("; "),
                                                ]),
                                            ])
                                        }
                                        className="h-9 gap-1.5 cursor-pointer"
                                    >
                                        <Download className="h-4 w-4" /> Download CSV
                                    </Button>
                                </div>
                            </div>

                            {weak.isLoading || !weak.data ? (
                                <LoadingState className="py-20" />
                            ) : weak.data.rows.length === 0 ? (
                                <div className="space-y-1 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-8 text-center dark:border-emerald-900/40 dark:bg-emerald-950/10">
                                    <CheckCircle2 className="mx-auto h-7 w-7 text-emerald-600" />
                                    <p className="font-semibold text-slate-900 dark:text-white">No one needs extra help by this measure.</p>
                                    <p className="text-sm text-slate-500">Every student passed every subject by at least {Number(margin) || 5} points.</p>
                                </div>
                            ) : (
                                <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
                                    {weak.data.rows.map((row) => (
                                        <li key={row.student_id} className="flex flex-wrap items-start gap-x-6 gap-y-2 px-4 py-3">
                                            <div className="min-w-48 flex-1">
                                                <p className="font-semibold text-slate-900 dark:text-white">{row.name}</p>
                                                <p className="text-xs text-slate-500">
                                                    {row.enrollment_id} · {row.class}
                                                </p>
                                            </div>
                                            <div className="text-sm">
                                                <p className="font-semibold tabular-nums text-slate-900 dark:text-white">{pct(row.percentage)} overall</p>
                                                <p className="text-xs text-slate-500">Attendance {pct(row.attendance_percentage)}</p>
                                            </div>
                                            <div className="flex w-full flex-wrap gap-1.5 sm:w-auto sm:max-w-sm">
                                                {row.weak_subjects.map((w) => (
                                                    <span
                                                        key={w.subject}
                                                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                                                            w.status === "borderline"
                                                                ? "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                                                                : "bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300"
                                                        }`}
                                                    >
                                                        {w.subject}: {w.status === "failed" ? "failed" : w.status === "absent" ? "absent" : "just passed"}
                                                        {w.percentage !== null ? ` ${w.percentage}%` : ""}
                                                    </span>
                                                ))}
                                            </div>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </div>
                    )}
                </>
            )}
        </div>
    );
}

function Overview({ data }: { data: ExamAnalytics }) {
    const o = data.overall;
    const widest = Math.max(1, ...data.distribution.map((b) => b.count));
    const subjects = [...data.subjects].sort((a, b) => (a.pass_percentage ?? 0) - (b.pass_percentage ?? 0));
    const weakest = subjects[0];

    return (
        <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                    {data.title} · {data.examination.name}
                </h2>
                <div className="flex gap-2 no-print">
                    <Button variant="outline" size="sm" onClick={() => window.print()} className="h-9 gap-1.5 cursor-pointer">
                        <Printer className="h-4 w-4" /> Print
                    </Button>
                    <Button
                        variant="outline"
                        size="sm"
                        onClick={() =>
                            downloadCsv("exam-analytics.csv", [
                                ["Subject", "Appeared", "Absent", "Passed", "Pass %", "Average %", "Highest %", "Lowest %"],
                                ...data.subjects.map((s) => [s.subject, s.appeared, s.absent, s.passed, s.pass_percentage, s.average_percentage, s.highest_percentage, s.lowest_percentage]),
                            ])
                        }
                        className="h-9 gap-1.5 cursor-pointer"
                    >
                        <Download className="h-4 w-4" /> Download CSV
                    </Button>
                </div>
            </div>

            {/* Headline numbers */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="col-span-2 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 sm:col-span-1">
                    <p className="text-xs font-semibold text-slate-500">Passed</p>
                    <p className="text-4xl font-extrabold tabular-nums text-slate-900 dark:text-white">{pct(o.pass_percentage)}</p>
                    <p className="text-xs text-slate-500">
                        {o.passed} of {o.students} students
                    </p>
                </div>
                {[
                    ["Average", pct(o.average_percentage), "of all students"],
                    ["Highest", pct(o.highest_percentage), "best overall score"],
                    ["Lowest", pct(o.lowest_percentage), `${o.failed} did not pass`],
                ].map(([label, value, sub]) => (
                    <div key={label} className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
                        <p className="text-xs font-semibold text-slate-500">{label}</p>
                        <p className="text-2xl font-bold tabular-nums text-slate-900 dark:text-white">{value}</p>
                        <p className="text-xs text-slate-500">{sub}</p>
                    </div>
                ))}
            </div>
            {weakest && weakest.pass_percentage !== null && weakest.pass_percentage < 100 && (
                <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700 dark:bg-slate-950 dark:text-slate-300">
                    <b>Weakest subject:</b> {weakest.subject}, where {pct(weakest.pass_percentage)} passed (average {pct(weakest.average_percentage)}).
                </p>
            )}

            {/* Score spread: vertical columns, one per band */}
            <Card title="How scores were spread" subtitle="Number of students in each overall-percentage band">
                <div className="flex h-48 items-end gap-1.5 border-b border-slate-300 pt-6 dark:border-slate-700">
                    {data.distribution.map((band) => (
                        <div key={band.label} className="flex h-full flex-1 flex-col items-center justify-end">
                            <span className="mb-1 text-xs font-semibold tabular-nums text-slate-700 dark:text-slate-300">{band.count || ""}</span>
                            <button
                                type="button"
                                aria-label={`${band.label}: ${band.count} students`}
                                className={`group relative w-full max-w-16 rounded-t-[4px] ${SERIES_1} cursor-default focus:outline-none`}
                                style={{ height: `${(band.count / widest) * 100}%`, minHeight: band.count ? 2 : 0 }}
                            >
                                <Tip text={`${band.label}: ${band.count} ${band.count === 1 ? "student" : "students"}`} />
                            </button>
                        </div>
                    ))}
                </div>
                <div className="flex gap-1.5">
                    {data.distribution.map((band) => (
                        <span key={band.label} className="flex-1 text-center text-[11px] leading-tight text-slate-500">
                            {band.label}
                        </span>
                    ))}
                </div>
                <TableView head={["Band", "Students"]} rows={data.distribution.map((b) => [b.label, b.count])} />
            </Card>

            {/* Subjects */}
            <Card title="Pass rate by subject" subtitle="Weakest subject first. Hover a bar for the average, highest and lowest.">
                <PercentBars
                    rows={subjects.map((s) => ({
                        label: s.subject,
                        value: s.pass_percentage,
                        note: s.absent > 0 ? `(${s.absent} absent)` : undefined,
                        tip: `${s.subject}: ${s.passed} of ${s.appeared} passed · average ${pct(s.average_percentage)} · highest ${pct(s.highest_percentage)} · lowest ${pct(s.lowest_percentage)}`,
                    }))}
                />
                <TableView
                    head={["Subject", "Appeared", "Absent", "Passed", "Pass %", "Average", "Highest", "Lowest"]}
                    rows={subjects.map((s) => [s.subject, s.appeared, s.absent, s.passed, pct(s.pass_percentage), pct(s.average_percentage), pct(s.highest_percentage), pct(s.lowest_percentage)])}
                />
            </Card>

            {/* Sections */}
            {data.sections.length > 1 && (
                <Card title="Pass rate by section">
                    <PercentBars
                        rows={data.sections.map((s) => ({
                            label: s.section,
                            value: s.pass_percentage,
                            tip: `${s.section}: ${s.passed} of ${s.students} passed · average ${pct(s.average_percentage)}`,
                        }))}
                    />
                    <TableView
                        head={["Section", "Students", "Passed", "Pass %", "Average"]}
                        rows={data.sections.map((s) => [s.section, s.students, s.passed, pct(s.pass_percentage), pct(s.average_percentage)])}
                    />
                </Card>
            )}
        </div>
    );
}

function Comparison({ data }: { data: ExamComparison }) {
    const passChange =
        data.first.pass_percentage !== null && data.second.pass_percentage !== null
            ? Math.round((data.first.pass_percentage - data.second.pass_percentage) * 10) / 10
            : null;

    return (
        <div className="space-y-5">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {[
                    { side: data.first, swatch: SERIES_1 },
                    { side: data.second, swatch: SERIES_2 },
                ].map(({ side, swatch }) => (
                    <div key={side.name} className="space-y-1 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                        <p className="flex items-center gap-2 font-semibold text-slate-900 dark:text-white">
                            <span className={`h-3 w-3 rounded-full ${swatch}`} aria-hidden />
                            {side.name}
                        </p>
                        <p className="text-sm text-slate-600 dark:text-slate-400">
                            {pct(side.pass_percentage)} passed · average {pct(side.average_percentage)} · {side.students} students
                        </p>
                    </div>
                ))}
            </div>
            {passChange !== null && passChange !== 0 && (
                <p className="text-sm text-slate-700 dark:text-slate-300">
                    The pass rate is <b>{Math.abs(passChange)} points {passChange > 0 ? "higher" : "lower"}</b> in {data.first.name} than in {data.second.name}.
                </p>
            )}

            <Card title="Average by subject" subtitle={`Each row joins the two averages. The figure on the right is ${data.first.name} minus ${data.second.name}.`}>
                <div className="flex flex-wrap gap-4 text-xs text-slate-600 dark:text-slate-400">
                    <span className="inline-flex items-center gap-1.5">
                        <span className={`h-2.5 w-2.5 rounded-full ${SERIES_1}`} /> {data.first.name}
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                        <span className={`h-2.5 w-2.5 rounded-full ${SERIES_2}`} /> {data.second.name}
                    </span>
                </div>
                <div className="space-y-3">
                    {data.subjects.map((row) => {
                        const a = row.first_average;
                        const b = row.second_average;
                        const lo = a !== null && b !== null ? Math.min(a, b) : null;
                        const hi = a !== null && b !== null ? Math.max(a, b) : null;
                        return (
                            <div key={row.subject} className="grid grid-cols-[minmax(6rem,10rem)_1fr_3.5rem] items-center gap-3 text-sm">
                                <span className="truncate text-slate-700 dark:text-slate-300">{row.subject}</span>
                                <div className="relative h-5">
                                    <div className="absolute inset-x-0 top-1/2 h-px bg-slate-200 dark:bg-slate-800" aria-hidden />
                                    {lo !== null && hi !== null && (
                                        <div className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-slate-400 dark:bg-slate-500" style={{ left: `${lo}%`, width: `${hi - lo}%` }} aria-hidden />
                                    )}
                                    {[
                                        { v: b, cls: SERIES_2, name: data.second.name },
                                        { v: a, cls: SERIES_1, name: data.first.name },
                                    ].map(
                                        (dot) =>
                                            dot.v !== null && (
                                                <button
                                                    key={dot.name}
                                                    type="button"
                                                    aria-label={`${row.subject}, ${dot.name}: average ${dot.v}%`}
                                                    className={`group absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-white dark:ring-slate-900 ${dot.cls} cursor-default focus:outline-none`}
                                                    style={{ left: `${Math.min(100, dot.v)}%` }}
                                                >
                                                    <Tip text={`${dot.name}: ${dot.v}%`} />
                                                </button>
                                            )
                                    )}
                                </div>
                                <span
                                    className={`text-right text-sm font-semibold tabular-nums ${
                                        row.change === null ? "text-slate-400" : row.change > 0 ? "text-emerald-700 dark:text-emerald-400" : row.change < 0 ? "text-rose-700 dark:text-rose-400" : "text-slate-500"
                                    }`}
                                >
                                    {row.change === null ? "–" : row.change > 0 ? `▲ ${row.change}` : row.change < 0 ? `▼ ${Math.abs(row.change)}` : "0"}
                                </span>
                            </div>
                        );
                    })}
                    <div className="grid grid-cols-[minmax(6rem,10rem)_1fr_3.5rem] gap-3 text-[10px] text-slate-400" aria-hidden>
                        <span />
                        <span className="flex justify-between">
                            <span>0%</span>
                            <span>50%</span>
                            <span>100%</span>
                        </span>
                        <span />
                    </div>
                </div>
                <TableView
                    head={["Subject", `${data.first.name} average`, `${data.second.name} average`, "Change (points)"]}
                    rows={data.subjects.map((r) => [r.subject, pct(r.first_average), pct(r.second_average), r.change === null ? "–" : r.change > 0 ? `+${r.change}` : r.change])}
                />
            </Card>
        </div>
    );
}
