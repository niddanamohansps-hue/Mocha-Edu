"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Printer, FileSpreadsheet, Layers, BookOpen, CheckCircle2 } from "lucide-react";
import axiosInstance from "@/lib/axios";
import { Button } from "@/components/ui/button";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { useExamSchedules, useExaminations, useScheduleMarks } from "@/hooks/useExaminations";
import { useInstitutionProfile } from "@/hooks/useProfile";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";

const selectClass =
    "h-9 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs sm:text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 cursor-pointer";

const ATTENDANCE_LABEL: Record<string, string> = {
    absent: "Absent",
    medical: "Absent (medical)",
    malpractice: "Malpractice",
    exempt: "Exempt",
};

export default function MarkSheetsPage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("view_examinations")) return <Unauthorized />;
    return <MarkSheetsContent />;
}

function MarkSheetsContent() {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    const { data: institution } = useInstitutionProfile();
    const [examinationId, setExaminationId] = useState("");
    const [scheduleId, setScheduleId] = useState("");
    const [filled, setFilled] = useState(false);
    const { data: schedules = [] } = useExamSchedules(examinationId || undefined);
    const schedule = schedules.find((s) => s.id === scheduleId);
    const examination = examinations.find((e) => e.id === examinationId);

    // Auto-select first examination and schedule
    useEffect(() => {
        if (!examinationId && examinations.length > 0) {
            setExaminationId(examinations[0].id);
        }
    }, [examinationId, examinations]);

    useEffect(() => {
        if (!scheduleId && schedules.length > 0) {
            setScheduleId(schedules[0].id);
        }
    }, [scheduleId, schedules]);

    const { data: roster, isLoading } = useQuery({
        queryKey: ["examinations", "mark-sheet-roster", scheduleId],
        enabled: !!schedule,
        queryFn: async () =>
            (await axiosInstance.get(`/attendance/sections/${schedule?.section}/roster/`, { params: { date: schedule?.date } }))
                .data.students as { student: string; full_name: string; enrollment_id: string }[],
    });
    const saved = useScheduleMarks(filled && scheduleId ? scheduleId : undefined);
    const savedByStudent = Object.fromEntries((saved.data?.marks ?? []).map((m) => [m.student, m]));
    const parts = schedule?.components ?? [];

    return (
        <div className="max-w-4xl mx-auto space-y-6">
            <style jsx global>{`
                @media print {
                    @page { size: A4 portrait; margin: 12mm; }
                    body { background: white !important; color: black !important; }
                    nav, header, aside, .no-print { display: none !important; }
                }
            `}</style>

            {/* Header */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 no-print">
                <div>
                    <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2.5">
                        <div className="p-2 rounded-xl bg-sky-100 dark:bg-sky-950/70 text-sky-700 dark:text-sky-300">
                            <FileSpreadsheet className="h-5 w-5" />
                        </div>
                        Mark Sheets & Award Lists
                    </h1>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
                        Print blank evaluation rosters for hall invigilators or official award lists with verified marks and grade entries.
                    </p>
                </div>

                <Button
                    variant="default"
                    size="sm"
                    className="gap-2 h-9 px-4 cursor-pointer shadow-2xs shrink-0 no-print font-semibold"
                    disabled={!roster || roster.length === 0}
                    onClick={() => window.print()}
                >
                    <Printer className="h-4 w-4" />
                    <span>Print Sheet</span>
                </Button>
            </div>

            {/* Control Card */}
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-2xs flex flex-wrap items-center justify-between gap-3 no-print">
                <div className="flex flex-wrap items-center gap-3 flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                        <label className="text-xs font-semibold text-slate-600 dark:text-slate-400 shrink-0">
                            Exam:
                        </label>
                        <select
                            aria-label="Select examination"
                            className={selectClass}
                            value={examinationId}
                            onChange={(e) => {
                                setExaminationId(e.target.value);
                                setScheduleId("");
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

                    <div className="flex items-center gap-2">
                        <label className="text-xs font-semibold text-slate-600 dark:text-slate-400 shrink-0">
                            Paper:
                        </label>
                        <select
                            aria-label="Select paper"
                            className={selectClass}
                            value={scheduleId}
                            onChange={(e) => setScheduleId(e.target.value)}
                        >
                            <option value="">Choose a paper</option>
                            {schedules.map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.section_name} - {s.subject_name} ({s.date})
                                </option>
                            ))}
                        </select>
                    </div>

                    <div className="flex items-center gap-2">
                        <label className="text-xs font-semibold text-slate-600 dark:text-slate-400 shrink-0">
                            Format:
                        </label>
                        <select
                            aria-label="Sheet format"
                            className={selectClass}
                            value={filled ? "filled" : "blank"}
                            onChange={(e) => setFilled(e.target.value === "filled")}
                        >
                            <option value="blank">Blank mark sheet (Invigilator copy)</option>
                            <option value="filled">Award list (With recorded marks)</option>
                        </select>
                    </div>
                </div>

                {roster && (
                    <div className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                        {roster.length} Candidates
                    </div>
                )}
            </div>

            {/* Sheet Preview */}
            {!schedule || !examination ? (
                <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-12 text-center no-print">
                    <Layers className="h-8 w-8 text-slate-400 mx-auto mb-2" />
                    <h3 className="font-semibold text-slate-900 dark:text-white text-base">Select an examination and paper</h3>
                    <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">Choose the target exam schedule above to generate printable award sheets.</p>
                </div>
            ) : isLoading || !roster || (filled && saved.isLoading) ? (
                <LoadingState className="py-16 no-print" />
            ) : (
                <article className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 sm:p-8 text-slate-900 shadow-2xs">
                    <div className="border-b-2 border-slate-900 pb-3 text-center space-y-1">
                        {institution?.logo && (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img src={institution.logo} alt={institution.name} className="mx-auto mb-1 h-12 w-auto object-contain" />
                        )}
                        <h2 className="text-lg font-bold uppercase tracking-wider">{institution?.name || "Sunrise Valley Public School"}</h2>
                        <p className="text-sm font-semibold text-slate-700">
                            {filled ? "Official Award List" : "Invigilator Mark Sheet"} - {examination.name}
                        </p>
                    </div>

                    <div className="grid grid-cols-2 gap-x-6 gap-y-1 text-xs border-b border-slate-200 pb-3">
                        <p><span className="text-slate-500 font-medium">Class / Section: </span><strong>{schedule.section_name}</strong></p>
                        <p><span className="text-slate-500 font-medium">Subject: </span><strong>{schedule.subject_name}</strong></p>
                        <p><span className="text-slate-500 font-medium">Exam Date: </span><strong>{schedule.date}</strong></p>
                        <p><span className="text-slate-500 font-medium">Maximum Marks: </span><strong>{Number(schedule.max_marks)} (Pass: {Number(schedule.pass_marks)})</strong></p>
                    </div>

                    <table className="w-full border-collapse text-xs">
                        <thead>
                            <tr className="border-b-2 border-slate-900 text-left uppercase text-[11px] font-bold">
                                <th className="py-2 pr-3 w-10">#</th>
                                <th className="py-2 pr-4">Enrollment No.</th>
                                <th className="py-2 pr-4">Candidate Name</th>
                                {parts.map((p) => (
                                    <th key={p.name} className="py-2 pr-4 text-center">{p.name} ({p.max_marks})</th>
                                ))}
                                <th className="py-2 pr-4 text-center">Marks ({Number(schedule.max_marks)})</th>
                                <th className="py-2 text-right">Attendance / Status</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200">
                            {roster.map((student, i) => {
                                const mark = savedByStudent[student.student];
                                return (
                                    <tr key={student.student} className="hover:bg-slate-50/50">
                                        <td className="py-2 pr-3 font-mono text-slate-500">{i + 1}</td>
                                        <td className="py-2 pr-4 font-mono font-medium">{student.enrollment_id}</td>
                                        <td className="py-2 pr-4 font-semibold">{student.full_name}</td>
                                        {parts.map((p) => {
                                            const cm = mark?.component_marks?.find(
                                                (c) => c.component === p.id || c.component_name === p.name
                                            );
                                            return (
                                                <td key={p.name} className="py-2 pr-4 text-center font-mono">
                                                    {filled ? cm?.marks_obtained ?? "—" : "[     ]"}
                                                </td>
                                            );
                                        })}
                                        <td className="py-2 pr-4 text-center font-mono font-bold">
                                            {filled ? mark?.marks_obtained ?? (mark?.attendance ? "—" : "—") : "[     ]"}
                                        </td>
                                        <td className="py-2 text-right">
                                            {filled
                                                ? mark?.attendance
                                                    ? ATTENDANCE_LABEL[mark.attendance] || mark.attendance
                                                    : "Present"
                                                : "[  ]"}
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </table>

                    <div className="pt-8 flex justify-between text-xs text-slate-600">
                        <span>Invigilator Signature: _______________________</span>
                        <span>Examiner Signature: _______________________</span>
                    </div>
                </article>
            )}
        </div>
    );
}
