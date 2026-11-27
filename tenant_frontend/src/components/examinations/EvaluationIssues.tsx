import { Badge } from "@/components/ui/badge";
import { ISSUE_STATE_LABEL, type EvaluationIssue, type EvaluationIssueState, type EvaluationWarning } from "@/types/Evaluation";
import { total, type ScriptCounts } from "@/types/ScriptHandover";

export const scriptCounts = (c: ScriptCounts) => `${c.ordinary} ordinary, ${c.damaged} damaged, ${c.malpractice} seized`;

const when = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString() : "");

const ISSUE_BADGE: Record<EvaluationIssueState, "neutral" | "info" | "warning" | "success"> = {
    issued: "info",
    acknowledged: "success",
    partially_acknowledged: "warning",
    cancelled: "neutral",
};

/** Conflict and issue warnings, each with when it was checked. */
export function WarningLines({ warnings, at }: { warnings: EvaluationWarning[]; at: string }) {
    return (
        <>
            {warnings.map((w, n) => (
                <p key={`${w.code}-${n}`} className="text-xs text-amber-700 dark:text-amber-400">
                    {w.message}
                    {w.checked_at ? ` (checked ${at} on ${when(w.checked_at)})` : ""}
                </p>
            ))}
        </>
    );
}

/** Every issue of a paper, oldest first: what went out, who counted what, and cancellations. Nothing is hidden. */
export function IssueList({ issues, mine = false }: { issues: EvaluationIssue[]; mine?: boolean }) {
    if (!issues.length) return null;
    return (
        <ol className="space-y-2 border-l border-slate-200 pl-3 dark:border-slate-800">
            {issues.map((i) => (
                <li key={i.id} className="space-y-0.5 text-sm">
                    <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">
                            Issue {i.number} ({i.kind === "original" ? "original" : "supplementary"})
                        </span>
                        <Badge variant={ISSUE_BADGE[i.state]}>{ISSUE_STATE_LABEL[i.state]}</Badge>
                    </div>
                    <p className={i.state === "cancelled" ? "text-slate-400 line-through" : "text-slate-600 dark:text-slate-300"}>
                        {scriptCounts(i.counts)} ({total(i.counts)}) issued by {i.issued_by} on {when(i.issued_at)}
                    </p>
                    {i.acknowledged && (
                        <p className="text-slate-600 dark:text-slate-300">
                            {mine ? "You counted" : `Counted by ${i.acknowledged_by}`}: {scriptCounts(i.acknowledged)} on {when(i.acknowledged_at)}
                        </p>
                    )}
                    {i.acknowledgment_note && <p className="text-xs text-amber-700 dark:text-amber-400">Evaluator&apos;s note: {i.acknowledgment_note}</p>}
                    {i.state === "cancelled" && (
                        <p className="text-xs text-slate-500">
                            Cancelled by {i.cancelled_by} on {when(i.cancelled_at)}: {i.cancellation_reason}
                        </p>
                    )}
                    {!mine && <WarningLines warnings={i.warnings} at="at issue" />}
                </li>
            ))}
        </ol>
    );
}
