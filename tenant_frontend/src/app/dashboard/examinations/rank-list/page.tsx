"use client";

import { useState } from "react";
import Link from "next/link";
import { AlertCircle, Crown, Printer, Search, Trophy, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Avatar } from "@/components/ui/avatar";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { useAcademicLevels, useSections } from "@/hooks/useAcademics";
import { useExaminations } from "@/hooks/useExaminations";
import { useRankList } from "@/hooks/useExamAllocation";
import { useInstitutionProfile } from "@/hooks/useProfile";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";
import type { RankRow } from "@/types/ExamAllocation";

const selectClass =
    "h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-200 cursor-pointer";

const MEDAL = [
    { ring: "ring-amber-400", step: "h-28 bg-gradient-to-b from-amber-300 to-amber-400 dark:from-amber-600 dark:to-amber-700", text: "text-amber-900 dark:text-amber-50" },
    { ring: "ring-slate-300", step: "h-20 bg-gradient-to-b from-slate-200 to-slate-300 dark:from-slate-600 dark:to-slate-700", text: "text-slate-700 dark:text-slate-100" },
    { ring: "ring-orange-300", step: "h-14 bg-gradient-to-b from-orange-200 to-orange-300 dark:from-orange-700 dark:to-orange-800", text: "text-orange-900 dark:text-orange-50" },
];

export default function RankListPage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("view_results")) return <Unauthorized />;
    return <RankListContent />;
}

function Podium({ toppers }: { toppers: RankRow[] }) {
    // Second on the left, first in the middle, third on the right.
    const order = [toppers[1], toppers[0], toppers[2]];
    return (
        <div className="flex items-end justify-center gap-3 pt-4 sm:gap-6">
            {order.map((t, i) => {
                if (!t) return <div key={i} className="w-24 sm:w-36" />;
                const place = i === 1 ? 0 : i === 0 ? 1 : 2;
                const m = MEDAL[place];
                return (
                    <div key={t.student_id} className="flex w-24 flex-col items-center sm:w-36">
                        {place === 0 && <Crown className="mb-1 h-6 w-6 text-amber-500" />}
                        <div className={`rounded-full ring-4 ${m.ring}`}>
                            <Avatar name={t.name} size={place === 0 ? "lg" : "md"} />
                        </div>
                        <p className="mt-2 line-clamp-2 text-center text-sm font-bold leading-tight text-slate-900 dark:text-white">{t.name}</p>
                        <p className="text-xs text-slate-500">{t.class}</p>
                        <p className="mt-1 text-lg font-extrabold tabular-nums text-slate-900 dark:text-white">{Number(t.percentage)}%</p>
                        <div className={`mt-2 flex w-full items-start justify-center rounded-t-xl pt-2 ${m.step}`}>
                            <span className={`text-2xl font-black ${m.text}`}>{t.rank}</span>
                        </div>
                    </div>
                );
            })}
        </div>
    );
}

function RankListContent() {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    const { data: sections = [] } = useSections();
    const { data: levels = [] } = useAcademicLevels();
    const { data: institution } = useInstitutionProfile();

    // Until someone picks, the first examination with published results (else the first) and the first class are shown.
    const [pickedExam, setExaminationId] = useState<string | null>(null);
    const examinationId = pickedExam ?? (examinations.find((e) => e.is_published) ?? examinations[0])?.id ?? "";
    const [scope, setScope] = useState<"section" | "level">("section");
    const [pickedTarget, setTarget] = useState<string | null>(null);
    const target = pickedTarget ?? (scope === "section" ? sections[0]?.id : levels[0]?.id) ?? "";
    const [includeFailed, setIncludeFailed] = useState(false);
    const [search, setSearch] = useState("");

    const examination = examinations.find((e) => e.id === examinationId);
    const published = !!examination?.is_published;
    const { data, isLoading } = useRankList(examinationId || undefined, scope, target || undefined, includeFailed, published);

    const q = search.trim().toLowerCase();
    const rows = data?.rows ?? [];
    const shown = q ? rows.filter((r) => r.name.toLowerCase().includes(q) || r.enrollment_id.toLowerCase().includes(q)) : rows;
    const top = rows.length ? Math.max(...rows.map((r) => Number(r.percentage))) : 100;

    return (
        <div className="max-w-5xl mx-auto space-y-5 pb-20">
            <style jsx global>{`
                @media print {
                    @page { size: A4 portrait; margin: 12mm; }
                    body { background: white !important; color: black !important; }
                    nav, header, aside, .no-print { display: none !important; }
                    .print-only { display: block !important; }
                }
            `}</style>

            <PageHeader
                className="no-print"
                icon={<Trophy className="h-6 w-6 text-amber-500" />}
                title="Rank List"
                description="Who came first, second and third, and everyone's rank, for a class or a whole grade."
                actions={
                    <Button variant="outline" disabled={rows.length === 0} onClick={() => window.print()} className="h-10 gap-1.5 cursor-pointer">
                        <Printer className="h-4 w-4" />
                        Print merit list
                    </Button>
                }
            />

            {/* Pickers */}
            <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 no-print">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_auto_1fr] sm:items-end">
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
                        <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Rank within</span>
                        <div className="inline-flex h-10 w-full rounded-lg border border-slate-200 bg-slate-50 p-0.5 dark:border-slate-700 dark:bg-slate-950" role="radiogroup" aria-label="Rank within">
                            {(
                                [
                                    ["section", "One section"],
                                    ["level", "Whole grade"],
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
                <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300 cursor-pointer">
                    <input
                        type="checkbox"
                        checked={includeFailed}
                        onChange={(e) => setIncludeFailed(e.target.checked)}
                        className="h-4 w-4 rounded border-slate-300 text-sky-600 focus:ring-sky-500"
                    />
                    Also list students who failed a subject (they get no rank)
                </label>
            </div>

            {!examinationId || !target ? (
                <EmptyState title="Choose an examination and a class" description="The rank list appears here." />
            ) : !published ? (
                <div className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50/60 p-5 dark:border-amber-900/40 dark:bg-amber-950/20">
                    <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                    <div className="space-y-1 text-sm">
                        <p className="font-semibold text-slate-900 dark:text-white">Ranks appear once this examination&apos;s results are published.</p>
                        <p className="text-slate-600 dark:text-slate-400">
                            See how marking is going in{" "}
                            <Link href="/dashboard/examinations/marks-progress" className="font-semibold text-sky-600 hover:underline dark:text-sky-400">
                                Marks Progress
                            </Link>
                            , or publish from the{" "}
                            <Link href="/dashboard/examinations" className="font-semibold text-sky-600 hover:underline dark:text-sky-400">
                                Exam Schedule
                            </Link>
                            .
                        </p>
                    </div>
                </div>
            ) : isLoading || !data ? (
                <LoadingState className="py-20" />
            ) : rows.length === 0 ? (
                <EmptyState title="No results for this class" description="No student in this class has published marks in this examination." />
            ) : (
                <article className="space-y-5">
                    {data.toppers && data.toppers.length > 0 && !q && (
                        <div className="rounded-2xl border border-slate-200 bg-gradient-to-b from-amber-50/60 to-white px-4 pb-0 pt-4 dark:border-slate-800 dark:from-amber-950/10 dark:to-slate-900 no-print">
                            <p className="text-center text-sm font-semibold text-slate-700 dark:text-slate-300">
                                Top of {data.title} · {data.examination.name}
                            </p>
                            <Podium toppers={data.toppers} />
                        </div>
                    )}

                    <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 sm:p-6">
                        {/* Printed heading */}
                        <div className="hidden space-y-1 border-b-2 border-black pb-3 text-center print-only">
                            <h2 className="text-lg font-bold uppercase tracking-wider">{institution?.name || "School"}</h2>
                            <p className="text-sm font-semibold">
                                Merit list · {data.examination.name} · {data.title}
                            </p>
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-3 no-print">
                            <p className="text-sm font-semibold text-slate-900 dark:text-white">
                                {data.title}: {rows.length} {rows.length === 1 ? "student" : "students"}
                            </p>
                            <div className="relative w-full sm:w-64">
                                <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                                <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Find a student's rank" aria-label="Find a student's rank" className="h-9 pl-9 pr-8" />
                                {search && (
                                    <button type="button" aria-label="Clear" onClick={() => setSearch("")} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400">
                                        <X className="h-4 w-4" />
                                    </button>
                                )}
                            </div>
                        </div>

                        <div className="overflow-x-auto">
                            <table className="w-full text-sm">
                                <thead>
                                    <tr className="border-b border-slate-200 text-left text-xs font-semibold text-slate-500 dark:border-slate-800">
                                        <th className="w-16 py-2 text-center">Rank</th>
                                        <th className="py-2">Student</th>
                                        <th className="py-2">Class</th>
                                        <th className="py-2 text-right">Marks</th>
                                        <th className="w-48 py-2 pl-4">Percentage</th>
                                        <th className="w-14 py-2 text-center">Grade</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                                    {shown.length === 0 && (
                                        <tr>
                                            <td colSpan={6} className="py-8 text-center text-slate-500">
                                                No student matches “{search}”.
                                            </td>
                                        </tr>
                                    )}
                                    {shown.map((row) => {
                                        const pct = Number(row.percentage);
                                        return (
                                            <tr key={row.student_id} className={row.rank && row.rank <= 3 ? "bg-amber-50/40 dark:bg-amber-950/10" : ""}>
                                                <td className="py-2.5 text-center">
                                                    {row.rank ? (
                                                        <span
                                                            className={`inline-flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold ${
                                                                row.rank === 1
                                                                    ? "bg-amber-400 text-amber-950"
                                                                    : row.rank === 2
                                                                      ? "bg-slate-300 text-slate-800"
                                                                      : row.rank === 3
                                                                        ? "bg-orange-300 text-orange-950"
                                                                        : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                                                            }`}
                                                        >
                                                            {row.rank}
                                                        </span>
                                                    ) : (
                                                        <span className="text-slate-400">–</span>
                                                    )}
                                                </td>
                                                <td className="py-2.5">
                                                    <p className="font-semibold text-slate-900 dark:text-white">
                                                        {row.name}
                                                        {!row.is_pass && (
                                                            <span className="ml-2 rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-700 dark:bg-rose-950 dark:text-rose-300">
                                                                Failed a subject
                                                            </span>
                                                        )}
                                                    </p>
                                                    <p className="text-xs text-slate-500">{row.enrollment_id}</p>
                                                </td>
                                                <td className="py-2.5 text-slate-600 dark:text-slate-400">{row.class}</td>
                                                <td className="py-2.5 text-right tabular-nums">
                                                    <span className="font-semibold text-slate-900 dark:text-white">{Number(row.total_marks)}</span>
                                                    <span className="text-slate-400"> / {Number(row.max_marks)}</span>
                                                </td>
                                                <td className="py-2.5 pl-4">
                                                    <div className="flex items-center gap-2">
                                                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800 no-print">
                                                            <div
                                                                className={`h-full rounded-full ${row.is_pass ? "bg-sky-500" : "bg-rose-400"}`}
                                                                style={{ width: `${(pct / (top || 100)) * 100}%` }}
                                                            />
                                                        </div>
                                                        <span className="w-14 text-right font-bold tabular-nums text-slate-900 dark:text-white">{pct}%</span>
                                                    </div>
                                                </td>
                                                <td className="py-2.5 text-center font-bold text-slate-700 dark:text-slate-300">{row.grade || "–"}</td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </article>
            )}
        </div>
    );
}
