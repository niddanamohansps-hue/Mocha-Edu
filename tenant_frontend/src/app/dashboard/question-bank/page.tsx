"use client";

import Link from "next/link";
import { FileSpreadsheet, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/feedback/ErrorState";
import { QuestionList } from "@/components/dashboard/question-bank/QuestionList";
import { useCanUseBank } from "@/components/dashboard/question-bank/shared";
import { useMyScope } from "@/hooks/useQuestionBank";

export default function QuestionBankPage() {
    const canUse = useCanUseBank();
    const scope = useMyScope();
    const canWrite = (scope.data?.can_write ?? []).length > 0;

    if (!canUse) return <ErrorState message="You do not have permission to use the question bank." />;

    const newButton = (label: string) => (
        <Button asChild className="h-10 shrink-0 gap-2">
            <Link href="/dashboard/question-bank/new">
                <Plus className="h-4 w-4" /> {label}
            </Link>
        </Button>
    );

    return (
        <div className="space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
                <div>
                    <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-2xl">Question Bank</h1>
                    <p className="mt-0.5 max-w-2xl text-sm text-slate-500 dark:text-slate-400">
                        Write a question and submit it. Once a reviewer approves it, it can go into an examination paper.
                    </p>
                </div>
                {canWrite && (
                    <div className="flex flex-wrap gap-2">
                        <Button asChild variant="outline" className="h-10 gap-2">
                            <Link href="/dashboard/question-bank/import">
                                <FileSpreadsheet className="h-4 w-4" /> Import from Excel
                            </Link>
                        </Button>
                        {newButton("New question")}
                    </div>
                )}
            </div>

            <QuestionList
                emptyTitle="No questions yet"
                emptyHint={canWrite ? "Write the first question for a subject you teach." : "Approved questions of your subjects will appear here."}
                action={canWrite ? newButton("Write the first question") : undefined}
            />
        </div>
    );
}
