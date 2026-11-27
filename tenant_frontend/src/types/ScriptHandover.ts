/** Answer-script handover, room to Exam Cell (backend: examinations/handover.py). */

export type BatchState = "prepared" | "sent" | "refused" | "received" | "partially_received";
export type TransferState = "sent" | "received" | "partially_received" | "refused" | "cancelled";

/** One physical script is in exactly one class: ordinary, damaged or seized for malpractice. */
export interface ScriptCounts {
    ordinary: number;
    damaged: number;
    malpractice: number;
}

export interface BatchLine {
    id: string;
    schedule: string;
    subject: string;
    class: string;
    /** Seats for this paper in the room, minus students marked absent in the hall. */
    expected: number;
    declared: ScriptCounts;
    /** Null until the Exam Cell has counted the batch. */
    received: ScriptCounts | null;
}

export interface Transfer {
    id: string;
    state: TransferState;
    previous: string | null;
    sent_by: string;
    sent_by_user_id: string;
    sent_at: string;
    declared: (ScriptCounts & { schedule: string; expected: number })[];
    received: (ScriptCounts & { schedule: string })[] | null;
    received_by: string;
    received_at: string | null;
    receipt_note: string;
    refusal_reason: string;
    cancellation_reason: string;
    closed_by: string;
    closed_at: string | null;
}

export interface ScriptBatch {
    id: string;
    kind: "room";
    state: BatchState;
    /** Send it back with every change: an older version is refused (409). */
    version: number;
    examination: { id: string; name: string };
    sitting: { id: string; date: string; start_time: string; end_time: string };
    room: { id: string; name: string };
    holder: { kind: "invigilator" | "exam_cell"; name: string };
    shortfall_note: string;
    created_by: string;
    created_at: string;
    updated_at: string;
    open_discrepancies: number | null;
    lines: BatchLine[];
    open_transfer: Transfer | null;
    last_transfer: Transfer | null;
    you_sent_it?: boolean;
}

export interface DraftLine {
    schedule: string;
    subject: string;
    class: string;
    expected: number;
    /** Malpractice cases reported for this paper's students in the room: shown as a hint, never used as a count. */
    malpractice_cases: number;
}

export interface RoomHandover {
    enabled: boolean;
    may_hand_over: boolean;
    sitting: { id: string; examination: string; date: string; start_time: string; end_time: string };
    room: { id: string; name: string };
    draft: DraftLine[];
    batch: ScriptBatch | null;
}

export interface HandoverEvent {
    id: string;
    action: "prepared" | "updated" | "sent" | "received" | "partially_received" | "refused" | "cancelled";
    from_state: string;
    to_state: string;
    version: number;
    actor: string;
    at: string;
    note: string;
    transfer: string | null;
}

export interface HandoverSummary {
    prepared: number;
    in_transit: number;
    refused: number;
    received: number;
    partially_received: number;
    open_discrepancies: number;
}

export interface HandoverStatus {
    enabled: boolean;
    /** Batches exist, so administrators keep access to them while the feature is off. */
    has_history: boolean;
    can_receive: boolean;
    can_manage: boolean;
}

export interface HandoverResult {
    batch: ScriptBatch;
    replayed: boolean;
}

export type LineCounts = ScriptCounts & { schedule: string };

export const BATCH_STATE_LABEL: Record<BatchState, string> = {
    prepared: "Prepared, not sent",
    sent: "On its way to the Exam Cell",
    refused: "Refused by the Exam Cell",
    received: "Received by the Exam Cell",
    partially_received: "Partially received",
};

export const total = (c: ScriptCounts) => c.ordinary + c.damaged + c.malpractice;

/** Why the invigilator's counts for one paper cannot be saved, or null. Mirrors the server's rule: the three
 * classes together may not exceed the expected scripts (damaged and seized scripts are not extra students). */
export function declaredProblem(c: ScriptCounts, expected: number): string | null {
    const values = [c.ordinary, c.damaged, c.malpractice];
    if (values.some((v) => !Number.isInteger(v) || v < 0)) return "Counts must be whole numbers, 0 or more.";
    const sum = values[0] + values[1] + values[2];
    if (sum > expected) {
        return `${sum} scripts for ${expected} expected. Damaged and malpractice-seized scripts are part of the paper's scripts, not extra ones.`;
    }
    return null;
}

/** Why the Exam Cell's counts for one paper cannot be saved, or null: no class may exceed what was sent. */
export function receivedProblem(r: ScriptCounts, d: ScriptCounts): string | null {
    const classes = [
        { name: "ordinary", got: r.ordinary, sent: d.ordinary },
        { name: "damaged", got: r.damaged, sent: d.damaged },
        { name: "malpractice-seized", got: r.malpractice, sent: d.malpractice },
    ];
    for (const c of classes) {
        if (!Number.isInteger(c.got) || c.got < 0) return "Counts must be whole numbers, 0 or more.";
        if (c.got > c.sent) return `More ${c.name} scripts than were sent (${c.sent}). Refuse the batch and say why.`;
    }
    return null;
}
