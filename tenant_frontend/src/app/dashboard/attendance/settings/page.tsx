"use client";

import { useEffect, useState } from "react";
import { LoaderCircle, Settings, Sliders, CalendarDays } from "lucide-react";
import { useAttendanceSettings, useUpdateAttendanceSettings } from "@/hooks/useAttendance";
import { usePermissions } from "@/providers/PermissionProvider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, SectionCard } from "@/components/ui/card";
import { PageHeader } from "@/components/common/PageLayout";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { ErrorState } from "@/components/feedback/ErrorState";

const STATUS_LABELS: Record<string, string> = {
    present: "Present",
    absent: "Absent",
    late: "Late",
    half_day: "Half Day",
    leave: "Leave",
};

// Python weekday numbers, in the order a school week is usually written.
const WEEKDAYS: { value: number; label: string }[] = [
    { value: 6, label: "Sunday" },
    { value: 0, label: "Monday" },
    { value: 1, label: "Tuesday" },
    { value: 2, label: "Wednesday" },
    { value: 3, label: "Thursday" },
    { value: 4, label: "Friday" },
    { value: 5, label: "Saturday" },
];

export default function AttendanceSettingsPage() {
    const { isOwner } = usePermissions();
    if (!isOwner) {
        return <Unauthorized />;
    }
    return <AttendanceSettingsForm />;
}

// A separate component, so its hooks always run in the same order (the owner check above comes first).
function AttendanceSettingsForm() {
    const { data, isLoading, isError, refetch } = useAttendanceSettings();
    const { mutate: update, isPending } = useUpdateAttendanceSettings();

    const [weights, setWeights] = useState<Record<string, string>>({});
    const [threshold, setThreshold] = useState("75.00");
    const [lockAfterDays, setLockAfterDays] = useState("0");
    const [weeklyOff, setWeeklyOff] = useState<number[]>([6]);

    useEffect(() => {
        if (!data) return;
        const w: Record<string, string> = {};
        for (const key of Object.keys(STATUS_LABELS)) {
            const value = (data.status_weights as any)[key];
            w[key] = value === null || value === undefined ? "" : String(value);
        }
        setWeights(w);
        setThreshold(data.minimum_attendance_percentage);
        setLockAfterDays(String(data.lock_after_days));
        setWeeklyOff(data.weekly_off_days ?? [6]);
    }, [data]);

    const handleSave = () => {
        const status_weights: Record<string, number | null> = {};
        for (const key of Object.keys(weights)) {
            status_weights[key] = weights[key] === "" ? null : parseFloat(weights[key]);
        }
        update({
            status_weights,
            minimum_attendance_percentage: threshold,
            lock_after_days: parseInt(lockAfterDays, 10) || 0,
            weekly_off_days: weeklyOff,
        });
    };

    if (isLoading) {
        return <LoadingState className="py-20" />;
    }

    if (isError) {
        return <ErrorState onRetry={refetch} />;
    }

    return (
        <div className="space-y-6 max-w-3xl">
            <PageHeader
                title="Attendance Settings"
                subtitle="Configure status calculation weights, threshold alerts, lock policies, and weekly off days"
                icon={<Settings className="h-6 w-6 text-sky-600" />}
            />

            <SectionCard
                title="Status Calculation Weights"
                description="Configure how each status counts toward the attendance percentage. Leave blank to exclude."
            >
                <div className="space-y-3">
                    {Object.entries(STATUS_LABELS).map(([key, label]) => (
                        <div key={key} className="flex flex-wrap items-center justify-between gap-4 py-1.5 border-b border-slate-100 dark:border-slate-800 last:border-none">
                            <label className="text-sm font-medium text-slate-700 dark:text-slate-300">{label}</label>
                            <Input
                                aria-label="Excluded"
                                type="number"
                                step="0.1"
                                min={0}
                                max={1}
                                placeholder="Excluded"
                                className="w-32 bg-white dark:bg-slate-900"
                                value={weights[key] ?? ""}
                                onChange={(e) => setWeights((prev) => ({ ...prev, [key]: e.target.value }))}
                            />
                        </div>
                    ))}
                </div>
            </SectionCard>

            <SectionCard
                title="Threshold & Session Locking"
                description="Set the warning threshold and automated edit-lock window."
            >
                <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <label htmlFor="f-minimum-attendance-percentage" className="text-sm font-medium text-slate-700 dark:text-slate-300">
                            Minimum attendance percentage
                        </label>
                        <Input
                            id="f-minimum-attendance-percentage"
                            type="number"
                            step="0.01"
                            className="w-32 bg-white dark:bg-slate-900"
                            value={threshold}
                            onChange={(e) => setThreshold(e.target.value)}
                        />
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <label htmlFor="f-auto-lock-after-days-0-never" className="text-sm font-medium text-slate-700 dark:text-slate-300">
                            Auto-lock after (days, 0 = never)
                        </label>
                        <Input
                            id="f-auto-lock-after-days-0-never"
                            type="number"
                            min={0}
                            className="w-32 bg-white dark:bg-slate-900"
                            value={lockAfterDays}
                            onChange={(e) => setLockAfterDays(e.target.value)}
                        />
                    </div>
                </div>
            </SectionCard>

            <SectionCard
                title="Weekly Off Days"
                description="The days your school is closed every week. They are not counted as working days for leave."
            >
                <div className="space-y-4">
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                        {WEEKDAYS.map((day) => {
                            const checked = weeklyOff.includes(day.value);
                            return (
                                <label key={day.value} className="flex items-center gap-2.5 text-sm p-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/50 cursor-pointer hover:bg-slate-100 dark:hover:bg-slate-800 transition">
                                    <input
                                        type="checkbox"
                                        className="rounded text-sky-600 focus:ring-sky-500"
                                        checked={checked}
                                        onChange={(e) =>
                                            setWeeklyOff((prev) =>
                                                e.target.checked ? [...prev, day.value] : prev.filter((d) => d !== day.value)
                                            )
                                        }
                                    />
                                    <span className="font-medium text-slate-700 dark:text-slate-300">{day.label}</span>
                                </label>
                            );
                        })}
                    </div>
                    {weeklyOff.length >= 7 && (
                        <p role="alert" className="text-sm font-medium text-rose-600">
                            At least one day of the week must be a working day.
                        </p>
                    )}
                </div>
            </SectionCard>

            <div className="flex justify-end pt-2">
                <Button onClick={handleSave} disabled={isPending || weeklyOff.length >= 7} className="gap-2">
                    {isPending && <LoaderCircle className="h-4 w-4 animate-spin" />}
                    Save Settings
                </Button>
            </div>
        </div>
    );
}
