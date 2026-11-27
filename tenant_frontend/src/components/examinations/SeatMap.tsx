"use client";

import { Fragment, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowLeftRight, Circle, MousePointerClick, Printer, Search, ShieldCheck, UserCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useMoveSeat } from "@/hooks/useExamAllocation";
import type { PlanInvigilator, PlanRoom, PlanSeat } from "@/types/ExamAllocation";

/** Seat colours, one per paper (class + subject). Text stays readable in light and dark. */
const PALETTE = [
    "bg-sky-500 border-sky-600 text-white",
    "bg-violet-500 border-violet-600 text-white",
    "bg-amber-400 border-amber-500 text-amber-950",
    "bg-emerald-500 border-emerald-600 text-white",
    "bg-rose-500 border-rose-600 text-white",
    "bg-teal-500 border-teal-600 text-white",
    "bg-orange-500 border-orange-600 text-white",
    "bg-indigo-500 border-indigo-600 text-white",
    "bg-lime-400 border-lime-500 text-lime-950",
    "bg-fuchsia-500 border-fuchsia-600 text-white",
];
const SWATCH = PALETTE.map((p) => p.split(" ")[0]);

const paperKey = (s: PlanSeat) => `${s.class} · ${s.subject}`;

/** Seats per row: two-seat benches, more across in bigger rooms. */
function columnsFor(capacity: number) {
    if (capacity <= 24) return 4;
    if (capacity <= 48) return 6;
    return 8;
}

type Picked = { seat: PlanSeat; roomId: string };

export function SeatMapBoard({
    sittingId,
    rooms,
    canManage,
    onSwap,
    onMoveElsewhere,
}: {
    sittingId: string;
    rooms: PlanRoom[];
    canManage: boolean;
    onSwap: (duty: PlanInvigilator) => void;
    /** Opens the dialog for moving a student to a room that has no seating yet. */
    onMoveElsewhere: (seat: PlanSeat, room: PlanRoom) => void;
}) {
    const move = useMoveSeat();
    const [roomId, setRoomId] = useState(rooms[0]?.room.id);
    const [picked, setPicked] = useState<Picked | null>(null);
    const [search, setSearch] = useState("");
    const entry = rooms.find((r) => r.room.id === roomId) ?? rooms[0];

    const papers = useMemo(() => {
        const keys: string[] = [];
        for (const r of rooms) for (const s of r.seats) if (!keys.includes(paperKey(s))) keys.push(paperKey(s));
        return keys;
    }, [rooms]);
    const colour = (s: PlanSeat) => PALETTE[papers.indexOf(paperKey(s)) % PALETTE.length];

    const q = search.trim().toLowerCase();
    const matches = (s: PlanSeat) => !!q && (s.student.toLowerCase().includes(q) || s.enrollment_id.toLowerCase().includes(q));
    const matchRooms = q ? rooms.filter((r) => r.seats.some(matches)) : [];

    const onSeat = (number: number, seat: PlanSeat | undefined) => {
        if (!canManage || move.isPending) return;
        if (!picked) {
            if (seat) setPicked({ seat, roomId: entry.room.id });
            return;
        }
        if (seat && seat.student_id === picked.seat.student_id) {
            setPicked(null);
            return;
        }
        move.mutate(
            { sitting: sittingId, student: picked.seat.student_id, room: entry.room.id, seat: number },
            { onSuccess: () => setPicked(null) }
        );
    };

    if (!entry) return null;
    const bySeat = new Map(entry.seats.map((s) => [s.seat, s]));
    const highest = Math.max(entry.room.capacity, ...entry.seats.map((s) => s.seat));
    const cols = columnsFor(highest);
    const rowsOfSeats: number[][] = [];
    for (let n = 1; n <= highest; n += cols) rowsOfSeats.push(Array.from({ length: Math.min(cols, highest - n + 1) }, (_, i) => n + i));
    const pickedRoom = picked ? rooms.find((r) => r.room.id === picked.roomId) : undefined;

    return (
        <div className="space-y-4">
            {/* Toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-sm font-semibold text-slate-900 dark:text-white">
                    {canManage && <span className="mr-1.5 text-sky-600">3.</span>}
                    Seating plan
                </h4>
                <div className="flex flex-wrap items-center gap-2">
                    <div className="relative">
                        <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                        <Input
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="Find a student"
                            className="h-8 w-48 pl-8 text-xs"
                            aria-label="Find a student"
                        />
                    </div>
                    <Button asChild variant="outline" size="sm" className="h-8 gap-1.5 cursor-pointer text-xs font-semibold">
                        <Link href={`/dashboard/examinations/allocation/${sittingId}/print`}>
                            <Printer className="h-3.5 w-3.5" />
                            <span>Print Room Sheets</span>
                        </Link>
                    </Button>
                </div>
            </div>

            {q && (
                <p className="text-xs text-slate-600 dark:text-slate-400">
                    {matchRooms.length === 0
                        ? `No student matches “${search}”.`
                        : `Found in ${matchRooms.map((r) => r.room.name).join(", ")}. Matching seats are outlined.`}
                </p>
            )}

            {/* Room tabs */}
            <div className="flex gap-2 overflow-x-auto pb-1" role="tablist" aria-label="Rooms">
                {rooms.map((r) => {
                    const active = r.room.id === entry.room.id;
                    const fill = r.room.capacity ? Math.min(100, (r.seats.length / r.room.capacity) * 100) : 0;
                    const hit = matchRooms.includes(r);
                    return (
                        <button
                            key={r.room.id}
                            type="button"
                            role="tab"
                            aria-selected={active}
                            onClick={() => setRoomId(r.room.id)}
                            className={`min-w-28 shrink-0 rounded-xl border px-3 py-2 text-left cursor-pointer transition-colors ${
                                active
                                    ? "border-sky-500 bg-sky-50 ring-2 ring-sky-500/20 dark:bg-sky-950/50"
                                    : "border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900"
                            } ${hit ? "outline-2 outline-offset-2 outline-amber-400" : ""}`}
                        >
                            <div className="flex items-center justify-between gap-2">
                                <span className="text-sm font-bold text-slate-900 dark:text-white">{r.room.name}</span>
                                {r.invigilators.length === 0 && <Circle className="h-2.5 w-2.5 fill-amber-400 text-amber-400" aria-label="No invigilator" />}
                            </div>
                            <div className="text-[11px] text-slate-500">
                                {r.seats.length}/{r.room.capacity} seats
                            </div>
                            <div className="mt-1 h-1 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                                <div className="h-full bg-sky-500" style={{ width: `${fill}%` }} />
                            </div>
                        </button>
                    );
                })}
            </div>

            {/* Move banner */}
            {canManage && (
                <div
                    className={`flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3 py-2 text-sm ${
                        picked
                            ? "border-sky-300 bg-sky-50 text-sky-900 dark:border-sky-800 dark:bg-sky-950/40 dark:text-sky-200"
                            : "border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400"
                    }`}
                    role="status"
                >
                    {picked ? (
                        <>
                            <span className="flex items-center gap-2">
                                <ArrowLeftRight className="h-4 w-4 shrink-0" />
                                <span>
                                    Moving <b>{picked.seat.student}</b> (seat {picked.seat.seat}, {pickedRoom?.room.name}). Tap an empty seat, or a taken seat
                                    to swap. You can switch rooms above.
                                </span>
                            </span>
                            <span className="flex gap-1.5">
                                {pickedRoom && (
                                    <Button size="sm" variant="outline" className="h-7 text-xs cursor-pointer" onClick={() => { onMoveElsewhere(picked.seat, pickedRoom); setPicked(null); }}>
                                        Other room…
                                    </Button>
                                )}
                                <Button size="sm" variant="ghost" className="h-7 gap-1 text-xs cursor-pointer" onClick={() => setPicked(null)}>
                                    <X className="h-3.5 w-3.5" /> Cancel
                                </Button>
                            </span>
                        </>
                    ) : (
                        <span className="flex items-center gap-2">
                            <MousePointerClick className="h-4 w-4 shrink-0" /> Tap a student&apos;s seat to move them.
                        </span>
                    )}
                </div>
            )}

            {/* Hall */}
            <div className="rounded-2xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1.5">
                        <div className="text-base font-bold text-slate-900 dark:text-white">
                            Room {entry.room.name}{" "}
                            <span className="text-xs font-normal text-slate-500">
                                {entry.seats.length} of {entry.room.capacity} seats used
                            </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5 text-xs">
                            {entry.invigilators.length === 0 ? (
                                <span className="text-amber-700 dark:text-amber-300">No invigilator yet{canManage ? " — use step 2 above." : "."}</span>
                            ) : (
                                entry.invigilators.map((duty) => (
                                    <span key={duty.id} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white py-0.5 pl-2 pr-0.5 dark:border-slate-700 dark:bg-slate-800">
                                        <ShieldCheck className="h-3.5 w-3.5 text-sky-600" />
                                        <span className="font-semibold text-slate-900 dark:text-white">{duty.name}</span>
                                        <span className="capitalize text-slate-500">{duty.role}</span>
                                        {canManage ? (
                                            <Button size="sm" variant="ghost" className="h-6 px-1.5 text-[11px] cursor-pointer" onClick={() => onSwap(duty)} aria-label={`Replace ${duty.name}`}>
                                                Replace
                                            </Button>
                                        ) : (
                                            <span className="pr-1.5" />
                                        )}
                                    </span>
                                ))
                            )}
                        </div>
                    </div>
                    {canManage && (
                        <Button asChild size="sm" variant="outline" className="h-8 text-xs font-semibold gap-1.5 cursor-pointer">
                            <Link href={`/dashboard/examinations/hall-attendance?sitting=${sittingId}&room=${entry.room.id}`}>
                                <UserCheck className="h-3.5 w-3.5" />
                                <span>Hall Attendance</span>
                            </Link>
                        </Button>
                    )}
                </div>

                <div className="overflow-x-auto">
                    <div className="mx-auto w-fit min-w-full space-y-2">
                        <div className="mx-auto w-3/4 rounded-b-3xl border-x border-b border-slate-300 bg-gradient-to-b from-slate-200 to-transparent py-1 text-center text-[11px] font-semibold uppercase tracking-[0.2em] text-slate-500 dark:border-slate-700 dark:from-slate-800">
                            Front · Board
                        </div>
                        <div className="pt-2 space-y-1.5">
                            {rowsOfSeats.map((row, ri) => (
                                <div key={ri} className="flex items-center justify-center gap-1.5">
                                    <span className="w-5 text-right text-[10px] font-semibold text-slate-400">{String.fromCharCode(65 + (ri % 26))}</span>
                                    {row.map((number, ci) => {
                                        const seat = bySeat.get(number);
                                        const isPicked = !!seat && picked?.seat.student_id === seat.student_id;
                                        const target = !!picked && !isPicked;
                                        const over = number > entry.room.capacity;
                                        return (
                                            <Fragment key={number}>
                                                {ci > 0 && ci % 2 === 0 && <span className="w-3 sm:w-5" aria-hidden />}
                                                <button
                                                    type="button"
                                                    onClick={() => onSeat(number, seat)}
                                                    disabled={!canManage || move.isPending || (!picked && !seat)}
                                                    title={seat ? `Seat ${number}: ${seat.student} (${seat.enrollment_id}), ${paperKey(seat)}` : `Seat ${number}: empty`}
                                                    aria-label={seat ? `Seat ${number}, ${seat.student}, ${paperKey(seat)}` : `Seat ${number}, empty`}
                                                    aria-pressed={isPicked}
                                                    className={`relative flex h-9 w-9 sm:h-10 sm:w-10 items-center justify-center rounded-t-lg rounded-b-sm border-2 text-[11px] font-bold transition-all ${
                                                        seat
                                                            ? colour(seat)
                                                            : "border-dashed border-slate-300 bg-white text-slate-400 dark:border-slate-700 dark:bg-slate-950"
                                                    } ${over ? "border-rose-500" : ""} ${
                                                        isPicked ? "scale-110 ring-4 ring-sky-400 ring-offset-2 dark:ring-offset-slate-900" : ""
                                                    } ${target ? "cursor-pointer hover:scale-110 hover:ring-2 hover:ring-sky-400" : seat && canManage ? "cursor-pointer hover:scale-105" : "cursor-default"} ${
                                                        seat && matches(seat) ? "outline-3 outline-offset-2 outline-amber-400 animate-pulse" : ""
                                                    } ${q && seat && !matches(seat) ? "opacity-30" : ""} disabled:cursor-default`}
                                                >
                                                    {number}
                                                </button>
                                            </Fragment>
                                        );
                                    })}
                                </div>
                            ))}
                        </div>
                    </div>
                </div>

                {/* Legend */}
                <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-slate-200 pt-3 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
                    {papers.map((p, i) => (
                        <span key={p} className="inline-flex items-center gap-1.5">
                            <span className={`h-3 w-3 rounded-sm ${SWATCH[i % SWATCH.length]}`} /> {p}
                        </span>
                    ))}
                    <span className="inline-flex items-center gap-1.5">
                        <span className="h-3 w-3 rounded-sm border-2 border-dashed border-slate-300 bg-white dark:border-slate-700 dark:bg-slate-950" /> Empty
                    </span>
                </div>
            </div>

            {/* Who sits where, for reading and screen readers */}
            <details className="rounded-xl border border-slate-200 bg-white p-3 text-xs dark:border-slate-800 dark:bg-slate-950">
                <summary className="cursor-pointer font-semibold text-slate-700 dark:text-slate-300">
                    List of students in Room {entry.room.name} ({entry.seats.length})
                </summary>
                <div className="mt-2 grid gap-1 md:grid-cols-2">
                    {[...entry.seats].sort((a, b) => a.seat - b.seat).map((s) => (
                        <div key={s.student_id} className="flex items-center gap-2 rounded p-1 hover:bg-slate-50 dark:hover:bg-slate-900">
                            <span className={`flex h-6 w-8 shrink-0 items-center justify-center rounded text-[11px] font-bold ${colour(s)}`}>{s.seat}</span>
                            <span className="min-w-0 truncate">
                                <b className="text-slate-900 dark:text-white">{s.student}</b> <span className="text-slate-500">{s.enrollment_id} · {paperKey(s)}</span>
                            </span>
                        </div>
                    ))}
                </div>
            </details>
        </div>
    );
}
