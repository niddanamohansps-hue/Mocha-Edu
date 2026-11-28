"use client";

import { useEffect, useState } from "react";
import { Printer, IdCard, CalendarDays, Layers } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import Unauthorized from "@/components/Unauthorized";
import { LoadingState } from "@/components/feedback/LoadingState";
import { useSections } from "@/hooks/useAcademics";
import { useAdmitCards } from "@/hooks/useExamAllocation";
import { useExaminations } from "@/hooks/useExaminations";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import { usePermissions } from "@/providers/PermissionProvider";
import { AdmitCardSheet, AdmitPrintStyles, DateSheetSheet } from "@/components/dashboard/examinations/AdmitCardSheets";

const selectClass =
    "h-9 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs sm:text-sm font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 cursor-pointer";

export default function AdmitCardsPage() {
    const { can, isOwner } = usePermissions();
    if (!isOwner && !can("view_examinations")) return <Unauthorized />;
    return <AdmitCardsContent />;
}

function AdmitCardsContent() {
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || undefined);
    const { data: sections = [] } = useSections();
    const [examination, setExamination] = useState("");
    const [section, setSection] = useState("");
    const { data, isLoading } = useAdmitCards(examination || undefined, section || undefined);

    // Auto-select first examination and section on initial load
    useEffect(() => {
        if (!examination && examinations.length > 0) {
            setExamination(examinations[0].id);
        }
    }, [examination, examinations]);

    useEffect(() => {
        if (!section && sections.length > 0) {
            setSection(sections[0].id);
        }
    }, [section, sections]);

    return (
        <div className="max-w-4xl mx-auto space-y-6">
            <AdmitPrintStyles />

            {/* Header */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 no-print">
                <div>
                    <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2.5">
                        <div className="p-2 rounded-xl bg-sky-100 dark:bg-sky-950/70 text-sky-700 dark:text-sky-300">
                            <IdCard className="h-5 w-5" />
                        </div>
                        Admit Cards & Date Sheet
                    </h1>
                    <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
                        Print official examination entry tickets and hall admit cards for enrolled students with assigned room and seat allocations.
                    </p>
                </div>

                <Button
                    variant="default"
                    size="sm"
                    className="gap-2 h-9 px-4 cursor-pointer shadow-2xs shrink-0 no-print"
                    disabled={!data || data.cards.length === 0}
                    onClick={() => window.print()}
                >
                    <Printer className="h-4 w-4" />
                    <span>Print All Cards</span>
                </Button>
            </div>

            {/* Controls Card */}
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-2xs flex flex-wrap items-center justify-between gap-3 no-print">
                <div className="flex flex-wrap items-center gap-3 flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                        <label className="text-xs font-semibold text-slate-600 dark:text-slate-400 shrink-0">
                            Exam:
                        </label>
                        <select
                            className={selectClass}
                            value={examination}
                            onChange={(e) => setExamination(e.target.value)}
                        >
                            <option value="">Choose an examination</option>
                            {examinations.map((exam) => (
                                <option key={exam.id} value={exam.id}>
                                    {exam.name}
                                </option>
                            ))}
                        </select>
                    </div>

                    <div className="flex items-center gap-2">
                        <label className="text-xs font-semibold text-slate-600 dark:text-slate-400 shrink-0">
                            Class / Section:
                        </label>
                        <select
                            className={selectClass}
                            value={section}
                            onChange={(e) => setSection(e.target.value)}
                        >
                            <option value="">Choose a class section</option>
                            {sections.map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.level_name} - {s.name}
                                </option>
                            ))}
                        </select>
                    </div>
                </div>

                {data && (
                    <div className="text-xs font-semibold px-2.5 py-1 rounded-full bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800/80">
                        {data.cards.length} student cards ready
                    </div>
                )}
            </div>

            {/* Content Area */}
            {!examination || !section ? (
                <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-12 text-center no-print">
                    <Layers className="h-8 w-8 text-slate-400 mx-auto mb-2" />
                    <h3 className="font-semibold text-slate-900 dark:text-white text-base">Select an examination and class</h3>
                    <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">Choose the target exam and section above to preview and batch-print admit cards.</p>
                </div>
            ) : isLoading || !data ? (
                <LoadingState className="py-16 no-print" />
            ) : data.cards.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 p-12 text-center no-print">
                    <IdCard className="h-8 w-8 text-slate-400 mx-auto mb-2" />
                    <h3 className="font-semibold text-slate-900 dark:text-white text-base">No students enrolled in this section</h3>
                    <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">Enroll students into this class section or verify academic year assignments.</p>
                </div>
            ) : (
                <Tabs defaultValue="cards" className="space-y-4">
                    <TabsList className="no-print bg-slate-100 dark:bg-slate-800/80 p-1 rounded-xl">
                        <TabsTrigger value="cards" className="gap-1.5 cursor-pointer">
                            <IdCard className="h-4 w-4" />
                            <span>Admit Cards ({data.cards.length})</span>
                        </TabsTrigger>
                        <TabsTrigger value="datesheet" className="gap-1.5 cursor-pointer">
                            <CalendarDays className="h-4 w-4" />
                            <span>Class Date Sheet</span>
                        </TabsTrigger>
                    </TabsList>

                    <TabsContent value="cards" className="space-y-4">
                        <div className="flex items-center justify-between text-xs text-slate-500 px-1 no-print">
                            <span>Print Preview (1 card per student with room and seat allocation):</span>
                            <span>A4 Portrait formatting</span>
                        </div>
                        {data.cards.map((card) => (
                            <AdmitCardSheet key={card.student_id} card={card} data={data} />
                        ))}
                    </TabsContent>

                    <TabsContent value="datesheet">
                        <DateSheetSheet data={data} />
                    </TabsContent>
                </Tabs>
            )}
        </div>
    );
}
