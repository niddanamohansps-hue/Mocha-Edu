"use client";

import { useId, useState } from "react";
import { AlertTriangle, LoaderCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogBody, DialogContent, DialogFooter, ModalHeader } from "@/components/ui/dialog";
import { useMarksCompleteness } from "@/hooks/useExaminations";
import {
    REASON_MAX,
    cleanReason,
    groupByPaper,
    reasonIsValid,
    summarise,
    type MissingMark,
} from "@/lib/publishResults";

/**
 * Shown when the server refused to publish because marks are missing. Everyone sees what is missing; only someone
 * allowed to publish (``canOverride``) can publish anyway, and only with a typed reason and a second confirmation.
 * The server checks the permission and the reason again and records both in the audit log.
 */
export function IncompleteMarksDialog({
    examinationId,
    examinationName,
    missing,
    gaps,
    canOverride,
    publishing,
    onPublishAnyway,
    onClose,
}: {
    examinationId: string;
    examinationName: string;
    missing: number;
    gaps: MissingMark[];
    canOverride: boolean;
    publishing: boolean;
    onPublishAnyway: (reason: string) => void;
    onClose: () => void;
}) {
    // The error lists at most 50 gaps; the completeness report lists them all.
    const full = useMarksCompleteness(examinationId, true);
    const allGaps = full.data?.gaps?.length ? full.data.gaps : gaps;
    const total = full.data?.missing ?? missing;
    const { students, papers } = summarise(allGaps);
    const groups = groupByPaper(allGaps);

    const [reason, setReason] = useState("");
    const [confirming, setConfirming] = useState(false);
    const reasonId = useId();
    const helpId = useId();
    const valid = reasonIsValid(reason);

    return (
        <Dialog open onOpenChange={(open) => !open && !publishing && onClose()}>
            <DialogContent className="max-w-xl max-h-[90vh] p-0 flex flex-col overflow-hidden rounded-2xl" showCloseButton={false}>
                <ModalHeader
                    icon={<AlertTriangle className="w-5 h-5 text-amber-600" aria-hidden="true" />}
                    title="Marks are missing"
                    subtitle={`${examinationName} cannot be published yet.`}
                    onClose={publishing ? undefined : onClose}
                />
                <DialogBody className="flex-1 overflow-y-auto px-6 py-5 space-y-4 text-sm">
                    <p>
                        <strong>{total}</strong> {total === 1 ? "mark is" : "marks are"} missing
                        {students > 0 && <> for <strong>{students}</strong> {students === 1 ? "student" : "students"}</>}
                        {papers > 0 && <> across <strong>{papers}</strong> {papers === 1 ? "paper" : "papers"}</>}. Enter them,
                        or mark the student absent, medical or exempt, then publish again.
                    </p>

                    {groups.length > 0 && (
                        <ul className="max-h-56 overflow-y-auto rounded-lg border border-slate-200 dark:border-slate-800 divide-y divide-slate-100 dark:divide-slate-800">
                            {groups.map((g) => (
                                <li key={g.label} className="px-3 py-2">
                                    <div className="font-medium">{g.label}</div>
                                    <div className="text-xs text-slate-500">
                                        {g.names.join(", ")}
                                        {g.more > 0 && ` and ${g.more} more`}
                                    </div>
                                </li>
                            ))}
                        </ul>
                    )}
                    {total > allGaps.length && (
                        <p className="text-xs text-slate-500">Showing {allGaps.length} of {total}.</p>
                    )}

                    {canOverride ? (
                        <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-4 dark:border-amber-900 dark:bg-amber-950/40">
                            <p className="font-semibold text-amber-900 dark:text-amber-200">Publish anyway (exception)</p>
                            <p id={helpId} className="text-xs text-amber-900/80 dark:text-amber-200/80">
                                Only do this when a mark can genuinely not be entered, for example a lost answer script. The missing
                                papers will not count for those students. Your reason and the list of missing marks are recorded in the
                                audit log.
                            </p>
                            <Label htmlFor={reasonId}>
                                Reason <span className="text-rose-600">*</span>
                            </Label>
                            <Textarea
                                id={reasonId}
                                aria-describedby={helpId}
                                aria-required="true"
                                aria-invalid={reason.length > 0 && !valid}
                                rows={3}
                                maxLength={REASON_MAX}
                                value={reason}
                                disabled={publishing}
                                placeholder="Why these marks cannot be entered before publishing"
                                onChange={(e) => {
                                    setReason(e.target.value);
                                    setConfirming(false);
                                }}
                            />
                            {reason.length > 0 && !valid && <p className="text-xs text-rose-600">Write a reason, not only spaces.</p>}
                        </div>
                    ) : (
                        <p className="text-xs text-slate-500">
                            Only someone allowed to publish results can publish with marks missing.
                        </p>
                    )}

                    {confirming && (
                        <p role="alert" className="rounded-md bg-rose-50 p-3 text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
                            Publish {examinationName} with {total} missing {total === 1 ? "mark" : "marks"}? Families will see these
                            results. This is recorded with your reason.
                        </p>
                    )}
                </DialogBody>
                <DialogFooter className="px-6 py-4 border-t border-slate-100 dark:border-slate-800">
                    <Button variant="outline" onClick={onClose} disabled={publishing}>
                        Cancel
                    </Button>
                    {canOverride && !confirming && (
                        <Button variant="destructive" disabled={!valid || publishing} onClick={() => setConfirming(true)}>
                            Publish with missing marks
                        </Button>
                    )}
                    {canOverride && confirming && (
                        <Button
                            variant="destructive"
                            disabled={!valid || publishing}
                            aria-busy={publishing}
                            onClick={() => {
                                if (!valid || publishing) return;
                                onPublishAnyway(cleanReason(reason));
                            }}
                        >
                            {publishing && <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />}
                            Yes, publish with this reason
                        </Button>
                    )}
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
