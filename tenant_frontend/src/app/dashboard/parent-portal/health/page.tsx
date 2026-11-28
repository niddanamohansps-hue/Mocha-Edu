"use client";

import { useState } from "react";
import { HeartPulse } from "lucide-react";
import { PageHeader } from "@/components/common/PageLayout";
import { useLinkedChildren } from "@/hooks/useParentPortal";
import { usePermissions } from "@/providers/PermissionProvider";
import Unauthorized from "@/components/Unauthorized";
import ChildSwitcher from "@/components/parent-portal/ChildSwitcher";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { StudentHealthPanel } from "@/components/dashboard/health/StudentHealthPanel";
import { StudentHostelCard } from "@/components/dashboard/hostel/StudentHostelCard";

export default function ParentHealthPage() {
    const { can } = usePermissions();
    const { data: children, isLoading } = useLinkedChildren();
    const [selectedChildId, setSelectedChildId] = useState<string | undefined>(undefined);
    if (!can("view_own_children")) return <Unauthorized />;
    const childId = selectedChildId || children?.[0]?.student_id;

    return (
        <div className="space-y-6">
            <PageHeader
                title="Child Health & Care Profile"
                description="What the school knows about your child's health and medical incidents at school."
                icon={<HeartPulse className="h-5 w-5 text-rose-500" />}
                actions={
                    children && children.length > 1 ? (
                        <ChildSwitcher childOptions={children} selectedId={childId} onChange={setSelectedChildId} />
                    ) : undefined
                }
            />
            {isLoading ? (
                <LoadingState />
            ) : childId ? (
                <div key={childId} className="space-y-6">
                    <StudentHostelCard studentId={childId} />
                    <StudentHealthPanel studentId={childId} />
                </div>
            ) : (
                <EmptyState title="No children linked" description="Ask the school to link your child to your account." />
            )}
        </div>
    );
}
