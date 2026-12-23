import { Icon } from "@/components/Icon";
import { Chip, LoadError, Spinner } from "@/components/ui";
import { useAppData } from "@/lib/appContext";
import { checkRows, requiredFailures } from "@/lib/checks";

/** Readiness checks, problems first, each with its fix. */
export function SetupChecklist({ defaultCli, onlyProblems = false }: { defaultCli: string; onlyProblems?: boolean }) {
  const { setup } = useAppData();
  if (setup.error && !setup.preflight) return <LoadError what="setup checks" error={setup.error} onRetry={setup.refresh} />;
  if (!setup.preflight) return <Spinner label="Checking setup…" />;
  const rows = checkRows(setup.preflight, defaultCli);
  const failed = requiredFailures(rows);
  const visible = onlyProblems ? failed : [...failed, ...rows.filter((r) => !failed.includes(r))];
  if (!visible.length) {
    return (
      <p className="inline-ok">
        <Icon name="check" /> Everything a project needs is ready.
      </p>
    );
  }
  return (
    <ul className="checks">
      {visible.map((r) => (
        <li key={r.name} className={r.ok ? "tone-ok" : r.optional ? "tone-muted" : "tone-bad"}>
          <Icon name={r.ok ? "check" : r.optional ? "dot" : "cross"} />
          <div>
            <strong>{r.label}</strong>
            {!r.ok && !r.optional && <p>{r.hint}</p>}
          </div>
          {r.optional && !r.ok && <Chip>Optional</Chip>}
          <code>{r.detail}</code>
        </li>
      ))}
    </ul>
  );
}
