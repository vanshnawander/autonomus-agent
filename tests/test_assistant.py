"""The reading assistant, against a stand-in for the Claude CLI."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orchestrator.app import build_app
from orchestrator.assistant import service
from orchestrator.config import settings

FAKE = '''
import json, sys
args = sys.argv[1:]
system = open(args[args.index("--system-prompt-file") + 1]).read()
user = sys.stdin.read()
json.dump({"args": args, "system": system, "user": user}, open(LOG, "w"))
if "FAIL" in user:
    print(json.dumps({"type": "result", "is_error": True, "result": "Not logged in"})); sys.exit()
if "DIE" in user:
    print("boom"); sys.exit(3)
for piece in ("See ", "p. 9."):
    print(json.dumps({"type": "stream_event", "event": {"delta": {"type": "text_delta", "text": piece}}}), flush=True)
print(json.dumps({"type": "result", "is_error": False, "result": "See p. 9.", "usage": {"input_tokens": 2, "output_tokens": 5, "cache_read_input_tokens": 70}}))
'''


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(settings, "workspace_root", tmp_path / "runs")
    monkeypatch.setattr(settings, "config_dir", tmp_path / "config")
    monkeypatch.setattr(settings, "log_dir", tmp_path / "logs")
    literature = tmp_path / "runs" / "demo" / "outputs" / "literature"
    (literature / "papers").mkdir(parents=True)
    (literature / "sources.jsonl").write_text(json.dumps({"source_id": "2504.07389", "title": "TaCQ"}) + "\n")
    (literature / "papers" / "2504.07389.md").write_text("# TaCQ\n\n## Problem\nNOTE-TEXT\n")
    (literature / "ideas.md").write_text("# P\n\n## 1. Bits\nIDEA-TEXT 2504.07389\n")
    (literature / "survey.md").write_text("SURVEY-TEXT")
    script = tmp_path / "claude.py"
    script.write_text(f"LOG = {str(tmp_path / 'call.json')!r}\n{FAKE}")
    monkeypatch.setenv("DEVIN_ORCH_CLAUDE_CODE_COMMAND", f"{sys.executable} {script}")
    return TestClient(build_app())


def _ask(client: TestClient, item: str, question: str = "Why?", **extra) -> list[dict]:
    answer = client.post("/assistant/demo/ask", json={"item": item, "question": question, **extra})
    assert answer.status_code == 200, answer.text
    return [json.loads(line) for line in answer.text.splitlines()]


def test_answer_is_streamed_saved_and_counted(client: TestClient, tmp_path: Path) -> None:
    assert _ask(client, "paper:2504.07389", idea=1, selection="this bit") == [{"delta": "See "}, {"delta": "p. 9."}, {"done": True}]
    call = json.loads((tmp_path / "call.json").read_text())
    assert "NOTE-TEXT" in call["system"] and "IDEA-TEXT" in call["system"] and "this bit" in call["user"]
    assert call["args"][call["args"].index("--tools") + 1] == ""
    _ask(client, "paper:2504.07389", "And then?")
    call = json.loads((tmp_path / "call.json").read_text())
    assert "You: See p. 9." in call["user"] and call["user"].endswith("And then?")
    params = {"item": "paper:2504.07389"}
    thread = client.get("/assistant/demo/thread", params=params).json()["messages"]
    assert [m["role"] for m in thread] == ["user", "assistant"] * 2 and thread[0]["selection"] == "this bit"
    from orchestrator.usage import assistant_usage, total
    assert total(assistant_usage("demo")) == {"input": 4, "cache_write": 0, "cache_read": 140, "output": 10, "requests": 2}
    client.delete("/assistant/demo/thread", params=params)
    assert client.get("/assistant/demo/thread", params=params).json()["messages"] == []


@pytest.mark.parametrize("item, text", [("idea:1", "IDEA-TEXT"), ("file:outputs/literature/survey.md", "SURVEY-TEXT")])
def test_ideas_and_files_can_be_asked_about(client: TestClient, tmp_path: Path, item: str, text: str) -> None:
    assert _ask(client, item)[-1] == {"done": True}
    assert text in json.loads((tmp_path / "call.json").read_text())["system"]


@pytest.mark.parametrize("question, message", [("FAIL", "Not logged in"), ("DIE", "boom")])
def test_failures_are_reported_and_not_saved(client: TestClient, question: str, message: str) -> None:
    [event] = _ask(client, "idea:1", question)
    assert message in event["error"] and service._running == 0
    assert client.get("/assistant/demo/thread", params={"item": "idea:1"}).json()["messages"] == []


@pytest.mark.parametrize("item", ["paper:nope", "idea:9", "file:../../secret.md", "file:PROJECT_BRIEF.md", "other:x"])
def test_unknown_items_are_refused(client: TestClient, item: str) -> None:
    assert client.post("/assistant/demo/ask", json={"item": item, "question": "q"}).status_code == 404


def test_explanation_is_written_once_and_kept(client: TestClient, tmp_path: Path) -> None:
    params = {"item": "paper:2504.07389"}
    assert client.get("/assistant/demo/explanation", params=params).json() is None
    answer = client.post("/assistant/demo/explain", json=params)
    assert [json.loads(line) for line in answer.text.splitlines()][-1] == {"done": True}
    call = json.loads((tmp_path / "call.json").read_text())
    assert "In one sentence" in call["system"] and "NOTE-TEXT" in call["system"]
    saved = client.get("/assistant/demo/explanation", params=params).json()
    assert saved["text"] == "See p. 9." and saved["model"] == settings.assistant_model
    # It is not part of the conversation, and clearing that keeps it.
    assert client.get("/assistant/demo/thread", params=params).json()["messages"] == []
    client.delete("/assistant/demo/thread", params=params)
    assert client.get("/assistant/demo/explanation", params=params).json() == saved
    assert client.post("/assistant/demo/explain", json={"item": "idea:1"}).status_code == 422
    assert client.post("/assistant/demo/explain", json={"item": "paper:none"}).status_code == 404


def test_failed_explanation_keeps_the_old_one(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    item = {"item": "paper:2504.07389"}
    client.post("/assistant/demo/explain", json=item)
    saved = client.get("/assistant/demo/explanation", params=item).json()
    monkeypatch.setenv("DEVIN_ORCH_CLAUDE_CODE_COMMAND", f"{sys.executable} -c 'raise SystemExit(3)'")
    assert "error" in client.post("/assistant/demo/explain", json=item).text
    assert client.get("/assistant/demo/explanation", params=item).json() == saved and service._running == 0
