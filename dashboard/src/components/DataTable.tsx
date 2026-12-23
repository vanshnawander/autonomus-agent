import { useMemo, useState, type ReactNode } from "react";
import { Icon } from "./Icon";

export interface Column<T> {
  id: string;
  header: string;
  cell: (row: T) => ReactNode;
  /** Enables sorting by this value. */
  sort?: (row: T) => string | number;
  className?: string;
  /** Visually hide the header (actions, icons). */
  hideHeader?: boolean;
}

/** Sortable table. Below 760px every row becomes a labelled card. */
export function DataTable<T>({
  caption,
  columns,
  rows,
  rowKey,
  rowClass,
  initialSort,
}: {
  caption: string;
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  rowClass?: (row: T) => string;
  initialSort?: { id: string; desc: boolean };
}) {
  const [sort, setSort] = useState(initialSort ?? null);
  const sorted = useMemo(() => {
    const value = columns.find((c) => c.id === sort?.id)?.sort;
    if (!value || !sort) return rows;
    const direction = sort.desc ? -1 : 1;
    return [...rows].sort((a, b) => {
      const x = value(a);
      const y = value(b);
      const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      return order * direction;
    });
  }, [rows, columns, sort]);

  return (
    <div className="table-wrap">
      <table className="table">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map((c) => {
              const active = sort?.id === c.id;
              return (
                <th
                  key={c.id}
                  scope="col"
                  className={c.className}
                  aria-sort={active ? (sort.desc ? "descending" : "ascending") : undefined}
                >
                  {c.sort ? (
                    <button
                      type="button"
                      className={`table-sort ${active ? "is-active" : ""} ${active && sort.desc ? "is-desc" : ""}`}
                      onClick={() => setSort({ id: c.id, desc: active ? !sort.desc : false })}
                    >
                      {c.header}
                      <Icon name="chevron" />
                    </button>
                  ) : (
                    <span className={c.hideHeader ? "sr-only" : ""}>{c.header}</span>
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row) => (
            <tr key={rowKey(row)} className={rowClass?.(row)}>
              {columns.map((c) => (
                <td key={c.id} className={c.className} data-label={c.hideHeader ? undefined : c.header}>
                  {c.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
