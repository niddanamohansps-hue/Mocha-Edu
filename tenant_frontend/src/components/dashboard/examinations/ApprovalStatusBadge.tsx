import { STATE_LABEL, STATE_TONE, type ApprovalState } from "@/lib/marksApproval";

/** One paper's approval state as a small badge. */
export function ApprovalStatusBadge({ state }: { state: ApprovalState }) {
    return (
        <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${STATE_TONE[state]}`}>
            {STATE_LABEL[state]}
        </span>
    );
}
