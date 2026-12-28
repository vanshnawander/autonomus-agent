"""Regressions for terminal submission and controller recovery."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from orchestrator.control_loop import Orchestrator
from orchestrator.llm_controller import LLMController
from orchestrator.pty_manager import PTYSession
from orchestrator.schemas import ActionType, AgentStatus, FeedbackMode
from orchestrator.session_store import SessionStore


def make_orchestrator():
    session = SessionStore().create("reliability", "goal", [], [("worker", "methodology", None, None)])
    terminal = Mock()
    terminal.is_alive.return_value = True
    orch = Orchestrator.__new__(Orchestrator)
    orch.pty = Mock()
    orch.pty.get.return_value = terminal
    orch.recorder = None
    orch._idle = {}
    orch._input_versions = {}
    orch._report_failures = {}
    return orch, session, terminal


def test_send_line_submits_carriage_return():
    terminal = PTYSession("worker", "unused")
    terminal.child = Mock()
    terminal.send_line("continue")
    assert [call.args for call in terminal.child.send.call_args_list] == [("continue",), ("\r",)]
    terminal.child.sendline.assert_not_called()


def test_manual_input_resumes_paused_and_resets_streaks():
    orch, session, terminal = make_orchestrator()
    mem = session.get_agent("worker")
    session.set_status("worker", AgentStatus.paused)
    mem.idle_wait_streak = 15
    mem.low_confidence_streak = 3
    orch.force_input(session, "worker", ActionType.send_line, text="continue")
    terminal.resume.assert_called_once()
    terminal.send_line.assert_called_once_with("continue")
    assert mem.status == AgentStatus.running
    assert mem.idle_wait_streak == mem.low_confidence_streak == 0


def test_interrupt_feedback_to_dead_agent_is_queued():
    orch, session, terminal = make_orchestrator()
    terminal.is_alive.return_value = False
    orch.inject_feedback(session, "worker", "continue", FeedbackMode.interrupt)
    terminal.send_ctrl_c.assert_not_called()
    terminal.send_line.assert_not_called()
    assert session.get_agent("worker").pending_feedback == ["[interrupt] continue"]
    assert session.events[-1].type == "feedback_queued"
    assert session.events[-1].data["delivered"] is False


def test_interrupt_feedback_resumes_and_submits(monkeypatch):
    monkeypatch.setattr("orchestrator.control_loop.time.sleep", lambda _: None)
    orch, session, terminal = make_orchestrator()
    session.set_status("worker", AgentStatus.paused)
    orch.inject_feedback(session, "worker", "continue", FeedbackMode.interrupt)
    assert [call[0] for call in terminal.mock_calls][-3:] == ["resume", "send_ctrl_c", "send_line"]
    assert session.get_agent("worker").status == AgentStatus.running


def test_manual_input_does_not_bypass_pending_approval():
    orch, session, terminal = make_orchestrator()
    session.get_agent("worker").pending_approval_question = "Delete data?"
    with pytest.raises(RuntimeError, match="pending approval"):
        orch.force_input(session, "worker", ActionType.press_enter)
    terminal.send_enter.assert_not_called()


def make_controller(error):
    controller = LLMController.__new__(LLMController)
    controller._client = Mock()
    controller._model = "test"
    controller.last_error = None
    controller.consecutive_errors = 0
    controller._client.chat.completions.create.side_effect = error
    return controller


def test_transient_controller_failure_is_bounded_and_visible():
    controller = make_controller(TimeoutError("timed out"))
    decisions = [controller.decide({}, "", "") for _ in range(3)]
    assert [d.action for d in decisions] == [ActionType.wait, ActionType.wait, ActionType.ask_human]
    assert all(d.reason.startswith("controller error:") for d in decisions)
    assert controller.last_error == "TimeoutError: timed out"


def test_retired_model_suspends_immediately():
    error = RuntimeError("model unavailable")
    error.status_code = 404
    controller = make_controller(error)
    assert controller.decide({}, "", "").action == ActionType.ask_human


def test_success_clears_controller_error():
    controller = make_controller(TimeoutError("timed out"))
    controller.decide({}, "", "")
    controller._client.chat.completions.create.side_effect = None
    controller._client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"state":"thinking","action":"wait","reason":"working"}'))])
    controller.decide({}, "", "")
    assert controller.last_error is None
    assert controller.consecutive_errors == 0


def test_inflight_controller_decision_is_discarded_after_manual_input():
    import threading
    from orchestrator.schemas import AgentState, ControllerDecision

    orch, session, terminal = make_orchestrator()
    stop = threading.Event()
    terminal.read_available.return_value = ""
    terminal.capture_visible_screen.return_value = "idle prompt"
    terminal.recent_output.return_value = ""
    idle = Mock()
    idle.is_idle.return_value = True
    orch._idle[(session.session_id, "worker")] = idle
    orch.controller = Mock()
    session.set_status("worker", AgentStatus.running)

    def decide(*args):
        orch.force_input(session, "worker", ActionType.send_line, text="new instruction")
        return ControllerDecision(state=AgentState.needs_human, action=ActionType.ask_human,
                                  reason="stale pause", confidence=1)

    orch.controller.decide.side_effect = decide
    original_emit = session.emit

    def emit(event):
        original_emit(event)
        if event.type == "controller_decision_discarded":
            stop.set()

    session.emit = emit
    orch._control_loop(session, "worker", stop)
    assert session.get_agent("worker").status == AgentStatus.running
    assert any(event.type == "controller_decision_discarded" for event in session.events)
    assert not any(event.type == "human_approval_needed" for event in session.events)
    terminal.send_line.assert_called_once_with("new instruction")


MENU = "Bash command\n  {}\nDo you want to proceed?\n ❯ 1. Yes\n   2. No\n"


@pytest.mark.parametrize("lost, following, presses", [(0, "composer", 1), (1, "composer", 2), (0, "menu", 1), (9, "composer", 3)])
def test_declined_menu_is_closed_even_if_escape_is_lost(monkeypatch, lost, following, presses):
    from orchestrator.agents import get_adapter
    from orchestrator.control_loop import _menu_fingerprint

    monkeypatch.setattr("orchestrator.control_loop.time.sleep", lambda _: None)
    adapter, terminal = get_adapter("claude-code"), Mock()
    declined = MENU.format("rm -r data")
    after = MENU.format("ls") if following == "menu" else "❯ "
    terminal.is_alive.return_value = True
    terminal.capture_visible_screen.side_effect = lambda: after if terminal.send_escape.call_count > lost else declined
    asked = _menu_fingerprint(adapter.menu_state(declined))
    assert Orchestrator._dismiss_menu(terminal, adapter, asked) == presses == terminal.send_escape.call_count


def test_decided_request_does_not_raise_the_risk_of_the_next():
    import threading
    from orchestrator.safety import SafetyGate
    from orchestrator.schemas import AgentState, ControllerDecision, Risk
    from orchestrator.terminal_screen import TerminalScreen

    orch, session, terminal = make_orchestrator()
    session.agents["worker"].cli = "claude-code"
    screen, stop = TerminalScreen(), threading.Event()
    screen.feed(MENU.format("rm -r data").replace("\n", "\r\n"))
    terminal.read_available.return_value = ""
    terminal.capture_visible_screen.side_effect = screen.visible
    terminal.recent_output.side_effect = screen.recent_output
    terminal.forget_recent_output.side_effect = screen.forget_recent_output
    terminal.send_escape.side_effect = lambda: screen.feed("\x1b[2J\x1b[H" + MENU.format("ls").replace("\n", "\r\n"))
    terminal.send_enter.side_effect = stop.set
    orch._idle[(session.session_id, "worker")] = Mock(is_idle=Mock(return_value=True))
    orch.controller, orch.safety = Mock(), SafetyGate()
    orch.controller.decide.return_value = ControllerDecision(
        state=AgentState.waiting_for_input, action=ActionType.press_enter, reason="run it", confidence=1, risk=Risk.low)
    session.approval_mode = type(session.approval_mode)("autonomous")
    session.set_status("worker", AgentStatus.running)
    original_emit, asked = session.emit, []

    def emit(event):
        original_emit(event)
        if event.type == "human_approval_needed":
            asked.append(event)
            orch.safety.resolve(event.data["approval_id"], False, session_id=session.session_id)
            if len(asked) > 1:
                stop.set()

    session.emit = emit
    orch._control_loop(session, "worker", stop)
    assert len(asked) == 1
    terminal.send_enter.assert_called_once()


def test_immediate_feedback_never_answers_a_permission_menu():
    orch, session, terminal = make_orchestrator()
    session.agents["worker"].cli = "claude-code"
    terminal.capture_visible_screen.return_value = MENU.format("ls")
    with pytest.raises(RuntimeError, match="asking for permission"):
        orch.inject_feedback(session, "worker", "continue", FeedbackMode.immediate)
    terminal.send_line.assert_not_called()


@pytest.mark.parametrize("text, high", [
    ("kill -9 4242", True), ("ps aux | grep x | xargs kill -9", True), ("kill -KILL 4242", True), ("kill -s KILL 4242", True),
    ("kill -SIGKILL 4242", True), ("sudo kill 4242", True), ("kill 4242 -9", True), ("kill -n 9 4242", True),
    ("Kill candidates K01, K11  $ grep -n x a.tex | cut -c1-900", False), ("Kill candidates K08, K09", False),
])
def test_only_a_real_forced_kill_is_high_risk(text, high):
    from orchestrator.safety import classify_risk
    from orchestrator.schemas import Risk
    assert (classify_risk(text) == Risk.high) is high


RULE = "─" * 100
BOX = """● The reboot cleared my script, so I will sudo nothing.
{rule}
 Bash command
 Run shell command
╌╌╌╌
{command}
╌╌╌╌
 Do you want to proceed?
 ❯ 1. Yes
   2. No
"""


@pytest.mark.parametrize("command, risk", [
    (" │ python3 -I tools/page_grep.py 'x'", "low"),
    (" │ rm -rf outputs", "high"),
    # Wrapped between the command and its option.
    (" │ cd /work; find . -name x; rm\n │  -rf outputs", "high"),
    # The dangerous part is far above the end of a long command.
    (" │ sudo true\n" + "\n".join(f" │ echo line {i} of a long harmless script" for i in range(120)), "high"),
])
def test_only_the_request_is_judged_and_all_of_it(command, risk):
    from orchestrator.agents import get_adapter
    from orchestrator.safety import SafetyGate
    from orchestrator.schemas import AgentState, ControllerDecision, Risk

    screen = BOX.format(rule=RULE, command=command)
    menu = get_adapter("claude-code").menu_state(screen)
    decision = ControllerDecision(state=AgentState.waiting_for_input, action=ActionType.press_enter, reason="r", confidence=1, risk=Risk.low)
    ok, item = SafetyGate().check("s", "a", decision, terminal_context=screen, allow_auto_approve=True,
                                  screen_excerpt=menu.excerpt, request=menu.request)
    assert (item.risk.value if item else "low") == risk and ok is (risk == "low")
    if item:
        assert "The reboot" not in item.question and command.split()[1] in item.question


@pytest.mark.parametrize("change", [lambda s: s.replace(RULE, ""), lambda s: s.replace(" ❯ 1. Yes", " ↑ 6 more lines\n ❯ 1. Yes")])
def test_partly_hidden_request_is_judged_with_everything_around_it(change):
    from orchestrator.agents import get_adapter
    menu = get_adapter("claude-code").menu_state(change(BOX.format(rule=RULE, command=" │ ls")))
    assert menu.active and menu.request is None


def test_menu_with_leftover_spinner_text_is_still_a_menu():
    from orchestrator.agents import get_adapter
    screen = BOX.format(rule=RULE, command=" │ ls r4").replace("1. Yes", "1. Yesling… (10s · ↓ 10.4k tokens)")
    menu = get_adapter("claude-code").menu_state(screen)
    assert menu.active and menu.approve_selected and "ls r4" in menu.request


def test_auxiliary_agent_is_judged_by_its_own_task():
    from orchestrator.session_store import SessionStore

    session = SessionStore().create("aux", "goal", ["c"], [("survey", "literature-survey", None, None)])
    session.add_agent("pilot", "methodology", kind="auxiliary").extra_prompt = "Run small pilots."
    snap = session.snapshot_for_controller("pilot")
    assert (snap["current_stage"], snap["pipeline_stage"]) == ("methodology", "literature-survey")
    assert snap["agent_assignment"] == "Run small pilots."
    assert session.snapshot_for_controller("survey")["current_stage"] == "literature-survey"


def test_audit_lists_risky_commands_that_ran_and_only_those(tmp_path):
    from orchestrator.audit_commands import audit

    folder = tmp_path / "traces" / "survey"
    folder.mkdir(parents=True)

    def call(command):
        return {"type": "tool_use", "name": "Bash", "input": {"command": command}}

    text = "\n".join(json.dumps({"message": {"content": [call(c)]}}) for c in ("ls papers", "git push origin x"))
    (folder / "0001.json").write_text(json.dumps({"calls": [call("rm -rf build"), call("cat notes")], "raw": text}))
    (folder / "0002.json").write_text("not json")
    (folder / "0003.json").write_text("Exported\n" + json.dumps(call("sudo ls")) + "\n" + json.dumps(call("pwd")) + "\n")
    out = audit(tmp_path, "survey")
    assert "- rm -rf build" in out and "- git push origin x" in out and "Bash 4" in out and "- sudo ls" in out and "pwd" not in out
    assert "ls papers" not in out and "cat notes" not in out and "unreadable" in out
    assert "mentions: publish or upload 1, delete 1, remote 0" in out


def test_every_agent_is_told_to_keep_prose_out_of_shell_commands():
    from orchestrator.stage_context import build_stage_context

    session = SimpleNamespace(goal="g", constraints=[], workspace=None, project_brief_path=None)
    memory = SimpleNamespace(extra_prompt=None, kind="auxiliary")
    for key in ("literature-survey", "critic", "paper-writer"):
        assert "not inside a shell command" in build_stage_context(session, memory, SimpleNamespace(key=key))


def test_a_long_wait_keeps_reading_the_terminal_and_ends_when_the_screen_changes(monkeypatch):
    """An agent that woke up during a five-minute wait was blocked until the wait was over."""
    import threading

    from orchestrator.config import settings
    from orchestrator.schemas import AgentState, ControllerDecision

    monkeypatch.setattr(settings, "poll_interval_s", 0.001)
    orch, session, terminal = make_orchestrator()
    stop, reads, asked_at = threading.Event(), [], []
    terminal.recent_output.return_value = ""
    terminal.read_available.side_effect = lambda: reads.append(1) or ""
    terminal.capture_visible_screen.side_effect = lambda: "waiting for the job" if len(reads) < 50 else "job finished"
    orch._idle[(session.session_id, "worker")] = Mock(is_idle=Mock(return_value=True))
    orch.controller = Mock()

    def decide(*_):
        asked_at.append(len(reads))
        if len(asked_at) == 2:
            stop.set()
        return ControllerDecision(state=AgentState.thinking, action=ActionType.wait, duration_ms=300_000, reason="r", confidence=1)

    orch.controller.decide.side_effect = decide
    session.set_status("worker", AgentStatus.running)
    loop = threading.Thread(target=orch._control_loop, args=(session, "worker", stop), daemon=True)
    loop.start()
    loop.join(timeout=10)
    assert not loop.is_alive()
    assert asked_at[0] == 1 and asked_at[1] >= 50


def test_controller_knows_the_projects_own_helpers():
    from pathlib import Path

    import orchestrator

    folder = Path(orchestrator.__file__).parent
    prompt = (folder / "prompts" / "controller.md").read_text()
    for helper in ("searxng.py", "build_report.py", "audit_commands.py"):
        assert f"orchestrator/{helper}" in prompt and (folder / helper).is_file()


@pytest.mark.parametrize("command, high", [
    ("psql -c 'TRUNCATE TABLE runs'", True),
    ("psql -c 'truncate users;'", True),
    ("psql -c 'TRUNCATE a, b CASCADE'", True),
    ('psql -c "truncate runs"', True),
    ("truncate -s 0 results.jsonl", True),
    ("cd x && truncate --size=0 log", True),
    ("ls | xargs truncate -s 0", True),
    ("git clone https://github.com/a/Truncate-or-Not", False),
    ("python train.py --truncate-gradients 4", False),
    ("grep -n 'truncate the backward pass' paper.txt", False),
])
def test_truncate_is_dangerous_only_as_a_command(command, high):
    from orchestrator.safety import classify_risk
    from orchestrator.schemas import Risk

    assert (classify_risk(command) == Risk.high) is high


def test_stopping_the_server_stops_its_agents_at_once(monkeypatch):
    import signal as signals

    from orchestrator import app as server

    installed, stopped = {}, []
    monkeypatch.setattr(server.threading, "current_thread", lambda: server.threading.main_thread())
    monkeypatch.setattr(server.signal, "getsignal", lambda number: lambda *_: stopped.append(("uvicorn", number)))
    monkeypatch.setattr(server.signal, "signal", lambda number, handler: installed.__setitem__(number, handler))
    orch = SimpleNamespace(shutdown=lambda: stopped.append("agents"))
    server._stop_agents_on_signal(orch)
    installed[signals.SIGTERM](signals.SIGTERM, None)
    for _ in range(100):
        if "agents" in stopped:
            break
        __import__("time").sleep(0.01)
    assert "agents" in stopped and ("uvicorn", signals.SIGTERM) in stopped
