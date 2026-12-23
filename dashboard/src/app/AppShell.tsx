import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { Icon, type IconName } from "@/components/Icon";
import { NewProjectWizard } from "@/features/new-project/NewProjectWizard";
import { useAllAgents, useAllSessions, usePendingApprovals } from "@/hooks/sessions";
import { useHealth, useSetup } from "@/hooks/system";
import { useTheme, type Theme } from "@/hooks/useTheme";
import { AppContext, type AppData } from "@/lib/appContext";
import { checkRows, requiredFailures } from "@/lib/checks";
import { summarizeControllerError } from "@/lib/format";
import { CommandPalette } from "./CommandPalette";
import { Sidebar, type NavBadges } from "./Sidebar";

const THEME_ICON: Record<Theme, IconName> = { system: "monitor", light: "sun", dark: "moon" };
const COLLAPSE_KEY = "research-control-sidebar";

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === "collapsed";
  } catch {
    return false;
  }
}

/** Header, navigation, shared data and global dialogs around every page. */
export function AppShell() {
  const { health, online, connecting } = useHealth();
  const sessions = useAllSessions();
  const projects = useMemo(() => ({ ...sessions, data: sessions.data && sessions.data.filter((p) => !p.archived) }), [sessions]);
  const archivedProjects = useMemo(() => (sessions.data ?? []).filter((p) => p.archived), [sessions.data]);
  const agents = useAllAgents();
  const { approvals, refresh: refreshApprovals } = usePendingApprovals(projects.data ?? []);
  const setup = useSetup();
  const { theme, next, cycle } = useTheme();
  const [wizard, setWizard] = useState<{ presetId?: string } | null>(null);
  const [palette, setPalette] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const main = useRef<HTMLElement>(null);
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const newProject = useCallback((presetId?: string) => setWizard({ presetId }), []);
  const refreshProjects = sessions.refresh;
  const refreshAgents = agents.refresh;
  const refreshWork = useCallback(() => {
    refreshProjects();
    refreshAgents();
    refreshApprovals();
  }, [refreshProjects, refreshAgents, refreshApprovals]);

  const questions = useMemo(() => {
    const asked = new Set(approvals.map((a) => `${a.session_id}/${a.agent_id}`));
    return (agents.data ?? []).filter((a) => a.attention && !asked.has(`${a.session_id}/${a.agent_id}`));
  }, [agents.data, approvals]);
  const waiting = approvals.length + questions.length;
  const failures = requiredFailures(checkRows(setup.preflight, setup.clis.defaultCli)).length;
  const badges: NavBadges = {
    approvals: { count: waiting, tone: "warn", label: "waiting for you" },
    agents: { count: (agents.data ?? []).filter((a) => a.alive).length, tone: "info", label: "running" },
    setup: { count: failures, tone: "bad", label: "problems" },
  };

  useEffect(() => {
    document.title = waiting ? `(${waiting}) Research Control` : "Research Control";
  }, [waiting]);

  useEffect(() => {
    main.current?.scrollTo(0, 0);
  }, [pathname]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((open) => !open);
      } else if (e.key === "Escape") {
        setDrawer(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const toggleCollapsed = () => {
    setCollapsed(!collapsed);
    try {
      localStorage.setItem(COLLAPSE_KEY, collapsed ? "open" : "collapsed");
    } catch {
      /* storage unavailable: the choice lasts for this visit */
    }
  };

  const controllerError = health?.controller_error;
  const status = connecting
    ? { tone: "muted", text: "Connecting", title: "Waiting for the orchestrator" }
    : !online
      ? { tone: "bad", text: "Offline", title: "Can't reach the orchestrator" }
      : controllerError
        ? { tone: "warn", text: "Controller error", title: summarizeControllerError(controllerError) }
        : { tone: "ok", text: "Online", title: `Controller model: ${health?.llm_model ?? "unknown"}` };

  const data: AppData = { health, online, connecting, projects, archivedProjects, agents, approvals, questions, setup, refreshWork, newProject };

  return (
    <AppContext.Provider value={data}>
      <div className={`shell ${collapsed ? "is-collapsed" : ""} ${drawer ? "is-drawer-open" : ""}`}>
        <button className="skip-link" onClick={() => main.current?.focus()}>
          Skip to content
        </button>
        <header className="topbar">
          <button
            className="btn btn-ghost btn-icon only-narrow"
            onClick={() => setDrawer(!drawer)}
            aria-label={drawer ? "Close navigation" : "Open navigation"}
            aria-expanded={drawer}
          >
            <Icon name="menu" />
          </button>
          <Link to="/" className="brand">
            <span className="brand-mark" aria-hidden="true">
              <Icon name="flag" />
            </span>
            <span className="brand-name">Research Control</span>
          </Link>
          <button className="palette-trigger" onClick={() => setPalette(true)} aria-label="Find a page, project, agent or action">
            <Icon name="search" />
            <span>Find anything</span>
            <kbd>Ctrl K</kbd>
          </button>
          <Link to="/services" className={`status-pill tone-${status.tone}`} title={status.title} role="status">
            <span className="chip-dot" aria-hidden="true" />
            <span>{status.text}</span>
          </Link>
          <button className="btn btn-ghost btn-icon" onClick={cycle} aria-label={`Theme: ${theme}. Switch to ${next}`} title={`Theme: ${theme}`}>
            <Icon name={THEME_ICON[theme]} />
          </button>
          <button className="btn btn-primary new-project" aria-label="New project" onClick={() => newProject()}>
            <Icon name="plus" />
            <span>New project</span>
          </button>
        </header>

        <aside className="sidebar">
          <Sidebar badges={badges} projects={projects.data ?? []} onNavigate={() => setDrawer(false)} />
          <button
            className="sidebar-toggle only-wide"
            onClick={toggleCollapsed}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
          >
            <Icon name="sidebar" />
            <span className="nav-label">Collapse</span>
          </button>
          {health?.version && (
            <a className="app-version nav-label" href="https://vanshnawander.github.io/autonomus-agent/latest/releases/" target="_blank" rel="noreferrer">
              Version {health.version}
            </a>
          )}
        </aside>
        {drawer && <button className="scrim" onClick={() => setDrawer(false)} aria-label="Close navigation" />}

        <main className="main" id="main" ref={main} tabIndex={-1}>
          <Outlet />
        </main>
      </div>
      {palette && <CommandPalette onClose={() => setPalette(false)} cycleTheme={cycle} />}
      {wizard && (
        <NewProjectWizard
          initialPresetId={wizard.presetId}
          onClose={() => setWizard(null)}
          onCreated={(sid) => {
            setWizard(null);
            refreshWork();
            navigate(`/projects/${sid}`);
          }}
        />
      )}
    </AppContext.Provider>
  );
}
