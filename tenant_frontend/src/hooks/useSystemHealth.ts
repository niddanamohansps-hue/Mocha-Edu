import { useQuery } from "@tanstack/react-query";
import axiosInstance from "@/lib/axios";
import { SystemHealth } from "@/types/SystemHealth";

/** API timings window: 1 = this clock hour so far (what is happening now), 24 = the last 24 hours. */
export type HealthWindow = 1 | 24;

/** Refreshes every 30 seconds while the page is open (paused when the tab is hidden). */
export const useSystemHealth = (hours: HealthWindow = 24) =>
    useQuery({
        queryKey: ["system-health", hours],
        queryFn: async () => (await axiosInstance.get("/system-health/", { params: { hours } })).data as SystemHealth,
        refetchInterval: 30_000,
        refetchIntervalInBackground: false,
    });
