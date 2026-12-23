import type { SettingEntry, SettingValue } from "@/lib/types";

const SOURCE = { override: "Set here", env: "From .env", default: "Default" };

/** One setting. `draft` is undefined when unedited and null when it will be reset. */
export function SettingField({
  entry,
  draft,
  onChange,
}: {
  entry: SettingEntry;
  draft: SettingValue | null | undefined;
  onChange: (value: SettingValue | null) => void;
}) {
  const resetting = draft === null;
  const value = draft ?? (resetting ? entry.default : entry.value);
  const id = `setting-${entry.key}`;
  const shared = { id, "aria-describedby": `${id}-help` };
  return (
    <div className={`setting ${draft !== undefined ? "is-edited" : ""}`}>
      <div className="setting-text">
        <label htmlFor={id}>{entry.label}</label>
        <p id={`${id}-help`}>{entry.help}</p>
        <p className="setting-meta">
          <code>{entry.key}</code>
          <span>{resetting ? "Will be reset" : draft !== undefined ? "Edited" : SOURCE[entry.source]}</span>
          {entry.restart_required && <span>needs restart</span>}
          {entry.source === "override" && !resetting && (
            <button className="link-btn" onClick={() => onChange(null)}>
              Reset
            </button>
          )}
        </p>
      </div>
      <div className="setting-control">
        {entry.type === "boolean" ? (
          <input type="checkbox" role="switch" className="switch" {...shared} checked={value === true} onChange={(e) => onChange(e.target.checked)} />
        ) : entry.type === "select" ? (
          <select {...shared} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>
            {(entry.options ?? []).map((o) => (
              <option key={o} value={o}>
                {o || "Automatic"}
              </option>
            ))}
          </select>
        ) : entry.type === "number" ? (
          <input
            type="number"
            step="any"
            {...shared}
            value={typeof value === "number" ? value : ""}
            placeholder={String(entry.default ?? "")}
            onChange={(e) => onChange(e.target.value === "" ? null : e.target.valueAsNumber)}
          />
        ) : (
          <input type="text" {...shared} value={String(value ?? "")} placeholder={String(entry.default || "Not set")} onChange={(e) => onChange(e.target.value)} />
        )}
      </div>
    </div>
  );
}
