"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
    Building,
    FileCheck2,
    Clock,
    AlertTriangle,
    CheckCircle2,
    AlertCircle,
    SlidersHorizontal,
    Calendar,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { TableShell } from "@/components/common/table/TableShell";
import { useRoomReports } from "@/hooks/useExamAllocation";
import { useExaminations } from "@/hooks/useExaminations";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";

const selectClass =
    "h-9 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs sm:text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 cursor-pointer";

export default function RoomReportsPage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("manage_exam_allocation")) return <Unauthorized />;
    return <Content />;
}

function Content() {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    const [examinationId, setExaminationId] = useState("");
    const { data = [], isLoading } = useRoomReports(examinationId || undefined);

    // Auto-select first exam
    useEffect(() => {
        if (!examinationId && examinations.length > 0) {
            setExaminationId(examinations[0].id);
        }
    }, [examinationId, examinations]);

    const waiting = data.filter((r) => !r.submitted).length;
    const mismatched = data.filter((r) => r.submitted && r.difference !== 0).length;
    const verified = data.filter((r) => r.submitted && r.difference === 0).length;

    return (
        <div className="max-w-5xl mx-auto space-y-6">
            {/* Header */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <div>
                    <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2.5">
                        <div className="p-2 rounded-xl bg-sky-100 dark:bg-sky-950/70 text-sky-700 dark:text-sky-300">
                            <FileCheck2 className="h-5 w-5" />
                        </div>
                        Examination Room Reports
                    </h1>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
                        Monitor hall invigilator submission logs, collected answer sheet counts, reconciliation alerts, and reported exam room incidents.
                    </p>
                </div>
            </div>

            {/* Examination Picker & Summary Metrics Bar */}
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-2xs space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2.5">
                        <label className="text-xs font-semibold text-slate-600 dark:text-slate-400 shrink-0">
                            Examination:
                        </label>
                        <select
                            aria-label="Filter room reports by examination"
                            className={selectClass}
                            value={examinationId}
                            onChange={(e) => setExaminationId(e.target.value)}
                        >
                            <option value="">Choose an examination</option>
                            {examinations.map((exam) => (
                                <option key={exam.id} value={exam.id}>
                                    {exam.name}
                                </option>
                            ))}
                        </select>
                    </div>

                    {data.length > 0 && (
                        <div className="flex flex-wrap items-center gap-2 text-xs font-medium">
                            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                                <Building className="h-3.5 w-3.5 text-slate-400" />
                                {data.length} Rooms
                            </span>

                            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border ${
                                waiting > 0
                                    ? "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800"
                                    : "bg-slate-50 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700"
                            }`}>
                                <Clock className="h-3.5 w-3.5" />
                                {waiting} Pending Submission
                            </span>

                            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border ${
                                mismatched > 0
                                    ? "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-800"
                                    : "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800"
                            }`}>
                                {mismatched > 0 ? <AlertTriangle className="h-3.5 w-3.5" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                                {mismatched > 0 ? `${mismatched} Discrepancies` : `${verified} Verified Balanced`}
                            </span>
                        </div>
                    )}
                </div>
            </div>

            {/* Reports Content */}
            {!examinationId ? (
                <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-12 text-center">
                    <Building className="h-8 w-8 text-slate-400 mx-auto mb-2" />
                    <h3 className="font-semibold text-slate-900 dark:text-white text-base">Select an examination</h3>
                    <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">Choose an examination above to inspect hall invigilation reports and script tallies.</p>
                </div>
            ) : isLoading ? (
                <LoadingState className="py-16" />
            ) : data.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-12 text-center">
                    <Building className="h-8 w-8 text-slate-400 mx-auto mb-2" />
                    <h3 className="font-semibold text-slate-900 dark:text-white text-base">No examination rooms allocated</h3>
                    <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 max-w-sm mx-auto">
                        Allocate halls and invigilators to this examination to activate attendance logs and room submission reports.
                    </p>
                    <Button asChild size="sm" className="mt-4 gap-1.5 cursor-pointer">
                        <Link href="/dashboard/examinations/allocation">
                            <SlidersHorizontal className="h-3.5 w-3.5" />
                            <span>Go to Room Allocation</span>
                        </Link>
                    </Button>
                </div>
            ) : (
                <TableShell>
                    <Table className="min-w-[800px]">
                        <TableHeader>
                            <TableRow>
                                <TableHead className="pl-4 whitespace-nowrap">Examination Hall</TableHead>
                                <TableHead className="whitespace-nowrap">Session Date & Time</TableHead>
                                <TableHead className="whitespace-nowrap">Answer Scripts Tally</TableHead>
                                <TableHead className="whitespace-nowrap">Status</TableHead>
                                <TableHead className="text-right pr-4 whitespace-nowrap">Incidents & Notes</TableHead>
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            {data.map((r) => {
                                const isMismatched = r.submitted && r.difference !== 0;
                                return (
                                    <TableRow key={`${r.sitting}-${r.room_id}`} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                                        <TableCell className="font-semibold text-slate-900 dark:text-white pl-4 whitespace-nowrap">
                                            <div className="flex items-center gap-2">
                                                <div className="p-1.5 rounded-lg bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300">
                                                    <Building className="h-4 w-4" />
                                                </div>
                                                <span>{r.room}</span>
                                            </div>
                                        </TableCell>

                                        <TableCell className="whitespace-nowrap text-xs">
                                            <div className="font-mono text-slate-700 dark:text-slate-300 font-medium">
                                                {r.date}
                                            </div>
                                            <div className="text-slate-400 font-mono text-[11px]">
                                                {r.start_time.slice(0, 5)} - {r.end_time.slice(0, 5)}
                                            </div>
                                        </TableCell>

                                        <TableCell className="whitespace-nowrap">
                                            {!r.submitted ? (
                                                <span className="text-xs text-slate-400 italic">
                                                    {r.expected} scripts expected
                                                </span>
                                            ) : (
                                                <div className="space-y-0.5">
                                                    <div className={`text-xs font-bold ${
                                                        isMismatched ? "text-rose-600 dark:text-rose-400" : "text-emerald-600 dark:text-emerald-400"
                                                    }`}>
                                                        {r.scripts_collected} of {r.expected} scripts
                                                    </div>
                                                    {isMismatched && r.difference !== null && (
                                                        <div className="text-[11px] font-semibold text-rose-500">
                                                            {r.difference > 0 ? `+${r.difference} extra` : `${r.difference} missing`}
                                                        </div>
                                                    )}
                                                </div>
                                            )}
                                            <div className="text-[11px] text-slate-400">
                                                {r.seated} seated, {r.absent} absent, {r.late} late
                                            </div>
                                        </TableCell>

                                        <TableCell className="whitespace-nowrap">
                                            {!r.submitted ? (
                                                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/80 shadow-2xs">
                                                    <Clock className="h-3 w-3" />
                                                    <span>Not Reported</span>
                                                </span>
                                            ) : isMismatched ? (
                                                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/80 shadow-2xs">
                                                    <AlertTriangle className="h-3 w-3" />
                                                    <span>Discrepancy</span>
                                                </span>
                                            ) : (
                                                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/80 shadow-2xs">
                                                    <CheckCircle2 className="h-3 w-3" />
                                                    <span>Verified Complete</span>
                                                </span>
                                            )}
                                        </TableCell>

                                        <TableCell className="text-right pr-4">
                                            {r.has_incidents ? (
                                                <div className="inline-flex flex-col items-end gap-1 max-w-xs">
                                                    <span className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/60 border border-amber-200 dark:border-amber-800 px-2 py-0.5 rounded">
                                                        <AlertCircle className="h-3 w-3" />
                                                        Incident Logged
                                                    </span>
                                                    <p className="text-[11px] text-slate-500 italic text-right truncate max-w-[240px]">
                                                        &ldquo;{r.incidents}&rdquo;
                                                    </p>
                                                </div>
                                            ) : (
                                                <span className="text-xs text-slate-400">No incidents</span>
                                            )}
                                        </TableCell>
                                    </TableRow>
                                );
                            })}
                        </TableBody>
                    </Table>
                </TableShell>
            )}
        </div>
    );
}
