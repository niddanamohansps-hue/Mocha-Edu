/**
 * Publishing examination results: reading the server's answer, and the rules for the incomplete-marks exception.
 *
 * The server decides everything (permission, two-person rule, completeness). This module only turns its replies
 * into something the screen can show, and never invents a reason or retries on its own.
 */

export interface MissingMark {
    schedule: string;
    subject: string;
    section: string;
    student: string;
    student_name: string;
    reason: string;
}

export interface CompletenessReport {
    complete: boolean;
    missing: number;
    gaps: MissingMark[];
    statuses?: Record<string, number>;
    /** Answer scripts still unaccounted for. Information only; publishing never waits for it. */
    script_handover?: ScriptWarnings;
}

export interface ScriptWarnings {
    has_warnings: boolean;
    outstanding_batches: number;
    open_discrepancies: number;
    papers_not_fully_issued?: number;
    issues_awaiting_acknowledgment?: number;
    papers_scripts_not_returned?: number;
    open_shortfalls?: number;
}

/** One line per thing still outstanding, for the confirm-before-publish dialog. */
export function scriptWarningLines(w: ScriptWarnings | undefined): string[] {
    if (!w?.has_warnings) return [];
    const lines: [number | undefined, string][] = [
        [w.outstanding_batches, "room batch(es) not yet received by the Exam Cell"],
        [w.open_discrepancies, "open custody discrepancy record(s)"],
        [w.papers_not_fully_issued, "paper(s) not fully issued to evaluators"],
        [w.issues_awaiting_acknowledgment, "issue(s) awaiting the evaluator's acknowledgment"],
        [w.papers_scripts_not_returned, "paper(s) with scripts not back from the evaluator"],
        [w.open_shortfalls, "open script shortfall(s)"],
    ];
    return lines.filter(([n]) => (n ?? 0) > 0).map(([n, text]) => `${n} ${text}`);
}

export type PublishFailure =
    | { kind: "incomplete"; message: string; missing: number; gaps: MissingMark[] }
    | { kind: "two_person"; message: string }
    | { kind: "forbidden"; message: string }
    | { kind: "signed_out"; message: string }
    | { kind: "already_published"; message: string }
    | { kind: "reason"; message: string }
    | { kind: "network"; message: string }
    | { kind: "other"; message: string };

export const REASON_MAX = 500;
const GENERIC = "The results could not be published. Nothing was changed; try again.";

const asText = (v: unknown): string => (Array.isArray(v) ? (v.length ? String(v[0]) : "") : v == null ? "" : String(v));

/** The reason a user typed, cleaned; empty when it is only spaces. */
export function cleanReason(value: string): string {
    return (value ?? "").trim().slice(0, REASON_MAX);
}

export function reasonIsValid(value: string): boolean {
    return cleanReason(value).length > 0;
}

/** The request body for publishing. A reason is sent only when one was typed; never an empty one. */
export function publishBody(reason?: string): Record<string, string> {
    const clean = reason === undefined ? "" : cleanReason(reason);
    return clean ? { incomplete_reason: clean } : {};
}

/** Turns an axios-style error from POST …/publish/ into one thing the screen can act on. */
export function readPublishError(error: unknown): PublishFailure {
    const err = error as { response?: { status?: number; data?: unknown }; message?: string };
    const response = err?.response;
    if (!response) {
        return { kind: "network", message: "Could not reach the server. Check the connection and try again." };
    }
    const status = response.status ?? 0;
    const data = (response.data && typeof response.data === "object" ? response.data : {}) as Record<string, unknown>;
    const first = asText(data.error) || asText(data.non_field_errors) || asText(data.detail);

    if (status === 401) return { kind: "signed_out", message: "Your session has ended. Sign in again, then publish." };
    if (status === 403) return { kind: "forbidden", message: first || "You do not have permission to publish results." };
    if (asText(data.code) === "incomplete_marks") {
        const gaps = Array.isArray(data.gaps) ? (data.gaps as MissingMark[]) : [];
        const missing = Number(asText(data.missing)) || gaps.length;
        return { kind: "incomplete", message: first, missing, gaps };
    }
    if (status === 400 && /someone else must publish|Ask for publication first/i.test(first)) {
        return { kind: "two_person", message: first };
    }
    if (/already published|just published/i.test(first)) return { kind: "already_published", message: first };
    if (asText(data.incomplete_reason)) return { kind: "reason", message: asText(data.incomplete_reason) };
    if (status >= 500 || !first) return { kind: "other", message: GENERIC };
    return { kind: "other", message: first };
}

/** How many different students and papers the missing marks touch. */
export function summarise(gaps: MissingMark[]) {
    const students = new Set(gaps.map((g) => g.student));
    const papers = new Set(gaps.map((g) => g.schedule));
    return { students: students.size, papers: papers.size };
}

/** Missing marks grouped by paper, at most ``limit`` names each, for a short readable list. */
export function groupByPaper(gaps: MissingMark[], limit = 5) {
    const groups = new Map<string, { label: string; names: string[]; more: number }>();
    for (const g of gaps) {
        const label = g.section ? `${g.subject} · Section ${g.section}` : g.subject;
        const key = g.schedule;
        const group = groups.get(key) ?? { label, names: [], more: 0 };
        if (group.names.length < limit) group.names.push(g.student_name || "Unnamed student");
        else group.more += 1;
        groups.set(key, group);
    }
    return [...groups.values()];
}
