"use client";

import { usePermissions } from "@/providers/PermissionProvider";
import { AnnouncementForm } from "@/components/dashboard/announcements/AnnouncementForm";
import { PageHeader } from "@/components/common/PageLayout";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Megaphone } from "lucide-react";

export default function NewAnnouncementPage() {
    const { can } = usePermissions();
    if (!can("manage_announcements")) {
        return <ErrorState message="You do not have permission to create announcements." />;
    }
    return (
        <div className="space-y-6">
            <PageHeader
                title="New Announcement"
                subtitle="Compose a notice to broadcast to staff, students, or parent communities"
                icon={<Megaphone className="h-6 w-6 text-sky-600" />}
            />
            <AnnouncementForm />
        </div>
    );
}
