import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axiosInstance from "@/lib/axios";
import { toast } from "sonner";
import {
    actionBody,
    type ApprovalAction,
    type ApprovalPaper,
    type ApprovalProgress,
    type QueueRole,
    type SubmissionDetail,
} from "@/lib/marksApproval";

export interface ExamResponsibility {
    id: string;
    kind: "hod" | "controller";
    staff_member: string;
    staff_name: string;
    subject: string | null;
    subject_name: string | null;
    level: string | null;
    level_name: string | null;
    academic_year: string;
    academic_year_name: string;
    valid_from: string;
    valid_to: string | null;
    is_active: boolean;
}

export const useApprovalQueue = (role: QueueRole, examinationId?: string) =>
    useQuery({
        queryKey: ["marks-approval", "queue", role, examinationId ?? ""],
        enabled: role !== "teacher" || !!examinationId,
        queryFn: async () => {
            const params: Record<string, string> = { as: role };
            if (examinationId) params.examination = examinationId;
            return (await axiosInstance.get("/examinations/submissions/", { params })).data as {
                results: ApprovalPaper[];
                count: number;
                approval_enabled: boolean;
            };
        },
    });

export const useSubmissionDetail = (scheduleId: string | null) =>
    useQuery({
        queryKey: ["marks-approval", "detail", scheduleId],
        enabled: !!scheduleId,
        queryFn: async () => (await axiosInstance.get(`/examinations/schedules/${scheduleId}/submission/`)).data as SubmissionDetail,
    });

export const useApprovalProgress = (examinationId?: string) =>
    useQuery({
        queryKey: ["marks-approval", "progress", examinationId],
        enabled: !!examinationId,
        queryFn: async () =>
            (await axiosInstance.get(`/examinations/examinations/${examinationId}/approval-progress/`)).data as ApprovalProgress,
    });

/** One approval step. Errors are not toasted here: the caller reads them (stale data, missing-mark reasons). */
export const useApprovalAction = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async (input: { scheduleId: string; action: ApprovalAction; version: number; text?: string }) =>
            (await axiosInstance.post(
                `/examinations/schedules/${input.scheduleId}/submission/${input.action}/`,
                actionBody(input.action, input.version, input.text),
            )).data as ApprovalPaper,
        onSettled: () => queryClient.invalidateQueries({ queryKey: ["marks-approval"] }),
    });
};

export const useResponsibilities = (enabled: boolean) =>
    useQuery({
        queryKey: ["marks-approval", "responsibilities"],
        enabled,
        queryFn: async () => {
            const data = (await axiosInstance.get("/examinations/responsibilities/", { params: { active: "true" } })).data;
            return (Array.isArray(data) ? data : data.results) as ExamResponsibility[];
        },
    });

export const useCreateResponsibility = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async (input: Partial<ExamResponsibility>) =>
            (await axiosInstance.post("/examinations/responsibilities/", input)).data as ExamResponsibility,
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["marks-approval", "responsibilities"] });
            toast.success("Assignment added");
        },
        onError: (error: unknown) => {
            const data = (error as { response?: { data?: Record<string, unknown> } })?.response?.data ?? {};
            const first = Object.values(data).flat()[0];
            toast.error(typeof first === "string" ? first : "Could not add the assignment");
        },
    });
};

export const useEndResponsibility = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: async (id: string) => (await axiosInstance.post(`/examinations/responsibilities/${id}/deactivate/`)).data,
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["marks-approval", "responsibilities"] });
            toast.success("Assignment ended");
        },
        onError: () => toast.error("Could not end the assignment"),
    });
};
