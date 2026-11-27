"use client";

import { Fragment, useMemo, useState } from "react";
import {
    AlertCircle,
    BookOpen,
    Calendar,
    CheckCircle2,
    ChevronDown,
    ChevronUp,
    Armchair,
    Clock,
    Lock,
    DoorOpen,
    RefreshCw,
    Search,
    Sparkles,
    ShieldCheck,
    Users,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import Unauthorized from "@/components/Unauthorized";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { LoadingState } from "@/components/feedback/LoadingState";
import {
    useAllocateInvigilators,
    useAllocateRooms,
    useClearSeating,
    useMoveSeat,
    useReplaceInvigilator,
    useSittingPlan,
    useSittings,
    useSyncSittings,
} from "@/hooks/useExamAllocation";
import { useExaminations } from "@/hooks/useExaminations";
import { useStaffMembers } from "@/hooks/useStaff";
import { useRooms } from "@/hooks/useTimetable";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";
import { SeatMapBoard } from "@/components/examinations/SeatMap";
import type { PlanInvigilator, PlanRoom, PlanSeat, SittingSummary } from "@/types/ExamAllocation";
import type { StaffMember } from "@/types/Staff";
import type { Room } from "@/types/Timetable";

const selectClass =
    "h-9 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs sm:text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 cursor-pointer";
const checkboxClass = "rounded border-slate-300 text-sky-600 focus:ring-sky-500";
const time = (t: string) => t.slice(0, 5);
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function longDate(iso: string) {
    const d = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

type Status = "ready" | "needs_invigilators" | "not_seated";

function sittingStatus(s: SittingSummary): Status {
    if (s.seated === 0 || s.rooms_used === 0) return "not_seated";
    if (s.invigilators === 0) return "needs_invigilators";
    return "ready";
}

const STATUS: Record<Status, { label: string; className: string }> = {
    ready: {
        label: "Ready",
        className: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800",
    },
    needs_invigilators: {
        label: "Needs invigilators",
        className: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800",
    },
    not_seated: {
        label: "Students not seated",
        className: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-800",
    },
};

type Filter = "all" | "attention" | "ready";

export default function ExamAllocationPage() {
    const { can, isOwner } = usePermissions();
    const canManage = isOwner || can("manage_exam_allocation");
    if (!canManage && !(isOwner || can("view_examinations"))) return <Unauthorized />;
    return <AllocationContent canManage={canManage} />;
}

function AllocationContent({ canManage }: { canManage: boolean }) {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    // Until someone picks one, the first examination is shown.
    const [picked, setExamination] = useState<string | null>(null);
    const examination = picked ?? examinations[0]?.id ?? "";
    const [sittingId, setSittingId] = useState<string | undefined>();
    const [filter, setFilter] = useState<Filter>("all");
    const { data: sittings = [], isLoading } = useSittings(examination || undefined);
    const sync = useSyncSittings();

    const counts = useMemo(() => {
        const c = { ready: 0, needs_invigilators: 0, not_seated: 0 };
        for (const s of sittings) c[sittingStatus(s)] += 1;
        return c;
    }, [sittings]);

    const groups = useMemo(() => {
        const shown = sittings.filter((s) => {
            const st = sittingStatus(s);
            if (filter === "ready") return st === "ready";
            if (filter === "attention") return st !== "ready";
            return true;
        });
        const byDate = new Map<string, SittingSummary[]>();
        for (const s of shown) byDate.set(s.date, [...(byDate.get(s.date) ?? []), s]);
        return [...byDate.entries()];
    }, [sittings, filter]);

    const attention = counts.needs_invigilators + counts.not_seated;

    return (
        <div className="max-w-5xl mx-auto space-y-6">
            {/* Header */}
            <div>
                <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2.5">
                    <div className="p-2 rounded-xl bg-sky-100 dark:bg-sky-950/70 text-sky-700 dark:text-sky-300">
                        <DoorOpen className="h-5 w-5" />
                    </div>
                    Exam Rooms & Invigilators
                </h1>
                <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
                    For each exam session: seat the students in rooms, assign invigilators, then print the room sheets.
                </p>
            </div>

            {/* Examination picker */}
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-2xs flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2.5 flex-1 min-w-0">
                    <label htmlFor="exam-picker" className="text-sm font-semibold text-slate-700 dark:text-slate-300 shrink-0">
                        Examination
                    </label>
                    <select
                        id="exam-picker"
                        className={`${selectClass} min-w-0 max-w-full`}
                        value={examination}
                        onChange={(e) => {
                            setExamination(e.target.value);
                            setSittingId(undefined);
                            setFilter("all");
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

                {canManage && examination && (
                    <Button
                        variant="outline"
                        size="sm"
                        className="gap-1.5 h-9 text-xs font-semibold cursor-pointer shrink-0"
                        disabled={sync.isPending}
                        onClick={() => sync.mutate(examination)}
                        title="Add sessions for papers newly added to the exam schedule"
                    >
                        <RefreshCw className={`h-3.5 w-3.5 ${sync.isPending ? "animate-spin" : ""}`} />
                        <span>Refresh from Exam Schedule</span>
                    </Button>
                )}
            </div>

            {!examination ? (
                <EmptyCard icon={<DoorOpen className="h-8 w-8 text-slate-400 mx-auto mb-2" />} title="Select an examination">
                    Choose an examination above to see its sessions.
                </EmptyCard>
            ) : isLoading ? (
                <LoadingState className="py-16" />
            ) : sittings.length === 0 ? (
                <EmptyCard icon={<Calendar className="h-8 w-8 text-slate-400 mx-auto mb-2" />} title="No exam sessions yet">
                    {canManage
                        ? 'Add papers with dates and times in the Exam Schedule, then click "Refresh from Exam Schedule".'
                        : "No papers are scheduled yet for this examination."}
                </EmptyCard>
            ) : (
                <div className="space-y-4">
                    {/* Progress summary */}
                    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-2xs space-y-3">
                        <div className="flex flex-wrap items-baseline justify-between gap-2">
                            <p className="text-sm font-semibold text-slate-900 dark:text-white">
                                {counts.ready} of {plural(sittings.length, "session")} ready
                            </p>
                            <p className="text-xs text-slate-500 dark:text-slate-400">
                                {attention === 0 ? "Every session has rooms and invigilators." : `${plural(attention, "session")} still need work.`}
                            </p>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800" aria-hidden>
                            <div
                                className="h-full rounded-full bg-emerald-500 transition-all"
                                style={{ width: `${(counts.ready / sittings.length) * 100}%` }}
                            />
                        </div>
                        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filter sessions">
                            {(
                                [
                                    ["all", `All (${sittings.length})`],
                                    ["attention", `Needs work (${attention})`],
                                    ["ready", `Ready (${counts.ready})`],
                                ] as [Filter, string][]
                            ).map(([key, label]) => (
                                <button
                                    key={key}
                                    type="button"
                                    role="tab"
                                    aria-selected={filter === key}
                                    onClick={() => setFilter(key)}
                                    className={`rounded-full border px-3 py-1 text-xs font-semibold cursor-pointer transition-colors ${
                                        filter === key
                                            ? "border-sky-500 bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300"
                                            : "border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
                                    }`}
                                >
                                    {label}
                                </button>
                            ))}
                        </div>
                    </div>

                    {groups.length === 0 && (
                        <p className="rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-6 text-center text-sm text-slate-500">
                            No sessions match this filter.
                        </p>
                    )}

                    {groups.map(([date, list]) => (
                        <div key={date} className="space-y-2">
                            <h2 className="flex items-center gap-1.5 px-1 text-xs font-semibold uppercase tracking-wider text-slate-500">
                                <Calendar className="h-3.5 w-3.5" />
                                {longDate(date)}
                            </h2>
                            {list.map((sitting) => {
                                const isSelected = sitting.id === sittingId;
                                return (
                                    <Fragment key={sitting.id}>
                                        <SessionCard
                                            sitting={sitting}
                                            open={isSelected}
                                            onToggle={() => setSittingId(isSelected ? undefined : sitting.id)}
                                        />
                                        {isSelected && (
                                            <SittingDetail key={sitting.id} sittingId={sitting.id} canManage={canManage} />
                                        )}
                                    </Fragment>
                                );
                            })}
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
}

function EmptyCard({ icon, title, children }: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
    return (
        <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-12 text-center">
            {icon}
            <h3 className="font-semibold text-slate-900 dark:text-white text-base">{title}</h3>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 max-w-md mx-auto">{children}</p>
        </div>
    );
}

function SessionCard({ sitting, open, onToggle }: { sitting: SittingSummary; open: boolean; onToggle: () => void }) {
    const status = STATUS[sittingStatus(sitting)];
    return (
        <button
            type="button"
            onClick={onToggle}
            aria-expanded={open}
            className={`w-full rounded-2xl border p-4 text-left transition-all cursor-pointer shadow-2xs ${
                open
                    ? "border-sky-500 bg-sky-50/60 dark:bg-sky-950/40 ring-2 ring-sky-500/20"
                    : "border-slate-200/90 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 hover:shadow-xs"
            }`}
        >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="space-y-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1 text-sm font-bold text-slate-900 dark:text-white">
                            <Clock className="h-3.5 w-3.5 text-sky-600" />
                            {time(sitting.start_time)} – {time(sitting.end_time)}
                        </span>
                        <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${status.className}`}>
                            {status.label}
                        </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                        {sitting.papers.map((p, idx) => (
                            <span
                                key={idx}
                                className="inline-flex items-center gap-1 text-xs text-slate-700 dark:text-slate-300 bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 px-2 py-0.5 rounded font-medium"
                            >
                                <BookOpen className="h-3 w-3 text-slate-400" />
                                <span className="font-semibold text-slate-900 dark:text-white">{p.class}:</span> {p.subject}
                            </span>
                        ))}
                    </div>
                </div>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600 dark:text-slate-400 shrink-0">
                    <span className="inline-flex items-center gap-1">
                        <Users className="h-3.5 w-3.5" /> {plural(sitting.seated, "student")} seated
                    </span>
                    <span className="inline-flex items-center gap-1">
                        <DoorOpen className="h-3.5 w-3.5" /> {plural(sitting.rooms_used, "room")}
                    </span>
                    <span className="inline-flex items-center gap-1">
                        <ShieldCheck className="h-3.5 w-3.5" /> {plural(sitting.invigilators, "invigilator")}
                    </span>
                    <span className="inline-flex items-center gap-1 font-semibold text-sky-700 dark:text-sky-300">
                        {open ? "Close" : "Manage"}
                        {open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                    </span>
                </div>
            </div>
        </button>
    );
}

function StepHeader({ n, title, done, hint }: { n: number; title: string; done: boolean; hint: string }) {
    return (
        <div className="flex items-start gap-2.5">
            {done ? (
                <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" aria-label="Done" />
            ) : (
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-sky-600 text-[11px] font-bold text-white">
                    {n}
                </span>
            )}
            <div>
                <h4 className="font-semibold text-slate-900 dark:text-white text-sm">{title}</h4>
                <p className="text-xs text-slate-500 dark:text-slate-400">{hint}</p>
            </div>
        </div>
    );
}

/** A finished step, folded to one line so the seating plan stays in view. */
function DoneRow({ title, detail, action, onAction }: { title: string; detail: string; action: string; onAction: () => void }) {
    return (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/60 px-4 py-3 dark:border-emerald-900 dark:bg-emerald-950/20">
            <div className="flex min-w-0 items-center gap-2.5">
                <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
                <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-900 dark:text-white">{title}</p>
                    <p className="text-xs text-slate-600 dark:text-slate-400 truncate">{detail}</p>
                </div>
            </div>
            <Button size="sm" variant="outline" className="h-8 text-xs font-semibold cursor-pointer" onClick={onAction}>
                {action}
            </Button>
        </div>
    );
}

function SittingDetail({ sittingId, canManage }: { sittingId: string; canManage: boolean }) {
    const { data: plan, isLoading } = useSittingPlan(sittingId);
    const { data: rooms = [] } = useRooms();
    const { data: staffPage } = useStaffMembers({ pageSize: 200, isActive: true });
    const allocateRooms = useAllocateRooms();
    const allocateInvigilators = useAllocateInvigilators();
    const clearSeating = useClearSeating();
    const [confirmClear, setConfirmClear] = useState(false);
    const [confirmReseat, setConfirmReseat] = useState(false);
    const [confirmReassign, setConfirmReassign] = useState(false);
    const [editSeating, setEditSeating] = useState(false);
    const [editInvigilators, setEditInvigilators] = useState(false);

    const [mix, setMix] = useState(true);
    const [chosenRooms, setChosenRooms] = useState<string[]>([]);
    const [roomSearch, setRoomSearch] = useState("");
    const [roomMode, setRoomMode] = useState<"auto" | "choose">("auto");
    const [perRoom, setPerRoom] = useState("2");
    const [avoidOwn, setAvoidOwn] = useState(true);
    const [nonTeaching, setNonTeaching] = useState(false);
    const [moving, setMoving] = useState<{ seat: PlanSeat; room: PlanRoom } | null>(null);
    const [swapping, setSwapping] = useState<PlanInvigilator | null>(null);

    if (isLoading || !plan) return <LoadingState className="py-12" />;
    const staff = staffPage?.results ?? [];
    const usable = (rooms as Room[]).filter((r) => r.capacity > 0);
    const visibleRooms = usable.filter((r) => r.name.toLowerCase().includes(roomSearch.trim().toLowerCase()));
    const seatedCount = plan.rooms.reduce((n, r) => n + r.seats.length, 0);
    const students = seatedCount + plan.unseated;
    const chosenCapacity = usable.filter((r) => chosenRooms.includes(r.id)).reduce((n, r) => n + r.capacity, 0);
    const seated = plan.rooms.length > 0;
    const shortBy = Math.max(0, students - chosenCapacity);
    // Automatic may always run; choosing rooms needs enough seats for every student.
    const canSeat = roomMode === "auto" || (chosenRooms.length > 0 && shortBy === 0);
    const staffed = seated && plan.rooms.every((r) => r.invigilators.length > 0);
    const assignedStaff = new Set(plan.rooms.flatMap((r) => r.invigilators.map((d) => d.staff_id)));

    const runSeating = () =>
        allocateRooms.mutate(
            { sitting: sittingId, mix, rooms: roomMode === "choose" && chosenRooms.length ? chosenRooms : undefined },
            { onSettled: () => setConfirmReseat(false), onSuccess: () => setEditSeating(false) }
        );
    const runInvigilators = () =>
        allocateInvigilators.mutate(
            {
                sitting: sittingId,
                per_room: Number(perRoom) || 2,
                avoid_own_class: avoidOwn,
                include_non_teaching: nonTeaching,
            },
            { onSettled: () => setConfirmReassign(false), onSuccess: () => setEditInvigilators(false) }
        );

    return (
        <section className="space-y-5 rounded-2xl border border-sky-200 bg-white p-4 sm:p-6 dark:border-sky-900 dark:bg-slate-900 shadow-2xs">
            {/* Students added after seating */}
            {seated && plan.unseated > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 dark:border-amber-800/80 dark:bg-amber-950/40 text-amber-900 dark:text-amber-200 flex items-start gap-3">
                    <AlertCircle className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
                    <div>
                        <h5 className="font-semibold text-sm">{plural(plan.unseated, "student")} without a seat</h5>
                        <p className="text-xs mt-0.5 text-amber-800 dark:text-amber-300">
                            They were added after the seating was made. Seat the students again (step 1) to include them.
                        </p>
                    </div>
                </div>
            )}

            {canManage && (
                <div className="grid gap-4">
                    {/* Step 1: Rooms (folds into a summary once everyone has a seat) */}
                    {seated && plan.unseated === 0 && !editSeating ? (
                        <DoneRow
                            title="Students seated"
                            detail={`${plural(seatedCount, "student")} in ${plan.rooms.map((r) => r.room.name).join(", ")}`}
                            action="Change seating"
                            onAction={() => setEditSeating(true)}
                        />
                    ) : (
                    <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 sm:p-5 bg-slate-50/60 dark:bg-slate-900/60 space-y-4">
                        {editSeating && (
                            <button
                                type="button"
                                onClick={() => setEditSeating(false)}
                                className="float-right text-xs font-semibold text-slate-500 hover:text-slate-800 cursor-pointer dark:hover:text-slate-200"
                            >
                                Done
                            </button>
                        )}
                        <div className="flex flex-wrap items-start justify-between gap-3">
                            <StepHeader
                                n={1}
                                title="Seat students in rooms"
                                done={seated && plan.unseated === 0}
                                hint={seated ? `${plural(seatedCount, "student")} seated in ${plural(plan.rooms.length, "room")}` : `${plural(students, "student")} need a seat`}
                            />
                            <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5 dark:border-slate-700 dark:bg-slate-950" role="radiogroup" aria-label="How to choose rooms">
                                {(
                                    [
                                        ["auto", "Automatic"],
                                        ["choose", "Choose rooms"],
                                    ] as const
                                ).map(([value, label]) => (
                                    <button
                                        key={value}
                                        type="button"
                                        role="radio"
                                        aria-checked={roomMode === value}
                                        onClick={() => setRoomMode(value)}
                                        className={`rounded-md px-3 py-1.5 text-xs font-semibold cursor-pointer transition-colors ${
                                            roomMode === value ? "bg-sky-600 text-white shadow-sm" : "text-slate-600 hover:bg-slate-50 dark:text-slate-400 dark:hover:bg-slate-800"
                                        }`}
                                    >
                                        {label}
                                    </button>
                                ))}
                            </div>
                        </div>

                        {roomMode === "auto" ? (
                            <div className="flex items-start gap-3 rounded-xl border border-sky-200 bg-white p-4 dark:border-sky-900 dark:bg-slate-950">
                                <Sparkles className="h-5 w-5 shrink-0 text-sky-600" />
                                <div className="text-sm">
                                    <p className="font-semibold text-slate-900 dark:text-white">Recommended: let the system pick the rooms</p>
                                    <p className="mt-0.5 text-slate-500 dark:text-slate-400">
                                        It uses the largest rooms free at this time, enough for all {plural(students, "student")}. You can move anyone
                                        afterwards on the seating plan.
                                    </p>
                                </div>
                            </div>
                        ) : (
                            <div className="space-y-3">
                                {/* Seat meter */}
                                <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-700 dark:bg-slate-950">
                                    <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                                        <span className="font-semibold text-slate-900 dark:text-white">
                                            {chosenCapacity} of {students} seats chosen
                                        </span>
                                        <span className={`text-xs font-semibold ${shortBy > 0 ? "text-rose-600 dark:text-rose-400" : "text-emerald-700 dark:text-emerald-400"}`}>
                                            {chosenRooms.length === 0
                                                ? "Tap rooms below"
                                                : shortBy > 0
                                                  ? `${shortBy} more seats needed`
                                                  : `Enough seats · ${chosenCapacity - students} spare`}
                                        </span>
                                    </div>
                                    <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                                        <div
                                            className={`h-full rounded-full transition-all ${shortBy > 0 ? "bg-rose-500" : "bg-emerald-500"}`}
                                            style={{ width: `${Math.min(100, (chosenCapacity / Math.max(1, students)) * 100)}%` }}
                                        />
                                    </div>
                                    {(usable.length > 6 || chosenRooms.length > 0) && (
                                        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                                            {usable.length > 6 ? (
                                                <div className="relative w-full sm:w-56">
                                                    <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                                                    <Input
                                                        value={roomSearch}
                                                        onChange={(e) => setRoomSearch(e.target.value)}
                                                        placeholder="Find a room"
                                                        className="h-8 pl-8 text-xs"
                                                        aria-label="Find a room"
                                                    />
                                                </div>
                                            ) : (
                                                <span />
                                            )}
                                            {chosenRooms.length > 0 && (
                                                <button
                                                    type="button"
                                                    className="text-xs font-semibold text-sky-700 hover:underline cursor-pointer dark:text-sky-300"
                                                    onClick={() => setChosenRooms([])}
                                                >
                                                    Clear selection
                                                </button>
                                            )}
                                        </div>
                                    )}
                                </div>

                                {/* Room tiles */}
                                <div className="grid max-h-80 grid-cols-2 gap-2 overflow-y-auto p-0.5 sm:grid-cols-3 lg:grid-cols-4">
                                    {visibleRooms.length === 0 && <p className="col-span-full p-2 text-sm text-slate-400">No rooms found.</p>}
                                    {visibleRooms.map((room) => {
                                        const on = chosenRooms.includes(room.id);
                                        return (
                                            <button
                                                key={room.id}
                                                type="button"
                                                aria-pressed={on}
                                                onClick={() => setChosenRooms((c) => (on ? c.filter((id) => id !== room.id) : [...c, room.id]))}
                                                className={`relative rounded-xl border-2 p-3 text-left cursor-pointer transition-all ${
                                                    on
                                                        ? "border-sky-500 bg-sky-50 shadow-sm dark:bg-sky-950/50"
                                                        : "border-slate-200 bg-white hover:border-sky-300 hover:shadow-sm dark:border-slate-800 dark:bg-slate-950"
                                                }`}
                                            >
                                                {on && <CheckCircle2 className="absolute right-2 top-2 h-4 w-4 text-sky-600" />}
                                                <div className="pr-5 text-sm font-bold text-slate-900 dark:text-white truncate">{room.name}</div>
                                                <div className="mt-0.5 flex items-center gap-1 text-xs text-slate-500">
                                                    <Armchair className="h-3.5 w-3.5" /> {room.capacity} seats
                                                </div>
                                            </button>
                                        );
                                    })}
                                </div>
                            </div>
                        )}

                        <label className="flex items-start gap-2 text-sm font-medium text-slate-700 dark:text-slate-300 cursor-pointer">
                            <input
                                type="checkbox"
                                checked={mix}
                                onChange={(e) => setMix(e.target.checked)}
                                className={`${checkboxClass} mt-1`}
                            />
                            <span>
                                Mix classes
                                <span className="block text-xs font-normal text-slate-500 dark:text-slate-400">
                                    Students next to each other write different papers, which makes copying harder.
                                </span>
                            </span>
                        </label>

                        <Button
                            className="h-11 w-full gap-2 cursor-pointer text-base font-semibold"
                            disabled={allocateRooms.isPending || !canSeat}
                            onClick={() => (seated ? setConfirmReseat(true) : runSeating())}
                        >
                            <DoorOpen className="h-4 w-4" />
                            {allocateRooms.isPending
                                ? "Seating..."
                                : !canSeat
                                  ? chosenRooms.length === 0
                                      ? "Choose rooms first"
                                      : `Choose ${shortBy} more seats`
                                  : seated
                                    ? "Seat students again"
                                    : `Seat ${plural(students, "student")}`}
                        </Button>
                        {plan.rooms.length > 0 && (
                            <Button
                                size="sm"
                                variant="outline"
                                className="w-full gap-2 cursor-pointer font-semibold text-rose-600"
                                disabled={clearSeating.isPending}
                                onClick={() => setConfirmClear(true)}
                            >
                                Clear Seating
                            </Button>
                        )}
                        <ConfirmationDialog
                            open={confirmClear}
                            onOpenChange={setConfirmClear}
                            variant="destructive"
                            title="Clear this sitting's seating?"
                            description="Every seat and invigilation duty of this sitting will be removed. The sitting, its papers and students stay. This is refused once hall attendance or a room report has been recorded."
                            confirmLabel="Clear Seating"
                            isLoading={clearSeating.isPending}
                            onConfirm={() =>
                                clearSeating.mutate(sittingId, { onSettled: () => setConfirmClear(false) })
                            }
                        />
                        <ConfirmationDialog
                            open={confirmReseat}
                            onOpenChange={setConfirmReseat}
                            title="Seat the students again?"
                            description="The current seating, including any seats you moved by hand, is replaced with a new one."
                            confirmLabel="Seat again"
                            isLoading={allocateRooms.isPending}
                            onConfirm={runSeating}
                        />
                    </div>
                    )}

                    {/* Step 2: Invigilators */}
                    {!seated ? (
                        <div className="flex items-center gap-3 rounded-xl border border-dashed border-slate-300 p-4 text-sm text-slate-500 dark:border-slate-700">
                            <Lock className="h-5 w-5 shrink-0 text-slate-400" />
                            <span>
                                <b className="text-slate-700 dark:text-slate-300">2. Assign invigilators</b> opens after the students are seated.
                            </span>
                        </div>
                    ) : staffed && !editInvigilators ? (
                        <DoneRow
                            title="Invigilators assigned"
                            detail={`${plural(assignedStaff.size, "staff member")} across ${plural(plan.rooms.length, "room")}. Replace anyone on the seating plan below.`}
                            action="Assign again"
                            onAction={() => setEditInvigilators(true)}
                        />
                    ) : (
                    <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 sm:p-5 bg-slate-50/60 dark:bg-slate-900/60 space-y-3">
                        {editInvigilators && (
                            <button
                                type="button"
                                onClick={() => setEditInvigilators(false)}
                                className="float-right text-xs font-semibold text-slate-500 hover:text-slate-800 cursor-pointer dark:hover:text-slate-200"
                            >
                                Done
                            </button>
                        )}
                        <StepHeader
                            n={2}
                            title="Assign invigilators"
                            done={staffed}
                            hint={seated ? "Teachers who are free at this time are chosen." : "Seat the students first."}
                        />

                        <div className="flex items-center gap-2">
                            <Label htmlFor="per-room" className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                                Invigilators per room
                            </Label>
                            <Input
                                id="per-room"
                                className="w-16 h-8 text-xs font-semibold"
                                type="number"
                                min={1}
                                max={4}
                                value={perRoom}
                                onChange={(e) => setPerRoom(e.target.value)}
                            />
                        </div>

                        <div className="space-y-2">
                            <label className="flex items-start gap-2 text-xs font-medium text-slate-700 dark:text-slate-300 cursor-pointer">
                                <input
                                    type="checkbox"
                                    checked={avoidOwn}
                                    onChange={(e) => setAvoidOwn(e.target.checked)}
                                    className={`${checkboxClass} mt-0.5`}
                                />
                                <span>Don&apos;t put a teacher in a room where their own subject is being written</span>
                            </label>
                            <label className="flex items-start gap-2 text-xs font-medium text-slate-700 dark:text-slate-300 cursor-pointer">
                                <input
                                    type="checkbox"
                                    checked={nonTeaching}
                                    onChange={(e) => setNonTeaching(e.target.checked)}
                                    className={`${checkboxClass} mt-0.5`}
                                />
                                <span>Also use non-teaching staff</span>
                            </label>
                        </div>

                        <p className="text-xs text-slate-500 dark:text-slate-400">
                            Staff on approved leave or with a class at this time are left out automatically.
                        </p>

                        <Button
                            size="sm"
                            variant={seated && !staffed ? "default" : "outline"}
                            className="w-full gap-2 cursor-pointer font-semibold"
                            disabled={allocateInvigilators.isPending || !seated}
                            onClick={() =>
                                plan.rooms.some((r) => r.invigilators.length) ? setConfirmReassign(true) : runInvigilators()
                            }
                        >
                            <ShieldCheck className="h-4 w-4" />
                            {plan.rooms.some((r) => r.invigilators.length) ? "Assign invigilators again" : "Assign invigilators"}
                        </Button>
                        <ConfirmationDialog
                            open={confirmReassign}
                            onOpenChange={setConfirmReassign}
                            title="Assign invigilators again?"
                            description="The current invigilators of this session, including any you swapped by hand, are replaced."
                            confirmLabel="Assign again"
                            isLoading={allocateInvigilators.isPending}
                            onConfirm={runInvigilators}
                        />
                    </div>
                    )}
                </div>
            )}

            {/* Rooms */}
            {plan.rooms.length === 0 ? (
                !canManage && (
                    <div className="rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-8 text-center text-sm text-slate-500">
                        No students have been seated for this session yet.
                    </div>
                )
            ) : (
                <SeatMapBoard
                    sittingId={sittingId}
                    rooms={plan.rooms}
                    canManage={canManage}
                    onSwap={setSwapping}
                    onMoveElsewhere={(seat, room) => setMoving({ seat, room })}
                />
            )}

            {moving && (
                <MoveDialog
                    sittingId={sittingId}
                    seat={moving.seat}
                    rooms={usable}
                    currentRoom={moving.room.room.id}
                    onClose={() => setMoving(null)}
                />
            )}
            {swapping && (
                <SwapDialog duty={swapping} staff={staff} busy={assignedStaff} onClose={() => setSwapping(null)} />
            )}
        </section>
    );
}

function SwapDialog({
    duty,
    staff,
    busy,
    onClose,
}: {
    duty: PlanInvigilator;
    staff: StaffMember[];
    busy: Set<string>;
    onClose: () => void;
}) {
    const replace = useReplaceInvigilator();
    const [search, setSearch] = useState("");
    const [chosen, setChosen] = useState("");
    const name = (m: StaffMember) => `${m.profile_details?.first_name ?? ""} ${m.profile_details?.last_name ?? ""}`.trim();
    const q = search.trim().toLowerCase();
    const list = staff
        .filter((m) => m.id !== duty.staff_id)
        .filter((m) => !q || name(m).toLowerCase().includes(q) || (m.employee_id ?? "").toLowerCase().includes(q));
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent className="max-w-md">
                <DialogHeader>
                    <DialogTitle>Replace {duty.name}</DialogTitle>
                </DialogHeader>
                <div className="space-y-2 py-1">
                    <div className="relative">
                        <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                        <Input
                            autoFocus
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="Search by name or employee ID"
                            className="h-9 pl-8 text-sm"
                        />
                    </div>
                    <div className="max-h-72 overflow-y-auto rounded-lg border border-slate-200 dark:border-slate-800" role="listbox">
                        {list.length === 0 && <p className="p-3 text-sm text-slate-500">No staff found.</p>}
                        {list.map((m) => (
                            <button
                                key={m.id}
                                type="button"
                                role="option"
                                aria-selected={chosen === m.id}
                                onClick={() => setChosen(m.id)}
                                className={`flex w-full items-center justify-between gap-2 border-b border-slate-100 px-3 py-2 text-left text-sm last:border-0 cursor-pointer dark:border-slate-800 ${
                                    chosen === m.id ? "bg-sky-50 dark:bg-sky-950/60" : "hover:bg-slate-50 dark:hover:bg-slate-900"
                                }`}
                            >
                                <span className="min-w-0">
                                    <span className="block font-medium text-slate-900 dark:text-white truncate">{name(m) || m.employee_id}</span>
                                    <span className="block text-xs text-slate-500 truncate">
                                        {m.employee_id}
                                        {m.designation ? ` · ${m.designation}` : ""}
                                    </span>
                                </span>
                                {busy.has(m.id) && (
                                    <span className="shrink-0 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold text-amber-700 dark:bg-amber-950 dark:text-amber-300">
                                        On duty this session
                                    </span>
                                )}
                            </button>
                        ))}
                    </div>
                    <p className="text-xs text-slate-500">The school checks leave and timetable clashes when you confirm.</p>
                </div>
                <DialogFooter>
                    <Button variant="outline" size="sm" onClick={onClose} className="cursor-pointer">
                        Cancel
                    </Button>
                    <Button
                        size="sm"
                        disabled={!chosen || replace.isPending}
                        className="cursor-pointer"
                        onClick={() => replace.mutate({ duty: duty.id, staff: chosen }, { onSuccess: onClose })}
                    >
                        Replace
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}

function MoveDialog({
    sittingId,
    seat,
    rooms,
    currentRoom,
    onClose,
}: { sittingId: string; seat: PlanSeat; rooms: Room[]; currentRoom: string; onClose: () => void }) {
    const move = useMoveSeat();
    const [room, setRoom] = useState(currentRoom);
    const [number, setNumber] = useState(String(seat.seat));
    const capacity = rooms.find((r) => r.id === room)?.capacity ?? 0;
    const tooHigh = capacity > 0 && Number(number) > capacity;
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent className="max-w-sm">
                <DialogHeader>
                    <DialogTitle>Move {seat.student}</DialogTitle>
                </DialogHeader>
                <div className="grid gap-3 py-2 text-sm">
                    <p className="text-xs text-slate-500">
                        {seat.class} · {seat.subject} · now in seat {seat.seat}
                    </p>
                    <div className="grid gap-1.5">
                        <Label htmlFor="move-room" className="text-xs">Room</Label>
                        <select id="move-room" className={selectClass} value={room} onChange={(e) => setRoom(e.target.value)}>
                            {rooms.map((r) => (
                                <option key={r.id} value={r.id}>
                                    {r.name} ({r.capacity} seats)
                                </option>
                            ))}
                        </select>
                    </div>
                    <div className="grid gap-1.5">
                        <Label htmlFor="move-seat" className="text-xs">Seat number</Label>
                        <Input
                            id="move-seat"
                            type="number"
                            min={1}
                            max={capacity || undefined}
                            value={number}
                            onChange={(e) => setNumber(e.target.value)}
                            className="h-9"
                        />
                        {tooHigh && <p className="text-xs text-rose-600">This room has only {capacity} seats.</p>}
                    </div>
                    <p className="text-xs text-slate-500">If someone already sits there, the two students swap seats.</p>
                </div>
                <DialogFooter>
                    <Button variant="outline" size="sm" onClick={onClose} className="cursor-pointer">
                        Cancel
                    </Button>
                    <Button
                        size="sm"
                        disabled={move.isPending || !number || Number(number) < 1 || tooHigh}
                        className="cursor-pointer"
                        onClick={() =>
                            move.mutate(
                                { sitting: sittingId, student: seat.student_id, room, seat: Number(number) },
                                { onSuccess: onClose }
                            )
                        }
                    >
                        Move
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
