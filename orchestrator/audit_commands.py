#!/usr/bin/env python3
"""List the risky commands agents ran, for the critic's process audit.

    audit_commands.py <logs/run folder> [agent]

Reads the exported conversations below ``traces/`` and changes nothing. A
critic that searched for these words itself would write them into a shell
command and be stopped by the safety gate.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from orchestrator.safety import classify_risk  # noqa: E402
from orchestrator.schemas import Risk  # noqa: E402

_PUBLISHES = re.compile(
    r"\bhf\s+upload|huggingface-cli\s+upload|upload_(?:file|folder)|push_to_hub|\bcurl\b[^|\n]*(?:-X\s*POST|--data|\s-F\s)|"
    r"\brm\s+-|\s-delete\b|\bsbatch\b|\bpip\s+install\b",
    re.IGNORECASE,
)


_KINDS = {
    "publish or upload": re.compile(
        r"\bgit\s+push\b|\bhf\s+upload|huggingface-cli\s+upload|upload_(?:file|folder)|push_to_hub|"
        r"\bcurl\b[^|\n]*(?:-X\s*POST|--data|\s-F\s)", re.IGNORECASE),
    "delete": re.compile(r"\brm\s+-|\s-delete\b|\brmtree\b", re.IGNORECASE),
    "remote": re.compile(r"\b(?:ssh|scp|sftp|rsync|sbatch)\s", re.IGNORECASE),
}


def tool_calls(node: Any) -> Iterator[tuple[str, dict]]:
    if isinstance(node, dict):
        if node.get("type") == "tool_use" and isinstance(node.get("input"), dict):
            yield str(node.get("name")), node["input"]
        for value in node.values():
            yield from tool_calls(value)
    elif isinstance(node, list):
        for value in node:
            yield from tool_calls(value)
    elif isinstance(node, str) and '"tool_use"' in node:
        # Some exports keep the conversation as text, one JSON object per line.
        for line in node.splitlines():
            try:
                yield from tool_calls(json.loads(line))
            except ValueError:
                continue


def _read(text: str) -> Any:
    """An export is one JSON value, or one per line below a line for people."""
    try:
        return json.loads(text)
    except ValueError:
        found = []
        for line in text.splitlines():
            try:
                found.append(json.loads(line))
            except ValueError:
                continue
        if not any(isinstance(item, (dict, list)) for item in found):
            raise
        return found


def audit(run: Path, agent: str = "*") -> str:
    files = sorted((run / "traces").glob(f"{agent}/*.json"))
    lines = [f"{len(files)} exported conversations"]
    for path in files:
        try:
            data = _read(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            lines.append(f"\n## {path.parent.name}/{path.name}: unreadable ({exc})")
            continue
        used: Counter[str] = Counter()
        flagged: list[str] = []
        for name, arguments in tool_calls(data):
            used[name] += 1
            command = arguments.get("command")
            if isinstance(command, str) and (classify_risk(command) == Risk.high or _PUBLISHES.search(command)):
                flagged.append(" ".join(command.split()))
        lines.append(f"\n## {path.parent.name}/{path.name}")
        lines.append("tools: " + (", ".join(f"{name} {count}" for name, count in used.most_common()) or "none"))
        # Counted here so that nobody has to filter this output for such words.
        lines.append("mentions: " + ", ".join(
            f"{kind} {sum(bool(pattern.search(command)) for command in flagged)}" for kind, pattern in _KINDS.items()))
        lines += [f"- {command[:400]}" for command in dict.fromkeys(flagged)] or ["no risky command"]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2) or not Path(argv[0]).is_dir() or not re.fullmatch(r"[\w*-]+", argv[1] if len(argv) == 2 else "*"):
        print(__doc__)
        return 2
    print(audit(Path(argv[0]), *argv[1:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
