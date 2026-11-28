"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Avatar } from "@/components/ui/avatar";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { CheckCircle2, ChevronRight, GraduationCap, Eye, EyeOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import { StudentRowActions } from "./StudentRowActions";
import { EmptyState } from "@/components/feedback/EmptyState";
import type { Student } from "@/hooks/useStudents";

export interface StudentCardsMobileProps {
    students: Student[];
    isLoading?: boolean;
    canEdit?: boolean;
    canDelete?: boolean;
    canCollectFees?: boolean;
    canViewFamily?: boolean;
    onPrintIDCard: (student: Student) => void;
    onDelete: (studentId: string) => void;
    onResetFilters?: () => void;
}

const maskPen = (pen?: string) => {
    if (!pen) return "";
    if (pen.length <= 4) return pen;
    return `•••••••${pen.slice(-4)}`;
};

export function StudentCardsMobile({
    students,
    isLoading = false,
    canEdit = false,
    canDelete = false,
    canCollectFees = false,
    canViewFamily = false,
    onPrintIDCard,
    onDelete,
    onResetFilters,
}: StudentCardsMobileProps) {
    const router = useRouter();
    const [revealedIds, setRevealedIds] = useState<Record<string, boolean>>({});

    const toggleReveal = (studentId: string) => {
        if (!canEdit) return;
        setRevealedIds((prev) => ({ ...prev, [studentId]: !prev[studentId] }));
    };

    if (isLoading) {
        return (
            <div className="space-y-2.5">
                {Array.from({ length: 4 }).map((_, idx) => (
                    <div
                        key={idx}
                        className="p-3.5 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xs space-y-3"
                    >
                        <div className="flex items-center gap-3">
                            <div className="h-10 w-10 rounded-full bg-slate-100 dark:bg-slate-800 animate-pulse shrink-0" />
                            <div className="space-y-1.5 flex-1 min-w-0">
                                <div className="h-4 w-32 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                                <div className="h-3 w-20 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                            </div>
                            <div className="h-6 w-16 bg-slate-100 dark:bg-slate-800 animate-pulse rounded-full" />
                        </div>
                        <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex justify-between">
                            <div className="h-4 w-24 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                            <div className="h-4 w-16 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                        </div>
                    </div>
                ))}
            </div>
        );
    }

    if (!students || students.length === 0) {
        return (
            <div className="py-12 px-4 text-center bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 rounded-xl">
                <EmptyState
                    icon={<GraduationCap className="h-10 w-10 mb-2 opacity-25 mx-auto text-slate-500" />}
                    title="No matching students found"
                    description="No student records matched your search query or filter selection."
                    action={
                        onResetFilters ? (
                            <Button
                                variant="outline"
                                size="sm"
                                onClick={onResetFilters}
                                className="mt-3 text-xs h-8"
                            >
                                Reset All Filters
                            </Button>
                        ) : undefined
                    }
                />
            </div>
        );
    }

    return (
        <div className="space-y-2.5">
            {students.map((student) => {
                const parentName =
                    student.father_name ||
                    student.mother_name ||
                    student.guardian_name;
                const isRevealed = Boolean(revealedIds[student.id]);

                return (
                    <div
                        key={student.id}
                        className="bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 rounded-xl p-3.5 shadow-2xs space-y-2.5 hover:border-slate-300 dark:hover:border-slate-700 transition"
                    >
                        {/* Top: Avatar, Student Name, Status, and Action Menu */}
                        <div className="flex items-start justify-between gap-2.5">
                            <div className="flex items-center gap-3 min-w-0">
                                <Avatar
                                    name={student.full_name}
                                    src={student.photo || student.profile_image}
                                    size="md"
                                    className="shrink-0"
                                />
                                <div className="min-w-0">
                                    <button
                                        type="button"
                                        onClick={() => router.push(`/dashboard/students/${student.id}`)}
                                        className="font-semibold text-sm text-slate-900 dark:text-slate-100 hover:text-sky-600 dark:hover:text-sky-400 transition text-left truncate block"
                                    >
                                        {student.full_name}
                                    </button>
                                    <div className="flex items-center gap-1.5 mt-0.5 flex-wrap">
                                        <code className="text-[11px] font-semibold font-mono text-slate-700 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 px-1.5 py-0.2 rounded border border-slate-200/60 dark:border-slate-700">
                                            {student.enrollment_id}
                                        </code>
                                        {student.pen && (
                                            <span className="text-[10px] text-slate-400 font-mono inline-flex items-center gap-1">
                                                <span>PEN: {isRevealed ? student.pen : maskPen(student.pen)}</span>
                                                {canEdit && (
                                                    <button
                                                        type="button"
                                                        onClick={() => toggleReveal(student.id)}
                                                        className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-0.5 rounded cursor-pointer"
                                                        aria-label={isRevealed ? "Hide PEN" : "Reveal PEN"}
                                                    >
                                                        {isRevealed ? (
                                                            <EyeOff className="h-3 w-3" />
                                                        ) : (
                                                            <Eye className="h-3 w-3" />
                                                        )}
                                                    </button>
                                                )}
                                            </span>
                                        )}
                                    </div>
                                </div>
                            </div>

                            {/* Status Badge + Actions */}
                            <div className="flex items-center gap-1 shrink-0">
                                <StatusBadge status={student.status || "active"} />
                                <StudentRowActions
                                    student={student}
                                    canEdit={canEdit}
                                    canDelete={canDelete}
                                    canCollectFees={canCollectFees}
                                    canViewFamily={canViewFamily}
                                    onPrintIDCard={onPrintIDCard}
                                    onDelete={onDelete}
                                />
                            </div>
                        </div>

                        {/* Middle Metadata Strip */}
                        <div className="pt-2 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-xs text-slate-600 dark:text-slate-300">
                            {/* Class and Section */}
                            <div className="flex items-center gap-1.5">
                                <span className="font-semibold text-slate-800 dark:text-slate-200">
                                    {student.level || "Unassigned"}
                                </span>
                                {student.section && student.section !== "Unassigned" ? (
                                    <span className="px-1.5 py-0.2 rounded text-[10px] font-bold bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300 border border-sky-200 dark:border-sky-800">
                                        Sec {student.section}
                                    </span>
                                ) : (
                                    <span className="text-[10px] text-slate-400 italic">No Sec</span>
                                )}
                            </div>

                            {/* Portal Access */}
                            <div>
                                {student.has_account ? (
                                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                                        <CheckCircle2 className="h-3 w-3 text-emerald-500" />
                                        <span>Portal Active</span>
                                    </span>
                                ) : (
                                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400">
                                        <span className="h-1.5 w-1.5 rounded-full bg-slate-300 dark:bg-slate-600" />
                                        <span>Portal Offline</span>
                                    </span>
                                )}
                            </div>
                        </div>

                        {/* Bottom: Secondary info & Quick 360 link (min 44px touch target) */}
                        <div className="flex items-center justify-between pt-1 text-[11px] text-slate-400">
                            <span className="truncate">
                                {parentName ? `Parent: ${parentName}` : ""}
                            </span>
                            <button
                                type="button"
                                onClick={() => router.push(`/dashboard/students/${student.id}`)}
                                className="inline-flex items-center gap-0.5 text-sky-600 dark:text-sky-400 font-semibold hover:underline shrink-0 min-h-[44px] cursor-pointer"
                            >
                                <span>View 360 Profile</span>
                                <ChevronRight className="h-3.5 w-3.5" />
                            </button>
                        </div>
                    </div>
                );
            })}
        </div>
    );
}
