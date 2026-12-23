import type { IconName } from "@/components/Icon";

export type BadgeKey = "approvals" | "agents" | "setup";

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  badge?: BadgeKey;
}

/** The whole information architecture; sidebar, palette and routes follow it. */
export const NAV: { title: string; items: NavItem[] }[] = [
  {
    title: "Work",
    items: [
      { to: "/", label: "Dashboard", icon: "dashboard" },
      { to: "/projects", label: "Projects", icon: "folder" },
      { to: "/approvals", label: "Approvals", icon: "inbox", badge: "approvals" },
      { to: "/agents", label: "Agents", icon: "bot", badge: "agents" },
    ],
  },
  {
    title: "Knowledge",
    items: [
      { to: "/library", label: "Library", icon: "book" },
      { to: "/reports", label: "Reports", icon: "report" },
      { to: "/search", label: "Search", icon: "search" },
    ],
  },
  {
    title: "Administration",
    items: [
      { to: "/compute", label: "Compute", icon: "cpu" },
      { to: "/usage", label: "Usage", icon: "usage" },
      { to: "/prompts", label: "Prompts", icon: "prompt" },
      { to: "/services", label: "Services", icon: "service" },
      { to: "/settings", label: "Settings", icon: "sliders" },
      { to: "/setup", label: "Setup", icon: "checklist", badge: "setup" },
    ],
  },
];
