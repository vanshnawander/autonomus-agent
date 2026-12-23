import { useEffect, useState } from "react";
import { openEventStream, openLiveTerminal } from "@/lib/api";
import type { Event } from "@/lib/types";

const MAX_EVENTS = 600;
const MAX_TERMINAL_EVENTS = 150;

/** Keeps the newest events, dropping noisy terminal_output first so the
 * meaningful lifecycle events survive long runs. */
function trimEvents(events: Event[]): Event[] {
  if (events.length <= MAX_EVENTS) return events;
  let terminal = events.reduce((n, e) => n + (e.type === "terminal_output" ? 1 : 0), 0);
  let excess = events.length - MAX_EVENTS;
  const out: Event[] = [];
  for (const e of events) {
    if (excess > 0 && e.type === "terminal_output" && terminal > MAX_TERMINAL_EVENTS) {
      terminal -= 1;
      excess -= 1;
      continue;
    }
    out.push(e);
  }
  return out.length > MAX_EVENTS ? out.slice(-MAX_EVENTS) : out;
}

/** Subscribes to the session SSE event stream; returns the accumulated events. */
export function useSessionEvents(sid: string) {
  // Events are stored with the sid they belong to so switching sessions never
  // shows the previous session's events (no reset needed inside the effect).
  const [state, setState] = useState<{ sid: string | null; events: Event[] }>({ sid: null, events: [] });
  const [connection, setConnection] = useState<"connecting" | "connected" | "retrying">("connecting");
  useEffect(() => {
    const seen = new Set<string>();
    let buffer: Event[] = [];
    let timer: ReturnType<typeof setTimeout> | null = null;
    // Batch bursts (the server replays history on connect) into one render.
    const flush = () => {
      timer = null;
      const batch = buffer;
      buffer = [];
      setState((prev) => ({
        sid,
        events: trimEvents(prev.sid === sid ? [...prev.events, ...batch] : batch),
      }));
    };
    const close = openEventStream(sid, (e) => {
      if (e.event_id && seen.has(e.event_id)) return;
      if (e.event_id) {
        seen.add(e.event_id);
        if (seen.size > 4000) seen.delete(seen.values().next().value!);
      }
      buffer.push(e);
      if (!timer) timer = setTimeout(flush, 150);
    }, setConnection);
    return () => {
      if (timer) clearTimeout(timer);
      close();
    };
  }, [sid]);
  return { events: state.sid === sid ? state.events : [], connection };
}

/** Latest rendered screen of one agent's live terminal ("" until the first frame). */
export function useLiveTerminal(sid: string, aid: string, active: boolean) {
  const key = `${sid}/${aid}`;
  const [state, setState] = useState<{ key: string; screen: string } | null>(null);
  useEffect(() => {
    if (!active) return;
    let lastRevision = -1;
    const close = openLiveTerminal(
      sid,
      aid,
      (screen, revision) => {
        if (revision <= lastRevision) return;
        lastRevision = revision;
        setState({ key: `${sid}/${aid}`, screen });
      },
      () => close(),
    );
    return close;
  }, [sid, aid, active]);
  return state?.key === key ? state.screen : "";
}
