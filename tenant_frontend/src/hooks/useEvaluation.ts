import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axiosInstance from "@/lib/axios";
import { toast } from "sonner";
import { allocationError } from "@/hooks/useExamAllocation";
import type { ScriptCounts } from "@/types/ScriptHandover";
import type { EvaluationRow, EvaluationStatus, MyEvaluation, PaperEvaluation, Shortfall } from "@/types/Evaluation";

const KEY = "exam-evaluation";
const BASE = "/examinations";

export const useEvaluationStatus = (enabled = true) =>
    useQuery({
        queryKey: [KEY, "status"],
        enabled,
        retry: false,
        staleTime: 60_000,
        queryFn: async () => (await axiosInstance.get<EvaluationStatus>(`${BASE}/exam-evaluations-status/`)).data,
    });

export const useEvaluationPapers = (examination: string | null) =>
    useQuery({
        queryKey: [KEY, "papers", examination],
        enabled: !!examination,
        queryFn: async () => (await axiosInstance.get<EvaluationRow[]>(`${BASE}/exam-evaluations/`, { params: { examination } })).data,
    });

export const useMyEvaluations = () =>
    useQuery({
        queryKey: [KEY, "mine"],
        queryFn: async () => (await axiosInstance.get<MyEvaluation[]>(`${BASE}/exam-evaluations/mine/`)).data,
    });

function useEvaluationMutation<V>(request: (vars: V) => Promise<PaperEvaluation>, done: string, failed: string) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: request,
        onSuccess: (result) => {
            queryClient.invalidateQueries({ queryKey: [KEY] });
            toast.success(result.replayed ? "Already saved" : done);
        },
        onError: (error: unknown) => {
            const status = (error as { response?: { status?: number } })?.response?.status;
            const code = (error as { response?: { data?: { code?: string } } })?.response?.data?.code;
            // New warnings appeared since the page loaded: reload so the dialog shows them, and ask again.
            if (code === "confirm_warnings") {
                queryClient.invalidateQueries({ queryKey: [KEY] });
                toast.warning("Something changed for this paper. Review the warnings and issue again.");
                return;
            }
            if (status === 409) queryClient.invalidateQueries({ queryKey: [KEY] });
            toast.error(allocationError(error, failed));
        },
    });
}

const post = async (url: string, body: object) => (await axiosInstance.post<PaperEvaluation>(url, body)).data;

export const useAssignEvaluator = () =>
    useEvaluationMutation(
        (v: { schedule: string; staff: string; version?: number; request_key: string; reason?: string }) =>
            post(`${BASE}/exam-evaluations/assign/`, v),
        "Evaluator assigned",
        "Could not assign the evaluator",
    );

export const useIssueScripts = () =>
    useEvaluationMutation(
        ({ id, ...v }: { id: string; version: number; request_key: string; confirm_warnings?: boolean }) =>
            post(`${BASE}/exam-evaluations/${id}/issue/`, v),
        "Scripts issued",
        "Could not issue the scripts",
    );

export const useCancelIssue = () =>
    useEvaluationMutation(
        ({ id, ...v }: { id: string; issue: string; version: number; request_key: string; reason: string }) =>
            post(`${BASE}/exam-evaluations/${id}/cancel-issue/`, v),
        "Issue cancelled",
        "Could not cancel the issue",
    );

export const useAcknowledgeScripts = () =>
    useEvaluationMutation(
        ({ id, ...v }: { id: string; issue: string; version: number; request_key: string; counts: ScriptCounts; note: string }) =>
            post(`${BASE}/exam-evaluations/${id}/acknowledge/`, v),
        "Scripts acknowledged",
        "Could not acknowledge the scripts",
    );

// --- C3: returning scripts, and shortfalls ---

export const useReturnScripts = () =>
    useEvaluationMutation(
        ({ id, ...v }: { id: string; version: number; request_key: string; counts: ScriptCounts; note: string }) =>
            post(`${BASE}/exam-evaluations/${id}/return/`, v),
        "Scripts returned to the Exam Cell",
        "Could not return the scripts",
    );

export const useCancelReturn = () =>
    useEvaluationMutation(
        ({ id, ...v }: { id: string; return: string; version: number; request_key: string; reason: string }) =>
            post(`${BASE}/exam-evaluations/${id}/cancel-return/`, v),
        "Return cancelled",
        "Could not cancel the return",
    );

export const useReceiveReturn = () =>
    useEvaluationMutation(
        ({ id, ...v }: { id: string; return: string; version: number; request_key: string; counts: ScriptCounts; note: string }) =>
            post(`${BASE}/exam-evaluations/${id}/receive-return/`, v),
        "Returned scripts received",
        "Could not receive the scripts",
    );

export const useShortfalls = (examination: string | null, status: "open" | "resolved" | "") =>
    useQuery({
        queryKey: [KEY, "shortfalls", examination, status],
        queryFn: async () =>
            (
                await axiosInstance.get<{ can_resolve: boolean; results: Shortfall[] }>(`${BASE}/script-shortfalls/`, {
                    params: { ...(examination ? { examination } : {}), ...(status ? { status } : {}) },
                })
            ).data,
    });

export const useResolveShortfall = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async ({ id, ...v }: { id: string; resolution: string; note: string }) =>
            (await axiosInstance.post<Shortfall>(`${BASE}/script-shortfalls/${id}/resolve/`, v)).data,
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: [KEY] });
            toast.success("Shortfall resolved");
        },
        onError: (error: unknown) => {
            queryClient.invalidateQueries({ queryKey: [KEY] });
            toast.error(allocationError(error, "Could not resolve the shortfall"));
        },
    });
};
