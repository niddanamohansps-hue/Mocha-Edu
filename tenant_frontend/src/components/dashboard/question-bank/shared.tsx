"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
    HelpCircle,
    CheckSquare,
    FileText,
    FolderTree,
    Clock,
    CheckCircle2,
    AlertCircle,
    XCircle,
    FileEdit,
    Archive,
} from "lucide-react";
import { usePermissions } from "@/providers/PermissionProvider";
import { useQuestionCounts } from "@/hooks/useQuestionBank";
import { PAPER_STATUS_LABELS, PaperStatus, QuestionStatus, STATUS_LABELS } from "@/types/QuestionBank";

export {
    Field,
    FILTER_SELECT_CLASS,
    FormDialog,
    PageHeader,
    Pager,
    Pill,
    SELECT_CLASS,
    formatDate,
    formatDateTime,
} from "@/components/dashboard/inventory/shared";

const TABS = [
    { href: "/dashboard/question-bank", label: "Questions", icon: HelpCircle, exact: true, show: () => true },
    { href: "/dashboard/question-bank/review", label: "To review", icon: CheckSquare, show: (can: (p: string) => boolean) => can("review_questions") },
    {
        href: "/dashboard/question-bank/papers", label: "Papers", icon: FileText,
        show: (can: (p: string) => boolean) => can("prepare_papers") || can("approve_papers") || can("view_examinations"),
    },
    { href: "/dashboard/question-bank/setup", label: "Chapters & reviewers", icon: FolderTree, show: () => true },
];

export function QuestionBankNav() {
    const pathname = usePathname();
    const { can } = usePermissions();
    const reviewer = can("review_questions");
    // Waiting for this person: submitted questions of subjects they review, not their own.
    const waiting = useQuestionCounts(
        { search: "", subject: "", question_type: "", difficulty: "", mine: false, to_review: true },
        [],
        reviewer
    ).data?.all;
    return (
        <nav
            className="-mt-2 flex flex-wrap items-center gap-1 rounded-xl border border-slate-200 bg-white p-1 dark:border-slate-800 dark:bg-slate-900"
            aria-label="Question bank sections"
        >
            {TABS.filter((tab) => tab.show(can)).map((tab) => {
                const active = tab.exact ? pathname === tab.href : pathname.startsWith(tab.href);
                const Icon = tab.icon;
                return (
                    <Link
                        key={tab.href}
                        href={tab.href}
                        aria-current={active ? "page" : undefined}
                        className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-semibold transition cursor-pointer ${
                            active ? "bg-sky-600 text-white shadow-sm" : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
                        }`}
                    >
                        <Icon className="h-4 w-4" />
                        <span>{tab.label}</span>
                        {tab.href.endsWith("/review") && reviewer && !!waiting && (
                            <span className={`rounded-full px-1.5 text-[11px] font-bold ${active ? "bg-white/25 text-white" : "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200"}`}>
                                {waiting}
                            </span>
                        )}
                    </Link>
                );
            })}
        </nav>
    );
}

const QUESTION_STATUS_CONFIG: Record<QuestionStatus, { style: string; icon: typeof Clock }> = {
    draft: {
        style: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 border border-slate-200 dark:border-slate-700",
        icon: FileEdit,
    },
    submitted: {
        style: "bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300 border border-amber-200 dark:border-amber-800/70",
        icon: Clock,
    },
    changes_requested: {
        style: "bg-orange-50 text-orange-700 dark:bg-orange-950/60 dark:text-orange-300 border border-orange-200 dark:border-orange-800/70",
        icon: AlertCircle,
    },
    approved: {
        style: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/70",
        icon: CheckCircle2,
    },
    rejected: {
        style: "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300 border border-rose-200 dark:border-rose-800/70",
        icon: XCircle,
    },
    archived: {
        style: "bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400 border border-slate-200 dark:border-slate-700",
        icon: Archive,
    },
};

export function StatusBadge({ status }: { status: QuestionStatus }) {
    const config = QUESTION_STATUS_CONFIG[status] ?? QUESTION_STATUS_CONFIG.draft;
    const Icon = config.icon;
    return (
        <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold whitespace-nowrap shadow-2xs ${config.style}`}>
            <Icon className="h-3 w-3 shrink-0" />
            <span>{STATUS_LABELS[status] ?? status}</span>
        </span>
    );
}

/** Any of the question bank permissions opens the module. */
export function useCanUseBank() {
    const { can } = usePermissions();
    return can("view_question_bank") || can("create_questions") || can("review_questions") || can("manage_question_bank");
}

const PAPER_STATUS_CONFIG: Record<PaperStatus, { style: string; icon: typeof Clock }> = {
    draft: {
        style: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 border border-slate-200 dark:border-slate-700",
        icon: FileEdit,
    },
    submitted: {
        style: "bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300 border border-amber-200 dark:border-amber-800/70",
        icon: Clock,
    },
    approved: {
        style: "bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300 border border-sky-200 dark:border-sky-800/70",
        icon: CheckCircle2,
    },
    released: {
        style: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/70",
        icon: CheckCircle2,
    },
    withdrawn: {
        style: "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300 border border-rose-200 dark:border-rose-800/70",
        icon: XCircle,
    },
};

export function PaperStatusBadge({ status }: { status: PaperStatus }) {
    const config = PAPER_STATUS_CONFIG[status] ?? PAPER_STATUS_CONFIG.draft;
    const Icon = config.icon;
    return (
        <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold whitespace-nowrap shadow-2xs ${config.style}`}>
            <Icon className="h-3 w-3 shrink-0" />
            <span>{PAPER_STATUS_LABELS[status] ?? status}</span>
        </span>
    );
}
