// What the agent printed: the output log and the recorded screens.
import { useState } from "react";
import { Empty, LoadError, Spinner } from "@/components/ui";
import { useAgentRaw, useAgentScreens } from "@/hooks/agentLogs";
import { fmtBytes, fmtDateTime, stripAnsi } from "@/lib/format";
import { Terminal } from "./Terminal";

export function OutputTab({ sid, aid, attemptId }: { sid: string; aid: string; attemptId?: string }) {
  const [size, setSize] = useState(65536);
  const raw = useAgentRaw(sid, aid, attemptId, size);
  if (raw.error) return <LoadError what="the output log" error={raw.error} onRetry={raw.refresh} />;
  if (!raw.data) return <Spinner label="Loading output…" />;
  return (
    <div className="stack">
      <div className="toolbar">
        <span className="muted small">
          Showing the last {fmtBytes(Math.min(size, raw.data.size_bytes))} of {fmtBytes(raw.data.size_bytes)} (terminal
          colour codes removed).
        </span>
        {raw.data.size_bytes > size && (
          <button className="btn btn-sm" onClick={() => setSize((s) => s * 4)}>
            Load more
          </button>
        )}
        <button className="btn btn-sm btn-ghost" onClick={raw.refresh}>
          Refresh
        </button>
      </div>
      <Terminal text={stripAnsi(raw.data.content)} title={`${aid} output log`} />
    </div>
  );
}

export function ReplayTab({ sid, aid, attemptId }: { sid: string; aid: string; attemptId?: string }) {
  const screens = useAgentScreens(sid, aid, 100, attemptId);
  const list = screens.data ?? [];
  const [pos, setPos] = useState<number | null>(null);
  if (screens.error) return <LoadError what="recorded screens" error={screens.error} onRetry={screens.refresh} />;
  if (!screens.data) return <Spinner label="Loading screens…" />;
  if (!list.length) return <Empty title="No screens were recorded for this attempt" />;
  const idx = Math.min(pos ?? list.length - 1, list.length - 1);
  const snap = list[idx];
  return (
    <div className="stack">
      <div className="toolbar replay-bar">
        <button className="btn btn-sm" onClick={() => setPos(Math.max(0, idx - 1))} disabled={idx === 0}>
          ← Older
        </button>
        <label className="replay-slider">
          <span className="sr-only">Screen number</span>
          <input type="range" min={0} max={list.length - 1} value={idx} onChange={(e) => setPos(Number(e.target.value))} />
        </label>
        <button className="btn btn-sm" onClick={() => setPos(Math.min(list.length - 1, idx + 1))} disabled={idx === list.length - 1}>
          Newer →
        </button>
        <span className="muted small">
          Screen {idx + 1} of {list.length}
          {snap.timestamp ? ` · ${fmtDateTime(snap.timestamp)}` : ""}
        </span>
      </div>
      <Terminal text={stripAnsi(snap.screen ?? "")} title={`${aid} screen`} follow={false} />
    </div>
  );
}
