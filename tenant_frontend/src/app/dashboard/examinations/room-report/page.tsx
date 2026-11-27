"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertTriangle, ArrowLeft, CheckCircle2, FileCheck2, Lock, Minus, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { useRoomReport, useSubmitRoomReport } from "@/hooks/useExamAllocation";
import type { RoomReport } from "@/types/ExamAllocation";

/** Common incidents, offered as one-tap additions to the notes. */
const QUICK_INCIDENTS = [
    "A student felt unwell.",
    "A mobile phone was found.",
    "A student was caught copying.",
    "A question paper was misprinted.",
    "Extra answer sheets were issued.",
];

export default function RoomReportPage() {
    return (
        <Suspense fallback={<LoadingState />}>
            <RoomReportContent />
        </Suspense>
    );
}

function RoomReportContent() {
    const params = useSearchParams();
    const sitting = params.get("sitting");
    const room = params.get("room");
    const { data, isLoading, isError } = useRoomReport(sitting, room);
    if (!sitting || !room) {
        return <EmptyState title="Open this from your duty" description="Choose your duty on the Exam Duties page, then press Room report." />;
    }
    if (isLoading) return <LoadingState />;
    if (isError || !data) {
        return <EmptyState title="You cannot report for this room" description="The report is made by the invigilators on duty in the room." />;
    }
    return <Form key={`${sitting}-${room}`} sitting={sitting} room={room} data={data} />;
}

function Form({ sitting, room, data }: { sitting: string; room: string; data: RoomReport }) {
    const submit = useSubmitRoomReport();
    const router = useRouter();
    const [scripts, setScripts] = useState(data.scripts_collected === null ? "" : String(data.scripts_collected));
    const [incidents, setIncidents] = useState(data.incidents);
    const [confirmMismatch, setConfirmMismatch] = useState(false);
    const n = scripts === "" ? null : Number(scripts);
    const valid = n !== null && !Number.isNaN(n) && Number.isInteger(n) && n >= 0;
    const difference = n === null || Number.isNaN(n) ? null : n - data.expected;
    // Once this room's scripts are sent to the Exam Cell the report is the record they were counted against.
    const frozen = !!data.frozen_by_handover;
    const lateNote = data.late ? ` (${data.late} arrived late and are counted as present)` : "";

    const step = (by: number) => setScripts(String(Math.max(0, (valid ? (n as number) : 0) + by)));
    const addIncident = (text: string) => setIncidents((cur) => (cur.trim() ? `${cur.trim()}\n${text}` : text));
    const send = () =>
        submit.mutate({ sitting, room, scripts_collected: n as number, incidents }, { onSettled: () => setConfirmMismatch(false) });

    return (
        <div className="max-w-xl mx-auto space-y-5">
            <button
                type="button"
                onClick={() => router.back()}
                className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-sky-700 cursor-pointer dark:hover:text-sky-300"
            >
                <ArrowLeft className="h-4 w-4" /> Back
            </button>
            <PageHeader
                title="Examination Room Report"
                description="Count the answer scripts you collected and note anything that happened in the room."
                icon={<FileCheck2 className="w-5 h-5 text-sky-600 dark:text-sky-400" />}
            />

            {/* Status */}
            {frozen ? (
                <div role="status" className="flex gap-3 rounded-xl border border-sky-200 bg-sky-50 p-4 text-sm text-sky-800 dark:border-sky-900 dark:bg-sky-950/30 dark:text-sky-300">
                    <Lock className="h-5 w-5 shrink-0" />
                    <p>
                        This room&apos;s answer scripts have been handed over to the Exam Cell, so this report is frozen and can no longer be changed.
                        It opens again only if the sender cancels the transfer, or the Exam Cell refuses it and the counts are corrected.
                    </p>
                </div>
            ) : data.submitted ? (
                <p className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-300">
                    <CheckCircle2 className="h-4 w-4 shrink-0" /> Submitted by {data.submitted_by}. You can still correct it.
                </p>
            ) : (
                <p className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">
                    <AlertTriangle className="h-4 w-4 shrink-0" /> Not submitted yet.
                </p>
            )}

            {/* Expected scripts */}
            <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <div className="grid grid-cols-3 items-center gap-2 text-center">
                    <div>
                        <div className="text-2xl font-bold text-slate-900 dark:text-white">{data.seated}</div>
                        <div className="text-xs text-slate-500">Seated</div>
                    </div>
                    <div>
                        <div className="text-2xl font-bold text-rose-600 dark:text-rose-400">− {data.absent}</div>
                        <div className="text-xs text-slate-500">Absent</div>
                    </div>
                    <div className="rounded-xl bg-sky-50 py-2 dark:bg-sky-950/40">
                        <div className="text-2xl font-bold text-sky-700 dark:text-sky-300">{data.expected}</div>
                        <div className="text-xs font-semibold text-sky-700 dark:text-sky-300">Scripts expected</div>
                    </div>
                </div>
                {lateNote && <p className="mt-3 text-center text-xs text-slate-500">{data.seated - data.absent} students wrote the paper{lateNote}.</p>}
            </div>

            {/* Count */}
            <div className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <Label htmlFor="scripts" className="text-sm font-semibold">Answer scripts collected</Label>
                <div className="flex items-center gap-2">
                    <Button type="button" variant="outline" size="icon" className="h-11 w-11" disabled={frozen || !valid || n === 0} onClick={() => step(-1)} aria-label="One fewer">
                        <Minus className="h-4 w-4" />
                    </Button>
                    <Input
                        id="scripts"
                        type="number"
                        inputMode="numeric"
                        min={0}
                        className="h-11 w-28 text-center text-lg font-bold"
                        disabled={frozen}
                        value={scripts}
                        onChange={(e) => setScripts(e.target.value)}
                        placeholder="0"
                    />
                    <Button type="button" variant="outline" size="icon" className="h-11 w-11" disabled={frozen} onClick={() => step(1)} aria-label="One more">
                        <Plus className="h-4 w-4" />
                    </Button>
                </div>
                {n !== null && !valid && <p className="text-sm text-rose-600">Enter a whole number, 0 or more.</p>}
                {valid && difference === 0 && (
                    <p className="flex items-center gap-1.5 text-sm text-emerald-700 dark:text-emerald-400">
                        <CheckCircle2 className="h-4 w-4" /> Matches the expected count.
                    </p>
                )}
                {valid && difference !== null && difference !== 0 && (
                    <p className="flex items-center gap-1.5 text-sm text-amber-700 dark:text-amber-400">
                        <AlertTriangle className="h-4 w-4" />
                        {difference < 0 ? `${-difference} fewer` : `${difference} more`} than expected. Please count again, and explain below if it is still different.
                    </p>
                )}
            </div>

            {/* Incidents */}
            <div className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <Label htmlFor="incidents" className="text-sm font-semibold">
                    Incidents <span className="font-normal text-slate-500">(optional)</span>
                </Label>
                {!frozen && (
                    <div className="flex flex-wrap gap-1.5">
                        {QUICK_INCIDENTS.map((text) => (
                            <button
                                key={text}
                                type="button"
                                onClick={() => addIncident(text)}
                                className="rounded-full border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50 cursor-pointer dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
                            >
                                + {text.replace(/\.$/, "")}
                            </button>
                        ))}
                    </div>
                )}
                <textarea
                    id="incidents"
                    className="min-h-28 w-full rounded-md border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                    placeholder="Anything that went wrong: a student unwell, a torn paper, a phone found..."
                    disabled={frozen}
                    value={incidents}
                    onChange={(e) => setIncidents(e.target.value)}
                />
                <p className="text-xs text-slate-500">Write the student&apos;s name or seat number where it helps.</p>
            </div>

            <Button
                className="h-11 w-full text-base"
                disabled={frozen || submit.isPending || n === null || Number.isNaN(n) || !valid}
                onClick={() => (difference ? setConfirmMismatch(true) : send())}
            >
                {submit.isPending ? "Saving..." : data.submitted ? "Update report" : "Submit report"}
            </Button>

            <ConfirmationDialog
                open={confirmMismatch}
                onOpenChange={setConfirmMismatch}
                title="The count does not match"
                description={
                    difference !== null && difference < 0
                        ? `You collected ${-difference} fewer scripts than expected (${n} of ${data.expected}). Submit anyway?${incidents.trim() ? "" : " Consider explaining why under Incidents."}`
                        : `You collected ${difference} more scripts than expected (${n} of ${data.expected}). Submit anyway?${incidents.trim() ? "" : " Consider explaining why under Incidents."}`
                }
                confirmLabel="Submit anyway"
                isLoading={submit.isPending}
                onConfirm={send}
            />
        </div>
    );
}
