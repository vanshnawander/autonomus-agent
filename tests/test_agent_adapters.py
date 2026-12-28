"""CLI adapter plugins: launch flags, dialogs, menus, session ids, markers."""
from __future__ import annotations

import json
import os
import shlex
import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from orchestrator.agents import LaunchContext, get_adapter, list_adapters
from orchestrator.agents.codex import CodexAdapter
from orchestrator.agents.opencode import OpenCodeAdapter
from orchestrator.control_loop import Orchestrator
from orchestrator.markers import _APPROVE_RE, _DONE_RE, _QUESTION_RE, _REJECT_RE
from orchestrator.pty_manager import PTYManager
from orchestrator.safety import SafetyGate
from orchestrator.schemas import ActionType, AgentState, AgentStatus, ControllerDecision, Risk
from orchestrator.session_store import SessionStore

# Screens captured from the real CLIs (Claude Code 2.1, Codex 0.164).
CLAUDE_TRUST_NO = """\
 Quick safety check: Is this a project you created or one you trust?
 Claude Code'll be able to read, edit, and execute files here.
 ❯ No, exit
   Yes, I trust this folder
 Enter to confirm · Esc to cancel"""
CLAUDE_TRUST_YES = CLAUDE_TRUST_NO.replace("❯ No, exit", "  No, exit").replace(
    "   Yes, I trust", " ❯ Yes, I trust"
)
CODEX_UPDATE = """\
› 1. Update now (runs `sh -c 'curl -fsSL https://chatgpt.com/codex/install.sh | sh'`)
  2. Skip
  3. Skip until next version
  enter continue · esc skip"""
CODEX_TRUST = """\
  Trust this folder? Codex can read, edit, and run files here.
› 1. Trust and continue
  2. Back to Agent Command Center
  enter continue · esc back"""
CLAUDE_MENU = """\
 Bash command
   pip install numpy
 Do you want to proceed?
 ❯ 1. Yes
   2. Yes, and don't ask again for pip install commands in this project
   3. No, and tell Claude what to do differently (esc)"""
# Captured from OpenCode 2.4 (1.x labels the middle button "Allow always").
OPENCODE_MENU = """\
  ┃  ⠇ python3 -c "print(6*7)"
  ┃
  ┃  △ Permission required
  ┃
  ┃  $ python3 -c "print(6*7)"
  ┃
  ┃   Allow once   Always allow   Reject                  ctrl+f fullscreen  ⇆ select  enter confirm"""
OPENCODE_EXPIRED_KEY = """\
  ┃  Smoke test. Reply with the single word hi.
  ┃

     Error: This API key has expired. Create a new API key in OpenCode Console and replace it in your client or secret
     store. Signing in again will not renew this key. Manage your API keys at https://opencode.ai/console/account#api-
     keys.

     Build · Iceman Free · 491ms

  ┃
  ┃
  ┃  Build · MiMo-V2.6-Flash Free OpenCode"""
OPENCODE_RETRYING = """\
  ┃  literature/search_log.jsonl. Use it for discovery; primary-source retrieval remains a separate verified step.
  ┃

     ⚠ Retrying in 2s · attempt 6 · Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model
     requests per day: https://openrouter.ai/settings/credits

     Build · Nemotron 3 Ultra (free)

  ┃
  ┃  Build · Nemotron 3 Ultra (free) OpenRouter
  ╹▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀
   ⬝⬝⬝⬝⬝■■■ esc interrupt                                              $0.00  ctrl+p commands"""
CODEX_MENU = """\
  Would you like to run the following command?
  $ pip install numpy
› 1. Yes, proceed (y)
  2. Yes, and don't ask again for this command (p)
  3. No, and tell Codex what to do differently (esc)"""


def test_registry_has_builtin_plugins_and_aliases():
    names = {adapter.name for adapter in list_adapters()}
    assert {"devin", "opencode", "codex", "claude-code"} <= names
    assert get_adapter("claude").name == "claude-code"
    assert get_adapter("OpenCode").name == "opencode"
    with pytest.raises(KeyError):
        get_adapter("nope")


@pytest.mark.parametrize("cli", ["devin", "opencode", "codex", "claude-code"])
def test_build_command_round_trips_awkward_prompts(cli):
    prompt = "Line one\n'quoted' \"double\" back\\slash $HOME `tick`"
    argv = shlex.split(PTYManager.build_command(prompt, cli=cli, cwd="/w"))
    assert argv[-1] == prompt


def test_claude_launch_assigns_and_resumes_session_ids():
    adapter = get_adapter("claude-code")
    fresh = adapter.build_argv(LaunchContext(prompt="p", new_session_id="abc", model="opus"))
    assert fresh[fresh.index("--session-id") + 1] == "abc"
    assert fresh[fresh.index("--model") + 1] == "opus"
    assert fresh[fresh.index("--permission-mode") + 1] == "acceptEdits"
    assert fresh[-2:] == ["--", "p"]
    resumed = adapter.build_argv(LaunchContext(prompt="p", resume_session_id="abc", new_session_id="zzz"))
    assert "--resume" in resumed and "--session-id" not in resumed
    with patch.dict(os.environ, {"DEVIN_ORCH_CLAUDE_CODE_EXTRA_ARGS": "--dangerously-skip-permissions --verbose"}):
        argv = adapter.build_argv(LaunchContext(prompt="p"))
    assert "--dangerously-skip-permissions" not in argv and "--verbose" in argv


def test_claude_env_drops_parent_session_markers():
    env = {"CLAUDECODE": "1", "CLAUDE_CODE_CHILD_SESSION": "1", "CLAUDE_CODE_USE_BEDROCK": "1", "PATH": "/bin"}
    cleaned = get_adapter("claude-code").prepare_env(dict(env), LaunchContext(prompt=""))
    assert "CLAUDECODE" not in cleaned and "CLAUDE_CODE_CHILD_SESSION" not in cleaned
    assert cleaned["CLAUDE_CODE_USE_BEDROCK"] == "1"


def test_codex_launch_is_sandboxed_and_never_self_updates():
    adapter = get_adapter("codex")
    argv = adapter.build_argv(LaunchContext(prompt="p", cwd="/w"))
    assert argv[argv.index("--sandbox") + 1] == "workspace-write"
    assert argv[argv.index("--ask-for-approval") + 1] == "on-request"
    assert "check_for_update_on_startup=false" in argv
    assert argv[argv.index("--cd") + 1] == "/w"
    resumed = adapter.build_argv(LaunchContext(prompt="p", resume_session_id="u-1"))
    assert resumed[1:3] == ["resume", "u-1"]


@pytest.fixture
def opencode_major(monkeypatch):
    """Pin the detected OpenCode major version so tests never run the real CLI."""
    def pin(major: int):
        monkeypatch.setattr(OpenCodeAdapter, "major_version", lambda self: major)
        return get_adapter("opencode")
    return pin


def test_opencode_v2_launch_uses_private_server_and_config_model(opencode_major):
    adapter = opencode_major(2)
    ctx = LaunchContext(prompt="p", resume_session_id="ses_1", model="a/b")
    argv = adapter.build_argv(ctx)
    # The shared background service ignores this agent's environment, which
    # would drop the permission policy; the v2 TUI also rejects --model.
    assert argv[1] == "--standalone" and "--model" not in argv
    assert argv[argv.index("--session") + 1] == "ses_1"
    assert argv[-2:] == ["--prompt", "p"]
    config = json.loads(adapter.prepare_env({}, ctx)["OPENCODE_CONFIG_CONTENT"])
    assert config["model"] == "a/b"
    assert config["permission"]["bash"]["*"] == "ask"
    assert config["permission"]["bash"]["ls *"] == "allow"
    # A user-supplied policy is kept; only the model is added to it.
    custom = json.loads(adapter.prepare_env(
        {"OPENCODE_CONFIG_CONTENT": '{"permission": {"bash": "deny"}}'}, ctx)["OPENCODE_CONFIG_CONTENT"])
    assert custom == {"permission": {"bash": "deny"}, "model": "a/b", "agents": {"build": {"model": "a/b"}}}
    # The default `model` loses to the TUI's recently-used list; the agent-level one does not.
    assert config["agents"]["build"]["model"] == "a/b"
    assert adapter.prepare_env({"OPENCODE_CONFIG_CONTENT": "not json"}, ctx)[
        "OPENCODE_CONFIG_CONTENT"] == "not json"


def test_opencode_v1_launch_keeps_model_flag(opencode_major):
    adapter = opencode_major(1)
    ctx = LaunchContext(prompt="p", model="a/b")
    argv = adapter.build_argv(ctx)
    assert "--standalone" not in argv
    assert argv[argv.index("--model") + 1] == "a/b"
    assert "model" not in json.loads(adapter.prepare_env({}, ctx)["OPENCODE_CONFIG_CONTENT"])
    assert adapter.prepare_env({"OPENCODE_CONFIG_CONTENT": "{}"}, ctx)["OPENCODE_CONFIG_CONTENT"] == "{}"


def test_opencode_extra_args_cannot_bypass_permissions(opencode_major, monkeypatch):
    adapter = opencode_major(2)
    monkeypatch.setenv(
        "DEVIN_ORCH_OPENCODE_EXTRA_ARGS", "--auto --server http://x --server=http://y --log-level debug")
    argv = adapter.build_argv(LaunchContext(prompt="p"))
    assert "--auto" not in argv and not any(arg.startswith("--server") or arg.startswith("http") for arg in argv)
    assert argv[argv.index("--log-level") + 1] == "debug"


def test_opencode_export_command_follows_version(opencode_major, tmp_path):
    for major, expected in ((1, ["opencode", "export", "ses_1"]),
                            (2, ["opencode", "--standalone", "session", "export", "ses_1"])):
        adapter = opencode_major(major)
        with patch("orchestrator.agents.opencode.subprocess.run") as run:
            run.return_value = MagicMock(returncode=0, stdout='{"info": {}}')
            assert adapter.export_trace("ses_1", None, tmp_path / f"{major}.json") is not None
        assert run.call_args.args[0] == expected


def test_opencode_permission_prompt_is_detected():
    adapter = get_adapter("opencode")
    menu = adapter.menu_state(OPENCODE_MENU)
    assert menu.active and menu.approve_selected and "python3" in menu.excerpt
    assert not adapter.menu_state("┃  Build · Nemotron 3 Ultra (free) OpenRouter").active


def test_opencode_reports_failed_turn_but_not_recovered_one():
    adapter = get_adapter("opencode")
    assert adapter.error_state(OPENCODE_EXPIRED_KEY).startswith("This API key has expired.")
    assert "Manage your API keys at https://opencode.ai/console/" in adapter.error_state(OPENCODE_EXPIRED_KEY)
    recovered = OPENCODE_EXPIRED_KEY + """
  ┃
  ┃  try again
  ┃

     + 1 command, 1 edit, 3 thoughts

     AGENT_DONE methodology

     Build · Nemotron 3 Ultra (free) · 11.2s · 47.7 tok/s
"""
    assert adapter.error_state(recovered) is None
    # After its own retries are exhausted OpenCode ends the turn; long turns print `1m 26s`.
    gave_up = OPENCODE_EXPIRED_KEY.replace("· 491ms", "· 1m 26s").replace(
        "This API key has expired.", "Rate limit exceeded: free-models-per-day.")
    assert adapter.error_state(gave_up).startswith("Rate limit exceeded: free-models-per-day.")
    assert adapter.error_state(OPENCODE_MENU) is None
    assert get_adapter("codex").error_state(OPENCODE_EXPIRED_KEY) is None


def test_opencode_reports_endless_provider_retries():
    adapter = get_adapter("opencode")
    assert adapter.error_state(OPENCODE_RETRYING.replace("attempt 6", "attempt 2")) is None  # may still recover
    message = adapter.error_state(OPENCODE_RETRYING)
    assert message.startswith("still failing after 6 retries: Rate limit exceeded: free-models-per-day.")
    assert "requests per day" in message and "Build" not in message


def test_endless_retry_pauses_agent_and_recovery_resumes_it():
    orch, session, terminal, stop, stop_on = _loop_harness("opencode", OPENCODE_RETRYING)
    stop_on("agent_cli_error_cleared")
    emit = session.emit

    def recover_after_escalation(event):
        if event.type == "agent_attention":
            # Same failure with a higher attempt number must not be reported twice;
            # then the provider recovers and the banner goes away.
            terminal.capture_visible_screen.side_effect = [
                OPENCODE_RETRYING.replace("attempt 6", "attempt 7"), "  ┃  working   esc interrupt",
            ]
        emit(event)

    session.emit = recover_after_escalation
    orch._control_loop(session, "w", stop)
    mem = session.get_agent("w")
    assert [e.type for e in session.events if e.type.startswith("agent_cli_error")] == [
        "agent_cli_error", "agent_cli_error_cleared"]
    assert mem.status == AgentStatus.running and mem.attention is None
    orch.controller.decide.assert_not_called()


def _loop_harness(cli: str, screen: str):
    """A running agent with a mocked terminal that is idle on ``screen``."""
    import threading

    sessions = SessionStore()
    session = sessions.create(f"loop-{cli}", "goal", [], [("w", "methodology", None, None)], agent_cli=cli)
    session.get_agent("w").devin_session_id = "known"
    session.set_status("w", AgentStatus.running)
    terminal = MagicMock()
    terminal.is_alive.return_value = True
    terminal.read_available.return_value = ""
    terminal.capture_visible_screen.return_value = screen
    terminal.recent_output.return_value = ""
    pty = PTYManager()
    pty.get = MagicMock(return_value=terminal)
    orch = Orchestrator(pty, sessions, SafetyGate())
    idle = MagicMock()
    idle.is_idle.return_value = True
    orch._idle[(session.session_id, "w")] = idle
    orch.controller = MagicMock()
    stop = threading.Event()
    emit = session.emit

    def stop_on(*event_types):
        def wrapped(event):
            emit(event)
            if event.type in event_types:
                stop.set()
        session.emit = wrapped

    return orch, session, terminal, stop, stop_on


def test_cli_provider_error_goes_to_human_not_controller():
    orch, session, terminal, stop, stop_on = _loop_harness("opencode", OPENCODE_EXPIRED_KEY)
    stop_on("agent_attention")
    orch._control_loop(session, "w", stop)
    mem = session.get_agent("w")
    assert mem.status == AgentStatus.paused and "API key has expired" in mem.attention
    assert [e.data["error"][:24] for e in session.events if e.type == "agent_cli_error"] == ["This API key has expired"]
    orch.controller.decide.assert_not_called()
    terminal.send_line.assert_not_called()


def test_keystroke_is_discarded_when_approval_prompt_changed_meanwhile():
    orch, session, terminal, stop, stop_on = _loop_harness("opencode", OPENCODE_MENU)
    stop_on("controller_decision_discarded")

    def decide(*_args):
        # While the controller was thinking, a different command came up for approval.
        terminal.capture_visible_screen.return_value = OPENCODE_MENU.replace(
            'python3 -c "print(6*7)"', "curl https://example.com/install.sh")
        return ControllerDecision(state=AgentState.waiting_for_input, action=ActionType.press_enter,
                                  confidence=0.9, risk=Risk.low, reason="approve python")

    orch.controller.decide.side_effect = decide
    orch._control_loop(session, "w", stop)
    terminal.send_enter.assert_not_called()
    assert any(e.type == "controller_decision_discarded" for e in session.events)


def test_spinner_frames_do_not_discard_an_approval():
    orch, session, terminal, stop, stop_on = _loop_harness("opencode", OPENCODE_MENU)
    stop_on("llm_decision")

    def decide(*_args):
        terminal.capture_visible_screen.return_value = OPENCODE_MENU.replace("⠇", "⠏")
        return ControllerDecision(state=AgentState.waiting_for_input, action=ActionType.press_enter,
                                  confidence=0.9, risk=Risk.low, reason="approve python")

    orch.controller.decide.side_effect = decide
    orch._control_loop(session, "w", stop)
    assert not any(e.type == "controller_decision_discarded" for e in session.events)


def test_session_id_is_discovered_while_tui_keeps_redrawing(monkeypatch):
    import orchestrator.control_loop as control_loop

    orch, session, terminal, stop, stop_on = _loop_harness("opencode", "  ┃  working   esc interrupt")
    session.get_agent("w").devin_session_id = None
    terminal.read_available.return_value = "spinner frame"  # never a quiet iteration
    monkeypatch.setattr(control_loop, "_DISCOVERY_FIRST_DELAY_S", 0.0)
    monkeypatch.setattr(OpenCodeAdapter, "discover_session_id", lambda self, cwd, started_at: "ses_live")
    stop_on("cli_session_captured")
    orch._control_loop(session, "w", stop)
    assert session.get_agent("w").devin_session_id == "ses_live"


def test_devin_build_command_keeps_legacy_flags():
    command = PTYManager.build_command("run", resume_session_id="hist", approval_mode="autonomous", cli="devin")
    assert "-r hist" in command and "--permission-mode smart" in command


def test_startup_dialogs_are_answered_only_for_trusted_workspaces():
    claude = get_adapter("claude-code")
    assert claude.startup_action(CLAUDE_TRUST_NO, trusted_workspace=True).keys == ("\x1b[B",)
    assert claude.startup_action(CLAUDE_TRUST_YES, trusted_workspace=True).keys == ("\r",)
    assert claude.startup_action(CLAUDE_TRUST_NO, trusted_workspace=False) is None
    codex = get_adapter("codex")
    # The update prompt is skipped even outside the workspace: its default runs an installer.
    assert codex.startup_action(CODEX_UPDATE, trusted_workspace=False).keys == ("\x1b",)
    assert codex.startup_action(CODEX_TRUST, trusted_workspace=True).keys == ("\r",)
    assert codex.startup_action(CODEX_TRUST, trusted_workspace=False) is None


def test_approval_menus_detect_one_time_option():
    claude = get_adapter("claude-code").menu_state(CLAUDE_MENU)
    assert claude.active and claude.approve_selected and "pip install" in claude.excerpt
    moved = get_adapter("claude-code").menu_state(
        CLAUDE_MENU.replace("❯ 1. Yes", "  1. Yes").replace("   2. Yes, and", " ❯ 2. Yes, and")
    )
    assert moved.active and not moved.approve_selected
    codex = get_adapter("codex").menu_state(CODEX_MENU)
    assert codex.active and codex.approve_selected
    assert not get_adapter("codex").menu_state("› Ask Codex to do anything").active
    devin = get_adapter("devin").menu_state("❭ 1 Yes  (Approve once)\nselect confirm")
    assert devin.active and devin.approve_selected


def test_controller_cannot_confirm_dont_ask_again_option():
    sessions = SessionStore()
    session = sessions.create(
        "menu-claude", "goal", [], [("worker", "experiment-executor", None, None, None, "claude-code")],
    )
    pty = PTYManager()
    fake = MagicMock()
    fake.is_alive.return_value = True
    pty.get = MagicMock(return_value=fake)
    orch = Orchestrator(pty, sessions, SafetyGate())
    decision = ControllerDecision(
        state=AgentState.waiting_for_input, action=ActionType.press_enter,
        confidence=0.9, risk=Risk.low, reason="approve",
    )
    fake.capture_visible_screen.return_value = CLAUDE_MENU
    orch._execute_decision(session, "worker", decision)
    fake.send_enter.assert_called_once_with()
    fake.reset_mock()
    fake.capture_visible_screen.return_value = CLAUDE_MENU.replace("❯ 1. Yes", "  1. Yes").replace(
        "   2. Yes, and", " ❯ 2. Yes, and"
    )
    orch._execute_decision(session, "worker", decision)
    fake.send_enter.assert_not_called()


@pytest.mark.parametrize("line", [
    "AGENT_DONE methodology",
    "● AGENT_DONE methodology",
    "⏺ AGENT_DONE methodology",
    "• AGENT_DONE methodology",
    "  ┃  AGENT_DONE methodology   ",
])
def test_done_marker_accepts_tui_decorations(line):
    match = _DONE_RE.search(line)
    assert match and match.group(1) == "methodology"


@pytest.mark.parametrize("line", [
    "❯ AGENT_DONE methodology",
    "> AGENT_DONE methodology",
    "print exactly `AGENT_DONE methodology`",
    "Then print AGENT_DONE methodology.",
])
def test_done_marker_rejects_echoed_or_inline_text(line):
    assert _DONE_RE.search(line) is None


def test_gate_and_question_markers_with_decorations():
    assert _APPROVE_RE.search("● APPROVE methodology").group(1) == "methodology"
    reject = _REJECT_RE.search("┃  REJECT methodology: missing seeds ┃")
    assert reject.group(1) == "methodology" and reject.group(2) == "missing seeds"
    assert _QUESTION_RE.search("• AGENT_QUESTION: which GPU?").group(1) == "which GPU?"


def test_codex_discovers_rollout_for_workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    started = time.time()
    day = tmp_path / "sessions" / time.strftime("%Y/%m/%d")
    day.mkdir(parents=True)
    for sid, cwd in (("other-id", "/elsewhere"), ("wanted-id", str(tmp_path / "ws"))):
        (day / f"rollout-x-{sid}.jsonl").write_text(
            json.dumps({"type": "session_meta", "payload": {"id": sid, "cwd": cwd}}) + "\n"
        )
    assert CodexAdapter().discover_session_id(str(tmp_path / "ws"), started) == "wanted-id"
    assert CodexAdapter().discover_session_id(str(tmp_path / "ws"), started + 3600) is None
    dest = CodexAdapter().export_trace("wanted-id", None, tmp_path / "out" / "t.json")
    assert dest and dest.read_text().startswith("{")


def test_opencode_discovers_newest_session_in_workspace(monkeypatch):
    started = time.time()
    rows = [
        {"id": "ses_old", "created": (started - 600) * 1000, "directory": "/ws"},
        {"id": "ses_other", "created": started * 1000 + 50, "directory": "/other"},
        {"id": "ses_new", "created": started * 1000 + 100, "directory": "/ws"},
    ]
    monkeypatch.setattr(OpenCodeAdapter, "_run_json", staticmethod(lambda *a, **k: rows))
    assert OpenCodeAdapter().discover_session_id("/ws", started) == "ses_new"


def test_status_change_is_not_a_new_attempt():
    sessions = SessionStore()
    session = sessions.create("attempts", "goal", [], [("a", "literature-survey", None, None)])
    session.mark_started("a")
    started = session.get_agent("a").started_at
    session.set_status("a", AgentStatus.paused)
    session.set_status("a", AgentStatus.running)
    mem = session.get_agent("a")
    assert mem.attempt_count == 1 and mem.started_at == started


def test_claude_agent_is_resumable_from_launch(monkeypatch):
    sessions = SessionStore()
    session = sessions.create(
        "claude-launch", "goal", [], [("lit", "literature-survey", None, None)], agent_cli="claude-code",
    )
    monkeypatch.setattr(type(get_adapter("claude-code")), "is_installed", lambda self: True)
    orch = Orchestrator(PTYManager(), sessions, SafetyGate())
    seen = {}

    def fake_build(prompt, **kwargs):
        seen.update(kwargs)
        return "true"

    with patch.object(PTYManager, "build_command", side_effect=fake_build):
        orch.start_agent(session, "lit")
    try:
        assert seen["cli"] == "claude-code" and seen["new_session_id"]
        assert session.get_agent("lit").devin_session_id == seen["new_session_id"]
        started = [e for e in session.events if e.type == "agent_started"][-1]
        assert started.data["cli"] == "claude-code"
    finally:
        orch.shutdown()


def test_missing_cli_fails_launch_clearly(monkeypatch):
    sessions = SessionStore()
    session = sessions.create("no-cli", "goal", [], [("lit", "literature-survey", None, None)], agent_cli="codex")
    monkeypatch.setattr(type(get_adapter("codex")), "is_installed", lambda self: False)
    with pytest.raises(RuntimeError, match="Codex CLI is not installed"):
        Orchestrator(PTYManager(), sessions, SafetyGate()).start_agent(session, "lit")


def test_ask_human_sets_attention_until_human_input():
    sessions = SessionStore()
    session = sessions.create("attention", "goal", [], [("w", "methodology", None, None)])
    pty = PTYManager()
    fake = MagicMock()
    fake.is_alive.return_value = True
    pty.get = MagicMock(return_value=fake)
    orch = Orchestrator(pty, sessions, SafetyGate())
    orch._execute_decision(session, "w", ControllerDecision(
        state=AgentState.needs_human, action=ActionType.ask_human, risk=Risk.unknown,
        reason="Which dataset split should be held out?",
    ))
    assert session.get_agent("w").attention == "Which dataset split should be held out?"
    assert any(e.type == "agent_attention" for e in session.events)
    orch.force_input(session, "w", ActionType.send_line, text="use split B")
    assert session.get_agent("w").attention is None


def test_menu_approval_question_shows_terminal_excerpt():
    gate = SafetyGate(allow_auto_approve=False)
    decision = ControllerDecision(
        state=AgentState.waiting_for_input, action=ActionType.press_enter, risk=Risk.medium, reason="r",
    )
    ok, item = gate.check("s", "a", decision, terminal_context=CODEX_MENU, screen_excerpt=CODEX_MENU)
    assert not ok and "pip install numpy" in item.question and "<press_enter>" in item.question


def test_api_lists_clis_and_rejects_unusable_ones(monkeypatch, tmp_path):
    from orchestrator import app as app_module
    from orchestrator.config import settings

    monkeypatch.setattr(settings, "workspace_root", tmp_path)
    client = TestClient(app_module.build_app())
    body = client.get("/agent-clis").json()
    assert {c["name"] for c in body["clis"]} >= {"devin", "opencode", "codex", "claude-code"}
    assert all("capabilities" in c for c in body["clis"])
    request = {
        "session_id": "cli-check", "goal": "g", "approval_mode": "manual",
        "agents": [{"agent_id": "lit", "role": "literature-survey"}],
    }
    unknown = client.post("/sessions", json={**request, "agent_cli": "nonexistent"})
    assert unknown.status_code == 400 and "unknown agent CLI" in unknown.json()["detail"]
    monkeypatch.setattr(type(get_adapter("opencode")), "is_installed", lambda self: False)
    missing = client.post("/sessions", json={**request, "agent_cli": "opencode"})
    assert missing.status_code == 400 and "not installed" in missing.json()["detail"]
    assert not (tmp_path / "cli-check").exists()


def test_agent_question_reported_once_and_does_not_hide_verdicts():
    sessions = SessionStore()
    session = sessions.create(
        "question", "goal", [],
        [("m", "methodology", None, None), ("c", "critic", None, None), ("r", "reviewer", None, None)],
    )
    session.stage_index = session.pipeline.index("critic")
    pty = PTYManager()
    fake = MagicMock()
    fake.recent_output.return_value = ""
    fake.capture_visible_screen.return_value = "● AGENT_QUESTION: which seed?"
    pty.get = MagicMock(return_value=fake)
    orch = Orchestrator(pty, sessions, SafetyGate())
    orch._check_markers(session, "c", fake, MagicMock())
    orch._check_markers(session, "c", fake, MagicMock())
    assert [e.type for e in session.events].count("agent_question") == 1
    assert session.get_agent("c").attention == "which seed?"
    fake.capture_visible_screen.return_value = "● AGENT_QUESTION: which seed?\n● APPROVE methodology"
    with patch.object(orch, "_handle_handoff") as handoff:
        orch._check_markers(session, "c", fake, MagicMock())
    handoff.assert_called_once()
    assert handoff.call_args.kwargs["kind"] == "approve"


# Screens captured from Antigravity CLI 1.6.4.
AGY_TRUST = """\
Accessing workspace:
/w
Do you trust the contents of this project?
Antigravity CLI requires permission to read, edit, and execute files here.
> Yes, I trust this folder
  No, exit
  ↑/↓ Navigate · enter Confirm"""
AGY_MENU = """\
Antigravity CLI 1.6.4
> Run the shell command `curl -sI https://example.com | head -1`
● Ran (curl -sI https://example.com | head -1) (ctrl+o to expand)
Command
────────────────────────────────────────
Requesting permission for:
   curl -sI https://example.com | head -1
Run this command?
> 1. Yes, run command
  2. Yes, and always allow in this conversation for commands that start with 'curl -sI https://example.com'
  3. Yes, and always allow for commands that start with 'curl -sI https://example.com' (Persist to settings.json)
  4. No, cancel
  ↑/↓ Navigate · tab Amend · ctrl+g edit/expand command
esc to cancel                                       accept-edits · Gemini Hydrogen · low · ⚑ 1 needs you"""
AGY_STALLED = """\
Antigravity CLI 1.6.4
⚠ Sign-in update needed
  ⎿  Your sign-in is missing permissions that are now required, so some requests may fail. Run /logout to sign in again.
⢿ Model unavailable (attempt 2/9), retrying in 48s...
esc to cancel                                       accept-edits · Gemini Helium · high"""
AGY_DONE = """\
Antigravity CLI 1.6.4
⚠ Sign-in update needed
  ⎿  Your sign-in is missing permissions that are now required, so some requests may fail. Run /logout to sign in again.
● Ran (curl -sI https://example.com | head -1) (ctrl+o to expand)
  HTTP/2 200
  AGENT_DONE
? for shortcuts                                     accept-edits · Gemini Hydrogen · low"""


def test_antigravity_registered_with_aliases():
    assert get_adapter("agy").name == "antigravity" and get_adapter("antigravity").command() == "agy"


def test_antigravity_launch_resumes_and_cannot_skip_permissions():
    adapter = get_adapter("antigravity")
    argv = adapter.build_argv(LaunchContext(prompt="p q", model="gemini-4-hydrogen-low"))
    assert argv[:1] == ["agy"] and argv[argv.index("--mode") + 1] == "accept-edits"
    assert argv[argv.index("--model") + 1] == "gemini-4-hydrogen-low" and argv[-2:] == ["--prompt-interactive", "p q"]
    assert "--conversation" not in argv
    assert adapter.build_argv(LaunchContext(prompt="p", resume_session_id="abc"))[:3] == ["agy", "--conversation", "abc"]
    with patch.dict(os.environ, {"DEVIN_ORCH_ANTIGRAVITY_EXTRA_ARGS": "--dangerously-skip-permissions -p --effort low", "DEVIN_ORCH_ANTIGRAVITY_MODE": "auto"}):
        argv = adapter.build_argv(LaunchContext(prompt="p"))
    assert "--dangerously-skip-permissions" not in argv and "-p" not in argv and "--effort" in argv
    assert argv[argv.index("--mode") + 1] == "accept-edits"


def test_antigravity_trust_dialog_is_answered_once_and_only_in_the_workspace():
    adapter = get_adapter("antigravity")
    assert adapter.startup_action(AGY_TRUST, trusted_workspace=False) is None
    assert adapter.startup_action(AGY_TRUST, trusted_workspace=True).keys == ("\r",)
    assert adapter.startup_action(AGY_TRUST.replace("> Yes", "  Yes").replace("  No, exit", "> No, exit"), True).keys == ("\x1b[A",)
    # The dialog stays on screen once answered, with the banner drawn under it.
    assert adapter.startup_action(AGY_TRUST + "\n" + AGY_DONE, trusted_workspace=True) is None


def test_antigravity_menu_selects_one_time_approval_only():
    adapter = get_adapter("antigravity")
    state = adapter.menu_state(AGY_MENU)
    assert state.active and state.approve_selected
    assert state.request == "curl -sI https://example.com | head -1"
    assert not adapter.menu_state(AGY_MENU.replace("> 1. Yes", "  1. Yes").replace("  3. Yes", "> 3. Yes")).approve_selected
    assert not adapter.menu_state(AGY_DONE).active and not adapter.menu_state(AGY_STALLED).active


def test_antigravity_busy_and_errors():
    adapter = get_adapter("antigravity")
    assert adapter.busy(AGY_STALLED) and not adapter.busy(AGY_DONE)
    assert adapter.error_state(AGY_STALLED).startswith("Model unavailable")
    # The sign-in warning is shown above work that succeeds.
    assert adapter.error_state(AGY_DONE) is None


def test_antigravity_finds_and_exports_its_conversation(tmp_path):
    import time
    root = tmp_path / "conversations"
    root.mkdir()
    (root / "old.db").write_bytes(b"x")
    os.utime(root / "old.db", (1, 1))
    (root / "abc.db").write_bytes(b"data")
    adapter = get_adapter("antigravity")
    with patch.dict(os.environ, {"ANTIGRAVITY_HOME": str(tmp_path)}):
        assert adapter.discover_session_id(None, time.time() - 30) == "abc"
        assert adapter.discover_session_id(None, None) is None
        assert adapter.export_trace("abc", None, tmp_path / "out" / "t.db").read_bytes() == b"data"
        assert adapter.export_trace("missing", None, tmp_path / "x.db") is None
