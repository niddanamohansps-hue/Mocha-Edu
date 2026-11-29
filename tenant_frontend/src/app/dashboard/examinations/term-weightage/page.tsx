"use client";

import { useState } from "react";
import { AlertCircle, CheckCircle2, LoaderCircle, Plus, Scale, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { PageHeader } from "@/components/common/PageLayout";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { useAcademicLevels } from "@/hooks/useAcademics";
import { useCreateTermWeightage, useDeleteTermWeightage, useExaminations, useTermWeightages } from "@/hooks/useExaminations";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";

const COLOURS = ["bg-sky-500", "bg-violet-500", "bg-amber-500", "bg-emerald-500", "bg-rose-500", "bg-teal-500", "bg-orange-500", "bg-indigo-500"];

export default function TermWeightagePage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("view_examinations")) return <Unauthorized />;
    return <TermWeightageContent canEdit={isOwner || can("manage_examinations")} />;
}

function TermWeightageContent({ canEdit }: { canEdit: boolean }) {
    const { selectedYear } = useAcademicYear();
    const year = selectedYear?.name || "";
    const { data: levels = [], isLoading: loadingLevels } = useAcademicLevels();
    const { data: examinations = [] } = useExaminations(year || undefined);

    // Until someone picks one, the first class is shown.
    const [picked, setLevel] = useState<string | null>(null);
    const level = picked ?? levels[0]?.id ?? "";
    const { data: rows = [], isLoading: loadingRows } = useTermWeightages(year || undefined, level || undefined);

    const create = useCreateTermWeightage();
    const remove = useDeleteTermWeightage();

    const [examination, setExamination] = useState("");
    const [percent, setPercent] = useState("");
    const [itemToDelete, setItemToDelete] = useState<{ id: string; name: string } | null>(null);

    const total = rows.reduce((sum, row) => sum + Number(row.weightage_percentage), 0);
    const remaining = Math.max(0, 100 - total);
    const used = new Set(rows.map((row) => row.examination));
    const available = [...examinations].filter((exam) => !used.has(exam.id)).sort((a, b) => a.start_date.localeCompare(b.start_date));
    const levelName = levels.find((l) => l.id === level)?.name ?? "this class";

    const p = percent === "" ? null : Number(percent);
    const percentProblem =
        p === null ? null : !(p > 0) ? "Enter a weight above 0." : p > remaining ? `Only ${remaining}% is left to give.` : null;

    const handleAdd = () => {
        if (!examination || !percent || !level || percentProblem) return;
        create.mutate(
            { academic_year: year, level, examination, weightage_percentage: percent },
            {
                onSuccess: () => {
                    setExamination("");
                    setPercent("");
                },
            }
        );
    };

    // A worked example, so the numbers mean something.
    const example = rows.length > 0 && total === 100
        ? rows.map((row, i) => ({ name: row.examination_name ?? "Exam", w: Number(row.weightage_percentage), score: [80, 90, 70, 85, 75][i % 5] }))
        : null;

    return (
        <div className="max-w-4xl mx-auto space-y-6 pb-12">
            <PageHeader
                title="Term Weightage"
                description={`How much each examination counts towards the final annual result in ${year || "this academic year"}. The shares for a class must add up to 100%.`}
                icon={<Scale className="w-6 h-6 text-sky-600 dark:text-sky-400" />}
            />

            {/* Class picker */}
            {loadingLevels ? (
                <LoadingState className="py-4" />
            ) : levels.length === 0 ? (
                <p className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-sm text-slate-500 dark:border-slate-800">
                    No classes are set up yet. Add them in School Setup first.
                </p>
            ) : (
                <div className="space-y-2">
                    <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">Class</p>
                    <div className="flex gap-2 overflow-x-auto pb-1" role="tablist" aria-label="Class">
                        {levels.map((l) => (
                            <button
                                key={l.id}
                                type="button"
                                role="tab"
                                aria-selected={level === l.id}
                                onClick={() => {
                                    setLevel(l.id);
                                    setExamination("");
                                    setPercent("");
                                }}
                                className={`shrink-0 rounded-full px-4 py-1.5 text-sm font-semibold transition cursor-pointer ${
                                    level === l.id
                                        ? "bg-sky-600 text-white shadow-sm"
                                        : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                                }`}
                            >
                                {l.name}
                            </button>
                        ))}
                    </div>
                </div>
            )}

            {level && (
                <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                        <h2 className="font-semibold text-slate-900 dark:text-white">{levelName}: final result is made of</h2>
                        {total === 100 ? (
                            <span className="inline-flex items-center gap-1 text-sm font-semibold text-emerald-700 dark:text-emerald-400">
                                <CheckCircle2 className="h-4 w-4" /> 100%, ready
                            </span>
                        ) : total > 100 ? (
                            <span className="inline-flex items-center gap-1 text-sm font-semibold text-rose-600">
                                <AlertCircle className="h-4 w-4" /> {total}%, {total - 100}% too much
                            </span>
                        ) : (
                            <span className="text-sm font-semibold text-amber-700 dark:text-amber-400">
                                {total}% given, {remaining}% left
                            </span>
                        )}
                    </div>

                    {/* Stacked share bar */}
                    <div className="flex h-10 overflow-hidden rounded-lg bg-slate-100 dark:bg-slate-800">
                        {rows.map((row, i) => {
                            const w = Number(row.weightage_percentage);
                            return (
                                <div
                                    key={row.id}
                                    title={`${row.examination_name}: ${w}%`}
                                    className={`flex items-center justify-center border-r border-white/60 text-xs font-bold text-white ${COLOURS[i % COLOURS.length]}`}
                                    style={{ width: `${Math.min(100, w)}%` }}
                                >
                                    {w >= 8 ? `${w}%` : ""}
                                </div>
                            );
                        })}
                        {remaining > 0 && (
                            <div className="flex flex-1 items-center justify-center text-xs font-medium text-slate-400">
                                {rows.length === 0 ? "Nothing added yet" : `${remaining}% left`}
                            </div>
                        )}
                    </div>

                    {loadingRows ? (
                        <LoadingState className="py-6" />
                    ) : (
                        rows.length > 0 && (
                            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                                {rows.map((row, i) => (
                                    <li key={row.id} className="flex items-center gap-3 py-2.5">
                                        <span className={`h-3.5 w-3.5 shrink-0 rounded-sm ${COLOURS[i % COLOURS.length]}`} />
                                        <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-900 dark:text-white">
                                            {row.examination_name ?? row.examination}
                                        </span>
                                        <span className="text-lg font-bold tabular-nums text-slate-900 dark:text-white">
                                            {Number(row.weightage_percentage)}%
                                        </span>
                                        {canEdit && (
                                            <Button
                                                size="sm"
                                                variant="ghost"
                                                aria-label={`Remove ${row.examination_name}`}
                                                onClick={() => setItemToDelete({ id: row.id, name: row.examination_name ?? "this examination" })}
                                                className="h-9 w-9 p-0 text-slate-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950/50 cursor-pointer"
                                            >
                                                <Trash2 className="h-4 w-4" />
                                            </Button>
                                        )}
                                    </li>
                                ))}
                            </ul>
                        )
                    )}

                    {example && (
                        <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600 dark:bg-slate-950 dark:text-slate-400">
                            <b>Example:</b> a student scoring {example.map((e) => `${e.score}% in ${e.name}`).join(", ")} gets a final{" "}
                            <b>{(example.reduce((s, e) => s + (e.score * e.w) / 100, 0)).toFixed(1)}%</b>
                            {" "}({example.map((e) => `${e.score} × ${e.w / 100}`).join(" + ")}).
                        </p>
                    )}

                    {/* Add */}
                    {canEdit && total < 100 && (
                        <div className="space-y-2 border-t border-slate-100 pt-4 dark:border-slate-800">
                            <p className="text-sm font-semibold text-slate-900 dark:text-white">Add an examination</p>
                            {available.length === 0 ? (
                                <p className="text-sm text-slate-500">
                                    Every examination of {year} is already counted. Create another examination, or change a share by removing it and adding it again.
                                </p>
                            ) : (
                                <>
                                    <div className="flex flex-wrap items-end gap-3">
                                        <label className="min-w-[200px] flex-1 space-y-1">
                                            <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">Examination</span>
                                            <select
                                                className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                                                value={examination}
                                                onChange={(e) => setExamination(e.target.value)}
                                            >
                                                <option value="">Choose an examination</option>
                                                {available.map((exam) => (
                                                    <option key={exam.id} value={exam.id}>
                                                        {exam.name}
                                                    </option>
                                                ))}
                                            </select>
                                        </label>
                                        <label className="w-32 space-y-1">
                                            <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">Share</span>
                                            <div className="relative">
                                                <Input
                                                    type="number"
                                                    min={1}
                                                    max={remaining}
                                                    placeholder={String(remaining)}
                                                    value={percent}
                                                    onChange={(e) => setPercent(e.target.value)}
                                                    className="h-10 pr-7"
                                                />
                                                <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs font-bold text-slate-400">%</span>
                                            </div>
                                        </label>
                                        <Button
                                            onClick={handleAdd}
                                            disabled={create.isPending || !examination || !percent || !!percentProblem}
                                            className="h-10 gap-1.5 cursor-pointer"
                                        >
                                            {create.isPending ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
                                            Add
                                        </Button>
                                    </div>
                                    <div className="flex flex-wrap gap-1.5">
                                        {[remaining, 50, 40, 30, 20, 10]
                                            .filter((n, i, a) => n > 0 && n <= remaining && a.indexOf(n) === i)
                                            .map((n) => (
                                                <button
                                                    key={n}
                                                    type="button"
                                                    onClick={() => setPercent(String(n))}
                                                    className="rounded-full border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-600 hover:bg-slate-50 cursor-pointer dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
                                                >
                                                    {n === remaining ? `All that is left (${n}%)` : `${n}%`}
                                                </button>
                                            ))}
                                    </div>
                                    {percentProblem && <p className="text-sm text-rose-600">{percentProblem}</p>}
                                </>
                            )}
                        </div>
                    )}
                </div>
            )}

            <ConfirmationDialog
                open={!!itemToDelete}
                onOpenChange={(open) => !open && setItemToDelete(null)}
                title={`Stop counting ${itemToDelete?.name}?`}
                description="It will no longer count towards this class's final annual result. Its share becomes free to give to another examination."
                confirmLabel="Remove"
                variant="destructive"
                isLoading={remove.isPending}
                onConfirm={() => {
                    if (itemToDelete) remove.mutate(itemToDelete.id, { onSuccess: () => setItemToDelete(null) });
                }}
            />
        </div>
    );
}
