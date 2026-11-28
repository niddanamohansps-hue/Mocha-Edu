"use client";

import { AlertTriangle, CheckCircle2, LoaderCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useMarksCompleteness } from "@/hooks/useExaminations";
import { scriptWarningLines } from "@/lib/publishResults";

/**
 * Asked before results go out. Shows what the server reports as still open: missing marks (publishing is then
 * refused and the missing-marks dialog explains) and answer scripts unaccounted for (a warning only).
 */
export function PublishConfirmDialog({
    examinationId,
    examinationName,
    publishing,
    onConfirm,
    onClose,
}: {
    examinationId: string;
    examinationName: string;
    publishing: boolean;
    onConfirm: () => void;
    onClose: () => void;
}) {
    const report = useMarksCompleteness(examinationId, true);
    const scripts = scriptWarningLines(report.data?.script_handover);
    const missing = report.data?.missing ?? 0;
    const clear = report.isSuccess && missing === 0 && scripts.length === 0;

    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent className="sm:max-w-md">
                <DialogHeader>
                    <DialogTitle>Publish results of {examinationName}?</DialogTitle>
                    <DialogDescription>
                        Students and parents will see their results and be notified. Published results cannot be changed except through rechecks.
                    </DialogDescription>
                </DialogHeader>

                {report.isLoading ? (
                    <p className="flex items-center gap-2 text-sm text-slate-500">
                        <LoaderCircle className="h-4 w-4 animate-spin" /> Checking marks and answer scripts…
                    </p>
                ) : report.isError ? (
                    <p className="text-sm text-slate-500">Could not check what is still open. Publishing still checks the marks.</p>
                ) : clear ? (
                    <p className="flex items-center gap-2 text-sm text-emerald-700 dark:text-emerald-400">
                        <CheckCircle2 className="h-4 w-4" /> Every mark is in and every answer script is accounted for.
                    </p>
                ) : (
                    <div className="space-y-3">
                        {missing > 0 && (
                            <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300">
                                {missing} mark(s) are still missing. You will be asked for a reason to publish without them.
                            </p>
                        )}
                        {scripts.length > 0 && (
                            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300">
                                <p className="flex items-center gap-1.5 font-semibold">
                                    <AlertTriangle className="h-4 w-4" /> Answer scripts not yet accounted for
                                </p>
                                <ul className="mt-1 list-disc pl-5">
                                    {scripts.map((line) => (
                                        <li key={line}>{line}</li>
                                    ))}
                                </ul>
                                <p className="mt-1 text-xs">This does not stop publishing.</p>
                            </div>
                        )}
                    </div>
                )}

                <DialogFooter>
                    <Button variant="outline" onClick={onClose}>
                        Cancel
                    </Button>
                    <Button
                        disabled={publishing || report.isLoading}
                        onClick={onConfirm}
                        className="bg-emerald-600 text-white hover:bg-emerald-500"
                    >
                        {publishing && <LoaderCircle className="h-4 w-4 animate-spin" />}
                        Publish Results
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
