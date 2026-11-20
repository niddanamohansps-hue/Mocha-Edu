"use client";

import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { useExaminations } from "@/hooks/useExaminations";
import { useApprovalProgress, useApprovalQueue } from "@/hooks/useMarksApproval";
import { useMe } from "@/hooks/useAuth";
import { usePermissions } from "@/providers/PermissionProvider";
import { useAcademicYear } from "@/providers/AcademicYearProvider";
import Unauthorized from "@/components/Unauthorized";
import { PageHeader } from "@/components/common/PageLayout";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ApprovalStatusBadge } from "@/components/dashboard/examinations/ApprovalStatusBadge";
import { PaperApprovalDialog } from "@/components/dashboard/examinations/PaperApprovalDialog";
import { progressSummary, type ApprovalPaper, type QueueRole } from "@/lib/marksApproval";

type Tab = QueueRole | "progress";

export default function MarksApprovalPage() {
    const { can, isOwner } = usePermissions();
    const { data: me } = useMe();
    const { selectedYear } = useAcademicYear();
    const { data: examinations = [] } = useExaminations(selectedYear?.name || "");
    const [examId, setExamId] = useState("");
    const exam = examId || examinations[0]?.id || "";

    // Tabs are a convenience; the server checks permission and assignment on every request and action.
    const tabs: { id: Tab; label: string }[] = [
        ...(can("enter_marks") || isOwner ? [{ id: "teacher" as Tab, label: "My papers" }] : []),
        ...(can("review_marks") || isOwner ? [{ id: "hod" as Tab, label: "HOD review" }] : []),
        ...(can("approve_marks") || isOwner ? [{ id: "controller" as Tab, label: "Final approval" }] : []),
        ...(can("view_examinations") || isOwner ? [{ id: "progress" as Tab, label: "Progress" }] : []),
    ];
    const [tab, setTab] = useState<Tab | "">("");
    const active = (tab || tabs[0]?.id || "") as Tab | "";
    const [open, setOpen] = useState<{ id: string; role: QueueRole } | null>(null);
    // From Progress, a paper opens with the strongest role the person holds, so a controller can reopen an
    // approved paper (approved papers are not in any queue). The server still checks every action.
    const progressRole: QueueRole = can("approve_marks") || isOwner ? "controller" : can("review_marks") ? "hod" : "teacher";

    if (tabs.length === 0) return <Unauthorized />;

    return (
        <div className="space-y-5 max-w-7xl mx-auto pb-12">
            <PageHeader
                icon={<ShieldCheck className="h-6 w-6 text-sky-600 dark:text-sky-400" />}
                title="Marks Approval"
                description="Teachers submit marks, HODs review them, and the examination controller gives final approval before results are published."
            />

            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 pb-2">
                <div className="flex flex-wrap gap-2" role="tablist">
                    {tabs.map((t) => (
                        <button key={t.id} type="button" role="tab" aria-selected={active === t.id} onClick={() => setTab(t.id)}
                                className={`px-3 py-1.5 rounded-lg text-xs sm:text-sm font-semibold ${active === t.id
                                    ? "bg-sky-50 text-sky-700 border border-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:border-sky-800"
                                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"}`}>
                            {t.label}
                        </button>
                    ))}
                </div>
                <select aria-label="Examination" value={exam} onChange={(e) => setExamId(e.target.value)}
                        className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-xs dark:border-slate-800 dark:bg-slate-950 max-w-full">
                    {examinations.map((x) => (
                        <option key={x.id} value={x.id}>{x.name}{x.is_published ? " (published)" : ""}</option>
                    ))}
                </select>
            </div>

            {active === "progress" ? (
                <ProgressPanel examinationId={exam} onOpen={(id) => setOpen({ id, role: progressRole })} />
            ) : active ? (
                <QueuePanel role={active} examinationId={exam} onOpen={(id) => setOpen({ id, role: active })} />
            ) : null}

            {open && <PaperApprovalDialog scheduleId={open.id} role={open.role} userId={me?.id} onClose={() => setOpen(null)} />}
        </div>
    );
}

function PaperTable({ rows, onOpen }: { rows: ApprovalPaper[]; onOpen: (id: string) => void }) {
    return (
        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
            <table className="w-full text-sm">
                <thead className="bg-slate-50 dark:bg-slate-900 text-left text-xs text-slate-500">
                    <tr>
                        <th className="px-3 py-2">Paper</th>
                        <th className="px-3 py-2">Class</th>
                        <th className="px-3 py-2">Status</th>
                        <th className="px-3 py-2">Version</th>
                        <th className="px-3 py-2">Submitted by</th>
                        <th className="px-3 py-2"><span className="sr-only">Open</span></th>
                    </tr>
                </thead>
                <tbody>
                    {rows.map((r) => (
                        <tr key={r.schedule} className="border-t border-slate-100 dark:border-slate-800">
                            <td className="px-3 py-2 font-medium">{r.subject}</td>
                            <td className="px-3 py-2 whitespace-nowrap">{r.level} {r.section}</td>
                            <td className="px-3 py-2">
                                <ApprovalStatusBadge state={r.state} />
                                {r.needs_acknowledgment && <span className="ml-2 text-xs text-amber-700">Adjusted after publication</span>}
                            </td>
                            <td className="px-3 py-2">v{r.version}</td>
                            <td className="px-3 py-2 text-slate-500">{r.submitted_by || "—"}</td>
                            <td className="px-3 py-2 text-right">
                                <Button size="sm" variant="outline" onClick={() => onOpen(r.schedule)}
                                        aria-label={`Open ${r.subject} ${r.level} ${r.section}`}>Open</Button>
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}

function QueuePanel({ role, examinationId, onOpen }: { role: QueueRole; examinationId: string; onOpen: (id: string) => void }) {
    const { data, isLoading, isError, refetch } = useApprovalQueue(role, examinationId || undefined);
    if (isLoading) return <LoadingState className="py-10" />;
    if (isError) return <EmptyState title="Could not load this list." description="Try again." className="py-10" action={<Button size="sm" onClick={() => refetch()}>Retry</Button>} />;
    if (data && !data.approval_enabled) {
        return <EmptyState title="Marks approval is off." description="An administrator can turn it on under Examinations → Governance & Policies." className="py-10" />;
    }
    const rows = data?.results ?? [];
    if (rows.length === 0) {
        const empty = { teacher: "You have no papers in this examination.", hod: "Nothing is waiting for your review.",
                        controller: "Nothing is waiting for final approval." }[role];
        return <EmptyState title={empty} className="py-10" />;
    }
    return <PaperTable rows={rows} onOpen={onOpen} />;
}

function ProgressPanel({ examinationId, onOpen }: { examinationId: string; onOpen: (id: string) => void }) {
    const { data, isLoading } = useApprovalProgress(examinationId || undefined);
    if (!examinationId) return <EmptyState title="Choose an examination." className="py-10" />;
    if (isLoading || !data) return <LoadingState className="py-10" />;
    return (
        <div className="space-y-3">
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                {progressSummary(data.counts).map((s) => (
                    <div key={s.state} className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                        <div className="text-xs text-slate-500">{s.label}</div>
                        <div className="text-lg font-bold">{s.count}</div>
                    </div>
                ))}
            </div>
            <p className="text-xs text-slate-500">
                {data.locked} locked · {data.needs_acknowledgment} adjusted after publication ·{" "}
                {data.ready_to_publish ? "every paper has final approval" : "not every paper has final approval yet"}
            </p>
            {data.papers.length ? <PaperTable rows={data.papers} onOpen={onOpen} /> : <EmptyState title="No papers to show." className="py-10" />}
        </div>
    );
}
