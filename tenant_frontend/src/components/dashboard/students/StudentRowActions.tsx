"use client";

import React from "react";
import { useRouter } from "next/navigation";
import {
    MoreHorizontal,
    Eye,
    CreditCard,
    Printer,
    Pencil,
    Users,
    Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuItem,
    DropdownMenuSeparator,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { Student } from "@/hooks/useStudents";

export interface StudentRowActionsProps {
    student: Student;
    canEdit?: boolean;
    canDelete?: boolean;
    canCollectFees?: boolean;
    canViewFamily?: boolean;
    onPrintIDCard: (student: Student) => void;
    onDelete: (studentId: string) => void;
}

export function StudentRowActions({
    student,
    canEdit = false,
    canDelete = false,
    canCollectFees = false,
    canViewFamily = false,
    onPrintIDCard,
    onDelete,
}: StudentRowActionsProps) {
    const router = useRouter();

    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Actions for ${student.full_name}`}
                    className="h-9 w-9 sm:h-8 sm:w-8 min-h-[44px] min-w-[44px] sm:min-h-0 sm:min-w-0 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
                >
                    <MoreHorizontal className="h-4 w-4" />
                </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-52 p-1.5 rounded-xl shadow-lg border-slate-200/80 dark:border-slate-800">
                {/* 1. View 360 Profile */}
                <DropdownMenuItem
                    onClick={() => router.push(`/dashboard/students/${student.id}`)}
                    className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs focus:bg-sky-50 focus:text-sky-700 dark:focus:bg-sky-950/40 dark:focus:text-sky-300 font-medium"
                >
                    <Eye className="h-3.5 w-3.5 text-sky-600 dark:text-sky-400 shrink-0" />
                    <span>View 360 Profile</span>
                </DropdownMenuItem>

                {/* 2. Collect Fees (Permission-checked) */}
                {canCollectFees && (
                    <DropdownMenuItem
                        onClick={() => router.push(`/dashboard/fees/collect?search=${student.enrollment_id}`)}
                        className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs focus:bg-emerald-50 focus:text-emerald-700 dark:focus:bg-emerald-950/40 dark:focus:text-emerald-300 font-medium"
                    >
                        <CreditCard className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
                        <span>Collect Fees</span>
                    </DropdownMenuItem>
                )}

                {/* 3. Print ID Card */}
                <DropdownMenuItem
                    onClick={() => onPrintIDCard(student)}
                    className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs focus:bg-indigo-50 focus:text-indigo-700 dark:focus:bg-indigo-950/40 dark:focus:text-indigo-300 font-medium"
                >
                    <Printer className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400 shrink-0" />
                    <span>Print Student ID Card</span>
                </DropdownMenuItem>

                {/* 4. Manage Parents / Guardian (Permission-checked) */}
                {canViewFamily && (
                    <DropdownMenuItem
                        onClick={() => router.push(`/dashboard/students/parents?search=${student.enrollment_id}`)}
                        className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs focus:bg-slate-100 dark:focus:bg-slate-800 text-slate-700 dark:text-slate-300 font-medium"
                    >
                        <Users className="h-3.5 w-3.5 text-slate-500 shrink-0" />
                        <span>Parents & Guardians</span>
                    </DropdownMenuItem>
                )}

                {/* 5. Edit Profile (Permission-checked) */}
                {canEdit && (
                    <DropdownMenuItem
                        onClick={() => router.push(`/dashboard/students/edit/${student.id}`)}
                        className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs focus:bg-amber-50 focus:text-amber-700 dark:focus:bg-amber-950/40 dark:focus:text-amber-300 font-medium"
                    >
                        <Pencil className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400 shrink-0" />
                        <span>Edit Student Profile</span>
                    </DropdownMenuItem>
                )}

                {/* 6. Delete Student (Permission-checked) */}
                {canDelete && (
                    <>
                        <DropdownMenuSeparator className="my-1 border-slate-100 dark:border-slate-800" />
                        <DropdownMenuItem
                            onClick={() => onDelete(student.id)}
                            className="flex items-center gap-2.5 p-2 rounded-lg cursor-pointer text-xs text-rose-600 focus:bg-rose-50 dark:focus:bg-rose-950/40 dark:text-rose-400 font-medium"
                        >
                            <Trash2 className="h-3.5 w-3.5 shrink-0" />
                            <span>Delete Student</span>
                        </DropdownMenuItem>
                    </>
                )}
            </DropdownMenuContent>
        </DropdownMenu>
    );
}
