"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Archive, ArrowLeft, CheckCircle2, MessageSquare, Pencil, Send, Trash2, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { ErrorState } from "@/components/feedback/ErrorState";
import { LoadingState } from "@/components/feedback/LoadingState";
import { Field, FormDialog, StatusBadge, formatDateTime } from "@/components/dashboard/question-bank/shared";
import { inventoryErrorMessage } from "@/hooks/useInventory";
import { RichText } from "@/components/dashboard/question-bank/RichText";
import { useArchiveQuestion, useDeleteQuestion, useMyScope, useQuestion, useQuestionHistory, useReviewQuestion, useSubmitQuestion } from "@/hooks/useQuestionBank";
import { CHOICE_TYPES, DIFFICULTY_LABELS, Question, ReviewDecision, TYPE_LABELS } from "@/types/QuestionBank";

const DECISION_LABELS: Record<ReviewDecision, string> = { approved: "Approved", changes_requested: "Sent back for changes", rejected: "Rejected" };
const LETTERS = "abcdefgh";
const ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii"];

/** Common review comments, one tap each. */
const QUICK_COMMENTS = [
    "The wording is unclear.",
    "More than one option could be correct.",
    "The answer or marking scheme is missing or wrong.",
    "The marks do not match the effort needed.",
    "Spelling or grammar needs fixing.",
];

function ReviewDialog({ question, decision, onClose }: { question: Question; decision: ReviewDecision | null; onClose: () => void }) {
    return decision ? <ReviewForm key={decision} question={question} decision={decision} onClose={onClose} /> : null;
}

function ReviewForm({ question, decision, onClose }: { question: Question; decision: ReviewDecision; onClose: () => void }) {
    const review = useReviewQuestion();
    const [comment, setComment] = useState("");
    const [error, setError] = useState<string | null>(null);
    const needsComment = decision !== "approved";
    const title = { approved: "Approve this question", changes_requested: "Send back for changes", rejected: "Reject this question" }[decision];
    return (
        <FormDialog
            open
            onOpenChange={(o) => !o && onClose()}
            title={title}
            description={decision === "approved" ? "It can then be used in examination papers." : "The author sees your comment."}
            submitLabel={{ approved: "Approve", changes_requested: "Send back", rejected: "Reject" }[decision]}
            pending={review.isPending}
            error={error}
            onSubmit={() => {
                if (needsComment && !comment.trim()) return setError("Write what should change, or why it is rejected.");
                setError(null);
                review.mutate({ id: question.id, decision, comment: comment.trim() }, { onSuccess: onClose, onError: (e) => setError(inventoryErrorMessage(e, "Could not save the decision")) });
            }}
        >
            {needsComment && (
                <div className="flex flex-wrap gap-1.5">
                    {QUICK_COMMENTS.map((c) => (
                        <button
                            key={c}
                            type="button"
                            onClick={() => setComment((cur) => (cur.trim() ? `${cur.trim()} ${c}` : c))}
                            className="rounded-full border border-slate-200 px-2.5 py-0.5 text-xs text-slate-600 hover:bg-slate-50 cursor-pointer dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
                        >
                            + {c.replace(/\.$/, "")}
                        </button>
                    ))}
                </div>
            )}
            <Field label={needsComment ? "Comment for the author" : "Comment (optional)"} htmlFor="rv-comment">
                <textarea
                    id="rv-comment"
                    autoFocus
                    maxLength={2000}
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-transparent px-3 py-2 text-sm min-h-[88px]"
                />
            </Field>
        </FormDialog>
    );
}

function Block({ label, children }: { label: string; children: React.ReactNode }) {
    return (
        <div className="space-y-1">
            <p className="text-xs font-semibold text-slate-500">{label}</p>
            <div className="whitespace-pre-wrap text-sm text-slate-800 dark:text-slate-200">{typeof children === "string" ? <RichText text={children} /> : children}</div>
        </div>
    );
}

export default function QuestionPage() {
    const { id } = useParams<{ id: string }>();
    const router = useRouter();
    const { data: question, isLoading, isError } = useQuestion(id);
    const history = useQuestionHistory(id);
    const scope = useMyScope();
    const submit = useSubmitQuestion();
    const archive = useArchiveQuestion();
    const remove = useDeleteQuestion();
    const [decision, setDecision] = useState<ReviewDecision | null>(null);
    const [deleting, setDeleting] = useState(false);
    const [archiving, setArchiving] = useState(false);

    if (isLoading) return <LoadingState className="py-20" />;
    if (isError || !question) return <ErrorState message="This question was not found, or you cannot see it." />;

    const manager = !!scope.data?.is_manager;
    const canEdit = (question.is_mine || manager) && (question.status === "draft" || question.status === "changes_requested");
    // The server lists every subject for the owner here, and only named subjects for a reviewer.
    const reviewsSubject = (scope.data?.can_review ?? []).some((s) => s.id === question.subject);
    const canReview = question.status === "submitted" && !question.is_mine && reviewsSubject;
    const canArchive = (question.is_mine || manager || reviewsSubject) && !["submitted", "archived"].includes(question.status);
    const canDelete = (question.is_mine || manager) && question.status === "draft" && !question.submitted_at;
    const lastReview = history.data?.reviews[0];
    const isChoice = CHOICE_TYPES.includes(question.question_type);

    // Reviews and saved versions, newest first, as one timeline.
    const timeline = [
        ...(history.data?.reviews ?? []).map((r) => ({ at: r.created_at, kind: "review" as const, r })),
        ...(history.data?.versions ?? []).map((v) => ({ at: v.created_at, kind: "version" as const, v })),
    ].sort((a, b) => b.at.localeCompare(a.at));

    return (
        <div className="mx-auto max-w-4xl space-y-5 pb-12">
            <Link href="/dashboard/question-bank" className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-sky-700">
                <ArrowLeft className="h-4 w-4" /> Question bank
            </Link>

            <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                    <h1 className="text-xl font-bold text-slate-900 dark:text-white">
                        {question.subject_name} <span className="font-semibold text-slate-400">· {question.level_name}</span>
                    </h1>
                    <p className="text-sm text-slate-500">
                        {question.chapter_name ? `${question.chapter_name}${question.topic_name ? ` › ${question.topic_name}` : ""} · ` : ""}
                        by {question.is_mine ? "you" : question.author_name || "unknown"} · version {question.version}
                    </p>
                </div>
                <StatusBadge status={question.status} />
            </div>

            {/* What to do now */}
            {canReview && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-sky-200 bg-sky-50/70 p-4 dark:border-sky-900 dark:bg-sky-950/30">
                    <p className="text-sm font-medium text-sky-900 dark:text-sky-200">Read the question and its answer, then decide.</p>
                    <div className="flex flex-wrap gap-2">
                        <Button onClick={() => setDecision("approved")} className="gap-1.5">
                            <CheckCircle2 className="h-4 w-4" /> Approve
                        </Button>
                        <Button variant="outline" onClick={() => setDecision("changes_requested")} className="gap-1.5">
                            <MessageSquare className="h-4 w-4" /> Send back
                        </Button>
                        <Button variant="outline" className="gap-1.5 text-red-600" onClick={() => setDecision("rejected")}>
                            <XCircle className="h-4 w-4" /> Reject
                        </Button>
                    </div>
                </div>
            )}
            {canEdit && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-sky-200 bg-sky-50/70 p-4 dark:border-sky-900 dark:bg-sky-950/30">
                    <p className="text-sm font-medium text-sky-900 dark:text-sky-200">
                        {question.status === "changes_requested" ? "Make the changes asked for, then submit it again." : "When it is ready, submit it for a reviewer to approve."}
                    </p>
                    <div className="flex gap-2">
                        <Button asChild variant="outline" className="gap-1.5">
                            <Link href={`/dashboard/question-bank/${question.id}/edit`}>
                                <Pencil className="h-4 w-4" /> Edit
                            </Link>
                        </Button>
                        <Button disabled={submit.isPending} onClick={() => submit.mutate(question.id)} className="gap-1.5">
                            <Send className="h-4 w-4" /> Submit for review
                        </Button>
                    </div>
                </div>
            )}
            {question.status === "submitted" && !canReview && (
                <p className="rounded-2xl bg-slate-50 p-4 text-sm text-slate-600 dark:bg-slate-900 dark:text-slate-400">
                    Waiting for a reviewer of {question.subject_name}.{question.is_mine && " You cannot review your own question."}
                </p>
            )}

            {question.status === "changes_requested" && lastReview?.decision === "changes_requested" && (
                <div className="rounded-2xl border border-orange-300 bg-orange-50 p-4 text-sm dark:border-orange-500/30 dark:bg-orange-500/10">
                    <p className="font-semibold">{lastReview.reviewer_name || "The reviewer"} asked for changes:</p>
                    <p className="whitespace-pre-wrap">{lastReview.comment}</p>
                </div>
            )}

            {/* The question as students see it */}
            <section className="space-y-2">
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-semibold">
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-700 dark:bg-slate-800 dark:text-slate-300">{TYPE_LABELS[question.question_type]}</span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-700 dark:bg-slate-800 dark:text-slate-300">{DIFFICULTY_LABELS[question.difficulty]}</span>
                    {question.status === "approved" && (
                        <span className="rounded-full bg-amber-50 px-2 py-0.5 text-amber-700 dark:bg-amber-950/50 dark:text-amber-300">
                            {question.times_used ? `Used in ${question.times_used} ${question.times_used === 1 ? "paper" : "papers"}, last in ${question.last_used_in}` : "Not used in a paper yet"}
                        </span>
                    )}
                </div>
                <div className="space-y-2 rounded-2xl border border-slate-200 bg-white p-6 font-serif text-[16px] text-black dark:border-slate-700">
                    <div className="flex gap-3">
                        <RichText className="flex-1" text={question.body} />
                        <span className="shrink-0 font-semibold">[{Number(question.marks)}]</span>
                    </div>
                    {isChoice && (
                        <ol className="grid gap-x-8 gap-y-1 pl-2 sm:grid-cols-2">
                            {question.options.map((o, i) => (
                                <li key={i}>
                                    ({LETTERS[i]}) <RichText text={o.text} />
                                </li>
                            ))}
                        </ol>
                    )}
                    {question.parts.length > 0 && (
                        <div className="space-y-1.5 pl-4">
                            {question.parts_to_attempt && <p className="text-sm italic">Answer any {question.parts_to_attempt} of the following.</p>}
                            {question.parts.map((p, i) => (
                                <div key={i}>
                                    <div className="flex gap-2">
                                        <span className="w-8 shrink-0">({ROMAN[i]})</span>
                                        <RichText className="flex-1" text={p.body} />
                                        <span>[{Number(p.marks)}]</span>
                                    </div>
                                    {p.options.length > 0 && (
                                        <p className="pl-10 text-sm">{p.options.map((o, j) => `(${LETTERS[j]}) ${o.text}`).join("    ")}</p>
                                    )}
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            </section>

            {/* Answer, kept apart */}
            <section className="space-y-3 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-5 dark:border-emerald-900 dark:bg-emerald-950/10">
                <p className="text-sm font-semibold text-emerald-800 dark:text-emerald-300">Answer (only in the answer key)</p>
                {isChoice && (
                    <p className="text-sm text-slate-800 dark:text-slate-200">
                        Correct:{" "}
                        <b>
                            {question.options
                                .map((o, i) => (o.is_correct ? `(${LETTERS[i]}) ${o.text}` : null))
                                .filter(Boolean)
                                .join(", ") || "not marked"}
                        </b>
                    </p>
                )}
                {question.parts.map((p, i) => (
                    <Block key={i} label={`Part (${ROMAN[i]})`}>
                        {p.options.length > 0
                            ? `Correct: ${p.options.map((o, j) => (o.is_correct ? `(${LETTERS[j]}) ${o.text}` : null)).filter(Boolean).join(", ")}`
                            : p.answer}
                        {p.marking_scheme && `\nHow to mark: ${p.marking_scheme}`}
                    </Block>
                ))}
                {question.answer && <Block label={isChoice ? "Note" : "Expected answer"}>{question.answer}</Block>}
                {question.marking_scheme && <Block label="How to mark">{question.marking_scheme}</Block>}
                {question.explanation && <Block label="Explanation">{question.explanation}</Block>}
                {question.learning_outcome && <Block label="Learning outcome">{question.learning_outcome}</Block>}
            </section>

            {/* History */}
            <section className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
                <h2 className="font-semibold text-slate-900 dark:text-white">History</h2>
                {history.isLoading ? (
                    <LoadingState className="py-4" />
                ) : timeline.length === 0 ? (
                    <p className="text-sm text-slate-500">Nothing yet.</p>
                ) : (
                    <ol className="space-y-3 border-l-2 border-slate-200 pl-4 dark:border-slate-800">
                        {timeline.map((e, i) => (
                            <li key={i} className="relative text-sm">
                                <span className={`absolute -left-[22px] top-1 h-2.5 w-2.5 rounded-full ${e.kind === "review" ? (e.r.decision === "approved" ? "bg-emerald-500" : e.r.decision === "rejected" ? "bg-red-500" : "bg-orange-400") : "bg-slate-300"}`} />
                                {e.kind === "review" ? (
                                    <>
                                        <p>
                                            <b>{DECISION_LABELS[e.r.decision]}</b> by {e.r.reviewer_name || "a reviewer"} (version {e.r.version})
                                        </p>
                                        {e.r.comment && <p className="whitespace-pre-wrap text-slate-600 dark:text-slate-400">“{e.r.comment}”</p>}
                                    </>
                                ) : (
                                    <p className="text-slate-600 dark:text-slate-400">Version {e.v.number} saved</p>
                                )}
                                <p className="text-xs text-slate-400">{formatDateTime(e.at)}</p>
                            </li>
                        ))}
                    </ol>
                )}
            </section>

            {(canArchive || canDelete) && (
                <div className="flex flex-wrap gap-2 border-t border-slate-200 pt-4 dark:border-slate-800">
                    {canArchive && (
                        <Button variant="ghost" size="sm" disabled={archive.isPending} onClick={() => setArchiving(true)} className="gap-1.5 text-slate-600">
                            <Archive className="h-4 w-4" /> Archive
                        </Button>
                    )}
                    {canDelete && (
                        <Button variant="ghost" size="sm" className="gap-1.5 text-red-600" onClick={() => setDeleting(true)}>
                            <Trash2 className="h-4 w-4" /> Delete draft
                        </Button>
                    )}
                </div>
            )}

            <ReviewDialog question={question} decision={decision} onClose={() => setDecision(null)} />
            <ConfirmationDialog
                open={archiving}
                onOpenChange={setArchiving}
                title="Archive this question?"
                description="It will no longer be offered for new papers. Papers that already use it keep it."
                confirmLabel="Archive"
                isLoading={archive.isPending}
                onConfirm={() => archive.mutate(question.id, { onSettled: () => setArchiving(false) })}
            />
            <ConfirmationDialog
                open={deleting}
                onOpenChange={setDeleting}
                title="Delete this draft?"
                description="It has never been submitted, so nothing else refers to it. This cannot be undone."
                confirmLabel="Delete"
                isLoading={remove.isPending}
                onConfirm={() => remove.mutate(question.id, { onSuccess: () => router.push("/dashboard/question-bank"), onSettled: () => setDeleting(false) })}
            />
        </div>
    );
}
