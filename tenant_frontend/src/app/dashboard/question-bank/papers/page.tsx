"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
    FileText,
    Plus,
    Search,
    RotateCcw,
    X,
    ArrowUpRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorState } from "@/components/feedback/ErrorState";
import { LoadingState } from "@/components/feedback/LoadingState";
import {
    Field,
    FormDialog,
    Pager,
    PaperStatusBadge,
    SELECT_CLASS,
    formatDateTime,
} from "@/components/dashboard/question-bank/shared";
import { inventoryErrorMessage } from "@/hooks/useInventory";
import { usePaperChoices, usePapers, useSavePaper } from "@/hooks/useQuestionBank";
import { usePermissions } from "@/providers/PermissionProvider";
import { PaperStatus, QuestionPaper } from "@/types/QuestionBank";

function NewPaperDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
    return open ? <NewPaperForm onClose={onClose} /> : null;
}

function NewPaperForm({ onClose }: { onClose: () => void }) {
    const router = useRouter();
    const choices = usePaperChoices(true);
    const save = useSavePaper();
    const [examination, setExamination] = useState("");
    const [subject, setSubject] = useState("");
    const [label, setLabel] = useState("A");
    const [title, setTitle] = useState("");
    const [total, setTotal] = useState("");
    const [duration, setDuration] = useState("120");
    const [instructions, setInstructions] = useState(
        [
            "This question paper has the sections shown below. All questions are compulsory.",
            "Read each question carefully before answering.",
            "Marks for each question are shown in brackets on the right.",
            "Write neatly and number your answers as in the question paper.",
        ].join("\n")
    );
    const [shared, setShared] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const subjectName = (choices.data?.subjects ?? []).find((s) => s.id === subject);
    const examName = (choices.data?.examinations ?? []).find((e) => e.id === examination);

    return (
        <FormDialog
            open
            onOpenChange={(o) => !o && onClose()}
            title="New question paper"
            description="Choose the examination and subject. On the next screen you add sections and questions, by hand or from a blueprint."
            submitLabel="Create and start building"
            pending={save.isPending}
            error={error}
            onSubmit={() => {
                if (!examination || !subject) return setError("Choose the examination and the subject.");
                if (!/^\d+(\.\d{1,2})?$/.test(total.trim()) || Number(total) <= 0) return setError("Enter the total marks.");
                if (!/^\d+$/.test(duration.trim()) || Number(duration) < 1) return setError("Enter the duration in minutes.");
                setError(null);
                const name = title.trim() || `${subjectName?.name ?? "Paper"} - ${examName?.name ?? ""}`.trim();
                save.mutate(
                    {
                        input: {
                            examination,
                            subject,
                            set_label: label.trim() || "A",
                            title: name,
                            total_marks: total.trim(),
                            duration_minutes: Number(duration),
                            instructions: instructions.trim(),
                            allow_shared_questions: shared,
                        },
                    },
                    {
                        onSuccess: (paper) => {
                            onClose();
                            router.push(`/dashboard/question-bank/papers/${paper.id}`);
                        },
                        onError: (e) => setError(inventoryErrorMessage(e, "Could not create the paper")),
                    }
                );
            }}
        >
            {choices.isLoading ? (
                <LoadingState className="py-6" />
            ) : (
                <div className="space-y-4">
                    <Field label="Examination" htmlFor="np-exam">
                        <select id="np-exam" className={SELECT_CLASS} value={examination} onChange={(e) => setExamination(e.target.value)}>
                            <option value="">Choose an examination</option>
                            {(choices.data?.examinations ?? []).map((e) => (
                                <option key={e.id} value={e.id}>
                                    {e.name} ({e.academic_year})
                                </option>
                            ))}
                        </select>
                    </Field>
                    <Field label="Subject" htmlFor="np-subject">
                        <select id="np-subject" className={SELECT_CLASS} value={subject} onChange={(e) => setSubject(e.target.value)}>
                            <option value="">Choose a subject</option>
                            {(choices.data?.subjects ?? []).map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.name} ({s.level_name})
                                </option>
                            ))}
                        </select>
                    </Field>
                    <div className="grid grid-cols-3 gap-3">
                        <Field label="Set" htmlFor="np-set">
                            <Input id="np-set" maxLength={10} value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. A" />
                        </Field>
                        <Field label="Total marks" htmlFor="np-total" hint="Must match the examination schedule.">
                            <Input id="np-total" inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} placeholder="e.g. 80" />
                        </Field>
                        <Field label="Duration (mins)" htmlFor="np-dur">
                            <Input id="np-dur" inputMode="numeric" value={duration} onChange={(e) => setDuration(e.target.value)} placeholder="e.g. 120" />
                        </Field>
                    </div>
                    <Field label="Title (optional)" htmlFor="np-title">
                        <Input
                            id="np-title"
                            maxLength={200}
                            value={title}
                            onChange={(e) => setTitle(e.target.value)}
                            placeholder="Defaults to Subject - Examination"
                        />
                    </Field>
                    <Field label="General instructions (one per line)" htmlFor="np-instr">
                        <textarea
                            id="np-instr"
                            className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-transparent px-3 py-2 text-sm min-h-[110px]"
                            maxLength={2000}
                            value={instructions}
                            onChange={(e) => setInstructions(e.target.value)}
                        />
                    </Field>
                    <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300 cursor-pointer pt-1">
                        <input
                            type="checkbox"
                            checked={shared}
                            onChange={(e) => setShared(e.target.checked)}
                            className="rounded border-slate-300 text-sky-600 focus:ring-sky-500"
                        />
                        <span>Allow questions that are also in another set of this paper</span>
                    </label>
                </div>
            )}
        </FormDialog>
    );
}

/** What each paper needs next, in a few words. */
function nextStep(r: QuestionPaper): string {
    if (r.status === "draft") {
        const left = Number(r.total_marks) - Number(r.marks_so_far);
        return left > 0 ? `Add ${left} more marks of questions` : left < 0 ? `${-left} marks too many` : "Ready to submit";
    }
    if (r.status === "submitted") return "Waiting for approval";
    if (r.status === "approved") return r.release_at ? `Opens to teachers ${formatDateTime(r.release_at)}` : "Approved, not released";
    if (r.status === "released") return `Released ${r.released_at ? formatDateTime(r.released_at) : ""}`;
    return "Withdrawn";
}

const TABS: { key: PaperStatus | ""; label: string }[] = [
    { key: "", label: "All" },
    { key: "draft", label: "Being prepared" },
    { key: "submitted", label: "Waiting for approval" },
    { key: "approved", label: "Approved" },
    { key: "released", label: "Released" },
    { key: "withdrawn", label: "Withdrawn" },
];

export default function PapersPage() {
    const { can } = usePermissions();
    const canPrepare = can("prepare_papers");
    const [page, setPage] = useState(1);
    const [search, setSearch] = useState("");
    const [searchText, setSearchText] = useState("");
    const [status, setStatus] = useState<PaperStatus | "">("");
    const [creating, setCreating] = useState(false);
    const { data, isLoading, isError, refetch } = usePapers({ page, search, status });

    if (!(canPrepare || can("approve_papers") || can("view_examinations"))) {
        return <ErrorState message="You do not have permission to see question papers." />;
    }
    const rows = data?.results ?? [];
    const hasActiveFilters = Boolean(search || status);
    const reset = () => {
        setSearchText("");
        setSearch("");
        setStatus("");
        setPage(1);
    };

    return (
        <div className="mx-auto max-w-6xl space-y-5">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                <div>
                    <h1 className="flex items-center gap-2.5 text-xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-2xl">
                        <span className="rounded-xl bg-sky-100 p-2 text-sky-700 dark:bg-sky-950/70 dark:text-sky-300">
                            <FileText className="h-5 w-5" />
                        </span>
                        Question Papers
                    </h1>
                    <p className="mt-1 max-w-2xl text-sm text-slate-500 dark:text-slate-400">
                        Build a paper from approved questions, get it approved, then release it to teachers at the right time.
                    </p>
                </div>
                {canPrepare && (
                    <Button onClick={() => setCreating(true)} className="h-10 shrink-0 gap-2 cursor-pointer">
                        <Plus className="h-4 w-4" /> New question paper
                    </Button>
                )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-2 dark:border-slate-800">
                <div className="flex flex-wrap gap-1" role="tablist" aria-label="Paper status">
                    {TABS.map((t) => (
                        <button
                            key={t.label}
                            type="button"
                            role="tab"
                            aria-selected={status === t.key}
                            onClick={() => {
                                setPage(1);
                                setStatus(t.key);
                            }}
                            className={`rounded-lg px-3 py-1.5 text-sm font-semibold transition cursor-pointer ${
                                status === t.key
                                    ? "border border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300"
                                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
                            }`}
                        >
                            {t.label}
                        </button>
                    ))}
                </div>
                <form
                    className="relative w-full sm:w-64"
                    onSubmit={(e) => {
                        e.preventDefault();
                        setPage(1);
                        setSearch(searchText.trim());
                    }}
                >
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <Input placeholder="Find a paper (press Enter)" aria-label="Search papers" className="h-9 pl-9 pr-8" value={searchText} onChange={(e) => setSearchText(e.target.value)} />
                    {searchText && (
                        <button
                            type="button"
                            aria-label="Clear search"
                            onClick={() => {
                                setSearchText("");
                                setSearch("");
                                setPage(1);
                            }}
                            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                        >
                            <X className="h-3.5 w-3.5" />
                        </button>
                    )}
                </form>
            </div>

            {isLoading ? (
                <LoadingState className="py-20" />
            ) : isError ? (
                <ErrorState message="Failed to load the papers. Please try again." onRetry={refetch} />
            ) : rows.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-200 bg-white/50 p-12 text-center dark:border-slate-800 dark:bg-slate-900/50">
                    <FileText className="mx-auto mb-3 h-8 w-8 text-slate-400" />
                    <h3 className="font-semibold text-slate-900 dark:text-white">{hasActiveFilters ? "No papers match" : "No question papers yet"}</h3>
                    <p className="mx-auto mt-1 max-w-sm text-sm text-slate-500">
                        {hasActiveFilters
                            ? "Try another word, or show all papers."
                            : canPrepare
                              ? "Create a paper for an upcoming examination. You can fill it by hand or from a blueprint."
                              : "Released papers for your subjects appear here."}
                    </p>
                    {hasActiveFilters ? (
                        <Button variant="outline" size="sm" onClick={reset} className="mt-4 gap-1.5">
                            <RotateCcw className="h-3.5 w-3.5" /> Show all papers
                        </Button>
                    ) : canPrepare ? (
                        <Button onClick={() => setCreating(true)} className="mt-4 gap-2">
                            <Plus className="h-4 w-4" /> Create the first paper
                        </Button>
                    ) : null}
                </div>
            ) : (
                <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {rows.map((r) => {
                        const total = Number(r.total_marks);
                        const sofar = Number(r.marks_so_far);
                        return (
                            <li key={r.id}>
                                <Link
                                    href={`/dashboard/question-bank/papers/${r.id}`}
                                    className="group flex h-full flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 transition hover:border-sky-300 hover:shadow-sm dark:border-slate-800 dark:bg-slate-900"
                                >
                                    <div className="flex items-start justify-between gap-2">
                                        <div className="min-w-0">
                                            <p className="font-bold text-slate-900 group-hover:text-sky-700 dark:text-white">
                                                {r.subject_name} <span className="font-semibold text-slate-400">· Set {r.set_label}</span>
                                            </p>
                                            <p className="truncate text-xs text-slate-500">
                                                {r.level_name} · {r.examination_name}
                                            </p>
                                        </div>
                                        <PaperStatusBadge status={r.status} />
                                    </div>
                                    <div className="space-y-1">
                                        <div className="flex items-baseline justify-between text-xs">
                                            <span className="font-semibold text-slate-700 dark:text-slate-300">
                                                {sofar} / {total} marks
                                            </span>
                                            <span className="text-slate-500">
                                                {r.question_count} {r.question_count === 1 ? "question" : "questions"} · {r.duration_minutes} min
                                            </span>
                                        </div>
                                        <div className="h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                                            <div
                                                className={`h-full rounded-full ${sofar > total ? "bg-rose-500" : sofar === total ? "bg-emerald-500" : "bg-sky-500"}`}
                                                style={{ width: `${Math.min(100, (sofar / (total || 1)) * 100)}%` }}
                                            />
                                        </div>
                                    </div>
                                    <p className="mt-auto flex items-center justify-between text-xs font-medium text-slate-600 dark:text-slate-400">
                                        {nextStep(r)}
                                        <ArrowUpRight className="h-4 w-4 text-slate-300 group-hover:text-sky-600" />
                                    </p>
                                </Link>
                            </li>
                        );
                    })}
                </ul>
            )}
            <Pager data={data} page={page} onPage={setPage} />
            <NewPaperDialog open={creating} onClose={() => setCreating(false)} />
        </div>
    );
}
