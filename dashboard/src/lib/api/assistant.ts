import type { AssistantEvent, AssistantThread } from "../types";
import { api, ApiError, BASE, query, seg, send } from "./http";

export interface Question {
  item: string;
  question: string;
  idea?: number;
  selection?: string;
}

export const assistantApi = {
  assistantThread: (run: string, item: string) => api<AssistantThread>(`/assistant/${seg(run)}/thread${query({ item })}`),
  clearAssistantThread: (run: string, item: string) =>
    api<{ cleared: boolean }>(`/assistant/${seg(run)}/thread${query({ item })}`, { method: "DELETE" }),

  /** Stream one answer; aborting stops the model. */
  askAssistant: async (run: string, question: Question, onEvent: (event: AssistantEvent) => void, signal: AbortSignal) => {
    const res = await fetch(`${BASE}/assistant/${seg(run)}/ask`, {
      ...send("POST", question),
      headers: { "Content-Type": "application/json" },
      signal,
    });
    if (!res.ok || !res.body) {
      const text = await res.text();
      let detail = text;
      try {
        detail = String((JSON.parse(text) as { detail?: unknown }).detail ?? text);
      } catch {
        /* not JSON */
      }
      throw new ApiError(res.status, detail || res.statusText);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let rest = "";
    for (;;) {
      const { done, value } = await reader.read();
      rest += done ? decoder.decode() : decoder.decode(value, { stream: true });
      const lines = rest.split("\n");
      rest = lines.pop() ?? "";
      for (const line of lines) if (line.trim()) onEvent(JSON.parse(line) as AssistantEvent);
      if (done) return;
    }
  },
};
