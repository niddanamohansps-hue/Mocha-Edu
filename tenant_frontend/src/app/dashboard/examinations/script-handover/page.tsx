"use client";

import { Suspense, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { PackageCheck, Send, Undo2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import {
    newRequestKey,
    useBatchHistory,
    useCancelTransfer,
    useHandoverStatus,
    usePrepareBatch,
    useRoomHandover,
    useSendBatch,
} from "@/hooks/useScriptHandover";
import {
    BATCH_STATE_LABEL,
    declaredProblem,
    total,
    type BatchState,
    type DraftLine,
    type RoomHandover,
    type ScriptCounts,
} from "@/types/ScriptHandover";

const time = (t: string) => t.slice(0, 5);
const when = (t: string | null) => (t ? new Date(t).toLocaleString() : "");
const STATE_BADGE: Record<BatchState, "neutral" | "info" | "warning" | "success" | "destructive"> = {
    prepared: "neutral",
    sent: "info",
    refused: "destructive",
    received: "success",
    partially_received: "warning",
};

export default function ScriptHandoverPage() {
    return (
        <Suspense fallback={<LoadingState />}>
            <ScriptHandoverContent />
        </Suspense>
    );
}

function ScriptHandoverContent() {
    const params = useSearchParams();
    const sitting = params.get("sitting");
    const room = params.get("room");
    const { data, isLoading, isError } = useRoomHandover(sitting, room);

    if (!sitting || !room) {
        return <EmptyState title="Open this from your duty" description="Choose your duty on the Exam Duties page, then press Hand over scripts." />;
    }
    if (isLoading) return <LoadingState />;
    if (isError || !data) {
        return <EmptyState title="You cannot hand over scripts here" description="Scripts are handed over by the invigilators on duty in the room." />;
    }
    if (!data.enabled && !data.batch) {
        return <EmptyState title="Script handover is switched off" description="Your school has not turned on answer-script handover. Ask the examination coordinator." />;
    }
    return <Handover key={`${sitting}-${room}-${data.batch?.version ?? 0}`} data={data} />;
}

function Handover({ data }: { data: RoomHandover }) {
    const batch = data.batch;
    const editable = data.enabled && data.may_hand_over && (!batch || batch.state === "prepared" || batch.state === "refused");
    const lines: (DraftLine & { declared: ScriptCounts })[] = data.draft.map((d) => {
        const saved = batch?.lines.find((l) => l.schedule === d.schedule);
        return { ...d, declared: saved ? saved.declared : { ordinary: d.expected, damaged: 0, malpractice: 0 } };
    });
    const [counts, setCounts] = useState<Record<string, ScriptCounts>>(() => Object.fromEntries(lines.map((l) => [l.schedule, l.declared])));
    const [note, setNote] = useState(batch?.shortfall_note ?? "");
    const [confirmSend, setConfirmSend] = useState(false);
    const [cancelOpen, setCancelOpen] = useState(false);
    const [reason, setReason] = useState("");
    const prepare = usePrepareBatch();
    const send = useSendBatch();
    const cancel = useCancelTransfer();
    const { data: status } = useHandoverStatus();
    // One key per action, kept while that action is retried, so a double click is recorded once.
    const keys = useRef({ prepare: newRequestKey(), send: newRequestKey(), cancel: newRequestKey() });

    const problems = lines.map((l) => declaredProblem(counts[l.schedule], l.expected));
    const short = lines.some((l) => total(counts[l.schedule]) < l.expected);
    const dirty =
        !batch ||
        note.trim() !== batch.shortfall_note ||
        lines.some((l) => {
            const c = counts[l.schedule];
            return c.ordinary !== l.declared.ordinary || c.damaged !== l.declared.damaged || c.malpractice !== l.declared.malpractice;
        });
    const blocked = problems.some(Boolean) ? "Fix the counts marked in red." : short && !note.trim() ? "Say why fewer scripts are handed over than expected." : null;

    const setCount = (schedule: string, field: keyof ScriptCounts, value: string) =>
        setCounts((c) => ({ ...c, [schedule]: { ...c[schedule], [field]: value === "" ? Number.NaN : Number(value) } }));

    const save = () =>
        prepare.mutate(
            {
                sitting: data.sitting.id,
                room: data.room.id,
                lines: lines.map((l) => ({ schedule: l.schedule, ...counts[l.schedule] })),
                shortfall_note: note.trim(),
                ...(batch ? { version: batch.version } : {}),
                request_key: keys.current.prepare,
            },
            { onSuccess: () => { keys.current.prepare = newRequestKey(); } },
        );

    const sendWhy = !batch ? "Save the counts first." : dirty ? "Save your changes before sending." : null;

    return (
        <div className="max-w-3xl mx-auto space-y-6">
            <PageHeader
                icon={<PackageCheck className="h-6 w-6" />}
                title={`Room ${data.room.name}: Hand Over Scripts`}
                description={`${data.sitting.examination}, ${data.sitting.date}, ${time(data.sitting.start_time)} to ${time(data.sitting.end_time)}. Count each paper's answer scripts and hand them to the Exam Cell.`}
            />

            {batch && (
                <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4 text-sm dark:border-slate-800 dark:bg-slate-900">
                    <Badge variant={STATE_BADGE[batch.state]}>{BATCH_STATE_LABEL[batch.state]}</Badge>
                    <span className="text-slate-600 dark:text-slate-300">
                        With {batch.holder.kind === "exam_cell" ? "the Exam Cell" : "the invigilator"}
                        {batch.holder.name ? ` (${batch.holder.name})` : ""}
                    </span>
                    {batch.open_transfer && (
                        <span className="text-slate-500">Sent by {batch.open_transfer.sent_by} at {when(batch.open_transfer.sent_at)}</span>
                    )}
                    {batch.state === "refused" && batch.last_transfer?.refusal_reason && (
                        <p className="w-full text-rose-700 dark:text-rose-400">
                            Refused by {batch.last_transfer.closed_by}: {batch.last_transfer.refusal_reason}. Correct the counts and send again.
                        </p>
                    )}
                    {!data.enabled && <p className="w-full text-amber-700 dark:text-amber-400">Script handover has been switched off. This record is kept, but it can no longer be changed.</p>}
                </div>
            )}

            <div className="space-y-3">
                {lines.map((l, i) => {
                    const c = counts[l.schedule];
                    const received = batch?.lines.find((x) => x.schedule === l.schedule)?.received;
                    return (
                        <div key={l.schedule} className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                            <div className="flex flex-wrap items-baseline justify-between gap-2">
                                <p className="font-medium">{l.subject} <span className="text-xs text-slate-400">{l.class}</span></p>
                                <p className="text-sm text-slate-500">
                                    {l.expected} expected{Number.isFinite(total(c)) ? `, ${total(c)} handed over` : ""}
                                    {l.malpractice_cases > 0 ? ` · ${l.malpractice_cases} malpractice case(s) reported` : ""}
                                </p>
                            </div>
                            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                                {(["ordinary", "damaged", "malpractice"] as const).map((field) => (
                                    <div key={field} className="grid gap-1">
                                        <Label htmlFor={`${l.schedule}-${field}`} className="text-xs">
                                            {field === "ordinary" ? "Ordinary scripts" : field === "damaged" ? "Damaged scripts" : "Seized for malpractice"}
                                        </Label>
                                        <Input
                                            id={`${l.schedule}-${field}`}
                                            type="number"
                                            inputMode="numeric"
                                            min={0}
                                            step={1}
                                            disabled={!editable}
                                            value={Number.isNaN(c[field]) ? "" : c[field]}
                                            onChange={(e) => setCount(l.schedule, field, e.target.value)}
                                        />
                                    </div>
                                ))}
                            </div>
                            {problems[i] && <p className="mt-2 text-xs text-rose-600 dark:text-rose-400">{problems[i]}</p>}
                            {received && (
                                <p className="mt-2 text-xs text-slate-500">
                                    Received: {received.ordinary} ordinary, {received.damaged} damaged, {received.malpractice} seized.
                                </p>
                            )}
                        </div>
                    );
                })}
            </div>

            {(short || note) && (
                <div className="grid gap-1.5">
                    <Label htmlFor="shortfall-note">Why are fewer scripts handed over than expected?</Label>
                    <textarea
                        id="shortfall-note"
                        className="min-h-20 rounded-md border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                        maxLength={500}
                        disabled={!editable}
                        value={note}
                        onChange={(e) => setNote(e.target.value)}
                    />
                </div>
            )}

            {editable ? (
                <div className="flex flex-wrap items-center gap-3">
                    <Button variant="outline" disabled={prepare.isPending || !!blocked || !dirty} onClick={save}>
                        {prepare.isPending ? "Saving..." : batch ? "Save changes" : "Save counts"}
                    </Button>
                    <Button disabled={send.isPending || !!sendWhy} onClick={() => setConfirmSend(true)} className="gap-1.5">
                        <Send className="h-4 w-4" /> Send to Exam Cell
                    </Button>
                    {(blocked || sendWhy) && <span className="text-xs text-slate-500">{blocked ?? sendWhy}</span>}
                </div>
            ) : (
                batch?.state === "sent" && (
                    <div className="flex flex-wrap items-center gap-3">
                        <p className="text-sm text-slate-500">The counts cannot be changed while the scripts are on their way to the Exam Cell.</p>
                        {data.enabled && (batch.you_sent_it || status?.can_manage) && (
                            <Button variant="outline" className="gap-1.5" onClick={() => setCancelOpen(true)}>
                                <Undo2 className="h-4 w-4" /> Cancel transfer
                            </Button>
                        )}
                    </div>
                )
            )}

            {batch && <History batchId={batch.id} />}

            <ConfirmationDialog
                open={confirmSend}
                onOpenChange={setConfirmSend}
                title="Send these scripts to the Exam Cell?"
                description="The counts are fixed once sent, and the room report can no longer be changed. Someone other than you must receive them."
                confirmLabel="Send"
                isLoading={send.isPending}
                onConfirm={() =>
                    batch &&
                    send.mutate(
                        { id: batch.id, version: batch.version, request_key: keys.current.send },
                        { onSuccess: () => { keys.current.send = newRequestKey(); setConfirmSend(false); } },
                    )
                }
            />

            <Dialog open={cancelOpen} onOpenChange={setCancelOpen}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Cancel this transfer?</DialogTitle>
                        <DialogDescription>Only before the Exam Cell receives the scripts. They come back to you and can be sent again.</DialogDescription>
                    </DialogHeader>
                    <Label htmlFor="cancel-reason">Reason</Label>
                    <textarea
                        id="cancel-reason"
                        className="min-h-20 rounded-md border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                        maxLength={500}
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                    />
                    <DialogFooter>
                        <Button variant="outline" onClick={() => setCancelOpen(false)}>Keep it</Button>
                        <Button
                            variant="destructive"
                            disabled={cancel.isPending || !reason.trim() || !batch?.open_transfer}
                            onClick={() =>
                                batch?.open_transfer &&
                                cancel.mutate(
                                    { transfer: batch.open_transfer.id, version: batch.version, request_key: keys.current.cancel, reason: reason.trim() },
                                    { onSuccess: () => { keys.current.cancel = newRequestKey(); setCancelOpen(false); } },
                                )
                            }
                        >
                            Cancel transfer
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </div>
    );
}

function History({ batchId }: { batchId: string }) {
    const { data } = useBatchHistory(batchId);
    if (!data?.length) return null;
    return (
        <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <p className="mb-2 text-sm font-semibold">History</p>
            <ol className="space-y-1.5 text-sm">
                {data.map((e) => (
                    <li key={e.id} className="text-slate-600 dark:text-slate-300">
                        <span className="font-mono text-xs text-slate-400">{when(e.at)}</span>{" "}
                        {e.actor}: {e.action.split("_").join(" ")}
                        {e.note ? ` - ${e.note}` : ""}
                    </li>
                ))}
            </ol>
        </div>
    );
}
