import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";

export function useAllReports() {
  return useAsync(() => apiClient.listReports(), "reports", 20000);
}

export function useProjectReports(sid: string) {
  return useAsync(() => apiClient.listSessionReports(sid), `reports:${sid}`, 10000);
}

export function useProjectHypotheses(sid: string) {
  return useAsync(() => apiClient.listHypotheses(sid), `hypotheses:${sid}`, 20000);
}
