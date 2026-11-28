"use client";

import React, { useState } from "react";
import { Search, X, RotateCcw, Filter, SlidersHorizontal } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

/** One filter choice: ``value`` is the level or section ID sent to the server, ``label`` is what people read. */
export interface FilterOption {
    value: string;
    label: string;
}

export interface StudentFiltersProps {
    searchQuery: string;
    onSearchChange: (value: string) => void;
    gradeFilter: string;
    onGradeChange: (grade: string) => void;
    sectionFilter: string;
    onSectionChange: (section: string) => void;
    availableGrades: FilterOption[];
    availableSections: FilterOption[];
    onReset: () => void;
    hasActiveFilters: boolean;
    activeFilterCount: number;
}

export function StudentFilters({
    searchQuery,
    onSearchChange,
    gradeFilter,
    onGradeChange,
    sectionFilter,
    onSectionChange,
    availableGrades,
    availableSections,
    onReset,
    hasActiveFilters,
    activeFilterCount,
}: StudentFiltersProps) {
    const [isMobileFilterOpen, setIsMobileFilterOpen] = useState(false);
    const labelOf = (options: FilterOption[], value: string) => options.find((o) => o.value === value)?.label ?? value;

    return (
        <div className="bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 rounded-xl p-2.5 sm:p-3 shadow-2xs space-y-2.5">
            {/* Top Toolbar: Search + Quick Mobile Filter Toggle */}
            <div className="flex items-center gap-2">
                {/* Search Bar */}
                <div className="relative flex-1 min-w-0">
                    <Search
                        className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none"
                        aria-hidden="true"
                    />
                    <Input
                        type="search"
                        role="searchbox"
                        aria-label="Search student by name, enrollment ID, PEN or APAAR"
                        placeholder="Search student by name, enrollment ID (e.g. SV/2025/0012), PEN or APAAR..."
                        value={searchQuery}
                        onChange={(e) => onSearchChange(e.target.value)}
                        className="pl-9 pr-8 h-9 text-xs rounded-lg border-slate-200/80 dark:border-slate-800 focus:border-slate-400 dark:focus:border-slate-600 bg-slate-50/50 dark:bg-slate-950/50 w-full"
                    />
                    {searchQuery && (
                        <button
                            type="button"
                            onClick={() => onSearchChange("")}
                            aria-label="Clear search input"
                            className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 rounded text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
                        >
                            <X className="h-3.5 w-3.5" />
                        </button>
                    )}
                </div>

                {/* Mobile Filter Toggle Button (visible below md) */}
                <Button
                    type="button"
                    variant={isMobileFilterOpen || activeFilterCount > 0 ? "default" : "outline"}
                    size="sm"
                    onClick={() => setIsMobileFilterOpen((prev) => !prev)}
                    className="md:hidden h-9 px-3 gap-1.5 shrink-0 text-xs"
                    aria-expanded={isMobileFilterOpen}
                    aria-label="Toggle filter options"
                >
                    <SlidersHorizontal className="h-3.5 w-3.5" />
                    <span>Filters</span>
                    {activeFilterCount > 0 && (
                        <span className="ml-0.5 text-[10px] px-1.5 py-0.2 rounded-full font-bold bg-white text-slate-900 dark:bg-slate-900 dark:text-white">
                            {activeFilterCount}
                        </span>
                    )}
                </Button>

                {/* Desktop Selectors Strip (visible on md+) */}
                <div className="hidden md:flex items-center gap-2 shrink-0">
                    {/* Grade Selector */}
                    {availableGrades.length > 0 && (
                        <select
                            aria-label="Filter by Grade / Class"
                            value={gradeFilter}
                            onChange={(e) => onGradeChange(e.target.value)}
                            className="h-9 px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 focus:outline-hidden focus:ring-1 focus:ring-slate-400 dark:focus:ring-slate-600 cursor-pointer"
                        >
                            <option value="all">All Grades ({availableGrades.length})</option>
                            {availableGrades.map((g) => (
                                <option key={g.value} value={g.value}>
                                    {g.label}
                                </option>
                            ))}
                        </select>
                    )}

                    {/* Section Selector */}
                    {availableSections.length > 0 && (
                        <select
                            aria-label="Filter by Section"
                            value={sectionFilter}
                            onChange={(e) => onSectionChange(e.target.value)}
                            className="h-9 px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 focus:outline-hidden focus:ring-1 focus:ring-slate-400 dark:focus:ring-slate-600 cursor-pointer"
                        >
                            <option value="all">All Sections ({availableSections.length})</option>
                            {availableSections.map((s) => (
                                <option key={s.value} value={s.value}>
                                    {s.label}
                                </option>
                            ))}
                        </select>
                    )}

                    {/* Desktop Reset Button */}
                    {hasActiveFilters && (
                        <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            onClick={onReset}
                            className="h-9 px-2.5 text-xs text-rose-600 hover:text-rose-700 hover:bg-rose-50 dark:hover:bg-rose-950/40 gap-1.5"
                        >
                            <RotateCcw className="h-3.5 w-3.5" />
                            <span>Reset</span>
                        </Button>
                    )}
                </div>
            </div>

            {/* Mobile Collapsible Filters Panel */}
            {isMobileFilterOpen && (
                <div className="md:hidden pt-2 border-t border-slate-100 dark:border-slate-800 grid grid-cols-2 gap-2 animate-in fade-in duration-200">
                    {/* Grade Selector */}
                    <div>
                        <label className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 block mb-1">
                            Class / Grade
                        </label>
                        <select
                            value={gradeFilter}
                            onChange={(e) => onGradeChange(e.target.value)}
                            className="w-full h-9 px-2 text-xs font-medium rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200"
                        >
                            <option value="all">All Grades ({availableGrades.length})</option>
                            {availableGrades.map((g) => (
                                <option key={g.value} value={g.value}>
                                    {g.label}
                                </option>
                            ))}
                        </select>
                    </div>

                    {/* Section Selector */}
                    <div>
                        <label className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 block mb-1">
                            Section
                        </label>
                        <select
                            value={sectionFilter}
                            onChange={(e) => onSectionChange(e.target.value)}
                            className="w-full h-9 px-2 text-xs font-medium rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200"
                        >
                            <option value="all">All Sections ({availableSections.length})</option>
                            {availableSections.map((s) => (
                                <option key={s.value} value={s.value}>
                                    {s.label}
                                </option>
                            ))}
                        </select>
                    </div>

                    {/* Mobile Reset Action */}
                    {hasActiveFilters && (
                        <div className="col-span-2 pt-1 flex justify-end">
                            <Button
                                type="button"
                                variant="ghost"
                                size="sm"
                                onClick={onReset}
                                className="h-8 px-2.5 text-xs text-rose-600 hover:text-rose-700 hover:bg-rose-50 dark:hover:bg-rose-950/40 gap-1.5"
                            >
                                <RotateCcw className="h-3 w-3" />
                                <span>Reset All Filters</span>
                            </Button>
                        </div>
                    )}
                </div>
            )}

            {/* Active Filters Pill Bar (when filters are active) */}
            {hasActiveFilters && (
                <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px]">
                    <span className="text-slate-400 font-medium">Active filters:</span>
                    {searchQuery && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700">
                            Search: &quot;{searchQuery}&quot;
                            <button
                                type="button"
                                onClick={() => onSearchChange("")}
                                className="hover:text-rose-600"
                                aria-label="Remove search filter"
                            >
                                <X className="h-3 w-3" />
                            </button>
                        </span>
                    )}
                    {gradeFilter !== "all" && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800">
                            Grade: {labelOf(availableGrades, gradeFilter)}
                            <button
                                type="button"
                                onClick={() => onGradeChange("all")}
                                className="hover:text-rose-600"
                                aria-label="Remove grade filter"
                            >
                                <X className="h-3 w-3" />
                            </button>
                        </span>
                    )}
                    {sectionFilter !== "all" && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800">
                            Sec: {labelOf(availableSections, sectionFilter)}
                            <button
                                type="button"
                                onClick={() => onSectionChange("all")}
                                className="hover:text-rose-600"
                                aria-label="Remove section filter"
                            >
                                <X className="h-3 w-3" />
                            </button>
                        </span>
                    )}
                </div>
            )}
        </div>
    );
}
