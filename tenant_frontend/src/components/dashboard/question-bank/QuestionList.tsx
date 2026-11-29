"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, CheckCircle2, Eye, HelpCircle, LayoutGrid, List, RotateCcw, Search, UserCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorState } from "@/components/feedback/ErrorState";
import { LoadingState } from "@/components/feedback/LoadingState";
import { Pager, StatusBadge, formatDate } from "@/components/dashboard/question-bank/shared";
import { RichText } from "@/components/dashboard/question-bank/RichText";
import { QuestionFilters, useMyScope, useQuestionCounts, useQuestions } from "@/hooks/useQuestionBank";
import { DIFFICULTY_LABELS, Difficulty, QuestionStatus, QuestionType, STATUS_LABELS, TYPE_LABELS } from "@/types/QuestionBank";

const EMPTY: QuestionFilters = { page: 1, search: "", subject: "", status: "", question_type: "", difficulty: "", mine: false, to_review: false };
const FILTER = "h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 cursor-pointer dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200";
const LETTERS = "abcdefgh";

const DIFFICULTY_STYLE: Record<Difficulty, string> = {
    easy: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300",
    medium: "bg-sky-50 text-sky-700 dark:bg-sky-950/50 dark:text-sky-300",
    hard: "bg-violet-50 text-violet-700 dark:bg-violet-950/50 dark:text-violet-300",
};

/** The question list, shared by the bank and the review queue. */
export function QuestionList({ reviewQueue = false, emptyTitle, emptyHint, action }: { reviewQueue?: boolean; emptyTitle: string; emptyHint: string; action?: React.ReactNode }) {
    const [filters, setFilters] = useState<QuestionFilters>({ ...EMPTY, to_review: reviewQueue });
    const [searchText, setSearchText] = useState("");
    const { data, isLoading, isError, refetch } = useQuestions(filters);
    const scope = useMyScope();
    const set = (patch: Partial<QuestionFilters>) => setFilters((f) => ({ ...f, page: 1, ...patch }));
    const rows = data?.results ?? [];
    const subjects = [...(scope.data?.can_write ?? []), ...(scope.data?.can_review ?? [])].filter((s, i, all) => all.findIndex((x) => x.id === s.id) === i);
    const hasActiveFilters = Boolean(filters.search || filters.subject || filters.status || filters.question_type || filters.difficulty || filters.mine);
    const reset = () => {
        setSearchText("");
        setFilters({ ...EMPTY, to_review: reviewQueue });
    };
    const { status: _status, page: _page, ...countFilters } = filters;
    void _status;
    void _page;
    const counts = useQuestionCounts(countFilters, reviewQueue ? [] : (Object.keys(STATUS_LABELS) as QuestionStatus[])).data;

    // Cards show options and parts; compact shows one line per question. Remembered per browser.
    const [compact, setCompactState] = useState(() => {
        try {
            return typeof window !== "undefined" && window.localStorage.getItem("qb-list-compact") === "1";
        } catch {
            return false;
        }
    });
    const setCompact = (value: boolean) => {
        setCompactState(value);
        try {
            window.localStorage.setItem("qb-list-compact", value ? "1" : "0");
        } catch {
            /* storage may be blocked; the choice then lasts for this visit */
        }
    };

    return (
        <div className="space-y-4">
            {/* Status tabs (the bank only) */}
            {!reviewQueue && (
                <div className="flex flex-wrap gap-1 border-b border-slate-200 pb-2 dark:border-slate-800" role="tablist" aria-label="Question status">
                    {([["", "All"], ...(Object.keys(STATUS_LABELS) as QuestionStatus[]).map((s) => [s, STATUS_LABELS[s]])] as [QuestionStatus | "", string][]).map(([key, label]) => (
                        <button
                            key={label}
                            type="button"
                            role="tab"
                            aria-selected={filters.status === key}
                            onClick={() => set({ status: key })}
                            className={`rounded-lg px-3 py-1.5 text-sm font-semibold transition cursor-pointer ${
                                filters.status === key
                                    ? "border border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300"
                                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
                            }`}
                        >
                            {label}
                            {counts && counts[key || "all"] !== undefined && (
                                <span
                                    className={`ml-1.5 rounded-full px-1.5 py-px text-[11px] font-bold ${
                                        filters.status === key ? "bg-sky-100 text-sky-800 dark:bg-sky-900 dark:text-sky-200" : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                                    }`}
                                >
                                    {counts[key || "all"]}
                                </span>
                            )}
                        </button>
                    ))}
                </div>
            )}

            {/* Search and filters */}
            <div className="flex flex-wrap items-center gap-2">
                <form
                    className="relative min-w-[220px] flex-1"
                    onSubmit={(e) => {
                        e.preventDefault();
                        set({ search: searchText.trim() });
                    }}
                >
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <Input
                        placeholder="Search the question text, chapter or topic (press Enter)"
                        aria-label="Search questions"
                        className="h-9 pl-9 pr-8"
                        value={searchText}
                        onChange={(e) => setSearchText(e.target.value)}
                    />
                    {searchText && (
                        <button
                            type="button"
                            onClick={() => {
                                setSearchText("");
                                set({ search: "" });
                            }}
                            aria-label="Clear search"
                            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                        >
                            <X className="h-3.5 w-3.5" />
                        </button>
                    )}
                </form>
                <select aria-label="Subject filter" className={FILTER} value={filters.subject} onChange={(e) => set({ subject: e.target.value })}>
                    <option value="">All subjects</option>
                    {subjects.map((s) => (
                        <option key={s.id} value={s.id}>
                            {s.name} ({s.level_name})
                        </option>
                    ))}
                </select>
                <select aria-label="Question type filter" className={FILTER} value={filters.question_type} onChange={(e) => set({ question_type: e.target.value as QuestionType | "" })}>
                    <option value="">Any type</option>
                    {(Object.keys(TYPE_LABELS) as QuestionType[]).map((t) => (
                        <option key={t} value={t}>
                            {TYPE_LABELS[t]}
                        </option>
                    ))}
                </select>
                <select aria-label="Difficulty filter" className={FILTER} value={filters.difficulty} onChange={(e) => set({ difficulty: e.target.value as Difficulty | "" })}>
                    <option value="">Any difficulty</option>
                    {(Object.keys(DIFFICULTY_LABELS) as Difficulty[]).map((d) => (
                        <option key={d} value={d}>
                            {DIFFICULTY_LABELS[d]}
                        </option>
                    ))}
                </select>
                {!reviewQueue && (
                    <button
                        type="button"
                        aria-pressed={filters.mine}
                        onClick={() => set({ mine: !filters.mine })}
                        className={`inline-flex h-9 items-center gap-1.5 rounded-lg border px-3 text-sm font-medium transition cursor-pointer ${
                            filters.mine
                                ? "border-sky-300 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300"
                                : "border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
                        }`}
                    >
                        <UserCheck className="h-4 w-4" /> Mine
                    </button>
                )}
                {hasActiveFilters && (
                    <Button type="button" variant="ghost" size="sm" onClick={reset} className="h-9 gap-1.5 text-slate-600">
                        <RotateCcw className="h-3.5 w-3.5" /> Clear
                    </Button>
                )}
            </div>

            {data && rows.length > 0 && (
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm text-slate-500">
                        {data.count} {data.count === 1 ? "question" : "questions"}
                    </p>
                    <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs dark:border-slate-700 dark:bg-slate-950" role="radiogroup" aria-label="How to show questions">
                        {(
                            [
                                [false, "Cards", LayoutGrid],
                                [true, "Compact", List],
                            ] as const
                        ).map(([value, label, Icon]) => (
                            <button
                                key={label}
                                type="button"
                                role="radio"
                                aria-checked={compact === value}
                                onClick={() => setCompact(value)}
                                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-semibold cursor-pointer ${
                                    compact === value ? "bg-white text-sky-700 shadow-sm dark:bg-slate-800 dark:text-sky-300" : "text-slate-600 dark:text-slate-400"
                                }`}
                            >
                                <Icon className="h-3.5 w-3.5" /> {label}
                            </button>
                        ))}
                    </div>
                </div>
            )}

            {isLoading ? (
                <LoadingState className="py-20" />
            ) : isError ? (
                <ErrorState message="Failed to load the questions. Please try again." onRetry={refetch} />
            ) : rows.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-200 bg-white/50 p-12 text-center dark:border-slate-800 dark:bg-slate-900/50">
                    {reviewQueue ? <CheckCircle2 className="mx-auto mb-3 h-8 w-8 text-emerald-500" /> : <HelpCircle className="mx-auto mb-3 h-8 w-8 text-slate-400" />}
                    <h3 className="font-semibold text-slate-900 dark:text-white">{hasActiveFilters ? "No questions match" : emptyTitle}</h3>
                    <p className="mx-auto mt-1 max-w-sm text-sm text-slate-500">{hasActiveFilters ? "Try fewer filters or another search word." : emptyHint}</p>
                    {hasActiveFilters ? (
                        <Button variant="outline" size="sm" onClick={reset} className="mt-4 gap-1.5">
                            <RotateCcw className="h-3.5 w-3.5" /> Clear filters
                        </Button>
                    ) : action ? (
                        <div className="mt-4">{action}</div>
                    ) : null}
                </div>
            ) : compact ? (
                <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
                    {rows.map((r) => (
                        <li key={r.id}>
                            <Link href={`/dashboard/question-bank/${r.id}`} className="group flex items-center gap-3 px-4 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/50">
                                <StatusBadge status={r.status} />
                                <span className="min-w-0 flex-1 truncate text-sm text-slate-900 group-hover:text-sky-700 dark:text-white" title={r.body}>
                                    {r.body.replace(/\[\[img:[^\]]+\]\]/g, "[picture]").replace(/\s+/g, " ")}
                                </span>
                                <span className="hidden shrink-0 text-xs text-slate-500 md:inline">
                                    {r.subject_name} · {TYPE_LABELS[r.question_type]} · {DIFFICULTY_LABELS[r.difficulty]}
                                </span>
                                <span className="w-14 shrink-0 text-right text-sm font-bold tabular-nums text-slate-800 dark:text-slate-200">{Number(r.marks)} m</span>
                            </Link>
                        </li>
                    ))}
                </ul>
            ) : (
                <ul className="space-y-3">
                    {rows.map((r) => (
                        <li key={r.id}>
                            <Link
                                href={`/dashboard/question-bank/${r.id}`}
                                className="group block space-y-2.5 rounded-2xl border border-slate-200 bg-white p-4 transition hover:border-sky-300 hover:shadow-sm dark:border-slate-800 dark:bg-slate-900"
                            >
                                <div className="flex items-start gap-3">
                                    <p className="line-clamp-4 flex-1 text-[15px] text-slate-900 dark:text-white"><RichText text={r.body} /></p>
                                    <span className="shrink-0 rounded-lg bg-slate-100 px-2 py-1 text-sm font-bold text-slate-800 dark:bg-slate-800 dark:text-slate-200">
                                        {Number(r.marks)} {Number(r.marks) === 1 ? "mark" : "marks"}
                                    </span>
                                </div>
                                {r.options && r.options.length > 0 && (
                                    <ol className="grid gap-x-6 gap-y-0.5 pl-1 text-sm text-slate-600 sm:grid-cols-2 dark:text-slate-400">
                                        {r.options.map((o, i) => (
                                            <li key={i} className={o.is_correct ? "font-semibold text-emerald-700 dark:text-emerald-400" : ""}>
                                                ({LETTERS[i]}) <RichText text={o.text} />
                                                {o.is_correct && " ✓"}
                                            </li>
                                        ))}
                                    </ol>
                                )}
                                <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-semibold">
                                    <StatusBadge status={r.status} />
                                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-700 dark:bg-slate-800 dark:text-slate-300">{TYPE_LABELS[r.question_type]}</span>
                                    <span className={`rounded-full px-2 py-0.5 ${DIFFICULTY_STYLE[r.difficulty]}`}>{DIFFICULTY_LABELS[r.difficulty]}</span>
                                    {r.parts && r.parts.length > 0 && (
                                        <span className="rounded-full bg-teal-50 px-2 py-0.5 text-teal-700 dark:bg-teal-950/50 dark:text-teal-300">
                                            {r.parts.length} parts{r.parts_to_attempt ? `, answer any ${r.parts_to_attempt}` : ""}
                                        </span>
                                    )}
                                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                                        {r.subject_name} · {r.level_name}
                                        {r.chapter_name ? ` · ${r.chapter_name}` : ""}
                                    </span>
                                    <span className="ml-auto flex items-center gap-2 font-normal text-slate-500">
                                        {r.is_mine ? "By you" : r.author_name ? `By ${r.author_name}` : ""} · {formatDate(r.updated_at)}
                                        <span className="inline-flex items-center gap-1 font-semibold text-sky-700 group-hover:underline dark:text-sky-300">
                                            {reviewQueue ? (
                                                <>
                                                    <Eye className="h-3.5 w-3.5" /> Review
                                                </>
                                            ) : (
                                                <>
                                                    Open <ArrowUpRight className="h-3.5 w-3.5" />
                                                </>
                                            )}
                                        </span>
                                    </span>
                                </div>
                            </Link>
                        </li>
                    ))}
                </ul>
            )}
            <Pager data={data} page={filters.page} onPage={(page) => setFilters((f) => ({ ...f, page }))} />
        </div>
    );
}
