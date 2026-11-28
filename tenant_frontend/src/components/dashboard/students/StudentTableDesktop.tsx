"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from "@/components/ui/table";
import { Avatar } from "@/components/ui/avatar";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { CheckCircle2, GraduationCap, Users, Eye, EyeOff } from "lucide-react";
import { StudentRowActions } from "./StudentRowActions";
import { EmptyState } from "@/components/feedback/EmptyState";
import { Button } from "@/components/ui/button";
import type { Student } from "@/hooks/useStudents";

export interface StudentTableDesktopProps {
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

const maskApaar = (apaar?: string) => {
    if (!apaar) return "";
    if (apaar.length <= 4) return apaar;
    return `•••• •••• ${apaar.slice(-4)}`;
};

const maskPen = (pen?: string) => {
    if (!pen) return "";
    if (pen.length <= 4) return pen;
    return `•••••••${pen.slice(-4)}`;
};

export function StudentTableDesktop({
    students,
    isLoading = false,
    canEdit = false,
    canDelete = false,
    canCollectFees = false,
    canViewFamily = false,
    onPrintIDCard,
    onDelete,
    onResetFilters,
}: StudentTableDesktopProps) {
    const router = useRouter();
    const [revealedIds, setRevealedIds] = useState<Record<string, boolean>>({});

    const toggleReveal = (studentId: string) => {
        if (!canEdit) return;
        setRevealedIds((prev) => ({ ...prev, [studentId]: !prev[studentId] }));
    };

    if (isLoading) {
        return (
            <Table>
                <TableHeader>
                    <TableRow className="hover:bg-transparent">
                        <TableHead className="pl-5">Student</TableHead>
                        <TableHead>Enrollment / PEN</TableHead>
                        <TableHead>Class & Section</TableHead>
                        <TableHead>Parent / Guardian</TableHead>
                        <TableHead>Status</TableHead>
                        <TableHead>Portal Access</TableHead>
                        <TableHead className="text-right pr-5">Actions</TableHead>
                    </TableRow>
                </TableHeader>
                <TableBody>
                    {Array.from({ length: 6 }).map((_, idx) => (
                        <TableRow key={idx} className="border-b border-slate-100 dark:border-slate-800/70">
                            <TableCell className="py-3.5 pl-5">
                                <div className="flex items-center gap-3">
                                    <div className="h-9 w-9 rounded-full bg-slate-100 dark:bg-slate-800 animate-pulse shrink-0" />
                                    <div className="space-y-1.5 flex-1">
                                        <div className="h-3.5 w-32 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                                        <div className="h-2.5 w-20 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                                    </div>
                                </div>
                            </TableCell>
                            <TableCell>
                                <div className="h-5 w-24 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                            </TableCell>
                            <TableCell>
                                <div className="h-5 w-20 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                            </TableCell>
                            <TableCell>
                                <div className="h-4 w-28 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                            </TableCell>
                            <TableCell>
                                <div className="h-5 w-16 bg-slate-100 dark:bg-slate-800 animate-pulse rounded-full" />
                            </TableCell>
                            <TableCell>
                                <div className="h-5 w-16 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                            </TableCell>
                            <TableCell className="text-right pr-5">
                                <div className="h-8 w-8 bg-slate-100 dark:bg-slate-800 animate-pulse rounded-lg ml-auto" />
                            </TableCell>
                        </TableRow>
                    ))}
                </TableBody>
            </Table>
        );
    }

    if (!students || students.length === 0) {
        return (
            <div className="py-16 px-4 text-center">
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
                                className="mt-4 text-xs h-8"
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
        <Table>
            <TableHeader>
                <TableRow className="hover:bg-transparent border-b border-slate-200/80 dark:border-slate-800">
                    <TableHead className="pl-5 text-xs font-semibold text-slate-600 dark:text-slate-300">
                        Student
                    </TableHead>
                    <TableHead className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                        Enrollment / PEN
                    </TableHead>
                    <TableHead className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                        Class & Section
                    </TableHead>
                    <TableHead className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                        Parent / Guardian
                    </TableHead>
                    <TableHead className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                        Status
                    </TableHead>
                    <TableHead className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                        Portal Access
                    </TableHead>
                    <TableHead className="text-right pr-5 text-xs font-semibold text-slate-600 dark:text-slate-300">
                        Actions
                    </TableHead>
                </TableRow>
            </TableHeader>
            <TableBody>
                {students.map((student) => {
                    const parentName =
                        student.father_name ||
                        student.mother_name ||
                        student.guardian_name;
                    const isRevealed = Boolean(revealedIds[student.id]);

                    return (
                        <TableRow
                            key={student.id}
                            className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors border-b border-slate-100 dark:border-slate-800/60 group"
                        >
                            {/* 1. Student Identity Column */}
                            <TableCell className="py-3 pl-5">
                                <div className="flex items-center gap-3">
                                    <Avatar
                                        name={student.full_name}
                                        src={student.photo || student.profile_image}
                                        size="md"
                                        className="shrink-0"
                                    />
                                    <div className="min-w-0">
                                        <div className="flex items-center gap-1.5 flex-wrap">
                                            <button
                                                type="button"
                                                onClick={() => router.push(`/dashboard/students/${student.id}`)}
                                                className="font-semibold text-xs text-slate-900 dark:text-slate-100 hover:text-sky-600 dark:hover:text-sky-400 cursor-pointer transition text-left truncate"
                                            >
                                                {student.full_name}
                                            </button>
                                        </div>

                                        {/* APAAR Identifier (Masked by default with authorized reveal) */}
                                        {student.apaar_id && (
                                            <div className="flex items-center gap-1.5 mt-0.5">
                                                <p className="text-[10px] text-slate-400 font-mono">
                                                    APAAR: {isRevealed ? student.apaar_id : maskApaar(student.apaar_id)}
                                                </p>
                                                {canEdit && (
                                                    <button
                                                        type="button"
                                                        onClick={() => toggleReveal(student.id)}
                                                        className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-0.5 rounded cursor-pointer"
                                                        aria-label={isRevealed ? "Hide identifiers" : "Reveal full identifiers"}
                                                        title={isRevealed ? "Hide identifiers" : "Reveal full identifiers"}
                                                    >
                                                        {isRevealed ? (
                                                            <EyeOff className="h-3 w-3" />
                                                        ) : (
                                                            <Eye className="h-3 w-3" />
                                                        )}
                                                    </button>
                                                )}
                                            </div>
                                        )}
                                    </div>
                                </div>
                            </TableCell>

                            {/* 2. Enrollment ID & PEN */}
                            <TableCell>
                                <code className="text-xs font-semibold font-mono text-slate-800 dark:text-slate-200 bg-slate-100/80 dark:bg-slate-800/80 px-1.5 py-0.5 rounded border border-slate-200/60 dark:border-slate-700">
                                    {student.enrollment_id}
                                </code>
                                {student.pen && (
                                    <p className="text-[10px] text-slate-400 font-mono mt-0.5">
                                        PEN: {isRevealed ? student.pen : maskPen(student.pen)}
                                    </p>
                                )}
                            </TableCell>

                            {/* 3. Class & Section */}
                            <TableCell>
                                <div className="inline-flex items-center gap-1.5">
                                    <span className="font-medium text-xs text-slate-800 dark:text-slate-200">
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
                            </TableCell>

                            {/* 4. Parent / Guardian (Guarded with view_family permission) */}
                            <TableCell>
                                {parentName ? (
                                    canViewFamily ? (
                                        <button
                                            type="button"
                                            onClick={() => router.push(`/dashboard/students/parents?search=${student.enrollment_id}`)}
                                            className="text-xs text-slate-700 dark:text-slate-300 hover:text-sky-600 dark:hover:text-sky-400 transition flex items-center gap-1 cursor-pointer truncate max-w-[140px]"
                                        >
                                            <Users className="h-3 w-3 text-slate-400 shrink-0" />
                                            <span className="truncate">{parentName}</span>
                                        </button>
                                    ) : (
                                        <span className="text-xs text-slate-700 dark:text-slate-300 flex items-center gap-1 truncate max-w-[140px]">
                                            <Users className="h-3 w-3 text-slate-400 shrink-0" />
                                            <span className="truncate">{parentName}</span>
                                        </span>
                                    )
                                ) : (
                                    <span className="text-xs text-slate-400 italic">—</span>
                                )}
                            </TableCell>

                            {/* 5. Status Badge */}
                            <TableCell>
                                <StatusBadge status={student.status || "active"} />
                            </TableCell>

                            {/* 6. Portal Access */}
                            <TableCell>
                                {student.has_account ? (
                                    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-700 dark:text-emerald-300">
                                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                                        <span>Activated</span>
                                    </span>
                                ) : (
                                    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400">
                                        <span className="h-1.5 w-1.5 rounded-full bg-slate-300 dark:bg-slate-600" />
                                        <span>Offline</span>
                                    </span>
                                )}
                            </TableCell>

                            {/* 7. Action Menu */}
                            <TableCell className="text-right pr-5">
                                <StudentRowActions
                                    student={student}
                                    canEdit={canEdit}
                                    canDelete={canDelete}
                                    canCollectFees={canCollectFees}
                                    canViewFamily={canViewFamily}
                                    onPrintIDCard={onPrintIDCard}
                                    onDelete={onDelete}
                                />
                            </TableCell>
                        </TableRow>
                    );
                })}
            </TableBody>
        </Table>
    );
}
