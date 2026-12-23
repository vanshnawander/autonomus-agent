import { useRef } from "react";
import { Splitter } from "@/components/Splitter";
import { useSearchParams } from "react-router-dom";
import { Chip, LoadError, PageHeader, Spinner } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useConfirm } from "@/hooks/useConfirm";
import { apiClient } from "@/lib/api";
import type { PromptEntry } from "@/lib/types";
import { PromptEditor } from "./PromptEditor";

const GROUPS: { kind: PromptEntry["kind"]; title: string }[] = [
  { kind: "base", title: "Shared by every agent" },
  { kind: "work", title: "Work stages" },
  { kind: "gate", title: "Quality gates" },
  { kind: "controller", title: "Controller" },
];

/** View, edit and reset the instructions of every role. */
export function PromptsPage() {
  const prompts = useAsync(() => apiClient.listPrompts(), "prompts");
  const confirm = useConfirm();
  const [params, setParams] = useSearchParams();
  const dirty = useRef(false);
  const list = prompts.data ?? [];
  const chosen = list.find((p) => p.role === params.get("role"));
  const current = chosen ?? list[0];

  const select = async (role: string | null) => {
    if (dirty.current) {
      const ok = await confirm({
        title: "Discard your edits?",
        body: `The changes to “${current.title}” haven't been saved.`,
        action: "Discard edits",
        danger: true,
      });
      if (!ok) return;
    }
    dirty.current = false;
    setParams(role ? { role } : {}, { replace: true });
  };

  return (
    <div className="page page-wide">
      <PageHeader title="Prompts" description="The instructions each role starts with. A change applies the next time an agent starts, never to one already running." />
      {prompts.error && <LoadError what="prompts" error={prompts.error} onRetry={prompts.refresh} />}
      {prompts.loading && <Spinner label="Loading prompts…" />}
      {current && (
        <div className={`browser ${chosen ? "has-selection" : ""}`}>
          <nav className="browser-list" aria-label="Prompts">
            {GROUPS.map((g) => (
              <section key={g.kind}>
                <h3>{g.title}</h3>
                <ul>
                  {list
                    .filter((p) => p.kind === g.kind)
                    .map((p) => (
                      <li key={p.role}>
                        <button className="browser-item" aria-current={p === current ? "true" : undefined} onClick={() => p !== chosen && select(p.role)}>
                          <strong>{p.title}</strong>
                          {p.customized && <Chip tone="info">Edited</Chip>}
                        </button>
                      </li>
                    ))}
                </ul>
              </section>
            ))}
          </nav>
          <Splitter name="list" label="Resize the list" />
          <PromptEditor
            key={current.role}
            entry={current}
            onBack={() => select(null)}
            onDirty={(d) => {
              dirty.current = d;
            }}
            onSaved={prompts.refresh}
          />
        </div>
      )}
    </div>
  );
}
