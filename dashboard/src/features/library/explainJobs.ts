import { useSyncExternalStore } from "react";
import { apiClient, errorMessage } from "@/lib/api";

/** Explanations being written. They live outside the page, so opening another
 * view or paper does not stop one. */
export interface Job {
  text: string;
  running: boolean;
  error: string | null;
}

const jobs = new Map<string, Job>();
const listeners = new Set<() => void>();

function update(key: string, job: Job) {
  jobs.set(key, job);
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export function useExplainJob(key: string): Job | undefined {
  return useSyncExternalStore(subscribe, () => jobs.get(key));
}

export const jobKey = (run: string, item: string) => `${run}/${item}`;

export async function startExplanation(run: string, item: string): Promise<void> {
  const key = jobKey(run, item);
  if (jobs.get(key)?.running) return;
  let text = "";
  let error: string | null = null;
  let complete = false;
  update(key, { text, running: true, error });
  try {
    await apiClient.explainPaper(run, item, (event) => {
      if ("delta" in event) update(key, { text: (text += event.delta), running: true, error: null });
      else if ("error" in event) error = event.error;
      else if ("done" in event) complete = true;
    });
  } catch (e) {
    error = errorMessage(e);
  }
  if (!complete) error ??= "The explanation stopped early. Try again.";
  update(key, { text, running: false, error });
}
