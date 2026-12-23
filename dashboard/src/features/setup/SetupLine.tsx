import { Link } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Notice } from "@/components/ui";
import { useAppData } from "@/lib/appContext";
import { checkRows, requiredFailures } from "@/lib/checks";
import { cliLabel } from "@/lib/format";

/** One quiet line while setup is fine; a notice listing fixes when it isn't. */
export function SetupLine() {
  const { setup, online } = useAppData();
  const { preflight, clis } = setup;
  if (!online || !preflight) return null;
  const failures = requiredFailures(checkRows(preflight, clis.defaultCli));
  if (!failures.length) {
    return (
      <Link to="/setup" className="setup-line">
        <Icon name="check" /> Ready to start projects with {cliLabel(clis.defaultCli)}
      </Link>
    );
  }
  return (
    <Notice
      tone="bad"
      title={failures.length === 1 ? "One thing to fix before starting a project" : `${failures.length} things to fix before starting a project`}
      action={
        <Link className="btn btn-sm" to="/setup">
          Open setup
        </Link>
      }
    >
      <ul>
        {failures.map((f) => (
          <li key={f.name}>
            <strong>{f.label}:</strong> {f.hint}
          </li>
        ))}
      </ul>
    </Notice>
  );
}
