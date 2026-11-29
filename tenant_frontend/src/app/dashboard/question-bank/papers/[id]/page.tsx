"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { AlertTriangle, ArrowLeft, Check, CheckCircle2, Clock, Eye, FileKey, Lock, Plus, Printer, Search, Sparkles, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { ErrorState } from "@/components/feedback/ErrorState";
import { LoadingState } from "@/components/feedback/LoadingState";
import { Field, FILTER_SELECT_CLASS, FormDialog, formatDateTime } from "@/components/dashboard/question-bank/shared";
import { inventoryErrorMessage } from "@/hooks/useInventory";
import { RichText } from "@/components/dashboard/question-bank/RichText";
import {
    useAddPaperQuestion, useAddRule, useApprovePaper, useAutofillPaper, useChapters, useDeletePaper, useDeleteRule,
    useDeleteSection, usePaper, usePaperAccessLog, usePaperCandidates, useReleasePaper, useRemovePaperQuestion,
    useSaveSection, useSchedulePaper, useSendBackPaper, useSubmitPaper, useWithdrawPaper,
} from "@/hooks/useQuestionBank";
import { usePermissions } from "@/providers/PermissionProvider";
import { DIFFICULTY_LABELS, Difficulty, PaperItem, PaperSection, QuestionPaper, QuestionType, TYPE_LABELS } from "@/types/QuestionBank";

const DIFFICULTY_STYLE: Record<Difficulty, string> = {
    easy: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300",
    medium: "bg-sky-50 text-sky-700 dark:bg-sky-950/50 dark:text-sky-300",
    hard: "bg-violet-50 text-violet-700 dark:bg-violet-950/50 dark:text-violet-300",
};

function Chip({ children, className = "" }: { children: React.ReactNode; className?: string }) {
    return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${className}`}>{children}</span>;
}

const STAGES = [
    { key: "draft", label: "Prepare" },
    { key: "submitted", label: "Approval" },
    { key: "approved", label: "Approved" },
    { key: "released", label: "Released" },
] as const;

/** Prepare → Approval → Approved → Released, with the current stage highlighted. */
function Lifecycle({ paper }: { paper: QuestionPaper }) {
    if (paper.status === "withdrawn") {
        return (
            <div className="flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
                <X className="mt-0.5 h-4 w-4 shrink-0" />
                <span>
                    <b>Withdrawn.</b> {paper.withdraw_reason}
                </span>
            </div>
        );
    }
    const at = STAGES.findIndex((s) => s.key === paper.status);
    return (
        <ol className="flex items-center gap-1 text-xs sm:text-sm" aria-label="Paper stage">
            {STAGES.map((s, i) => (
                <li key={s.key} className="flex flex-1 items-center gap-1">
                    <span
                        className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                            i < at || (i === at && s.key === "released")
                                ? "bg-emerald-600 text-white"
                                : i === at
                                  ? "bg-sky-600 text-white ring-4 ring-sky-100 dark:ring-sky-950"
                                  : "bg-slate-200 text-slate-500 dark:bg-slate-800"
                        }`}
                    >
                        {i < at || (i === at && s.key === "released") ? <Check className="h-3.5 w-3.5" /> : i + 1}
                    </span>
                    <span className={`whitespace-nowrap font-semibold ${i === at ? "text-slate-900 dark:text-white" : "text-slate-500"}`}>{s.label}</span>
                    {i < STAGES.length - 1 && <span className={`mx-1 h-0.5 flex-1 rounded ${i < at ? "bg-emerald-500" : "bg-slate-200 dark:bg-slate-800"}`} />}
                </li>
            ))}
        </ol>
    );
}

/** A blueprint rule written as a sentence: "Pick 5 MCQs, easy, from Chapter 3, 1 mark each". */
function RuleForm({ paper, section, onDone }: { paper: QuestionPaper; section: PaperSection; onDone: () => void }) {
    const add = useAddRule();
    const chapters = useChapters(paper.subject);
    const [count, setCount] = useState("5");
    const [type, setType] = useState("");
    const [difficulty, setDifficulty] = useState("");
    const [chapter, setChapter] = useState("");
    const [marks, setMarks] = useState("");
    const countOk = /^\d+$/.test(count) && Number(count) >= 1;
    const marksOk = !marks.trim() || /^\d+(\.5)?$/.test(marks.trim());
    return (
        <form
            className="space-y-2 rounded-xl border border-dashed border-sky-300 bg-sky-50/40 p-3 dark:border-sky-800 dark:bg-sky-950/20"
            onSubmit={(e) => {
                e.preventDefault();
                if (!countOk || !marksOk) return;
                add.mutate(
                    { section: section.id, count: Number(count), question_type: type, difficulty, chapter: chapter || null, marks: marks.trim() || null },
                    { onSuccess: onDone }
                );
            }}
        >
            <div className="flex flex-wrap items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
                <span>Pick</span>
                <Input aria-label="How many" className="h-9 w-16 text-center font-semibold" inputMode="numeric" value={count} onChange={(e) => setCount(e.target.value)} />
                <select aria-label="Type" className={FILTER_SELECT_CLASS} value={type} onChange={(e) => setType(e.target.value)}>
                    <option value="">questions of any type</option>
                    {(Object.keys(TYPE_LABELS) as QuestionType[]).map((t) => (
                        <option key={t} value={t}>
                            {TYPE_LABELS[t]}
                        </option>
                    ))}
                </select>
                <select aria-label="Difficulty" className={FILTER_SELECT_CLASS} value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                    <option value="">any difficulty</option>
                    {(Object.keys(DIFFICULTY_LABELS) as Difficulty[]).map((d) => (
                        <option key={d} value={d}>
                            {DIFFICULTY_LABELS[d].toLowerCase()}
                        </option>
                    ))}
                </select>
                <span>from</span>
                <select aria-label="Chapter" className={FILTER_SELECT_CLASS} value={chapter} onChange={(e) => setChapter(e.target.value)}>
                    <option value="">any chapter</option>
                    {(chapters.data ?? []).map((c) => (
                        <option key={c.id} value={c.id}>
                            {c.name}
                        </option>
                    ))}
                </select>
                <span>at</span>
                <Input aria-label="Marks each" placeholder="?" className="h-9 w-16 text-center" inputMode="decimal" value={marks} onChange={(e) => setMarks(e.target.value)} />
                <span>marks each</span>
            </div>
            {!countOk && <p className="text-xs text-rose-600">Enter how many questions, 1 or more.</p>}
            {!marksOk && <p className="text-xs text-rose-600">Marks must be a whole or half number, like 2 or 2.5.</p>}
            <div className="flex gap-2">
                <Button type="submit" size="sm" disabled={add.isPending || !countOk || !marksOk}>
                    Add rule
                </Button>
                <Button type="button" size="sm" variant="ghost" onClick={onDone}>
                    Cancel
                </Button>
            </div>
        </form>
    );
}

/** What the picker adds: questions to a section, or one "OR" choice for a question already in it. */
type Picking = { section: PaperSection; alternativeOf?: PaperItem } | null;

function PickerDialog({ paper, picking, onClose }: { paper: QuestionPaper; picking: Picking; onClose: () => void }) {
    const [search, setSearch] = useState("");
    const [type, setType] = useState("");
    const [difficulty, setDifficulty] = useState("");
    const [unused, setUnused] = useState(false);
    const [added, setAdded] = useState(0);
    const alt = picking?.alternativeOf;
    const candidates = usePaperCandidates(picking ? paper.id : "", {
        search,
        question_type: type,
        difficulty,
        chapter: "",
        unused: unused ? "true" : "",
        marks: alt ? String(Number(alt.marks)) : "",
    });
    const add = useAddPaperQuestion();
    if (!picking) return null;
    const section = picking.section;
    const results = candidates.data?.results ?? [];
    return (
        <FormDialog
            open
            wide
            onOpenChange={(o) => !o && onClose()}
            title={alt ? `Choose the "OR" question for question ${section.items.filter((i) => !i.alternative_of).findIndex((i) => i.id === alt.id) + 1}` : `Add questions to ${section.title}`}
            description={
                alt
                    ? `Students answer either question. Only questions carrying the same ${Number(alt.marks)} marks are shown.`
                    : "Approved questions of this subject that are not already in this paper."
            }
            submitLabel={alt ? "Cancel" : added > 0 ? `Done (${added} added)` : "Done"}
            onSubmit={onClose}
        >
            <div className="flex flex-wrap gap-2">
                <div className="relative min-w-[200px] flex-1">
                    <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <Input aria-label="Search" placeholder="Search the question text" value={search} onChange={(e) => setSearch(e.target.value)} className="pl-8" />
                </div>
                <select aria-label="Type" className={FILTER_SELECT_CLASS} value={type} onChange={(e) => setType(e.target.value)}>
                    <option value="">Any type</option>
                    {(Object.keys(TYPE_LABELS) as QuestionType[]).map((t) => (
                        <option key={t} value={t}>
                            {TYPE_LABELS[t]}
                        </option>
                    ))}
                </select>
                <select aria-label="Difficulty" className={FILTER_SELECT_CLASS} value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                    <option value="">Any difficulty</option>
                    {(Object.keys(DIFFICULTY_LABELS) as Difficulty[]).map((d) => (
                        <option key={d} value={d}>
                            {DIFFICULTY_LABELS[d]}
                        </option>
                    ))}
                </select>
                <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={unused} onChange={(e) => setUnused(e.target.checked)} /> Never used before
                </label>
            </div>
            {candidates.isLoading ? (
                <LoadingState className="py-6" />
            ) : results.length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-500">No approved question matches. Try fewer filters, or approve more questions in the bank.</p>
            ) : (
                <ul className="max-h-[55vh] space-y-2 overflow-y-auto pr-1">
                    {results.map((q) => (
                        <li key={q.id} className="flex items-start gap-3 rounded-xl border border-slate-200 p-3 text-sm dark:border-slate-800">
                            <div className="min-w-0 flex-1 space-y-1.5">
                                <RichText className="block text-slate-900 dark:text-white" text={q.body} />
                                <div className="flex flex-wrap gap-1">
                                    <Chip className="bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">{TYPE_LABELS[q.question_type]}</Chip>
                                    <Chip className={DIFFICULTY_STYLE[q.difficulty]}>{DIFFICULTY_LABELS[q.difficulty]}</Chip>
                                    {q.chapter_name && <Chip className="bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400">{q.chapter_name}</Chip>}
                                    <Chip className={q.times_used ? "bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-300" : "bg-slate-50 text-slate-500 dark:bg-slate-900"}>
                                        {q.times_used ? `Used ${q.times_used}×, last in ${q.last_used_in}` : "Never used"}
                                    </Chip>
                                </div>
                            </div>
                            <span className="shrink-0 text-sm font-bold text-slate-900 dark:text-white">{Number(q.marks)} m</span>
                            <Button
                                type="button"
                                size="sm"
                                disabled={add.isPending}
                                onClick={() =>
                                    add.mutate(
                                        { id: paper.id, body: { section: section.id, question: q.id, ...(alt ? { alternative_of: alt.id } : {}) } },
                                        { onSuccess: () => (alt ? onClose() : setAdded((n) => n + 1)) }
                                    )
                                }
                                className="shrink-0 gap-1"
                            >
                                <Plus className="h-3.5 w-3.5" /> {alt ? "Use as OR" : "Add"}
                            </Button>
                        </li>
                    ))}
                </ul>
            )}
        </FormDialog>
    );
}

/** What a student can score in a section: each main question once ("OR" choices do not add), or N of them. */
function sectionMarks(section: PaperSection) {
    const mains = section.items.filter((i) => !i.alternative_of);
    if (section.attempt_count && mains.length) return Number(mains[0].marks) * Math.min(section.attempt_count, mains.length);
    return mains.reduce((sum, i) => sum + Number(i.marks), 0);
}

/** "Students answer all of them" or "any [N]" for one section. */
function AttemptSetting({ section, editable }: { section: PaperSection; editable: boolean }) {
    const save = useSaveSection();
    const mains = section.items.filter((i) => !i.alternative_of);
    const hasOr = section.items.some((i) => i.alternative_of);
    const [count, setCount] = useState(String(section.attempt_count ?? Math.max(1, mains.length - 1)));
    const set = (value: number | null) => save.mutate({ id: section.id, input: { attempt_count: value } });
    if (!editable) {
        return section.attempt_count ? (
            <p className="text-sm text-slate-700 dark:text-slate-300">
                Students answer any <b>{section.attempt_count}</b> of these {mains.length} questions.
            </p>
        ) : null;
    }
    return (
        <div className="flex flex-wrap items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
            <span>Students answer</span>
            <select
                aria-label="Students answer"
                className={FILTER_SELECT_CLASS}
                value={section.attempt_count ? "some" : "all"}
                disabled={save.isPending || (hasOr && !section.attempt_count)}
                onChange={(e) => set(e.target.value === "all" ? null : Number(count) || 1)}
            >
                <option value="all">every question</option>
                <option value="some">only some questions</option>
            </select>
            {section.attempt_count ? (
                <>
                    <span>: any</span>
                    <Input
                        aria-label="How many questions students answer"
                        className="h-9 w-16 text-center font-semibold"
                        inputMode="numeric"
                        value={count}
                        onChange={(e) => setCount(e.target.value)}
                        onBlur={() => Number(count) >= 1 && Number(count) !== section.attempt_count && set(Number(count))}
                    />
                    <span>of {mains.length}</span>
                </>
            ) : (
                hasOr && <span className="text-xs text-slate-500">(not with &quot;OR&quot; questions in the section)</span>
            )}
        </div>
    );
}

function SectionCard({ paper, section, editable, onPick }: { paper: QuestionPaper; section: PaperSection; editable: boolean; onPick: (alternativeOf?: PaperItem) => void }) {
    const removeRule = useDeleteRule();
    const removeItem = useRemovePaperQuestion();
    const removeSection = useDeleteSection();
    const autofill = useAutofillPaper();
    const [addingRule, setAddingRule] = useState(false);
    const [confirmDelete, setConfirmDelete] = useState(false);
    const marks = sectionMarks(section);
    const mains = section.items.filter((i) => !i.alternative_of);
    const alternatives = new Map(section.items.filter((i) => i.alternative_of).map((i) => [i.alternative_of as string, i]));
    const short = (paper.blueprint?.rules ?? []).filter((r) => r.section === section.title && r.available < r.needed);

    const row = (item: PaperItem, label: string, isAlt: boolean) => (
        <div className={`flex items-start gap-3 py-3 text-sm ${isAlt ? "pl-9" : ""}`}>
            {!isAlt && <span className="w-6 shrink-0 font-semibold text-slate-400">{label}</span>}
            <div className="min-w-0 flex-1 space-y-1.5">
                <RichText className="block text-slate-900 dark:text-white" text={item.body} />
                <div className="flex flex-wrap gap-1">
                    <Chip className="bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">{TYPE_LABELS[item.question_type]}</Chip>
                    <Chip className={DIFFICULTY_STYLE[item.difficulty]}>{DIFFICULTY_LABELS[item.difficulty]}</Chip>
                    {item.part_count > 0 && <Chip className="bg-teal-50 text-teal-700 dark:bg-teal-950/50 dark:text-teal-300">{item.part_count} parts</Chip>}
                    {item.chapter_name && <Chip className="bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400">{item.chapter_name}</Chip>}
                    {item.question_status !== "approved" && <Chip className="bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300">No longer approved</Chip>}
                </div>
                {editable && !isAlt && !alternatives.has(item.id) && !section.attempt_count && (
                    <button type="button" onClick={() => onPick(item)} className="inline-flex items-center gap-1 text-xs font-semibold text-sky-700 hover:underline cursor-pointer dark:text-sky-300">
                        <Plus className="h-3 w-3" /> Add an &quot;OR&quot; choice
                    </button>
                )}
            </div>
            <span className="shrink-0 text-base font-bold text-slate-900 dark:text-white">{Number(item.marks)}</span>
            {editable && (
                <Button
                    size="sm"
                    variant="ghost"
                    aria-label={isAlt ? `Remove the OR choice of question ${label}` : `Remove question ${label}`}
                    title={!isAlt && alternatives.has(item.id) ? "Removes its OR choice too" : undefined}
                    disabled={removeItem.isPending}
                    onClick={() => removeItem.mutate({ id: paper.id, item: item.id })}
                    className="h-8 w-8 shrink-0 p-0 text-slate-400 hover:text-red-600"
                >
                    <X className="h-4 w-4" />
                </Button>
            )}
        </div>
    );

    return (
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-bold text-slate-900 dark:text-white">{section.title}</h2>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    {mains.length} {mains.length === 1 ? "question" : "questions"}
                    {alternatives.size > 0 ? ` (+${alternatives.size} OR)` : ""} · {marks} marks
                </span>
                {editable && (
                    <Button size="sm" variant="ghost" className="ml-auto h-8 gap-1 text-slate-500 hover:text-red-600" onClick={() => setConfirmDelete(true)}>
                        <Trash2 className="h-3.5 w-3.5" /> Delete section
                    </Button>
                )}
            </div>
            {section.instructions && <p className="text-sm italic text-slate-600 dark:text-slate-400">{section.instructions}</p>}
            <AttemptSetting key={`${section.id}-${section.attempt_count}`} section={section} editable={editable} />

            {/* Blueprint */}
            <div className="space-y-2 rounded-xl bg-slate-50 p-3 dark:bg-slate-950">
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">Blueprint</p>
                    {editable && section.rules.length > 0 && (
                        <Button size="sm" disabled={autofill.isPending} onClick={() => autofill.mutate({ id: paper.id, body: { section: section.id } })} className="h-8 gap-1.5">
                            <Sparkles className="h-3.5 w-3.5" />
                            {autofill.isPending ? "Choosing…" : "Fill from blueprint"}
                        </Button>
                    )}
                </div>
                {section.rules.length === 0 ? (
                    <p className="text-sm text-slate-500">
                        No rules: questions are chosen by hand. {editable && "Add a rule to let the system pick questions to a plan."}
                    </p>
                ) : (
                    <ul className="flex flex-wrap gap-2">
                        {section.rules.map((r) => (
                            <li key={r.id} className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                                {r.description}
                                {editable && (
                                    <button type="button" aria-label="Remove rule" className="text-slate-400 hover:text-red-600" onClick={() => removeRule.mutate(r.id)}>
                                        <X className="h-3.5 w-3.5" />
                                    </button>
                                )}
                            </li>
                        ))}
                    </ul>
                )}
                {short.map((r) => (
                    <p key={r.rule} className="flex items-center gap-1.5 text-xs font-medium text-amber-700 dark:text-amber-400">
                        <AlertTriangle className="h-3.5 w-3.5" /> A rule needs {r.needed} questions but only {r.available} approved ones match. Add or approve more in the bank.
                    </p>
                ))}
                {editable &&
                    (addingRule ? (
                        <RuleForm paper={paper} section={section} onDone={() => setAddingRule(false)} />
                    ) : (
                        <button type="button" onClick={() => setAddingRule(true)} className="inline-flex items-center gap-1 text-xs font-semibold text-sky-700 hover:underline cursor-pointer dark:text-sky-300">
                            <Plus className="h-3.5 w-3.5" /> Add a rule
                        </button>
                    ))}
            </div>

            {/* Questions */}
            {mains.length === 0 ? (
                <p className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-sm text-slate-500 dark:border-slate-800">
                    No questions yet.{editable && " Pick them by hand, or add a rule and fill from the blueprint."}
                </p>
            ) : (
                <ol className="divide-y divide-slate-100 dark:divide-slate-800">
                    {mains.map((item, index) => {
                        const alt = alternatives.get(item.id);
                        return (
                            <li key={item.id}>
                                {row(item, `${index + 1}.`, false)}
                                {alt && (
                                    <>
                                        <p className="pl-9 text-xs font-bold tracking-widest text-slate-500">OR</p>
                                        {row(alt, `${index + 1}`, true)}
                                    </>
                                )}
                            </li>
                        );
                    })}
                </ol>
            )}
            {editable && (
                <Button variant="outline" onClick={() => onPick()} className="w-full gap-1.5 border-dashed">
                    <Plus className="h-4 w-4" /> Add questions from the bank
                </Button>
            )}

            <ConfirmationDialog
                open={confirmDelete}
                onOpenChange={setConfirmDelete}
                title={`Delete ${section.title}?`}
                description={`Its ${section.items.length} questions and ${section.rules.length} rules are taken out of this paper. The questions stay in the bank.`}
                confirmLabel="Delete section"
                variant="destructive"
                isLoading={removeSection.isPending}
                onConfirm={() => removeSection.mutate(section.id, { onSettled: () => setConfirmDelete(false) })}
            />
        </section>
    );
}

function TextDialog({ title, label, submitLabel, open, pending, onClose, onSubmit }: {
    title: string; label: string; submitLabel: string; open: boolean; pending: boolean; onClose: () => void; onSubmit: (text: string) => void;
}) {
    const [text, setText] = useState("");
    if (!open) return null;
    return (
        <FormDialog open onOpenChange={(o) => !o && onClose()} title={title} submitLabel={submitLabel} pending={pending} error={null} onSubmit={() => text.trim() && onSubmit(text.trim())}>
            <Field label={label} htmlFor="td-text">
                <Input id="td-text" autoFocus maxLength={255} value={text} onChange={(e) => setText(e.target.value)} />
            </Field>
        </FormDialog>
    );
}

export default function PaperPage() {
    const { id } = useParams<{ id: string }>();
    const router = useRouter();
    const { can } = usePermissions();
    const { data: paper, isLoading, isError } = usePaper(id);
    const canPrepare = can("prepare_papers");
    const canApprove = can("approve_papers");
    const log = usePaperAccessLog(id, canApprove);
    const saveSection = useSaveSection();
    const submit = useSubmitPaper();
    const approve = useApprovePaper();
    const sendBack = useSendBackPaper();
    const release = useReleasePaper();
    const withdraw = useWithdrawPaper();
    const schedule = useSchedulePaper();
    const remove = useDeletePaper();
    const [picking, setPicking] = useState<Picking>(null);
    const [backOpen, setBackOpen] = useState(false);
    const [withdrawOpen, setWithdrawOpen] = useState(false);
    const [deleting, setDeleting] = useState(false);
    const [releaseAt, setReleaseAt] = useState("");
    const [error, setError] = useState<string | null>(null);

    if (isLoading) return <LoadingState className="py-20" />;
    if (isError || !paper) return <ErrorState message="This paper was not found, or you cannot see it." />;

    const editable = canPrepare && paper.status === "draft";
    const sections = paper.sections ?? [];
    const problems = paper.problems ?? [];
    const total = Number(paper.total_marks);
    const sofar = Number(paper.marks_so_far);
    const over = sofar > total;
    const planned = paper.blueprint?.planned_marks;

    /** The single most useful next step, shown at the top. */
    const next = (() => {
        if (paper.status === "draft" && editable)
            return problems.length > 0
                ? { text: "Finish the paper: fix the points below, then submit it for approval.", action: null }
                : {
                      text: "The paper is complete. Submit it so an approver can check it.",
                      action: (
                          <Button disabled={submit.isPending} onClick={() => submit.mutate({ id: paper.id })} className="gap-1.5">
                              <CheckCircle2 className="h-4 w-4" /> Submit for approval
                          </Button>
                      ),
                  };
        if (paper.status === "submitted" && canApprove)
            return paper.is_mine
                ? {
                      text: "Waiting for another approver: you prepared this paper, so you cannot approve it yourself.",
                      action: (
                          <Button variant="outline" onClick={() => setBackOpen(true)}>
                              Send back
                          </Button>
                      ),
                  }
                : {
                      text: "Check the paper, then approve it or send it back with what should change.",
                      action: (
                          <div className="flex gap-2">
                              <Button disabled={approve.isPending} onClick={() => approve.mutate({ id: paper.id })} className="gap-1.5">
                                  <CheckCircle2 className="h-4 w-4" /> Approve
                              </Button>
                              <Button variant="outline" onClick={() => setBackOpen(true)}>
                                  Send back
                              </Button>
                          </div>
                      ),
                  };
        if (paper.status === "submitted") return { text: "Waiting for approval. You will be told when it is approved or sent back.", action: null };
        if (paper.status === "approved")
            return {
                text: paper.release_at
                    ? `Approved and locked. Teachers of the subject can open it from ${formatDateTime(paper.release_at)}.`
                    : "Approved and locked. Release it when teachers should be able to open it.",
                action: canApprove ? (
                    <Button disabled={release.isPending} onClick={() => release.mutate({ id: paper.id })}>
                        Release now
                    </Button>
                ) : null,
            };
        if (paper.status === "released") return { text: `Released${paper.released_at ? ` ${formatDateTime(paper.released_at)}` : ""}. Teachers of the subject can open and print it.`, action: null };
        return null;
    })();

    return (
        <div className="mx-auto max-w-6xl space-y-5 pb-12">
            <Link href="/dashboard/question-bank/papers" className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-sky-700">
                <ArrowLeft className="h-4 w-4" /> All papers
            </Link>

            {/* Title */}
            <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                    <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
                        {paper.title} <span className="text-slate-400">· Set {paper.set_label}</span>
                    </h1>
                    <p className="text-sm text-slate-600 dark:text-slate-400">
                        {paper.subject_name} · {paper.level_name} · {paper.examination_name} · {total} marks · {paper.duration_minutes} minutes
                    </p>
                </div>
                <div className="flex flex-wrap gap-2">
                    <Button asChild variant="outline" className="gap-1.5">
                        <Link href={`/dashboard/question-bank/papers/${paper.id}/print`}>
                            <Printer className="h-4 w-4" /> Paper
                        </Link>
                    </Button>
                    <Button asChild variant="outline" className="gap-1.5">
                        <Link href={`/dashboard/question-bank/papers/${paper.id}/print?key=1`}>
                            <FileKey className="h-4 w-4" /> Answer key
                        </Link>
                    </Button>
                </div>
            </div>

            <Lifecycle paper={paper} />

            {next && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-sky-200 bg-sky-50/70 p-4 dark:border-sky-900 dark:bg-sky-950/30">
                    <p className="text-sm font-medium text-sky-900 dark:text-sky-200">{next.text}</p>
                    {next.action}
                </div>
            )}

            {paper.review_comment && paper.status === "draft" && (
                <div className="rounded-2xl border border-orange-300 bg-orange-50 p-4 text-sm dark:border-orange-500/30 dark:bg-orange-500/10">
                    <p className="font-semibold">The approver sent it back:</p>
                    <p>{paper.review_comment}</p>
                </div>
            )}
            {error && <p role="alert" className="text-sm text-red-600">{error}</p>}

            <div className="grid gap-5 lg:grid-cols-[1fr_300px]">
                {/* Sections */}
                <div className="space-y-4">
                    {sections.length === 0 && (
                        <p className="rounded-2xl border border-dashed border-slate-200 p-8 text-center text-sm text-slate-500 dark:border-slate-800">
                            This paper has no sections yet.{editable && " Add Section A to start."}
                        </p>
                    )}
                    {sections.map((section) => (
                        <SectionCard key={section.id} paper={paper} section={section} editable={editable} onPick={(alternativeOf) => setPicking({ section, alternativeOf })} />
                    ))}
                    {editable && (
                        <Button
                            variant="outline"
                            className="w-full gap-1.5"
                            disabled={saveSection.isPending}
                            onClick={() => saveSection.mutate({ input: { paper: paper.id, order: sections.length + 1, title: `Section ${String.fromCharCode(65 + sections.length)}` } })}
                        >
                            <Plus className="h-4 w-4" /> Add Section {String.fromCharCode(65 + sections.length)}
                        </Button>
                    )}
                </div>

                {/* Side panel */}
                <aside className="space-y-4 lg:sticky lg:top-4 lg:self-start">
                    <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                        <p className="text-sm font-semibold text-slate-900 dark:text-white">Marks</p>
                        <p className="text-3xl font-extrabold tabular-nums text-slate-900 dark:text-white">
                            {sofar}
                            <span className="text-lg font-semibold text-slate-400"> / {total}</span>
                        </p>
                        <div className="h-2.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                            <div className={`h-full rounded-full ${over ? "bg-rose-500" : sofar === total ? "bg-emerald-500" : "bg-sky-500"}`} style={{ width: `${Math.min(100, (sofar / (total || 1)) * 100)}%` }} />
                        </div>
                        <p className={`text-xs font-medium ${over ? "text-rose-600" : sofar === total ? "text-emerald-700 dark:text-emerald-400" : "text-slate-500"}`}>
                            {over ? `${sofar - total} marks too many` : sofar === total ? "Exactly right" : `${total - sofar} marks still to add`} · {paper.question_count} questions
                        </p>
                        {planned !== undefined && (paper.blueprint?.rules.length ?? 0) > 0 && (
                            <p className="border-t border-slate-100 pt-2 text-xs text-slate-500 dark:border-slate-800">
                                {planned === null ? "Set marks on every blueprint rule to see the planned total." : `Blueprint plans ${Number(planned)} of ${total} marks.`}
                            </p>
                        )}
                    </div>

                    {problems.length > 0 && ["draft", "submitted"].includes(paper.status) && (
                        <div className="space-y-2 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm dark:border-amber-500/30 dark:bg-amber-500/10">
                            <p className="font-semibold text-amber-900 dark:text-amber-200">To do before submitting</p>
                            <ul className="space-y-1.5">
                                {problems.map((p) => (
                                    <li key={p} className="flex gap-2 text-amber-900 dark:text-amber-200">
                                        <span className="mt-1 h-3.5 w-3.5 shrink-0 rounded-full border-2 border-amber-500" aria-hidden />
                                        {p}
                                    </li>
                                ))}
                            </ul>
                        </div>
                    )}

                    {canApprove && ["draft", "submitted", "approved"].includes(paper.status) && (
                        <div className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                            <p className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-white">
                                <Clock className="h-4 w-4 text-slate-400" /> Release time
                            </p>
                            <p className="text-xs text-slate-500">
                                {paper.release_at ? `Set for ${formatDateTime(paper.release_at)}.` : "Not set: release by hand."} Once approved, teachers of the subject can open it from this time.
                            </p>
                            <Input type="datetime-local" aria-label="Release at" value={releaseAt} onChange={(e) => setReleaseAt(e.target.value)} />
                            <Button
                                variant="outline"
                                size="sm"
                                className="w-full"
                                disabled={schedule.isPending}
                                onClick={() =>
                                    schedule.mutate(
                                        { id: paper.id, body: { release_at: releaseAt ? new Date(releaseAt).toISOString() : null } },
                                        { onError: (e) => setError(inventoryErrorMessage(e, "Could not save the release time")) }
                                    )
                                }
                            >
                                {releaseAt ? "Save release time" : "Clear release time"}
                            </Button>
                        </div>
                    )}

                    {["approved", "released"].includes(paper.status) && (
                        <p className="flex items-center gap-2 rounded-xl bg-slate-50 p-3 text-xs text-slate-600 dark:bg-slate-950 dark:text-slate-400">
                            <Lock className="h-4 w-4 shrink-0" /> The questions are locked. Changing them needs the paper withdrawn.
                        </p>
                    )}

                    {canApprove && (
                        <details className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                            <summary className="flex cursor-pointer items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-white">
                                <Eye className="h-4 w-4 text-slate-400" /> Who opened it ({(log.data ?? []).length})
                            </summary>
                            {(log.data ?? []).length === 0 ? (
                                <p className="mt-2 text-xs text-slate-500">Nobody has opened it yet.</p>
                            ) : (
                                <ul className="mt-2 space-y-1.5 text-xs">
                                    {(log.data ?? []).map((row, i) => (
                                        <li key={i} className="text-slate-600 dark:text-slate-400">
                                            <b className="text-slate-800 dark:text-slate-200">{row.user || "Unknown"}</b> {row.kind === "answer_key" ? "opened the answer key" : "opened the paper"}
                                            <span className="block text-slate-400">
                                                {formatDateTime(row.at)} · {row.status}
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </details>
                    )}

                    {(canApprove && ["approved", "released"].includes(paper.status)) || (editable && !paper.submitted_at) ? (
                        <div className="space-y-2 border-t border-slate-200 pt-3 dark:border-slate-800">
                            {canApprove && ["approved", "released"].includes(paper.status) && (
                                <Button variant="outline" size="sm" className="w-full text-red-600" onClick={() => setWithdrawOpen(true)}>
                                    Withdraw this paper
                                </Button>
                            )}
                            {editable && !paper.submitted_at && (
                                <Button variant="ghost" size="sm" className="w-full text-red-600" onClick={() => setDeleting(true)}>
                                    Delete this draft
                                </Button>
                            )}
                        </div>
                    ) : null}
                </aside>
            </div>

            <PickerDialog key={picking ? `${picking.section.id}-${picking.alternativeOf?.id ?? ""}` : "none"} paper={paper} picking={picking} onClose={() => setPicking(null)} />
            <TextDialog
                title="Send back to the preparer"
                label="What should change"
                submitLabel="Send back"
                open={backOpen}
                pending={sendBack.isPending}
                onClose={() => setBackOpen(false)}
                onSubmit={(comment) => sendBack.mutate({ id: paper.id, body: { comment } }, { onSettled: () => setBackOpen(false) })}
            />
            <TextDialog
                title="Withdraw this paper"
                label="Why, for example a suspected leak"
                submitLabel="Withdraw"
                open={withdrawOpen}
                pending={withdraw.isPending}
                onClose={() => setWithdrawOpen(false)}
                onSubmit={(reason) => withdraw.mutate({ id: paper.id, body: { reason } }, { onSettled: () => setWithdrawOpen(false) })}
            />
            <ConfirmationDialog
                open={deleting}
                onOpenChange={setDeleting}
                title="Delete this draft paper?"
                description="It has never been submitted. The questions stay in the bank. This cannot be undone."
                confirmLabel="Delete"
                isLoading={remove.isPending}
                onConfirm={() => remove.mutate(paper.id, { onSuccess: () => router.push("/dashboard/question-bank/papers"), onSettled: () => setDeleting(false) })}
            />
        </div>
    );
}
