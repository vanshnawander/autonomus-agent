"""LaTeX reports, the report gate, and the operator endpoints."""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APIStatusError

from orchestrator import prompts, searxng
from orchestrator.agents import get_adapter
from orchestrator.agents.base import LaunchContext
from orchestrator.agents.claude_code import ClaudeCodeAdapter
from orchestrator.config import settings
from orchestrator.control_loop import Orchestrator
from orchestrator.llm_controller import LLMController
from orchestrator.pty_manager import PTYManager
from orchestrator.recorder import Recorder, _read_jsonl
from orchestrator.reports import build_report, find_reports, report_path, resolve_artifact
from orchestrator.reports.contract import classify
from orchestrator.runtime_settings import RuntimeSettings
from orchestrator.safety import SafetyGate, classify_risk
from orchestrator.schemas import AgentStatus, Risk
from orchestrator.searxng import search_with_fallback
from orchestrator.session_store import SessionStore
from orchestrator.usage import controller_usage

REPO = Path(__file__).resolve().parent.parent
needs_latex = pytest.mark.skipif(shutil.which("pdflatex") is None, reason="TeX Live is not installed")
DOC = "\\documentclass{article}\\title{%s}\\begin{document}%s\\end{document}"


@pytest.fixture
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point every directory at tmp_path and undo environment changes."""
    for name in ("log_dir", "workspace_root", "config_dir"):
        path = tmp_path / name
        path.mkdir()
        monkeypatch.setattr(settings, name, path)
    saved_env, saved_settings = dict(os.environ), dict(vars(settings))
    yield tmp_path
    os.environ.clear()
    os.environ.update(saved_env)
    vars(settings).update(saved_settings)


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------- building


@needs_latex
def test_skeleton_builds_with_citations(tmp_path: Path) -> None:
    text = (REPO / "report_template" / "report.tex").read_text()
    text = text.replace("% \\bibliography", "\\bibliography").replace(
        "\\section{Background a reader needs}", "\\section{Background} α ≤ β \\citep{key2020}")
    _write(tmp_path / "references.bib",
           "@article{key2020,title={T},author={A, B},journal={J},year={2020}}")
    result = build_report(_write(tmp_path / "report.tex", text))
    assert result.ok, result.error
    assert result.pages and (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF")


@needs_latex
@pytest.mark.parametrize("body, message", [
    ("\\undefinedmacro", "Undefined control sequence"),
    ("\\cite{nothing}", "Citation `nothing'"),
    ("\\input{/etc/hostname}", "not found"),
    ("\\newwrite\\f\\immediate\\openout\\f=../escaped.txt x", "can't write"),
])
def test_bad_or_hostile_documents_fail_and_keep_the_last_pdf(tmp_path: Path, body: str, message: str) -> None:
    directory = tmp_path / "doc"
    tex = _write(directory / "a.tex", DOC % ("T", body))
    _write(directory / "a.pdf", "previous")
    result = build_report(tex)
    assert not result.ok and message in result.error
    assert (directory / "a.pdf").read_text() == "previous"
    assert not (tmp_path / "escaped.txt").exists()


@needs_latex
def test_catalog_tracks_missing_ok_stale_and_failed(tmp_path: Path) -> None:
    tex = _write(tmp_path / "outputs/literature/report.tex", DOC % ("A \\textbf{Title}", "x"))
    _write(tmp_path / "outputs/literature/survey.md", "# Notes")
    _write(tmp_path / "outputs/literature/pdfs/other-paper.pdf", "%PDF")
    _write(tmp_path / "outputs/critiques/methodology.md", "# Old critique")

    def entry():
        return next(e for e in find_reports(tmp_path) if e.format == "latex")

    assert entry().build_status == "missing" and entry().title == "A Title"
    build_report(tex)
    assert entry().build_status == "ok" and entry().pages == 1
    os.utime(tex, (time.time() + 5, time.time() + 5))
    assert entry().build_status == "stale"
    tex.write_text(DOC % ("T", "\\broken"))
    build_report(tex)
    assert entry().build_status == "failed" and "Undefined" in entry().build_error
    listed = {e.path: e.kind for e in find_reports(tmp_path)}
    assert listed == {
        "outputs/literature/report.tex": "stage", "outputs/critiques/methodology.md": "critique",
    }


def test_report_paths_and_classification() -> None:
    assert report_path("critic", "methodology") == "outputs/critiques/methodology/report.tex"
    assert report_path("critic") is None
    for role in ("literature-survey", "methodology", "experiment-executor", "paper-writer"):
        assert classify(report_path(role))[1] == role
        assert report_path(role) in prompts.default_prompt(role)
    assert classify(report_path("reviewer", "paper-writer")) == ("review", "paper-writer")


@pytest.mark.parametrize("path", [
    "../outside.md", "/etc/passwd", "PROJECT.env", "outputs/.hidden.md", "outputs/key.pem", "outputs/link.md", "",
])
def test_only_run_artifacts_can_be_opened(tmp_path: Path, path: str) -> None:
    _write(tmp_path / "secret.md", "secret")
    workspace = tmp_path / "ws"
    _write(workspace / "outputs/a.md", "a")
    (workspace / "outputs/link.md").symlink_to(tmp_path / "secret.md")
    assert resolve_artifact(workspace, "outputs/a.md").read_text() == "a"
    with pytest.raises(ValueError):
        resolve_artifact(workspace, path)


# ---------------------------------------------------------------- stage gate


def _gate_setup(tmp_path: Path, pipeline_index: int = 0):
    store = SessionStore(recorder=Recorder(tmp_path / "logs"))
    session = store.create(
        "run", "goal", [],
        [("survey", "literature-survey", None, str(tmp_path)), ("critic", "critic", None, str(tmp_path))],
        workspace=str(tmp_path),
    )
    session.stage_index = pipeline_index
    orch = Orchestrator(PTYManager(), store, SafetyGate(), recorder=store.recorder)
    screen = {"text": ""}
    terminal = Mock()
    terminal.recent_output.return_value = ""
    terminal.capture_visible_screen.side_effect = lambda: screen["text"]
    return session, orch, terminal, screen


@needs_latex
def test_stage_finishes_only_with_a_built_report(tmp_path: Path) -> None:
    session, orch, terminal, screen = _gate_setup(tmp_path)
    # The survey's hypothesis page is checked in test_hypotheses.py.
    _write(tmp_path / "outputs/hypotheses/h.md", "# H\n## Research questions\n## Hypotheses\n")
    screen["text"] = "● AGENT_DONE literature-survey"
    check = lambda: orch._check_markers(session, "survey", terminal, Mock())  # noqa: E731
    with patch.object(orch, "start_agent") as start:
        check()
        assert session.current_stage() == "literature-survey" and not start.called
        assert "report.tex is missing" in terminal.send_line.call_args.args[0]
        assert "\n" not in terminal.send_line.call_args.args[0]
        # The refused marker is still on screen: do not nag.
        check()
        assert terminal.send_line.call_count == 1
        _write(tmp_path / "outputs/literature/report.tex", DOC % ("T", "fine"))
        screen["text"] += "\n esc to interrupt"
        check()
        assert session.current_stage() == "literature-survey", "agent is still working"
        screen["text"] = "● AGENT_DONE literature-survey"
        check()
        assert session.current_stage() == "critic" and start.call_args.args[1] == "critic"
    assert session.get_agent("survey").status == AgentStatus.done


@needs_latex
def test_repeat_review_needs_a_new_report(tmp_path: Path) -> None:
    session, orch, terminal, screen = _gate_setup(tmp_path, pipeline_index=1)
    report = _write(tmp_path / "outputs/critiques/literature-survey/report.tex", DOC % ("T", "old"))
    os.utime(report, (1_000_000_000, 1_000_000_000))
    session.get_agent("critic").started_at = time.time() - 60
    screen["text"] = "REJECT literature-survey: too thin"
    with patch.object(orch, "restart_agent") as restart:
        orch._check_markers(session, "critic", terminal, Mock())
        assert "was not updated" in terminal.send_line.call_args.args[0] and not restart.called
        report.write_text(DOC % ("T", "new"))
        orch._check_markers(session, "critic", terminal, Mock())
        assert report_path("critic", "literature-survey") in restart.call_args.kwargs["extra_prompt"]


def test_repeated_rejections_stop_and_ask(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "max_stage_rejections", 2)
    session, orch, _, _ = _gate_setup(tmp_path, pipeline_index=1)
    with patch.object(orch, "restart_agent") as restart:
        orch._handle_handoff(session, "critic", kind="reject", stage="literature-survey", reason="a")
        assert restart.call_count == 1
        session.stage_index = 1
        orch._handle_handoff(session, "critic", kind="reject", stage="literature-survey", reason="b")
        assert restart.call_count == 1
    assert "sent back 2 times" in session.get_agent("survey").attention
    assert session.current_stage() == "literature-survey"


# ---------------------------------------------------------------- operator API


@pytest.fixture
def client(isolated: Path):
    from orchestrator.app import build_app
    with TestClient(build_app()) as test_client:
        yield test_client


def test_settings_apply_persist_and_reset(client: TestClient, isolated: Path) -> None:
    before = settings.max_retries
    reply = client.put("/settings", json={"values": {"DEVIN_ORCH_MAX_RETRIES": 7, "DEVIN_ORCH_CLAUDE_CODE_MODEL": "opus"}})
    assert reply.status_code == 200 and settings.max_retries == 7
    assert get_adapter("claude-code").default_model() == "opus"
    assert json.loads((isolated / "config_dir/settings.json").read_text())["DEVIN_ORCH_MAX_RETRIES"] == 7
    settings.max_retries = before
    RuntimeSettings()
    assert settings.max_retries == 7, "overrides are applied at start-up"
    client.put("/settings", json={"values": {"DEVIN_ORCH_MAX_RETRIES": None}})
    assert settings.max_retries == before


@pytest.mark.parametrize("values", [
    {"OPENROUTER_API_KEY": "x"}, {"DEVIN_ORCH_CLAUDE_CODE_COMMAND": "sh"}, {"DEVIN_ORCH_AUTO_APPROVE": True},
    {"DEVIN_ORCH_AGENT_CLI": "nope"}, {"DEVIN_ORCH_MAX_RETRIES": -1}, {"DEVIN_ORCH_MAX_RETRIES": "3"},
    {"SEARXNG_URL": "file:///etc/passwd"}, {"DEVIN_ORCH_CLAUDE_CODE_MODEL": "--dangerously-skip-permissions"},
    {"DEVIN_ORCH_MAX_RETRIES": 3, "UNKNOWN": 1},
])
def test_invalid_or_protected_settings_change_nothing(client: TestClient, isolated: Path, values: dict) -> None:
    before = settings.max_retries
    assert client.put("/settings", json={"values": values}).status_code == 400
    assert settings.max_retries == before and not (isolated / "config_dir/settings.json").exists()


def test_secrets_are_reported_but_never_returned(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_api_key", "sk-very-secret")
    body = client.get("/settings")
    assert "sk-very-secret" not in body.text and body.json()["secrets"][0]["configured"] is True


def test_prompt_override_reaches_the_next_agent(client: TestClient) -> None:
    assert client.put("/prompts/critic", json={"prompt": "Custom critic."}).json()["customized"] is True
    assert "Custom critic." in prompts.build_agent_prompt("critic")
    assert client.put("/prompts/critic", json={"prompt": "  "}).status_code == 400
    assert client.put("/prompts/critic", json={"prompt": None}).json()["customized"] is False
    assert client.put("/prompts/nope", json={"prompt": "x"}).status_code == 404


@needs_latex
def test_report_endpoints(client: TestClient, isolated: Path) -> None:
    _write(isolated / "workspace_root/demo/outputs/methodology/report.tex", DOC % ("Plan", "x"))
    assert client.get("/reports").json()[0]["build_status"] == "missing"
    built = client.post("/reports/demo/compile", json={"path": "outputs/methodology/report.tex"}).json()
    assert built["build_status"] == "ok" and built["stage"] == "methodology"
    pdf = client.get("/reports/demo/file", params={"path": built["pdf_path"]})
    assert pdf.headers["content-type"] == "application/pdf" and "inline" in pdf.headers["content-disposition"]
    assert client.get("/reports/demo/file", params={"path": "../../x.md"}).status_code == 400
    assert client.get("/reports/..%2Flog_dir/files").status_code == 404
    assert {f["path"] for f in client.get("/reports/demo/files").json()} >= {built["path"], built["pdf_path"]}


def test_archived_project_stays_archived_until_restored(client: TestClient) -> None:
    client.post("/sessions", json={"session_id": "old", "goal": "g", "agents": [
        {"agent_id": "w", "role": "literature-survey", "command": "sleep 60"}]})
    archived = lambda: {s["session_id"]: s["archived"] for s in client.get("/sessions/all").json()}["old"]
    assert archived() is False
    assert client.delete("/sessions/old").status_code == 200
    # Opening it reloads it from disk, which must not bring it back.
    assert client.get("/sessions/old").status_code == 200
    assert archived() is True
    assert client.post("/sessions/old/unarchive").status_code == 200
    assert archived() is False


def test_other_websites_cannot_change_anything(client: TestClient) -> None:
    evil = {"Origin": "https://evil.example"}
    assert client.post("/services/searxng/restart", headers=evil).status_code == 403
    assert client.put("/settings", json={"values": {}}, headers=evil).status_code == 403
    assert client.put("/settings", json={"values": {}}, headers={"Origin": "http://localhost:5173"}).status_code == 200


def test_services_and_readiness_share_one_search_probe(client: TestClient) -> None:
    searxng._health_cache.clear()
    found = {"results": [], "unresponsive": [["brave", "CAPTCHA"]]}
    with patch("orchestrator.searxng.discover", return_value=found) as probe:
        report = client.get("/preflight").json()
        services = {s["id"]: s for s in client.get("/services").json()}
        assert probe.call_count == 1
        assert client.post("/services/searxng/test").json()["ok"] is False and probe.call_count == 2
    searxng._health_cache.clear()
    assert report["ready"] is False and "latex" in report["checks"]
    assert services["searxng"]["status"] == "degraded" and "brave" in services["searxng"]["detail"]


def test_machine_and_workforce_endpoints(client: TestClient) -> None:
    system = client.get("/system").json()
    assert system["memory"]["total"] > 0 and system["disk"]["free"] > 0
    assert client.get("/agents").json() == []


# ---------------------------------------------------------------- supporting fixes


def test_event_stats_are_incremental_and_tail_reads_the_end(tmp_path: Path) -> None:
    recorder = Recorder(tmp_path)
    path = _write(tmp_path / "s/events.jsonl", "".join(json.dumps({"timestamp": t}) + "\n" for t in range(1, 5001)))
    assert recorder.event_stats("s") == (5000, 5000.0)
    with path.open("a") as handle:
        handle.write(json.dumps({"timestamp": 9000}) + "\n")
    assert recorder.event_stats("s") == (5001, 9000.0)
    assert [row["timestamp"] for row in _read_jsonl(path, tail=2)] == [5000, 9000]
    assert len(_read_jsonl(path, tail=10_000)) == 5001


def test_search_is_scholarly_first_then_everything() -> None:
    replies = [
        {"results": [], "unresponsive_engines": [["brave", "too many requests"]]},
        {"results": [{"title": "x"}], "unresponsive_engines": []},
    ]
    with patch("orchestrator.searxng.search", side_effect=replies) as search:
        payload, fallback = search_with_fallback("q")
    assert fallback and payload["results"] and payload["unresponsive_engines"] == [["brave", "too many requests"]]
    first, second = search.call_args_list
    assert "arxiv" in first.kwargs["engines"] and "bing" not in first.kwargs["engines"]
    assert not second.kwargs.get("engines")


def test_exec_rule_covers_one_command_only() -> None:
    for command in ("docker exec box bash", "find . -exec sh -c 'x' \\;", "find . -exec grep a {} \\; -exec python x.py {} +"):
        assert classify_risk(command) is Risk.high
    assert classify_risk("find . -exec grep -n 'a|b' {} +; ls out; /envs/python search.py") is not Risk.high


def test_claude_usage_limit_is_recognised_but_prose_is_not() -> None:
    adapter = get_adapter("claude-code")
    assert "limit" in adapter.error_state("work\n  ⎿  You've hit your session limit · resets 3:45pm\n❯")
    assert adapter.error_state("● The paper says models hit a context limit reached at 8k tokens") is None


# ------------------------------------------------------------------ token usage


def _reply(message_id: str, model: str, output: int) -> str:
    return json.dumps({"type": "assistant", "message": {"id": message_id, "model": model, "content": [], "usage": {
        "input_tokens": 2, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 1000, "output_tokens": output}}})


def test_usage_counts_each_reply_once_and_survives_cleanup(client: TestClient, isolated: Path, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(isolated / "claude"))
    client.post("/sessions", json={"session_id": "u", "goal": "g", "agents": [
        {"agent_id": "w", "role": "literature-survey", "command": "sleep 60"}]})
    session = client.app.state.sessions.get("u")
    session.set_devin_session_id("w", "first")
    session.set_devin_session_id("w", "second")
    base = isolated / "claude" / "projects" / "p"
    # One reply spans two lines; the last line is still being written.
    _write(base / "first.jsonl", "\n".join([_reply("a", "big", 10), _reply("a", "big", 10), _reply("b", "big", 5), '{"message": {"usage"']))
    _write(base / "second.jsonl", _reply("c", "small", 1))
    _write(base / "second" / "subagents" / "agent-1.jsonl", _reply("d", "small", 7))
    _write(base / "second" / "subagents" / "agent-1.meta.json", '{"description": "Read papers"}')
    usage = client.get("/sessions/u/usage").json()
    assert usage["total"] == {"input": 8, "cache_write": 400, "cache_read": 4000, "output": 23, "requests": 4}
    assert {m["model"]: m["output"] for m in usage["models"]} == {"big": 15, "small": 8}
    assert [r["subagent"] for r in usage["agents"][0]["rows"]] == [None, None, "Read papers"]
    (base / "first.jsonl").unlink()
    assert client.get("/sessions/u/usage").json()["total"] == usage["total"]
    assert client.get("/usage").json()["total"] == usage["total"]


def test_controller_usage_is_recorded_per_model(tmp_path: Path) -> None:
    recorder = _gate_setup(tmp_path)[0].recorder
    agent = recorder.register_agent("run", "survey", "literature-survey")
    for _ in range(2):
        agent.record_decision({}, {}, usage={"model": "m", "input": 5, "cache_read": 1, "output": 2, "requests": 1})
    agent.record_decision({}, {})
    assert controller_usage(tmp_path / "logs" / "run") == [
        {"model": "m", "input": 10, "cache_write": 0, "cache_read": 2, "output": 4, "requests": 2}]


def test_blocking_hooks_are_off_and_model_caps_subagents(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    for name, hook in (("blocks", "PermissionRequest"), ("harmless", "Stop")):
        _write(tmp_path / name / "hooks" / "hooks.json", json.dumps({"hooks": {hook: [{}]}}))
    _write(tmp_path / "plugins" / "installed_plugins.json", json.dumps({"plugins": {
        name: [{"installPath": str(tmp_path / name)}] for name in ("blocks", "harmless", "missing")}}))
    adapter = ClaudeCodeAdapter()
    ctx = LaunchContext(prompt="p", model="claude-sonnet-5-6")
    argv = adapter.build_argv(ctx)
    assert json.loads(argv[argv.index("--settings") + 1]) == {"enabledPlugins": {"blocks": False}}
    env = adapter.prepare_env({}, ctx)
    assert env["CLAUDE_CODE_SUBAGENT_MODEL"] == "claude-sonnet-5-6" and env["CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION"] == "false"


def test_controller_sends_low_reasoning_and_keeps_usage() -> None:
    controller = LLMController()
    controller._client = Mock()
    answer = Mock(usage=Mock(prompt_tokens=10, completion_tokens=3, prompt_tokens_details=Mock(cached_tokens=4)))
    answer.choices = [Mock(message=Mock(content=json.dumps(
        {"state": "thinking", "action": "wait", "confidence": 1, "risk": "low", "reason": "r"})))]
    controller._client.chat.completions.create.return_value = answer
    with patch.object(settings, "llm_base_url", "https://openrouter.ai/api/v1"), \
            patch.object(settings, "llm_reasoning_effort", "low"):
        assert controller.decide({}, "", "").reason == "r"
    assert controller._client.chat.completions.create.call_args.kwargs["extra_body"] == {"reasoning": {"effort": "low"}}
    usage = controller.take_usage()
    assert (usage["input"], usage["cache_read"], usage["output"]) == (6, 4, 3)
    assert controller.take_usage() is None


def test_controller_uses_claude_when_the_endpoint_has_no_credit(tmp_path: Path, monkeypatch) -> None:
    fake = tmp_path / "claude"
    answer = {"state": "waiting_for_input", "action": "press_enter", "confidence": 1, "risk": "low", "reason": "ok"}
    fake.write_text("#!/bin/sh\ncat > /dev/null\ncat <<'EOF'\n" + json.dumps({
        "result": "```json\n" + json.dumps(answer) + "\n```", "usage": {"input_tokens": 2, "output_tokens": 5}}) + "\nEOF\n")
    fake.chmod(0o755)
    monkeypatch.setenv("DEVIN_ORCH_CLAUDE_CODE_COMMAND", str(fake))
    controller = LLMController()
    controller._client = Mock()
    controller._client.chat.completions.create.side_effect = APIStatusError(
        "no credit", response=httpx.Response(402, request=httpx.Request("POST", "http://x")), body=None)
    with patch.object(settings, "llm_model", "other/model"), patch.object(settings, "llm_fallback_model", "claude-haiku-5-5"):
        for _ in range(2):
            assert controller.decide({}, "", "").reason == "ok"
            assert controller.take_usage()["model"] == "claude-haiku-5-5"
        assert controller._client.chat.completions.create.call_count == 1
        fake.write_text("#!/bin/sh\ncat > /dev/null\necho not logged in >&2\nexit 1\n")
        assert "not logged in" in controller.decide({}, "", "").reason


@pytest.mark.parametrize("field, value, accepted", [("state", "working", True), ("action", "approve_all", False), ("risk", "fine", False)])
def test_only_the_state_label_is_lenient(field: str, value: str, accepted: bool) -> None:
    answer = {"state": "thinking", "action": "wait", "confidence": 1, "risk": "low", "reason": "r"} | {field: value}
    controller = LLMController()
    with patch.object(controller, "_answer", return_value=json.dumps(answer)):
        assert (controller.decide({}, "", "").reason == "r") is accepted


@pytest.mark.parametrize("body", [{}, {"action": "press_key", "key": "escape"}, {"type": "send_line"}, {"type": "press_key"}])
def test_malformed_terminal_input_is_refused(client: TestClient, body: dict) -> None:
    client.post("/sessions", json={"session_id": "i", "goal": "g", "agents": [
        {"agent_id": "w", "role": "literature-survey", "command": "sleep 60"}]})
    with patch.object(client.app.state.orch, "manual_input", create=True) as sent:
        assert client.post("/sessions/i/agents/w/input", json=body).status_code == 422
    sent.assert_not_called()


def test_stalled_agent_is_reported_and_cleared(tmp_path: Path) -> None:
    session, orch = _gate_setup(tmp_path)[:2]
    aid = "survey"
    mem = session.get_agent(aid)
    mem.devin_session_id, mem.status, mem.started_at = "x", AgentStatus.running, 1.0
    adapter = type("A", (), {"last_activity": lambda self, sid: self.at})()
    adapter.at = time.time() - 3600
    orch._check_stall(session, aid, adapter)
    assert "60 minutes" in mem.attention
    adapter.at = time.time()
    orch._check_stall(session, aid, adapter)
    assert mem.attention is None
