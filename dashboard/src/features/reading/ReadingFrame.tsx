import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "@/components/Icon";
import { Splitter } from "@/components/Splitter";
import { AssistantPanel } from "./AssistantPanel";
import type { RenderText } from "./linkText";

const MAX_SELECTION = 6000;

/** A list-and-reader pair with full-screen focus mode and the assistant beside it.
 *
 * Toggling only changes classes, so an open PDF keeps its place. */
export function ReadingFrame({
  run,
  item,
  idea,
  renderText,
  bar,
  children,
}: {
  run: string;
  /** What the assistant reads: "paper:<id>", "idea:<rank>" or "file:<path>"; null turns it off. */
  item: string | null;
  idea?: number;
  renderText: RenderText;
  /** Left side of the bar, such as stage navigation. */
  bar?: ReactNode;
  children: ReactNode;
}) {
  const [focus, setFocus] = useState(false);
  const [listHidden, setListHidden] = useState(false);
  const [asking, setAsking] = useState(false);
  const [selected, setSelected] = useState<{ item: string | null; text: string } | null>(null);
  const frame = useRef<HTMLDivElement>(null);
  const main = useRef<HTMLDivElement>(null);
  const selection = selected?.item === item ? selected.text : null;

  const leave = useCallback(() => {
    setFocus(false);
    setListHidden(false);
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
  }, []);

  const enter = () => {
    setFocus(true);
    setListHidden(true);
    // Without permission the frame still fills the browser window.
    void frame.current?.requestFullscreen?.().catch(() => undefined);
  };

  useEffect(() => {
    if (!focus) return;
    // The browser handles Esc itself in real full screen and reports it here.
    const onChange = () => !document.fullscreenElement && leave();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && !document.fullscreenElement && leave();
    document.addEventListener("fullscreenchange", onChange);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("fullscreenchange", onChange);
      window.removeEventListener("keydown", onKey);
    };
  }, [focus, leave]);

  useEffect(() => {
    // Clicking into the question box empties the selection, so only a new
    // passage replaces the old one.
    const onSelect = () => {
      const current = document.getSelection();
      const text = current?.toString().trim() ?? "";
      if (text.length < 3 || !main.current?.contains(current?.anchorNode ?? null)) return;
      if ((current!.anchorNode as Node).parentElement?.closest(".assistant, .browser-list")) return;
      setSelected({ item, text: text.slice(0, MAX_SELECTION) });
    };
    document.addEventListener("selectionchange", onSelect);
    return () => document.removeEventListener("selectionchange", onSelect);
  }, [item]);

  const clearSelection = useCallback(() => setSelected(null), []);
  const open = asking && item !== null;

  return (
    <div className={`reading-frame ${focus ? "is-focus" : ""} ${listHidden ? "is-listless" : ""} ${open ? "is-asking" : ""}`} ref={frame}>
      <div className="reading-bar">
        <div className="reading-bar-main">{bar}</div>
        <button className="btn btn-sm only-wide" aria-pressed={!listHidden} onClick={() => setListHidden(!listHidden)}>
          <Icon name="sidebar" /> {listHidden ? "Show list" : "Hide list"}
        </button>
        <button className={`btn btn-sm ${open ? "" : "btn-primary"}`} disabled={!item} aria-pressed={open} onClick={() => setAsking(!asking)}>
          <Icon name="question" /> {open ? "Hide assistant" : "Ask assistant"}
        </button>
        <button className="btn btn-sm" aria-pressed={focus} onClick={focus ? leave : enter}>
          <Icon name={focus ? "shrink" : "expand"} /> {focus ? "Exit focus" : "Focus"}
        </button>
      </div>
      <div className="reading-main" ref={main}>
        {children}
        {open && <Splitter name="assistant" label="Resize the assistant" from="end" />}
        {open && (
          <AssistantPanel
            key={item}
            run={run}
            item={item}
            idea={idea}
            selection={selection}
            onClearSelection={clearSelection}
            renderText={renderText}
            onClose={() => setAsking(false)}
          />
        )}
      </div>
    </div>
  );
}
