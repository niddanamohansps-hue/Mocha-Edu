"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, PackageSearch } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { useExaminations } from "@/hooks/useExaminations";
import { useEvaluationStatus, useResolveShortfall, useShortfalls } from "@/hooks/useEvaluation";
import { RESOLUTION_LABEL, type Shortfall } from "@/types/Evaluation";

const STAGE_STYLE: Record<Shortfall["stage"], string> = {
    room: "bg-violet-50 text-violet-700 dark:bg-violet-950/50 dark:text-violet-300",
    issue: "bg-sky-50 text-sky-700 dark:bg-sky-950/50 dark:text-sky-300",
    return: "bg-teal-50 text-teal-700 dark:bg-teal-950/50 dark:text-teal-300",
};

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");

export default function ShortfallsPage() {
    const status = useEvaluationStatus();
    const exams = useExaminations();
    const [exam, setExam] = useState<string>("");
    const [tab, setTab] = useState<"open" | "resolved">("open");
    const list = useShortfalls(exam || null, tab);
    const [resolving, setResolving] = useState<Shortfall | null>(null);

    if (status.isLoading) return <LoadingState />;
    if (!status.data?.can_view) {
        return <EmptyState title="You cannot open this page" description="Script shortfalls are for those who see script handover." />;
    }
    const rows = list.data?.results ?? [];
    const canResolve = !!list.data?.can_resolve;

    return (
        <div className="mx-auto max-w-5xl space-y-5">
            <PageHeader
                icon={<PackageSearch className="h-6 w-6" />}
                title="Script Shortfalls"
                description="Every time fewer answer scripts arrived than should have: from a room to the Exam Cell, to an evaluator, or back. Each stays on record; resolve it by saying what happened."
            />

            <div className="flex flex-wrap items-end justify-between gap-3">
                <div className="flex gap-1" role="tablist">
                    {(
                        [
                            ["open", "Open"],
                            ["resolved", "Resolved"],
                        ] as const
                    ).map(([key, label]) => (
                        <button
                            key={key}
                            type="button"
                            role="tab"
                            aria-selected={tab === key}
                            onClick={() => setTab(key)}
                            className={`rounded-lg px-3.5 py-1.5 text-sm font-semibold cursor-pointer ${
                                tab === key ? "border border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300" : "text-slate-600 hover:bg-slate-100 dark:text-slate-400"
                            }`}
                        >
                            {label}
                        </button>
                    ))}
                </div>
                <label className="space-y-1">
                    <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">Examination</span>
                    <select
                        className="h-9 w-64 max-w-full rounded-lg border border-slate-200 bg-white px-2 text-sm dark:border-slate-800 dark:bg-slate-950"
                        value={exam}
                        onChange={(e) => setExam(e.target.value)}
                    >
                        <option value="">All examinations</option>
                        {exams.data?.map((x) => (
                            <option key={x.id} value={x.id}>
                                {x.name}
                            </option>
                        ))}
                    </select>
                </label>
            </div>

            {list.isLoading ? (
                <LoadingState className="py-10" />
            ) : rows.length === 0 ? (
                <div className="space-y-1 rounded-2xl border border-dashed border-slate-200 p-10 text-center dark:border-slate-800">
                    <CheckCircle2 className="mx-auto h-7 w-7 text-emerald-500" />
                    <p className="font-semibold text-slate-800 dark:text-slate-200">{tab === "open" ? "No open shortfalls." : "Nothing resolved yet."}</p>
                </div>
            ) : (
                <ul className="space-y-3">
                    {rows.map((s) => (
                        <li key={s.id} className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                            <div className="flex flex-wrap items-start justify-between gap-3">
                                <div className="min-w-0">
                                    <p className="font-semibold text-slate-900 dark:text-white">
                                        {s.paper.subject} <span className="text-sm font-normal text-slate-500">· {s.paper.section} · {s.paper.examination_name}</span>
                                    </p>
                                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs">
                                        <span className={`rounded-full px-2 py-0.5 font-semibold ${STAGE_STYLE[s.stage]}`}>{s.stage_label}</span>
                                        <span className="text-slate-600 dark:text-slate-400">{s.category_label}</span>
                                        {s.room && <span className="text-slate-500">· Room {s.room}</span>}
                                        {s.evaluator && <span className="text-slate-500">· Evaluator {s.evaluator}</span>}
                                    </div>
                                </div>
                                <p className="flex items-center gap-1.5 text-lg font-bold tabular-nums text-rose-700 dark:text-rose-400">
                                    <AlertTriangle className="h-4 w-4" /> {s.difference} missing
                                    <span className="text-xs font-normal text-slate-500">
                                        ({s.actual} of {s.should_be})
                                    </span>
                                </p>
                            </div>
                            {s.explanation && <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700 dark:bg-slate-950 dark:text-slate-300">“{s.explanation}”</p>}
                            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                                <span>
                                    Recorded {when(s.recorded_at)}
                                    {s.recorded_by ? ` by ${s.recorded_by}` : ""}
                                </span>
                                {s.status === "resolved" ? (
                                    <span className="font-semibold text-emerald-700 dark:text-emerald-400">
                                        {s.resolution_label} · {s.resolved_by} · {when(s.resolved_at)}
                                    </span>
                                ) : (
                                    canResolve && (
                                        <Button size="sm" onClick={() => setResolving(s)}>
                                            Resolve
                                        </Button>
                                    )
                                )}
                            </div>
                            {s.status === "resolved" && <p className="text-sm text-slate-700 dark:text-slate-300">{s.resolution_note}</p>}
                        </li>
                    ))}
                </ul>
            )}
            {resolving && <ResolveDialog shortfall={resolving} onClose={() => setResolving(null)} />}
        </div>
    );
}

function ResolveDialog({ shortfall, onClose }: { shortfall: Shortfall; onClose: () => void }) {
    const resolve = useResolveShortfall();
    const [resolution, setResolution] = useState<keyof typeof RESOLUTION_LABEL | "">("");
    const [note, setNote] = useState("");
    const hints: Record<keyof typeof RESOLUTION_LABEL, string> = {
        found: "The scripts turned up. Say where.",
        confirmed_missing: "They are lost. Say what was decided for the students affected.",
        recorded_in_error: "The count was wrong, nothing is missing. Say what happened.",
    };
    return (
        <Dialog open onOpenChange={(open) => !open && onClose()}>
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>Resolve: {shortfall.difference} missing</DialogTitle>
                    <DialogDescription>
                        {shortfall.paper.subject} ({shortfall.paper.section}), {shortfall.category_label.toLowerCase()}. The original record is kept; your
                        resolution is added beside it.
                    </DialogDescription>
                </DialogHeader>
                <div className="grid gap-2" role="radiogroup" aria-label="What happened">
                    {(Object.keys(RESOLUTION_LABEL) as (keyof typeof RESOLUTION_LABEL)[]).map((key) => (
                        <button
                            key={key}
                            type="button"
                            role="radio"
                            aria-checked={resolution === key}
                            onClick={() => setResolution(key)}
                            className={`rounded-lg border-2 px-3 py-2 text-left cursor-pointer ${
                                resolution === key ? "border-sky-500 bg-sky-50 dark:bg-sky-950/50" : "border-slate-200 dark:border-slate-700"
                            }`}
                        >
                            <span className="block text-sm font-semibold">{RESOLUTION_LABEL[key]}</span>
                            <span className="block text-xs text-slate-500">{hints[key]}</span>
                        </button>
                    ))}
                </div>
                <div className="grid gap-1.5">
                    <Label htmlFor="rs-note">Note</Label>
                    <textarea
                        id="rs-note"
                        className="min-h-20 rounded-md border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                        maxLength={500}
                        value={note}
                        onChange={(e) => setNote(e.target.value)}
                    />
                </div>
                <DialogFooter>
                    <Button variant="outline" onClick={onClose}>
                        Close
                    </Button>
                    <Button
                        disabled={resolve.isPending || !resolution || !note.trim()}
                        onClick={() => resolve.mutate({ id: shortfall.id, resolution, note: note.trim() }, { onSuccess: onClose })}
                    >
                        Resolve
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
