"""Hypothesis pages: parsing, the API, and the survey's hand-over gate."""
from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from orchestrator.config import settings
from orchestrator.control_loop import Orchestrator
from orchestrator.pty_manager import PTYManager
from orchestrator.recorder import Recorder
from orchestrator.reports import check_handover, list_hypotheses
from orchestrator.reports.hypotheses import TEMPLATE, is_complete, parse_page
from orchestrator.safety import SafetyGate
from orchestrator.session_store import SessionStore

PAGE = """# Looping helps small objects

| Field | Value |
|---|---|
| Status | **Chosen** |
| Formed | 2026-12-20, after the literature survey (v2) |

## Research questions
RQ1. Does looping help?

## Hypotheses
### H1. More loops, better recall.
- Result: open
"""


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------- parsing


def test_title_status_and_sections_are_read() -> None:
    assert parse_page("x", PAGE) == ("Looping helps small objects", "chosen")
    assert parse_page("loop-depth", "no heading, no table") == ("loop-depth", "unknown")
    assert parse_page("x", "# T\n| Status |  |\n") == ("T", "unknown")
    assert is_complete(PAGE)
    assert not is_complete("# T\n## Research questions\nRQ1.\n")


def test_the_template_is_a_complete_candidate_page() -> None:
    text = TEMPLATE.read_text(encoding="utf-8")
    assert is_complete(text) and parse_page("t", text)[1] == "candidate"


def test_pages_are_sorted_and_links_out_of_the_workspace_are_ignored(tmp_path: Path) -> None:
    workspace, outside = tmp_path / "run", tmp_path / "secret.md"
    _write(workspace / "outputs/hypotheses/b-second.md", PAGE)
    _write(workspace / "outputs/hypotheses/a-first.md", "# First\n")
    _write(workspace / "outputs/hypotheses/notes.txt", PAGE)
    _write(outside, "# Secret\n")
    (workspace / "outputs/hypotheses/c-escape.md").symlink_to(outside)
    pages = list_hypotheses(workspace)
    assert [p.id for p in pages] == ["a-first", "b-second"]
    assert pages[1].path == "outputs/hypotheses/b-second.md" and pages[1].status == "chosen"
    assert pages[1].markdown == PAGE and pages[1].updated_at > 0
    assert list_hypotheses(tmp_path / "missing") == []


# ---------------------------------------------------------------- endpoint


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    for name in ("log_dir", "workspace_root", "config_dir"):
        path = tmp_path / name
        path.mkdir()
        monkeypatch.setattr(settings, name, path)
    saved_env = dict(os.environ)
    from orchestrator.app import build_app
    with TestClient(build_app()) as test_client:
        yield test_client
    os.environ.clear()
    os.environ.update(saved_env)


def test_hypotheses_endpoint(client: TestClient, tmp_path: Path) -> None:
    assert client.get("/sessions/nope/hypotheses").status_code == 404
    client.post("/sessions", json={"session_id": "demo", "goal": "g", "agents": [
        {"agent_id": "w", "role": "literature-survey", "command": "sleep 60"}]})
    assert client.get("/sessions/demo/hypotheses").json() == []
    workspace = tmp_path / "workspace_root/demo"
    _write(workspace / "outputs/hypotheses/loop-depth.md", PAGE)
    _write(tmp_path / "outside.md", "# Outside\n| Status | done |\n")
    (workspace / "outputs/hypotheses/escape.md").symlink_to(tmp_path / "outside.md")
    body = client.get("/sessions/demo/hypotheses").json()
    assert [(p["id"], p["title"], p["status"]) for p in body] == [
        ("loop-depth", "Looping helps small objects", "chosen")]
    assert set(body[0]) == {"id", "title", "status", "path", "markdown", "updated_at"}


# ---------------------------------------------------------------- gate


def _setup(tmp_path: Path, stage_index: int = 0):
    store = SessionStore(recorder=Recorder(tmp_path / "logs"))
    session = store.create(
        "run", "goal", [],
        [("survey", "literature-survey", None, str(tmp_path)), ("critic", "critic", None, str(tmp_path))],
        workspace=str(tmp_path),
    )
    session.stage_index = stage_index
    orch = Orchestrator(PTYManager(), store, SafetyGate(), recorder=store.recorder)
    screen = {"text": ""}
    terminal = Mock()
    terminal.recent_output.return_value = ""
    terminal.capture_visible_screen.side_effect = lambda: screen["text"]
    return session, orch, terminal, screen


def test_only_the_survey_needs_hypothesis_pages(tmp_path: Path) -> None:
    assert "outputs/hypotheses/" in check_handover(tmp_path, "literature-survey")
    for role in ("methodology", "experiment-executor", "paper-writer", "critic", "reviewer"):
        assert check_handover(tmp_path, role) is None
    _write(tmp_path / "outputs/hypotheses/x.md", PAGE)
    assert check_handover(tmp_path, "literature-survey") is None


@patch("orchestrator.stage_transitions.check_stage_report", return_value=None)
def test_survey_marker_waits_for_a_hypothesis_page(_report: Mock, tmp_path: Path) -> None:
    session, orch, terminal, screen = _setup(tmp_path)
    screen["text"] = "● AGENT_DONE literature-survey"
    check = lambda: orch._check_markers(session, "survey", terminal, Mock())  # noqa: E731
    with patch.object(orch, "start_agent") as start:
        check()
        message = terminal.send_line.call_args.args[0]
        assert session.current_stage() == "literature-survey" and not start.called
        assert "outputs/hypotheses/" in message and "## Research questions" in message
        assert str(TEMPLATE) in message and "AGENT_DONE literature-survey" in message and "\n" not in message
        # A page without both sections does not count.
        _write(tmp_path / "outputs/hypotheses/loop-depth.md", "# Loop depth\n## Hypotheses\n")
        check()
        assert "no page in outputs/hypotheses/" in terminal.send_line.call_args.args[0]
        _write(tmp_path / "outputs/hypotheses/loop-depth.md", PAGE)
        check()
        assert session.current_stage() == "critic" and start.call_args.args[1] == "critic"


@patch("orchestrator.stage_transitions.check_stage_report", return_value=None)
def test_critic_verdict_does_not_need_hypothesis_pages(_report: Mock, tmp_path: Path) -> None:
    session, orch, terminal, screen = _setup(tmp_path, stage_index=1)
    screen["text"] = "APPROVE literature-survey"
    with patch.object(orch, "_handle_handoff") as handoff:
        orch._check_markers(session, "critic", terminal, Mock())
    assert handoff.called and not terminal.send_line.called


def test_switching_reports_off_also_lifts_the_page_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "require_latex_reports", False)
    session, orch, terminal, screen = _setup(tmp_path)
    screen["text"] = "● AGENT_DONE literature-survey"
    with patch.object(orch, "start_agent"):
        orch._check_markers(session, "survey", terminal, Mock())
    assert session.current_stage() == "critic" and not terminal.send_line.called
