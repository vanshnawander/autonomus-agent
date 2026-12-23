import { useCallback, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

const STEP = 2;

function stored(key: string): number | null {
  try {
    const value = Number(localStorage.getItem(key));
    return Number.isFinite(value) && value > 0 ? value : null;
  } catch {
    return null;
  }
}

/** A draggable divider inside a positioned parent.
 *
 * It sets `--split-<name>` on the parent to the pane's share in percent and
 * remembers it. The stylesheet uses that for the pane and for the divider, and
 * supplies the default. A divider wider than tall resizes heights. */
export function Splitter({ name, label, from = "start" }: { name: string; label: string; from?: "start" | "end" }) {
  const handle = useRef<HTMLDivElement>(null);
  const key = `split:${name}`;
  const [size, setSize] = useState(() => stored(key));
  const latest = useRef(size);

  const apply = useCallback(
    (value: number | null) => {
      latest.current = value;
      const parent = handle.current?.parentElement;
      if (value === null) parent?.style.removeProperty(`--split-${name}`);
      else parent?.style.setProperty(`--split-${name}`, `${value}%`);
    },
    [name],
  );

  const save = (value: number | null) => {
    apply(value);
    setSize(value);
    try {
      if (value === null) localStorage.removeItem(key);
      else localStorage.setItem(key, String(value));
    } catch {
      /* private mode: the size lasts until the page closes */
    }
  };

  // eslint-disable-next-line react-hooks/exhaustive-deps -- only when it appears
  useLayoutEffect(() => apply(latest.current), []);

  /** Where the divider stands now, in percent of the parent. */
  const measure = (point?: { x: number; y: number }) => {
    const own = handle.current!.getBoundingClientRect();
    const box = handle.current!.parentElement!.getBoundingClientRect();
    const across = own.height >= own.width;
    const at = across ? (point?.x ?? own.x + own.width / 2) - box.x : (point?.y ?? own.y + own.height / 2) - box.y;
    const share = (at / (across ? box.width : box.height)) * 100;
    return Math.round(Math.min(90, Math.max(10, from === "start" ? share : 100 - share)) * 10) / 10;
  };

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    // A PDF viewer under the pointer would otherwise swallow the movement.
    document.body.classList.add("is-resizing");
  };
  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (e.currentTarget.hasPointerCapture(e.pointerId)) apply(measure({ x: e.clientX, y: e.clientY }));
  };
  const onDone = () => {
    if (!document.body.classList.contains("is-resizing")) return;
    document.body.classList.remove("is-resizing");
    // The stylesheet has its own limits, so keep what is really shown.
    save(measure());
  };
  const onKeyDown = (e: KeyboardEvent) => {
    const grow = from === "start" ? 1 : -1;
    const step = { ArrowLeft: -STEP, ArrowUp: -STEP, ArrowRight: STEP, ArrowDown: STEP }[e.key];
    if (step) save(Math.min(90, Math.max(10, measure() + step * grow)));
    else if (e.key === "Home") save(null);
    else return;
    e.preventDefault();
  };

  return (
    <div
      ref={handle}
      className={`splitter splitter-${name}`}
      role="separator"
      tabIndex={0}
      aria-label={label}
      aria-valuemin={10}
      aria-valuemax={90}
      aria-valuenow={size === null ? undefined : Math.round(size)}
      title="Drag to resize. Double-click to reset."
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onDone}
      onPointerCancel={onDone}
      onLostPointerCapture={onDone}
      onDoubleClick={() => save(null)}
      onKeyDown={onKeyDown}
    />
  );
}
