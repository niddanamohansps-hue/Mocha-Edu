"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2, LoaderCircle, Plus, Sliders, Sparkles, Trash2 } from "lucide-react";
import axiosInstance from "@/lib/axios";
import { useCreateGradeBoundary, useDeleteGradeBoundary, useGradeBoundaries } from "@/hooks/useExaminations";
import { usePermissions } from "@/providers/PermissionProvider";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import Unauthorized from "@/components/Unauthorized";
import { ErrorState } from "@/components/feedback/ErrorState";
import { LoadingState } from "@/components/feedback/LoadingState";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { PageHeader } from "@/components/common/PageLayout";
import type { GradeBoundary } from "@/types/Examinations";

/**
 * Ready-made scales. Bands touch (one band's lower end is the next band's upper end) so no percentage is left out:
 * both ends count, and the higher grade is checked first, so exactly 91% is A1 and 90.5% is A2.
 */
const PRESETS: { name: string; hint: string; bands: [string, number, number, number | null][] }[] = [
    {
        name: "CBSE 9-point",
        hint: "A1 to E2, grade points 10 to 4",
        bands: [
            ["A1", 91, 100, 10],
            ["A2", 81, 91, 9],
            ["B1", 71, 81, 8],
            ["B2", 61, 71, 7],
            ["C1", 51, 61, 6],
            ["C2", 41, 51, 5],
            ["D", 33, 41, 4],
            ["E1", 21, 33, null],
            ["E2", 0, 21, null],
        ],
    },
    {
        name: "Simple A–F",
        hint: "A+ to F, no grade points",
        bands: [
            ["A+", 90, 100, null],
            ["A", 80, 90, null],
            ["B", 70, 80, null],
            ["C", 60, 70, null],
            ["D", 50, 60, null],
            ["E", 33, 50, null],
            ["F", 0, 33, null],
        ],
    },
];

const BAND_COLOURS = [
    "bg-emerald-500",
    "bg-teal-500",
    "bg-sky-500",
    "bg-indigo-500",
    "bg-violet-500",
    "bg-amber-500",
    "bg-orange-500",
    "bg-rose-500",
    "bg-red-600",
];

const pct = (n: number) => `${Number.isInteger(n) ? n : n.toFixed(2)}%`;

/** Percent ranges no grade covers. Touching bands leave no gap. */
function gapsIn(bands: { min: number; max: number }[]) {
    const gaps: [number, number][] = [];
    let cursor = 0;
    for (const b of [...bands].sort((x, y) => x.min - y.min)) {
        if (b.min > cursor) gaps.push([cursor, b.min]);
        cursor = Math.max(cursor, b.max);
    }
    if (cursor < 100) gaps.push([cursor, 100]);
    return gaps;
}

export default function GradingPage() {
    const { can, isOwner } = usePermissions();
    const canManage = isOwner || can("manage_grading");
    const { selectedYear } = useAcademicYear();
    const academicYear = selectedYear?.name || "";
    const queryClient = useQueryClient();

    const { data: boundaries = [], isLoading, isError, refetch } = useGradeBoundaries(academicYear || undefined);
    const { mutate: createBoundary, isPending: isCreating } = useCreateGradeBoundary();
    const { mutate: deleteBoundary, isPending: isDeleting } = useDeleteGradeBoundary();

    const [form, setForm] = useState({ min_percentage: "", max_percentage: "", grade_label: "", grade_point: "" });
    const [boundaryToDelete, setBoundaryToDelete] = useState<{ id: string; label: string } | null>(null);
    const [presetToApply, setPresetToApply] = useState<(typeof PRESETS)[number] | null>(null);

    // One request per band, one message at the end.
    const applyPreset = useMutation({
        mutationFn: async (preset: (typeof PRESETS)[number]) => {
            for (const [label, min, max, point] of preset.bands) {
                await axiosInstance.post("/examinations/grading/", {
                    academic_year: academicYear,
                    grade_label: label,
                    min_percentage: String(min),
                    max_percentage: String(max),
                    grade_point: point === null ? null : String(point),
                });
            }
        },
        onSettled: () => queryClient.invalidateQueries({ queryKey: ["examinations", "grading"] }),
        onSuccess: (_d, preset) => {
            toast.success(`${preset.name} scale added`);
            setPresetToApply(null);
        },
        onError: () => toast.error("Some grades could not be added. Check the scale below and add the rest by hand."),
    });

    if (!canManage) return <Unauthorized />;

    const sorted = [...boundaries].sort((a, b) => Number(b.min_percentage) - Number(a.min_percentage));
    const bands = sorted.map((b) => ({ b, min: Number(b.min_percentage), max: Number(b.max_percentage) }));
    const gaps = gapsIn(bands);
    const lowest = bands.length ? Math.min(...bands.map((x) => x.min)) : null;

    // Live check of the form against the scale.
    const fMin = form.min_percentage === "" ? null : Number(form.min_percentage);
    const fMax = form.max_percentage === "" ? null : Number(form.max_percentage);
    const formProblem =
        fMin === null || fMax === null
            ? null
            : fMin < 0 || fMax > 100
              ? "Percentages must be between 0 and 100."
              : fMin >= fMax
                ? "“From” must be lower than “up to”."
                : (() => {
                      const clash = bands.find((x) => fMin < x.max && fMax > x.min);
                      return clash ? `Overlaps grade ${clash.b.grade_label} (${pct(clash.min)}–${pct(clash.max)}).` : null;
                  })();

    const handleCreate = () => {
        if (!form.min_percentage || !form.max_percentage || !form.grade_label || formProblem) return;
        createBoundary(
            {
                academic_year: academicYear,
                min_percentage: form.min_percentage,
                max_percentage: form.max_percentage,
                grade_label: form.grade_label.trim().toUpperCase(),
                grade_point: form.grade_point ? form.grade_point : null,
            } as Partial<GradeBoundary>,
            { onSuccess: () => setForm({ min_percentage: "", max_percentage: lowest === null ? "" : form.min_percentage, grade_label: "", grade_point: "" }) }
        );
    };

    return (
        <div className="space-y-6 max-w-4xl mx-auto pb-12">
            <PageHeader
                title="Grading Scale"
                description={`Which grade a student gets for each percentage, for ${academicYear || "this academic year"}. Used on report cards and transcripts.`}
                icon={<Sliders className="w-6 h-6 text-sky-600 dark:text-sky-400" />}
            />

            {isLoading ? (
                <LoadingState className="py-12" />
            ) : isError ? (
                <ErrorState onRetry={refetch} />
            ) : (
                <>
                    {/* Start from a ready-made scale */}
                    {bands.length === 0 && (
                        <div className="rounded-2xl border border-sky-200 bg-sky-50/60 p-5 dark:border-sky-900 dark:bg-sky-950/20 space-y-3">
                            <div className="flex items-center gap-2">
                                <Sparkles className="h-5 w-5 text-sky-600" />
                                <h2 className="font-semibold text-slate-900 dark:text-white">No grading scale yet. Start from a ready-made one:</h2>
                            </div>
                            <div className="grid gap-3 sm:grid-cols-2">
                                {PRESETS.map((p) => (
                                    <button
                                        key={p.name}
                                        type="button"
                                        onClick={() => setPresetToApply(p)}
                                        className="rounded-xl border-2 border-slate-200 bg-white p-4 text-left transition hover:border-sky-400 cursor-pointer dark:border-slate-800 dark:bg-slate-900"
                                    >
                                        <p className="font-bold text-slate-900 dark:text-white">{p.name}</p>
                                        <p className="text-xs text-slate-500">{p.hint}</p>
                                        <div className="mt-2 flex h-2 overflow-hidden rounded-full">
                                            {p.bands.map(([label, min, max], i) => (
                                                <div key={label} className={BAND_COLOURS[i % BAND_COLOURS.length]} style={{ width: `${max - min}%` }} />
                                            ))}
                                        </div>
                                    </button>
                                ))}
                            </div>
                            <p className="text-xs text-slate-500">Or add your own grades one by one below. You can change a ready-made scale afterwards.</p>
                        </div>
                    )}

                    {/* The scale, drawn from 0 to 100 */}
                    {bands.length > 0 && (
                        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 space-y-3">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                                <h2 className="font-semibold text-slate-900 dark:text-white">Your scale</h2>
                                {gaps.length === 0 ? (
                                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 dark:text-emerald-400">
                                        <CheckCircle2 className="h-4 w-4" /> Every percentage from 0 to 100 gets a grade
                                    </span>
                                ) : (
                                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-amber-700 dark:text-amber-400">
                                        <AlertTriangle className="h-4 w-4" /> {gaps.length} {gaps.length === 1 ? "gap" : "gaps"} without a grade
                                    </span>
                                )}
                            </div>
                            <div className="relative flex h-10 overflow-hidden rounded-lg bg-[repeating-linear-gradient(45deg,#fde68a,#fde68a_6px,#fef3c7_6px,#fef3c7_12px)] dark:bg-[repeating-linear-gradient(45deg,#78350f,#78350f_6px,#451a03_6px,#451a03_12px)]">
                                {[...bands].reverse().map(({ b, min, max }) => (
                                    <div
                                        key={b.id}
                                        title={`${b.grade_label}: ${pct(min)} to ${pct(max)}`}
                                        className={`absolute inset-y-0 flex items-center justify-center border-r border-white/60 text-xs font-bold text-white ${
                                            BAND_COLOURS[sorted.indexOf(b) % BAND_COLOURS.length]
                                        }`}
                                        style={{ left: `${min}%`, width: `${max - min}%` }}
                                    >
                                        {max - min >= 5 ? b.grade_label : ""}
                                    </div>
                                ))}
                            </div>
                            <div className="flex justify-between text-[10px] font-medium text-slate-400">
                                {[0, 20, 40, 60, 80, 100].map((n) => (
                                    <span key={n}>{n}%</span>
                                ))}
                            </div>
                            {gaps.length > 0 && (
                                <p className="text-xs text-amber-800 dark:text-amber-300">
                                    No grade for {gaps.map(([a, b]) => `${pct(a)}–${pct(b)}`).join(", ")}. Students scoring there get no grade on
                                    their report card.{" "}
                                    <button
                                        type="button"
                                        className="font-semibold underline cursor-pointer"
                                        onClick={() => setForm((f) => ({ ...f, min_percentage: String(gaps[0][0]), max_percentage: String(gaps[0][1]) }))}
                                    >
                                        Fill the first gap
                                    </button>
                                </p>
                            )}
                        </div>
                    )}

                    {/* Grades */}
                    {bands.length > 0 && (
                        <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
                            {bands.map(({ b, min, max }, i) => {
                                const touchesNext = bands.some((x) => x.min === max && x.b.id !== b.id);
                                return (
                                    <li key={b.id} className="flex items-center gap-4 px-4 py-3">
                                        <span
                                            className={`flex h-10 w-14 shrink-0 items-center justify-center rounded-lg text-sm font-extrabold text-white ${
                                                BAND_COLOURS[i % BAND_COLOURS.length]
                                            }`}
                                        >
                                            {b.grade_label}
                                        </span>
                                        <div className="min-w-0 flex-1">
                                            <p className="text-sm font-semibold text-slate-900 dark:text-white">
                                                {pct(min)} {touchesNext ? `to under ${pct(max)}` : `to ${pct(max)}`}
                                            </p>
                                            <p className="text-xs text-slate-500">
                                                {b.grade_point !== null && b.grade_point !== undefined
                                                    ? `Grade point ${Number(b.grade_point)}`
                                                    : "No grade point"}
                                            </p>
                                        </div>
                                        <Button
                                            size="sm"
                                            variant="ghost"
                                            aria-label={`Remove grade ${b.grade_label}`}
                                            onClick={() => setBoundaryToDelete({ id: String(b.id), label: b.grade_label })}
                                            className="h-9 w-9 p-0 text-slate-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950/50 cursor-pointer"
                                        >
                                            <Trash2 className="h-4 w-4" />
                                        </Button>
                                    </li>
                                );
                            })}
                        </ul>
                    )}

                    {/* Add a grade */}
                    <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 space-y-3">
                        <h2 className="flex items-center gap-2 font-semibold text-slate-900 dark:text-white">
                            <Plus className="h-4 w-4 text-sky-600" /> Add a grade
                        </h2>
                        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                            <label className="space-y-1">
                                <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Grade</span>
                                <Input
                                    placeholder="A1"
                                    value={form.grade_label}
                                    onChange={(e) => setForm((f) => ({ ...f, grade_label: e.target.value }))}
                                    className="h-10 font-bold uppercase"
                                />
                            </label>
                            <label className="space-y-1">
                                <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">From</span>
                                <div className="relative">
                                    <Input
                                        type="number"
                                        step="0.01"
                                        min={0}
                                        max={100}
                                        placeholder="91"
                                        value={form.min_percentage}
                                        onChange={(e) => setForm((f) => ({ ...f, min_percentage: e.target.value }))}
                                        className="h-10 pr-7"
                                    />
                                    <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs font-bold text-slate-400">%</span>
                                </div>
                            </label>
                            <label className="space-y-1">
                                <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Up to</span>
                                <div className="relative">
                                    <Input
                                        type="number"
                                        step="0.01"
                                        min={0}
                                        max={100}
                                        placeholder="100"
                                        value={form.max_percentage}
                                        onChange={(e) => setForm((f) => ({ ...f, max_percentage: e.target.value }))}
                                        className="h-10 pr-7"
                                    />
                                    <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs font-bold text-slate-400">%</span>
                                </div>
                            </label>
                            <label className="space-y-1">
                                <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                                    Grade point <span className="font-normal text-slate-400">(optional)</span>
                                </span>
                                <Input
                                    type="number"
                                    step="0.1"
                                    min={0}
                                    placeholder="10"
                                    value={form.grade_point}
                                    onChange={(e) => setForm((f) => ({ ...f, grade_point: e.target.value }))}
                                    className="h-10"
                                />
                            </label>
                        </div>
                        {formProblem ? (
                            <p className="text-sm text-rose-600 dark:text-rose-400">{formProblem}</p>
                        ) : (
                            <p className="text-xs text-slate-500">
                                Tip: the next grade down can start where this one ends (for example 81 to 91, then 91 to 100). A student on exactly 91%
                                gets the higher grade.
                            </p>
                        )}
                        <Button
                            onClick={handleCreate}
                            disabled={isCreating || !form.min_percentage || !form.max_percentage || !form.grade_label.trim() || !!formProblem}
                            className="h-10 gap-2 cursor-pointer"
                        >
                            {isCreating ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
                            Add grade
                        </Button>
                    </div>
                </>
            )}

            <ConfirmationDialog
                open={!!presetToApply}
                onOpenChange={(open) => !open && setPresetToApply(null)}
                title={`Use the ${presetToApply?.name} scale?`}
                description={`${presetToApply?.bands.map(([l, min, max]) => `${l} ${min}–${max}%`).join(", ")}. You can delete or add grades afterwards.`}
                confirmLabel="Use this scale"
                isLoading={applyPreset.isPending}
                onConfirm={() => presetToApply && applyPreset.mutate(presetToApply)}
            />

            <ConfirmationDialog
                open={!!boundaryToDelete}
                onOpenChange={(open) => !open && setBoundaryToDelete(null)}
                title={`Remove grade ${boundaryToDelete?.label}?`}
                description="Students whose percentage falls in this range will get no grade until you add one that covers it."
                confirmLabel="Remove grade"
                variant="destructive"
                isLoading={isDeleting}
                onConfirm={() => {
                    if (boundaryToDelete) deleteBoundary(boundaryToDelete.id, { onSuccess: () => setBoundaryToDelete(null) });
                }}
            />
        </div>
    );
}
