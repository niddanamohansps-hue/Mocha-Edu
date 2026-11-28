"use client";

import { useState } from "react";
import {
    AlertTriangle,
    Plus,
    Clock,
    CheckCircle2,
    XCircle,
    AlertCircle,
    User,
    BookOpen,
    Gavel,
    FileText,
    ChevronRight,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import axiosInstance from "@/lib/axios";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import {
    useDecideMalpractice,
    useMalpracticeCases,
    useReportMalpractice,
    useUpdateMalpractice,
} from "@/hooks/useExamAllocation";
import { useExamSchedules, useExaminations } from "@/hooks/useExaminations";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";
import type { MalpracticeCase, MalpracticeDecision } from "@/types/ExamAllocation";

const selectClass =
    "h-9 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs sm:text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 cursor-pointer";

const DECISIONS: { value: MalpracticeDecision; label: string; help: string }[] = [
    { value: "dismissed", label: "Dismiss, no action", help: "The student is cleared and their score stands." },
    { value: "warning", label: "Warning, marks stand", help: "Formal reprimand issued to student record; paper marks stand." },
    { value: "marks_cancelled", label: "Cancel this paper's marks", help: "The score for this specific exam subject is voided." },
    { value: "all_papers_cancelled", label: "Cancel all papers in this examination", help: "All subject marks for this student across this examination are voided." },
];

export default function MalpracticePage() {
    const { can, isOwner } = usePermissions();
    const canReport = isOwner || can("report_exam_malpractice");
    const canDecide = isOwner || can("decide_exam_malpractice");
    if (!canReport && !canDecide) return <Unauthorized />;
    return <MalpracticeContent canReport={canReport} canDecide={canDecide} />;
}

function MalpracticeContent({ canReport, canDecide }: { canReport: boolean; canDecide: boolean }) {
    const [filter, setFilter] = useState("reported");
    const { data: cases = [], isLoading } = useMalpracticeCases(filter || undefined);
    const [reporting, setReporting] = useState(false);
    const [openId, setOpenId] = useState<string | null>(null);
    const open = cases.find((c) => c.id === openId);

    return (
        <div className="max-w-4xl mx-auto space-y-6">
            {/* Header */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <div>
                    <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2.5">
                        <div className="p-2 rounded-xl bg-amber-100 dark:bg-amber-950/70 text-amber-700 dark:text-amber-300">
                            <AlertTriangle className="h-5 w-5" />
                        </div>
                        Exam Malpractice Cases
                    </h1>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
                        Log examination hall incident reports, record confiscated evidence notes, and conduct institutional disciplinary adjudication.
                        {!canDecide && " You have access only to cases filed by your account."}
                    </p>
                </div>

                {canReport && (
                    <Button onClick={() => setReporting(true)} className="gap-2 h-9 px-4 cursor-pointer shadow-2xs shrink-0 font-semibold">
                        <Plus className="h-4 w-4" />
                        <span>Report Malpractice Case</span>
                    </Button>
                )}
            </div>

            {/* Filter Card */}
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-2xs flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                    <label className="text-xs font-semibold text-slate-600 dark:text-slate-400 shrink-0">
                        Status Filter:
                    </label>
                    <select
                        aria-label="Filter malpractice cases by status"
                        className={selectClass}
                        value={filter}
                        onChange={(e) => setFilter(e.target.value)}
                    >
                        <option value="">All recorded cases</option>
                        <option value="reported">Waiting for head decision</option>
                        <option value="decided">Adjudicated & decided</option>
                    </select>
                </div>

                <div className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                    {cases.length} case{cases.length === 1 ? "" : "s"} listed
                </div>
            </div>

            {/* Cases List */}
            {isLoading ? (
                <LoadingState className="py-16" />
            ) : cases.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-12 text-center">
                    <div className="w-12 h-12 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-600 flex items-center justify-center mx-auto mb-3">
                        <CheckCircle2 className="h-6 w-6" />
                    </div>
                    <h3 className="font-semibold text-slate-900 dark:text-white text-base">
                        {filter === "reported" ? "No pending malpractice decisions" : "No malpractice cases on record"}
                    </h3>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-sm mx-auto">
                        {filter === "reported"
                            ? "All reported exam hall incidents have been adjudicated. Select 'All recorded cases' to review historical records."
                            : "Examination sessions are running in compliance. New hall incident reports filed by invigilators will appear here."}
                    </p>
                    {canReport && (
                        <Button variant="outline" size="sm" onClick={() => setReporting(true)} className="mt-4 gap-1.5 cursor-pointer">
                            <Plus className="h-3.5 w-3.5" />
                            <span>File an Incident Report</span>
                        </Button>
                    )}
                </div>
            ) : (
                <div className="space-y-3">
                    {cases.map((c) => {
                        const isUndecided = c.status === "reported";
                        return (
                            <button
                                key={c.id}
                                type="button"
                                onClick={() => setOpenId(c.id)}
                                className="w-full rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-left hover:border-slate-300 dark:hover:border-slate-700 shadow-2xs hover:shadow-xs transition cursor-pointer"
                            >
                                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                                    <div className="space-y-1">
                                        <div className="flex items-center gap-2">
                                            <span className="font-bold text-slate-900 dark:text-white text-sm sm:text-base">
                                                {c.student}
                                            </span>
                                            <span className="text-xs font-mono font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                                                {c.enrollment_id}
                                            </span>
                                        </div>

                                        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                                            <span className="font-medium text-slate-700 dark:text-slate-300">{c.examination_name}</span>
                                            <span>•</span>
                                            <span className="inline-flex items-center gap-1 font-medium">
                                                <BookOpen className="h-3 w-3 text-slate-400" />
                                                {c.subject}
                                            </span>
                                            <span>•</span>
                                            <span>Class {c.class}</span>
                                        </div>
                                    </div>

                                    <div className="flex items-center gap-3 self-start sm:self-center shrink-0">
                                        <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border ${
                                            isUndecided
                                                ? "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/80 shadow-2xs"
                                                : c.decision === "dismissed"
                                                ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/80"
                                                : c.decision === "warning"
                                                ? "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700"
                                                : "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/80"
                                        }`}>
                                            {isUndecided ? (
                                                <>
                                                    <Clock className="h-3 w-3" />
                                                    <span>Waiting for Decision</span>
                                                </>
                                            ) : (
                                                <>
                                                    <Gavel className="h-3 w-3" />
                                                    <span>{c.decision_label}</span>
                                                </>
                                            )}
                                        </span>

                                        <ChevronRight className="h-4 w-4 text-slate-400" />
                                    </div>
                                </div>
                            </button>
                        );
                    })}
                </div>
            )}

            {reporting && <ReportDialog onClose={() => setReporting(false)} />}
            {open && <CaseDialog key={open.id} item={open} canDecide={canDecide} onClose={() => setOpenId(null)} />}
        </div>
    );
}

function ReportDialog({ onClose }: { onClose: () => void }) {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    const [examinationId, setExaminationId] = useState("");
    const [scheduleId, setScheduleId] = useState("");
    const [studentId, setStudentId] = useState("");
    const [description, setDescription] = useState("");
    const [evidence, setEvidence] = useState("");
    const { data: schedules = [] } = useExamSchedules(examinationId || undefined);
    const schedule = schedules.find((s) => s.id === scheduleId);
    const report = useReportMalpractice();

    const { data: roster = [] } = useQuery({
        queryKey: ["examinations", "malpractice-roster", scheduleId],
        enabled: !!schedule,
        queryFn: async () =>
            (await axiosInstance.get(`/attendance/sections/${schedule?.section}/roster/`, { params: { date: schedule?.date } }))
                .data.students as { student: string; full_name: string; enrollment_id: string }[],
    });

    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent className="max-w-xl max-h-[90vh] overflow-y-auto">
                <DialogHeader>
                    <DialogTitle className="flex items-center gap-2 text-slate-900 dark:text-white">
                        <AlertTriangle className="h-5 w-5 text-amber-500" />
                        Report an Exam Hall Malpractice Incident
                    </DialogTitle>
                    <DialogDescription>
                        Filing a report registers the incident for head of school adjudication. Student marks are not altered until a disciplinary decision is recorded.
                    </DialogDescription>
                </DialogHeader>

                <div className="grid gap-3.5 py-2">
                    <div className="grid gap-1">
                        <Label className="text-xs font-semibold">Target Examination</Label>
                        <select
                            className={selectClass}
                            value={examinationId}
                            onChange={(e) => {
                                setExaminationId(e.target.value);
                                setScheduleId("");
                                setStudentId("");
                            }}
                        >
                            <option value="">Select examination...</option>
                            {examinations.filter((e) => !e.is_published).map((exam) => (
                                <option key={exam.id} value={exam.id}>
                                    {exam.name}
                                </option>
                            ))}
                        </select>
                    </div>

                    <div className="grid gap-1">
                        <Label className="text-xs font-semibold">Scheduled Examination Paper</Label>
                        <select
                            className={selectClass}
                            value={scheduleId}
                            onChange={(e) => {
                                setScheduleId(e.target.value);
                                setStudentId("");
                            }}
                            disabled={!examinationId}
                        >
                            <option value="">Select scheduled paper...</option>
                            {schedules.map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.section_name} - {s.subject_name} ({s.date})
                                </option>
                            ))}
                        </select>
                    </div>

                    <div className="grid gap-1">
                        <Label className="text-xs font-semibold">Involved Student</Label>
                        <select
                            className={selectClass}
                            value={studentId}
                            onChange={(e) => setStudentId(e.target.value)}
                            disabled={!schedule}
                        >
                            <option value="">Choose student...</option>
                            {roster.map((s) => (
                                <option key={s.student} value={s.student}>
                                    {s.full_name} ({s.enrollment_id})
                                </option>
                            ))}
                        </select>
                    </div>

                    <div className="grid gap-1">
                        <Label className="text-xs font-semibold">Incident Description (Required, min 10 characters)</Label>
                        <Textarea
                            rows={3}
                            value={description}
                            onChange={(e) => setDescription(e.target.value)}
                            placeholder="Detail what occurred in the examination hall (e.g. possession of unauthorized notes, communication with other students)..."
                            className="text-xs"
                        />
                    </div>

                    <div className="grid gap-1">
                        <Label className="text-xs font-semibold">Physical Evidence / Invigilator Notes (Optional)</Label>
                        <Textarea
                            rows={2}
                            value={evidence}
                            onChange={(e) => setEvidence(e.target.value)}
                            placeholder="Confiscated items, witness statements, marks/inscriptions on paper..."
                            className="text-xs"
                        />
                    </div>
                </div>

                <DialogFooter>
                    <Button variant="outline" size="sm" onClick={onClose} className="cursor-pointer">
                        Cancel
                    </Button>
                    <Button
                        size="sm"
                        disabled={report.isPending || !scheduleId || !studentId || description.trim().length < 10}
                        onClick={() =>
                            report.mutate(
                                { schedule: scheduleId, student: studentId, description, evidence_notes: evidence },
                                { onSuccess: onClose }
                            )
                        }
                        className="cursor-pointer font-semibold gap-1.5"
                    >
                        <AlertTriangle className="h-3.5 w-3.5" />
                        <span>Submit Incident Report</span>
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}

function CaseDialog({ item, canDecide, onClose }: { item: MalpracticeCase; canDecide: boolean; onClose: () => void }) {
    const update = useUpdateMalpractice();
    const decide = useDecideMalpractice();
    const [evidence, setEvidence] = useState(item.evidence_notes);
    const [decision, setDecision] = useState<MalpracticeDecision | "">("");
    const [notes, setNotes] = useState("");
    const [confirming, setConfirming] = useState(false);
    const undecided = item.status === "reported";
    const chosen = DECISIONS.find((d) => d.value === decision);

    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent className="max-w-xl max-h-[90vh] overflow-y-auto">
                <DialogHeader>
                    <div className="flex items-center gap-2">
                        <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                            undecided
                                ? "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300"
                                : "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300"
                        }`}>
                            {undecided ? <Clock className="h-3 w-3" /> : <Gavel className="h-3 w-3" />}
                            {undecided ? "Pending Adjudication" : item.decision_label}
                        </span>
                    </div>
                    <DialogTitle className="text-lg font-bold text-slate-900 dark:text-white mt-1">
                        {item.student} <span className="text-sm font-mono font-normal text-slate-400">({item.enrollment_id})</span>
                    </DialogTitle>
                    <DialogDescription className="text-xs">
                        {item.examination_name} • {item.subject} • Class {item.class}
                    </DialogDescription>
                </DialogHeader>

                <div className="space-y-4 text-sm py-2">
                    {/* What happened */}
                    <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 bg-slate-50/50 dark:bg-slate-900/50 space-y-1.5">
                        <h4 className="font-semibold text-xs text-slate-500 uppercase tracking-wider flex items-center gap-1.5">
                            <FileText className="h-3.5 w-3.5" />
                            Incident Report
                        </h4>
                        <p className="whitespace-pre-line text-xs text-slate-800 dark:text-slate-200 font-medium leading-relaxed">
                            {item.description}
                        </p>
                        <p className="text-[11px] text-slate-400 pt-1">
                            Logged by {item.reported_by || "Invigilator"} on {new Date(item.reported_at).toLocaleString()}
                        </p>
                    </div>

                    {/* Evidence */}
                    <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 space-y-2">
                        <h4 className="font-semibold text-xs text-slate-500 uppercase tracking-wider flex items-center gap-1.5">
                            <AlertCircle className="h-3.5 w-3.5" />
                            Evidence & Notes
                        </h4>
                        {undecided ? (
                            <>
                                <Textarea
                                    rows={3}
                                    value={evidence}
                                    onChange={(e) => setEvidence(e.target.value)}
                                    placeholder="Add or update recorded evidence notes..."
                                    className="text-xs"
                                />
                                <div className="flex justify-end">
                                    <Button
                                        size="sm"
                                        variant="outline"
                                        className="h-8 text-xs cursor-pointer"
                                        disabled={update.isPending || evidence === item.evidence_notes}
                                        onClick={() => update.mutate({ id: item.id, evidence_notes: evidence })}
                                    >
                                        Save Evidence Notes
                                    </Button>
                                </div>
                            </>
                        ) : (
                            <p className="whitespace-pre-line text-xs text-slate-700 dark:text-slate-300 font-medium">
                                {item.evidence_notes || "No additional evidence notes recorded."}
                            </p>
                        )}
                    </div>

                    {/* Decided Banner */}
                    {!undecided && (
                        <div className="rounded-xl border border-sky-200 dark:border-sky-800 bg-sky-50/50 dark:bg-sky-950/30 p-3.5 space-y-1.5">
                            <h4 className="font-bold text-xs uppercase tracking-wider text-sky-800 dark:text-sky-300 flex items-center gap-1.5">
                                <Gavel className="h-3.5 w-3.5" />
                                Official Decision: {item.decision_label}
                            </h4>
                            <p className="whitespace-pre-line text-xs text-slate-800 dark:text-slate-200 font-medium">
                                {item.decision_notes || "No explanatory notes provided."}
                            </p>
                            <p className="text-[11px] text-slate-400">
                                Recorded by {item.decided_by || "Head of School"}
                                {item.decided_at ? ` on ${new Date(item.decided_at).toLocaleString()}` : ""}
                            </p>
                        </div>
                    )}

                    {/* Decision Form for Authorized Heads */}
                    {undecided && canDecide && (
                        <div className="rounded-xl border border-amber-200 dark:border-amber-800/80 bg-amber-50/40 dark:bg-amber-950/20 p-4 space-y-3">
                            <h4 className="font-bold text-xs uppercase tracking-wider text-amber-900 dark:text-amber-200 flex items-center gap-1.5">
                                <Gavel className="h-3.5 w-3.5 text-amber-600" />
                                Record Adjudication Decision
                            </h4>

                            <select
                                aria-label="Disciplinary adjudication decision"
                                className={selectClass}
                                value={decision}
                                onChange={(e) => setDecision(e.target.value as MalpracticeDecision)}
                            >
                                <option value="">Choose disciplinary decision...</option>
                                {DECISIONS.map((d) => (
                                    <option key={d.value} value={d.value}>
                                        {d.label}
                                    </option>
                                ))}
                            </select>

                            {chosen && (
                                <p className="text-xs text-amber-800 dark:text-amber-300 font-medium bg-amber-100/60 dark:bg-amber-900/40 p-2 rounded">
                                    {chosen.help}
                                </p>
                            )}

                            <Textarea
                                rows={2}
                                value={notes}
                                onChange={(e) => setNotes(e.target.value)}
                                placeholder="State reasons and disciplinary basis for the recorded decision (Required, min 5 chars)..."
                                className="text-xs bg-white dark:bg-slate-900"
                            />

                            <div className="flex justify-end">
                                <Button
                                    size="sm"
                                    disabled={!decision || notes.trim().length < 5 || decide.isPending}
                                    onClick={() => setConfirming(true)}
                                    className="gap-1.5 cursor-pointer font-semibold"
                                >
                                    <Gavel className="h-3.5 w-3.5" />
                                    <span>Confirm & Record Decision</span>
                                </Button>
                            </div>
                        </div>
                    )}
                </div>

                <ConfirmationDialog
                    open={confirming}
                    onOpenChange={setConfirming}
                    title="Confirm Adjudication Decision"
                    description={
                        decision === "marks_cancelled" || decision === "all_papers_cancelled"
                            ? "This student's examination marks will be permanently cancelled and flagged as malpractice. This action cannot be revoked."
                            : "Once recorded, this disciplinary decision becomes permanent and cannot be altered."
                    }
                    confirmLabel="Record Decision"
                    isLoading={decide.isPending}
                    onConfirm={() =>
                        decision &&
                        decide.mutate(
                            { id: item.id, decision, notes: notes.trim() },
                            {
                                onSuccess: () => {
                                    setConfirming(false);
                                    onClose();
                                },
                            }
                        )
                    }
                />
            </DialogContent>
        </Dialog>
    );
}
