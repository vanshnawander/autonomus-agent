import { NavLink } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { RUN_STATUS_LABEL, RUN_STATUS_TONE, runStatusOf, type Tone } from "@/lib/format";
import type { SessionSummary } from "@/lib/types";
import { NAV, type BadgeKey } from "./nav";

export type NavBadges = Partial<Record<BadgeKey, { count: number; tone: Tone; label: string }>>;

const RECENT = 6;

/** Grouped navigation plus the most recent projects. */
export function Sidebar({ badges, projects, onNavigate }: { badges: NavBadges; projects: SessionSummary[]; onNavigate: () => void }) {
  return (
    <nav className="sidebar-nav" aria-label="Main">
      {NAV.map((group) => (
        <div key={group.title} className="nav-group">
          <h2>{group.title}</h2>
          <ul>
            {group.items.map((item) => {
              const badge = item.badge ? badges[item.badge] : undefined;
              return (
                <li key={item.to}>
                  <NavLink to={item.to} end={item.to === "/"} className="nav-link" onClick={onNavigate} title={item.label}>
                    <Icon name={item.icon} />
                    <span className="nav-label">{item.label}</span>
                    {badge && badge.count > 0 && (
                      <span className={`nav-badge tone-${badge.tone}`}>
                        {badge.count}
                        <span className="sr-only"> {badge.label}</span>
                      </span>
                    )}
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
      {projects.length > 0 && (
        <div className="nav-group nav-recent">
          <h2>Recent projects</h2>
          <ul>
            {projects.slice(0, RECENT).map((p) => {
              const status = runStatusOf(p);
              return (
                <li key={p.session_id}>
                  <NavLink to={`/projects/${p.session_id}`} className="nav-link" onClick={onNavigate} title={p.goal || p.session_id}>
                    <span className={`status-dot tone-${RUN_STATUS_TONE[status]}`} aria-hidden="true" />
                    <span className="nav-label">{p.session_id}</span>
                    <span className="sr-only">, {RUN_STATUS_LABEL[status]}</span>
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </nav>
  );
}
