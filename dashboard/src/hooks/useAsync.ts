import { useCallback, useEffect, useRef, useState } from "react";
import { errorMessage } from "@/lib/api";

export interface AsyncState<T> {
  data: T | null;
  error: string | null;
  /** True until the first answer for the current key arrives. */
  loading: boolean;
  refresh: () => void;
}

/** Fetch (and optionally poll) a resource.
 *
 * `key` identifies the resource: when it changes, old data is dropped so one
 * project never shows another's content. The next poll is scheduled only after
 * the previous one finished, so a slow server is never flooded, and polling
 * pauses while the browser tab is hidden. */
export function useAsync<T>(fetcher: () => Promise<T>, key: string, intervalMs?: number): AsyncState<T> {
  const [state, setState] = useState<{ key: string; data: T | null; error: string | null } | null>(null);
  const [nonce, setNonce] = useState(0);
  const latest = useRef(fetcher);
  useEffect(() => {
    latest.current = fetcher;
  });

  useEffect(() => {
    let active = true;
    let busy = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = async () => {
      if (busy) return;
      busy = true;
      try {
        const data = await latest.current();
        if (active) setState({ key, data, error: null });
      } catch (e) {
        const error = errorMessage(e);
        if (active) setState((prev) => ({ key, data: prev?.key === key ? prev.data : null, error }));
      }
      busy = false;
      if (active && intervalMs && !document.hidden) timer = setTimeout(run, intervalMs);
    };
    const onVisible = () => {
      if (document.hidden || !intervalMs) return;
      clearTimeout(timer);
      void run();
    };
    void run();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      active = false;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [key, intervalMs, nonce]);

  const refresh = useCallback(() => setNonce((n) => n + 1), []);
  const current = state?.key === key ? state : null;
  return { data: current?.data ?? null, error: current?.error ?? null, loading: current === null, refresh };
}
