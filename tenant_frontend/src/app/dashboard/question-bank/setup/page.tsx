"use client";

import { useState } from "react";
import {
    FolderTree,
    BookOpen,
    Users,
    Plus,
    Trash2,
    X,
    UserCheck,
    Search,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmationDialog } from "@/components/feedback/ConfirmationDialog";
import { Input } from "@/components/ui/input";
import { ErrorState } from "@/components/feedback/ErrorState";
import { LoadingState } from "@/components/feedback/LoadingState";
import { SELECT_CLASS, useCanUseBank } from "@/components/dashboard/question-bank/shared";
import { useStaffMembers } from "@/hooks/useStaff";
import {
    useAddReviewer,
    useChapters,
    useDeleteChapter,
    useDeleteTopic,
    useMyScope,
    useRemoveReviewer,
    useReviewers,
    useSaveChapter,
    useSaveTopic,
} from "@/hooks/useQuestionBank";
import { usePermissions } from "@/providers/PermissionProvider";
import { Chapter } from "@/types/QuestionBank";

function ChapterRow({ chapter, canEdit }: { chapter: Chapter; canEdit: boolean }) {
    const addTopic = useSaveTopic();
    const removeTopic = useDeleteTopic();
    const removeChapter = useDeleteChapter();
    const [topic, setTopic] = useState("");
    const [confirmDelete, setConfirmDelete] = useState(false);

    return (
        <li className="py-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                    <span className="flex items-center justify-center w-6 h-6 rounded-full bg-slate-100 dark:bg-slate-800 text-xs font-bold text-slate-500">
                        {chapter.order}
                    </span>
                    <span className="font-semibold text-slate-900 dark:text-slate-100 text-sm">
                        {chapter.name}
                    </span>
                    <span className="text-xs text-slate-400">
                        ({chapter.topics.length} topic{chapter.topics.length === 1 ? "" : "s"})
                    </span>
                </div>
                {canEdit && (
                    <Button
                        size="sm"
                        variant="ghost"
                        className="text-rose-600 hover:text-rose-700 hover:bg-rose-50 dark:hover:bg-rose-950/40 text-xs h-7 px-2 cursor-pointer gap-1"
                        disabled={removeChapter.isPending}
                        onClick={() => setConfirmDelete(true)}
                    >
                        <Trash2 className="h-3 w-3" />
                        <span>Delete chapter</span>
                    </Button>
                )}
            </div>

            {/* Topics Pills */}
            <div className="pl-8 flex flex-wrap gap-1.5 items-center">
                {chapter.topics.map((t) => (
                    <span
                        key={t.id}
                        className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 px-2.5 py-0.5 text-xs text-slate-700 dark:text-slate-300 font-medium"
                    >
                        <span>{t.name}</span>
                        {canEdit && (
                            <button
                                type="button"
                                aria-label={`Delete topic ${t.name}`}
                                className="text-slate-400 hover:text-rose-600 transition cursor-pointer"
                                onClick={() => removeTopic.mutate(t.id)}
                            >
                                <X className="h-3 w-3" />
                            </button>
                        )}
                    </span>
                ))}
                {chapter.topics.length === 0 && (
                    <span className="text-xs text-slate-400 italic">No topics yet.</span>
                )}
            </div>

            {canEdit && (
                <form
                    className="pl-8 flex gap-2 max-w-md pt-1"
                    onSubmit={(e) => {
                        e.preventDefault();
                        if (!topic.trim()) return;
                        addTopic.mutate(
                            { chapter: chapter.id, name: topic.trim(), order: chapter.topics.length + 1 },
                            { onSuccess: () => setTopic("") }
                        );
                    }}
                >
                    <Input
                        aria-label={`New topic in ${chapter.name}`}
                        placeholder="New topic, e.g. Newton's second law"
                        className="h-8 text-xs bg-slate-50 dark:bg-slate-800/50"
                        value={topic}
                        maxLength={150}
                        onChange={(e) => setTopic(e.target.value)}
                    />
                    <Button type="submit" size="sm" variant="outline" className="h-8 text-xs shrink-0 cursor-pointer" disabled={addTopic.isPending}>
                        <Plus className="h-3 w-3 mr-1" /> Add topic
                    </Button>
                </form>
            )}
            <ConfirmationDialog
                open={confirmDelete}
                onOpenChange={setConfirmDelete}
                variant="destructive"
                title={`Delete the chapter "${chapter.name}"?`}
                description={`Its ${chapter.topics.length} topics are deleted too. This is refused while questions or blueprint rules use the chapter.`}
                confirmLabel="Delete chapter"
                isLoading={removeChapter.isPending}
                onConfirm={() => removeChapter.mutate(chapter.id, { onSettled: () => setConfirmDelete(false) })}
            />
        </li>
    );
}

function Chapters({ canEdit }: { canEdit: boolean }) {
    const scope = useMyScope();
    const subjects = [...(scope.data?.can_write ?? []), ...(scope.data?.can_review ?? [])].filter(
        (s, i, all) => all.findIndex((x) => x.id === s.id) === i
    );
    const [subject, setSubject] = useState("");
    const chapters = useChapters(subject);
    const save = useSaveChapter();
    const [name, setName] = useState("");
    const list = chapters.data ?? [];

    return (
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-2xs space-y-4">
            <div className="flex items-center gap-2 text-slate-900 dark:text-white font-semibold">
                <BookOpen className="h-5 w-5 text-sky-600" />
                <h2>Chapters and topics</h2>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 -mt-2">
                The syllabus of each subject. Questions are tagged with a chapter, so a paper can draw evenly from the whole syllabus.
            </p>

            <div className="max-w-md">
                <select
                    aria-label="Select subject"
                    className={SELECT_CLASS}
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                >
                    <option value="">Choose a subject</option>
                    {subjects.map((s) => (
                        <option key={s.id} value={s.id}>
                            {s.name} ({s.level_name})
                        </option>
                    ))}
                </select>
            </div>

            {!subject ? (
                <div className="rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-6 text-center text-xs text-slate-500">
                    Choose a subject to see its chapters.
                </div>
            ) : chapters.isLoading ? (
                <LoadingState className="py-6" />
            ) : (
                <div className="space-y-4 pt-1">
                    {list.length === 0 ? (
                        <div className="rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-6 text-center text-xs text-slate-500">
                            No chapters yet. Add them in the order of the syllabus.
                        </div>
                    ) : (
                        <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                            {list.map((c) => (
                                <ChapterRow key={c.id} chapter={c} canEdit={canEdit} />
                            ))}
                        </ul>
                    )}

                    {canEdit && (
                        <form
                            className="flex gap-2 max-w-md pt-2 border-t border-slate-100 dark:border-slate-800"
                            onSubmit={(e) => {
                                e.preventDefault();
                                if (!name.trim()) return;
                                save.mutate(
                                    { input: { subject, name: name.trim(), order: list.length + 1 } },
                                    { onSuccess: () => setName("") }
                                );
                            }}
                        >
                            <Input
                                aria-label="New chapter"
                                placeholder="New chapter, e.g. Cell structure and function"
                                className="h-9 text-xs bg-slate-50 dark:bg-slate-800/50"
                                value={name}
                                maxLength={150}
                                onChange={(e) => setName(e.target.value)}
                            />
                            <Button type="submit" size="sm" className="h-9 shrink-0 gap-1.5 cursor-pointer" disabled={save.isPending}>
                                <Plus className="h-3.5 w-3.5" />
                                <span>Add chapter</span>
                            </Button>
                        </form>
                    )}
                </div>
            )}
        </section>
    );
}

function Reviewers({ canEdit }: { canEdit: boolean }) {
    const reviewers = useReviewers();
    const scope = useMyScope();
    const add = useAddReviewer();
    const remove = useRemoveReviewer();
    const [search, setSearch] = useState("");
    const staff = useStaffMembers({ pageSize: 50, search, isActive: true });
    const [subject, setSubject] = useState("");
    const [person, setPerson] = useState("");
    const rows = reviewers.data ?? [];
    const without = reviewers.isLoading ? [] : (scope.data?.can_write ?? []).filter((s) => !rows.some((r) => r.subject === s.id));

    return (
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-2xs space-y-4">
            <div className="flex items-center gap-2 text-slate-900 dark:text-white font-semibold">
                <Users className="h-5 w-5 text-sky-600" />
                <h2>Reviewers</h2>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 -mt-2">
                Who approves the questions of each subject. A reviewer needs the “Review questions” permission in their role, and never reviews their own questions.
            </p>

            {without.length > 0 && rows.length > 0 && (
                <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                    No reviewer yet for: {without.map((s) => `${s.name} (${s.level_name})`).join(", ")}. Questions in these subjects cannot be approved.
                </p>
            )}
            {reviewers.isLoading ? (
                <LoadingState className="py-6" />
            ) : rows.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-6 text-center text-xs text-slate-500">
                    No reviewers yet. Until a subject has one, its questions cannot be approved.
                </div>
            ) : (
                <ul className="divide-y divide-slate-100 dark:divide-slate-800 text-sm">
                    {rows.map((r) => (
                        <li key={r.id} className="py-3 flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-3">
                                <div className="w-8 h-8 rounded-full bg-sky-50 dark:bg-sky-950/70 border border-sky-200 dark:border-sky-800 flex items-center justify-center text-xs font-bold text-sky-700 dark:text-sky-300">
                                    {r.staff_name ? r.staff_name.slice(0, 2).toUpperCase() : "??"}
                                </div>
                                <div>
                                    <span className="font-semibold text-slate-900 dark:text-white text-sm">
                                        {r.staff_name}
                                    </span>
                                    <div className="text-xs text-slate-500 dark:text-slate-400">
                                        Reviews <span className="font-medium text-slate-700 dark:text-slate-300">{r.subject_name}</span> ({r.level_name})
                                    </div>
                                </div>
                            </div>
                            {canEdit && (
                                <Button
                                    size="sm"
                                    variant="ghost"
                                    className="text-rose-600 hover:text-rose-700 hover:bg-rose-50 dark:hover:bg-rose-950/40 text-xs h-7 px-2 cursor-pointer gap-1"
                                    disabled={remove.isPending}
                                    onClick={() => remove.mutate(r.id)}
                                >
                                    <Trash2 className="h-3 w-3" />
                                    <span>Remove</span>
                                </Button>
                            )}
                        </li>
                    ))}
                </ul>
            )}

            {canEdit && (
                <form
                    className="grid sm:grid-cols-3 gap-3 items-end pt-3 border-t border-slate-100 dark:border-slate-800"
                    onSubmit={(e) => {
                        e.preventDefault();
                        if (!subject || !person) return;
                        add.mutate({ subject, staff: person }, { onSuccess: () => setPerson("") });
                    }}
                >
                    <div>
                        <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Subject</label>
                        <select
                            aria-label="Subject to review"
                            className={SELECT_CLASS}
                            value={subject}
                            onChange={(e) => setSubject(e.target.value)}
                        >
                            <option value="">Choose a subject</option>
                            {(scope.data?.can_write ?? []).map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.name} ({s.level_name})
                                </option>
                            ))}
                        </select>
                    </div>

                    <div className="space-y-1.5">
                        <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">Reviewer</label>
                        <div className="relative">
                            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400 pointer-events-none" />
                            <Input
                                aria-label="Search staff"
                                placeholder="Find staff by name"
                                className="pl-8 h-8 text-xs bg-slate-50 dark:bg-slate-800/50 mb-1"
                                value={search}
                                onChange={(e) => setSearch(e.target.value)}
                            />
                        </div>
                        <select
                            aria-label="Reviewer"
                            className={SELECT_CLASS}
                            value={person}
                            onChange={(e) => setPerson(e.target.value)}
                        >
                            <option value="">Choose a staff member</option>
                            {(staff.data?.results ?? []).map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.profile_details.first_name} {s.profile_details.last_name} ({s.employee_id})
                                </option>
                            ))}
                        </select>
                    </div>

                    <div>
                        <Button
                            type="submit"
                            className="w-full h-9 gap-1.5 cursor-pointer"
                            disabled={add.isPending || !subject || !person}
                        >
                            <UserCheck className="h-4 w-4" />
                            <span>Add reviewer</span>
                        </Button>
                    </div>
                </form>
            )}
        </section>
    );
}

export default function QuestionBankSetupPage() {
    const canUse = useCanUseBank();
    const { can } = usePermissions();
    const canEdit = can("manage_question_bank");
    if (!canUse) return <ErrorState message="You do not have permission to use the question bank." />;

    return (
        <div className="space-y-6">
            {/* Header */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <div>
                    <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2.5">
                        <div className="p-2 rounded-xl bg-sky-100 dark:bg-sky-950/70 text-sky-700 dark:text-sky-300">
                            <FolderTree className="h-5 w-5" />
                        </div>
                        Question Bank Setup
                    </h1>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
                        Set up each subject&apos;s chapters and topics, and choose who approves its questions.
                    </p>
                </div>
            </div>

            <Chapters canEdit={canEdit} />
            <Reviewers canEdit={canEdit} />
        </div>
    );
}
