import { useMemo, useState, type ReactNode } from "react";
import { Icon } from "@/components/Icon";
import { SearchField } from "@/components/ui";
import type { Library, Paper } from "@/lib/types";
import { byline, readingGroups, TIER_LABEL, type Selection } from "./selection";

function PaperItem({ paper, number, current, read, onOpen }: { paper: Paper; number?: number; current: boolean; read: boolean; onOpen: () => void }) {
  return (
    <li>
      <button className="browser-item paper-item" aria-current={current ? "true" : undefined} onClick={onOpen}>
        <span className="paper-mark">{read ? <Icon name="check" /> : number}</span>
        <strong>
          {paper.title}
          {read && <span className="sr-only"> (read)</span>}
        </strong>
        <span className="paper-by">{byline(paper)}</span>
      </button>
    </li>
  );
}

/** Left side of the library: ideas with their reading order, or every paper. */
export function LibraryList({
  library,
  read,
  selection,
  header,
  onSelect,
}: {
  library: Library;
  read: Record<string, number>;
  selection: Selection;
  /** Shown above the list. */
  header: ReactNode;
  onSelect: (selection: Partial<Selection>) => void;
}) {
  const [query, setQuery] = useState("");
  const [topic, setTopic] = useState("");
  const byId = useMemo(() => new Map(library.papers.map((p) => [p.id, p])), [library.papers]);
  const topics = useMemo(() => [...new Set(library.papers.flatMap((p) => p.topic ?? []))].sort(), [library.papers]);
  const listing = selection.idea === null;
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const matching = library.papers.filter((p) => {
    const text = `${p.title} ${p.authors.join(" ")} ${p.year ?? ""} ${p.id} ${p.summary ?? ""}`.toLowerCase();
    return (!topic || p.topic === topic) && words.every((w) => text.includes(w));
  });

  return (
    <nav className="browser-list" aria-label="Library">
      {header}
      {listing ? (
        <>
          <div className="browser-search library-filters">
            <SearchField label="Search papers" value={query} onChange={setQuery} placeholder="Title, author, year or summary" />
            {topics.length > 1 && (
              <select aria-label="Topic" value={topic} onChange={(e) => setTopic(e.target.value)}>
                <option value="">All topics</option>
                {topics.map((t) => (
                  <option key={t} value={t}>
                    {t.replace(/[-_]/g, " ")}
                  </option>
                ))}
              </select>
            )}
          </div>
          <p className="browser-note">
            {matching.length} papers{library.report_path ? ", most cited in the survey first" : ""}
          </p>
          <ul>
            {matching.map((p) => (
              <PaperItem key={p.id} paper={p} current={p === selection.paper} read={!!read[p.id]} onOpen={() => onSelect({ paper: p, page: null })} />
            ))}
          </ul>
        </>
      ) : (
        <ul>
          {library.ideas.map((idea) => {
            const open = selection.idea === idea.rank;
            const done = idea.reading.filter((r) => read[r.paper]).length;
            let number = 0;
            return (
              <li key={idea.rank} className="idea-entry">
                <button
                  className="browser-item"
                  aria-expanded={open}
                  aria-current={open && !selection.paper ? "true" : undefined}
                  onClick={() => onSelect({ idea: idea.rank, paper: null })}
                >
                  <strong>
                    {idea.rank}. {idea.title}
                  </strong>
                  <span>
                    {done} of {idea.reading.length} papers read
                  </span>
                </button>
                {open &&
                  readingGroups(idea).map((g) => (
                    <section key={g.tier}>
                      <h3>{TIER_LABEL[g.tier]}</h3>
                      <ul>
                        {g.items.map((r) => {
                          const paper = byId.get(r.paper);
                          number += 1;
                          return (
                            paper && (
                              <PaperItem
                                key={r.paper}
                                paper={paper}
                                number={number}
                                current={paper === selection.paper}
                                read={!!read[r.paper]}
                                onOpen={() => onSelect({ paper, page: null })}
                              />
                            )
                          );
                        })}
                      </ul>
                    </section>
                  ))}
              </li>
            );
          })}
          {library.ideas_notes && (
            <li className="idea-entry">
              <button
                className="browser-item"
                aria-current={selection.idea === "notes" ? "true" : undefined}
                onClick={() => onSelect({ idea: "notes", paper: null })}
              >
                <strong>Scope, parked ideas and advice</strong>
                <span>The rest of the idea portfolio</span>
              </button>
            </li>
          )}
        </ul>
      )}
    </nav>
  );
}
