import { useState } from "react";
import { ActionMessage, Chip, LoadError, Notice, PageHeader, Panel, Spinner } from "@/components/ui";
import { useAction } from "@/hooks/useAction";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import { useAppData } from "@/lib/appContext";
import type { SettingEntry, SettingValue } from "@/lib/types";
import { SettingField } from "./SettingField";

type Draft = Record<string, SettingValue | null>;

export function SettingsPage() {
  const settings = useAsync(() => apiClient.getSettings(), "settings");
  const { setup } = useAppData();
  const [draft, setDraft] = useState<Draft>({});
  const { busy, message, run } = useAction();
  const changed = Object.keys(draft).length;

  const edit = (entry: SettingEntry, value: SettingValue | null) =>
    setDraft((prev) => {
      const next = { ...prev, [entry.key]: value };
      const unchanged = value === null ? entry.source !== "override" : value === entry.value;
      if (unchanged) delete next[entry.key];
      return next;
    });

  const save = async () => {
    const entries = settings.data?.groups.flatMap((g) => g.settings) ?? [];
    const restart = entries.some((s) => s.key in draft && s.restart_required);
    const ok = await run(
      "save",
      () => apiClient.putSettings(draft),
      restart ? "Saved. Restart the orchestrator to apply the settings marked “needs restart”." : "Saved.",
    );
    if (!ok) return;
    setDraft({});
    settings.refresh();
    setup.refresh();
  };

  return (
    <div className="page page-narrow">
      <PageHeader title="Settings" description="Runtime settings of the orchestrator. Saved values override the environment and .env." />
      {settings.error && <LoadError what="settings" error={settings.error} onRetry={settings.refresh} />}
      {settings.loading && <Spinner label="Loading settings…" />}
      {settings.data && (
        <>
          <Notice tone="info" title="High-risk actions always wait for a person">
            Deleting data, pushing, publishing, deploying and touching secrets need your approval in every mode. That rule is built in and
            can't be switched off here.
          </Notice>
          {settings.data.groups.map((group) => (
            <Panel key={group.id} title={group.title} subtitle={group.description}>
              <div className="settings">
                {group.settings.map((s) => (
                  <SettingField key={s.key} entry={s} draft={draft[s.key]} onChange={(v) => edit(s, v)} />
                ))}
              </div>
            </Panel>
          ))}
          <Panel title="Keys and passwords" subtitle="Only their presence is shown. Set them in .env on the server, then restart it.">
            <dl className="facts">
              {settings.data.secrets.map((s) => (
                <div key={s.key} className="facts-row">
                  <dt>
                    {s.label}
                    <code>{s.key}</code>
                  </dt>
                  <dd>
                    <Chip tone={s.configured ? "ok" : "muted"}>{s.configured ? "Configured" : "Not configured"}</Chip>
                    {s.help && <span className="muted small">{s.help}</span>}
                  </dd>
                </div>
              ))}
            </dl>
          </Panel>
          <ActionMessage message={message} />
          {changed > 0 && (
            <div className="save-bar" role="region" aria-label="Unsaved changes">
              <span>
                {changed} unsaved {changed === 1 ? "change" : "changes"}
              </span>
              <button className="btn" onClick={() => setDraft({})} disabled={!!busy}>
                Discard
              </button>
              <button className="btn btn-primary" onClick={save} disabled={!!busy}>
                {busy ? "Saving…" : "Save changes"}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
