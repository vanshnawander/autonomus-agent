import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Chip, Empty, LoadError, Notice, PageHeader, Spinner } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";

/** Only web links are opened; anything else a search engine returns stays text. */
function webUrl(raw: string): URL | null {
  try {
    const url = new URL(raw);
    return url.protocol === "https:" || url.protocol === "http:" ? url : null;
  } catch {
    return null;
  }
}

function Results({ query }: { query: string }) {
  const { data, error, refresh } = useAsync(() => apiClient.search(query), `search:${query}`);
  if (error) return <LoadError what="search results" error={error} onRetry={refresh} />;
  if (!data) return <Spinner label="Searching…" />;
  return (
    <>
      {data.fallback_used && (
        <Notice tone="info" title="The usual engines returned nothing">
          These results come from the scholarly fallback engines.
        </Notice>
      )}
      {data.results.length ? (
        <ol className="results">
          {data.results.map((r, i) => {
            const url = webUrl(r.url);
            return (
              <li key={`${r.url}-${i}`}>
                {url ? (
                  <a href={url.href} target="_blank" rel="noopener noreferrer">
                    {r.title || url.hostname}
                  </a>
                ) : (
                  <strong>{r.title}</strong>
                )}
                <span className="result-source">
                  {url?.hostname}
                  {r.engines.map((e) => (
                    <Chip key={e}>{e}</Chip>
                  ))}
                </span>
                {r.snippet && <p>{r.snippet}</p>}
              </li>
            );
          })}
        </ol>
      ) : (
        <div className="panel">
          <Empty title="No results">Try other words, or test SearXNG under Services.</Empty>
        </div>
      )}
      {data.unresponsive.length > 0 && (
        <p className="muted small">Engines that didn't answer: {data.unresponsive.map(([engine, why]) => `${engine} (${why})`).join(", ")}</p>
      )}
    </>
  );
}

/** The same local search the agents use. */
export function SearchPage() {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const [text, setText] = useState(query);
  const [shown, setShown] = useState(query);
  // The palette can change the query while this page is open.
  if (query !== shown) {
    setShown(query);
    setText(query);
  }
  return (
    <div className="page page-narrow">
      <PageHeader title="Search" description="Papers, code and web pages through the local SearXNG, the same source the agents use." />
      <form
        className="search-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) setParams({ q: text.trim() });
        }}
      >
        <input type="search" aria-label="Search query" placeholder="For example: task arithmetic model merging" value={text} onChange={(e) => setText(e.target.value)} />
        <button className="btn btn-primary" disabled={!text.trim()}>
          <Icon name="search" /> Search
        </button>
      </form>
      {query && <Results query={query} />}
    </div>
  );
}
