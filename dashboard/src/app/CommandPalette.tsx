import { useMemo, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Dialog } from "@/components/Dialog";
import { Icon, type IconName } from "@/components/Icon";
import { useAppData } from "@/lib/appContext";
import { RUN_STATUS_LABEL, roleLabel, runStatusOf } from "@/lib/format";
import { NAV } from "./nav";

interface Command {
  id: string;
  group: string;
  label: string;
  detail?: string;
  icon: IconName;
  run: () => void;
}

const LIMIT = 40;

/** Jump to any page, project, agent or action by typing part of its name. */
export function CommandPalette({ onClose, cycleTheme }: { onClose: () => void; cycleTheme: () => void }) {
  const { projects, agents, newProject } = useAppData();
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [cursor, setCursor] = useState(0);

  const commands = useMemo<Command[]>(() => {
    const go = (to: string) => () => navigate(to);
    return [
      { id: "new", group: "Actions", label: "New project", icon: "plus", run: () => newProject() },
      { id: "theme", group: "Actions", label: "Switch theme", detail: "System, light, dark", icon: "sun", run: cycleTheme },
      ...NAV.flatMap((g) =>
        g.items.map((i): Command => ({ id: i.to, group: "Pages", label: i.label, detail: g.title, icon: i.icon, run: go(i.to) })),
      ),
      ...(projects.data ?? []).map((p): Command => ({
        id: `p:${p.session_id}`,
        group: "Projects",
        label: p.session_id,
        detail: RUN_STATUS_LABEL[runStatusOf(p)],
        icon: "folder",
        run: go(`/projects/${p.session_id}`),
      })),
      ...(agents.data ?? [])
        .filter((a) => a.alive || a.kind !== "auxiliary")
        .map((a): Command => ({
          id: `a:${a.session_id}/${a.agent_id}`,
          group: "Agents",
          label: a.agent_id,
          detail: `${roleLabel(a.role)} · ${a.session_id}`,
          icon: "bot",
          run: go(`/projects/${a.session_id}/agents/${a.agent_id}`),
        })),
    ];
  }, [projects.data, agents.data, navigate, newProject, cycleTheme]);

  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const matches = commands
    .filter((c) => {
      const haystack = `${c.label} ${c.detail ?? ""} ${c.group}`.toLowerCase();
      return words.every((w) => haystack.includes(w));
    })
    .slice(0, LIMIT);
  const search: Command | null = text.trim()
    ? {
        id: "search",
        group: "Search",
        label: `Search the web for “${text.trim()}”`,
        icon: "search",
        run: () => navigate(`/search?q=${encodeURIComponent(text.trim())}`),
      }
    : null;
  const items = search ? [...matches, search] : matches;
  const selected = Math.min(cursor, items.length - 1);

  const pick = (command: Command) => {
    onClose();
    command.run();
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const next = (selected + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      setCursor(next);
      document.getElementById(`cmd-${next}`)?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter" && items[selected]) {
      e.preventDefault();
      pick(items[selected]);
    }
  };

  return (
    <Dialog label="Command palette" className="palette" onClose={onClose}>
      <div className="palette-input">
        <Icon name="search" />
        <input
          data-autofocus
          role="combobox"
          aria-expanded="true"
          aria-controls="palette-list"
          aria-activedescendant={items.length ? `cmd-${selected}` : undefined}
          aria-label="Find a page, project, agent or action"
          placeholder="Find a page, project, agent or action"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setCursor(0);
          }}
          onKeyDown={onKeyDown}
        />
        <kbd>Esc</kbd>
      </div>
      <ul id="palette-list" role="listbox" aria-label="Results">
        {items.map((c, i) => (
          <li
            key={c.id}
            id={`cmd-${i}`}
            role="option"
            aria-selected={i === selected}
            onMouseMove={() => setCursor(i)}
            onClick={() => pick(c)}
          >
            <Icon name={c.icon} />
            <span className="palette-label">{c.label}</span>
            {c.detail && <span className="palette-detail">{c.detail}</span>}
            <span className="palette-group">{c.group}</span>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
