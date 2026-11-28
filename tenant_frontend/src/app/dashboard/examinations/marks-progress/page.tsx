"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
    CheckCircle2,
    Clock,
    AlertTriangle,
    CheckSquare,
    Bell,
    Calendar,
    ArrowUpRight,
    Lock,
    BookOpen,
    User,
    FileSpreadsheet,
    AlertCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { TableShell } from "@/components/common/table/TableShell";
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from "@/components/ui/table";
import { useMarksProgress, useRemindTeachers, useSetMarksDueDate } from "@/hooks/useExamAllocation";
import { useExaminations } from "@/hooks/useExaminations";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";
import type { MarksProgressRow } from "@/types/ExamAllocation";

const selectClass =
    "h-9 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs sm:text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 cursor-pointer";

export default function MarksProgressPage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("view_examinations")) return <Unauthorized />;
    return <MarksProgressContent canManage={isOwner || can("manage_examinations")} />;
}

function MarksProgressContent({ canManage }: { canManage: boolean }) {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    const [examinationId, setExaminationId] = useState("");
    const examination = examinations.find((e) => e.id === examinationId);
    const { data, isLoading } = useMarksProgress(examinationId || undefined);
    const remind = useRemindTeachers();
    const setDue = useSetMarksDueDate();
    const [dueEdit, setDueEdit] = useState<string | null>(null);
    const due = dueEdit ?? examination?.marks_due_date ?? "";

    // Auto-select first examination
    useEffect(() => {
        if (!examinationId && examinations.length > 0) {
            setExaminationId(examinations[0].id);
        }
    }, [examinationId, examinations]);

    return (
        <div className="max-w-5xl mx-auto space-y-6">
            {/* Header */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <div>
                    <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2.5">
                        <div className="p-2 rounded-xl bg-sky-100 dark:bg-sky-950/70 text-sky-700 dark:text-sky-300">
                            <CheckSquare className="h-5 w-5" />
                        </div>
                        Marks Entry Progress
                    </h1>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
                        Track paper evaluation completion across all curriculum subjects, monitor teacher grading deadlines, and dispatch automated reminder alerts.
                    </p>
                </div>

                <Button asChild variant="outline" size="sm" className="gap-2 cursor-pointer shadow-2xs shrink-0 font-semibold">
                    <Link href="/dashboard/examinations/marks">
                        <span>Go to Marks Entry Desk</span>
                        <ArrowUpRight className="h-4 w-4" />
                    </Link>
                </Button>
            </div>

            {/* Controls Card */}
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-2xs space-y-3">
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2.5">
                        <label className="text-xs font-semibold text-slate-600 dark:text-slate-400 shrink-0">
                            Target Examination:
                        </label>
                        <select
                            aria-label="Filter progress by examination"
                            className={selectClass}
                            value={examinationId}
                            onChange={(e) => {
                                setExaminationId(e.target.value);
                                setDueEdit(null);
                            }}
                        >
                            <option value="">Choose an examination</option>
                            {examinations.map((exam) => (
                                <option key={exam.id} value={exam.id}>
                                    {exam.name}
                                </option>
                            ))}
                        </select>
                    </div>

                    {examination && canManage && !examination.is_published && (
                        <div className="flex flex-wrap items-center gap-2.5">
                            <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-600 dark:text-slate-400">
                                <Calendar className="h-3.5 w-3.5 text-slate-400" />
                                <span>Marks Due By:</span>
                            </div>
                            <Input
                                type="date"
                                aria-label="Marks due date"
                                className="w-36 h-8 text-xs font-medium"
                                value={due}
                                onChange={(e) => setDueEdit(e.target.value)}
                            />
                            {dueEdit !== null && (
                                <Button
                                    size="sm"
                                    variant="outline"
                                    className="h-8 text-xs font-semibold cursor-pointer"
                                    disabled={setDue.isPending}
                                    onClick={() =>
                                        setDue.mutate(
                                            { examination: examinationId, date: dueEdit || null },
                                            { onSuccess: () => setDueEdit(null) }
                                        )
                                    }
                                >
                                    Save Due Date
                                </Button>
                            )}
                            <Button
                                size="sm"
                                className="h-8 gap-1.5 text-xs font-semibold cursor-pointer"
                                disabled={remind.isPending || (data && data.summary.complete === data.summary.papers)}
                                onClick={() => remind.mutate(examinationId)}
                            >
                                <Bell className="h-3.5 w-3.5" />
                                <span>Remind Teachers</span>
                            </Button>
                        </div>
                    )}
                </div>
            </div>

            {/* Metrics & Table */}
            {!examinationId ? (
                <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-12 text-center">
                    <CheckSquare className="h-8 w-8 text-slate-400 mx-auto mb-2" />
                    <h3 className="font-semibold text-slate-900 dark:text-white text-base">Select an examination</h3>
                    <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">Choose an examination above to inspect mark entry progress across departments.</p>
                </div>
            ) : isLoading || !data || !examination ? (
                <LoadingState className="py-16" />
            ) : (
                <>
                    {/* Summary Metric Tiles */}
                    <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
                        <Tile
                            label="Scheduled Papers"
                            value={data.summary.papers}
                            icon={<FileSpreadsheet className="h-4 w-4 text-slate-400" />}
                        />
                        <Tile
                            label="Complete"
                            value={data.summary.complete}
                            icon={<CheckCircle2 className="h-4 w-4 text-emerald-500" />}
                            tone="good"
                        />
                        <Tile
                            label="In Progress"
                            value={data.summary.in_progress}
                            icon={<Clock className="h-4 w-4 text-sky-500" />}
                            tone="info"
                        />
                        <Tile
                            label="Not Started"
                            value={data.summary.not_started}
                            icon={<AlertCircle className="h-4 w-4 text-amber-500" />}
                        />
                        <Tile
                            label="Late / Overdue"
                            value={data.summary.overdue}
                            icon={<AlertTriangle className="h-4 w-4 text-rose-500" />}
                            tone={data.summary.overdue ? "bad" : undefined}
                        />
                    </div>

                    {data.rows.length === 0 ? (
                        <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-12 text-center">
                            <BookOpen className="h-8 w-8 text-slate-400 mx-auto mb-2" />
                            <h3 className="font-semibold text-slate-900 dark:text-white text-base">No papers scheduled for this examination</h3>
                            <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">Configure subjects in the Exam Schedule to track grading progress.</p>
                        </div>
                    ) : (
                        <TableShell>
                            <Table className="min-w-[800px]">
                                <TableHeader>
                                    <TableRow>
                                        <TableHead className="pl-4 whitespace-nowrap">Subject & Section</TableHead>
                                        <TableHead className="whitespace-nowrap">Assigned Evaluator</TableHead>
                                        <TableHead className="whitespace-nowrap">Grading Progress</TableHead>
                                        <TableHead className="text-right pr-4 whitespace-nowrap">Evaluation Status</TableHead>
                                    </TableRow>
                                </TableHeader>
                                <TableBody>
                                    {data.rows.map((row) => {
                                        const pct = row.expected ? Math.round((row.entered / row.expected) * 100) : 0;
                                        return (
                                            <TableRow key={row.schedule} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                                                <TableCell className="pl-4 whitespace-nowrap">
                                                    <div className="font-semibold text-slate-900 dark:text-white">
                                                        {row.subject}
                                                    </div>
                                                    <div className="text-xs text-slate-500 flex items-center gap-1.5 mt-0.5">
                                                        <span className="bg-slate-100 dark:bg-slate-800 px-1.5 py-0.2 rounded font-medium text-slate-700 dark:text-slate-300">
                                                            {row.class}
                                                        </span>
                                                        <span>•</span>
                                                        <span className="font-mono text-slate-400">{row.date}</span>
                                                    </div>
                                                </TableCell>

                                                <TableCell className="whitespace-nowrap">
                                                    {row.teachers.length ? (
                                                        <div className="flex items-center gap-1.5 text-xs font-medium text-slate-800 dark:text-slate-200">
                                                            <User className="h-3.5 w-3.5 text-slate-400" />
                                                            <span>{row.teachers.join(", ")}</span>
                                                        </div>
                                                    ) : (
                                                        <span className="text-xs text-amber-600 dark:text-amber-400 font-medium">
                                                            Teacher unassigned
                                                        </span>
                                                    )}
                                                </TableCell>

                                                <TableCell className="whitespace-nowrap">
                                                    <div className="flex items-center gap-3">
                                                        <div className="h-2 w-28 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                                                            <div
                                                                className={`h-full rounded-full transition-all ${
                                                                    pct === 100
                                                                        ? "bg-emerald-500"
                                                                        : pct > 0
                                                                        ? "bg-sky-500"
                                                                        : "bg-slate-300 dark:bg-slate-600"
                                                                }`}
                                                                style={{ width: `${pct}%` }}
                                                            />
                                                        </div>
                                                        <span className="text-xs font-mono font-bold text-slate-700 dark:text-slate-300">
                                                            {row.entered}/{row.expected}
                                                        </span>
                                                        <span className="text-[11px] font-semibold text-slate-400">
                                                            ({pct}%)
                                                        </span>
                                                    </div>
                                                </TableCell>

                                                <TableCell className="text-right pr-4 whitespace-nowrap">
                                                    <div className="inline-flex items-center gap-1.5 justify-end">
                                                        {row.state === "complete" ? (
                                                            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/80">
                                                                <CheckCircle2 className="h-3 w-3" /> Complete
                                                            </span>
                                                        ) : row.state === "in_progress" ? (
                                                            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-sky-50 text-sky-700 border border-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:border-sky-800/80">
                                                                <Clock className="h-3 w-3" /> In Progress
                                                            </span>
                                                        ) : (
                                                            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700">
                                                                <AlertCircle className="h-3 w-3" /> Not Started
                                                            </span>
                                                        )}

                                                        {row.locked && (
                                                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200 dark:bg-amber-950/60 dark:text-amber-300">
                                                                <Lock className="h-3 w-3" /> Locked
                                                            </span>
                                                        )}

                                                        {row.overdue && (
                                                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-300">
                                                                <AlertTriangle className="h-3 w-3" /> Overdue
                                                            </span>
                                                        )}
                                                    </div>
                                                </TableCell>
                                            </TableRow>
                                        );
                                    })}
                                </TableBody>
                            </Table>
                        </TableShell>
                    )}

                    <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 bg-slate-50/50 dark:bg-slate-900/50 text-xs text-slate-500 dark:text-slate-400 flex items-center justify-between">
                        <span>A score is marked as evaluated once scores are saved or the student is marked as Absent, Medical, Malpractice, or Exempt.</span>
                        <Link href="/dashboard/examinations/marks" className="font-semibold text-sky-600 dark:text-sky-400 hover:underline shrink-0">
                            Open Marks Entry Desk →
                        </Link>
                    </div>
                </>
            )}
        </div>
    );
}

function Tile({ label, value, tone, icon }: { label: string; value: number; tone?: "good" | "bad" | "info"; icon?: React.ReactNode }) {
    const color =
        tone === "good"
            ? "text-emerald-600 dark:text-emerald-400"
            : tone === "bad"
            ? "text-rose-600 dark:text-rose-400"
            : tone === "info"
            ? "text-sky-600 dark:text-sky-400"
            : "text-slate-900 dark:text-white";

    return (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-2xs space-y-1">
            <div className="flex items-center justify-between text-slate-400">
                <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</span>
                {icon}
            </div>
            <div className={`text-2xl font-bold ${color}`}>{value}</div>
        </div>
    );
}
