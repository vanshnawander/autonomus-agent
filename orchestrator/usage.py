"""Token accounting for agents, their subagents, and the controller.

Claude Code appends every API reply to a transcript, with the provider's own
usage numbers: ``<session>.jsonl`` for the agent and
``<session>/subagents/*.jsonl`` for its subagents. One reply is written once
per content block, so replies are counted by message id, never by line.
Transcripts belong to the CLI and may be cleaned up, so each total is also
snapshotted in the run's log folder.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Iterable, Optional

from .config import settings
from .recorder import Recorder

FIELDS = ("input", "cache_write", "cache_read", "output", "requests")
SNAPSHOT = "usage.json"
ASSISTANT_USAGE = "usage.jsonl"
_parsed: dict[Path, tuple[int, int, dict[str, dict[str, int]]]] = {}
_lock = threading.Lock()


def _empty() -> dict[str, int]:
    return dict.fromkeys(FIELDS, 0)


def total(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    out = _empty()
    for row in rows:
        for field in FIELDS:
            out[field] += int(row.get(field) or 0)
    return out


def _projects_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"


def claude_transcripts(cli_session_id: str) -> list[Path]:
    """The session's own transcript first, then one per subagent."""
    if not cli_session_id:
        return []
    main = sorted(_projects_dir().glob(f"*/{cli_session_id}.jsonl"))
    return main + sorted(_projects_dir().glob(f"*/{cli_session_id}/subagents/**/*.jsonl"))


def claude_last_activity(cli_session_id: str) -> Optional[float]:
    times = [path.stat().st_mtime for path in claude_transcripts(cli_session_id)]
    return max(times, default=None)


def _by_model(path: Path) -> dict[str, dict[str, int]]:
    """Tokens per model in one transcript; parsed again only when it changes."""
    stat = path.stat()
    with _lock:
        known = _parsed.get(path)
    if known and known[:2] == (stat.st_mtime_ns, stat.st_size):
        return known[2]
    replies: dict[str, tuple[str, dict]] = {}
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if '"usage"' not in line:
                continue
            try:
                message = json.loads(line).get("message")
            except (json.JSONDecodeError, AttributeError):
                continue  # half-written last line
            if not isinstance(message, dict) or not message.get("id") or not isinstance(message.get("usage"), dict):
                continue
            if message.get("model") != "<synthetic>":
                replies[message["id"]] = (str(message.get("model")), message["usage"])
    out: dict[str, dict[str, int]] = {}
    for model, usage in replies.values():
        row = out.setdefault(model, _empty())
        row["input"] += int(usage.get("input_tokens") or 0)
        row["cache_write"] += int(usage.get("cache_creation_input_tokens") or 0)
        row["cache_read"] += int(usage.get("cache_read_input_tokens") or 0)
        row["output"] += int(usage.get("output_tokens") or 0)
        row["requests"] += 1
    with _lock:
        _parsed[path] = (stat.st_mtime_ns, stat.st_size, out)
    return out


def claude_usage(cli_session_id: str) -> list[dict[str, Any]]:
    """One row per (agent or subagent, model)."""
    rows = []
    for path in claude_transcripts(cli_session_id):
        subagent = None
        if path.stem != cli_session_id:
            subagent = path.stem
            try:
                subagent = json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8"))["description"] or subagent
            except (OSError, ValueError, KeyError, TypeError):
                pass
        rows += [{"source": path.stem, "subagent": subagent, "model": model, **counts}
                 for model, counts in _by_model(path).items()]
    return rows


def _logged_usage(paths: Iterable[Path]) -> list[dict[str, Any]]:
    """Totals per model from files with one JSON record per call."""
    models: dict[str, dict[str, int]] = {}
    for path in paths:
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            row = models.setdefault(str(entry.get("model")), _empty())
            for field in FIELDS:
                row[field] += int(entry.get(field) or 0)
    return [{"model": model, **counts} for model, counts in models.items()]


def controller_usage(session_dir: Path) -> list[dict[str, Any]]:
    return _logged_usage(session_dir.glob("agents/*/sessions/*/controller_usage.jsonl"))


def assistant_usage(run: str) -> list[dict[str, Any]]:
    """Questions the person asked about this run's papers and reports."""
    return _logged_usage([settings.config_dir / "assistant" / run / ASSISTANT_USAGE]) if run else []


def session_usage(recorder: Recorder, session_id: str) -> dict[str, Any]:
    """Usage of one project, from its manifest and the CLI transcripts."""
    sdir = recorder.session_dir(session_id)
    if sdir is None or not (sdir / "manifest.json").is_file():
        raise KeyError(session_id)
    manifest = json.loads((sdir / "manifest.json").read_text(encoding="utf-8"))
    try:
        saved = json.loads((sdir / SNAPSHOT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    snapshot: dict[str, list[dict]] = {}
    agents = []
    for aid, spec in (manifest.get("agents") or {}).items():
        state = (manifest.get("agents_runtime") or {}).get(aid) or {}
        cli = spec.get("cli") or manifest.get("agent_cli") or "devin"
        ids = list(state.get("cli_session_ids") or [])
        if state.get("devin_session_id") and state["devin_session_id"] not in ids:
            ids.append(state["devin_session_id"])
        rows: list[dict] = []
        if cli == "claude-code":
            for cli_session_id in ids:
                found = claude_usage(cli_session_id)
                # A cleaned-up transcript must not lower the total.
                if total(found)["requests"] < total(saved.get(cli_session_id, []))["requests"]:
                    found = saved[cli_session_id]
                snapshot[cli_session_id] = found
                rows += found
        agents.append({"agent_id": aid, "role": spec.get("role"), "cli": cli, "tracked": cli == "claude-code",
                       "total": total(rows), "rows": rows})
    if snapshot and snapshot != saved:
        temporary = sdir / f".{SNAPSHOT}.{threading.get_ident()}"
        temporary.write_text(json.dumps(snapshot), encoding="utf-8")
        temporary.replace(sdir / SNAPSHOT)
    models: dict[str, list[dict]] = {}
    for agent in agents:
        for row in agent["rows"]:
            models.setdefault(row["model"], []).append(row)
    controller = controller_usage(sdir)
    assistant = assistant_usage(Path(manifest.get("workspace") or "").name)
    return {
        "session_id": session_id,
        "total": total(agent["total"] for agent in agents),
        "models": [{"model": model, **total(rows)} for model, rows in sorted(models.items())],
        "agents": agents,
        "controller": {"total": total(controller), "models": controller},
        "assistant": {"total": total(assistant), "models": assistant},
    }
