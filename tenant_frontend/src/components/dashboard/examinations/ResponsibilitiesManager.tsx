"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useAcademicLevels, useAcademicYears, useSubjects } from "@/hooks/useAcademics";
import { useStaffMembers } from "@/hooks/useStaff";
import { useCreateResponsibility, useEndResponsibility, useResponsibilities } from "@/hooks/useMarksApproval";

const FIELD = "h-9 rounded-lg border border-slate-200 bg-white px-2 text-xs dark:border-slate-800 dark:bg-slate-950";

/** HODs (per subject) and examination controllers (school-wide or per class level). Assignments end; never deleted. */
export function ResponsibilitiesManager() {
    const { data: rows = [], isLoading } = useResponsibilities(true);
    const { data: staffPage } = useStaffMembers({ pageSize: 100, isActive: true });
    const { data: subjects = [] } = useSubjects();
    const { data: levels = [] } = useAcademicLevels();
    const { data: years = [] } = useAcademicYears();
    const create = useCreateResponsibility();
    const end = useEndResponsibility();

    const currentYear = years.find((y) => y.is_current)?.id ?? "";
    const [form, setForm] = useState({ kind: "hod", staff_member: "", subject: "", level: "", academic_year: "", valid_from: "" });
    const year = form.academic_year || currentYear;
    const ready = form.staff_member && year && form.valid_from && (form.kind === "controller" || form.subject);
    const staff = staffPage?.results ?? [];

    const submit = () => {
        if (!ready) return;
        create.mutate(
            {
                kind: form.kind as "hod" | "controller",
                staff_member: form.staff_member,
                subject: form.kind === "hod" ? form.subject : null,
                level: form.level || null,
                academic_year: year,
                valid_from: form.valid_from,
            },
            { onSuccess: () => setForm((f) => ({ ...f, staff_member: "", subject: "", level: "" })) },
        );
    };

    return (
        <div className="space-y-3">
            <div>
                <span className="font-semibold text-slate-900 dark:text-white text-sm">HODs and examination controllers</span>
                <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                    A HOD reviews submitted marks for a subject; a controller gives final approval, for the whole school or one
                    class level. The same person can never give both approvals for the same paper. People also need the
                    &ldquo;Review Marks&rdquo; or &ldquo;Approve Marks&rdquo; permission in Roles.
                </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <select aria-label="Responsibility" className={FIELD} value={form.kind}
                        onChange={(e) => setForm((f) => ({ ...f, kind: e.target.value, subject: "" }))}>
                    <option value="hod">HOD (one subject)</option>
                    <option value="controller">Examination controller</option>
                </select>
                <select aria-label="Staff member" className={FIELD} value={form.staff_member}
                        onChange={(e) => setForm((f) => ({ ...f, staff_member: e.target.value }))}>
                    <option value="">Choose a staff member</option>
                    {staff.map((s) => (
                        <option key={s.id} value={s.id}>
                            {s.profile_details.first_name} {s.profile_details.last_name} ({s.employee_id})
                        </option>
                    ))}
                </select>
                {form.kind === "hod" ? (
                    <select aria-label="Subject" className={FIELD} value={form.subject}
                            onChange={(e) => setForm((f) => ({ ...f, subject: e.target.value }))}>
                        <option value="">Choose a subject</option>
                        {subjects.map((s) => (
                            <option key={s.id} value={s.id}>{s.name} ({s.level_name})</option>
                        ))}
                    </select>
                ) : (
                    <select aria-label="Class level" className={FIELD} value={form.level}
                            onChange={(e) => setForm((f) => ({ ...f, level: e.target.value }))}>
                        <option value="">Whole school</option>
                        {levels.map((l) => (
                            <option key={l.id} value={l.id}>{l.name}{l.program_name ? ` (${l.program_name})` : ""}</option>
                        ))}
                    </select>
                )}
                <select aria-label="Academic year" className={FIELD} value={year}
                        onChange={(e) => setForm((f) => ({ ...f, academic_year: e.target.value }))}>
                    {years.map((y) => (
                        <option key={y.id} value={y.id}>{y.name}{y.is_current ? " (current)" : ""}</option>
                    ))}
                </select>
                <input aria-label="Valid from" type="date" className={FIELD} value={form.valid_from}
                       onChange={(e) => setForm((f) => ({ ...f, valid_from: e.target.value }))} />
                <Button size="sm" className="h-9" disabled={!ready || create.isPending} onClick={submit}>
                    Add assignment
                </Button>
            </div>

            <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
                {isLoading && <li className="px-3 py-2 text-xs text-slate-500">Loading…</li>}
                {!isLoading && rows.length === 0 && (
                    <li className="px-3 py-2 text-xs text-slate-500">No one is assigned yet.</li>
                )}
                {rows.map((r) => (
                    <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs">
                        <span>
                            <strong>{r.staff_name}</strong> · {r.kind === "hod" ? `HOD, ${r.subject_name}` : "Controller"}
                            {r.level_name ? ` · ${r.level_name}` : r.kind === "controller" ? " · whole school" : ""}
                            {" · "}{r.academic_year_name} · from {r.valid_from}
                        </span>
                        <Button size="sm" variant="outline" className="h-7" disabled={end.isPending}
                                aria-label={`End assignment of ${r.staff_name}`} onClick={() => end.mutate(r.id)}>
                            End
                        </Button>
                    </li>
                ))}
            </ul>
        </div>
    );
}
