"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { ErrorState } from "@/components/feedback/ErrorState";
import { LoadingState } from "@/components/feedback/LoadingState";
import { QuestionEditorPage } from "@/components/dashboard/question-bank/QuestionEditor";
import { useQuestion } from "@/hooks/useQuestionBank";

export default function EditQuestionPage() {
    const { id } = useParams<{ id: string }>();
    const router = useRouter();
    const { data: question, isLoading, isError } = useQuestion(id);

    if (isLoading) return <LoadingState className="py-20" />;
    if (isError || !question) return <ErrorState message="This question was not found, or you cannot see it." />;
    if (question.status !== "draft" && question.status !== "changes_requested") {
        return <ErrorState message="Only a draft, or a question sent back for changes, can be edited." />;
    }
    return (
        <div className="space-y-3">
            <Link href={`/dashboard/question-bank/${id}`} className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-sky-700">
                <ArrowLeft className="h-4 w-4" /> Back to the question
            </Link>
            <QuestionEditorPage question={question} onDone={(saved) => router.push(`/dashboard/question-bank/${saved.id}`)} />
        </div>
    );
}
