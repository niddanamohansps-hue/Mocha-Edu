"use client";

import { useState } from "react";
import Link from "next/link";
import { AlertCircle, ArrowRight, CheckCircle2, Lock, Scale, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import Unauthorized from "@/components/Unauthorized";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { PageHeader } from "@/components/common/PageLayout";
import { useApplyModeration, usePreviewModeration } from "@/hooks/useExamAllocation";
import { useExamSchedules, useExaminations } from "@/hooks/useExaminations";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";
import type { ModerationOptions, ModerationPreview } from "@/types/ExamAllocation";

const selectClass =
    "h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-200 cursor-pointer";
const inlineInput = "h-9 w-20 text-center text-base font-bold";

const REASONS = [
    "The paper was harder than intended.",
    "A question was out of syllabus.",
    "A question had a printing error.",
    "Approved by the Examination Committee.",
];

export default function ModerationPage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("moderate_exam_marks")) return <Unauthorized />;
    return <ModerationContent />;
}

function Step({ n, title, children, muted = false }: { n: number; title: string; children: React.ReactNode; muted?: boolean }) {
    return (
        <section className={`space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 ${muted ? "opacity-60" : ""}`}>
            <h2 className="flex items-center gap-2.5 font-semibold text-slate-900 dark:text-white">
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-sky-600 text-xs font-bold text-white">{n}</span>
                {title}
            </h2>
            {children}
        </section>
    );
}

function ModerationContent() {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    // Until someone picks, the first examination and paper are shown.
    const [pickedExam, setExaminationId] = useState<string | null>(null);
    const examinationId = pickedExam ?? examinations[0]?.id ?? "";
    const { data: schedules = [] } = useExamSchedules(examinationId || undefined);
    const [pickedPaper, setScheduleId] = useState<string | null>(null);
    const scheduleId = pickedPaper ?? schedules[0]?.id ?? "";
    const examination = examinations.find((e) => e.id === examinationId);
    const schedule = schedules.find((s) => s.id === scheduleId);

    const [method, setMethod] = useState<"add" | "scale">("add");
    const [value, setValue] = useState("");
    const [step, setStep] = useState("1");
    const [who, setWho] = useState<"all" | "below">("all");
    const [below, setBelow] = useState("");
    const [reason, setReason] = useState("");
    const [preview, setPreview] = useState<ModerationPreview | null>(null);
    const [onlyChanges, setOnlyChanges] = useState(false);
    const [confirming, setConfirming] = useState(false);
    const previewMutation = usePreviewModeration();
    const applyMutation = useApplyModeration();

    const reset = () => setPreview(null);
    const belowValue = who === "below" ? below : "";
    const options: ModerationOptions = { method, value, step, below: belowValue || undefined };
    const max = Number(schedule?.max_marks ?? 0);
    const pass = Number(schedule?.pass_marks ?? 0);

    const n = Number(value);
    const valueProblem =
        value === ""
            ? null
            : Number.isNaN(n)
              ? "Enter a number."
              : method === "add" && n === 0
                ? "Adding 0 changes nothing."
                : method === "scale" && n <= 0
                  ? "The multiplier must be above 0."
                  : method === "scale" && n === 1
                    ? "Multiplying by 1 changes nothing."
                    : null;
    const belowProblem = who === "below" && (below === "" || Number(below) <= 0 || Number(below) > max) ? `Enter a mark between 1 and ${max}.` : null;
    const ready = value !== "" && !valueProblem && !belowProblem;

    const sentence = !ready
        ? null
        : `${
              method === "add" ? `${n > 0 ? `Add ${n}` : `Take away ${-n}`} ${Math.abs(n) === 1 ? "mark" : "marks"}` : `Multiply marks by ${n}`
          } for ${who === "below" ? `students below ${below}` : "every student"}, rounded to ${
              step === "1" ? "whole marks" : step === "0.5" ? "half marks" : step === "0.25" ? "quarter marks" : "two decimals"
          }. Marks stay between 0 and ${max}.`;

    const rows = preview ? [...preview.rows].sort((a, b) => Number(b.passed_before !== b.passed_after) - Number(a.passed_before !== a.passed_after)) : [];
    const shownRows = onlyChanges ? rows.filter((r) => r.passed_before !== r.passed_after) : rows;
    const resultChanges = rows.filter((r) => r.passed_before !== r.passed_after).length;

    return (
        <div className="max-w-4xl mx-auto space-y-5 pb-20">
            <PageHeader
                icon={<Scale className="h-6 w-6 text-sky-600 dark:text-sky-400" />}
                title="Moderation"
                description="Adjust the marks of a whole paper before results are published, for example when a paper was too hard. You see the effect before anything changes."
            />

            {/* 1. Paper */}
            <Step n={1} title="Choose the paper">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <label className="space-y-1">
                        <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Examination</span>
                        <select
                            aria-label="Examination"
                            className={selectClass}
                            value={examinationId}
                            onChange={(e) => {
                                setExaminationId(e.target.value);
                                setScheduleId(null);
                                reset();
                            }}
                        >
                            <option value="">Choose an examination</option>
                            {examinations.map((exam) => (
                                <option key={exam.id} value={exam.id}>
                                    {exam.name}
                                    {exam.is_published ? " (results published)" : ""}
                                </option>
                            ))}
                        </select>
                    </label>
                    <label className="space-y-1">
                        <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Paper</span>
                        <select
                            aria-label="Paper"
                            className={selectClass}
                            value={scheduleId}
                            onChange={(e) => {
                                setScheduleId(e.target.value);
                                reset();
                            }}
                        >
                            <option value="">Choose a paper</option>
                            {schedules.map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.subject_name}: {s.level_name ? `${s.level_name} - ` : ""}
                                    {s.section_name}
                                </option>
                            ))}
                        </select>
                    </label>
                </div>
                {schedule && (
                    <p className="text-sm text-slate-600 dark:text-slate-400">
                        Out of <b>{max}</b>, pass mark <b>{pass}</b>.
                    </p>
                )}
            </Step>

            {!schedule || !examination ? (
                <EmptyState title="Choose an examination and a paper" description="Then describe the change to make." />
            ) : examination.is_published ? (
                <div className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50/60 p-5 dark:border-amber-900/40 dark:bg-amber-950/20">
                    <Lock className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                    <div className="space-y-1 text-sm">
                        <p className="font-semibold text-slate-900 dark:text-white">Results are published, so the whole paper can no longer be moderated.</p>
                        <p className="text-slate-600 dark:text-slate-400">
                            To change one student&apos;s mark, use a{" "}
                            <Link href="/dashboard/examinations/rechecks" className="font-semibold text-sky-600 hover:underline dark:text-sky-400">
                                recheck
                            </Link>{" "}
                            or give grace marks in{" "}
                            <Link href="/dashboard/examinations/marks" className="font-semibold text-sky-600 hover:underline dark:text-sky-400">
                                Marks Entry
                            </Link>
                            .
                        </p>
                    </div>
                </div>
            ) : (schedule.components?.length ?? 0) > 0 ? (
                <div className="space-y-2 rounded-2xl border border-slate-200 bg-white p-6 text-center dark:border-slate-800 dark:bg-slate-900">
                    <AlertCircle className="mx-auto h-6 w-6 text-slate-400" />
                    <p className="font-semibold text-slate-900 dark:text-white">This paper has parts (for example Theory and Practical)</p>
                    <p className="mx-auto max-w-md text-sm text-slate-500">
                        Moderation works on single-mark papers only. Change the parts&apos; marks in Marks Entry instead.
                    </p>
                </div>
            ) : (
                <>
                    {/* 2. The change, as a sentence */}
                    <Step n={2} title="Describe the change">
                        <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 dark:border-slate-700 dark:bg-slate-950" role="radiogroup">
                            {(
                                [
                                    ["add", "Add or take away marks"],
                                    ["scale", "Multiply marks"],
                                ] as const
                            ).map(([key, label]) => (
                                <button
                                    key={key}
                                    type="button"
                                    role="radio"
                                    aria-checked={method === key}
                                    onClick={() => {
                                        setMethod(key);
                                        setValue("");
                                        reset();
                                    }}
                                    className={`rounded-md px-3 py-1.5 text-sm font-semibold cursor-pointer ${
                                        method === key ? "bg-white text-sky-700 shadow-sm dark:bg-slate-800 dark:text-sky-300" : "text-slate-600 dark:text-slate-400"
                                    }`}
                                >
                                    {label}
                                </button>
                            ))}
                        </div>

                        <div className="flex flex-wrap items-center gap-2 text-base text-slate-800 dark:text-slate-200">
                            <span>{method === "add" ? "Add" : "Multiply every mark by"}</span>
                            <Input
                                type="number"
                                step="any"
                                aria-label={method === "add" ? "Marks to add" : "Multiplier"}
                                placeholder={method === "add" ? "5" : "1.1"}
                                value={value}
                                onChange={(e) => {
                                    setValue(e.target.value);
                                    reset();
                                }}
                                className={inlineInput}
                            />
                            {method === "add" && <span>marks</span>}
                            <span>for</span>
                            <select
                                aria-label="Which students"
                                className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-base font-semibold dark:border-slate-700 dark:bg-slate-950 cursor-pointer"
                                value={who}
                                onChange={(e) => {
                                    setWho(e.target.value as "all" | "below");
                                    if (e.target.value === "below" && !below) setBelow(String(pass));
                                    reset();
                                }}
                            >
                                <option value="all">every student</option>
                                <option value="below">only students below</option>
                            </select>
                            {who === "below" && (
                                <Input
                                    type="number"
                                    min={1}
                                    max={max}
                                    aria-label="Only students below this mark"
                                    value={below}
                                    onChange={(e) => {
                                        setBelow(e.target.value);
                                        reset();
                                    }}
                                    className={inlineInput}
                                />
                            )}
                        </div>

                        <div className="flex flex-wrap gap-1.5">
                            <span className="text-xs text-slate-500 self-center">Quick picks:</span>
                            {(method === "add"
                                ? [
                                      ["+1", "1"],
                                      ["+2", "2"],
                                      ["+5", "5"],
                                      ["−1", "-1"],
                                  ]
                                : [
                                      ["× 1.05", "1.05"],
                                      ["× 1.1", "1.1"],
                                      ["× 0.95", "0.95"],
                                  ]
                            ).map(([label, v]) => (
                                <button
                                    key={label}
                                    type="button"
                                    onClick={() => {
                                        setValue(v);
                                        reset();
                                    }}
                                    className="rounded-full border border-slate-200 px-2.5 py-0.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 cursor-pointer dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
                                >
                                    {label}
                                </button>
                            ))}
                            <button
                                type="button"
                                onClick={() => {
                                    setWho("below");
                                    setBelow(String(pass));
                                    reset();
                                }}
                                className="rounded-full border border-slate-200 px-2.5 py-0.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 cursor-pointer dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
                            >
                                Only those who failed (below {pass})
                            </button>
                        </div>

                        <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
                            Round to
                            <select
                                className="h-8 rounded-lg border border-slate-200 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950 cursor-pointer"
                                value={step}
                                onChange={(e) => {
                                    setStep(e.target.value);
                                    reset();
                                }}
                            >
                                <option value="1">whole marks</option>
                                <option value="0.5">half marks</option>
                                <option value="0.25">quarter marks</option>
                                <option value="0.01">two decimals</option>
                            </select>
                        </label>

                        {(valueProblem || belowProblem) && <p className="text-sm text-rose-600">{valueProblem ?? belowProblem}</p>}
                        {sentence && (
                            <p className="rounded-lg bg-sky-50 px-3 py-2 text-sm text-sky-900 dark:bg-sky-950/40 dark:text-sky-200">{sentence}</p>
                        )}

                        <Button
                            disabled={!ready || previewMutation.isPending}
                            onClick={() => previewMutation.mutate({ schedule: schedule.id, ...options }, { onSuccess: setPreview })}
                            className="h-10 gap-2 cursor-pointer"
                        >
                            <SlidersHorizontal className="h-4 w-4" />
                            {previewMutation.isPending ? "Working it out..." : "See the effect"}
                        </Button>
                        <p className="text-xs text-slate-500">Nothing changes until you apply it in step 3.</p>
                    </Step>

                    {/* 3. Preview and apply */}
                    <Step n={3} title="Check the effect and apply" muted={!preview}>
                        {!preview ? (
                            <p className="text-sm text-slate-500">Press “See the effect” above to preview the new marks.</p>
                        ) : (
                            <div className="space-y-4">
                                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                                    <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 dark:border-emerald-900 dark:bg-emerald-950/20">
                                        <p className="text-xs font-semibold text-emerald-800 dark:text-emerald-300">Students passing</p>
                                        <p className="mt-1 flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
                                            {preview.summary.passed_before}
                                            <ArrowRight className="h-5 w-5 text-slate-400" />
                                            <span className="text-emerald-700 dark:text-emerald-400">{preview.summary.passed_after}</span>
                                        </p>
                                        <p className="text-xs text-slate-500">of {preview.summary.students_with_marks} with marks</p>
                                    </div>
                                    <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                                        <p className="text-xs font-semibold text-slate-600 dark:text-slate-400">Class average</p>
                                        <p className="mt-1 flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
                                            {preview.summary.average_before ?? "–"}
                                            <ArrowRight className="h-5 w-5 text-slate-400" />
                                            {preview.summary.average_after ?? "–"}
                                        </p>
                                        <p className="text-xs text-slate-500">out of {max}</p>
                                    </div>
                                    <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                                        <p className="text-xs font-semibold text-slate-600 dark:text-slate-400">Marks changed</p>
                                        <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">{preview.summary.changed}</p>
                                        <p className="text-xs text-slate-500">
                                            {preview.summary.capped > 0 ? `${preview.summary.capped} stopped at the maximum ${max}` : "none hit the maximum"}
                                        </p>
                                    </div>
                                </div>

                                {rows.length === 0 ? (
                                    <p className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-sm text-slate-500 dark:border-slate-800">
                                        No student&apos;s mark would change. Try a different amount or group.
                                    </p>
                                ) : (
                                    <>
                                        <div className="flex flex-wrap items-center justify-between gap-2">
                                            <p className="text-sm font-semibold text-slate-900 dark:text-white">
                                                {resultChanges > 0
                                                    ? `${resultChanges} ${resultChanges === 1 ? "student's" : "students'"} result changes`
                                                    : "No one's pass or fail result changes"}
                                            </p>
                                            {resultChanges > 0 && (
                                                <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400 cursor-pointer">
                                                    <input type="checkbox" checked={onlyChanges} onChange={(e) => setOnlyChanges(e.target.checked)} />
                                                    Show only them
                                                </label>
                                            )}
                                        </div>
                                        <ul className="max-h-96 divide-y divide-slate-100 overflow-y-auto rounded-xl border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
                                            {shownRows.map((row) => {
                                                const delta = Math.round((Number(row.new) - Number(row.old)) * 100) / 100;
                                                const flip = row.passed_before !== row.passed_after;
                                                return (
                                                    <li
                                                        key={row.mark_id}
                                                        className={`flex flex-wrap items-center gap-3 px-4 py-2.5 ${
                                                            flip ? (row.passed_after ? "bg-emerald-50/60 dark:bg-emerald-950/20" : "bg-rose-50/60 dark:bg-rose-950/20") : ""
                                                        }`}
                                                    >
                                                        <span className="min-w-0 flex-1">
                                                            <span className="block truncate text-sm font-semibold text-slate-900 dark:text-white">{row.name}</span>
                                                            <span className="text-xs text-slate-500">{row.enrollment_id}</span>
                                                        </span>
                                                        <span className="flex items-center gap-2 font-mono text-sm tabular-nums">
                                                            <span className="text-slate-500">{Number(row.old)}</span>
                                                            <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                                                            <span className="font-bold text-slate-900 dark:text-white">{Number(row.new)}</span>
                                                            <span className={`w-12 text-right text-xs font-semibold ${delta > 0 ? "text-emerald-600" : "text-rose-600"}`}>
                                                                {delta > 0 ? `+${delta}` : delta}
                                                            </span>
                                                        </span>
                                                        <span className="w-24 text-right text-xs font-semibold">
                                                            {!flip ? (
                                                                <span className="text-slate-400">{row.passed_after ? "Still passes" : "Still below pass"}</span>
                                                            ) : row.passed_after ? (
                                                                <span className="text-emerald-700 dark:text-emerald-400">Now passes</span>
                                                            ) : (
                                                                <span className="text-rose-700 dark:text-rose-400">Now fails</span>
                                                            )}
                                                        </span>
                                                    </li>
                                                );
                                            })}
                                        </ul>

                                        <div className="space-y-2 border-t border-slate-100 pt-4 dark:border-slate-800">
                                            <label htmlFor="moderation-reason" className="text-sm font-semibold text-slate-900 dark:text-white">
                                                Why? <span className="font-normal text-slate-500">(kept in the change history)</span>
                                            </label>
                                            <div className="flex flex-wrap gap-1.5">
                                                {REASONS.map((r) => (
                                                    <button
                                                        key={r}
                                                        type="button"
                                                        onClick={() => setReason((cur) => (cur.trim() ? `${cur.trim()} ${r}` : r))}
                                                        className="rounded-full border border-slate-200 px-2.5 py-0.5 text-xs text-slate-600 hover:bg-slate-50 cursor-pointer dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
                                                    >
                                                        + {r.replace(/\.$/, "")}
                                                    </button>
                                                ))}
                                            </div>
                                            <Textarea
                                                id="moderation-reason"
                                                rows={2}
                                                maxLength={500}
                                                value={reason}
                                                onChange={(e) => setReason(e.target.value)}
                                                placeholder="For example: the paper was harder than intended; approved by the Examination Committee on 2 Dec."
                                                className="text-sm"
                                            />
                                            <Button
                                                disabled={reason.trim().length < 5 || applyMutation.isPending}
                                                onClick={() => setConfirming(true)}
                                                className="h-10 w-full gap-2 cursor-pointer sm:w-auto"
                                            >
                                                <CheckCircle2 className="h-4 w-4" />
                                                Apply to {preview.summary.changed} {preview.summary.changed === 1 ? "student" : "students"}
                                            </Button>
                                            {reason.trim().length < 5 && <p className="text-xs text-slate-500">Write a short reason to apply.</p>}
                                        </div>
                                    </>
                                )}
                            </div>
                        )}
                    </Step>

                    <ConfirmationDialog
                        open={confirming}
                        onOpenChange={setConfirming}
                        title={`Change ${preview?.summary.changed ?? 0} students' marks?`}
                        description={`${sentence ?? ""} The old marks are kept in the change history.`}
                        confirmLabel="Apply"
                        isLoading={applyMutation.isPending}
                        onConfirm={() =>
                            preview &&
                            applyMutation.mutate(
                                { schedule: schedule.id, reason: reason.trim(), expected_changed: preview.summary.changed, ...options },
                                {
                                    onSuccess: () => {
                                        setConfirming(false);
                                        setPreview(null);
                                        setReason("");
                                        setValue("");
                                    },
                                }
                            )
                        }
                    />
                </>
            )}
        </div>
    );
}
