import { useCallback, useState } from "react";
import { errorMessage } from "@/lib/api";

/** Run one server action at a time and keep its outcome for display. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ tone: "ok" | "bad"; text: string } | null>(null);
  const run = useCallback(async (name: string, action: () => Promise<unknown>, success?: string): Promise<boolean> => {
    setBusy(name);
    setMessage(null);
    try {
      await action();
      if (success) setMessage({ tone: "ok", text: success });
      return true;
    } catch (e) {
      setMessage({ tone: "bad", text: errorMessage(e) });
      return false;
    } finally {
      setBusy(null);
    }
  }, []);
  const clear = useCallback(() => setMessage(null), []);
  return { busy, message, run, clear };
}
