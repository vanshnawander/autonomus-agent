import { Link } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Chip } from "@/components/ui";
import { fmtRelative, roleLabel } from "@/lib/format";
import type { ReportEntry } from "@/lib/types";
import { buildBadge, KIND_LABEL, reportKey, reportLink } from "./reportMeta";

/** Compact linked list of reports. */
export function RecentReports({ reports, showProject = false }: { reports: ReportEntry[]; showProject?: boolean }) {
  return (
    <ul className="row-list">
      {reports.map((r) => {
        const badge = buildBadge(r);
        return (
          <li key={reportKey(r)}>
            <Link to={reportLink(r)} className="row-link">
              <Icon name="report" />
              <span className="row-main">
                <strong>{r.title}</strong>
                <span>
                  {KIND_LABEL[r.kind]}
                  {r.stage ? ` · ${roleLabel(r.stage)}` : ""}
                  {showProject ? ` · ${r.run}` : ""}
                </span>
              </span>
              {badge && <Chip tone={badge.tone}>{badge.label}</Chip>}
              <time>{fmtRelative(r.updated_at)}</time>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
