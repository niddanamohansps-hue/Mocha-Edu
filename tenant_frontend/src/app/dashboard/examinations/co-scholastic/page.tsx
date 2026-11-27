"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Award, CheckCircle2, LoaderCircle, Palette, Plus, Save, Search, Sparkles, Undo2 } from "lucide-react";
import axiosInstance from "@/lib/axios";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { PageHeader } from "@/components/common/PageLayout";
import { useSections } from "@/hooks/useAcademics";
import {
    useBulkSubmitCoScholasticGrades,
    useCoScholasticActivities,
    useCoScholasticGrades,
    useCreateCoScholasticActivity,
    useExaminations,
} from "@/hooks/useExaminations";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";

const GRADES = ["A", "B", "C", "D", "E"];
const GRADE_MEANING: Record<string, string> = { A: "Outstanding", B: "Very good", C: "Good", D: "Fair", E: "Needs improvement" };
const GRADE_ON: Record<string, string> = {
    A: "bg-emerald-600 border-emerald-600 text-white",
    B: "bg-teal-600 border-teal-600 text-white",
    C: "bg-sky-600 border-sky-600 text-white",
    D: "bg-amber-500 border-amber-500 text-white",
    E: "bg-rose-600 border-rose-600 text-white",
};

const STANDARD_AREAS = [
    { name: "Art Education", code: "ART" },
    { name: "Health & Physical Education", code: "HPE" },
    { name: "Work Experience / SUPW", code: "WE" },
    { name: "Discipline & Personal Conduct", code: "DISC" },
];

export default function CoScholasticPage() {
    const { can, isOwner } = usePermissions();
    const canSetUp = isOwner || can("manage_examinations");
    const canEnter = isOwner || can("enter_marks");
    if (!canSetUp && !canEnter && !can("view_examinations")) return <Unauthorized />;
    return <CoScholasticContent canSetUp={canSetUp} canEnter={canEnter} />;
}

function CoScholasticContent({ canSetUp, canEnter }: { canSetUp: boolean; canEnter: boolean }) {
    const { data: activities = [], isLoading: loadingActivities } = useCoScholasticActivities();
    // Until someone picks a tab, a school with no areas yet starts on setting them up.
    const [picked, setActiveTab] = useState<"grades" | "activities" | null>(null);
    const activeTab = picked ?? (!loadingActivities && activities.length === 0 ? "activities" : "grades");

    const tab = (key: "grades" | "activities", icon: React.ReactNode, label: string, count?: number) => (
        <button
            type="button"
            role="tab"
            aria-selected={activeTab === key}
            onClick={() => setActiveTab(key)}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition cursor-pointer ${
                activeTab === key
                    ? "border border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800/80 dark:bg-sky-950/60 dark:text-sky-300"
                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            }`}
        >
            {icon}
            {label}
            {count ? <span className="rounded-full bg-white px-1.5 text-[11px] font-bold text-slate-700 dark:bg-slate-900 dark:text-slate-300">{count}</span> : null}
        </button>
    );

    return (
        <div className="max-w-6xl mx-auto space-y-6 pb-12">
            <PageHeader
                icon={<Palette className="h-6 w-6 text-sky-600 dark:text-sky-400" />}
                title="Co-Scholastic Grades"
                description="Grades A to E for areas outside the subjects, such as art, sports and conduct. They appear on the report card."
            />

            <div className="flex items-center gap-2 border-b border-slate-200 pb-2 dark:border-slate-800" role="tablist">
                {tab("grades", <Award className="h-4 w-4" />, "Give grades")}
                {tab("activities", <Palette className="h-4 w-4" />, "Areas", activities.length)}
            </div>

            {activeTab === "grades" ? (
                <GradeEntry canEnter={canEnter} onNavigateToActivities={() => setActiveTab("activities")} />
            ) : (
                <Activities canSetUp={canSetUp} />
            )}
        </div>
    );
}

function Activities({ canSetUp }: { canSetUp: boolean }) {
    const { data: activities = [], isLoading } = useCoScholasticActivities();
    const create = useCreateCoScholasticActivity();
    const [name, setName] = useState("");
    const [code, setCode] = useState("");
    const [seeding, setSeeding] = useState(false);
    const missingStandard = STANDARD_AREAS.filter((d) => !activities.some((a) => a.name.toLowerCase() === d.name.toLowerCase()));

    const handleAdd = () => {
        if (!name.trim()) return;
        create.mutate(
            { name: name.trim(), code: code.trim().toUpperCase(), order: activities.length + 1, is_active: true },
            {
                onSuccess: () => {
                    setName("");
                    setCode("");
                },
            }
        );
    };

    const handleSeedDefaults = async () => {
        setSeeding(true);
        try {
            for (let i = 0; i < missingStandard.length; i++) {
                const d = missingStandard[i];
                await create.mutateAsync({ name: d.name, code: d.code, order: activities.length + i + 1, is_active: true });
            }
        } finally {
            setSeeding(false);
        }
    };

    return (
        <section className="space-y-5">
            {canSetUp && missingStandard.length > 0 && activities.length === 0 && (
                <div className="rounded-2xl border border-sky-200 bg-sky-50/60 p-5 dark:border-sky-900 dark:bg-sky-950/20 space-y-3">
                    <div className="flex items-center gap-2">
                        <Sparkles className="h-5 w-5 text-sky-600" />
                        <h2 className="font-semibold text-slate-900 dark:text-white">Start with the standard CBSE areas</h2>
                    </div>
                    <div className="flex flex-wrap gap-2">
                        {STANDARD_AREAS.map((d) => (
                            <span key={d.code} className="rounded-full border border-slate-200 bg-white px-3 py-1 text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                                {d.name}
                            </span>
                        ))}
                    </div>
                    <Button onClick={handleSeedDefaults} disabled={seeding} className="gap-2 cursor-pointer">
                        {seeding ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
                        Add these 4 areas
                    </Button>
                    <p className="text-xs text-slate-500">Or add your own below.</p>
                </div>
            )}

            {isLoading ? (
                <LoadingState className="py-10" />
            ) : activities.length === 0 ? (
                !canSetUp && <EmptyState title="No areas set up yet" description="The Exam Cell sets up the areas that are graded." className="py-10" />
            ) : (
                <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
                    {activities.map((a, idx) => (
                        <li key={a.id} className="flex items-center gap-3 px-4 py-3">
                            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-sm font-bold text-slate-500 dark:bg-slate-800">
                                {idx + 1}
                            </span>
                            <span className="min-w-0 flex-1">
                                <span className="block font-semibold text-slate-900 dark:text-white">{a.name}</span>
                                {a.code && <span className="text-xs font-mono text-slate-500">{a.code}</span>}
                            </span>
                            {a.is_active ? (
                                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 dark:text-emerald-400">
                                    <CheckCircle2 className="h-3.5 w-3.5" /> Graded
                                </span>
                            ) : (
                                <span className="text-xs font-semibold text-slate-400">Not graded</span>
                            )}
                        </li>
                    ))}
                </ul>
            )}

            {canSetUp && (
                <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 space-y-3">
                    <h2 className="flex items-center gap-2 font-semibold text-slate-900 dark:text-white">
                        <Plus className="h-4 w-4 text-sky-600" /> Add an area
                    </h2>
                    <div className="flex flex-wrap items-end gap-3">
                        <label className="min-w-[220px] flex-1 space-y-1">
                            <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Name</span>
                            <Input placeholder="e.g. Music, Yoga, Scouts & Guides" value={name} onChange={(e) => setName(e.target.value)} className="h-10" />
                        </label>
                        <label className="w-36 space-y-1">
                            <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                                Short code <span className="font-normal text-slate-400">(optional)</span>
                            </span>
                            <Input placeholder="MUS" value={code} onChange={(e) => setCode(e.target.value)} className="h-10 font-mono uppercase" />
                        </label>
                        <Button onClick={handleAdd} disabled={create.isPending || !name.trim()} className="h-10 gap-1.5 cursor-pointer">
                            {create.isPending && !seeding ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
                            Add area
                        </Button>
                    </div>
                </div>
            )}
        </section>
    );
}

function GradeEntry({ canEnter, onNavigateToActivities }: { canEnter: boolean; onNavigateToActivities: () => void }) {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    const { data: sections = [] } = useSections();
    const { data: activities = [] } = useCoScholasticActivities();

    // Until someone picks, the first examination and section are shown.
    const [pickedExam, setExaminationId] = useState<string | null>(null);
    const [pickedSection, setSectionId] = useState<string | null>(null);
    const examinationId = pickedExam ?? examinations[0]?.id ?? "";
    const sectionId = pickedSection ?? sections[0]?.id ?? "";
    const [search, setSearch] = useState("");

    const examination = examinations.find((e) => e.id === examinationId);
    const active = activities.filter((a) => a.is_active);

    const { data: roster, isLoading: loadingRoster } = useQuery({
        queryKey: ["examinations", "co-scholastic", "roster", sectionId, examination?.end_date],
        enabled: !!sectionId && !!examination,
        queryFn: async () =>
            (await axiosInstance.get(`/attendance/sections/${sectionId}/roster/`, { params: { date: examination?.end_date } })).data
                .students as { student: string; full_name: string; enrollment_id: string }[],
    });

    const saved = useCoScholasticGrades(examinationId || undefined);
    const submit = useBulkSubmitCoScholasticGrades();

    // "student|activity" -> grade letter
    const [edits, setEdits] = useState<Record<string, string>>({});
    const grades = useMemo(() => {
        const base: Record<string, string> = {};
        for (const g of saved.data ?? []) base[`${g.student}|${g.activity}`] = g.grade;
        return { ...base, ...edits };
    }, [saved.data, edits]);

    const records = useMemo(
        () =>
            Object.entries(grades)
                .filter(([, grade]) => grade !== "")
                .map(([key, grade]) => {
                    const [student, activity] = key.split("|");
                    return { student, activity, grade };
                })
                .filter((r) => roster?.some((s) => s.student === r.student)),
        [grades, roster]
    );

    const unsavedCount = Object.keys(edits).length;
    const setGrade = (student: string, activity: string, grade: string) =>
        setEdits((g) => ({ ...g, [`${student}|${activity}`]: grades[`${student}|${activity}`] === grade ? "" : grade }));
    const fillColumn = (activity: string, grade: string) =>
        setEdits((g) => {
            const next = { ...g };
            for (const s of roster ?? []) if (!grades[`${s.student}|${activity}`]) next[`${s.student}|${activity}`] = grade;
            return next;
        });

    if (active.length === 0) {
        return (
            <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-8 text-center dark:border-slate-800 dark:bg-slate-900">
                <Palette className="mx-auto h-10 w-10 text-sky-600 dark:text-sky-400" />
                <div className="space-y-1">
                    <h3 className="text-base font-bold text-slate-900 dark:text-white">Set up the areas first</h3>
                    <p className="mx-auto max-w-md text-sm text-slate-500">
                        Before giving grades, add the areas you grade, such as Art Education, Health & Physical Education or Discipline.
                    </p>
                </div>
                <Button onClick={onNavigateToActivities} className="gap-2 cursor-pointer">
                    Set up areas <ArrowRight className="h-4 w-4" />
                </Button>
            </div>
        );
    }

    const total = (roster?.length ?? 0) * active.length;
    const given = (roster ?? []).reduce((n, s) => n + active.filter((a) => grades[`${s.student}|${a.id}`]).length, 0);
    const q = search.trim().toLowerCase();
    const shown = (roster ?? []).filter((s) => !q || s.full_name.toLowerCase().includes(q) || s.enrollment_id.toLowerCase().includes(q));

    return (
        <section className="space-y-4 pb-4">
            {/* Pickers */}
            <div className="flex flex-wrap items-end gap-3 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <label className="w-full space-y-1 sm:w-60">
                    <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">Examination</span>
                    <select
                        className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                        value={examinationId}
                        onChange={(e) => {
                            setExaminationId(e.target.value);
                            setEdits({});
                        }}
                    >
                        <option value="">Choose an examination</option>
                        {examinations.map((exam) => (
                            <option key={exam.id} value={exam.id}>
                                {exam.name}
                            </option>
                        ))}
                    </select>
                </label>
                <label className="w-full space-y-1 sm:w-60">
                    <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">Class</span>
                    <select
                        className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                        value={sectionId}
                        onChange={(e) => setSectionId(e.target.value)}
                    >
                        <option value="">Choose a class</option>
                        {sections.map((s) => (
                            <option key={s.id} value={s.id}>
                                {s.level_name} - {s.name}
                            </option>
                        ))}
                    </select>
                </label>
                {roster && roster.length > 0 && (
                    <div className="relative w-full sm:ml-auto sm:w-56">
                        <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                        <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Find a student" className="h-10 pl-8" aria-label="Find a student" />
                    </div>
                )}
            </div>

            {/* Legend + progress */}
            <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600 dark:text-slate-400">
                    {GRADES.map((g) => (
                        <span key={g} className="inline-flex items-center gap-1">
                            <span className={`flex h-5 w-5 items-center justify-center rounded text-[11px] font-bold ${GRADE_ON[g]}`}>{g}</span>
                            {GRADE_MEANING[g]}
                        </span>
                    ))}
                </div>
                {total > 0 && (
                    <span className="text-sm font-semibold text-slate-700 dark:text-slate-300">
                        {given} of {total} grades given
                    </span>
                )}
            </div>

            {!examinationId || !sectionId ? (
                <EmptyState title="Choose an examination and a class" description="The students and areas will appear here." className="py-12" />
            ) : loadingRoster ? (
                <LoadingState className="py-12" />
            ) : !roster || roster.length === 0 ? (
                <EmptyState title="No students in this class" description="Check the class's enrolments in Student Management." className="py-12" />
            ) : (
                <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
                    <table className="w-full text-sm">
                        <thead>
                            <tr className="border-b border-slate-200 dark:border-slate-800">
                                <th className="sticky left-0 z-10 min-w-48 bg-white px-4 py-3 text-left font-semibold text-slate-700 dark:bg-slate-900 dark:text-slate-300">
                                    Student
                                </th>
                                {active.map((a) => (
                                    <th key={a.id} className="min-w-44 px-3 py-3 text-center font-semibold text-slate-700 dark:text-slate-300">
                                        <div>{a.name}</div>
                                        {canEnter && (
                                            <select
                                                aria-label={`Give everyone without a grade in ${a.name} the same grade`}
                                                className="mt-1 h-7 rounded-md border border-slate-200 bg-slate-50 px-1.5 text-[11px] font-normal text-slate-600 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-400 cursor-pointer"
                                                value=""
                                                onChange={(e) => e.target.value && fillColumn(a.id, e.target.value)}
                                            >
                                                <option value="">Fill the rest with…</option>
                                                {GRADES.map((g) => (
                                                    <option key={g} value={g}>
                                                        {g}: {GRADE_MEANING[g]}
                                                    </option>
                                                ))}
                                            </select>
                                        )}
                                    </th>
                                ))}
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                            {shown.length === 0 && (
                                <tr>
                                    <td colSpan={active.length + 1} className="px-4 py-8 text-center text-slate-500">
                                        No student matches “{search}”.
                                    </td>
                                </tr>
                            )}
                            {shown.map((student) => (
                                <tr key={student.student} className="hover:bg-slate-50/60 dark:hover:bg-slate-800/30">
                                    <td className="sticky left-0 z-10 bg-white px-4 py-2.5 dark:bg-slate-900">
                                        <p className="font-semibold text-slate-900 dark:text-white">{student.full_name}</p>
                                        <p className="text-xs text-slate-500">{student.enrollment_id}</p>
                                    </td>
                                    {active.map((a) => {
                                        const key = `${student.student}|${a.id}`;
                                        const current = grades[key] ?? "";
                                        const changed = key in edits;
                                        return (
                                            <td key={a.id} className="px-3 py-2.5">
                                                <div
                                                    className={`mx-auto flex w-fit gap-1 rounded-lg p-0.5 ${changed ? "ring-2 ring-sky-300 dark:ring-sky-800" : ""}`}
                                                    role="radiogroup"
                                                    aria-label={`${a.name} for ${student.full_name}`}
                                                >
                                                    {GRADES.map((g) => (
                                                        <button
                                                            key={g}
                                                            type="button"
                                                            role="radio"
                                                            aria-checked={current === g}
                                                            disabled={!canEnter}
                                                            title={GRADE_MEANING[g]}
                                                            onClick={() => setGrade(student.student, a.id, g)}
                                                            className={`h-7 w-7 rounded-md border text-xs font-bold transition ${
                                                                current === g
                                                                    ? GRADE_ON[g]
                                                                    : "border-slate-200 bg-white text-slate-500 hover:border-slate-400 dark:border-slate-700 dark:bg-slate-950"
                                                            } ${canEnter ? "cursor-pointer" : "cursor-default"}`}
                                                        >
                                                            {g}
                                                        </button>
                                                    ))}
                                                </div>
                                            </td>
                                        );
                                    })}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}

            {/* Save bar */}
            {canEnter && roster && roster.length > 0 && (
                <div className="sticky bottom-0 z-20 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white/95 px-4 py-3 shadow-lg backdrop-blur dark:border-slate-800 dark:bg-slate-950/95">
                    <span className="text-sm text-slate-600 dark:text-slate-400">
                        {unsavedCount > 0 ? `${unsavedCount} unsaved ${unsavedCount === 1 ? "change" : "changes"}` : "All changes saved"}
                    </span>
                    <div className="flex gap-2">
                        {unsavedCount > 0 && (
                            <Button variant="ghost" className="gap-1.5" disabled={submit.isPending} onClick={() => setEdits({})}>
                                <Undo2 className="h-4 w-4" /> Undo
                            </Button>
                        )}
                        <Button
                            disabled={submit.isPending || records.length === 0 || unsavedCount === 0}
                            onClick={() => submit.mutate({ examination: examinationId, records }, { onSuccess: () => setEdits({}) })}
                            className="min-w-32 gap-2 cursor-pointer"
                        >
                            {submit.isPending ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
                            Save grades
                        </Button>
                    </div>
                </div>
            )}
        </section>
    );
}
