"use client";

import { useRef, useState } from "react";
import { UserCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { useExaminations } from "@/hooks/useExaminations";
import { useStaffMembers } from "@/hooks/useStaff";
import { newRequestKey } from "@/hooks/useScriptHandover";
import {
    useAssignEvaluator,
    useCancelIssue,
    useEvaluationPapers,
    useEvaluationStatus,
    useIssueScripts,
} from "@/hooks/useEvaluation";
import { IssueList, scriptCounts as counts, WarningLines } from "@/components/examinations/EvaluationIssues";
import { EVALUATION_STATE_LABEL, openIssue, type EvaluationRow, type EvaluationState } from "@/types/Evaluation";
import { total } from "@/types/ScriptHandover";

const STATE_BADGE: Record<EvaluationState, "neutral" | "info" | "warning" | "success"> = {
    assigned: "neutral",
    issued: "info",
    acknowledged: "success",
    partially_acknowledged: "warning",
};
const selectClass = "h-9 rounded-md border border-slate-200 bg-white px-2 text-sm dark:border-slate-800 dark:bg-slate-950";

export default function EvaluatorsPage() {
    const status = useEvaluationStatus();
    const exams = useExaminations();
    const [exam, setExam] = useState<string | null>(null);
    const papers = useEvaluationPapers(exam);
    const [assigning, setAssigning] = useState<EvaluationRow | null>(null);
    const [issuing, setIssuing] = useState<EvaluationRow | null>(null);
    const [cancelling, setCancelling] = useState<EvaluationRow | null>(null);

    if (status.isLoading) return <LoadingState />;
    if (!status.data?.enabled) {
        return <EmptyState title="Script handover is switched off" description="Turn it on under Examinations, Settings, to assign evaluators." />;
    }
    if (!status.data.can_view) {
        return <EmptyState title="You cannot open this page" description="Assigning evaluators needs the Assign Evaluators permission." />;
    }
    const canAssign = status.data.can_assign;

    return (
        <div className="max-w-5xl mx-auto space-y-6">
            <PageHeader
                icon={<UserCheck className="h-6 w-6" />}
                title="Evaluators"
                description="Name the evaluator of each paper and issue the scripts the Exam Cell has received. The evaluator counts them on receipt."
            />
            <div className="grid gap-1.5 sm:max-w-sm">
                <Label htmlFor="exam">Examination</Label>
                <select id="exam" className={selectClass} value={exam ?? ""} onChange={(e) => setExam(e.target.value || null)}>
                    <option value="">Choose an examination</option>
                    {exams.data?.map((x) => (
                        <option key={x.id} value={x.id}>{x.name}</option>
                    ))}
                </select>
            </div>

            {!exam ? null : papers.isLoading ? (
                <LoadingState className="py-6" />
            ) : !papers.data?.length ? (
                <p className="text-sm text-slate-500">No answer scripts of this examination have entered handover yet.</p>
            ) : (
                <div className="space-y-3">
                    {papers.data.map((row) => {
                        const ev = row.evaluation;
                        const pending = total(row.outstanding);
                        const live = ev ? ev.issues.some((i) => i.state !== "cancelled") : false;
                        return (
                            <div key={row.paper.id} className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                    <p className="font-medium">
                                        {row.paper.subject} <span className="text-xs text-slate-400">{row.paper.section}, {row.paper.date}</span>
                                    </p>
                                    <div className="flex flex-wrap gap-1.5">
                                        {row.paper.examination_published && <Badge variant="warning">Results published</Badge>}
                                        {ev ? <Badge variant={STATE_BADGE[ev.state]}>{EVALUATION_STATE_LABEL[ev.state]}</Badge> : <Badge variant="neutral">No evaluator</Badge>}
                                    </div>
                                </div>
                                {row.paper.examination_published && (pending > 0 || ev?.state === "issued") && (
                                    <p className="text-xs text-amber-700 dark:text-amber-400">
                                        Results are already published while answer scripts of this paper are still on their way to the evaluator.
                                    </p>
                                )}
                                <p className="text-sm text-slate-600 dark:text-slate-300">
                                    Exam Cell holds {counts(row.held.counts)}
                                    {row.held.pending_batches ? `; ${row.held.pending_batches} room batch(es) not received yet` : ""}
                                    {row.held.rooms_without_batch ? `; ${row.held.rooms_without_batch} room(s) have not handed over` : ""}
                                    {row.held.open_discrepancies ? `; ${row.held.open_discrepancies} open shortfall(s)` : ""}
                                </p>
                                {pending > 0 && (
                                    <p className="text-sm font-medium text-sky-700 dark:text-sky-400">
                                        Not yet issued to the evaluator: {counts(row.outstanding)} ({pending})
                                    </p>
                                )}
                                {ev ? (
                                    <p className="text-sm">
                                        Evaluator: <span className="font-medium">{ev.evaluator.name}</span>
                                    </p>
                                ) : (
                                    row.suggested && <p className="text-xs text-slate-500">Suggested: {row.suggested.name} (subject teacher)</p>
                                )}
                                {ev?.evaluator_login_changed && (
                                    <p className="text-xs text-amber-700 dark:text-amber-400">
                                        This evaluator&apos;s login has changed since they were assigned. Assign them again before issuing.
                                    </p>
                                )}
                                {ev && <WarningLines warnings={ev.assignment_warnings} at="when assigned" />}
                                {ev && <IssueList issues={ev.issues} />}
                                {canAssign && (
                                    <div className="flex flex-wrap gap-2">
                                        {(!ev || ev.state === "assigned") && (
                                            <Button size="sm" variant="outline" onClick={() => setAssigning(row)}>{ev ? "Change evaluator" : "Assign evaluator"}</Button>
                                        )}
                                        {ev && ev.state !== "issued" && pending > 0 && (
                                            <Button size="sm" disabled={!!row.held.pending_batches} onClick={() => setIssuing(row)}>
                                                {live ? `Issue ${pending} more` : "Issue scripts"}
                                            </Button>
                                        )}
                                        {ev?.state === "issued" && (
                                            <Button size="sm" variant="outline" onClick={() => setCancelling(row)}>Cancel issue</Button>
                                        )}
                                    </div>
                                )}
                            </div>
                        );
                    })}
                </div>
            )}

            {assigning && <AssignDialog row={assigning} onClose={() => setAssigning(null)} />}
            {issuing && <IssueDialog row={issuing} onClose={() => setIssuing(null)} />}
            {cancelling && <CancelDialog row={cancelling} onClose={() => setCancelling(null)} />}
        </div>
    );
}

function AssignDialog({ row, onClose }: { row: EvaluationRow; onClose: () => void }) {
    const assign = useAssignEvaluator();
    const key = useRef(newRequestKey());
    const [search, setSearch] = useState("");
    const staff = useStaffMembers({ pageSize: 50, search, isActive: true });
    const [chosen, setChosen] = useState<string>(row.evaluation?.evaluator.id ?? row.suggested?.id ?? "");
    const options = staff.data?.results ?? [];
    const suggestedMissing = row.suggested && !options.some((s) => s.id === row.suggested?.id);
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>Evaluator for {row.paper.subject} ({row.paper.section})</DialogTitle>
                    <DialogDescription>Possible conflicts, such as having invigilated this paper, are shown as warnings after saving.</DialogDescription>
                </DialogHeader>
                <div className="space-y-3">
                    <Input placeholder="Search staff" value={search} onChange={(e) => setSearch(e.target.value)} />
                    <select aria-label="Evaluator" className={`${selectClass} w-full`} value={chosen} onChange={(e) => setChosen(e.target.value)}>
                        <option value="">Choose a staff member</option>
                        {suggestedMissing && row.suggested && <option value={row.suggested.id}>{row.suggested.name} (suggested)</option>}
                        {options.map((s) => (
                            <option key={s.id} value={s.id}>
                                {s.profile_details.first_name} {s.profile_details.last_name} ({s.employee_id}){s.id === row.suggested?.id ? " (suggested)" : ""}
                            </option>
                        ))}
                    </select>
                </div>
                <DialogFooter>
                    <Button variant="outline" onClick={onClose}>Close</Button>
                    <Button
                        disabled={assign.isPending || !chosen || chosen === row.evaluation?.evaluator.id}
                        onClick={() =>
                            assign.mutate(
                                { schedule: row.paper.id, staff: chosen, request_key: key.current, ...(row.evaluation ? { version: row.evaluation.version } : {}) },
                                { onSuccess: onClose },
                            )
                        }
                    >
                        {assign.isPending ? "Saving..." : "Save"}
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}

function IssueDialog({ row, onClose }: { row: EvaluationRow; onClose: () => void }) {
    const issue = useIssueScripts();
    const key = useRef(newRequestKey());
    const ev = row.evaluation!;
    const supplementary = ev.issues.some((i) => i.state !== "cancelled");
    const warnings = [
        row.held.open_discrepancies ? `${row.held.open_discrepancies} shortfall(s) on this paper are still open.` : null,
        row.held.rooms_without_batch ? `${row.held.rooms_without_batch} room(s) where this paper was written have not handed over any scripts.` : null,
    ].filter(Boolean) as string[];
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>
                        {supplementary ? "Supplementary issue" : "Issue scripts"} to {ev.evaluator.name}?
                    </DialogTitle>
                    <DialogDescription>
                        {row.paper.subject} ({row.paper.section}): {counts(row.outstanding)}
                        {supplementary ? ", received after the earlier issue. Earlier issues are not changed." : "."} The evaluator counts them when they acknowledge.
                    </DialogDescription>
                </DialogHeader>
                {warnings.map((w) => (
                    <p key={w} className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950/30 dark:text-amber-300">{w}</p>
                ))}
                <DialogFooter>
                    <Button variant="outline" onClick={onClose}>Close</Button>
                    <Button
                        disabled={issue.isPending}
                        onClick={() =>
                            issue.mutate(
                                { id: ev.id, version: ev.version, request_key: key.current, confirm_warnings: warnings.length > 0 },
                                { onSuccess: onClose },
                            )
                        }
                    >
                        {issue.isPending ? "Issuing..." : warnings.length ? "Issue anyway" : "Issue"}
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}

function CancelDialog({ row, onClose }: { row: EvaluationRow; onClose: () => void }) {
    const cancel = useCancelIssue();
    const key = useRef(newRequestKey());
    const [reason, setReason] = useState("");
    const ev = row.evaluation!;
    const open = openIssue(ev);
    if (!open) return null;
    return (
        <Dialog open onOpenChange={(isOpen) => !isOpen && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>Cancel issue {open.number} to {ev.evaluator.name}?</DialogTitle>
                    <DialogDescription>
                        {counts(open.counts)}. Only this issue is cancelled; earlier issues stay as they are, and these scripts become available to issue again. The cancellation is kept in the history.
                    </DialogDescription>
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
                    <Button variant="outline" onClick={onClose}>Close</Button>
                    <Button
                        variant="destructive"
                        disabled={cancel.isPending || !reason.trim()}
                        onClick={() =>
                            cancel.mutate({ id: ev.id, issue: open.id, version: ev.version, request_key: key.current, reason: reason.trim() }, { onSuccess: onClose })
                        }
                    >
                        Cancel issue
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
