"use client";

import { useState } from "react";
import { GraduationCap } from "lucide-react";
import Unauthorized from "@/components/Unauthorized";
import { ExamAdmitPanel } from "@/components/dashboard/examinations/ExamAdmitPanel";
import { useMyAdmitCard, useMyExams } from "@/hooks/useExamAllocation";
import { usePermissions } from "@/providers/PermissionProvider";
import { PageHeader } from "@/components/common/PageLayout";

export default function MyExamsPage() {
    const { activeRole, isOwner } = usePermissions();
    if (activeRole !== "student" && !isOwner) return <Unauthorized />;
    return <MyExamsContent />;
}

function MyExamsContent() {
    const { data: exams = [], isLoading } = useMyExams();
    const [chosen, setChosen] = useState("");
    const active = chosen || (exams.length === 1 ? exams[0].id : "");
    const { data: card, isLoading: loadingCard } = useMyAdmitCard(active || undefined);

    return (
        <div className="max-w-4xl mx-auto space-y-6">
            <div className="no-print">
                <PageHeader
                    title="My Exams"
                    description="Your admit card and date sheet, once the school has announced them. Print the admit card and bring it to every paper."
                    icon={<GraduationCap className="w-5 h-5 text-sky-600 dark:text-sky-400" />}
                />
            </div>
            <ExamAdmitPanel exams={exams} loadingExams={isLoading} active={active} card={card} loadingCard={loadingCard} onChoose={setChosen} />
        </div>
    );
}
