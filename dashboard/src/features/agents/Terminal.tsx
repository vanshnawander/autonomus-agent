import { useEffect, useRef } from "react";

/** Read-only terminal pane. Follows new output while scrolled to the bottom. */
export function Terminal({
  text,
  title,
  live = false,
  follow = true,
  empty = "Nothing recorded.",
}: {
  text: string;
  title: string;
  live?: boolean;
  follow?: boolean;
  empty?: string;
}) {
  const ref = useRef<HTMLPreElement>(null);
  const atBottom = useRef(true);
  useEffect(() => {
    if (follow && atBottom.current && ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [text, follow]);
  return (
    <div className="term">
      <div className="term-bar">
        {live && <span className="chip-dot tone-ok" aria-hidden="true" />}
        {title}
      </div>
      <pre
        ref={ref}
        className={`term-screen ${text ? "" : "is-empty"}`}
        tabIndex={0}
        aria-label={title}
        onScroll={(e) => {
          const el = e.currentTarget;
          atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
        }}
      >
        {text || empty}
      </pre>
    </div>
  );
}
