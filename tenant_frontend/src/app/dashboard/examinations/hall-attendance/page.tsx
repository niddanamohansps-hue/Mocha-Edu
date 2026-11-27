"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertTriangle, ArrowLeft, CheckCheck, Clock, Search, Undo2, UserCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { useHallAttendance, useSaveHallAttendance } from "@/hooks/useExamAllocation";
import type { HallAttendance, HallRecord, HallRow } from "@/types/ExamAllocation";

const time = (t: string) => t.slice(0, 5);

function longDate(iso: string) {
    const d = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}

export default function HallAttendancePage() {
    return (
        <Suspense fallback={<LoadingState />}>
            <HallAttendanceContent />
        </Suspense>
    );
}

function HallAttendanceContent() {
    const params = useSearchParams();
    const sitting = params.get("sitting");
    const room = params.get("room");
    const { data, isLoading, isError } = useHallAttendance(sitting, room);

    if (!sitting || !room) {
        return <EmptyState title="Open this from your duty" description="Choose your duty on the Exam Duties page, then press Take attendance." />;
    }
    if (isLoading) return <LoadingState />;
    if (isError || !data) {
        return <EmptyState title="You cannot take attendance here" description="Attendance can be taken by the invigilators on duty in this room." />;
    }
    return <Sheet key={`${sitting}-${room}`} sitting={sitting} room={room} data={data} />;
}

type Mark = "present" | "absent" | "late";
type Choice = { status: Mark; arrival: string };
type Filter = "all" | "unmarked" | "absent" | "late";

/** Why a choice cannot be saved yet, or null. Late needs an arrival time within the sitting, both ends included. */
function arrivalProblem(choice: Choice, start: string, end: string): string | null {
    if (choice.status !== "late") return null;
    if (!choice.arrival) return "Enter the time this student arrived.";
    const at = time(choice.arrival);
    if (at < time(start) || at > time(end)) return `The arrival time must be between ${time(start)} and ${time(end)}.`;
    return null;
}

const ROW_TINT: Record<string, string> = {
    present: "bg-emerald-50/50 dark:bg-emerald-950/20",
    late: "bg-amber-50/60 dark:bg-amber-950/20",
    absent: "bg-rose-50/60 dark:bg-rose-950/20",
    "": "",
};

function Sheet({ sitting, room, data }: { sitting: string; room: string; data: HallAttendance }) {
    const save = useSaveHallAttendance();
    const router = useRouter();
    // What the invigilator has chosen so far, on top of what is already saved.
    const [choices, setChoices] = useState<Record<string, Choice>>({});
    const [search, setSearch] = useState("");
    const [filter, setFilter] = useState<Filter>("all");
    const statusOf = (row: HallRow) => choices[row.student_id]?.status || row.status;
    const arrivalOf = (row: HallRow) => choices[row.student_id]?.arrival ?? (row.arrival_time ? time(row.arrival_time) : "");
    const marked = data.rows.filter((r) => statusOf(r)).length;
    const absent = data.rows.filter((r) => statusOf(r) === "absent").length;
    const late = data.rows.filter((r) => statusOf(r) === "late").length;
    const present = data.rows.filter((r) => statusOf(r) === "present").length;
    const unmarked = data.rows.length - marked;
    const [conflicts, setConflicts] = useState<{ student_id: string; name: string; problem: string }[]>([]);
    const problems = Object.values(choices).filter((c) => arrivalProblem(c, data.sitting.start_time, data.sitting.end_time)).length;
    const changes = Object.keys(choices).length;

    // Warn before leaving the page with attendance that is not saved.
    useEffect(() => {
        if (changes === 0) return;
        const warn = (e: BeforeUnloadEvent) => e.preventDefault();
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, [changes]);

    // Moving away from late drops the arrival time; choosing late keeps any time already entered for this student.
    const set = (row: HallRow, status: Mark) =>
        setChoices((c) => ({ ...c, [row.student_id]: { status, arrival: status === "late" ? arrivalOf(row) : "" } }));
    const setArrival = (row: HallRow, arrival: string) =>
        setChoices((c) => ({ ...c, [row.student_id]: { status: "late", arrival } }));

    const q = search.trim().toLowerCase();
    const rows = data.rows.filter((r) => {
        const s = statusOf(r);
        if (filter === "unmarked" && s) return false;
        if (filter === "absent" && s !== "absent") return false;
        if (filter === "late" && s !== "late") return false;
        return !q || r.name.toLowerCase().includes(q) || r.enrollment_id.toLowerCase().includes(q) || String(r.seat) === q;
    });

    const tiles: { label: string; value: number; className: string; filter: Filter }[] = [
        { label: "Not marked", value: unmarked, className: "text-slate-900 dark:text-white", filter: "unmarked" },
        { label: "Present", value: present, className: "text-emerald-700 dark:text-emerald-400", filter: "all" },
        { label: "Late", value: late, className: "text-amber-700 dark:text-amber-400", filter: "late" },
        { label: "Absent", value: absent, className: "text-rose-700 dark:text-rose-400", filter: "absent" },
    ];

    return (
        <div className="max-w-3xl mx-auto space-y-5 pb-4">
            <button
                type="button"
                onClick={() => router.back()}
                className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-sky-700 cursor-pointer dark:hover:text-sky-300"
            >
                <ArrowLeft className="h-4 w-4" /> Back
            </button>
            <PageHeader
                icon={<UserCheck className="h-6 w-6" />}
                title={`Room ${data.room.name}: Hall Attendance`}
                description={`${data.sitting.examination} · ${longDate(data.sitting.date)} · ${time(data.sitting.start_time)} to ${time(data.sitting.end_time)}`}
            />

            {/* Summary */}
            <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 space-y-3">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <p className="text-sm font-semibold text-slate-900 dark:text-white">
                        {marked} of {data.rows.length} marked
                    </p>
                    <p className="text-xs text-slate-500">
                        {present} present, {absent} absent, {late} late
                    </p>
                </div>
                <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800" aria-hidden>
                    <div className="bg-emerald-500" style={{ width: `${(present / Math.max(1, data.rows.length)) * 100}%` }} />
                    <div className="bg-amber-400" style={{ width: `${(late / Math.max(1, data.rows.length)) * 100}%` }} />
                    <div className="bg-rose-500" style={{ width: `${(absent / Math.max(1, data.rows.length)) * 100}%` }} />
                </div>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {tiles.map((t) => (
                        <button
                            key={t.label}
                            type="button"
                            onClick={() => setFilter(filter === t.filter ? "all" : t.filter)}
                            className={`rounded-xl border p-2.5 text-left cursor-pointer transition-colors ${
                                filter === t.filter && t.filter !== "all"
                                    ? "border-sky-500 bg-sky-50 dark:bg-sky-950/50"
                                    : "border-slate-200 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/60"
                            }`}
                        >
                            <div className={`text-xl font-bold ${t.className}`}>{t.value}</div>
                            <div className="text-xs text-slate-500">{t.label}</div>
                        </button>
                    ))}
                </div>
            </div>

            {/* Tools */}
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                <div className="relative flex-1">
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <Input
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        placeholder="Find by name, enrolment ID or seat"
                        className="h-10 pl-9"
                        aria-label="Find a student"
                    />
                </div>
                <Button
                    variant="outline"
                    className="h-10 gap-1.5"
                    disabled={unmarked === 0}
                    onClick={() => setChoices((current) => ({ ...current, ...Object.fromEntries(data.rows.filter((r) => !statusOf(r)).map((r) => [r.student_id, { status: "present" as const, arrival: "" }])) }))}
                >
                    <CheckCheck className="h-4 w-4" />
                    Mark the rest present{unmarked > 0 ? ` (${unmarked})` : ""}
                </Button>
            </div>
            <p className="text-xs text-slate-500">
                Tip: mark absent and late students first, then press “Mark the rest present”. Late students sat the paper and count as
                present on the marks sheet; enter the time each one arrived. Absent students are marked absent on the marks sheet.
            </p>
            {filter !== "all" && (
                <p className="text-xs text-slate-600 dark:text-slate-400">
                    Showing {filter === "unmarked" ? "students not marked yet" : `${filter} students`} only.{" "}
                    <button type="button" className="font-semibold text-sky-700 hover:underline cursor-pointer dark:text-sky-300" onClick={() => setFilter("all")}>
                        Show everyone
                    </button>
                </p>
            )}

            {/* Students */}
            <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
                {rows.length === 0 && <li className="px-4 py-8 text-center text-sm text-slate-500">No students match.</li>}
                {rows.map((row) => {
                    const status = statusOf(row);
                    const choice = choices[row.student_id];
                    const problem = choice ? arrivalProblem(choice, data.sitting.start_time, data.sitting.end_time) : null;
                    return (
                        <li key={row.student_id} className={`flex flex-wrap items-center justify-between gap-3 px-4 py-3 ${ROW_TINT[status]}`}>
                            <span className="flex min-w-0 items-center gap-3">
                                <span className="flex h-9 w-10 shrink-0 items-center justify-center rounded-lg bg-slate-100 font-mono text-sm font-bold text-slate-700 dark:bg-slate-800 dark:text-slate-300" title="Seat number">
                                    {row.seat}
                                </span>
                                <span className="min-w-0">
                                    <span className="block font-medium text-slate-900 dark:text-white truncate">
                                        {row.name}
                                        {choice && <span className="ml-1.5 text-[10px] font-semibold uppercase text-sky-600" title="Not saved yet">• unsaved</span>}
                                    </span>
                                    <span className="block text-xs text-slate-500 truncate">{row.enrollment_id} · {row.class} · {row.subject}</span>
                                </span>
                            </span>
                            <span className="flex flex-wrap items-center gap-2">
                                <Button size="sm" className="h-9 min-w-20" variant={status === "present" ? "default" : "outline"} onClick={() => set(row, "present")}>Present</Button>
                                <Button size="sm" className="h-9 min-w-16" variant={status === "late" ? "secondary" : "outline"} onClick={() => set(row, "late")}>Late</Button>
                                <Button size="sm" className="h-9 min-w-20" variant={status === "absent" ? "destructive" : "outline"} onClick={() => set(row, "absent")}>Absent</Button>
                                {status === "late" && (
                                    <Input
                                        type="time"
                                        aria-label={`Arrival time for ${row.name}`}
                                        className="h-9 w-28"
                                        min={time(data.sitting.start_time)}
                                        max={time(data.sitting.end_time)}
                                        value={arrivalOf(row)}
                                        onChange={(e) => setArrival(row, e.target.value)}
                                    />
                                )}
                            </span>
                            {problem && <p className="w-full text-right text-xs text-rose-600 dark:text-rose-400">{problem}</p>}
                        </li>
                    );
                })}
            </ul>

            {conflicts.length > 0 && (
                <div className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">
                    <p className="flex items-center gap-1.5 font-medium">
                        <AlertTriangle className="h-4 w-4" /> Saved, but the marks sheet was not changed for:
                    </p>
                    {conflicts.map((c) => <p key={c.student_id}><Badge variant="outline">{c.name}</Badge> {c.problem}</p>)}
                </div>
            )}

            {/* Save bar */}
            <div className="sticky bottom-0 z-30 rounded-2xl border border-slate-200 bg-white/95 px-4 py-3 shadow-lg backdrop-blur dark:border-slate-800 dark:bg-slate-950/95">
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm text-slate-600 dark:text-slate-400">
                        {problems > 0 ? (
                            <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400">
                                <Clock className="h-4 w-4" /> {problems} late {problems === 1 ? "student needs" : "students need"} an arrival time
                            </span>
                        ) : changes > 0 ? (
                            `${changes} unsaved ${changes === 1 ? "change" : "changes"}`
                        ) : (
                            "All changes saved"
                        )}
                    </p>
                    <div className="flex gap-2">
                        {changes > 0 && (
                            <Button variant="ghost" className="gap-1.5" disabled={save.isPending} onClick={() => setChoices({})}>
                                <Undo2 className="h-4 w-4" /> Undo
                            </Button>
                        )}
                        <Button
                            className="min-w-36"
                            disabled={save.isPending || Object.keys(choices).length === 0 || problems > 0}
                            onClick={() =>
                                save.mutate(
                                    {
                                        sitting,
                                        room,
                                        records: Object.entries(choices).map(([student, c]): HallRecord =>
                                            c.status === "late" ? { student, status: "late", arrival_time: c.arrival } : { student, status: c.status }),
                                    },
                                    { onSuccess: (result) => { setConflicts(result.conflicts); setChoices({}); } },
                                )
                            }
                        >
                            {save.isPending ? "Saving..." : "Save attendance"}
                        </Button>
                    </div>
                </div>
            </div>
        </div>
    );
}
