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
    useReceiveReturn,
} from "@/hooks/useEvaluation";
import { IssueList, scriptCounts as counts, WarningLines } from "@/components/examinations/EvaluationIssues";
import Link from "next/link";
import {
    acknowledgedProblem,
    EVALUATION_STATE_LABEL,
    openIssue,
    openReturn,
    RETURN_STATE_LABEL,
    type EvaluationReturn,
    type EvaluationRow,
    type EvaluationState,
} from "@/types/Evaluation";
import { total, type ScriptCounts } from "@/types/ScriptHandover";

const STATE_BADGE: Record<EvaluationState, "neutral" | "info" | "warning" | "success"> = {
    assigned: "neutral",
    issued: "info",
    acknowledged: "success",
    partially_acknowledged: "warning",
    returned: "info",
    received_back: "success",
};
const selectClass = "h-9 rounded-md border border-slate-200 bg-white px-2 text-sm dark:border-slate-800 dark:bg-slate-950";

export default function EvaluatorsPage() {
    const status = useEvaluationStatus();
    const exams = useExaminations();
    const [exam, setExam] = useState<string | null>(null);
    const papers = useEvaluationPapers(exam);
    const [assigning, setAssigning] = useState<EvaluationRow | null>(null);
    const [relinking, setRelinking] = useState<EvaluationRow | null>(null);
    const [issuing, setIssuing] = useState<EvaluationRow | null>(null);
    const [cancelling, setCancelling] = useState<EvaluationRow | null>(null);
    const [receiving, setReceiving] = useState<{ row: EvaluationRow; ret: EvaluationReturn } | null>(null);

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
                description="Name the evaluator of each paper, issue the scripts the Exam Cell has received, and count them back in when the evaluator returns them."
            />
            <p className="text-sm">
                <Link href="/dashboard/examinations/shortfalls" className="font-medium text-sky-700 hover:underline dark:text-sky-300">
                    Script shortfalls
                </Link>{" "}
                <span className="text-slate-500">lists every count that came up short, at any stage, for you to resolve.</span>
            </p>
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
                                        This evaluator&apos;s login has changed since they were assigned. Re-link their login before issuing or returning scripts.
                                    </p>
                                )}
                                {ev && <WarningLines warnings={ev.assignment_warnings} at="when assigned" />}
                                {ev && <IssueList issues={ev.issues} />}
                                {ev && ev.returns?.length > 0 && (
                                    <ul className="space-y-1 text-sm text-slate-600 dark:text-slate-300">
                                        {ev.returns.map((r) => (
                                            <li key={r.id} className={r.state === "cancelled" ? "text-slate-400 line-through" : ""}>
                                                Return {r.number}: {counts(r.counts)} of {counts(r.held)} held
                                                {r.received ? ` · counted ${counts(r.received)}` : ""} · {RETURN_STATE_LABEL[r.state]}
                                                {r.note ? ` · "${r.note}"` : ""}
                                            </li>
                                        ))}
                                    </ul>
                                )}
                                {canAssign && (
                                    <div className="flex flex-wrap gap-2">
                                        {(!ev || ev.state === "assigned") && (
                                            <Button size="sm" variant="outline" onClick={() => setAssigning(row)}>{ev ? "Change evaluator" : "Assign evaluator"}</Button>
                                        )}
                                        {ev?.evaluator_login_changed && (
                                            <Button size="sm" variant="outline" onClick={() => setRelinking(row)}>Re-link login</Button>
                                        )}
                                        {ev && ev.state !== "issued" && pending > 0 && (
                                            <Button size="sm" disabled={!!row.held.pending_batches} onClick={() => setIssuing(row)}>
                                                {live ? `Issue ${pending} more` : "Issue scripts"}
                                            </Button>
                                        )}
                                        {ev?.state === "issued" && (
                                            <Button size="sm" variant="outline" onClick={() => setCancelling(row)}>Cancel issue</Button>
                                        )}
                                        {ev && openReturn(ev) && !ev.you_are_evaluator && (
                                            <Button size="sm" onClick={() => setReceiving({ row, ret: openReturn(ev) as EvaluationReturn })}>
                                                Count and receive return {openReturn(ev)?.number}
                                            </Button>
                                        )}
                                    </div>
                                )}
                            </div>
                        );
                    })}
                </div>
            )}

            {assigning && <AssignDialog row={assigning} onClose={() => setAssigning(null)} />}
            {relinking && <RelinkDialog row={relinking} onClose={() => setRelinking(null)} />}
            {issuing && <IssueDialog row={issuing} onClose={() => setIssuing(null)} />}
            {cancelling && <CancelDialog row={cancelling} onClose={() => setCancelling(null)} />}
            {receiving && <ReceiveDialog row={receiving.row} ret={receiving.ret} onClose={() => setReceiving(null)} />}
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

/** The evaluator's login changed (M6): link the same person's current login, so they can acknowledge and return. */
function RelinkDialog({ row, onClose }: { row: EvaluationRow; onClose: () => void }) {
    const assign = useAssignEvaluator();
    const key = useRef(newRequestKey());
    const ev = row.evaluation!;
    const [reason, setReason] = useState("");
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>Re-link {ev.evaluator.name}&apos;s login?</DialogTitle>
                    <DialogDescription>
                        Their login has changed since they were assigned. The evaluator stays the same person; their current login is recorded so they
                        can acknowledge and return the scripts.
                    </DialogDescription>
                </DialogHeader>
                <div className="grid gap-1.5">
                    <Label htmlFor="relink-reason">Reason</Label>
                    <textarea
                        id="relink-reason"
                        className="min-h-20 rounded-md border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                        maxLength={500}
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                    />
                </div>
                <DialogFooter>
                    <Button variant="outline" onClick={onClose}>Close</Button>
                    <Button
                        disabled={assign.isPending || !reason.trim()}
                        onClick={() =>
                            assign.mutate(
                                { schedule: row.paper.id, staff: ev.evaluator.id, version: ev.version, request_key: key.current, reason: reason.trim() },
                                { onSuccess: onClose },
                            )
                        }
                    >
                        {assign.isPending ? "Saving..." : "Re-link"}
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

function ReceiveDialog({ row, ret, onClose }: { row: EvaluationRow; ret: EvaluationReturn; onClose: () => void }) {
    const receive = useReceiveReturn();
    const key = useRef(newRequestKey());
    const ev = row.evaluation;
    const [got, setGot] = useState<ScriptCounts>({ ...ret.counts });
    const [note, setNote] = useState("");
    const problem = acknowledgedProblem(got, ret.counts)?.replace("than were issued", "than were returned") ?? null;
    const missing = problem ? 0 : total(ret.counts) - total(got);
    const blocked = problem ?? (missing > 0 && !note.trim() ? "Explain the difference." : null);
    if (!ev) return null;
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>
                        Receive {row.paper.subject} ({row.paper.section}) from {ev.evaluator.name}
                    </DialogTitle>
                    <DialogDescription>
                        Returned {counts(ret.counts)}
                        {total(ret.counts) < total(ret.held) ? ` of ${counts(ret.held)} held ("${ret.note}")` : ""}. Count what actually arrived.
                    </DialogDescription>
                </DialogHeader>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    {(["ordinary", "damaged", "malpractice"] as const).map((field) => (
                        <div key={field} className="grid gap-1">
                            <Label htmlFor={`rc-${field}`} className="text-xs">
                                {field === "malpractice" ? "Seized for malpractice" : `${field[0].toUpperCase()}${field.slice(1)}`} (returned {ret.counts[field]})
                            </Label>
                            <Input
                                id={`rc-${field}`}
                                type="number"
                                inputMode="numeric"
                                min={0}
                                max={ret.counts[field]}
                                step={1}
                                value={Number.isNaN(got[field]) ? "" : got[field]}
                                onChange={(e) => setGot((c) => ({ ...c, [field]: e.target.value === "" ? Number.NaN : Number(e.target.value) }))}
                            />
                        </div>
                    ))}
                </div>
                {missing > 0 && (
                    <div className="grid gap-1.5">
                        <p className="text-sm text-amber-700 dark:text-amber-400">{missing} script(s) fewer than returned. This is recorded as a shortfall.</p>
                        <Label htmlFor="rc-note">What is missing?</Label>
                        <textarea
                            id="rc-note"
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
                        disabled={receive.isPending || !!blocked}
                        onClick={() =>
                            receive.mutate(
                                { id: ev.id, return: ret.id, version: ev.version, request_key: key.current, counts: got, note: note.trim() },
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
