"use client";

import { useState } from "react";
import { ArrowRight, CheckCheck, CheckCircle2, Circle, Quote, Receipt, RotateCcw, XCircle } from "lucide-react";
import { PageHeader } from "@/components/common/PageLayout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Field, FormDialog, Pager, SELECT_CLASS, formatDateTime } from "@/components/dashboard/inventory/shared";
import { useMe } from "@/hooks/useAuth";
import {
    useCollectRecheckFee,
    useDecideRecheck,
    useRefundRecheckFee,
    useRechecks,
    useRequestRecheck,
    useStudentResults,
} from "@/hooks/useExaminations";
import { usePermissions } from "@/providers/PermissionProvider";
import { RecheckRequest, RecheckStatus } from "@/types/Examinations";

const STATUS_LABELS: Record<RecheckStatus, string> = {
    pending: "Waiting",
    accepted: "Accepted",
    rejected: "Rejected",
};

const STATUS_STYLES: Record<RecheckStatus, string> = {
    pending: "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300",
    accepted: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300",
    rejected: "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
};

const TEXTAREA =
    "w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-transparent px-3 py-2 text-sm min-h-[80px] focus:outline-none focus:ring-2 focus:ring-sky-500";

const num = (v: string | null) => (v === null ? null : Number(v));
const money = (v: string) => `₹${Number(v).toLocaleString("en-IN")}`;

function DecideDialog({ recheck, decision, onClose }: { recheck: RecheckRequest; decision: "accept" | "reject"; onClose: () => void }) {
    const decide = useDecideRecheck();
    const [marks, setMarks] = useState(recheck.current_marks === null ? "" : String(Number(recheck.current_marks)));
    const [comment, setComment] = useState("");
    const [error, setError] = useState<string | null>(null);
    const accept = decision === "accept";
    const max = Number(recheck.max_marks);
    const before = num(recheck.original_marks) ?? 0;
    const valid = /^\d+(\.\d{1,2})?$/.test(marks.trim()) && Number(marks) <= max;
    const delta = valid ? Math.round((Number(marks) - before) * 100) / 100 : null;

    return (
        <FormDialog
            open
            onOpenChange={(o) => !o && onClose()}
            title={accept ? "Accept and change the mark" : "Reject the recheck"}
            description={`${recheck.student_name} (${recheck.enrollment_id}), ${recheck.subject_name}: now ${before} out of ${max}. ${
                accept ? "The new mark replaces the old one on the published result. The old mark is kept in the change history." : "The mark stays as it is."
            }`}
            submitLabel={accept ? "Accept and save the new mark" : "Reject"}
            pending={decide.isPending}
            error={error}
            onSubmit={() => {
                if (accept && !valid) return setError(`Enter the mark after rechecking, from 0 to ${max}.`);
                if (!accept && !comment.trim()) return setError("Write why the recheck is rejected. The student sees this.");
                setError(null);
                decide.mutate(
                    { id: recheck.id, decision, revised_marks: accept ? marks.trim() : undefined, decision_comment: comment.trim() },
                    { onSuccess: onClose }
                );
            }}
        >
            {accept && (
                <Field label="Mark after rechecking" htmlFor="dc-marks">
                    <div className="flex items-center gap-3">
                        <span className="text-lg font-semibold text-slate-400 tabular-nums">{before}</span>
                        <ArrowRight className="h-4 w-4 text-slate-400" />
                        <Input
                            id="dc-marks"
                            inputMode="decimal"
                            autoFocus
                            value={marks}
                            onChange={(e) => setMarks(e.target.value)}
                            className="h-10 w-24 text-center text-lg font-bold"
                        />
                        <span className="text-sm text-slate-500">out of {max}</span>
                        {delta !== null && delta !== 0 && (
                            <span className={`text-sm font-bold ${delta > 0 ? "text-emerald-600" : "text-rose-600"}`}>
                                {delta > 0 ? `+${delta}` : delta}
                            </span>
                        )}
                    </div>
                    {delta === 0 && <p className="mt-1 text-xs text-amber-700 dark:text-amber-400">Same as before. If the mark is right, reject instead.</p>}
                </Field>
            )}
            <Field label={accept ? "Note for the student (optional)" : "Why it is rejected (the student sees this)"} htmlFor="dc-comment">
                <textarea
                    id="dc-comment"
                    className={TEXTAREA}
                    maxLength={1000}
                    value={comment}
                    placeholder={accept ? "For example: question 4 was not totalled." : "For example: every answer was checked again and the total is correct."}
                    onChange={(e) => setComment(e.target.value)}
                />
            </Field>
        </FormDialog>
    );
}

function FeeDialog({ recheck, mode, onClose }: { recheck: RecheckRequest; mode: "collect" | "refund"; onClose: () => void }) {
    const collect = useCollectRecheckFee();
    const refund = useRefundRecheckFee();
    const [reference, setReference] = useState("");
    const isCollect = mode === "collect";

    return (
        <FormDialog
            open
            onOpenChange={(o) => !o && onClose()}
            title={isCollect ? `Record the ${money(recheck.fee_amount)} fee` : `Record the ${money(recheck.fee_amount)} refund`}
            description={
                isCollect
                    ? `Mark ${recheck.student_name}'s recheck fee as received. The recheck can be decided after this.`
                    : `The mark changed, so the fee goes back to ${recheck.student_name}. Record it once the money is returned.`
            }
            submitLabel={isCollect ? "Fee received" : "Refund given"}
            pending={isCollect ? collect.isPending : refund.isPending}
            onSubmit={() =>
                (isCollect ? collect : refund).mutate({ id: recheck.id, reference: reference.trim() }, { onSuccess: onClose })
            }
        >
            <Field label="Receipt or transaction number (optional)" htmlFor="fee-ref">
                <Input id="fee-ref" value={reference} placeholder="REC-2026-9021 or UPI reference" onChange={(e) => setReference(e.target.value)} className="h-10" />
            </Field>
        </FormDialog>
    );
}

/** A student asks about one subject of a published examination, from their own results. */
function AskDialog({ studentId, onClose }: { studentId: string; onClose: () => void }) {
    const results = useStudentResults(studentId);
    const ask = useRequestRecheck();
    const [resultId, setResultId] = useState("");
    const [subject, setSubject] = useState("");
    const [reason, setReason] = useState("");
    const [error, setError] = useState<string | null>(null);
    const result = results.data?.find((r) => r.id === resultId);

    return (
        <FormDialog
            open
            onOpenChange={(o) => !o && onClose()}
            title="Ask for a recheck"
            description="A teacher checks your answer sheet again. If your mark changes, the new mark replaces the old one."
            submitLabel="Send request"
            pending={ask.isPending}
            error={error}
            onSubmit={() => {
                if (!result || !subject) return setError("Choose the examination and the subject.");
                if (!reason.trim()) return setError("Say what you think was marked wrongly.");
                setError(null);
                ask.mutate({ examination: result.examination, subject, reason: reason.trim() }, { onSuccess: onClose });
            }}
        >
            {results.isLoading ? (
                <LoadingState className="py-6" />
            ) : (
                <>
                    <Field label="Examination" htmlFor="ak-exam">
                        <select
                            id="ak-exam"
                            className={SELECT_CLASS}
                            value={resultId}
                            onChange={(e) => {
                                setResultId(e.target.value);
                                setSubject("");
                            }}
                        >
                            <option value="">Choose an examination</option>
                            {(results.data ?? []).map((r) => (
                                <option key={r.id} value={r.id}>
                                    {r.examination_name || "Examination"} ({r.academic_year})
                                </option>
                            ))}
                        </select>
                    </Field>
                    <Field label="Subject" htmlFor="ak-subject">
                        <select id="ak-subject" className={SELECT_CLASS} value={subject} disabled={!result} onChange={(e) => setSubject(e.target.value)}>
                            <option value="">{result ? "Choose a subject" : "Choose the examination first"}</option>
                            {(result?.subject_breakdown ?? [])
                                .filter((b) => b.marks_obtained !== null)
                                .map((b) => (
                                    <option key={b.subject} value={b.subject}>
                                        {b.subject_name} ({b.marks_obtained} out of {b.max_marks})
                                    </option>
                                ))}
                        </select>
                    </Field>
                    <Field label="What should be checked?" htmlFor="ak-reason">
                        <textarea
                            id="ak-reason"
                            className={TEXTAREA}
                            maxLength={1000}
                            placeholder="For example: I think question 5 was not counted in the total."
                            value={reason}
                            onChange={(e) => setReason(e.target.value)}
                        />
                    </Field>
                </>
            )}
        </FormDialog>
    );
}

/** The steps a recheck goes through, with the ones done ticked. */
function Trail({ r }: { r: RecheckRequest }) {
    const paid = Number(r.fee_amount) > 0;
    const steps: { label: string; done: boolean; bad?: boolean }[] = [
        { label: `Asked ${formatDateTime(r.created_at)}`, done: true },
        ...(paid ? [{ label: r.fee_paid_at ? `Fee ${money(r.fee_amount)} paid` : `Fee ${money(r.fee_amount)} due`, done: !!r.fee_paid_at }] : []),
        {
            label: r.status === "pending" ? "Decision" : r.status === "accepted" ? "Accepted" : "Rejected",
            done: r.status !== "pending",
            bad: r.status === "rejected",
        },
        ...(paid && (r.refund_due || r.fee_refunded_at)
            ? [{ label: r.fee_refunded_at ? "Fee refunded" : "Refund due", done: !!r.fee_refunded_at }]
            : []),
    ];
    return (
        <ol className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs">
            {steps.map((s, i) => (
                <li key={s.label} className="inline-flex items-center gap-1.5">
                    {i > 0 && <span className="h-px w-4 bg-slate-300 dark:bg-slate-700" aria-hidden />}
                    {s.done ? (
                        s.bad ? (
                            <XCircle className="h-3.5 w-3.5 text-slate-500" />
                        ) : (
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                        )
                    ) : (
                        <Circle className="h-3.5 w-3.5 text-amber-500" />
                    )}
                    <span className={s.done ? "text-slate-600 dark:text-slate-400" : "font-semibold text-amber-700 dark:text-amber-400"}>{s.label}</span>
                </li>
            ))}
        </ol>
    );
}

export default function RechecksPage() {
    const { data: me } = useMe();
    const { can, isOwner, activeRole } = usePermissions();
    const isStudent = activeRole === "student";
    const canDecide = isOwner || can("manage_marks");
    const [status, setStatus] = useState<RecheckStatus | "">(canDecide ? "pending" : "");
    const [page, setPage] = useState(1);
    const [deciding, setDeciding] = useState<{ recheck: RecheckRequest; decision: "accept" | "reject" } | null>(null);
    const [feeAction, setFeeAction] = useState<{ recheck: RecheckRequest; mode: "collect" | "refund" } | null>(null);
    const [asking, setAsking] = useState(false);
    const { data, isLoading, isError, refetch } = useRechecks(status, page);

    const studentId = isStudent ? me?.profile?.student_id ?? "" : "";

    if (!(canDecide || can("view_results") || isStudent)) return <Unauthorized />;
    const rows = data?.results ?? [];

    /** The one thing staff do next on a request, if any. */
    const nextAction = (r: RecheckRequest) => {
        if (!canDecide) return null;
        if (r.status === "pending" && Number(r.fee_amount) > 0 && !r.fee_paid_at)
            return (
                <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs text-slate-500">Record the fee before deciding.</span>
                    <Button size="sm" onClick={() => setFeeAction({ recheck: r, mode: "collect" })} className="h-9 gap-1.5 cursor-pointer">
                        <Receipt className="h-4 w-4" /> Fee received
                    </Button>
                </div>
            );
        if (r.refund_due)
            return (
                <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs text-slate-500">The mark changed, so the fee goes back.</span>
                    <Button size="sm" variant="outline" onClick={() => setFeeAction({ recheck: r, mode: "refund" })} className="h-9 gap-1.5 cursor-pointer">
                        <RotateCcw className="h-4 w-4" /> Refund given
                    </Button>
                </div>
            );
        if (r.status === "pending")
            return (
                <div className="flex gap-2">
                    <Button size="sm" onClick={() => setDeciding({ recheck: r, decision: "accept" })} className="h-9 gap-1.5 cursor-pointer">
                        <CheckCircle2 className="h-4 w-4" /> Accept, change mark
                    </Button>
                    <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setDeciding({ recheck: r, decision: "reject" })}
                        className="h-9 cursor-pointer text-slate-600 hover:text-rose-600"
                    >
                        Reject
                    </Button>
                </div>
            );
        return null;
    };

    const tabs: { key: RecheckStatus | ""; label: string }[] = canDecide
        ? [
              { key: "pending", label: "Waiting for a decision" },
              { key: "accepted", label: "Accepted" },
              { key: "rejected", label: "Rejected" },
              { key: "", label: "All" },
          ]
        : [
              { key: "", label: "All" },
              { key: "pending", label: "Waiting" },
              { key: "accepted", label: "Accepted" },
              { key: "rejected", label: "Rejected" },
          ];

    return (
        <div className="space-y-5 max-w-4xl mx-auto pb-20">
            <PageHeader
                title="Rechecks"
                description={
                    canDecide
                        ? "Students ask for an answer sheet to be checked again after results are out. Record any fee, then accept with the new mark or reject with a reason."
                        : "Ask for an answer sheet to be checked again, and follow what happens."
                }
                icon={<CheckCheck className="w-6 h-6 text-sky-600 dark:text-sky-400" />}
                actions={
                    studentId ? (
                        <Button onClick={() => setAsking(true)} className="h-10 gap-1.5 cursor-pointer">
                            <CheckCheck className="h-4 w-4" />
                            Ask for a recheck
                        </Button>
                    ) : undefined
                }
            />

            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-2 dark:border-slate-800">
                <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Show requests">
                    {tabs.map((t) => (
                        <button
                            key={t.label}
                            type="button"
                            role="tab"
                            aria-selected={status === t.key}
                            onClick={() => {
                                setPage(1);
                                setStatus(t.key);
                            }}
                            className={`rounded-lg px-3 py-1.5 text-sm font-semibold transition-colors cursor-pointer ${
                                status === t.key
                                    ? "border border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300"
                                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
                            }`}
                        >
                            {t.label}
                        </button>
                    ))}
                </div>
                {data && (
                    <span className="text-sm text-slate-500">
                        {data.count} {data.count === 1 ? "request" : "requests"}
                    </span>
                )}
            </div>

            {isLoading ? (
                <LoadingState className="py-20" />
            ) : isError ? (
                <ErrorState onRetry={refetch} />
            ) : rows.length === 0 ? (
                <div className="space-y-2 rounded-2xl border border-dashed border-slate-200 bg-slate-50/50 p-10 text-center dark:border-slate-800 dark:bg-slate-900/30">
                    <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-500" />
                    <h3 className="font-semibold text-slate-800 dark:text-slate-200">
                        {status === "pending" ? (canDecide ? "Nothing waiting. You're all caught up." : "No requests waiting") : "No requests here"}
                    </h3>
                    <p className="mx-auto max-w-md text-sm text-slate-500">
                        {studentId
                            ? "If you think a mark is wrong, press “Ask for a recheck”."
                            : "When a student asks for a recheck, it appears here."}
                    </p>
                </div>
            ) : (
                <ul className="space-y-3">
                    {rows.map((r) => {
                        const before = num(r.original_marks);
                        const after = r.status === "accepted" ? num(r.revised_marks) : null;
                        const delta = before !== null && after !== null ? Math.round((after - before) * 100) / 100 : null;
                        const action = nextAction(r);
                        return (
                            <li key={r.id} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                                <div className="flex flex-wrap items-start justify-between gap-3">
                                    <div className="min-w-0">
                                        <p className="font-semibold text-slate-900 dark:text-white">
                                            {r.student_name} <span className="text-xs font-normal text-slate-500">{r.enrollment_id}</span>
                                        </p>
                                        <p className="text-sm text-slate-600 dark:text-slate-400">
                                            {r.subject_name} · {r.examination_name}
                                        </p>
                                    </div>
                                    <div className="flex items-center gap-3">
                                        <span className="flex items-center gap-1.5 text-lg font-bold tabular-nums text-slate-900 dark:text-white">
                                            <span className={after !== null ? "text-slate-400 line-through decoration-1" : ""}>{before ?? "–"}</span>
                                            {after !== null && (
                                                <>
                                                    <ArrowRight className="h-4 w-4 text-slate-400" />
                                                    <span className="text-emerald-700 dark:text-emerald-400">{after}</span>
                                                </>
                                            )}
                                            <span className="text-sm font-normal text-slate-400">/ {Number(r.max_marks)}</span>
                                            {delta !== null && delta !== 0 && (
                                                <span className={`text-xs font-bold ${delta > 0 ? "text-emerald-600" : "text-rose-600"}`}>
                                                    {delta > 0 ? `+${delta}` : delta}
                                                </span>
                                            )}
                                        </span>
                                        <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${STATUS_STYLES[r.status]}`}>{STATUS_LABELS[r.status]}</span>
                                    </div>
                                </div>

                                <blockquote className="flex gap-2 rounded-lg bg-slate-50 p-3 text-sm text-slate-700 dark:bg-slate-950 dark:text-slate-300">
                                    <Quote className="h-4 w-4 shrink-0 text-slate-400" />
                                    <span className="whitespace-pre-line">{r.reason}</span>
                                </blockquote>
                                {r.decision_comment && (
                                    <p className="text-sm text-slate-600 dark:text-slate-400">
                                        <b>{r.status === "rejected" ? "Why rejected: " : "Note: "}</b>
                                        {r.decision_comment}
                                    </p>
                                )}

                                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3 dark:border-slate-800">
                                    <Trail r={r} />
                                    {action}
                                </div>
                                {(r.fee_reference || r.fee_refund_reference) && (
                                    <p className="text-[11px] text-slate-400">
                                        {r.fee_reference && `Fee receipt ${r.fee_reference}`}
                                        {r.fee_reference && r.fee_refund_reference && " · "}
                                        {r.fee_refund_reference && `Refund ${r.fee_refund_reference}`}
                                    </p>
                                )}
                            </li>
                        );
                    })}
                </ul>
            )}

            <Pager data={data} page={page} onPage={setPage} />

            {deciding && <DecideDialog recheck={deciding.recheck} decision={deciding.decision} onClose={() => setDeciding(null)} />}
            {feeAction && <FeeDialog recheck={feeAction.recheck} mode={feeAction.mode} onClose={() => setFeeAction(null)} />}
            {asking && studentId && <AskDialog studentId={studentId} onClose={() => setAsking(false)} />}
        </div>
    );
}
