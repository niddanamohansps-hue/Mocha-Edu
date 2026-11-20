"use client";

import { useState, useMemo } from "react";
import {
    LoaderCircle,
    Plus,
    Lock,
    Unlock,
    Send,
    GraduationCap,
    CheckCircle2,
    Calendar,
    CalendarRange,
    SlidersHorizontal,
    Check,
    Megaphone,
    DoorClosed,
    Clock,
} from "lucide-react";
import { useSections, useSubjects } from "@/hooks/useAcademics";
import { useRooms, usePeriods } from "@/hooks/useTimetable";
import {
    useCreateExamination,
    useCreateExamSchedule,
    useCreateExamType,
    useExaminations,
    useExamSchedules,
    useExamTypes,
    useLockExamSchedule,
    usePublishDateSheet,
    usePublishExamination,
    useExaminationSettings,
    useRequestPublication,
    useUpdateExaminationSettings,
} from "@/hooks/useExaminations";
import { usePermissions } from "@/providers/PermissionProvider";
import { useMe } from "@/hooks/useAuth";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from "@/components/ui/dialog";
import Unauthorized from "@/components/Unauthorized";
import { ScheduleComponentsDialog } from "@/components/dashboard/examinations/ScheduleComponentsDialog";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { ResponsibilitiesManager } from "@/components/dashboard/examinations/ResponsibilitiesManager";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/common/PageLayout";
import { IncompleteMarksDialog } from "@/components/dashboard/examinations/IncompleteMarksDialog";
import { readPublishError, type MissingMark } from "@/lib/publishResults";
import { TableShell } from "@/components/common/table/TableShell";
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from "@/components/ui/table";

export default function ExaminationsPage() {
    const { can, isOwner } = usePermissions();
    const { selectedYear } = useAcademicYear();
    const academicYear = selectedYear?.name || "";
    const canManage = isOwner || can("manage_examinations");
    const canView = isOwner || can("view_examinations");
    const canPublish = isOwner || can("publish_results");

    const [activeTab, setActiveTab] = useState<"schedules" | "settings">("schedules");
    // Set while the owner is writing the reason for turning marks approval off (null = not turning it off).
    const [disableReason, setDisableReason] = useState<string | null>(null);

    const { data: examTypes } = useExamTypes();
    const {
        data: examinations,
        isLoading: loadingExams,
        isError: examsError,
        refetch: refetchExams,
    } = useExaminations(academicYear);

    // The examination the user picked; until they pick one, the first examination is shown.
    const [pickedExamId, setSelectedExamId] = useState("");
    const selectedExamId = pickedExamId || examinations?.[0]?.id || "";
    const { data: schedules, isLoading: loadingSchedules } = useExamSchedules(
        selectedExamId || undefined
    );

    const { data: sections } = useSections();
    const { data: subjects } = useSubjects();
    const { data: rooms } = useRooms();
    const { data: periods } = usePeriods(academicYear);

    const { mutate: createExamType, isPending: isCreatingType } = useCreateExamType();
    const { mutate: createExamination, isPending: isCreatingExam } = useCreateExamination();
    const { mutate: createSchedule, isPending: isCreatingSchedule } = useCreateExamSchedule();
    const { mutate: lockSchedule } = useLockExamSchedule();
    const { mutate: publish, isPending: isPublishing } = usePublishExamination();
    // Set when the server refused to publish because marks are missing; opens the explanation dialog.
    const [incomplete, setIncomplete] = useState<{ examId: string; examName: string; missing: number; gaps: MissingMark[] } | null>(null);
    const publishResults = (exam: { id: string; name: string }, incompleteReason?: string) => {
        if (isPublishing) return;
        publish(incompleteReason ? { id: exam.id, incompleteReason } : exam.id, {
            onSuccess: () => setIncomplete(null),
            onError: (error) => {
                const failure = readPublishError(error);
                if (failure.kind === "incomplete") {
                    setIncomplete({ examId: exam.id, examName: exam.name, missing: failure.missing, gaps: failure.gaps });
                } else if (incompleteReason) {
                    // The override itself failed (permission, two-person rule, already published...): close, the toast says why.
                    setIncomplete(null);
                }
            },
        });
    };
    const publishDateSheet = usePublishDateSheet();
    const [confirmDateSheet, setConfirmDateSheet] = useState(false);

    const examSettings = useExaminationSettings();
    const updateSettings = useUpdateExaminationSettings();
    const requestPublication = useRequestPublication();
    const twoPerson = !!examSettings.data?.require_separate_publisher;
    const { data: me } = useMe();

    // Dialog states
    const [examDialogOpen, setExamDialogOpen] = useState(false);
    const [typeDialogOpen, setTypeDialogOpen] = useState(false);
    const [scheduleDialogOpen, setScheduleDialogOpen] = useState(false);
    const [partsFor, setPartsFor] = useState<string | null>(null);

    const [examForm, setExamForm] = useState({
        name: "",
        exam_type: "",
        start_date: "",
        end_date: "",
    });
    const [newTypeName, setNewTypeName] = useState("");

    const [scheduleForm, setScheduleForm] = useState({
        subject: "",
        section: "",
        date: "",
        start_time: "",
        end_time: "",
        period: "",
        room: "",
        max_marks: "100",
        pass_marks: "40",
    });

    const selectedExam = examinations?.find((e) => e.id === selectedExamId);

    const selectedSectionObj = sections?.find((s) => s.id === scheduleForm.section);
    const availableSubjects = useMemo(() => {
        if (!subjects || !selectedSectionObj) return [];
        return subjects.filter((s) => s.level === selectedSectionObj.level);
    }, [subjects, selectedSectionObj]);

    const handleAddExamType = () => {
        if (!newTypeName.trim()) return;
        createExamType(
            { name: newTypeName.trim(), order: (examTypes?.length ?? 0) + 1 },
            {
                onSuccess: () => {
                    setNewTypeName("");
                    setTypeDialogOpen(false);
                },
            }
        );
    };

    const handleCreateExam = () => {
        createExamination(
            { ...examForm, academic_year: academicYear },
            {
                onSuccess: (newExam) => {
                    setExamDialogOpen(false);
                    setExamForm({ name: "", exam_type: "", start_date: "", end_date: "" });
                    if (newExam?.id) {
                        setSelectedExamId(newExam.id);
                    }
                },
            }
        );
    };

    const handleCreateSchedule = () => {
        if (!selectedExamId) return;
        createSchedule(
            {
                examination: selectedExamId,
                academic_year: academicYear,
                subject: scheduleForm.subject,
                section: scheduleForm.section,
                date: scheduleForm.date,
                start_time: scheduleForm.start_time,
                end_time: scheduleForm.end_time,
                period: scheduleForm.period || null,
                room: scheduleForm.room || null,
                max_marks: scheduleForm.max_marks,
                pass_marks: scheduleForm.pass_marks,
            },
            {
                onSuccess: () => {
                    setScheduleDialogOpen(false);
                    setScheduleForm({
                        subject: "",
                        section: "",
                        date: "",
                        start_time: "",
                        end_time: "",
                        period: "",
                        room: "",
                        max_marks: "100",
                        pass_marks: "40",
                    });
                },
            }
        );
    };

    if (!canView) {
        return <Unauthorized />;
    }

    return (
        <div className="space-y-6 max-w-7xl mx-auto pb-12 animate-in fade-in duration-500">
            {/* 1. Header with Primary Global Actions */}
            <PageHeader
                icon={<GraduationCap className="h-6 w-6 text-sky-600 dark:text-sky-400" />}
                title="Examinations & Date Sheets"
                description="Create examinations, schedule subjects, announce date sheets, and govern result policies."
                actions={
                    canManage ? (
                        <div className="flex flex-wrap items-center gap-2">
                            <Button
                                variant="outline"
                                onClick={() => setTypeDialogOpen(true)}
                                className="gap-2 text-xs font-semibold cursor-pointer"
                            >
                                <Plus className="h-3.5 w-3.5 text-slate-500" />
                                <span>New Exam Type</span>
                            </Button>
                            <Button
                                onClick={() => setExamDialogOpen(true)}
                                className="gap-2 text-xs font-semibold bg-sky-600 hover:bg-sky-500 text-white cursor-pointer shadow-2xs"
                            >
                                <Plus className="h-3.5 w-3.5" />
                                <span>New Examination</span>
                            </Button>
                        </div>
                    ) : null
                }
            />

            {/* 2. Primary Tabs: Workspaces vs Institutional Settings */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 pb-2">
                <div className="flex flex-wrap items-center gap-2" role="tablist">
                    <button
                        type="button"
                        role="tab"
                        aria-selected={activeTab === "schedules"}
                        onClick={() => setActiveTab("schedules")}
                        className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs sm:text-sm font-semibold transition cursor-pointer ${
                            activeTab === "schedules"
                                ? "bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800/80 shadow-2xs"
                                : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                        }`}
                    >
                        <CalendarRange className="h-4 w-4" />
                        <span>Schedules & Date Sheets</span>
                        {examinations && examinations.length > 0 && (
                            <span className="ml-1 px-1.5 py-px rounded-full text-[11px] font-bold bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300">
                                {examinations.length}
                            </span>
                        )}
                    </button>

                    {canManage && (
                        <button
                            type="button"
                            role="tab"
                            aria-selected={activeTab === "settings"}
                            onClick={() => setActiveTab("settings")}
                            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs sm:text-sm font-semibold transition cursor-pointer ${
                                activeTab === "settings"
                                    ? "bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800/80 shadow-2xs"
                                    : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                            }`}
                        >
                            <SlidersHorizontal className="h-4 w-4" />
                            <span>Governance & Policies</span>
                        </button>
                    )}
                </div>

                {/* Academic Year Badge */}
                <div className="flex items-center gap-2 px-3 py-1 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900 text-xs font-medium text-slate-600 dark:text-slate-300">
                    <Calendar className="h-3.5 w-3.5 text-slate-400" />
                    <span>Academic Year:</span>
                    <span className="font-bold text-slate-900 dark:text-white">{academicYear || "None"}</span>
                    {selectedYear?.is_current && (
                        <span className="text-[10px] bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300 px-1.5 py-px rounded-full font-bold">
                            Current
                        </span>
                    )}
                </div>
            </div>

            {/* TAB 1: SCHEDULES & DATE SHEETS */}
            {activeTab === "schedules" && (
                <div className="space-y-6">
                    {/* Step A: Examination Selector Grid */}
                    <div className="space-y-2">
                        <div className="flex items-center justify-between">
                            <span className="text-xs font-bold text-slate-600 dark:text-slate-400 uppercase tracking-wider">
                                Select Examination Event
                            </span>
                            <span className="text-xs text-slate-500">
                                Click any examination to view & manage its timetable
                            </span>
                        </div>

                        {loadingExams ? (
                            <LoadingState className="py-8" />
                        ) : examsError ? (
                            <ErrorState onRetry={refetchExams} />
                        ) : (
                            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
                                {examinations?.map((exam) => {
                                    const isSelected = selectedExamId === exam.id;
                                    return (
                                        <button
                                            key={exam.id}
                                            type="button"
                                            aria-pressed={isSelected}
                                            onClick={() => setSelectedExamId(exam.id)}
                                            className={`group text-left p-4 rounded-xl border transition-all cursor-pointer relative flex flex-col justify-between gap-3 shadow-2xs ${
                                                isSelected
                                                    ? "border-sky-500 bg-sky-50/50 dark:bg-sky-950/30 text-sky-950 dark:text-sky-100 ring-2 ring-sky-500/30"
                                                    : "border-slate-200/90 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-slate-300 dark:hover:border-slate-700"
                                            }`}
                                        >
                                            <div className="space-y-1">
                                                <div className="flex items-center justify-between gap-2">
                                                    <p className="font-bold text-slate-900 dark:text-white text-sm sm:text-base leading-snug">
                                                        {exam.name}
                                                    </p>
                                                    {exam.is_published ? (
                                                        <Badge
                                                            variant="outline"
                                                            className="bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 border-emerald-300 text-[10px] font-semibold shrink-0"
                                                        >
                                                            Published
                                                        </Badge>
                                                    ) : (
                                                        <Badge
                                                            variant="outline"
                                                            className="bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 text-[10px] shrink-0"
                                                        >
                                                            Draft
                                                        </Badge>
                                                    )}
                                                </div>
                                                <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                                                    {exam.exam_type_name}
                                                </p>
                                            </div>

                                            <div className="pt-2.5 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-xs">
                                                <span className="text-slate-500 dark:text-slate-400 flex items-center gap-1.5 font-mono text-[11px]">
                                                    <Clock className="h-3 w-3 text-slate-400" />
                                                    {exam.start_date} to {exam.end_date}
                                                </span>
                                                {isSelected ? (
                                                    <span className="inline-flex items-center gap-1 text-[11px] font-bold text-sky-600 dark:text-sky-400 bg-sky-100 dark:bg-sky-900/60 px-2 py-0.5 rounded-full">
                                                        <Check className="h-3 w-3" />
                                                        Selected
                                                    </span>
                                                ) : (
                                                    <span className="text-[11px] font-semibold text-slate-400 group-hover:text-sky-600 dark:group-hover:text-sky-400 transition">
                                                        View Schedule &rarr;
                                                    </span>
                                                )}
                                            </div>
                                        </button>
                                    );
                                })}

                                {examinations?.length === 0 && (
                                    <div className="col-span-full">
                                        <EmptyState
                                            title={`No examinations created for ${academicYear} yet.`}
                                            description="Click '+ New Examination' above to create your first examination event."
                                            className="py-10"
                                        />
                                    </div>
                                )}
                            </div>
                        )}
                    </div>

                    {/* Step B: Date Sheet Schedule Table for Selected Exam */}
                    {selectedExam ? (
                        <div className="space-y-3.5 pt-2">
                            {/* Schedule Header Strip */}
                            <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 p-4 rounded-xl border border-slate-200/90 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/80 shadow-2xs">
                                <div>
                                    <div className="flex items-center gap-2">
                                        <h2 className="text-base font-bold text-slate-900 dark:text-white">
                                            {selectedExam.name}
                                        </h2>
                                        <Badge variant="outline" className="text-[11px]">
                                            {selectedExam.exam_type_name}
                                        </Badge>
                                        {selectedExam.is_published ? (
                                            <Badge className="bg-emerald-600 text-white text-[10px]">Results Published</Badge>
                                        ) : (
                                            <Badge variant="outline" className="text-amber-600 border-amber-300 text-[10px]">In Progress</Badge>
                                        )}
                                    </div>
                                    <div className="flex flex-wrap items-center gap-3 mt-1 text-xs text-slate-500 dark:text-slate-400">
                                        <span>
                                            Date span: <strong className="text-slate-700 dark:text-slate-200 font-mono">{selectedExam.start_date}</strong> to <strong className="text-slate-700 dark:text-slate-200 font-mono">{selectedExam.end_date}</strong>
                                        </span>
                                        {selectedExam.date_sheet_published_at ? (
                                            <>
                                                <span>•</span>
                                                <span className="text-emerald-600 dark:text-emerald-400 flex items-center gap-1 font-semibold">
                                                    <Megaphone className="h-3 w-3" />
                                                    Date sheet announced on {new Date(selectedExam.date_sheet_published_at).toLocaleDateString()}
                                                    {selectedExam.date_sheet_version > 1 ? ` (v${selectedExam.date_sheet_version})` : ""}
                                                </span>
                                            </>
                                        ) : (
                                            <>
                                                <span>•</span>
                                                <span className="text-amber-600 dark:text-amber-400">
                                                    Date sheet not yet announced to parents
                                                </span>
                                            </>
                                        )}
                                    </div>
                                </div>

                                {/* Schedule Action Controls */}
                                <div className="flex flex-wrap items-center gap-2 shrink-0">
                                    {canManage && !selectedExam.is_published && (
                                        <Button
                                            size="sm"
                                            onClick={() => setScheduleDialogOpen(true)}
                                            className="gap-1.5 text-xs font-semibold bg-sky-600 hover:bg-sky-500 text-white cursor-pointer"
                                        >
                                            <Plus className="h-3.5 w-3.5" />
                                            <span>Add Schedule</span>
                                        </Button>
                                    )}

                                    {canManage && !selectedExam.is_published && (schedules?.length ?? 0) > 0 && (
                                        <Button
                                            variant="outline"
                                            size="sm"
                                            onClick={() => setConfirmDateSheet(true)}
                                            disabled={publishDateSheet.isPending}
                                            className="gap-1.5 text-xs font-semibold cursor-pointer"
                                        >
                                            <Megaphone className="h-3.5 w-3.5 text-slate-500" />
                                            <span>
                                                {selectedExam.date_sheet_version > 0
                                                    ? "Announce Date Sheet Again"
                                                    : "Announce Date Sheet"}
                                            </span>
                                        </Button>
                                    )}

                                    {twoPerson && canManage && !selectedExam.is_published && !selectedExam.publication_requested_by_user_id && (
                                        <Button
                                            variant="outline"
                                            size="sm"
                                            onClick={() => requestPublication.mutate(selectedExam.id)}
                                            disabled={requestPublication.isPending}
                                            className="gap-1.5 text-xs font-semibold cursor-pointer"
                                        >
                                            <Send className="h-3.5 w-3.5 text-slate-500" />
                                            <span>Request Publication</span>
                                        </Button>
                                    )}

                                    {canPublish && !selectedExam.is_published && (!twoPerson || (selectedExam.publication_requested_by_user_id && selectedExam.publication_requested_by_user_id !== me?.id)) && (
                                        <Button
                                            size="sm"
                                            onClick={() => publishResults(selectedExam)}
                                            disabled={isPublishing}
                                            className="gap-1.5 text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white cursor-pointer"
                                        >
                                            {isPublishing ? (
                                                <LoaderCircle className="h-3.5 w-3.5 animate-spin" />
                                            ) : (
                                                <CheckCircle2 className="h-3.5 w-3.5" />
                                            )}
                                            <span>Publish Results</span>
                                        </Button>
                                    )}

                                    {twoPerson && !selectedExam.is_published && selectedExam.publication_requested_by_user_id === me?.id && (
                                        <span className="text-xs text-amber-600 dark:text-amber-400 font-medium bg-amber-50 dark:bg-amber-950/60 px-2.5 py-1 rounded-md border border-amber-300">
                                            Publication requested. Awaiting approval from another administrator.
                                        </span>
                                    )}
                                </div>
                            </div>

                            {/* Schedule Table */}
                            {loadingSchedules ? (
                                <LoadingState className="py-10" />
                            ) : (
                                <TableShell>
                                    <Table>
                                        <TableHeader>
                                            <TableRow>
                                                <TableHead>Subject</TableHead>
                                                <TableHead className="whitespace-nowrap">Class / Section</TableHead>
                                                <TableHead>Date</TableHead>
                                                <TableHead className="whitespace-nowrap">Time Window</TableHead>
                                                <TableHead className="whitespace-nowrap">Assigned Room</TableHead>
                                                <TableHead className="whitespace-nowrap">Max / Pass</TableHead>
                                                <TableHead>Assessment Parts</TableHead>
                                                <TableHead className="w-20 text-center">Lock</TableHead>
                                            </TableRow>
                                        </TableHeader>
                                        <TableBody>
                                            {schedules?.map((s) => {
                                                const matchedSec = sections?.find((sec) => sec.id === s.section);
                                                const fullSectionName = s.level_name
                                                    ? `${s.level_name} - ${s.section_name}`
                                                    : matchedSec
                                                    ? `${matchedSec.level_name} - ${matchedSec.name}`
                                                    : s.section_name;

                                                return (
                                                    <TableRow key={s.id}>
                                                        <TableCell className="font-semibold text-slate-900 dark:text-white">
                                                            {s.subject_name}
                                                        </TableCell>
                                                        <TableCell className="whitespace-nowrap">
                                                            <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-medium text-xs">
                                                                {fullSectionName}
                                                            </span>
                                                        </TableCell>
                                                    <TableCell className="font-medium text-slate-700 dark:text-slate-300 text-xs">
                                                        {s.date}
                                                    </TableCell>
                                                    <TableCell className="text-slate-500 font-mono text-xs">
                                                        {s.start_time} – {s.end_time}
                                                    </TableCell>
                                                    <TableCell className="text-slate-600 dark:text-slate-400 text-xs">
                                                        {s.room_name ? (
                                                            <span className="inline-flex items-center gap-1">
                                                                <DoorClosed className="h-3 w-3 text-slate-400" />
                                                                {s.room_name}
                                                            </span>
                                                        ) : (
                                                            <span className="text-slate-400">—</span>
                                                        )}
                                                    </TableCell>
                                                    <TableCell className="font-mono text-xs font-semibold text-slate-700 dark:text-slate-300">
                                                        {s.max_marks} / {s.pass_marks}
                                                    </TableCell>
                                                    <TableCell>
                                                        <Button
                                                            size="sm"
                                                            variant="outline"
                                                            onClick={() => setPartsFor(s.id)}
                                                            className="text-xs h-7 px-2.5 cursor-pointer font-medium"
                                                        >
                                                            {s.components && s.components.length > 0 ? (
                                                                <span className="text-sky-700 dark:text-sky-300 font-bold">
                                                                    {s.components.map((c) => c.code).join(" + ")}
                                                                </span>
                                                            ) : canManage ? (
                                                                <span className="text-slate-500">+ Splits</span>
                                                            ) : (
                                                                "Standard"
                                                            )}
                                                        </Button>
                                                    </TableCell>
                                                    <TableCell className="text-center">
                                                        {canManage && (
                                                            <button
                                                                type="button"
                                                                title={s.is_locked ? "Click to Unlock Paper" : "Click to Lock Paper"}
                                                                aria-label={`${s.is_locked ? "Unlock" : "Lock"} marks for ${s.subject_name}, ${fullSectionName}`}
                                                                onClick={() =>
                                                                    lockSchedule({ id: s.id, isLocked: !s.is_locked })
                                                                }
                                                                className={`p-1.5 rounded-md transition cursor-pointer inline-flex items-center justify-center ${
                                                                    s.is_locked
                                                                        ? "bg-amber-100 text-amber-800 dark:bg-amber-950/80 dark:text-amber-300"
                                                                        : "bg-slate-100 text-slate-500 hover:text-slate-800 dark:bg-slate-800 dark:text-slate-400"
                                                                }`}
                                                            >
                                                                {s.is_locked ? (
                                                                    <Lock className="h-3.5 w-3.5" />
                                                                ) : (
                                                                    <Unlock className="h-3.5 w-3.5" />
                                                                )}
                                                            </button>
                                                        )}
                                                    </TableCell>
                                                </TableRow>
                                            );
                                        })}

                                            {(!schedules || schedules.length === 0) && (
                                                <TableRow>
                                                    <TableCell colSpan={8} className="text-center py-10">
                                                        <div className="space-y-2">
                                                            <CalendarRange className="h-8 w-8 mx-auto text-slate-300 dark:text-slate-600" />
                                                            <p className="font-semibold text-slate-800 dark:text-slate-200 text-sm">
                                                                No subjects scheduled yet for {selectedExam.name}
                                                            </p>
                                                            <p className="text-xs text-slate-500 max-w-sm mx-auto">
                                                                Build the examination date sheet by scheduling subjects, start/end times, and allocating exam halls.
                                                            </p>
                                                            {canManage && !selectedExam.is_published && (
                                                                <Button
                                                                    size="sm"
                                                                    onClick={() => setScheduleDialogOpen(true)}
                                                                    className="gap-1.5 text-xs font-semibold bg-sky-600 hover:bg-sky-500 text-white mt-2 cursor-pointer"
                                                                >
                                                                    <Plus className="h-3.5 w-3.5" />
                                                                    <span>Add First Paper</span>
                                                                </Button>
                                                            )}
                                                        </div>
                                                    </TableCell>
                                                </TableRow>
                                            )}
                                        </TableBody>
                                    </Table>
                                </TableShell>
                            )}
                        </div>
                    ) : null}
                </div>
            )}

            {/* TAB 2: GOVERNANCE & POLICIES */}
            {activeTab === "settings" && canManage && (
                <div className="space-y-6 max-w-3xl animate-in fade-in duration-300">
                    <div className="p-5 rounded-xl border border-slate-200/90 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xs space-y-6">
                        <div>
                            <h2 className="text-base font-bold text-slate-900 dark:text-white">
                                Institutional Examination Governance
                            </h2>
                            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                                Configure publication approval controls, report card formats, and student re-evaluation fee policies.
                            </p>
                        </div>

                        {examSettings.data ? (
                            <div className="space-y-5 divide-y divide-slate-100 dark:divide-slate-800">
                                {/* Rule 1: Two-Person Publishing */}
                                <div className="pt-2">
                                    <label className="flex items-start gap-3 cursor-pointer select-none">
                                        <input
                                            type="checkbox"
                                            className="mt-1 rounded border-slate-300 text-sky-600 focus:ring-sky-500 h-4 w-4"
                                            checked={twoPerson}
                                            disabled={updateSettings.isPending}
                                            onChange={(e) => updateSettings.mutate(e.target.checked)}
                                        />
                                        <div className="space-y-0.5">
                                            <span className="font-semibold text-slate-900 dark:text-white text-sm">
                                                Enforce Two-Person Result Publishing
                                            </span>
                                            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                                                When enabled, one staff member requests publication of results and a different person who is allowed to publish results (the publish_results permission) must complete the publication. The person who asked cannot publish it themselves.
                                            </p>
                                        </div>
                                    </label>
                                </div>

                                {/* Rule 1b: Marks approval (teacher -> HOD -> controller) */}
                                <div className="pt-4 space-y-4">
                                    <label className="flex items-start gap-3 cursor-pointer select-none">
                                        <input
                                            type="checkbox"
                                            className="mt-1 rounded border-slate-300 text-sky-600 focus:ring-sky-500 h-4 w-4"
                                            checked={!!examSettings.data.require_marks_approval}
                                            // Only the owner may switch it off, with a reason (the server enforces both).
                                            disabled={updateSettings.isPending || (!!examSettings.data.require_marks_approval && !isOwner)}
                                            onChange={(e) =>
                                                e.target.checked
                                                    ? updateSettings.mutate({ require_marks_approval: true })
                                                    : setDisableReason("")
                                            }
                                        />
                                        <div className="space-y-0.5">
                                            <span className="font-semibold text-slate-900 dark:text-white text-sm">
                                                Require Marks Approval Before Publishing
                                            </span>
                                            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                                                Teachers submit each paper&apos;s marks, a HOD reviews them, and an examination controller gives final
                                                approval. Results can be published only when every paper has final approval. Needs two different
                                                approvers: schools that cannot provide them should leave this off. Turning it on keeps every
                                                existing mark as it is; papers start as drafts.
                                            </p>
                                        </div>
                                    </label>
                                    {examSettings.data.require_marks_approval && !isOwner && (
                                        <p className="text-xs text-slate-500">Only the school owner can turn marks approval off.</p>
                                    )}
                                    {disableReason !== null && (
                                        <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 dark:border-amber-900 dark:bg-amber-950/40">
                                            <label htmlFor="disable-approval-reason" className="text-xs font-semibold text-amber-900 dark:text-amber-200 block">
                                                Why is marks approval being turned off? <span className="text-rose-600">*</span>
                                            </label>
                                            <textarea
                                                id="disable-approval-reason"
                                                rows={2}
                                                maxLength={500}
                                                aria-required="true"
                                                value={disableReason}
                                                onChange={(e) => setDisableReason(e.target.value)}
                                                className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs dark:border-slate-800 dark:bg-slate-950"
                                            />
                                            <p className="text-xs text-amber-900/80 dark:text-amber-200/80">
                                                Results can then be published without approval. Your reason is recorded in the audit log.
                                            </p>
                                            <div className="flex gap-2">
                                                <Button
                                                    size="sm"
                                                    variant="destructive"
                                                    disabled={!disableReason.trim() || updateSettings.isPending}
                                                    onClick={() =>
                                                        updateSettings.mutate(
                                                            { require_marks_approval: false, reason: disableReason.trim() },
                                                            { onSuccess: () => setDisableReason(null) },
                                                        )
                                                    }
                                                >
                                                    Turn off approval
                                                </Button>
                                                <Button size="sm" variant="outline" onClick={() => setDisableReason(null)}>
                                                    Cancel
                                                </Button>
                                            </div>
                                        </div>
                                    )}
                                    {examSettings.data.require_marks_approval && <ResponsibilitiesManager />}
                                </div>

                                {/* Rule 2: Section Rank Visibility */}
                                <div className="pt-4">
                                    <label className="flex items-start gap-3 cursor-pointer select-none">
                                        <input
                                            type="checkbox"
                                            className="mt-1 rounded border-slate-300 text-sky-600 focus:ring-sky-500 h-4 w-4"
                                            checked={!!examSettings.data.show_rank_to_families}
                                            disabled={updateSettings.isPending}
                                            onChange={(e) =>
                                                updateSettings.mutate({ show_rank_to_families: e.target.checked })
                                            }
                                        />
                                        <div className="space-y-0.5">
                                            <span className="font-semibold text-slate-900 dark:text-white text-sm">
                                                Display Section Rank on Student Report Cards
                                            </span>
                                            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                                                Allows students and parents to view their section merit rank on official report cards. Off by default to support non-competitive institutional grading.
                                            </p>
                                        </div>
                                    </label>
                                </div>

                                {/* Rule 3: Report Card Template */}
                                <div className="pt-4 space-y-2">
                                    <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block">
                                        Official Report Card Layout Format
                                    </label>
                                    <select
                                        className="h-10 w-full sm:w-80 rounded-lg border border-slate-200 bg-white px-3 text-xs dark:border-slate-800 dark:bg-slate-950 font-medium"
                                        value={examSettings.data.report_card_style || "standard"}
                                        disabled={updateSettings.isPending}
                                        onChange={(e) =>
                                            updateSettings.mutate({
                                                report_card_style: e.target.value as "standard" | "cbse" | "state",
                                            })
                                        }
                                    >
                                        <option value="standard">Standard Institutional Format</option>
                                        <option value="cbse">CBSE Board Style (Scholastic & Co-Scholastic)</option>
                                        <option value="state">State Board Style (Marks, Division, Result)</option>
                                    </select>
                                    <p className="text-xs text-slate-500 dark:text-slate-400">
                                        Controls the layout of printed PDF report cards and student portal scorecards.
                                    </p>
                                </div>

                                {/* Rule 4: Recheck Application Fee */}
                                <div className="pt-4">
                                    <RecheckFeeSetting
                                        key={examSettings.data.recheck_fee}
                                        current={examSettings.data.recheck_fee}
                                        pending={updateSettings.isPending}
                                        onSave={(fee) => updateSettings.mutate({ recheck_fee: fee })}
                                    />
                                </div>
                            </div>
                        ) : (
                            <LoadingState className="py-6" />
                        )}
                    </div>
                </div>
            )}

            {/* MISSING MARKS: shown when the server refused to publish; the exception needs a reason */}
            {incomplete && (
                <IncompleteMarksDialog
                    examinationId={incomplete.examId}
                    examinationName={incomplete.examName}
                    missing={incomplete.missing}
                    gaps={incomplete.gaps}
                    canOverride={canPublish}
                    publishing={isPublishing}
                    onPublishAnyway={(reason) => publishResults({ id: incomplete.examId, name: incomplete.examName }, reason)}
                    onClose={() => setIncomplete(null)}
                />
            )}

            {/* CONFIRMATION DIALOG: DATE SHEET ANNOUNCEMENT */}
            {selectedExam && (
                <ConfirmationDialog
                    open={confirmDateSheet}
                    onOpenChange={setConfirmDateSheet}
                    title="Announce Examination Date Sheet?"
                    description={
                        selectedExam.date_sheet_version > 0
                            ? "This date sheet was already announced. Re-announcing will broadcast updated timetable notifications to all participating students and parents."
                            : "Publishing the date sheet will make the exam timetable visible in the Student and Parent portals and trigger schedule notifications."
                    }
                    confirmLabel="Announce Date Sheet"
                    isLoading={publishDateSheet.isPending}
                    onConfirm={() =>
                        publishDateSheet.mutate(selectedExam.id, {
                            onSuccess: () => setConfirmDateSheet(false),
                        })
                    }
                />
            )}

            {/* DIALOG: ASSESSMENT SCORE COMPONENTS (THEORY / PRACTICAL) */}
            {partsFor && schedules?.find((s) => s.id === partsFor) && (
                <ScheduleComponentsDialog
                    schedule={schedules.find((s) => s.id === partsFor)!}
                    canEdit={canManage && !selectedExam?.is_published}
                    onClose={() => setPartsFor(null)}
                />
            )}

            {/* DIALOG: NEW EXAM TYPE */}
            <Dialog open={typeDialogOpen} onOpenChange={setTypeDialogOpen}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Add Exam Type</DialogTitle>
                        <DialogDescription>
                            Create a reusable examination category (e.g. Unit Test, Mid-Term, Pre-Board, Annual).
                        </DialogDescription>
                    </DialogHeader>
                    <div className="space-y-3 py-2">
                        <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block">
                            Exam Type Name
                        </label>
                        <Input
                            placeholder="e.g. Periodic Assessment, Mid-Term"
                            value={newTypeName}
                            onChange={(e) => setNewTypeName(e.target.value)}
                            onKeyDown={(e) => {
                                if (e.key === "Enter") handleAddExamType();
                            }}
                        />
                    </div>
                    <DialogFooter>
                        <Button
                            variant="outline"
                            onClick={() => setTypeDialogOpen(false)}
                            className="cursor-pointer"
                        >
                            Cancel
                        </Button>
                        <Button
                            onClick={handleAddExamType}
                            disabled={isCreatingType || !newTypeName.trim()}
                            className="bg-sky-600 hover:bg-sky-500 text-white cursor-pointer"
                        >
                            {isCreatingType && <LoaderCircle className="h-4 w-4 animate-spin mr-2" />}
                            Create Type
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>

            {/* DIALOG: NEW EXAMINATION EVENT */}
            <Dialog open={examDialogOpen} onOpenChange={setExamDialogOpen}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Create New Examination Event</DialogTitle>
                        <DialogDescription>
                            Academic Year: <span className="font-semibold text-slate-900 dark:text-white">{academicYear}</span>
                        </DialogDescription>
                    </DialogHeader>
                    <div className="space-y-4 py-2">
                        <div className="space-y-1.5">
                            <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block">
                                Examination Name
                            </label>
                            <Input
                                placeholder="e.g. Mid-Term Examination 2026–27"
                                value={examForm.name}
                                onChange={(e) => setExamForm((f) => ({ ...f, name: e.target.value }))}
                            />
                        </div>
                        <div className="space-y-1.5">
                            <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block">
                                Exam Type
                            </label>
                            <Select
                                value={examForm.exam_type}
                                onValueChange={(v) => setExamForm((f) => ({ ...f, exam_type: v }))}
                            >
                                <SelectTrigger>
                                    <SelectValue placeholder="Select examination category" />
                                </SelectTrigger>
                                <SelectContent>
                                    {examTypes?.map((t) => (
                                        <SelectItem key={t.id} value={t.id}>
                                            {t.name}
                                        </SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                        </div>
                        <div className="grid grid-cols-2 gap-3">
                            <div className="space-y-1.5">
                                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block">
                                    Start Date
                                </label>
                                <Input
                                    type="date"
                                    value={examForm.start_date}
                                    onChange={(e) => setExamForm((f) => ({ ...f, start_date: e.target.value }))}
                                />
                            </div>
                            <div className="space-y-1.5">
                                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block">
                                    End Date
                                </label>
                                <Input
                                    type="date"
                                    value={examForm.end_date}
                                    onChange={(e) => setExamForm((f) => ({ ...f, end_date: e.target.value }))}
                                />
                            </div>
                        </div>
                    </div>
                    <DialogFooter>
                        <Button
                            variant="outline"
                            onClick={() => setExamDialogOpen(false)}
                            className="cursor-pointer"
                        >
                            Cancel
                        </Button>
                        <Button
                            onClick={handleCreateExam}
                            disabled={isCreatingExam || !examForm.name.trim() || !examForm.exam_type}
                            className="bg-sky-600 hover:bg-sky-500 text-white cursor-pointer"
                        >
                            {isCreatingExam && <LoaderCircle className="h-4 w-4 animate-spin mr-2" />}
                            Create Examination
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>

            {/* DIALOG: ADD SCHEDULE ITEM */}
            <Dialog open={scheduleDialogOpen} onOpenChange={setScheduleDialogOpen}>
                <DialogContent className="max-w-md">
                    <DialogHeader>
                        <DialogTitle>Add Subject Paper to Schedule</DialogTitle>
                        <DialogDescription>
                            Schedule a subject examination for {selectedExam?.name}
                        </DialogDescription>
                    </DialogHeader>
                    <div className="space-y-3.5 py-2">
                        <div className="space-y-1">
                            <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">Class / Section</label>
                            <Select
                                value={scheduleForm.section}
                                onValueChange={(v) => {
                                    const nextSection = sections?.find((s) => s.id === v);
                                    setScheduleForm((f) => {
                                        const currentSub = subjects?.find((sub) => sub.id === f.subject);
                                        const stillValid = currentSub && nextSection && currentSub.level === nextSection.level;
                                        return {
                                            ...f,
                                            section: v,
                                            subject: stillValid ? f.subject : "",
                                        };
                                    });
                                }}
                            >
                                <SelectTrigger>
                                    <SelectValue placeholder="Select target section" />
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

                        <div className="space-y-1">
                            <div className="flex items-center justify-between">
                                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">Subject</label>
                                {selectedSectionObj && (
                                    <span className="text-[11px] font-medium text-slate-400">
                                        Level: {selectedSectionObj.level_name}
                                    </span>
                                )}
                            </div>
                            <Select
                                value={scheduleForm.subject}
                                disabled={!scheduleForm.section || availableSubjects.length === 0}
                                onValueChange={(v) => setScheduleForm((f) => ({ ...f, subject: v }))}
                            >
                                <SelectTrigger>
                                    <SelectValue
                                        placeholder={
                                            !scheduleForm.section
                                                ? "Select Class / Section first"
                                                : availableSubjects.length === 0
                                                ? `No subjects configured for ${selectedSectionObj?.level_name}`
                                                : "Select subject"
                                        }
                                    />
                                </SelectTrigger>
                                <SelectContent>
                                    {availableSubjects.map((s: any) => (
                                        <SelectItem key={s.id} value={s.id}>
                                            {s.name} {s.code ? `(${s.code})` : ""}
                                        </SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                            {selectedSectionObj && availableSubjects.length === 0 && (
                                <p className="text-[11px] text-amber-600 dark:text-amber-400">
                                    No subjects are mapped to {selectedSectionObj.level_name}. Add subjects for this grade in Academics → Course Setup.
                                </p>
                            )}
                        </div>

                        <div className="space-y-1">
                            <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">Exam Date</label>
                            <Input
                                type="date"
                                value={scheduleForm.date}
                                onChange={(e) => setScheduleForm((f) => ({ ...f, date: e.target.value }))}
                            />
                        </div>

                        <div className="grid grid-cols-2 gap-3">
                            <div className="space-y-1">
                                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">Start Time</label>
                                <Input
                                    type="time"
                                    value={scheduleForm.start_time}
                                    onChange={(e) => setScheduleForm((f) => ({ ...f, start_time: e.target.value }))}
                                />
                            </div>
                            <div className="space-y-1">
                                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">End Time</label>
                                <Input
                                    type="time"
                                    value={scheduleForm.end_time}
                                    onChange={(e) => setScheduleForm((f) => ({ ...f, end_time: e.target.value }))}
                                />
                            </div>
                        </div>

                        <div className="grid grid-cols-2 gap-3">
                            <div className="space-y-1">
                                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">Period (Optional)</label>
                                <Select
                                    value={scheduleForm.period || "__none__"}
                                    onValueChange={(v) =>
                                        setScheduleForm((f) => ({ ...f, period: v === "__none__" ? "" : v }))
                                    }
                                >
                                    <SelectTrigger>
                                        <SelectValue placeholder="Period" />
                                    </SelectTrigger>
                                    <SelectContent>
                                        <SelectItem value="__none__">No period</SelectItem>
                                        {periods?.map((p) => (
                                            <SelectItem key={p.id} value={p.id}>
                                                {p.name}
                                            </SelectItem>
                                        ))}
                                    </SelectContent>
                                </Select>
                            </div>
                            <div className="space-y-1">
                                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">Room (Optional)</label>
                                <Select
                                    value={scheduleForm.room || "__none__"}
                                    onValueChange={(v) =>
                                        setScheduleForm((f) => ({ ...f, room: v === "__none__" ? "" : v }))
                                    }
                                >
                                    <SelectTrigger>
                                        <SelectValue placeholder="Room" />
                                    </SelectTrigger>
                                    <SelectContent>
                                        <SelectItem value="__none__">No room</SelectItem>
                                        {rooms?.map((r) => (
                                            <SelectItem key={r.id} value={r.id}>
                                                {r.name}
                                            </SelectItem>
                                        ))}
                                    </SelectContent>
                                </Select>
                            </div>
                        </div>

                        <div className="grid grid-cols-2 gap-3">
                            <div className="space-y-1">
                                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">Maximum Marks</label>
                                <Input
                                    type="number"
                                    placeholder="100"
                                    value={scheduleForm.max_marks}
                                    onChange={(e) => setScheduleForm((f) => ({ ...f, max_marks: e.target.value }))}
                                />
                            </div>
                            <div className="space-y-1">
                                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">Passing Marks</label>
                                <Input
                                    type="number"
                                    placeholder="40"
                                    value={scheduleForm.pass_marks}
                                    onChange={(e) => setScheduleForm((f) => ({ ...f, pass_marks: e.target.value }))}
                                />
                            </div>
                        </div>
                    </div>
                    <DialogFooter>
                        <Button
                            variant="outline"
                            onClick={() => setScheduleDialogOpen(false)}
                            className="cursor-pointer"
                        >
                            Cancel
                        </Button>
                        <Button
                            onClick={handleCreateSchedule}
                            disabled={
                                isCreatingSchedule ||
                                !scheduleForm.subject ||
                                !scheduleForm.section ||
                                !scheduleForm.date
                            }
                            className="bg-sky-600 hover:bg-sky-500 text-white cursor-pointer"
                        >
                            {isCreatingSchedule && <LoaderCircle className="h-4 w-4 animate-spin mr-2" />}
                            Save Schedule
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </div>
    );
}

function RecheckFeeSetting({
    current,
    pending,
    onSave,
}: {
    current: string;
    pending: boolean;
    onSave: (fee: string) => void;
}) {
    const [value, setValue] = useState(String(Number(current)));
    return (
        <div className="space-y-2">
            <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block">
                Student Re-evaluation Application Fee
            </label>
            <div className="flex items-center gap-2">
                <div className="relative">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-xs font-bold text-slate-400">
                        ₹
                    </span>
                    <input
                        type="number"
                        min={0}
                        step="0.01"
                        value={value}
                        onChange={(e) => setValue(e.target.value)}
                        className="h-10 w-36 rounded-lg border border-slate-200 bg-white pl-7 pr-3 text-xs dark:border-slate-800 dark:bg-slate-950 font-medium"
                    />
                </div>
                <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={pending || value === "" || Number(value) === Number(current)}
                    onClick={() => onSave(value)}
                    className="h-10 px-4 cursor-pointer"
                >
                    Save Fee
                </Button>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
                Amount charged to a family to submit a mark recheck request. Enter <strong>0</strong> for free rechecks.
                If marks are revised upon recheck, the fee becomes refundable.
            </p>
        </div>
    );
}
