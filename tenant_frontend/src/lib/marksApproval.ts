/**
 * Marks approval (teacher -> HOD -> examination controller): types, reading the server's replies, and which
 * actions to offer. The server decides everything (permission, assignment, identity, version, digest); this module
 * only decides what to show, and never sends an action the server would treat as authorization.
 */

export type ApprovalState = "draft" | "submitted" | "hod_approved" | "controller_approved" | "returned";
export type ApprovalAction = "submit" | "hod-approve" | "return" | "controller-approve" | "reopen" | "acknowledge";
export type QueueRole = "teacher" | "hod" | "controller";

export interface MissingMark {
    schedule: string;
    subject: string;
    section: string;
    student: string;
    student_name?: string;
    reason: string;
}

export interface ApprovalPaper {
    schedule: string;
    examination: string;
    subject: string;
    section: string;
    level: string;
    date: string;
    state: ApprovalState;
    state_label: string;
    version: number;
    is_locked: boolean;
    needs_acknowledgment: boolean;
    submitted_by: string;
    submitted_by_user_id: string | null;
    hod_decided_by: string;
    hod_decided_by_user_id: string | null;
    updated_at: string | null;
}

export interface ApprovalEvent {
    id: string;
    action: string;
    action_label: string;
    from_state: string;
    to_state: string;
    version: number;
    actor: string;
    actor_capacity: string;
    comment: string;
    mark_count: number;
    gaps: MissingMark[];
    gap_reason: string;
    created_at: string;
}

export interface SubmissionDetail extends ApprovalPaper {
    approval_enabled: boolean;
    is_published: boolean;
    has_hod: boolean;
    submitted_gaps: MissingMark[];
    submitted_gap_reason: string;
    events: ApprovalEvent[];
}

export interface ApprovalProgress {
    approval_enabled: boolean;
    is_published: boolean;
    counts: Record<ApprovalState, number>;
    locked: number;
    needs_acknowledgment: number;
    ready_to_publish: boolean;
    papers: ApprovalPaper[];
}

export const REASON_MAX = 500;

export const STATE_TONE: Record<ApprovalState, string> = {
    draft: "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
    submitted: "bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:border-sky-800",
    hod_approved: "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-950/60 dark:text-indigo-300 dark:border-indigo-800",
    controller_approved: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800",
    returned: "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800",
};

export const STATE_ORDER: ApprovalState[] = ["draft", "submitted", "hod_approved", "controller_approved", "returned"];

export const STATE_LABEL: Record<ApprovalState, string> = {
    draft: "Draft",
    submitted: "Submitted",
    hod_approved: "HOD approved",
    controller_approved: "Controller approved",
    returned: "Returned",
};

/** A reason or comment, trimmed and capped; empty when it is only spaces. */
export function cleanText(value: string | undefined | null): string {
    return (value ?? "").trim().slice(0, REASON_MAX);
}

export function textIsValid(value: string | undefined | null): boolean {
    return cleanText(value).length > 0;
}

/** Returning or reopening always needs a comment. */
export function needsComment(action: ApprovalAction): boolean {
    return action === "return" || action === "reopen";
}

/** The request body for an action: the version the person saw, plus a trimmed comment or gap reason if given. */
export function actionBody(action: ApprovalAction, version: number, text?: string): Record<string, string | number> {
    const body: Record<string, string | number> = { expected_version: version };
    const clean = cleanText(text);
    if (clean) body[action === "submit" ? "gap_reason" : "comment"] = clean;
    return body;
}

export interface ActionContext {
    role: QueueRole;
    userId?: string | null;
    isPublished: boolean;
}

/**
 * The actions worth showing on a paper. Only a convenience: the server repeats every check, including the ones
 * shown here (nobody reviews their own submission; the HOD approver is never the controller approver).
 */
export function availableActions(paper: Pick<ApprovalPaper, "state" | "needs_acknowledgment" | "submitted_by_user_id" | "hod_decided_by_user_id">,
                                 ctx: ActionContext): ApprovalAction[] {
    const me = ctx.userId ?? null;
    if (ctx.isPublished) {
        return ctx.role === "controller" && paper.needs_acknowledgment ? ["acknowledge"] : [];
    }
    if (ctx.role === "teacher") {
        return paper.state === "draft" || paper.state === "returned" ? ["submit"] : [];
    }
    const mine = me !== null && paper.submitted_by_user_id === me;
    if (mine) return [];
    if (ctx.role === "hod") {
        return paper.state === "submitted" ? ["hod-approve", "return"] : [];
    }
    if (paper.state === "hod_approved") {
        return paper.hod_decided_by_user_id === me ? ["return"] : ["controller-approve", "return"];
    }
    if (paper.state === "controller_approved") return ["reopen"];
    return [];
}

export const ACTION_LABEL: Record<ApprovalAction, string> = {
    submit: "Submit for review",
    "hod-approve": "Approve",
    return: "Return for correction",
    "controller-approve": "Give final approval",
    reopen: "Reopen for correction",
    acknowledge: "Acknowledge adjustment",
};

export type ApprovalFailure =
    | { kind: "stale"; message: string; currentVersion?: number }
    | { kind: "gaps"; message: string; missing: number; gaps: MissingMark[] }
    | { kind: "refused"; code: string; message: string }
    | { kind: "forbidden"; message: string }
    | { kind: "network"; message: string }
    | { kind: "other"; message: string };

const GENERIC = "This step could not be saved. Nothing was changed; try again.";

/** Turns an axios-style error from an approval action into one thing the screen can act on. */
export function readApprovalError(error: unknown): ApprovalFailure {
    const err = error as { response?: { status?: number; data?: unknown } };
    const response = err?.response;
    if (!response) return { kind: "network", message: "Could not reach the server. Check the connection and try again." };
    const status = response.status ?? 0;
    const data = (response.data && typeof response.data === "object" ? response.data : {}) as Record<string, unknown>;
    const code = typeof data.code === "string" ? data.code : "";
    const message = typeof data.error === "string" ? data.error : typeof data.detail === "string" ? data.detail : "";
    if (code === "stale_version" || code === "marks_changed") {
        const current = Number(data.current_version);
        return { kind: "stale", message: message || "These marks changed. Reload and try again.",
                 currentVersion: Number.isFinite(current) ? current : undefined };
    }
    if (code === "gap_reason_required") {
        const gaps = Array.isArray(data.gaps) ? (data.gaps as MissingMark[]) : [];
        return { kind: "gaps", message, missing: Number(data.missing) || gaps.length, gaps };
    }
    if (code) return { kind: "refused", code, message: message || GENERIC };
    if (status === 403) return { kind: "forbidden", message: message || "You are not allowed to do this." };
    if (status >= 500 || !message) return { kind: "other", message: GENERIC };
    return { kind: "other", message };
}

/** Counts per state for the progress strip, in display order. */
export function progressSummary(counts: Partial<Record<ApprovalState, number>>) {
    return STATE_ORDER.map((state) => ({ state, label: STATE_LABEL[state], count: counts[state] ?? 0 }));
}
