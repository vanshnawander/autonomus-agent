import { Chip } from "@/components/ui";
import type { AgentCliInfo } from "@/lib/types";

/** One agent CLI. A radio option when `onSelect` is given, otherwise a plain card. */
export function CliCard({
  cli,
  isDefault,
  selected = false,
  onSelect,
}: {
  cli: AgentCliInfo;
  isDefault: boolean;
  selected?: boolean;
  onSelect?: () => void;
}) {
  const features = [
    cli.capabilities.resume && "resumes after a restart",
    cli.capabilities.model_selection && "model can be chosen",
    cli.capabilities.trace_export && "keeps full transcripts",
  ].filter(Boolean);
  const body = (
    <>
      <span className="cli-card-head">
        <strong>{cli.display_name}</strong>
        {isDefault && <Chip tone="info">Default</Chip>}
        <Chip tone={cli.installed ? "ok" : "muted"}>{cli.installed ? "Installed" : "Not installed"}</Chip>
      </span>
      <span className="muted small">
        <code>{cli.command}</code>, {cli.default_model ? `model ${cli.default_model}` : "its own default model"}
      </span>
      {features.length > 0 && <span className="muted small">{features.join(" · ")}</span>}
    </>
  );
  if (!onSelect) return <div className="cli-card">{body}</div>;
  return (
    <label className="cli-card is-selectable">
      <input type="radio" name="default-cli" className="sr-only" checked={selected} disabled={!cli.installed} onChange={onSelect} />
      {body}
    </label>
  );
}
