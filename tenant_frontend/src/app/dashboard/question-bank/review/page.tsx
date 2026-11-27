"use client";

import { CheckSquare } from "lucide-react";
import { ErrorState } from "@/components/feedback/ErrorState";
import { QuestionList } from "@/components/dashboard/question-bank/QuestionList";
import { usePermissions } from "@/providers/PermissionProvider";

export default function ReviewQueuePage() {
    const { can } = usePermissions();
    if (!can("review_questions")) return <ErrorState message="You do not have permission to review questions." />;

    return (
        <div className="space-y-6">
            {/* Header */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <div>
                    <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2.5">
                        <div className="p-2 rounded-xl bg-amber-100 dark:bg-amber-950/70 text-amber-700 dark:text-amber-300">
                            <CheckSquare className="h-5 w-5" />
                        </div>
                        Questions to Review
                    </h1>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
                        Questions colleagues submitted for the subjects you review. Approve them, or send them back with what to change. Your own questions go to another reviewer.
                    </p>
                </div>
            </div>

            <QuestionList
                reviewQueue
                emptyTitle="Nothing is waiting for your review"
                emptyHint="When colleagues submit questions for your assigned review subjects, they will appear in this queue."
            />
        </div>
    );
}
