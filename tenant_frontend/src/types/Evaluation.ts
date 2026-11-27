import type { ScriptCounts } from "@/types/ScriptHandover";

export type EvaluationState = "assigned" | "issued" | "acknowledged" | "partially_acknowledged";

export const EVALUATION_STATE_LABEL: Record<EvaluationState, string> = {
    assigned: "Assigned",
    issued: "Issued to evaluator",
    acknowledged: "Acknowledged",
    partially_acknowledged: "Acknowledged, scripts missing",
};

export interface EvaluationWarning {
    code: string;
    message: string;
    /** When a conflict was checked: at assignment, or again at issue. */
    checked_at?: string;
}

export type EvaluationIssueState = "issued" | "acknowledged" | "partially_acknowledged" | "cancelled";

export const ISSUE_STATE_LABEL: Record<EvaluationIssueState, string> = {
    issued: "Waiting for acknowledgment",
    acknowledged: "Acknowledged",
    partially_acknowledged: "Acknowledged, scripts missing",
    cancelled: "Cancelled",
};

/** One handover of scripts to the evaluator: the original issue or a supplementary one. */
export interface EvaluationIssue {
    id: string;
    number: number;
    kind: "original" | "supplementary";
    state: EvaluationIssueState;
    version: number;
    counts: ScriptCounts;
    warnings: EvaluationWarning[];
    issued_by: string;
    issued_at: string;
    acknowledged: ScriptCounts | null;
    acknowledgment_note: string;
    acknowledged_by: string;
    acknowledged_at: string | null;
    cancellation_reason: string;
    cancelled_by: string;
    cancelled_at: string | null;
}

export interface PaperEvaluation {
    id: string;
    schedule: string;
    state: EvaluationState;
    version: number;
    evaluator: { id: string; name: string };
    assignment_warnings: EvaluationWarning[];
    assigned_by: string;
    assigned_at: string;
    issued: ScriptCounts | null;
    issue_warnings: EvaluationWarning[];
    issued_by: string;
    issued_at: string | null;
    acknowledged: ScriptCounts | null;
    acknowledgment_note: string;
    acknowledged_at: string | null;
    /** Every issue, oldest first. ``issued`` / ``acknowledged`` above describe the original issue only. */
    issues: EvaluationIssue[];
    open_issue: string | null;
    issued_total: ScriptCounts;
    acknowledged_total: ScriptCounts;
    /** Received by the Exam Cell and not yet issued to the evaluator. */
    outstanding?: ScriptCounts;
    evaluator_login_changed: boolean;
    you_are_evaluator: boolean;
    replayed?: boolean;
}

export interface EvaluationPaper {
    id: string;
    subject: string;
    section: string;
    date: string;
    examination: string;
    examination_name: string;
    examination_published: boolean;
}

export interface HeldScripts {
    counts: ScriptCounts;
    total: number;
    /** Room batches holding this paper that the Exam Cell has not received yet. */
    pending_batches: number;
    /** Rooms where the paper was written that have not handed over any batch. */
    rooms_without_batch: number;
    open_discrepancies: number;
}

export interface EvaluationRow {
    paper: EvaluationPaper;
    held: HeldScripts;
    suggested: { id: string; name: string; employee_id: string } | null;
    /** Received by the Exam Cell and not yet issued to the evaluator, per class. */
    outstanding: ScriptCounts;
    evaluation: PaperEvaluation | null;
}

export interface MyEvaluation {
    paper: EvaluationPaper;
    evaluation: PaperEvaluation;
}

export interface EvaluationStatus {
    enabled: boolean;
    can_assign: boolean;
    can_view: boolean;
    assigned_to_me: number;
    waiting_for_me: number;
}

/** The issue waiting for the evaluator's acknowledgment, if any. */
export function openIssue(ev: PaperEvaluation | null): EvaluationIssue | null {
    return ev?.issues.find((i) => i.state === "issued") ?? null;
}

/** Why the evaluator's counts cannot be saved, or null. Each class may be at most what was issued. */
export function acknowledgedProblem(got: ScriptCounts, issued: ScriptCounts): string | null {
    // Plain JavaScript inside (no type syntax): the tests run this body as it is.
    const names = ["ordinary", "damaged", "malpractice"];
    const values = [got.ordinary, got.damaged, got.malpractice];
    const caps = [issued.ordinary, issued.damaged, issued.malpractice];
    if (values.some((v) => !Number.isInteger(v) || v < 0)) return "Enter whole numbers, 0 or more.";
    const i = values.findIndex((v, n) => v > caps[n]);
    return i >= 0 ? `More ${names[i]} scripts than were issued (${caps[i]}).` : null;
}
