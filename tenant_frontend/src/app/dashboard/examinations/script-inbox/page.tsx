"use client";

import { useRef, useState, type ReactNode } from "react";
import { Inbox } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import {
    newRequestKey,
    useHandoverStatus,
    useHandoverSummary,
    useReceiveTransfer,
    useRefuseTransfer,
    useScriptBatches,
} from "@/hooks/useScriptHandover";
import {
    BATCH_STATE_LABEL,
    receivedProblem,
    total,
    type BatchState,
    type ScriptBatch,
    type ScriptCounts,
} from "@/types/ScriptHandover";

const time = (t: string) => t.slice(0, 5);
const when = (t: string | null) => (t ? new Date(t).toLocaleString() : "");
const counts = (c: ScriptCounts) => `${c.ordinary} ordinary, ${c.damaged} damaged, ${c.malpractice} seized`;
const STATE_BADGE: Record<BatchState, "neutral" | "info" | "warning" | "success" | "destructive"> = {
    prepared: "neutral",
    sent: "info",
    refused: "destructive",
    received: "success",
    partially_received: "warning",
};

export default function ScriptInboxPage() {
    const status = useHandoverStatus();
    const staff = !!status.data && (status.data.can_receive || status.data.can_manage || status.data.has_history);
    const pending = useScriptBatches({ state: "sent" }, staff);
    const all = useScriptBatches({}, staff);
    const summary = useHandoverSummary(undefined, staff);
    const [receiving, setReceiving] = useState<ScriptBatch | null>(null);
    const [refusing, setRefusing] = useState<ScriptBatch | null>(null);

    if (status.isLoading) return <LoadingState />;
    if (!status.data || (!status.data.enabled && !status.data.has_history)) {
        return <EmptyState title="Script handover is switched off" description="Turn it on under Examinations, Settings, to receive answer scripts from the rooms." />;
    }
    if (all.isError) {
        return <EmptyState title="You cannot open the Exam Cell inbox" description="Receiving answer scripts needs the Receive Answer Scripts permission." />;
    }
    const canReceive = status.data.enabled && (status.data.can_receive || status.data.can_manage);

    return (
        <div className="max-w-5xl mx-auto space-y-6">
            <PageHeader
                icon={<Inbox className="h-6 w-6" />}
                title="Exam Cell: Answer Scripts"
                description="Batches handed over by the room invigilators. Count each batch before you receive it; anything missing is recorded as a discrepancy."
            />
            {!status.data.enabled && (
                <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950/30 dark:text-amber-300">
                    Script handover is switched off. The records below are kept for reference and cannot be changed.
                </p>
            )}

            {summary.data && (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                    {[
                        ["Prepared", summary.data.prepared + summary.data.refused],
                        ["In transit", summary.data.in_transit],
                        ["Received", summary.data.received],
                        ["Partially received", summary.data.partially_received],
                        ["Open discrepancies", summary.data.open_discrepancies],
                    ].map(([label, value]) => (
                        <div key={label} className="rounded-2xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
                            <p className="text-xs text-slate-500">{label}</p>
                            <p className="text-2xl font-semibold">{value}</p>
                        </div>
                    ))}
                </div>
            )}

            <section className="space-y-3">
                <h2 className="text-base font-semibold">Waiting to be received</h2>
                {pending.isLoading ? (
                    <LoadingState className="py-6" />
                ) : !pending.data?.length ? (
                    <p className="text-sm text-slate-500">Nothing is on its way to the Exam Cell.</p>
                ) : (
                    pending.data.map((b) => (
                        <BatchCard key={b.id} batch={b}>
                            {canReceive && (
                                <div className="flex flex-wrap items-center gap-2">
                                    <Button size="sm" disabled={!!b.you_sent_it} onClick={() => setReceiving(b)}>Count and receive</Button>
                                    <Button size="sm" variant="outline" disabled={!!b.you_sent_it} onClick={() => setRefusing(b)}>Refuse</Button>
                                    {b.you_sent_it && <span className="text-xs text-slate-500">You sent this batch, so someone else must receive it.</span>}
                                </div>
                            )}
                        </BatchCard>
                    ))
                )}
            </section>

            <section className="space-y-3">
                <h2 className="text-base font-semibold">All batches</h2>
                {all.isLoading ? (
                    <LoadingState className="py-6" />
                ) : !all.data?.length ? (
                    <p className="text-sm text-slate-500">No batches yet.</p>
                ) : (
                    all.data.filter((b) => b.state !== "sent").map((b) => <BatchCard key={b.id} batch={b} />)
                )}
            </section>

            {receiving && <ReceiveDialog batch={receiving} onClose={() => setReceiving(null)} />}
            {refusing && <RefuseDialog batch={refusing} onClose={() => setRefusing(null)} />}
        </div>
    );
}

function BatchCard({ batch, children }: { batch: ScriptBatch; children?: ReactNode }) {
    const t = batch.open_transfer ?? batch.last_transfer;
    return (
        <div className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-medium">
                    Room {batch.room.name} <span className="text-xs text-slate-400">{batch.examination.name}, {batch.sitting.date} {time(batch.sitting.start_time)}</span>
                </p>
                <Badge variant={STATE_BADGE[batch.state]}>{BATCH_STATE_LABEL[batch.state]}</Badge>
            </div>
            {t && (
                <p className="text-xs text-slate-500">
                    Sent by {t.sent_by} at {when(t.sent_at)}
                    {t.received_by ? `; received by ${t.received_by} at ${when(t.received_at)}` : ""}
                    {t.refusal_reason ? `; refused: ${t.refusal_reason}` : ""}
                </p>
            )}
            <ul className="text-sm text-slate-600 dark:text-slate-300">
                {batch.lines.map((l) => (
                    <li key={l.id}>
                        {l.subject} ({l.class}): {l.expected} expected, sent {counts(l.declared)}
                        {l.received ? `; received ${counts(l.received)}` : ""}
                    </li>
                ))}
            </ul>
            {!!batch.open_discrepancies && <p className="text-xs text-amber-700 dark:text-amber-400">{batch.open_discrepancies} open discrepancy record(s)</p>}
            {children}
        </div>
    );
}

function ReceiveDialog({ batch, onClose }: { batch: ScriptBatch; onClose: () => void }) {
    const receive = useReceiveTransfer();
    const key = useRef(newRequestKey());
    const [got, setGot] = useState<Record<string, ScriptCounts>>(() => Object.fromEntries(batch.lines.map((l) => [l.schedule, { ...l.declared }])));
    const [note, setNote] = useState("");
    const problems = batch.lines.map((l) => receivedProblem(got[l.schedule], l.declared));
    const missing = batch.lines.reduce((n, l) => n + (total(l.declared) - total(got[l.schedule])), 0);
    const blocked = problems.some(Boolean) ? "Fix the counts marked in red." : missing > 0 && !note.trim() ? "Explain what is missing." : null;
    const set = (schedule: string, field: keyof ScriptCounts, value: string) =>
        setGot((c) => ({ ...c, [schedule]: { ...c[schedule], [field]: value === "" ? Number.NaN : Number(value) } }));

    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent className="max-w-2xl">
                <DialogHeader>
                    <DialogTitle>Receive Room {batch.room.name}</DialogTitle>
                    <DialogDescription>Enter what you actually counted. You are recorded as the receiver.</DialogDescription>
                </DialogHeader>
                <div className="space-y-4">
                    {batch.lines.map((l, i) => (
                        <div key={l.id} className="space-y-2">
                            <p className="text-sm font-medium">{l.subject} ({l.class}): sent {counts(l.declared)}</p>
                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                                {(["ordinary", "damaged", "malpractice"] as const).map((field) => (
                                    <div key={field} className="grid gap-1">
                                        <Label htmlFor={`r-${l.id}-${field}`} className="text-xs">
                                            {field === "malpractice" ? "Seized for malpractice" : `${field[0].toUpperCase()}${field.slice(1)}`} (sent {l.declared[field]})
                                        </Label>
                                        <Input
                                            id={`r-${l.id}-${field}`}
                                            type="number"
                                            inputMode="numeric"
                                            min={0}
                                            max={l.declared[field]}
                                            step={1}
                                            value={Number.isNaN(got[l.schedule][field]) ? "" : got[l.schedule][field]}
                                            onChange={(e) => set(l.schedule, field, e.target.value)}
                                        />
                                    </div>
                                ))}
                            </div>
                            {problems[i] && <p className="text-xs text-rose-600 dark:text-rose-400">{problems[i]}</p>}
                        </div>
                    ))}
                    {missing > 0 && (
                        <div className="grid gap-1.5">
                            <p className="text-sm text-amber-700 dark:text-amber-400">{missing} script(s) fewer than sent. They will be recorded as missing.</p>
                            <Label htmlFor="receipt-note">What is missing, and why?</Label>
                            <textarea
                                id="receipt-note"
                                className="min-h-20 rounded-md border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                                maxLength={500}
                                value={note}
                                onChange={(e) => setNote(e.target.value)}
                            />
                        </div>
                    )}
                </div>
                <DialogFooter className="items-center">
                    {blocked && <span className="mr-auto text-xs text-slate-500">{blocked}</span>}
                    <Button variant="outline" onClick={onClose}>Close</Button>
                    <Button
                        disabled={receive.isPending || !!blocked || !batch.open_transfer}
                        onClick={() =>
                            batch.open_transfer &&
                            receive.mutate(
                                {
                                    transfer: batch.open_transfer.id,
                                    version: batch.version,
                                    request_key: key.current,
                                    lines: batch.lines.map((l) => ({ schedule: l.schedule, ...got[l.schedule] })),
                                    note: note.trim(),
                                },
                                { onSuccess: onClose },
                            )
                        }
                    >
                        {receive.isPending ? "Saving..." : missing > 0 ? "Receive in part" : "Receive"}
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}

function RefuseDialog({ batch, onClose }: { batch: ScriptBatch; onClose: () => void }) {
    const refuse = useRefuseTransfer();
    const key = useRef(newRequestKey());
    const [reason, setReason] = useState("");
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>Refuse Room {batch.room.name}?</DialogTitle>
                    <DialogDescription>The batch goes back to the invigilator, who can correct it and send it again. The refusal is kept in its history.</DialogDescription>
                </DialogHeader>
                <Label htmlFor="refuse-reason">Reason</Label>
                <textarea
                    id="refuse-reason"
                    className="min-h-20 rounded-md border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                    maxLength={500}
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                />
                <DialogFooter>
                    <Button variant="outline" onClick={onClose}>Close</Button>
                    <Button
                        variant="destructive"
                        disabled={refuse.isPending || !reason.trim() || !batch.open_transfer}
                        onClick={() =>
                            batch.open_transfer &&
                            refuse.mutate(
                                { transfer: batch.open_transfer.id, version: batch.version, request_key: key.current, reason: reason.trim() },
                                { onSuccess: onClose },
                            )
                        }
                    >
                        Refuse batch
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
