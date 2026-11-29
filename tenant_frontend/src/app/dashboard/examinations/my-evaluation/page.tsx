"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { ClipboardCheck, PenLine, Undo2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { newRequestKey } from "@/hooks/useScriptHandover";
import { useAcknowledgeScripts, useCancelReturn, useMyEvaluations, useReturnScripts } from "@/hooks/useEvaluation";
import { IssueList, scriptCounts as counts } from "@/components/examinations/EvaluationIssues";
import {
    acknowledgedProblem,
    EVALUATION_STATE_LABEL,
    openIssue,
    openReturn,
    RETURN_STATE_LABEL,
    totalOf,
    type EvaluationIssue,
    type EvaluationReturn,
    type MyEvaluation,
} from "@/types/Evaluation";
import { total, type ScriptCounts } from "@/types/ScriptHandover";

export default function MyEvaluationPage() {
    const mine = useMyEvaluations();
    const [acknowledging, setAcknowledging] = useState<{ item: MyEvaluation; issue: EvaluationIssue } | null>(null);
    const [returning, setReturning] = useState<MyEvaluation | null>(null);
    const [cancelling, setCancelling] = useState<{ item: MyEvaluation; ret: EvaluationReturn } | null>(null);

    if (mine.isLoading) return <LoadingState />;
    if (!mine.data?.length) {
        return <EmptyState title="No papers to evaluate" description="Papers the Exam Cell assigns to you appear here." />;
    }
    return (
        <div className="max-w-4xl mx-auto space-y-6">
            <PageHeader
                icon={<ClipboardCheck className="h-6 w-6" />}
                title="My Evaluation"
                description="Papers assigned to you: count and acknowledge the scripts, enter the marks, then return the scripts to the Exam Cell."
            />
            {mine.data.map((m) => {
                const ev = m.evaluation;
                const open = openIssue(ev);
                const ret = openReturn(ev);
                const holds = ev.holding ? totalOf(ev.holding) : 0;
                const waiting = ev.outstanding ? total(ev.outstanding) : 0;
                const marked = m.marking ? Math.min(m.marking.entered, m.marking.expected || m.marking.entered) : 0;
                return (
                    <div key={ev.id} className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                            <p className="font-medium">
                                {m.paper.subject} <span className="text-xs text-slate-400">{m.paper.section} · {m.paper.examination_name} · {m.paper.date}</span>
                            </p>
                            <Badge variant={ev.state === "issued" || ev.state === "returned" ? "info" : ev.state === "assigned" ? "neutral" : ev.state === "acknowledged" || ev.state === "received_back" ? "success" : "warning"}>
                                {EVALUATION_STATE_LABEL[ev.state]}
                            </Badge>
                        </div>
                        {ev.state === "assigned" && <p className="text-sm text-slate-500">The Exam Cell has not issued the scripts yet.</p>}
                        {ev.issues.length > 0 && (
                            <p className="text-sm text-slate-600 dark:text-slate-300">
                                In total: issued {counts(ev.issued_total)}; you counted {counts(ev.acknowledged_total)}
                            </p>
                        )}
                        {waiting > 0 && ev.state !== "assigned" && (
                            <p className="text-sm text-sky-700 dark:text-sky-400">
                                {waiting} more script(s) of this paper have reached the Exam Cell and are not yet issued to you.
                            </p>
                        )}
                        <IssueList issues={ev.issues} mine />

                        {/* C3: marking while the scripts are with you */}
                        {holds > 0 && m.marking && (
                            <div className="space-y-1.5 rounded-xl bg-slate-50 p-3 dark:bg-slate-950">
                                <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                                    <span className="font-semibold text-slate-800 dark:text-slate-200">
                                        Marking: {marked} of {m.marking.expected} students
                                    </span>
                                    <Button asChild size="sm" variant="outline" className="h-8 gap-1.5">
                                        <Link href={`/dashboard/examinations/marks?examination=${m.paper.examination}&schedule=${m.paper.id}`}>
                                            <PenLine className="h-3.5 w-3.5" /> Enter marks
                                        </Link>
                                    </Button>
                                </div>
                                <div className="h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800" aria-hidden>
                                    <div className="h-full rounded-full bg-emerald-500" style={{ width: `${m.marking.expected ? (marked / m.marking.expected) * 100 : 0}%` }} />
                                </div>
                                <p className="text-xs text-slate-500">You hold {counts(ev.holding)}. Return them to the Exam Cell when marking is done.</p>
                            </div>
                        )}

                        {ev.returns?.length > 0 && (
                            <ul className="space-y-1 text-sm">
                                {ev.returns.map((r) => (
                                    <li key={r.id} className={r.state === "cancelled" ? "text-slate-400 line-through" : "text-slate-600 dark:text-slate-300"}>
                                        Return {r.number}: {counts(r.counts)}
                                        {r.received ? ` · Exam Cell counted ${counts(r.received)}` : ""} · {RETURN_STATE_LABEL[r.state]}
                                    </li>
                                ))}
                            </ul>
                        )}
                        {ev.evaluator_login_changed && (
                            <p className="text-xs text-amber-700 dark:text-amber-400">Your login changed since you were assigned. Ask the Exam Cell to assign you again.</p>
                        )}
                        {open && !ev.evaluator_login_changed && (
                            <Button size="sm" onClick={() => setAcknowledging({ item: m, issue: open })}>
                                Count and acknowledge issue {open.number}
                            </Button>
                        )}
                        {!open && !ret && holds > 0 && !ev.evaluator_login_changed && (
                            <Button size="sm" variant={marked >= (m.marking?.expected ?? 0) ? "default" : "outline"} onClick={() => setReturning(m)} className="gap-1.5">
                                <Undo2 className="h-4 w-4" /> Return scripts to the Exam Cell
                            </Button>
                        )}
                        {ret && (
                            <div className="flex flex-wrap items-center gap-2">
                                <span className="text-sm text-sky-700 dark:text-sky-400">Return {ret.number} is waiting for the Exam Cell to count it.</span>
                                <Button size="sm" variant="ghost" onClick={() => setCancelling({ item: m, ret })}>
                                    Cancel return
                                </Button>
                            </div>
                        )}
                    </div>
                );
            })}
            {acknowledging && <AcknowledgeDialog item={acknowledging.item} issue={acknowledging.issue} onClose={() => setAcknowledging(null)} />}
            {returning && <ReturnDialog item={returning} onClose={() => setReturning(null)} />}
            {cancelling && <CancelReturnDialog item={cancelling.item} ret={cancelling.ret} onClose={() => setCancelling(null)} />}
        </div>
    );
}

function AcknowledgeDialog({ item, issue, onClose }: { item: MyEvaluation; issue: EvaluationIssue; onClose: () => void }) {
    const acknowledge = useAcknowledgeScripts();
    const key = useRef(newRequestKey());
    const issued = issue.counts;
    const [got, setGot] = useState<ScriptCounts>({ ...issued });
    const [note, setNote] = useState("");
    const problem = acknowledgedProblem(got, issued);
    const missing = problem ? 0 : total(issued) - total(got);
    const blocked = problem ?? (missing > 0 && !note.trim() ? "Explain what is missing." : null);
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>
                        Acknowledge {item.paper.subject} ({item.paper.section}), issue {issue.number}
                        {issue.kind === "supplementary" ? " (supplementary)" : ""}
                    </DialogTitle>
                    <DialogDescription>Enter what you actually counted. Anything missing is recorded as a discrepancy.</DialogDescription>
                </DialogHeader>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    {(["ordinary", "damaged", "malpractice"] as const).map((field) => (
                        <div key={field} className="grid gap-1">
                            <Label htmlFor={`a-${field}`} className="text-xs">
                                {field === "malpractice" ? "Seized for malpractice" : `${field[0].toUpperCase()}${field.slice(1)}`} (issued {issued[field]})
                            </Label>
                            <Input
                                id={`a-${field}`}
                                type="number"
                                inputMode="numeric"
                                min={0}
                                max={issued[field]}
                                step={1}
                                value={Number.isNaN(got[field]) ? "" : got[field]}
                                onChange={(e) => setGot((c) => ({ ...c, [field]: e.target.value === "" ? Number.NaN : Number(e.target.value) }))}
                            />
                        </div>
                    ))}
                </div>
                {missing > 0 && (
                    <div className="grid gap-1.5">
                        <p className="text-sm text-amber-700 dark:text-amber-400">{missing} script(s) fewer than issued.</p>
                        <Label htmlFor="ack-note">What is missing, and why?</Label>
                        <textarea
                            id="ack-note"
                            className="min-h-20 rounded-md border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                            maxLength={500}
                            value={note}
                            onChange={(e) => setNote(e.target.value)}
                        />
                    </div>
                )}
                <DialogFooter className="items-center">
                    {blocked && <span className="mr-auto text-xs text-slate-500">{blocked}</span>}
                    <Button variant="outline" onClick={onClose}>Close</Button>
                    <Button
                        disabled={acknowledge.isPending || !!blocked}
                        onClick={() =>
                            acknowledge.mutate(
                                { id: item.evaluation.id, issue: issue.id, version: item.evaluation.version, request_key: key.current, counts: got, note: note.trim() },
                                { onSuccess: onClose },
                            )
                        }
                    >
                        {acknowledge.isPending ? "Saving..." : missing > 0 ? "Acknowledge in part" : "Acknowledge"}
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}

function ReturnDialog({ item, onClose }: { item: MyEvaluation; onClose: () => void }) {
    const send = useReturnScripts();
    const key = useRef(newRequestKey());
    const held = item.evaluation.holding;
    const [got, setGot] = useState<ScriptCounts>({ ...held });
    const [note, setNote] = useState("");
    const problem = acknowledgedProblem(got, held)?.replace("than were issued", "than you hold") ?? null;
    const fewer = problem ? 0 : total(held) - total(got);
    const notMarked = item.marking ? Math.max(0, item.marking.expected - item.marking.entered) : 0;
    const blocked = problem ?? (total(got) === 0 ? "Return at least one script." : fewer > 0 && !note.trim() ? "Explain the difference." : null);
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>
                        Return {item.paper.subject} ({item.paper.section}) scripts
                    </DialogTitle>
                    <DialogDescription>
                        You hold {counts(held)}. Count what you hand back. After this you can no longer enter this paper&apos;s marks.
                    </DialogDescription>
                </DialogHeader>
                {notMarked > 0 && (
                    <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                        {notMarked} student(s) have no mark yet. You can still return the scripts; the subject teacher or the Exam Cell can finish the marks.
                    </p>
                )}
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    {(["ordinary", "damaged", "malpractice"] as const).map((field) => (
                        <div key={field} className="grid gap-1">
                            <Label htmlFor={`r-${field}`} className="text-xs">
                                {field === "malpractice" ? "Seized for malpractice" : `${field[0].toUpperCase()}${field.slice(1)}`} (you hold {held[field]})
                            </Label>
                            <Input
                                id={`r-${field}`}
                                type="number"
                                inputMode="numeric"
                                min={0}
                                max={held[field]}
                                step={1}
                                value={Number.isNaN(got[field]) ? "" : got[field]}
                                onChange={(e) => setGot((c) => ({ ...c, [field]: e.target.value === "" ? Number.NaN : Number(e.target.value) }))}
                            />
                        </div>
                    ))}
                </div>
                {fewer > 0 && (
                    <div className="grid gap-1.5">
                        <p className="text-sm text-amber-700 dark:text-amber-400">{fewer} script(s) fewer than you hold. This is recorded as a shortfall.</p>
                        <Label htmlFor="ret-note">Where are they?</Label>
                        <textarea
                            id="ret-note"
                            className="min-h-20 rounded-md border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                            maxLength={500}
                            value={note}
                            onChange={(e) => setNote(e.target.value)}
                        />
                    </div>
                )}
                <DialogFooter className="items-center">
                    {blocked && <span className="mr-auto text-xs text-slate-500">{blocked}</span>}
                    <Button variant="outline" onClick={onClose}>Close</Button>
                    <Button
                        disabled={send.isPending || !!blocked}
                        onClick={() =>
                            send.mutate(
                                { id: item.evaluation.id, version: item.evaluation.version, request_key: key.current, counts: got, note: note.trim() },
                                { onSuccess: onClose },
                            )
                        }
                    >
                        {send.isPending ? "Saving..." : "Return scripts"}
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}

function CancelReturnDialog({ item, ret, onClose }: { item: MyEvaluation; ret: EvaluationReturn; onClose: () => void }) {
    const cancel = useCancelReturn();
    const key = useRef(newRequestKey());
    const [reason, setReason] = useState("");
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>Cancel return {ret.number}?</DialogTitle>
                    <DialogDescription>The scripts count as yours again, and you can enter marks again. The Exam Cell has not received them yet.</DialogDescription>
                </DialogHeader>
                <div className="grid gap-1.5">
                    <Label htmlFor="cr-reason">Why?</Label>
                    <Input id="cr-reason" autoFocus maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
                </div>
                <DialogFooter>
                    <Button variant="outline" onClick={onClose}>Close</Button>
                    <Button
                        disabled={cancel.isPending || !reason.trim()}
                        onClick={() =>
                            cancel.mutate(
                                { id: item.evaluation.id, return: ret.id, version: item.evaluation.version, request_key: key.current, reason: reason.trim() },
                                { onSuccess: onClose },
                            )
                        }
                    >
                        Cancel the return
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
