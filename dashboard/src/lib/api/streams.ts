import type { Event } from "../types";
import { BASE, seg } from "./http";

/** Server-sent events of one project. Returns a cleanup function; EventSource reconnects by itself. */
export function openEventStream(
  sid: string,
  onEvent: (e: Event) => void,
  onState: (state: "connecting" | "connected" | "retrying") => void,
): () => void {
  onState("connecting");
  const es = new EventSource(`${BASE}/sessions/${seg(sid)}/events`);
  es.onopen = () => onState("connected");
  es.onmessage = (ev) => {
    try {
      onEvent(JSON.parse(ev.data) as Event);
    } catch {
      /* ignore malformed */
    }
  };
  es.onerror = () => onState("retrying");
  return () => es.close();
}

/** Rendered screens of one agent's live terminal. */
export function openLiveTerminal(
  sid: string,
  aid: string,
  onScreen: (screen: string, revision: number) => void,
  onEof: () => void,
): () => void {
  const es = new EventSource(`${BASE}/logs/${seg(sid)}/agents/${seg(aid)}/live`);
  es.onmessage = (ev) => {
    try {
      const m = JSON.parse(ev.data) as { type: string; data?: string; revision?: number };
      if (m.type === "screen" && typeof m.data === "string") onScreen(m.data, m.revision ?? 0);
      else if (m.type === "eof") onEof();
    } catch {
      /* ignore malformed */
    }
  };
  return () => es.close();
}
