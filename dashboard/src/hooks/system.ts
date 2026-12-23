import { apiClient } from "@/lib/api";
import { resolveClis } from "@/lib/clis";
import { useAsync } from "./useAsync";

export function useHealth() {
  const { data, error, loading } = useAsync(() => apiClient.health(), "health", 5000);
  return { health: data, online: !error && !loading, connecting: loading };
}

/** Preflight checks and installed agent CLIs, polled once for the whole app. */
export function useSetup() {
  const preflight = useAsync(() => apiClient.preflight(), "preflight", 60000);
  const clis = useAsync(() => apiClient.agentClis(), "agent-clis", 60000);
  return {
    preflight: preflight.data,
    error: preflight.error,
    clis: resolveClis(clis.data, preflight.data),
    refresh: () => {
      preflight.refresh();
      clis.refresh();
    },
  };
}
export type Setup = ReturnType<typeof useSetup>;
