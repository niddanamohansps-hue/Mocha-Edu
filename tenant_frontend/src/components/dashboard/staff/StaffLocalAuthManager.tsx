"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { usePermissions } from "@/providers/PermissionProvider";
import Unauthorized from "@/components/Unauthorized";
import { Briefcase } from "lucide-react";
import { PageHeader } from "@/components/common/PageLayout";
import { cn } from "@/lib/utils";

import StaffActivationTab from "./activation/StaffActivationTab";
import StaffDistributionTab from "./activation/StaffDistributionTab";

export default function StaffLocalAuthManager() {
    // "activate_staff_portal" is the permission we added
    const { can, isOwner } = usePermissions();
    const router = useRouter();

    const [activeTab, setActiveTab] = useState<"activation" | "distribution">("activation");

    const canManage = isOwner || can("activate_staff_portal");

    if (!canManage) {
        return <Unauthorized />;
    }

    return (
        <div className="max-w-7xl mx-auto space-y-8 animate-in fade-in slide-in-from-bottom-4 duration-700 pb-20">
            {/* Header */}
            <PageHeader
                title="Staff Portal Activation"
                description="Manage staff identities and portal entry credentials."
                icon={<Briefcase className="w-5 h-5 text-sky-600 dark:text-sky-400" />}
            />

            {/* Custom Tabs */}
            <div className="flex p-1 bg-slate-100 dark:bg-slate-800/50 rounded-2xl w-fit">
                <button
                    onClick={() => setActiveTab("activation")}
                    className={cn(
                        "px-6 py-2.5 rounded-xl font-bold transition-all flex items-center gap-2 text-sm cursor-pointer",
                        activeTab === "activation"
                            ? "bg-white dark:bg-slate-900 text-primary shadow-sm"
                            : "text-slate-500 hover:text-slate-700 dark:hover:text-slate-300"
                    )}
                >
                    Account Setup
                </button>
                <button
                    onClick={() => setActiveTab("distribution")}
                    className={cn(
                        "px-6 py-2.5 rounded-xl font-bold transition-all flex items-center gap-2 text-sm cursor-pointer",
                        activeTab === "distribution"
                            ? "bg-white dark:bg-slate-900 text-primary shadow-sm"
                            : "text-slate-500 hover:text-slate-700 dark:hover:text-slate-300"
                    )}
                >
                    Distribution List
                </button>
            </div>

            {activeTab === "activation" ? (
                <StaffActivationTab onSuccess={() => setActiveTab("distribution")} />
            ) : (
                <StaffDistributionTab />
            )}
        </div>
    );
}
