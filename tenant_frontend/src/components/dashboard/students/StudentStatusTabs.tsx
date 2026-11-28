"use client";

import React, { useRef } from "react";
import { cn } from "@/lib/utils";

export interface StudentStatusTabsProps {
    currentStatus: string;
    onStatusChange: (status: string) => void;
    totalCount: number;
    activeCount: number;
    inactiveCount: number;
    transferredCount: number;
}

export function StudentStatusTabs({
    currentStatus,
    onStatusChange,
    totalCount,
    activeCount,
    inactiveCount,
    transferredCount,
}: StudentStatusTabsProps) {
    const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

    const tabs = [
        {
            id: "all",
            label: "All Students",
            count: totalCount,
        },
        {
            id: "active",
            label: "Active",
            count: activeCount,
        },
        {
            id: "inactive",
            label: "Inactive",
            count: inactiveCount,
        },
        {
            id: "transferred,graduated,withdrawn",
            label: "Alumni & Transferred",
            count: transferredCount,
        },
    ];

    const isTabActive = (tabId: string) => {
        if (tabId === "all") {
            return currentStatus === "all" || !currentStatus;
        }
        if (tabId === "transferred,graduated,withdrawn") {
            return (
                currentStatus === "transferred,graduated,withdrawn" ||
                currentStatus === "transferred" ||
                currentStatus === "graduated" ||
                currentStatus === "withdrawn"
            );
        }
        return currentStatus === tabId;
    };

    const handleKeyDown = (e: React.KeyboardEvent, index: number) => {
        if (e.key === "ArrowRight") {
            e.preventDefault();
            const nextIndex = (index + 1) % tabs.length;
            onStatusChange(tabs[nextIndex].id);
            tabRefs.current[nextIndex]?.focus();
        } else if (e.key === "ArrowLeft") {
            e.preventDefault();
            const prevIndex = (index - 1 + tabs.length) % tabs.length;
            onStatusChange(tabs[prevIndex].id);
            tabRefs.current[prevIndex]?.focus();
        }
    };

    return (
        <nav
            role="tablist"
            aria-label="Filter students by status"
            className="flex items-center gap-1.5 overflow-x-auto pb-0.5 text-xs no-scrollbar"
        >
            {tabs.map((tab, idx) => {
                const isActive = isTabActive(tab.id);

                return (
                    <button
                        key={tab.id}
                        ref={(el) => {
                            tabRefs.current[idx] = el;
                        }}
                        role="tab"
                        type="button"
                        aria-selected={isActive}
                        tabIndex={isActive ? 0 : -1}
                        onKeyDown={(e) => handleKeyDown(e, idx)}
                        onClick={() => onStatusChange(tab.id)}
                        className={cn(
                            "px-3 py-1.5 rounded-lg font-medium transition-all duration-150 cursor-pointer flex items-center gap-1.5 shrink-0 select-none text-xs",
                            isActive
                                ? "bg-slate-900 text-white dark:bg-white dark:text-slate-900 shadow-2xs font-semibold"
                                : "bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-400 border border-slate-200/80 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/80 hover:text-slate-900 dark:hover:text-slate-200"
                        )}
                    >
                        <span>{tab.label}</span>
                        {tab.count !== undefined && (
                            <span
                                className={cn(
                                    "text-[10px] px-1.5 py-0.2 rounded-full font-bold tabular-nums",
                                    isActive
                                        ? "bg-white/20 text-white dark:bg-slate-900/20 dark:text-slate-900"
                                        : "bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400"
                                )}
                            >
                                {tab.count.toLocaleString()}
                            </span>
                        )}
                    </button>
                );
            })}
        </nav>
    );
}
