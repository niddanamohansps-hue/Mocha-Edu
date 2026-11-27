"use client";

import { useRef, useState } from "react";
import { ClipboardCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { newRequestKey } from "@/hooks/useScriptHandover";
import { useAcknowledgeScripts, useMyEvaluations } from "@/hooks/useEvaluation";
import { IssueList, scriptCounts as counts } from "@/components/examinations/EvaluationIssues";
import { acknowledgedProblem, EVALUATION_STATE_LABEL, openIssue, type EvaluationIssue, type MyEvaluation } from "@/types/Evaluation";
import { total, type ScriptCounts } from "@/types/ScriptHandover";

export default function MyEvaluationPage() {
    const mine = useMyEvaluations();
    const [acknowledging, setAcknowledging] = useState<{ item: MyEvaluation; issue: EvaluationIssue } | null>(null);

    if (mine.isLoading) return <LoadingState />;
    if (!mine.data?.length) {
        return <EmptyState title="No papers to evaluate" description="Papers the Exam Cell assigns to you appear here." />;
    }
    return (
        <div className="max-w-4xl mx-auto space-y-6">
            <PageHeader
                icon={<ClipboardCheck className="h-6 w-6" />}
                title="My Evaluation"
                description="Answer scripts assigned to you. Count the scripts when you receive them from the Exam Cell and acknowledge them here."
            />
            {mine.data.map((m) => {
                const ev = m.evaluation;
                const open = openIssue(ev);
                const waiting = ev.outstanding ? total(ev.outstanding) : 0;
                return (
                    <div key={ev.id} className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                            <p className="font-medium">
                                {m.paper.subject} <span className="text-xs text-slate-400">{m.paper.section} · {m.paper.examination_name} · {m.paper.date}</span>
                            </p>
                            <Badge variant={ev.state === "issued" ? "info" : ev.state === "assigned" ? "neutral" : ev.state === "acknowledged" ? "success" : "warning"}>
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
                        {ev.evaluator_login_changed && (
                            <p className="text-xs text-amber-700 dark:text-amber-400">Your login changed since you were assigned. Ask the Exam Cell to assign you again.</p>
                        )}
                        {open && !ev.evaluator_login_changed && (
                            <Button size="sm" onClick={() => setAcknowledging({ item: m, issue: open })}>
                                Count and acknowledge issue {open.number}
                            </Button>
                        )}
                    </div>
                );
            })}
            {acknowledging && <AcknowledgeDialog item={acknowledging.item} issue={acknowledging.issue} onClose={() => setAcknowledging(null)} />}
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
