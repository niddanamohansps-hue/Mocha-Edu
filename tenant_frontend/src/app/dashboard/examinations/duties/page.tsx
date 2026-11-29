"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import {
    Building,
    Calendar,
    ChevronDown,
    ChevronUp,
    Clock,
    DoorOpen,
    FileCheck2,
    PackageCheck,
    Printer,
    Search,
    ShieldCheck,
    SlidersHorizontal,
    UserCheck,
    Users,
} from "lucide-react";
import { useHandoverStatus } from "@/hooks/useScriptHandover";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { TableShell } from "@/components/common/table/TableShell";
import { LoadingState } from "@/components/feedback/LoadingState";
import { useDutyRoster, useMyDuties } from "@/hooks/useExamAllocation";
import { useExaminations } from "@/hooks/useExaminations";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";
import type { DutyRow } from "@/types/ExamAllocation";

const time = (t: string) => t.slice(0, 5);
const roleLabel = (role: DutyRow["role"]) => (role === "chief" ? "Chief Invigilator" : role === "relief" ? "Relief Invigilator" : "Invigilator");

function longDate(iso: string, weekday: "long" | "short" = "short") {
    const d = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleDateString(undefined, { weekday, day: "numeric", month: "short", year: "numeric" });
}

/** Today's date and the time now, in the browser's local time, in the server's formats. */
function nowParts() {
    const d = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    return { today: `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`, now: `${pad(d.getHours())}:${pad(d.getMinutes())}` };
}

type When = "now" | "today" | "upcoming" | "past";

function whenOf(row: DutyRow, today: string, now: string): When {
    if (row.date < today) return "past";
    if (row.date > today) return "upcoming";
    if (time(row.end_time) < now) return "past";
    if (time(row.start_time) <= now) return "now";
    return "today";
}

export default function ExamDutiesPage() {
    const { can, isOwner } = usePermissions();
    const canSeeRoster = isOwner || can("view_examinations");
    const canManage = isOwner || can("manage_exam_allocation");

    return (
        <div className="max-w-5xl mx-auto space-y-8">
            <style jsx global>{`
                @media print {
                    @page { size: A4 landscape; margin: 12mm; }
                    nav, header, aside, .no-print { display: none !important; }
                }
            `}</style>

            {/* My Personal Duties Section */}
            <MyDuties />

            {/* School-Wide Duty Roster */}
            {canSeeRoster && <Roster canManage={canManage} />}
        </div>
    );
}

function DutyCards({ rows, attendance = true }: { rows: DutyRow[]; attendance?: boolean }) {
    // The hand-over action appears only while the school has script handover switched on.
    const handover = useHandoverStatus(attendance).data?.enabled ?? false;
    const [showPast, setShowPast] = useState(false);
    const [{ today, now }] = useState(nowParts);

    const sorted = [...rows].sort((a, b) => `${a.date}${a.start_time}`.localeCompare(`${b.date}${b.start_time}`));
    const current = sorted.filter((r) => whenOf(r, today, now) !== "past");
    const past = sorted.filter((r) => whenOf(r, today, now) === "past").reverse();
    const next = current[0];

    const card = (row: DutyRow) => {
        const when = whenOf(row, today, now);
        const live = when === "now" || when === "today";
        return (
            <div
                key={row.id}
                className={`rounded-2xl border p-4 shadow-2xs ${
                    when === "now"
                        ? "border-emerald-400 bg-emerald-50/50 ring-2 ring-emerald-500/20 dark:border-emerald-700 dark:bg-emerald-950/20"
                        : live
                          ? "border-sky-300 bg-sky-50/40 dark:border-sky-800 dark:bg-sky-950/20"
                          : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
                }`}
            >
                <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                            {when === "now" && (
                                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-2 py-0.5 text-[11px] font-bold text-white">
                                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" /> On now
                                </span>
                            )}
                            {when === "today" && (
                                <span className="rounded-full bg-sky-600 px-2 py-0.5 text-[11px] font-bold text-white">Today</span>
                            )}
                            <span className="text-sm font-bold text-slate-900 dark:text-white">{row.examination}</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-600 dark:text-slate-400">
                            <span className="inline-flex items-center gap-1.5">
                                <Calendar className="h-4 w-4 text-slate-400" /> {longDate(row.date)}
                            </span>
                            <span className="inline-flex items-center gap-1.5">
                                <Clock className="h-4 w-4 text-slate-400" /> {time(row.start_time)} – {time(row.end_time)}
                            </span>
                            <span className="inline-flex items-center gap-1.5 font-semibold text-slate-900 dark:text-white">
                                <DoorOpen className="h-4 w-4 text-slate-400" /> Room {row.room}
                            </span>
                        </div>
                    </div>
                    <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                            row.role === "chief"
                                ? "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300"
                                : "border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-300"
                        }`}
                    >
                        <ShieldCheck className="h-3 w-3" /> {roleLabel(row.role)}
                    </span>
                </div>

                {attendance && (
                    <div className="no-print mt-3 grid gap-2 border-t border-slate-200/70 pt-3 dark:border-slate-800 sm:grid-cols-3">
                        <Button asChild variant={live ? "default" : "outline"} className="h-10 justify-start gap-2 cursor-pointer">
                            <Link href={`/dashboard/examinations/hall-attendance?sitting=${row.sitting}&room=${row.room_id}`}>
                                <UserCheck className="h-4 w-4" />
                                <span>1. Take Attendance</span>
                            </Link>
                        </Button>
                        <Button asChild variant="outline" className="h-10 justify-start gap-2 cursor-pointer">
                            <Link href={`/dashboard/examinations/room-report?sitting=${row.sitting}&room=${row.room_id}`}>
                                <FileCheck2 className="h-4 w-4" />
                                <span>2. Room Report</span>
                            </Link>
                        </Button>
                        {handover && (
                            <Button asChild variant="outline" className="h-10 justify-start gap-2 cursor-pointer">
                                <Link href={`/dashboard/examinations/script-handover?sitting=${row.sitting}&room=${row.room_id}`}>
                                    <PackageCheck className="h-4 w-4" />
                                    <span>3. Hand Over Scripts</span>
                                </Link>
                            </Button>
                        )}
                    </div>
                )}
            </div>
        );
    };

    return (
        <div className="space-y-4">
            {next && (
                <p className="text-sm text-slate-600 dark:text-slate-400">
                    {current.length} upcoming {current.length === 1 ? "duty" : "duties"}. Next:{" "}
                    <span className="font-semibold text-slate-900 dark:text-white">
                        {longDate(next.date, "long")}, {time(next.start_time)}, Room {next.room}
                    </span>
                </p>
            )}
            {current.length === 0 && (
                <p className="rounded-xl border border-dashed border-slate-200 p-5 text-center text-sm text-slate-500 dark:border-slate-800">
                    No upcoming duties. Your past duties are below.
                </p>
            )}
            <div className="space-y-3">{current.map(card)}</div>

            {past.length > 0 && (
                <div className="space-y-3">
                    <button
                        type="button"
                        onClick={() => setShowPast((s) => !s)}
                        aria-expanded={showPast}
                        className="no-print inline-flex items-center gap-1 text-sm font-semibold text-sky-700 hover:underline cursor-pointer dark:text-sky-300"
                    >
                        {showPast ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                        {showPast ? "Hide" : "Show"} past duties ({past.length})
                    </button>
                    {showPast && <div className="space-y-3 opacity-90">{past.map(card)}</div>}
                </div>
            )}
        </div>
    );
}

function RosterTable({ rows }: { rows: DutyRow[] }) {
    return (
        <TableShell>
            <Table className="min-w-[750px]">
                <TableHeader>
                    <TableRow>
                        <TableHead className="pl-4 whitespace-nowrap">Staff Member</TableHead>
                        <TableHead className="whitespace-nowrap">Date</TableHead>
                        <TableHead className="whitespace-nowrap">Time</TableHead>
                        <TableHead className="whitespace-nowrap">Room</TableHead>
                        <TableHead className="whitespace-nowrap">Role</TableHead>
                    </TableRow>
                </TableHeader>
                <TableBody>
                    {rows.map((row, i) => {
                        const newDay = i === 0 || rows[i - 1].date !== row.date;
                        return (
                            <TableRow
                                key={row.id}
                                className={`hover:bg-slate-50/70 dark:hover:bg-slate-800/40 ${newDay && i > 0 ? "border-t-2 border-t-slate-200 dark:border-t-slate-700" : ""}`}
                            >
                                <TableCell className="font-semibold text-slate-900 dark:text-white pl-4 whitespace-nowrap">
                                    <div className="flex items-center gap-2">
                                        <div className="w-7 h-7 rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-[10px] font-bold text-slate-600 dark:text-slate-300">
                                            {row.staff ? row.staff.slice(0, 2).toUpperCase() : "??"}
                                        </div>
                                        <span>{row.staff}</span>
                                        <span className="text-xs text-slate-400 font-mono">{row.employee_id}</span>
                                    </div>
                                </TableCell>
                                <TableCell className="text-sm whitespace-nowrap">{newDay ? longDate(row.date) : <span className="text-slate-300 dark:text-slate-600">〃</span>}</TableCell>
                                <TableCell className="font-mono text-xs whitespace-nowrap">
                                    {time(row.start_time)} – {time(row.end_time)}
                                </TableCell>
                                <TableCell className="whitespace-nowrap">
                                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-200">
                                        <Building className="h-3 w-3 text-slate-500" />
                                        {row.room}
                                    </span>
                                </TableCell>
                                <TableCell className="whitespace-nowrap text-xs font-semibold">
                                    <span className={row.role === "chief" ? "text-sky-700 dark:text-sky-300" : "text-slate-600 dark:text-slate-400"}>
                                        {roleLabel(row.role)}
                                    </span>
                                </TableCell>
                            </TableRow>
                        );
                    })}
                </TableBody>
            </Table>
        </TableShell>
    );
}

function MyDuties() {
    const { data: duties = [], isLoading } = useMyDuties();

    return (
        <section className="space-y-4">
            <div className="no-print">
                <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2.5">
                    <div className="p-2 rounded-xl bg-sky-100 dark:bg-sky-950/70 text-sky-700 dark:text-sky-300">
                        <ShieldCheck className="h-5 w-5" />
                    </div>
                    My Exam Duties
                </h1>
                <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
                    For each duty: take attendance when the exam starts, file the room report at the end
                    {" "}and hand the answer scripts to the Exam Cell if your school asks for it.
                </p>
            </div>

            {isLoading ? (
                <LoadingState className="py-12" />
            ) : duties.length === 0 ? (
                <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-2xs flex items-center gap-4">
                    <div className="w-10 h-10 rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center shrink-0 text-slate-400">
                        <ShieldCheck className="h-5 w-5" />
                    </div>
                    <div>
                        <h4 className="font-semibold text-slate-900 dark:text-white text-sm">You have no exam duties</h4>
                        <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                            When the Exam Cell assigns you to a room, the duty will appear here.
                        </p>
                    </div>
                </div>
            ) : (
                <DutyCards rows={duties} attendance />
            )}
        </section>
    );
}

function Roster({ canManage }: { canManage: boolean }) {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    // Until someone picks one, the first examination is shown.
    const [picked, setExamination] = useState<string | null>(null);
    const examination = picked ?? examinations[0]?.id ?? "";
    const [search, setSearch] = useState("");
    const { data: rows = [], isLoading } = useDutyRoster(examination || undefined);

    const q = search.trim().toLowerCase();
    const shown = useMemo(
        () =>
            [...rows]
                .filter((r) => !q || r.staff.toLowerCase().includes(q) || r.employee_id.toLowerCase().includes(q) || r.room.toLowerCase().includes(q))
                .sort((a, b) => `${a.date}${a.start_time}${a.room}`.localeCompare(`${b.date}${b.start_time}${b.room}`)),
        [rows, q]
    );
    const staffCount = new Set(rows.map((r) => r.staff_id)).size;
    const sessionCount = new Set(rows.map((r) => r.sitting)).size;
    const examName = examinations.find((e) => e.id === examination)?.name;

    return (
        <section className="space-y-4 pt-4 border-t border-slate-200 dark:border-slate-800">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 no-print">
                <div>
                    <h2 className="text-lg font-bold text-slate-900 dark:text-white flex items-center gap-2">
                        <Building className="h-4 w-4 text-sky-600" />
                        School Duty Roster
                    </h2>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">Who is invigilating which room, for every exam session.</p>
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                    <select
                        aria-label="Examination duty roster filter"
                        className="h-9 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs sm:text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 cursor-pointer"
                        value={examination}
                        onChange={(e) => {
                            setExamination(e.target.value);
                            setSearch("");
                        }}
                    >
                        <option value="">Choose an examination</option>
                        {examinations.map((exam) => (
                            <option key={exam.id} value={exam.id}>
                                {exam.name}
                            </option>
                        ))}
                    </select>

                    <Button
                        variant="outline"
                        size="sm"
                        className="h-9 gap-1.5 cursor-pointer shrink-0 font-semibold"
                        disabled={rows.length === 0}
                        onClick={() => window.print()}
                    >
                        <Printer className="h-4 w-4" />
                        <span>Print Roster</span>
                    </Button>
                </div>
            </div>

            {!examination ? (
                <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-8 text-center text-sm text-slate-500 no-print">
                    Choose an examination to see its duty roster.
                </div>
            ) : isLoading ? (
                <LoadingState className="py-12" />
            ) : rows.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-10 text-center no-print">
                    <ShieldCheck className="h-8 w-8 text-slate-400 mx-auto mb-2" />
                    <h3 className="font-semibold text-slate-900 dark:text-white text-base">No invigilators assigned yet</h3>
                    <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 max-w-sm mx-auto">
                        Seat the students and assign invigilators for each session on the Exam Rooms page.
                    </p>
                    {canManage && (
                        <Button asChild size="sm" className="mt-4 gap-1.5">
                            <Link href="/dashboard/examinations/allocation">
                                <SlidersHorizontal className="h-3.5 w-3.5" />
                                <span>Go to Exam Rooms & Invigilators</span>
                            </Link>
                        </Button>
                    )}
                </div>
            ) : (
                <>
                    <h2 className="hidden text-lg font-bold print:block">{examName} — Invigilation Duty Roster</h2>
                    <div className="no-print flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                        <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-600 dark:text-slate-400">
                            <span className="inline-flex items-center gap-1.5"><ShieldCheck className="h-4 w-4 text-slate-400" /> {rows.length} duties</span>
                            <span className="inline-flex items-center gap-1.5"><Users className="h-4 w-4 text-slate-400" /> {staffCount} staff</span>
                            <span className="inline-flex items-center gap-1.5"><Clock className="h-4 w-4 text-slate-400" /> {sessionCount} sessions</span>
                        </div>
                        <div className="relative sm:w-64">
                            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                            <Input
                                value={search}
                                onChange={(e) => setSearch(e.target.value)}
                                placeholder="Find staff or room"
                                className="h-9 pl-8 text-sm"
                                aria-label="Find staff or room"
                            />
                        </div>
                    </div>
                    {shown.length === 0 ? (
                        <p className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-sm text-slate-500 dark:border-slate-800">
                            No duties match “{search}”.
                        </p>
                    ) : (
                        <RosterTable rows={shown} />
                    )}
                </>
            )}
        </section>
    );
}
