import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axiosInstance from "@/lib/axios";
import { toast } from "sonner";
import { allocationError } from "@/hooks/useExamAllocation";
import type {
    HandoverEvent,
    HandoverResult,
    HandoverStatus,
    HandoverSummary,
    LineCounts,
    RoomHandover,
    ScriptBatch,
} from "@/types/ScriptHandover";

const KEY = "script-handover";
const BASE = "/examinations";

/** A key for one user action. Reused if the same action is retried, so the server records it once. */
export const newRequestKey = () =>
    (typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2)}`).replace(/[^A-Za-z0-9_-]/g, "");

/** Is script handover on for this school, and may this person use the Exam Cell screens. */
export const useHandoverStatus = (enabled = true) =>
    useQuery({
        queryKey: [KEY, "status"],
        enabled,
        retry: false,
        staleTime: 60_000,
        queryFn: async () => (await axiosInstance.get<HandoverStatus>(`${BASE}/exam-script-handover/status/`)).data,
    });

export const useRoomHandover = (sitting: string | null, room: string | null) =>
    useQuery({
        queryKey: [KEY, "room", sitting, room],
        enabled: !!sitting && !!room,
        retry: false,
        queryFn: async () => (await axiosInstance.get<RoomHandover>(`${BASE}/exam-script-batches/room/`, { params: { sitting, room } })).data,
    });

export const useScriptBatches = (params: { examination?: string; state?: string }, enabled = true) =>
    useQuery({
        queryKey: [KEY, "batches", params],
        enabled,
        queryFn: async () => (await axiosInstance.get<ScriptBatch[]>(`${BASE}/exam-script-batches/`, { params })).data,
    });

export const useHandoverSummary = (examination: string | undefined, enabled = true) =>
    useQuery({
        queryKey: [KEY, "summary", examination],
        enabled,
        queryFn: async () => (await axiosInstance.get<HandoverSummary>(`${BASE}/exam-script-handover/summary/`, { params: { examination } })).data,
    });

export const useBatchHistory = (batch: string | null) =>
    useQuery({
        queryKey: [KEY, "history", batch],
        enabled: !!batch,
        queryFn: async () => (await axiosInstance.get<HandoverEvent[]>(`${BASE}/exam-script-batches/${batch}/history/`)).data,
    });

function useHandoverMutation<V>(request: (vars: V) => Promise<HandoverResult>, done: string, failed: string) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: request,
        onSuccess: (result) => {
            queryClient.invalidateQueries({ queryKey: [KEY] });
            queryClient.invalidateQueries({ queryKey: ["exam-allocation"] });
            toast.success(result.replayed ? "Already saved" : done);
        },
        onError: (error: unknown) => {
            const status = (error as { response?: { status?: number } })?.response?.status;
            if (status === 409) queryClient.invalidateQueries({ queryKey: [KEY] });
            toast.error(allocationError(error, failed));
        },
    });
}

export const usePrepareBatch = () =>
    useHandoverMutation(
        async (vars: { sitting: string; room: string; lines: LineCounts[]; shortfall_note?: string; version?: number; request_key: string }) =>
            (await axiosInstance.post<HandoverResult>(`${BASE}/exam-script-batches/room/`, vars)).data,
        "Batch saved",
        "Could not save the batch",
    );

export const useSendBatch = () =>
    useHandoverMutation(
        async ({ id, ...body }: { id: string; version: number; request_key: string }) =>
            (await axiosInstance.post<HandoverResult>(`${BASE}/exam-script-batches/${id}/send/`, body)).data,
        "Scripts sent to the Exam Cell",
        "Could not send the scripts",
    );

export const useReceiveTransfer = () =>
    useHandoverMutation(
        async ({ transfer, ...body }: { transfer: string; version: number; request_key: string; lines: LineCounts[]; note?: string }) =>
            (await axiosInstance.post<HandoverResult>(`${BASE}/exam-script-transfers/${transfer}/receive/`, body)).data,
        "Scripts received",
        "Could not receive the scripts",
    );

export const useRefuseTransfer = () =>
    useHandoverMutation(
        async ({ transfer, ...body }: { transfer: string; version: number; request_key: string; reason: string }) =>
            (await axiosInstance.post<HandoverResult>(`${BASE}/exam-script-transfers/${transfer}/refuse/`, body)).data,
        "Batch refused and returned to the invigilator",
        "Could not refuse the batch",
    );

export const useCancelTransfer = () =>
    useHandoverMutation(
        async ({ transfer, ...body }: { transfer: string; version: number; request_key: string; reason: string }) =>
            (await axiosInstance.post<HandoverResult>(`${BASE}/exam-script-transfers/${transfer}/cancel/`, body)).data,
        "Transfer cancelled; the scripts are back with you",
        "Could not cancel the transfer",
    );
