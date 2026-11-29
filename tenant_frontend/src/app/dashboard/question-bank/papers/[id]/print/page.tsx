"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { ArrowLeft, Printer } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/feedback/ErrorState";
import { LoadingState } from "@/components/feedback/LoadingState";
import { usePrintablePaper } from "@/hooks/useQuestionBank";
import { inventoryErrorMessage } from "@/hooks/useInventory";
import { useInstitutionProfile } from "@/hooks/useProfile";
import { RichText } from "@/components/dashboard/question-bank/RichText";
import type { PrintedQuestion } from "@/types/QuestionBank";

const LETTERS = "abcdefgh";
const ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii"];

const hours = (minutes: number) => {
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return h && m ? `${h} hr ${m} min` : h ? `${h} ${h === 1 ? "hour" : "hours"}` : `${m} minutes`;
};

/** "5 × 1 = 5 marks" when the marks are all equal, else the total; for "any N" sections, N questions' marks. */
function sectionMarks(marks: number[], attempt?: number | null) {
    if (attempt && marks.length) {
        return `Answer any ${attempt} of ${marks.length} · ${attempt} × ${marks[0]} = ${attempt * marks[0]} marks`;
    }
    const total = marks.reduce((a, b) => a + b, 0);
    return marks.length > 1 && marks.every((m) => m === marks[0]) ? `${marks.length} × ${marks[0]} = ${total} marks` : `${total} marks`;
}

function Options({ options, correct, withAnswers, indent }: { options: string[]; correct?: number[]; withAnswers: boolean; indent: string }) {
    if (!options.length) return null;
    const longest = Math.max(0, ...options.map((o) => o.length));
    const cols = longest <= 18 ? "grid-cols-4" : longest <= 40 ? "grid-cols-2" : "grid-cols-1";
    return (
        <ol className={`mt-1.5 grid gap-x-6 gap-y-1 pr-10 ${indent} ${cols}`}>
            {options.map((option, i) => {
                const right = withAnswers && correct?.includes(i);
                return (
                    <li key={i} className={right ? "font-bold" : ""}>
                        ({LETTERS[i]}) <RichText text={option} />
                        {right && " ✓"}
                    </li>
                );
            })}
        </ol>
    );
}

function AnswerNotes({ correct, answer, scheme, indent }: { correct?: number[]; answer?: string; scheme?: string; indent: string }) {
    if (!answer && !scheme && !(correct && correct.length)) return null;
    return (
        <div className={`mr-10 mt-2 space-y-1 border-l-4 border-slate-300 pl-3 text-sm ${indent}`}>
            {correct && correct.length > 0 && (
                <p>
                    <b>Answer:</b> ({correct.map((i) => LETTERS[i]).join("), (")})
                </p>
            )}
            {answer && (
                <p className="whitespace-pre-wrap">
                    <b>Answer:</b> <RichText text={answer} />
                </p>
            )}
            {scheme && (
                <p className="whitespace-pre-wrap">
                    <b>How to mark:</b> <RichText text={scheme} />
                </p>
            )}
        </div>
    );
}

/** One question: its text and marks, options or parts, and (in the answer key) its answers. */
function QuestionBlock({ q, withAnswers, showNumber }: { q: PrintedQuestion; withAnswers: boolean; showNumber: boolean }) {
    const parts = q.parts ?? [];
    return (
        <div>
            <div className="flex gap-3">
                <span className="w-7 shrink-0 font-bold">{showNumber ? `${q.number}.` : ""}</span>
                <RichText className="flex-1" text={q.body} />
                <span className="w-10 shrink-0 text-right font-semibold">[{Number(q.marks)}]</span>
            </div>
            <Options options={q.options} correct={q.correct} withAnswers={withAnswers} indent="pl-10" />
            {parts.length > 0 && (
                <div className="mt-2 space-y-2 pl-10">
                    {q.parts_to_attempt && <p className="text-sm italic">Answer any {q.parts_to_attempt} of the following.</p>}
                    {parts.map((p, i) => (
                        <div key={i} className="break-inside-avoid">
                            <div className="flex gap-2">
                                <span className="w-8 shrink-0">({ROMAN[i]})</span>
                                <RichText className="flex-1" text={p.body} />
                                <span className="w-10 shrink-0 text-right">[{Number(p.marks)}]</span>
                            </div>
                            <Options options={p.options} correct={p.correct} withAnswers={withAnswers} indent="pl-10" />
                            {withAnswers && <AnswerNotes correct={p.options.length ? p.correct : undefined} answer={p.answer} scheme={p.marking_scheme} indent="ml-10" />}
                        </div>
                    ))}
                </div>
            )}
            {withAnswers && (
                <AnswerNotes correct={q.options.length ? q.correct : undefined} answer={q.answer} scheme={q.marking_scheme} indent="ml-10" />
            )}
        </div>
    );
}

/** The paper as it is printed, or (``?key=1``) its answer key. Opening either is logged on the server. */
export default function PrintPaperPage() {
    const { id } = useParams<{ id: string }>();
    const withAnswers = useSearchParams().get("key") === "1";
    const { data: paper, isLoading, isError, error } = usePrintablePaper(id, withAnswers);
    const { data: institution } = useInstitutionProfile();

    if (isLoading) return <LoadingState className="py-20" />;
    if (isError || !paper) return <ErrorState message={inventoryErrorMessage(error, "This paper cannot be opened yet.")} />;

    const instructions = paper.instructions
        .split("\n")
        .map((l) => l.trim().replace(/^\d+[.)]\s*/, ""))
        .filter(Boolean);
    const hasChoice = paper.sections.some((s) => s.attempt_count || s.questions.some((q) => q.alternative || q.parts_to_attempt));

    return (
        <div className="space-y-4">
            <style jsx global>{`
                @media print {
                    @page { size: A4 portrait; margin: 14mm; }
                    body { background: white !important; }
                    nav, header, aside, .no-print { display: none !important; }
                }
            `}</style>

            <div className="no-print mx-auto flex max-w-3xl flex-wrap items-center gap-3">
                <Link href={`/dashboard/question-bank/papers/${id}`} className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-sky-700">
                    <ArrowLeft className="h-4 w-4" /> Back to the paper
                </Link>
                <Link href={`/dashboard/question-bank/papers/${id}/print${withAnswers ? "" : "?key=1"}`} className="text-sm font-medium text-sky-700 hover:underline dark:text-sky-300">
                    {withAnswers ? "Show the question paper" : "Show the answer key"}
                </Link>
                <Button className="ml-auto gap-1.5" onClick={() => window.print()}>
                    <Printer className="h-4 w-4" /> Print
                </Button>
                {!paper.is_frozen && (
                    <p className="w-full rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                        Not approved yet: this is a working copy and is marked so when printed.
                    </p>
                )}
            </div>

            <article className="relative mx-auto max-w-3xl space-y-6 rounded-2xl border border-slate-200 bg-white p-10 font-serif text-[15px] leading-relaxed text-black print:max-w-none print:rounded-none print:border-0 print:p-0">
                {!paper.is_frozen && (
                    <div className="pointer-events-none absolute inset-0 flex items-center justify-center overflow-hidden" aria-hidden>
                        <span className="-rotate-30 select-none text-6xl font-black uppercase tracking-widest text-slate-200/70">Working copy</span>
                    </div>
                )}

                <header className="relative space-y-2 text-center">
                    {institution?.name && <p className="text-lg font-bold uppercase tracking-wide">{institution.name}</p>}
                    <p className="text-sm font-semibold uppercase tracking-wider">{paper.examination}</p>
                    <h1 className="text-2xl font-bold">
                        {paper.subject}
                        {withAnswers && <span className="ml-2 rounded border-2 border-black px-2 align-middle text-base">ANSWER KEY</span>}
                    </h1>
                    <p className="font-semibold">
                        {paper.level} · Set {paper.set_label}
                    </p>
                    <div className="flex justify-between border-y-2 border-black py-1.5 text-sm font-semibold">
                        <span>Time allowed: {hours(paper.duration_minutes)}</span>
                        <span>Maximum marks: {Number(paper.total_marks)}</span>
                    </div>
                    {!withAnswers && (
                        <div className="flex flex-wrap justify-between gap-4 pt-2 text-left text-sm">
                            <span>Name: ______________________________</span>
                            <span>Roll no.: ______________</span>
                        </div>
                    )}
                </header>

                {(instructions.length > 0 || hasChoice) && !withAnswers && (
                    <section className="relative space-y-1">
                        <h2 className="font-bold underline underline-offset-2">General Instructions</h2>
                        <ol className="list-decimal space-y-0.5 pl-6 text-sm">
                            {instructions.map((line, i) => (
                                <li key={i}>{line}</li>
                            ))}
                            {hasChoice && <li>Where a question has an internal choice (OR), answer only one of the two.</li>}
                        </ol>
                    </section>
                )}

                {paper.sections.map((section) => (
                    <section key={section.title} className="relative space-y-3">
                        <div className="border-b border-black pb-1 text-center">
                            <h2 className="text-base font-bold uppercase tracking-wider">{section.title}</h2>
                            <p className="text-xs font-semibold">({sectionMarks(section.questions.map((q) => Number(q.marks)), section.attempt_count)})</p>
                        </div>
                        {section.instructions && <p className="text-sm italic">{section.instructions}</p>}
                        <ol className="space-y-4">
                            {section.questions.map((q) => (
                                <li key={q.number} className="break-inside-avoid">
                                    <QuestionBlock q={q} withAnswers={withAnswers} showNumber />
                                    {q.alternative && (
                                        <>
                                            <p className="my-2 text-center text-sm font-bold tracking-[0.3em]">OR</p>
                                            <QuestionBlock q={q.alternative} withAnswers={withAnswers} showNumber={false} />
                                        </>
                                    )}
                                </li>
                            ))}
                        </ol>
                    </section>
                ))}

                <p className="relative pt-4 text-center text-sm font-bold tracking-[0.3em]">*** END OF {withAnswers ? "ANSWER KEY" : "QUESTION PAPER"} ***</p>
            </article>
        </div>
    );
}
