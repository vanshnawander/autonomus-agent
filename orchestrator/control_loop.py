"""Control loop + orchestrator.

This is the brain that ties everything together. For each running agent we run
a background thread that implements the spec's key loop:

    read terminal -> wait until quiet -> render screen
    -> ask LLM what to do -> execute ONE small action -> repeat

It also handles:
  - handoff detection (AGENT_DONE / APPROVE / REJECT / AGENT_QUESTION markers)
  - feedback injection (immediate / context / interrupt)
  - session restart / resume (stop agent, respawn resuming its CLI session)
  - CLI specifics (launch flags, first-run dialogs, approval menus, session
    ids) via the adapter plugins in orchestrator/agents/
  - approval gating via the safety layer
  - escalating to a human after too many low-confidence waits
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

from .agents import LaunchContext, get_adapter
from .agents.devin import DevinAdapter
from .config import settings
from .action_executor import ActionExecutor
from .idle_detector import IdleDetector
from .llm_controller import make_controller
from .pty_manager import PTYManager, PTYSession
from .recorder import Recorder
from .roles import get_role
from .safety import SafetyGate
from .schemas import (
    ActionType,
    AgentState,
    AgentStatus,
    ControllerDecision,
    Event,
    FeedbackMode,
    Risk,
)
from .session_store import Session, SessionStore
from .stage_context import build_stage_context
from .stage_transitions import StageTransitions
from .terminal_screen import sanitize_ansi

log = logging.getLogger(__name__)

_STALL_CHECK_INTERVAL_S = 30.0
_STALL_PREFIX = "Nothing recorded for"
# Minimum seconds between session-id discovery scans (subprocess/filesystem),
# and the delay before the first one.
_DISCOVERY_INTERVAL_S = 10.0
_DISCOVERY_FIRST_DELAY_S = 4.0
# Spinner glyphs and counters change while a prompt is otherwise identical.
_MENU_NOISE_RE = re.compile(r"[\u2800-\u28ff]|\d+")


# Actions that type into the terminal and can therefore answer a prompt.
_KEYSTROKE_ACTIONS = frozenset({
    ActionType.send_text, ActionType.send_line, ActionType.press_enter, ActionType.press_key,
})


# Declining a prompt: presses of Escape, and how long to watch after each.
_DISMISS_ATTEMPTS = 3
_DISMISS_POLLS = 10
_DISMISS_POLL_S = 0.2


def _menu_fingerprint(menu) -> Optional[str]:
    """Identity of the approval prompt on screen; None when there is none."""
    if not menu.active:
        return None
    return " ".join(_MENU_NOISE_RE.sub("", menu.excerpt).split())


class Orchestrator(StageTransitions, ActionExecutor):
    """Owns the PTY manager, session store, safety gate, and control threads."""

    def __init__(
        self,
        pty_manager: PTYManager,
        sessions: SessionStore,
        safety: SafetyGate,
        recorder: Optional[Recorder] = None,
    ) -> None:
        self.pty = pty_manager
        self.sessions = sessions
        self.safety = safety
        self.recorder = recorder
        self.controller = make_controller()
        self._loops: dict[tuple[str, str], threading.Thread] = {}
        self._stop_flags: dict[tuple[str, str], threading.Event] = {}
        self._idle: dict[tuple[str, str], IdleDetector] = {}
        self._input_versions: dict[tuple[str, str], int] = {}
        self._last_question: dict[tuple[str, str], str] = {}
        # Report sources that failed the gate, and how often: (fingerprint, count).
        self._report_failures: dict[tuple[str, str], tuple[str, int]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _run_key(session_id: str, agent_id: str) -> tuple[str, str]:
        return (session_id, agent_id)

    def shutdown(self) -> None:
        """Stop all control loops and PTYs without triggering retry logic."""
        for stop_evt in list(self._stop_flags.values()):
            stop_evt.set()
        self.pty.stop_all()
        if self.recorder:
            self.recorder.close_all()

    # ------------------------------------------------------------------ recorder helpers

    def _arec(self, session_id: str, agent_id: str):
        """Get the per-agent recorder if configured."""
        if self.recorder is None:
            return None
        return self.recorder.get_agent(session_id, agent_id)

    def _trace_session_id(self, session_id: str, agent_id: str, attempt: int) -> Optional[str]:
        if self.recorder is None or attempt < 1:
            return None
        sdir = self.recorder.session_dir(session_id)
        path = sdir / "traces" / agent_id / f"{attempt:04d}.json" if sdir else None
        if path is None or not path.exists():
            return None
        return DevinAdapter.session_id_from_trace(path)

    @staticmethod
    def _trusted_workspace(cwd: Optional[str]) -> bool:
        """Only orchestrator-created workspaces may be trusted automatically."""
        if not cwd:
            return False
        try:
            Path(cwd).resolve().relative_to(settings.workspace_root.resolve())
        except ValueError:
            return False
        return True

    # ------------------------------------------------------------------ spawn

    def start_agent(
        self,
        session: Session,
        agent_id: str,
        resume_session_id: Optional[str] = None,
        extra_prompt: Optional[str] = None,
    ) -> None:
        """Spawn (or resume) an agent and start its control loop."""
        mem = session.get_agent(agent_id)
        if mem is None:
            raise KeyError(f"Agent {agent_id} not in session {session.session_id}")
        role = get_role(mem.role)
        adapter = get_adapter(session.cli_for(agent_id))
        composed_prompt = build_stage_context(
            session, mem, role,
            reviewed_stage=self._reviewed_stage_for_gate(session) if role.is_gate else None,
            audit_dir=self.recorder.session_dir(session.session_id) if self.recorder else None,
            extra_prompt=extra_prompt,
        )

        # If a PTY already exists for this agent and is alive, don't double-spawn.
        existing = self.pty.get(agent_id, session.session_id)
        if existing and existing.is_alive():
            log.info("Agent %s already running, not respawning", agent_id)
            return

        # Use an explicit command override if the agent spec provided one;
        # otherwise ask the agent's CLI adapter to build the invocation.
        new_session_id = None
        if mem.command:
            command = mem.command
        else:
            if not adapter.is_installed():
                raise RuntimeError(
                    f"{adapter.display_name} is not installed or not on PATH "
                    f"(command {adapter.command()!r}); install it or set {adapter.env_prefix}_COMMAND"
                )
            export_path = None
            if self.recorder is not None:
                sdir = self.recorder.session_dir(session.session_id)
                if sdir is not None:
                    export_path = str(
                        sdir / "traces" / agent_id / f"{mem.attempt_count + 1:04d}.json"
                    )
            if not resume_session_id:
                new_session_id = adapter.new_session_id()
            command = PTYManager.build_command(
                role.full_prompt(composed_prompt),
                resume_session_id=resume_session_id,
                export_path=export_path,
                model=mem.model,
                cli=adapter.name,
                cwd=mem.cwd,
                approval_mode=session.approval_mode.value,
                new_session_id=new_session_id,
            )
        launch_ctx = LaunchContext(
            prompt="", cwd=mem.cwd, approval_mode=session.approval_mode.value, model=mem.model,
        )
        env = adapter.prepare_env(os.environ.copy(), launch_ctx)
        sess = self.pty.create(agent_id, command, cwd=mem.cwd, project_id=session.session_id, env=env)
        sess.start()
        if self.recorder is not None:
            self.recorder.register_agent(session.session_id, agent_id, role.key)
        session.mark_started(agent_id)
        if new_session_id:
            # The CLI accepted an orchestrator-assigned id, so it is resumable
            # from the first byte (Claude Code --session-id).
            session.set_devin_session_id(agent_id, new_session_id)
        if mem.kind == "pipeline":
            session.active_agent = agent_id
        session.persist_runtime()
        arec = self._arec(session.session_id, agent_id)
        session.emit(Event(
            type="agent_started",
            session_id=session.session_id,
            agent_id=agent_id,
            data={
                "role": role.key,
                "resume": resume_session_id is not None,
                "attempt": mem.attempt_count,
                "recording_attempt": arec.attempt_id if arec else None,
                "devin_model": mem.model or settings.devin_model,
                "cli": adapter.name,
                "model": mem.model or adapter.default_model(),
                "kind": mem.kind,
            },
        ))

        # Start the project-scoped per-agent control loop.
        run_key = self._run_key(session.session_id, agent_id)
        self._report_failures.pop(run_key, None)
        self._last_question.pop(run_key, None)
        stop_evt = threading.Event()
        self._stop_flags[run_key] = stop_evt
        self._idle[run_key] = IdleDetector(agent_id=agent_id)
        thread = threading.Thread(
            target=self._control_loop,
            args=(session, agent_id, stop_evt),
            name=f"loop-{agent_id}",
            daemon=True,
        )
        with self._lock:
            self._loops[run_key] = thread
        thread.start()

    def launch_auxiliary_agent(
        self, session: Session, agent_id: str, role: str, prompt: str,
        cwd: Optional[str] = None, model: Optional[str] = None,
        resume_session_id: Optional[str] = None, cli: Optional[str] = None,
    ) -> None:
        if session.get_agent(agent_id) is not None:
            raise RuntimeError(f"Agent {agent_id} already exists in session {session.session_id}")
        get_role(role)
        mem = session.add_agent(agent_id, role, kind="auxiliary", model=model, cli=cli)
        mem.cwd = cwd or session.workspace
        mem.extra_prompt = prompt
        session.persist_runtime()
        self.start_agent(session, agent_id, resume_session_id=resume_session_id)
        session.emit(Event(
            type="auxiliary_agent_launched", session_id=session.session_id,
            agent_id=agent_id, data={"role": role, "model": model or settings.devin_model,
                                     "cli": session.cli_for(agent_id)},
        ))

    def pause_agent(self, session: Session, agent_id: str) -> None:
        psess = self.pty.get(agent_id, session.session_id)
        if psess is None:
            raise RuntimeError(f"Agent {agent_id} is not running")
        psess.pause()
        run_key = self._run_key(session.session_id, agent_id)
        self._input_versions[run_key] = self._input_versions.get(run_key, 0) + 1
        session.set_status(agent_id, AgentStatus.paused)
        session.emit(Event(type="agent_paused", session_id=session.session_id, agent_id=agent_id))

    def resume_agent_process(self, session: Session, agent_id: str) -> None:
        psess = self.pty.get(agent_id, session.session_id)
        if psess is None:
            raise RuntimeError(f"Agent {agent_id} is not running")
        psess.resume()
        self._mark_input_progress(session, agent_id)
        session.emit(Event(type="agent_resumed", session_id=session.session_id, agent_id=agent_id))

    # ------------------------------------------------------------------ stop / restart

    def stop_agent(self, session: Session, agent_id: str) -> None:
        stop_evt = self._stop_flags.get(self._run_key(session.session_id, agent_id))
        if stop_evt:
            stop_evt.set()
        self.pty.remove(agent_id, force=True, project_id=session.session_id)
        session.set_status(agent_id, AgentStatus.stopped)
        session.emit(Event(
            type="agent_stopped",
            session_id=session.session_id,
            agent_id=agent_id,
        ))
        self._finalize_agent_summary(session, agent_id, status="stopped")
        if self.recorder:
            self.recorder.close_agent(session.session_id, agent_id)

    def restart_agent(
        self,
        session: Session,
        agent_id: str,
        resume: bool = True,
        extra_prompt: Optional[str] = None,
    ) -> None:
        """Stop the agent and start a fresh one. If resume=True and we captured
        a Devin session id, resume that session instead of starting fresh."""
        mem = session.get_agent(agent_id)
        devin_id = mem.devin_session_id if mem else None
        self.stop_agent(session, agent_id)
        time.sleep(0.3)
        if not resume:
            # A fresh restart must not advertise stale Devin history through the
            # API or persist it into a later power-loss restore.
            session.set_devin_session_id(agent_id, None)
        resume_id = devin_id if (resume and devin_id) else None
        self.start_agent(session, agent_id, resume_session_id=resume_id, extra_prompt=extra_prompt)

    # ------------------------------------------------------------------ feedback

    def inject_feedback(
        self,
        session: Session,
        agent_id: str,
        message: str,
        mode: FeedbackMode,
    ) -> None:
        """Apply human feedback to an agent in one of three modes."""
        sess = self.pty.get(agent_id, session.session_id)
        arec = self._arec(session.session_id, agent_id)
        live = sess is not None and sess.is_alive()
        if mode == FeedbackMode.context or not live:
            session.add_feedback(agent_id, message, mode)
            event_type = "feedback_queued"
        else:
            self._prepare_manual_input(session, agent_id, sess)
            if mode == FeedbackMode.immediate and get_adapter(session.cli_for(agent_id)).menu_state(
                    sess.capture_visible_screen()).active:
                # The Enter after the message would approve the highlighted option.
                raise RuntimeError("The agent is asking for permission. Answer that first, then send the message.")
            if mode == FeedbackMode.interrupt:
                sess.send_ctrl_c()
                time.sleep(0.3)
            sess.send_line(message)
            self._mark_input_progress(session, agent_id)
            event_type = "feedback_interrupt" if mode == FeedbackMode.interrupt else "feedback_injected"
            if arec:
                if mode == FeedbackMode.interrupt:
                    arec.record_action("send_ctrl_c", source="feedback")
                arec.record_action("send_line", text=message, source="feedback")
        session.emit(Event(
            type=event_type, session_id=session.session_id, agent_id=agent_id,
            data={"mode": mode.value, "message": message, "delivered": live and mode != FeedbackMode.context},
        ))
        if arec:
            arec.record_feedback(mode.value, message)

    @staticmethod
    def _dismiss_menu(sess: PTYSession, adapter, asked: Optional[str]) -> int:
        """Press Escape until the declined prompt is gone; return the presses.

        A CLI can lose the key while it redraws. The same prompt must still be
        on screen before another press, so a different prompt is never declined.
        """
        for press in range(1, _DISMISS_ATTEMPTS + 1):
            if not sess.is_alive():
                return press - 1
            sess.send_escape()
            for _ in range(_DISMISS_POLLS):
                time.sleep(_DISMISS_POLL_S)
                sess.read_available()
                if asked is None or _menu_fingerprint(adapter.menu_state(sess.capture_visible_screen())) != asked:
                    return press
        return _DISMISS_ATTEMPTS

    def _prepare_manual_input(self, session: Session, agent_id: str, sess: PTYSession) -> None:
        mem = session.get_agent(agent_id)
        if mem and mem.pending_approval_question:
            raise RuntimeError("Resolve the pending approval before sending terminal input")
        if mem and mem.status == AgentStatus.paused:
            sess.resume()

    def _mark_input_progress(self, session: Session, agent_id: str) -> None:
        run_key = self._run_key(session.session_id, agent_id)
        self._input_versions[run_key] = self._input_versions.get(run_key, 0) + 1
        mem = session.get_agent(agent_id)
        if mem:
            mem.low_confidence_streak = 0
            mem.idle_wait_streak = 0
            mem.attention = None
        idle = self._idle.get(self._run_key(session.session_id, agent_id))
        if idle:
            idle.reset()
        session.set_status(agent_id, AgentStatus.running)

    # ------------------------------------------------------------------ force input

    def force_input(
        self,
        session: Session,
        agent_id: str,
        action: ActionType,
        text: Optional[str] = None,
        key: Optional[str] = None,
    ) -> None:
        """Bypass the LLM controller and send input directly (manual override)."""
        if action == ActionType.terminate:
            self.stop_agent(session, agent_id)
            return
        sess = self.pty.get(agent_id, session.session_id)
        if not sess or not sess.is_alive():
            raise RuntimeError(f"Agent {agent_id} is not running")
        self._prepare_manual_input(session, agent_id, sess)
        self._apply_action(sess, action, text, key)
        self._mark_input_progress(session, agent_id)
        session.emit(Event(
            type="manual_input",
            session_id=session.session_id,
            agent_id=agent_id,
            data={"action": action.value, "text": text, "key": key},
        ))
        arec = self._arec(session.session_id, agent_id)
        if arec:
            arec.record_action(action.value, text=text, key=key, source="manual")

    def _check_stall(self, session: Session, agent_id: str, adapter) -> None:
        """Tell a person when the CLI has recorded no progress for a long time."""
        mem = session.get_agent(agent_id)
        if mem is None or settings.stall_alert_s <= 0 or not mem.devin_session_id:
            return
        last = adapter.last_activity(mem.devin_session_id)
        if last is None:
            return
        quiet_s = time.time() - max(last, mem.started_at or 0.0)
        flagged = (mem.attention or "").startswith(_STALL_PREFIX)
        if quiet_s < settings.stall_alert_s:
            if flagged:
                session.set_attention(agent_id, None)
        elif not mem.attention and mem.status == AgentStatus.running:
            question = (f"{_STALL_PREFIX} {int(quiet_s // 60)} minutes by {agent_id} or its subagents. It may be running "
                        "a long command, or be stuck. Check the terminal; restarting resumes the same conversation.")
            session.set_attention(agent_id, question)
            session.emit(Event(type="agent_attention", session_id=session.session_id, agent_id=agent_id,
                               data={"question": question, "stalled": True}))

    # ------------------------------------------------------------------ the loop

    def _control_loop(self, session: Session, agent_id: str, stop_evt: threading.Event) -> None:
        sess = self.pty.get(agent_id, session.session_id)
        idle = self._idle[self._run_key(session.session_id, agent_id)]
        mem = session.get_agent(agent_id)
        if sess is None or mem is None:
            return
        adapter = get_adapter(session.cli_for(agent_id))
        trusted_workspace = self._trusted_workspace(mem.cwd)
        last_startup_action_at = 0.0
        last_discovery_at = time.time() - _DISCOVERY_INTERVAL_S + _DISCOVERY_FIRST_DELAY_S
        cli_error_reported: Optional[str] = None
        cli_error_question: Optional[str] = None
        last_stall_check_at = time.time()
        # Until when the controller chose to wait, and for which screen and input.
        wait_until, waiting_for = 0.0, None

        while not stop_evt.is_set():
            # 0. Per-agent hard timeout check.
            if settings.agent_timeout_s > 0 and mem.started_at is not None:
                elapsed = time.time() - mem.started_at
                if elapsed > settings.agent_timeout_s:
                    session.emit(Event(
                        type="agent_timeout",
                        session_id=session.session_id,
                        agent_id=agent_id,
                        data={"elapsed_s": elapsed, "timeout_s": settings.agent_timeout_s},
                    ))
                    self.stop_agent(session, agent_id)
                    return

            # 0b. Subagents can hang while the screen's timers keep moving.
            if time.time() - last_stall_check_at >= _STALL_CHECK_INTERVAL_S:
                last_stall_check_at = time.time()
                self._check_stall(session, agent_id, adapter)

            # 1. Drain whatever output is available.
            out = sess.read_available()
            visible_now = sess.capture_visible_screen()
            confirmation_menu_active = adapter.menu_state(visible_now).active

            # 1b. CLIs that do not print their session id are polled for it.
            # This runs whether or not there is output: a TUI redraws its
            # spinner continuously, and a short stage would otherwise finish
            # without a resumable id or an exported transcript.
            if (
                not mem.devin_session_id
                and adapter.name != "devin"
                and adapter.capabilities.session_id_capture
                and time.time() - last_discovery_at >= _DISCOVERY_INTERVAL_S
            ):
                last_discovery_at = time.time()
                try:
                    found = adapter.discover_session_id(mem.cwd, mem.started_at)
                except Exception:  # noqa: BLE001 - discovery is best-effort
                    log.exception("Session discovery failed for %s", agent_id)
                    found = None
                if found:
                    self._record_cli_session_id(session, agent_id, adapter.name, found)

            if out:
                idle.update(sess)
                # Persist every raw byte the terminal emitted.
                arec = self._arec(session.session_id, agent_id)
                if arec:
                    arec.record_raw(out)
                # Harvest the resumable CLI session id from the PTY.
                if not mem.devin_session_id:
                    captured_id = None
                    if adapter.name == "devin":
                        trace_attempt = int(arec.attempt_id) if arec is not None else mem.attempt_count
                        captured_id = self._trace_session_id(session.session_id, agent_id, trace_attempt)
                        captured_id = captured_id or sess.devin_session_id
                    else:
                        captured_id = adapter.extract_session_id(sanitize_ansi(out))
                    if captured_id:
                        self._record_cli_session_id(session, agent_id, adapter.name, captured_id)
                # Emit a terminal_output event (throttled by the loop cadence).
                session.emit(Event(
                    type="terminal_output",
                    session_id=session.session_id,
                    agent_id=agent_id,
                    data=sanitize_ansi(out)[-512:],  # keep events small and readable
                ))
                # Check for handoff/done markers in the recent output.
                self._check_markers(session, agent_id, sess, idle)
                if mem.status in (AgentStatus.done, AgentStatus.stopped, AgentStatus.error):
                    return
                if not confirmation_menu_active:
                    continue

            # 2. If the process died, mark error and optionally retry.
            if not sess.is_alive():
                if mem.retry_count < settings.max_retries:
                    mem.retry_count += 1
                    session.emit(Event(
                        type="agent_retry",
                        session_id=session.session_id,
                        agent_id=agent_id,
                        data={"retry_count": mem.retry_count, "max": settings.max_retries},
                    ))
                    log.warning(
                        "Agent %s died; retrying (%d/%d)",
                        agent_id, mem.retry_count, settings.max_retries,
                    )
                    # Stop the dead PTY, then restart (resume if we have a session id).
                    self.pty.remove(agent_id, force=True, project_id=session.session_id)
                    time.sleep(0.5)
                    resume_id = mem.devin_session_id if adapter.capabilities.resume else None
                    try:
                        self.start_agent(
                            session, agent_id,
                            resume_session_id=resume_id if resume_id else None,
                        )
                    except Exception as exc:  # noqa: BLE001 - surface, don't kill silently
                        log.exception("Retry of agent %s failed", agent_id)
                        session.set_status(agent_id, AgentStatus.error)
                        session.emit(Event(
                            type="agent_died", session_id=session.session_id, agent_id=agent_id,
                            data={"retries_exhausted": False, "error": str(exc)[:500]},
                        ))
                        self._finalize_agent_summary(session, agent_id, status="error")
                    return  # the new start_agent launches its own loop thread
                session.set_status(agent_id, AgentStatus.error)
                session.emit(Event(
                    type="agent_died",
                    session_id=session.session_id,
                    agent_id=agent_id,
                    data={"retries_exhausted": True},
                ))
                self._finalize_agent_summary(session, agent_id, status="error")
                return

            # 2a. A provider/auth failure reported by the CLI (expired key,
            # missing login, exhausted quota) is not something the controller
            # can type its way out of, and a CLI that retries it forever still
            # looks busy. Hand each new failure to a human instead.
            cli_error = None if confirmation_menu_active else adapter.error_state(visible_now)
            cli_error_key = _MENU_NOISE_RE.sub("", cli_error) if cli_error else None
            if cli_error_key and cli_error_key != cli_error_reported and mem.status != AgentStatus.paused:
                cli_error_reported = cli_error_key
                cli_error_question = (
                    f"{adapter.display_name} reported an error: {cli_error} "
                    "Fix the CLI's credentials, quota, or model, then restart or resume this agent."
                )
                session.set_attention(agent_id, cli_error_question)
                session.set_status(agent_id, AgentStatus.paused)
                session.emit(Event(
                    type="agent_cli_error", session_id=session.session_id, agent_id=agent_id,
                    data={"cli": adapter.name, "error": cli_error},
                ))
                session.emit(Event(
                    type="agent_attention", session_id=session.session_id, agent_id=agent_id,
                    data={"question": cli_error_question, "source": "adapter"},
                ))
                continue
            if cli_error_key is None and cli_error_reported is not None:
                cli_error_reported = None
                if mem.status == AgentStatus.paused and mem.attention == cli_error_question:
                    # The CLI recovered by itself (a transient rate limit).
                    session.set_attention(agent_id, None)
                    session.set_status(agent_id, AgentStatus.running)
                    session.emit(Event(
                        type="agent_cli_error_cleared", session_id=session.session_id, agent_id=agent_id,
                        data={"cli": adapter.name},
                    ))

            # Paused agents still drain output and detect process exit, but do
            # not repeatedly call the controller or replay an escalation.
            if mem.status == AgentStatus.paused:
                stop_evt.wait(settings.poll_interval_s)
                continue

            # 2b. Known first-run dialogs (folder trust, self-update prompts) get
            # deterministic adapter answers; the LLM never sees them. Reached
            # only on iterations without new output, i.e. a settled screen.
            startup = adapter.startup_action(visible_now, trusted_workspace)
            if startup is not None:
                if time.time() - last_startup_action_at >= 1.0:
                    for key in startup.keys:
                        sess.send_text(key)
                    last_startup_action_at = time.time()
                    session.emit(Event(
                        type="adapter_startup_action", session_id=session.session_id,
                        agent_id=agent_id,
                        data={"cli": adapter.name, "description": startup.description,
                              "keys": list(startup.keys)},
                    ))
                    arec = self._arec(session.session_id, agent_id)
                    if arec:
                        arec.record_action("send_text", text="".join(startup.keys), source="adapter")
                    idle.reset()
                stop_evt.wait(settings.poll_interval_s)
                continue

            # 3. Sample screen stability even when no new bytes arrive. Quiet
            # prompts are stable precisely because read_available() returned empty.
            idle.update(sess)
            # Not idle yet? Short sleep and re-poll.
            if not confirmation_menu_active and (adapter.busy(visible_now) or not idle.is_idle(sess)):
                time.sleep(settings.poll_interval_s)
                continue

            # A marker refused for its report is looked at again once the agent
            # has settled, because fixing the report may not repaint the marker.
            if self._run_key(session.session_id, agent_id) in self._report_failures:
                self._check_markers(session, agent_id, sess, idle)
                if mem.status in (AgentStatus.done, AgentStatus.stopped, AgentStatus.error):
                    return
                if mem.status == AgentStatus.paused:
                    continue

            # The controller chose to wait. Keep draining the terminal meanwhile
            # (an agent whose output nobody reads can block), and stop waiting
            # as soon as the screen changes or someone types.
            if time.time() < wait_until and waiting_for == (
                visible_now, self._input_versions.get(self._run_key(session.session_id, agent_id), 0)
            ):
                stop_evt.wait(settings.poll_interval_s)
                continue

            # 4. Idle -> ask the controller what to do.
            snapshot = session.snapshot_for_controller(agent_id)
            snapshot["agent_cli"] = adapter.display_name
            if adapter.controller_guidance:
                snapshot["cli_guidance"] = adapter.controller_guidance
            visible = sess.capture_visible_screen()
            recent = sess.recent_output(20)
            run_key = self._run_key(session.session_id, agent_id)
            input_version = self._input_versions.get(run_key, 0)
            menu_asked = _menu_fingerprint(adapter.menu_state(visible))
            decision = self.controller.decide(snapshot, visible, recent)
            if stop_evt.is_set():
                return
            if (
                decision.action in _KEYSTROKE_ACTIONS
                and _menu_fingerprint(adapter.menu_state(sess.capture_visible_screen())) != menu_asked
            ):
                # The controller can take tens of seconds. A keystroke chosen
                # for one approval prompt must never land on a different one
                # (or on the composer after the prompt went away).
                session.emit(Event(type="controller_decision_discarded",
                    session_id=session.session_id, agent_id=agent_id,
                    data={"reason": "the approval prompt changed while the controller was deciding"}))
                idle.reset()
                continue
            if self._input_versions.get(run_key, 0) != input_version:
                # A human acted while the network call was in flight. Its old
                # terminal snapshot can no longer authorize input or a pause.
                session.emit(Event(type="controller_decision_discarded",
                    session_id=session.session_id, agent_id=agent_id,
                    data={"reason": "manual input or pause changed the terminal"}))
                continue
            if not decision.reason.startswith("controller error:"):
                session.drain_feedback(agent_id)
            else:
                session.emit(Event(
                    type="controller_error", session_id=session.session_id,
                    agent_id=agent_id, data={"reason": decision.reason,
                    "retrying": decision.action == ActionType.wait},
                ))
            session.set_last_decision(agent_id, decision)
            session.emit(Event(
                type="llm_decision",
                session_id=session.session_id,
                agent_id=agent_id,
                data=decision.model_dump(),
            ))
            # Persist the screen snapshot + the decision + the controller I/O.
            arec = self._arec(session.session_id, agent_id)
            if arec:
                try:
                    arec.record_screen(visible, sess.cursor_position())
                    arec.record_decision(
                        decision.model_dump(),
                        raw_request={
                            **snapshot,
                            "visible_terminal": visible,
                            "recent_output": recent,
                        },
                        usage=getattr(self.controller, "take_usage", lambda: None)(),
                    )
                except Exception:
                    log.exception("Failed to record controller turn for %s", agent_id)

            # Controller errors have their own bounded retry budget.
            if decision.reason.startswith("controller error:") and decision.action == ActionType.wait:
                stop_evt.wait((decision.duration_ms or 1000) / 1000.0)
                idle.reset()
                continue

            # 5. Low-confidence escalation.
            if decision.confidence < 0.4 and decision.action == ActionType.wait:
                mem.low_confidence_streak += 1
                if mem.low_confidence_streak >= settings.max_low_confidence_waits:
                    decision = ControllerDecision(
                        state=AgentState.needs_human,
                        action=ActionType.ask_human,
                        confidence=0.0,
                        risk=Risk.unknown,
                        reason="Too many low-confidence waits; escalating to human.",
                    )
            else:
                mem.low_confidence_streak = 0

            # 5b. Stuck-session detection: too many idle->wait decisions without
            # any text input. This catches agents that are alive but spinning.
            if decision.action == ActionType.wait:
                mem.idle_wait_streak += 1
                if (settings.max_idle_waits_without_input > 0
                        and mem.idle_wait_streak >= settings.max_idle_waits_without_input):
                    decision = ControllerDecision(
                        state=AgentState.needs_human,
                        action=ActionType.ask_human,
                        confidence=0.0,
                        risk=Risk.unknown,
                        reason=(
                            f"Stuck: {mem.idle_wait_streak} consecutive idle waits "
                            f"without input. Escalating to human."
                        ),
                    )
            else:
                mem.idle_wait_streak = 0

            # 6. Safety-gate any keystroke that could answer/approve a terminal
            # prompt. Risk is derived from both the key and visible context.
            if decision.action in _KEYSTROKE_ACTIONS:
                menu = adapter.menu_state(visible)
                ok, approval = self.safety.check(
                    session.session_id,
                    agent_id,
                    decision,
                    terminal_context=f"{visible}\n{recent}",
                    allow_auto_approve=session.approval_mode.value == "autonomous",
                    screen_excerpt=menu.excerpt,
                    request=menu.request,
                )
                if not ok and approval:
                    mem.pending_approval_question = approval.question
                    session.set_status(agent_id, AgentStatus.paused)
                    session.emit(Event(
                        type="human_approval_needed",
                        session_id=session.session_id,
                        agent_id=agent_id,
                        data={"approval_id": approval.id, "question": approval.question},
                    ))
                    # Wait until the human resolves it (or we're told to stop).
                    approved = self._wait_for_approval(
                        session, agent_id, approval.id, stop_evt
                    )
                    mem.pending_approval_question = None
                    if stop_evt.is_set():
                        return
                    session.set_status(agent_id, AgentStatus.running)
                    # The decided request must not add to the risk of the next.
                    sess.forget_recent_output()
                    if approved:
                        # Execute exactly the decision the human inspected.
                        self._execute_decision(session, agent_id, decision)
                        if arec:
                            arec.record_action(
                                decision.action.value,
                                text=decision.text,
                                key=decision.key,
                                source="human_approval",
                            )
                    else:
                        # Dismiss an interactive confirmation without approving
                        # any operation shown in the terminal.
                        presses = self._dismiss_menu(sess, adapter, menu_asked)
                        if arec:
                            for _ in range(presses):
                                arec.record_action("send_escape", source="human_denial")
                        session.emit(Event(
                            type="human_approval_denied_handled",
                            session_id=session.session_id,
                            agent_id=agent_id,
                            data={"approval_id": approval.id},
                        ))
                    idle.reset()
                    continue

            # 7. Execute the one action. Any typed answer resolves an
            # outstanding agent question.
            if decision.action in (ActionType.send_line, ActionType.send_text) and mem.attention:
                session.set_attention(agent_id, None)
            self._execute_decision(session, agent_id, decision)
            if decision.action == ActionType.wait:
                wait_until = time.time() + (decision.duration_ms or 1000) / 1000.0
                waiting_for = (visible, input_version)
            # Persist the executed action.
            arec = self._arec(session.session_id, agent_id)
            if arec:
                try:
                    arec.record_action(
                        decision.action.value,
                        text=decision.text,
                        key=decision.key,
                        source="controller",
                    )
                except Exception:
                    pass
            # Reset idle detector so we don't immediately re-trigger.
            idle.reset()
            time.sleep(settings.poll_interval_s)

    def _record_cli_session_id(self, session: Session, agent_id: str, cli: str, cli_session_id: str) -> None:
        session.set_devin_session_id(agent_id, cli_session_id)
        session.emit(Event(
            type="cli_session_captured", session_id=session.session_id, agent_id=agent_id,
            data={"cli": cli, "session_id": cli_session_id},
        ))

    def _export_cli_trace(self, session: Session, agent_id: str) -> None:
        """Copy a non-Devin CLI's own transcript next to the PTY recordings.

        Devin writes its trace through --export at launch. Other CLIs keep
        transcripts in their own stores, copied here in the background so an
        HTTP stop request never waits on a subprocess.
        """
        mem = session.get_agent(agent_id)
        if self.recorder is None or mem is None or not mem.devin_session_id or mem.command:
            return
        adapter = get_adapter(session.cli_for(agent_id))
        if adapter.name == "devin" or not adapter.capabilities.trace_export:
            return
        sdir = self.recorder.session_dir(session.session_id)
        if sdir is None:
            return
        dest = sdir / "traces" / agent_id / f"{max(mem.attempt_count, 1):04d}.{adapter.name}.json"
        cli_session_id, cwd = mem.devin_session_id, mem.cwd

        def _run() -> None:
            try:
                if adapter.export_trace(cli_session_id, cwd, dest):
                    session.emit(Event(
                        type="cli_trace_exported", session_id=session.session_id, agent_id=agent_id,
                        data={"cli": adapter.name, "path": str(dest)},
                    ))
            except Exception:  # noqa: BLE001 - best-effort
                log.exception("Trace export failed for %s", agent_id)

        threading.Thread(target=_run, name=f"trace-{agent_id}", daemon=True).start()

    def _finalize_agent_summary(self, session: Session, agent_id: str, status: str) -> None:
        """Write the agent's summary.json with its final state + stats."""
        if self.recorder is None:
            return
        self._export_cli_trace(session, agent_id)
        arec = self.recorder.get_agent(session.session_id, agent_id)
        if arec is None:
            return
        mem = session.get_agent(agent_id)
        if mem is None:
            return
        psess = self.pty.get(agent_id, session.session_id)
        try:
            arec.write_summary({
                "agent_id": agent_id,
                "role": mem.role,
                "status": status,
                "devin_session_id": mem.devin_session_id,
                "cli": session.cli_for(agent_id),
                "cli_session_id": mem.devin_session_id,
                "started_at": mem.started_at,
                "finished_at": mem.finished_at,
                "summary": mem.summary,
                "last_decision": mem.last_decision.model_dump() if mem.last_decision else None,
                "raw_log_path": str(arec.raw_path),
                "raw_log_bytes": arec.raw_path.stat().st_size if arec.raw_path.exists() else 0,
                "screen_snapshots": arec.screen_path.stat().st_size if arec.screen_path.exists() else 0,
                "audit_entries": arec.audit_path.stat().st_size if arec.audit_path.exists() else 0,
                "command": mem.command,
                "cwd": mem.cwd,
                "cols": psess.cols if psess else None,
                "rows": psess.rows if psess else None,
            })
        except Exception:
            pass
