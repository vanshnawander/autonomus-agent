import type { Column } from "@/components/DataTable";
import { fmtTokens, tokensIn } from "@/lib/format";
import type { TokenCounts } from "@/lib/types";

const exact = (n: number) => n.toLocaleString();

/** The same five token columns wherever usage is listed. */
export function tokenColumns<T>(counts: (row: T) => TokenCounts): Column<T>[] {
  const column = (id: string, header: string, value: (c: TokenCounts) => number): Column<T> => ({
    id,
    header,
    className: "cell-number",
    sort: (row) => value(counts(row)),
    cell: (row) => <span title={exact(value(counts(row)))}>{fmtTokens(value(counts(row)))}</span>,
  });
  return [
    column("requests", "Requests", (c) => c.requests),
    column("output", "Output", (c) => c.output),
    column("input", "New input", tokensIn),
    column("cache_read", "Cached input", (c) => c.cache_read),
  ];
}
