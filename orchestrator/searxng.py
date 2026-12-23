"""Small, auditable SearXNG client used by research agents.

The CLI writes one JSONL row per result so search discovery is reproducible.
It intentionally does not download or treat snippets as evidence.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


DEFAULT_URL = os.environ.get("SEARXNG_URL", "http://127.0.0.1:8080")


# What agents and the dashboard search first. General web engines are left out: they are often CAPTCHA'd, and match
# single words of a technical query with dictionaries and unrelated sites.
SCHOLARLY_ENGINES = "arxiv,semantic scholar,openalex,crossref,github"


def search(
    query: str, *, base_url: str = DEFAULT_URL, limit: int = 20, timeout: float = 15, engines: str = "",
) -> dict[str, Any]:
    params = {"q": query, "format": "json"}
    if engines:
        params["engines"] = engines
    request = Request(
        f"{base_url.rstrip('/')}/search?{urlencode(params)}",
        headers={"Accept": "application/json", "User-Agent": "research-orchestrator/1"},
    )
    with urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"SearXNG returned HTTP {response.status}")
        payload = json.load(response)
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise RuntimeError("SearXNG returned an invalid JSON response")
    payload["results"] = payload["results"][: max(1, min(limit, 100))]
    return payload


def search_with_fallback(
    query: str, *, engines: str = SCHOLARLY_ENGINES, **options: Any,
) -> tuple[dict[str, Any], bool]:
    """Search the named engines, then every enabled one if they return nothing."""
    payload = search(query, engines=engines, **options)
    if payload["results"] or not engines:
        return payload, False
    blocked = payload.get("unresponsive_engines") or []
    retry = search(query, **options)
    retry["unresponsive_engines"] = [*blocked, *(retry.get("unresponsive_engines") or [])]
    return retry, True


def discover(query: str, **options: Any) -> dict[str, Any]:
    """Search in the shape the dashboard uses."""
    payload, fallback = search_with_fallback(query, **options)
    return {
        "query": query,
        "results": [
            {"title": r.get("title") or r.get("url") or "", "url": r.get("url") or "",
             "snippet": r.get("content") or "", "engines": r.get("engines") or [r.get("engine", "")]}
            for r in payload["results"]
        ],
        "unresponsive": [[str(e[0]), str(e[1])] for e in payload.get("unresponsive_engines") or [] if len(e) >= 2],
        "fallback_used": fallback,
    }


_HEALTH_TTL_S = 60.0
_health_lock = threading.Lock()
_health_cache: dict[str, tuple[float, dict[str, str]]] = {}


def health(base_url: str = DEFAULT_URL, *, fresh: bool = False) -> dict[str, str]:
    """Status of the search service from a real query, kept for a minute.

    A probe takes as long as the slowest engine, and the dashboard polls this.
    """
    with _health_lock:
        checked_at, report = _health_cache.get(base_url, (0.0, {}))
        if report and not fresh and time.monotonic() - checked_at < _HEALTH_TTL_S:
            return report
        try:
            found = discover("language model", base_url=base_url, limit=5, timeout=12)
        except Exception as exc:  # noqa: BLE001 - reported to the operator
            report = {"status": "down", "detail": f"{base_url}: {type(exc).__name__}: {exc}"}
        else:
            blocked = ", ".join(sorted({name for name, _ in found["unresponsive"]}))
            if found["results"]:
                report = {"status": "ok", "detail": f"Working at {base_url}."
                          + (f" Blocked engines: {blocked}." if blocked else "")}
            else:
                report = {"status": "degraded",
                          "detail": f"{base_url} answers but returns no results. Blocked: {blocked or 'none'}."}
        _health_cache[base_url] = (time.monotonic(), report)
        return report


def _safe_output(path_text: str) -> Path:
    path = Path(path_text)
    candidate = (Path.cwd() / path).resolve() if not path.is_absolute() else path.resolve()
    try:
        candidate.relative_to(Path.cwd().resolve())
    except ValueError as exc:
        raise ValueError("search ledger must be inside the current project workspace") from exc
    return candidate


def append_ledger(path: Path, query: str, payload: dict[str, Any], base_url: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat()
    written = 0
    with path.open("a", encoding="utf-8") as handle:
        for rank, result in enumerate(payload.get("results", []), start=1):
            engines = result.get("engines") or ([result.get("engine")] if result.get("engine") else [])
            row = {
                "query": query,
                "engine": "searxng",
                "engines": engines,
                "timestamp": timestamp,
                "rank": rank,
                "url": result.get("url"),
                "title": result.get("title"),
                "snippet": result.get("content"),
                "decision": "unreviewed",
                "reason": "discovery result; verify against a primary source before citing",
                "searxng_url": base_url,
            }
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            written += 1
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Query local SearXNG and retain a JSONL search ledger")
    parser.add_argument("query")
    parser.add_argument("--output", default="outputs/literature/search_log.jsonl")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--engines", default=SCHOLARLY_ENGINES,
                        help="comma-separated engines (default: %(default)s); 'all' uses every enabled engine")
    args = parser.parse_args(argv)
    try:
        output = _safe_output(args.output)
        payload, fallback = search_with_fallback(
            args.query, base_url=args.url, limit=args.limit, timeout=args.timeout,
            engines="" if args.engines == "all" else args.engines)
        count = append_ledger(output, args.query, payload, args.url)
    except Exception as exc:
        print(f"search failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    blocked = sorted({str(engine[0]) for engine in payload.get("unresponsive_engines") or [] if engine})
    print(json.dumps({"query": args.query, "results": count, "ledger": str(output),
                      "fallback_used": fallback, "blocked_engines": blocked}))
    for result in payload["results"]:
        print(f"- {result.get('title')} | {result.get('url')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
