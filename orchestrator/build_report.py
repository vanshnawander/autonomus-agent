"""Command agents use to build a report: ``python build_report.py <file.tex>``."""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    # Run by path from a run workspace: make the package importable, and keep
    # the workspace itself off the import path.
    sys.path[0] = str(Path(__file__).resolve().parent.parent)

from orchestrator.reports.latex import build_report  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not argv[0].endswith(".tex"):
        print("usage: build_report.py <report.tex>", file=sys.stderr)
        return 2
    tex = Path(argv[0])
    result = build_report(tex)
    if not result.ok:
        print(f"BUILD FAILED\n{result.error}", file=sys.stderr)
        return 1
    print(f"built {tex.with_suffix('.pdf')} ({result.pages} pages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
