"use client";

import { useId, useState } from "react";
import { History, LoaderCircle, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogBody, DialogContent, DialogFooter, ModalHeader } from "@/components/ui/dialog";
import { useApprovalAction, useSubmissionDetail } from "@/hooks/useMarksApproval";
import {
    ACTION_LABEL,
    REASON_MAX,
    availableActions,
    needsComment,
    readApprovalError,
    textIsValid,
    type ApprovalAction,
    type MissingMark,
    type QueueRole,
} from "@/lib/marksApproval";
import { ApprovalStatusBadge } from "./ApprovalStatusBadge";

/**
 * One paper's approval: status, history, missing marks with the teacher's reason, and the actions the person may
 * take in this queue. The server decides; this dialog only offers what makes sense and explains refusals.
 */
export function PaperApprovalDialog({
    scheduleId,
    role,
    userId,
    onClose,
}: {
    scheduleId: string;
    role: QueueRole;
    userId?: string | null;
    onClose: () => void;
}) {
    const { data: paper, isLoading, refetch } = useSubmissionDetail(scheduleId);
    const act = useApprovalAction();
    const [pending, setPending] = useState<ApprovalAction | null>(null);
    const [text, setText] = useState("");
    const [gaps, setGaps] = useState<MissingMark[] | null>(null);
    const textId = useId();
    const busy = act.isPending;

    const actions = paper
        ? availableActions(paper, { role, userId, isPublished: paper.is_published })
        : [];
    // A gap reason is needed only after the server said marks are missing; returns and reopening need a comment.
    const textRequired = pending ? needsComment(pending) || (pending === "submit" && gaps !== null) : false;
    const canSend = !!pending && !busy && (!textRequired || textIsValid(text));

    const send = () => {
        if (!paper || !pending || !canSend) return;
        act.mutate(
            { scheduleId, action: pending, version: paper.version, text },
            {
                onSuccess: () => {
                    toast.success(`${ACTION_LABEL[pending]}: done`);
                    onClose();
                },
                onError: (error) => {
                    const failure = readApprovalError(error);
                    if (failure.kind === "gaps") {
                        setGaps(failure.gaps);
                        toast.error(failure.message);
                        return;
                    }
                    if (failure.kind === "stale") {
                        toast.error(failure.message);
                        setPending(null);
                        refetch();
                        return;
                    }
                    toast.error(failure.message);
                },
            },
        );
    };

    return (
        <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
            <DialogContent className="max-w-2xl max-h-[90vh] p-0 flex flex-col overflow-hidden rounded-2xl" showCloseButton={false}>
                <ModalHeader
                    icon={<ShieldCheck className="w-5 h-5 text-sky-600" aria-hidden="true" />}
                    title={paper ? `${paper.subject} · ${paper.level} ${paper.section}` : "Marks approval"}
                    subtitle={paper ? `Version ${paper.version}` : undefined}
                    onClose={busy ? undefined : onClose}
                />
                <DialogBody className="flex-1 overflow-y-auto px-6 py-5 space-y-4 text-sm">
                    {isLoading || !paper ? (
                        <p className="text-slate-500">Loading…</p>
                    ) : (
                        <>
                            <div className="flex flex-wrap items-center gap-2">
                                <ApprovalStatusBadge state={paper.state} />
                                {paper.is_locked && <span className="text-xs text-slate-500">Locked</span>}
                                {!paper.has_hod && paper.state === "submitted" && (
                                    <span className="text-xs text-amber-700">No HOD is assigned for this subject yet.</span>
                                )}
                            </div>

                            {paper.is_published && paper.needs_acknowledgment && (
                                <p role="note" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                                    Marks were adjusted after the results were published. The refreshed result is already
                                    visible to students and parents. Acknowledging records that you have seen the change; it
                                    does not approve, hold back or hide anything.
                                </p>
                            )}

                            {paper.submitted_gaps.length > 0 && (
                                <div className="rounded-lg border border-amber-200 p-3 dark:border-amber-900">
                                    <p className="font-semibold">
                                        Submitted with {paper.submitted_gaps.length} missing{" "}
                                        {paper.submitted_gaps.length === 1 ? "mark" : "marks"}
                                    </p>
                                    <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">Reason: {paper.submitted_gap_reason}</p>
                                    <ul className="mt-2 text-xs text-slate-600 dark:text-slate-400 list-disc pl-5">
                                        {paper.submitted_gaps.slice(0, 10).map((g) => (
                                            <li key={`${g.student}-${g.reason}`}>{g.student_name || "Unnamed student"}: {g.reason}</li>
                                        ))}
                                    </ul>
                                </div>
                            )}

                            {gaps && (
                                <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-rose-900 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200">
                                    {gaps.length} {gaps.length === 1 ? "mark is" : "marks are"} missing. Enter them, or give a
                                    reason below to submit without them. Reviewers will see the list and your reason.
                                </div>
                            )}

                            {actions.length > 0 && (
                                <div className="space-y-2">
                                    <div className="flex flex-wrap gap-2">
                                        {actions.map((a) => (
                                            <Button
                                                key={a}
                                                variant={pending === a ? "default" : "outline"}
                                                size="sm"
                                                disabled={busy}
                                                aria-pressed={pending === a}
                                                onClick={() => setPending(a)}
                                            >
                                                {ACTION_LABEL[a]}
                                            </Button>
                                        ))}
                                    </div>
                                    {pending && (
                                        <div className="space-y-1.5">
                                            <Label htmlFor={textId}>
                                                {pending === "submit" ? "Reason for missing marks" : "Comment"}
                                                {textRequired ? <span className="text-rose-600"> *</span> : " (optional)"}
                                            </Label>
                                            <Textarea
                                                id={textId}
                                                rows={3}
                                                maxLength={REASON_MAX}
                                                value={text}
                                                disabled={busy}
                                                aria-required={textRequired}
                                                onChange={(e) => setText(e.target.value)}
                                            />
                                        </div>
                                    )}
                                </div>
                            )}

                            <div>
                                <p className="font-semibold flex items-center gap-1.5">
                                    <History className="h-4 w-4" aria-hidden="true" /> History
                                </p>
                                <ol className="mt-2 space-y-2">
                                    {paper.events.map((e) => (
                                        <li key={e.id} className="text-xs border-l-2 border-slate-200 pl-3 dark:border-slate-700">
                                            <span className="font-medium">{e.action_label}</span>
                                            {" · "}v{e.version}
                                            {e.actor ? ` · ${e.actor} (${e.actor_capacity})` : ` · ${e.actor_capacity}`}
                                            {" · "}
                                            {new Date(e.created_at).toLocaleString()}
                                            {e.comment && <span className="block text-slate-600 dark:text-slate-400">“{e.comment}”</span>}
                                            {e.gap_reason && (
                                                <span className="block text-amber-700">Missing marks: {e.gaps.length} · {e.gap_reason}</span>
                                            )}
                                        </li>
                                    ))}
                                    {paper.events.length === 0 && <li className="text-xs text-slate-500">Not submitted yet.</li>}
                                </ol>
                            </div>
                        </>
                    )}
                </DialogBody>
                <DialogFooter className="px-6 py-4 border-t border-slate-100 dark:border-slate-800">
                    <Button variant="outline" onClick={onClose} disabled={busy}>
                        Close
                    </Button>
                    {pending && (
                        <Button onClick={send} disabled={!canSend} aria-busy={busy}>
                            {busy && <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />}
                            Confirm: {ACTION_LABEL[pending]}
                        </Button>
                    )}
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
