#!/usr/bin/env python3
"""The project's version, in one place.

    scripts/version.py show            print the version
    scripts/version.py check           fail if any file disagrees with it
    scripts/version.py notes           print its section of CHANGELOG.md
    scripts/version.py set 0.2.0       start a new version: update every file and
                                       date the "Unreleased" part of the changelog

`orchestrator/version.py` is the source. Needs only the standard library.
"""
from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "orchestrator" / "version.py"
PACKAGE = ROOT / "dashboard" / "package.json"
LOCK = ROOT / "dashboard" / "package-lock.json"
CHANGELOG = ROOT / "CHANGELOG.md"
UNRELEASED = "## Unreleased"
_NUMBER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def current() -> str:
    match = re.search(r'^__version__ = "([^"]+)"$', SOURCE.read_text(encoding="utf-8"), re.M)
    if not match or not _NUMBER.fullmatch(match[1]):
        raise SystemExit(f"{SOURCE.name} must contain __version__ = \"X.Y.Z\"")
    return match[1]


def notes(version: str, text: str) -> str:
    """The changelog section of one version, without its heading."""
    match = re.search(rf"^## {re.escape(version)} - \d{{4}}-\d\d-\d\d\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return match[1].strip() if match else ""


def problems(version: str) -> list[str]:
    found = []
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    for name, value in (
        ("dashboard/package.json", json.loads(PACKAGE.read_text(encoding="utf-8"))["version"]),
        ("dashboard/package-lock.json", lock["version"]),
        ("dashboard/package-lock.json, packages", lock["packages"][""]["version"]),
    ):
        if value != version:
            found.append(f"{name} says {value}, orchestrator/version.py says {version}")
    if not notes(version, CHANGELOG.read_text(encoding="utf-8")):
        found.append(f"CHANGELOG.md has no dated notes for {version}")
    return found


def set_version(new: str) -> None:
    old = current()
    if not _NUMBER.fullmatch(new) or tuple(map(int, new.split("."))) <= tuple(map(int, old.split("."))):
        raise SystemExit(f"the new version must be X.Y.Z and higher than {old}")
    text = CHANGELOG.read_text(encoding="utf-8")
    pending = re.search(rf"^{UNRELEASED}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not pending or not pending[1].strip():
        raise SystemExit("write what changed under \"## Unreleased\" in CHANGELOG.md first")
    heading = f"{UNRELEASED}\n\n## {new} - {datetime.date.today().isoformat()}\n"
    CHANGELOG.write_text(text.replace(f"{UNRELEASED}\n", heading, 1), encoding="utf-8")
    SOURCE.write_text(SOURCE.read_text(encoding="utf-8").replace(f'"{old}"', f'"{new}"'), encoding="utf-8")
    for path in (PACKAGE, LOCK):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["version"] = new
        if path == LOCK:
            data["packages"][""]["version"] = new
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{old} -> {new}")


def main(argv: list[str]) -> int:
    command = argv[0] if argv else "show"
    if command == "show" and len(argv) <= 1:
        print(current())
    elif command == "check" and len(argv) == 1:
        found = problems(current())
        print("\n".join(found) or f"{current()} is consistent")
        return bool(found)
    elif command == "notes" and len(argv) == 1:
        text = notes(current(), CHANGELOG.read_text(encoding="utf-8"))
        if not text:
            raise SystemExit(f"CHANGELOG.md has no dated notes for {current()}")
        print(text)
    elif command == "set" and len(argv) == 2:
        set_version(argv[1])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
