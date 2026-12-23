import type { ReactNode } from "react";

const PATHS = {
  check: <path d="M3.5 8.5l3 3 6-7" />,
  cross: <path d="M4 4l8 8M12 4l-8 8" />,
  alert: <path d="M8 2.5l6 11H2zM8 6.5v3M8 11.5v.01" />,
  play: <path d="M5 3.5v9l7-4.5z" />,
  stop: <rect x="4" y="4" width="8" height="8" rx="1" />,
  pause: <path d="M5.5 3.5v9M10.5 3.5v9" />,
  retry: <path d="M13 8a5 5 0 1 1-1.5-3.6M12 2v3h-3" />,
  question: (
    <>
      <circle cx="8" cy="8" r="6" />
      <path d="M6.2 6.3a1.9 1.9 0 1 1 2.6 1.8c-.5.2-.8.6-.8 1.1v.3M8 11.6v.01" />
    </>
  ),
  send: <path d="M2.5 8l11-5-4 11-2-4.5z" />,
  bot: (
    <>
      <rect x="3" y="5" width="10" height="8" rx="2" />
      <path d="M8 2.5V5M6 9h.01M10 9h.01" />
    </>
  ),
  flag: <path d="M4 14V2.5M4 3h8l-1.5 3L12 9H4" />,
  terminal: <path d="M3.5 5l3 3-3 3M8 11.5h4.5" />,
  dot: <circle cx="8" cy="8" r="2" />,
  search: (
    <>
      <circle cx="7" cy="7" r="4.5" />
      <path d="M10.5 10.5L14 14" />
    </>
  ),
  plus: <path d="M8 3v10M3 8h10" />,
  menu: <path d="M2.5 4h11M2.5 8h11M2.5 12h11" />,
  chevron: <path d="M6 4l4 4-4 4" />,
  back: <path d="M10 4L6 8l4 4" />,
  external: <path d="M9 3h4v4M13 3L7.5 8.5M11 9.5V13H3V5h3.5" />,
  download: <path d="M8 2.5v7.5M4.5 7L8 10.5 11.5 7M3 13.5h10" />,
  trash: <path d="M3 4.5h10M6.5 4.5v-2h3v2M4.5 4.5l.7 9h5.6l.7-9" />,
  usage: <path d="M2.5 13.5h11M4.5 11V8M8 11V3M11.5 11V5.5" />,
  archive: <path d="M2.5 3h11v3h-11zM3.5 6v7h9V6M6.5 8.5h3" />,
  code: <path d="M5.5 4.5L2 8l3.5 3.5M10.5 4.5L14 8l-3.5 3.5" />,
  dashboard: (
    <>
      <rect x="2.5" y="2.5" width="4.5" height="6" rx="1" />
      <rect x="9" y="2.5" width="4.5" height="3.5" rx="1" />
      <rect x="2.5" y="10.5" width="4.5" height="3" rx="1" />
      <rect x="9" y="8" width="4.5" height="5.5" rx="1" />
    </>
  ),
  folder: <path d="M2 12.5v-9h4.2l1.5 2H14v7z" />,
  inbox: <path d="M2.5 9.5L4.5 3h7l2 6.5v3.5h-11zM2.5 9.5h3.3a2.2 2.2 0 0 0 4.4 0h3.3" />,
  expand: <path d="M9.5 2.5h4v4M6.5 13.5h-4v-4M13.5 2.5L9 7M2.5 13.5L7 9" />,
  shrink: <path d="M13 7H9V3M3 9h4v4M9 7l4.5-4.5M7 9l-4.5 4.5" />,
  book: <path d="M8 4C6.5 2.8 4.5 2.5 2 2.7v9.6c2.5-.2 4.5.1 6 1.3 1.5-1.2 3.5-1.5 6-1.3V2.7C11.5 2.5 9.5 2.8 8 4zM8 4v9.6" />,
  report: <path d="M4 1.8h5.5L12.5 5v9.2H4zM9.2 1.8V5.2h3.3M6 8h4.5M6 10.8h4.5" />,
  cpu: (
    <>
      <rect x="4" y="4" width="8" height="8" rx="1" />
      <path d="M6.5 1.8V4M9.5 1.8V4M6.5 12v2.2M9.5 12v2.2M1.8 6.5H4M1.8 9.5H4M12 6.5h2.2M12 9.5h2.2" />
    </>
  ),
  prompt: <path d="M2.5 3h11v8H7l-3 2.7V11H2.5zM5 6h6M5 8.3h3.5" />,
  service: (
    <>
      <rect x="2.5" y="2.8" width="11" height="4.4" rx="1" />
      <rect x="2.5" y="8.8" width="11" height="4.4" rx="1" />
      <path d="M5 5h.01M5 11h.01" />
    </>
  ),
  sliders: (
    <>
      <path d="M2.5 4.5h5M11.5 4.5h2M2.5 11.5h2M8.5 11.5h5" />
      <circle cx="9.5" cy="4.5" r="1.7" />
      <circle cx="6.5" cy="11.5" r="1.7" />
    </>
  ),
  checklist: <path d="M2.5 4.2l1.2 1.2 2-2.4M2.5 10.7l1.2 1.2 2-2.4M8 4.5h5.5M8 11h5.5" />,
  sun: (
    <>
      <circle cx="8" cy="8" r="2.8" />
      <path d="M8 1.5v1.6M8 12.9v1.6M1.5 8h1.6M12.9 8h1.6M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1" />
    </>
  ),
  moon: <path d="M13 9.6A5.6 5.6 0 0 1 6.4 3a5.6 5.6 0 1 0 6.6 6.6z" />,
  monitor: <path d="M2 3h12v8H2zM5.5 13.5h5M8 11v2.5" />,
  sidebar: <path d="M2.5 3h11v10h-11zM6.5 3v10" />,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof PATHS;

export function Icon({ name, className = "" }: { name: IconName; className?: string }) {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={`icon ${className}`}
    >
      {PATHS[name]}
    </svg>
  );
}
