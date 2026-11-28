"use client";

import React from "react";
import { Users, UserCheck, UserX, ArrowRightLeft, AlertCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export interface StudentStatsCardsProps {
    total: number;
    active: number;
    inactive: number;
    transferred: number;
    currentStatus: string;
    onStatusSelect: (status: string) => void;
    isLoading?: boolean;
    isError?: boolean;
}

export function StudentStatsCards({
    total,
    active,
    inactive,
    transferred,
    currentStatus,
    onStatusSelect,
    isLoading = false,
    isError = false,
}: StudentStatsCardsProps) {
    const cards = [
        {
            id: "all",
            label: "Total Students",
            count: total,
            subtitle: "All records",
            icon: Users,
            iconColor: "text-slate-600 dark:text-slate-300",
            iconBg: "bg-slate-100 dark:bg-slate-800",
            dotColor: "bg-slate-500",
        },
        {
            id: "active",
            label: "Active Students",
            count: active,
            subtitle: "Enrolled & attending",
            icon: UserCheck,
            iconColor: "text-emerald-600 dark:text-emerald-400",
            iconBg: "bg-emerald-50 dark:bg-emerald-950/50",
            dotColor: "bg-emerald-500",
        },
        {
            id: "inactive",
            label: "Inactive",
            count: inactive,
            subtitle: "Suspended / dormant",
            icon: UserX,
            iconColor: "text-amber-600 dark:text-amber-400",
            iconBg: "bg-amber-50 dark:bg-amber-950/50",
            dotColor: "bg-amber-500",
        },
        {
            id: "transferred,graduated,withdrawn",
            label: "Alumni & Transferred",
            count: transferred,
            subtitle: "Transferred, graduated or withdrawn",
            icon: ArrowRightLeft,
            iconColor: "text-sky-600 dark:text-sky-400",
            iconBg: "bg-sky-50 dark:bg-sky-950/50",
            dotColor: "bg-sky-500",
        },
    ];

    const checkIsSelected = (cardId: string) => {
        if (cardId === "all") {
            return currentStatus === "all" || !currentStatus;
        }
        if (cardId === "transferred,graduated,withdrawn") {
            return (
                currentStatus === "transferred,graduated,withdrawn" ||
                currentStatus === "transferred" ||
                currentStatus === "graduated" ||
                currentStatus === "withdrawn"
            );
        }
        return currentStatus === cardId;
    };

    return (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 sm:gap-3">
            {cards.map((card) => {
                const Icon = card.icon;
                const isSelected = checkIsSelected(card.id);

                return (
                    <button
                        key={card.id}
                        type="button"
                        onClick={() => onStatusSelect(card.id)}
                        aria-pressed={isSelected}
                        className={cn(
                            "relative text-left p-3 sm:p-3.5 rounded-xl border transition-all duration-150 cursor-pointer select-none group",
                            "bg-white dark:bg-slate-900 shadow-2xs hover:shadow-xs",
                            isSelected
                                ? "border-slate-900 dark:border-white ring-2 ring-slate-900/10 dark:ring-white/20 bg-slate-50/60 dark:bg-slate-800/40"
                                : "border-slate-200/80 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700"
                        )}
                    >
                        <div className="flex items-center justify-between gap-2">
                            <span className="text-[11px] sm:text-xs font-semibold text-slate-500 dark:text-slate-400 tracking-tight line-clamp-1">
                                {card.label}
                            </span>
                            <div className={cn("p-1.5 rounded-lg shrink-0", card.iconBg)}>
                                <Icon className={cn("h-3.5 w-3.5 sm:h-4 sm:w-4", card.iconColor)} aria-hidden="true" />
                            </div>
                        </div>

                        <div className="mt-1.5 sm:mt-2 flex items-baseline gap-2">
                            {isLoading ? (
                                <div className="h-6 w-12 bg-slate-100 dark:bg-slate-800 animate-pulse rounded" />
                            ) : isError ? (
                                <span className="text-xs text-rose-500 font-medium flex items-center gap-1">
                                    <AlertCircle className="h-3 w-3" />
                                    <span>Unavailable</span>
                                </span>
                            ) : (
                                <span className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
                                    {card.count.toLocaleString()}
                                </span>
                            )}
                            <span className={cn("h-1.5 w-1.5 rounded-full shrink-0", card.dotColor)} />
                        </div>

                        <p className="text-[10px] text-slate-400 dark:text-slate-500 mt-0.5 truncate">
                            {card.subtitle}
                        </p>
                    </button>
                );
            })}
        </div>
    );
}
