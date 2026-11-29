"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { ErrorState } from "@/components/feedback/ErrorState";
import { QuestionEditorPage } from "@/components/dashboard/question-bank/QuestionEditor";
import { useCanUseBank } from "@/components/dashboard/question-bank/shared";

export default function NewQuestionPage() {
    const router = useRouter();
    const canUse = useCanUseBank();
    if (!canUse) return <ErrorState message="You do not have permission to use the question bank." />;
    return (
        <div className="space-y-3">
            <Link href="/dashboard/question-bank" className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-sky-700">
                <ArrowLeft className="h-4 w-4" /> Question bank
            </Link>
            <QuestionEditorPage question={null} onDone={(saved) => router.push(`/dashboard/question-bank/${saved.id}`)} />
        </div>
    );
}
