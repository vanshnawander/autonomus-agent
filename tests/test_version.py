"""One version number for the server, the dashboard and the changelog."""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(root: Path):
    spec = importlib.util.spec_from_file_location("version_script", root / "scripts" / "version.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def copy(tmp_path):
    for name in ("scripts/version.py", "orchestrator/version.py", "dashboard/package.json",
                 "dashboard/package-lock.json", "CHANGELOG.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, tmp_path / name)
    # Start without pending notes, whatever the real changelog holds right now.
    log = tmp_path / "CHANGELOG.md"
    log.write_text(re.sub(r"(^## Unreleased\n).*?(?=^## )", r"\1\n", log.read_text(), flags=re.M | re.S))
    return tmp_path


def test_every_file_has_the_same_version():
    script = _load(ROOT)
    assert script.problems(script.current()) == []


def test_server_reports_its_version():
    from orchestrator.app import app
    from orchestrator.version import __version__

    assert app.version == __version__


def test_new_version_updates_every_file_and_keeps_old_notes(copy):
    script = _load(copy)
    log = copy / "CHANGELOG.md"
    old = script.current()
    old_notes = script.notes(old, log.read_text())
    log.write_text(log.read_text().replace("## Unreleased\n", "## Unreleased\n\n- A new thing.\n", 1))
    script.set_version("9.8.7")
    assert script.current() == "9.8.7" and script.problems("9.8.7") == []
    text = log.read_text()
    assert script.notes("9.8.7", text) == "- A new thing."
    assert script.notes(old, text) == old_notes
    assert "## Unreleased\n\n## 9.8.7 - " in text
    before = json.loads((ROOT / "dashboard/package-lock.json").read_text())
    after = json.loads((copy / "dashboard/package-lock.json").read_text())
    assert before["packages"].keys() == after["packages"].keys()


@pytest.mark.parametrize("number", ["0.0.1", "1.0", "v2.0.0", "0.1.0"])
def test_wrong_number_changes_nothing(copy, number):
    script = _load(copy)
    before = (copy / "CHANGELOG.md").read_text()
    with pytest.raises(SystemExit):
        script.set_version(number)
    assert (copy / "CHANGELOG.md").read_text() == before


def test_new_version_needs_notes(copy):
    script = _load(copy)
    with pytest.raises(SystemExit, match="Unreleased"):
        script.set_version("9.8.7")
    assert script.current() != "9.8.7"
