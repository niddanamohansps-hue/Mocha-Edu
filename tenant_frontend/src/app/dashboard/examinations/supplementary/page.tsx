"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
    Download,
    RefreshCw,
    CheckCircle2,
    Clock,
    AlertCircle,
    Users,
    FileSpreadsheet,
    Calendar,
    ArrowRight,
    Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { TableShell } from "@/components/common/table/TableShell";
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from "@/components/ui/table";
import { useExamTypes, useExaminations } from "@/hooks/useExaminations";
import { useStartSupplementary, useSupplementaryFor } from "@/hooks/useExamAllocation";
import { downloadCsv } from "@/lib/csv";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";

const selectClass =
    "h-9 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs sm:text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 cursor-pointer";

export default function SupplementaryPage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("view_examinations")) return <Unauthorized />;
    return <SupplementaryContent canManage={isOwner || can("manage_examinations")} />;
}

function SupplementaryContent({ canManage }: { canManage: boolean }) {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    const { data: types = [] } = useExamTypes();
    const [originalId, setOriginalId] = useState("");
    const original = examinations.find((e) => e.id === originalId);
    const { data: found, isLoading } = useSupplementaryFor(originalId || undefined);
    const start = useStartSupplementary();

    const [name, setName] = useState("");
    const [typeId, setTypeId] = useState("");
    const [from, setFrom] = useState("");
    const [to, setTo] = useState("");

    // Only published examinations that are not themselves re-sits can have a supplementary examination.
    const eligible = examinations.filter((e) => e.is_published && !e.supplementary_of);

    // Auto-select first eligible published examination
    useEffect(() => {
        if (!originalId && eligible.length > 0) {
            setOriginalId(eligible[0].id);
        }
    }, [eligible, originalId]);

    // Auto-populate default name when original changes
    useEffect(() => {
        if (original) {
            setName(`Supplementary ${original.name}`);
        }
    }, [original]);

    // Auto-default exam type
    useEffect(() => {
        if (!typeId && types.length > 0) {
            setTypeId(types[0].id);
        }
    }, [types, typeId]);

    return (
        <div className="max-w-5xl mx-auto space-y-6 pb-20">
            <PageHeader
                icon={<RefreshCw className="h-6 w-6 text-sky-600 dark:text-sky-400" />}
                title="Supplementary & Re-Sit Examinations"
                description="Manage eligibility rosters, re-sit schedules, and score recording for students requiring second-chance academic evaluations."
            />

            {/* Elevated Source Examination Picker */}
            <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800 p-4 sm:p-5 shadow-2xs space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                        <div className="p-2 rounded-xl bg-sky-50 dark:bg-sky-950/60 text-sky-600 dark:text-sky-400 border border-sky-100 dark:border-sky-900/50">
                            <RefreshCw className="h-4 w-4" />
                        </div>
                        <div>
                            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                                Parent Examination Term
                            </h2>
                            <p className="text-xs text-slate-500">
                                Select a published examination to inspect or establish supplementary re-sit rosters
                            </p>
                        </div>
                    </div>

                    {original && (
                        <Badge
                            variant="outline"
                            className="bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 text-xs font-semibold px-2.5 py-1"
                        >
                            Published Cohort
                        </Badge>
                    )}
                </div>

                <div className="pt-1">
                    <select
                        aria-label="Published examination"
                        className={`w-full ${selectClass}`}
                        value={originalId}
                        onChange={(e) => setOriginalId(e.target.value)}
                    >
                        <option value="">Choose a published examination</option>
                        {eligible.map((exam) => (
                            <option key={exam.id} value={exam.id}>
                                {exam.name}
                            </option>
                        ))}
                    </select>
                </div>
            </div>

            {eligible.length === 0 ? (
                <div className="p-8 rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/30 text-center space-y-3">
                    <RefreshCw className="h-8 w-8 text-slate-400 mx-auto" />
                    <h3 className="text-sm font-bold text-slate-800 dark:text-slate-200">
                        No published examinations eligible for re-sits
                    </h3>
                    <p className="text-xs text-slate-500 max-w-md mx-auto">
                        Supplementary examinations are organized for candidates who were absent or did not achieve passing benchmarks in officially published term examinations.
                    </p>
                    <Button asChild variant="outline" size="sm" className="h-8 text-xs font-semibold">
                        <Link href="/dashboard/examinations">
                            <span>Open Exam Schedule</span>
                            <ArrowRight className="w-3.5 h-3.5 ml-1" />
                        </Link>
                    </Button>
                </div>
            ) : !originalId ? (
                <EmptyState
                    title="Choose a published examination"
                    description="Select an examination above to view existing re-sit candidates or create a new supplementary evaluation."
                />
            ) : isLoading ? (
                <LoadingState className="py-20" />
            ) : !found ? (
                canManage ? (
                    <section className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 shadow-2xs">
                        <div className="border-b border-slate-100 dark:border-slate-800 pb-3">
                            <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                                Initialize Supplementary Examination for {original?.name}
                            </h2>
                            <p className="text-xs text-slate-500">
                                This will automatically audit student marks in {original?.name} and populate candidate rosters for eligible students who failed or were absent
                            </p>
                        </div>

                        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                            <div className="grid gap-1.5">
                                <Label htmlFor="supp-name" className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                                    Supplementary Exam Name
                                </Label>
                                <Input
                                    id="supp-name"
                                    value={name}
                                    placeholder={`Supplementary ${original?.name ?? ""}`}
                                    onChange={(e) => setName(e.target.value)}
                                    className="h-9 text-xs"
                                />
                            </div>

                            <div className="grid gap-1.5">
                                <Label htmlFor="supp-type" className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                                    Examination Classification Type
                                </Label>
                                <select
                                    id="supp-type"
                                    className={selectClass}
                                    value={typeId}
                                    onChange={(e) => setTypeId(e.target.value)}
                                >
                                    <option value="">Select type</option>
                                    {types.map((t) => (
                                        <option key={t.id} value={t.id}>
                                            {t.name}
                                        </option>
                                    ))}
                                </select>
                            </div>

                            <div className="grid gap-1.5">
                                <Label htmlFor="supp-from" className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                                    Window Start Date
                                </Label>
                                <Input
                                    id="supp-from"
                                    type="date"
                                    value={from}
                                    onChange={(e) => setFrom(e.target.value)}
                                    className="h-9 text-xs"
                                />
                            </div>

                            <div className="grid gap-1.5">
                                <Label htmlFor="supp-to" className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                                    Window End Date
                                </Label>
                                <Input
                                    id="supp-to"
                                    type="date"
                                    value={to}
                                    onChange={(e) => setTo(e.target.value)}
                                    className="h-9 text-xs"
                                />
                            </div>
                        </div>

                        <div className="pt-2 flex justify-end">
                            <Button
                                disabled={start.isPending || !typeId || !from || !to}
                                onClick={() =>
                                    start.mutate({
                                        original: originalId,
                                        name: name.trim() || `Supplementary ${original?.name ?? ""}`,
                                        exam_type: typeId,
                                        start_date: from,
                                        end_date: to,
                                    })
                                }
                                className="h-9 px-4 text-xs font-semibold gap-1.5 cursor-pointer"
                            >
                                <RefreshCw className={`w-3.5 h-3.5 ${start.isPending ? "animate-spin" : ""}`} />
                                {start.isPending ? "Generating Rosters..." : "Create Supplementary Exam & Build Rosters"}
                            </Button>
                        </div>
                    </section>
                ) : (
                    <EmptyState
                        title="No supplementary examination created yet"
                        description="Administrative permissions required to establish supplementary examination sessions."
                    />
                )
            ) : (
                <section className="space-y-5 animate-in fade-in duration-300">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                        <div>
                            <h2 className="text-base font-bold text-slate-900 dark:text-white">
                                {found.examination.name}
                            </h2>
                            <p className="text-xs text-slate-500">
                                Active re-sit session linked to {original?.name}
                            </p>
                        </div>
                        <div className="flex gap-2">
                            <Button asChild variant="outline" size="sm" className="h-8 text-xs font-semibold">
                                <Link href="/dashboard/examinations">
                                    <span>Configure Schedules</span>
                                    <ArrowRight className="w-3.5 h-3.5 ml-1" />
                                </Link>
                            </Button>
                            <Button
                                variant="outline"
                                size="sm"
                                onClick={() =>
                                    downloadCsv("supplementary-candidates.csv", [
                                        ["Student", "Enrollment no.", "Class", "Subject", "Why", "Original %", "Re-sit %", "Outcome"],
                                        ...found.rows.map((r) => [
                                            r.name,
                                            r.enrollment_id,
                                            r.class,
                                            r.subject,
                                            r.reason,
                                            r.original_percentage,
                                            r.resit_percentage,
                                            r.cleared === null ? "Waiting" : r.cleared ? "Cleared" : "Not cleared",
                                        ]),
                                    ])
                                }
                                className="h-8 text-xs font-semibold gap-1.5 cursor-pointer"
                            >
                                <Download className="h-3.5 w-3.5" />
                                <span>Export CSV</span>
                            </Button>
                        </div>
                    </div>

                    {/* Metric Cards */}
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                        <Tile
                            icon={<FileSpreadsheet className="w-4 h-4 text-sky-600" />}
                            label="Papers to Re-Sit"
                            value={found.summary.candidates}
                            subtext="Total papers"
                        />
                        <Tile
                            icon={<Users className="w-4 h-4 text-indigo-600" />}
                            label="Candidates"
                            value={found.summary.students}
                            subtext="Unique students"
                        />
                        <Tile
                            icon={<CheckCircle2 className="w-4 h-4 text-emerald-600" />}
                            label="Cleared"
                            value={found.summary.cleared}
                            subtext="Passed re-sit"
                            tone="good"
                        />
                        <Tile
                            icon={<AlertCircle className="w-4 h-4 text-rose-600" />}
                            label="Not Cleared"
                            value={found.summary.not_cleared}
                            subtext="Failed re-sit"
                            tone={found.summary.not_cleared ? "bad" : undefined}
                        />
                        <Tile
                            icon={<Clock className="w-4 h-4 text-amber-500" />}
                            label="Pending Evaluation"
                            value={found.summary.waiting}
                            subtext="Awaiting marks"
                        />
                    </div>

                    {/* Eligible Roster Table */}
                    <TableShell>
                        <Table>
                            <TableHeader>
                                <TableRow>
                                    <TableHead className="pl-4">Student Candidate</TableHead>
                                    <TableHead>Class</TableHead>
                                    <TableHead>Subject Paper</TableHead>
                                    <TableHead>Re-Sit Reason</TableHead>
                                    <TableHead className="text-center">Original Score</TableHead>
                                    <TableHead className="text-center">Re-Sit Score</TableHead>
                                    <TableHead className="pr-4 text-right">Outcome</TableHead>
                                </TableRow>
                            </TableHeader>
                            <TableBody striped>
                                {found.rows.map((row) => (
                                    <TableRow
                                        key={`${row.student_id}-${row.subject_id}`}
                                        className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40"
                                    >
                                        <TableCell className="pl-4 py-3">
                                            <div className="font-semibold text-xs text-slate-900 dark:text-white">
                                                {row.name}
                                            </div>
                                            <div className="text-[10px] text-slate-400 font-mono">
                                                {row.enrollment_id}
                                            </div>
                                        </TableCell>
                                        <TableCell className="py-3 text-xs text-slate-600 dark:text-slate-400">
                                            {row.class}
                                        </TableCell>
                                        <TableCell className="py-3 font-medium text-xs text-slate-900 dark:text-white">
                                            {row.subject}
                                        </TableCell>
                                        <TableCell className="py-3">
                                            {row.reason === "absent" ? (
                                                <Badge
                                                    variant="outline"
                                                    className="bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/40 dark:text-amber-300 text-[11px] font-semibold"
                                                >
                                                    Absent
                                                </Badge>
                                            ) : (
                                                <Badge
                                                    variant="destructive"
                                                    className="text-[11px] font-semibold"
                                                >
                                                    Below Benchmark
                                                </Badge>
                                            )}
                                        </TableCell>
                                        <TableCell className="py-3 text-center font-mono text-xs text-slate-500">
                                            {row.original_percentage !== null
                                                ? `${Number(row.original_percentage)}%`
                                                : "—"}
                                        </TableCell>
                                        <TableCell className="py-3 text-center font-mono text-xs font-bold text-sky-600 dark:text-sky-400">
                                            {row.resit_percentage !== null
                                                ? `${row.resit_percentage}%`
                                                : "—"}
                                        </TableCell>
                                        <TableCell className="pr-4 py-3 text-right">
                                            {row.cleared === null ? (
                                                <Badge
                                                    variant="outline"
                                                    className="bg-slate-50 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 text-[11px] font-semibold"
                                                >
                                                    Pending
                                                </Badge>
                                            ) : row.cleared ? (
                                                <Badge
                                                    variant="outline"
                                                    className="border-emerald-300 text-emerald-700 bg-emerald-50 text-[11px] font-semibold dark:bg-emerald-950/40 dark:text-emerald-300"
                                                >
                                                    Cleared
                                                </Badge>
                                            ) : (
                                                <Badge
                                                    variant="destructive"
                                                    className="text-[11px] font-semibold"
                                                >
                                                    Not Cleared
                                                </Badge>
                                            )}
                                        </TableCell>
                                    </TableRow>
                                ))}
                            </TableBody>
                        </Table>
                    </TableShell>
                </section>
            )}
        </div>
    );
}

function Tile({
    icon,
    label,
    value,
    subtext,
    tone,
}: {
    icon: React.ReactNode;
    label: string;
    value: number;
    subtext: string;
    tone?: "good" | "bad";
}) {
    const valueColor =
        tone === "good"
            ? "text-emerald-600 dark:text-emerald-400"
            : tone === "bad"
            ? "text-rose-600 dark:text-rose-400"
            : "text-slate-900 dark:text-white";

    return (
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 shadow-2xs space-y-1">
            <div className="flex items-center justify-between text-slate-500">
                <span className="text-xs font-semibold">{label}</span>
                {icon}
            </div>
            <div className={`text-xl font-bold font-mono ${valueColor}`}>{value}</div>
            <div className="text-[11px] text-slate-400">{subtext}</div>
        </div>
    );
}
