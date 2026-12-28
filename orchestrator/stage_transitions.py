"""Pipeline state changes: marker validation, report gate, and hand-offs."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from .agents import get_adapter
from .config import settings
from .idle_detector import IdleDetector
from .markers import _APPROVE_RE, _DONE_RE, _QUESTION_RE, _REJECT_RE
from .pty_manager import PTYSession
from .reports import HYPOTHESIS_DIR, check_handover, check_stage_report, report_path, source_fingerprint
from .reports.hypotheses import TEMPLATE as _HYPOTHESIS_TEMPLATE
from .reports.latex import source_mtime
from .roles import get_role
from .schemas import AgentStatus, Event
from .session_store import AgentMemory, Session

# Failed report builds in a row before a human is asked to look.
_MAX_REPORT_FAILURES = 5


class StageTransitions:
    """Mixin for the Orchestrator. The only code that moves ``stage_index``."""

    @staticmethod
    def _reviewed_stage_for_gate(session: Session) -> Optional[str]:
        """Return the nearest preceding non-gate stage for the active gate."""
        if session.stage_index <= 0:
            return None
        for index in range(session.stage_index - 1, -1, -1):
            stage = session.pipeline[index]
            if not get_role(stage).is_gate:
                return stage
        return None

    # ------------------------------------------------------------------ markers

    def _check_markers(
        self,
        session: Session,
        agent_id: str,
        sess: PTYSession,
        idle: IdleDetector,
    ) -> None:
        mem = session.get_agent(agent_id)
        if mem is None:
            return
        # Don't re-process markers once the agent has reached a terminal state.
        if mem.status in (AgentStatus.done, AgentStatus.stopped, AgentStatus.error):
            return
        # Plain streaming CLIs (Devin) leave markers in the raw scrollback;
        # redraw-style TUIs (Claude Code, OpenCode, Codex) position text with
        # cursor moves, so markers only exist on the rendered screen.
        recent = sess.recent_output(30) + "\n" + sess.capture_visible_screen()

        # AGENT_DONE is valid only for the active work role and current stage.
        m = _DONE_RE.search(recent)
        if m:
            stage = m.group(1).lower()
            if mem.kind == "auxiliary" and stage == mem.role:
                self.pty.remove(agent_id, force=True, project_id=session.session_id)
                session.set_summary(agent_id, f"Auxiliary task {stage} reported done.")
                session.set_status(agent_id, AgentStatus.done)
                session.emit(Event(type="auxiliary_agent_done", session_id=session.session_id,
                                   agent_id=agent_id, data={"stage": stage}))
                self._finalize_agent_summary(session, agent_id, status="done")
                if self.recorder:
                    self.recorder.close_agent(session.session_id, agent_id)
                return
            if get_role(mem.role).is_gate or stage != mem.role or session.current_stage() != mem.role:
                session.emit(Event(
                    type="invalid_stage_marker",
                    session_id=session.session_id,
                    agent_id=agent_id,
                    data={"marker": "AGENT_DONE", "stage": stage, "expected": session.current_stage()},
                ))
                return
            if not self._report_accepted(session, mem, sess, f"AGENT_DONE {stage}", None):
                return
            self.pty.remove(agent_id, force=True, project_id=session.session_id)
            self._handle_handoff(session, agent_id, kind="done", stage=stage)
            session.set_summary(agent_id, f"Stage {stage} reported done.")
            mem.finished_at = time.time()
            self._finalize_agent_summary(session, agent_id, status="done")
            session.set_status(agent_id, AgentStatus.done)
            session.emit(Event(
                type="agent_done",
                session_id=session.session_id,
                agent_id=agent_id,
                data={"stage": stage},
            ))
            if self.recorder:
                self.recorder.close_agent(session.session_id, agent_id)
            return

        # AGENT_QUESTION: report each distinct question once. It stays on a
        # TUI's screen for many output chunks, and must not block the gate
        # verdict checks below.
        m = _QUESTION_RE.search(recent)
        run_key = self._run_key(session.session_id, agent_id)
        if m:
            question = m.group(1).strip()
            if self._last_question.get(run_key) != question:
                self._last_question[run_key] = question
                session.set_attention(agent_id, question)
                session.emit(Event(
                    type="agent_question",
                    session_id=session.session_id,
                    agent_id=agent_id,
                    data={"question": question},
                ))
                session.emit(Event(
                    type="agent_attention",
                    session_id=session.session_id,
                    agent_id=agent_id,
                    data={"question": question, "source": "agent"},
                ))

        # Every gate verdict names the nearest preceding work stage.
        is_active_gate = get_role(mem.role).is_gate and session.current_stage() == mem.role
        expected_review_stage = self._reviewed_stage_for_gate(session) if is_active_gate else None
        m = _APPROVE_RE.search(recent)
        if m:
            stage = m.group(1).lower()
            if stage != expected_review_stage:
                session.emit(Event(
                    type="invalid_stage_marker",
                    session_id=session.session_id,
                    agent_id=agent_id,
                    data={"marker": "APPROVE", "stage": stage, "expected": expected_review_stage},
                ))
                return
            if not self._report_accepted(session, mem, sess, f"APPROVE {stage}", stage):
                return
            self.pty.remove(agent_id, force=True, project_id=session.session_id)
            self._handle_handoff(session, agent_id, kind="approve", stage=stage)
            session.set_status(agent_id, AgentStatus.done)
            session.emit(Event(
                type=f"{mem.role}_approved",
                session_id=session.session_id,
                agent_id=agent_id,
                data={"stage": stage},
            ))
            self._finalize_agent_summary(session, agent_id, status="done")
            if self.recorder:
                self.recorder.close_agent(session.session_id, agent_id)
            return

        m = _REJECT_RE.search(recent)
        if m:
            stage = m.group(1).lower()
            reason = m.group(2).strip()
            if stage != expected_review_stage:
                session.emit(Event(
                    type="invalid_stage_marker",
                    session_id=session.session_id,
                    agent_id=agent_id,
                    data={"marker": "REJECT", "stage": stage, "expected": expected_review_stage},
                ))
                return
            if not self._report_accepted(session, mem, sess, f"REJECT {stage}: <reasons>", stage):
                return
            self.pty.remove(agent_id, force=True, project_id=session.session_id)
            self._handle_handoff(session, agent_id, kind="reject", stage=stage, reason=reason)
            session.set_status(agent_id, AgentStatus.done)
            session.emit(Event(
                type=f"{mem.role}_rejected",
                session_id=session.session_id,
                agent_id=agent_id,
                data={"stage": stage, "reason": reason},
            ))
            self._finalize_agent_summary(session, agent_id, status="done")
            if self.recorder:
                self.recorder.close_agent(session.session_id, agent_id)
            return

    def _report_accepted(
        self, session: Session, mem: AgentMemory, sess: PTYSession, marker: str, reviewed_stage: Optional[str],
    ) -> bool:
        """Build the stage report; refuse the marker until it succeeds.

        The literature survey must also leave at least one hypothesis page.

        Applies to CLI agents working in a run workspace. Agents started with a
        custom command have their own output contract.
        """
        if not settings.require_latex_reports or mem.command or not session.workspace:
            return True
        run_key = self._run_key(session.session_id, mem.agent_id)
        workspace = Path(session.workspace)
        fingerprint = source_fingerprint(workspace, mem.role, reviewed_stage)
        previous, failures = self._report_failures.get(run_key, ("", 0))
        if failures:
            # The refused marker stays on screen while the agent works on the
            # fix. Only look again once it changed something and stopped.
            adapter = get_adapter(session.cli_for(mem.agent_id))
            if fingerprint == previous or adapter.busy(sess.capture_visible_screen()):
                return False
        report = report_path(mem.role, reviewed_stage)
        # Cheap file checks first; they need no LaTeX build.
        problem = check_handover(workspace, mem.role)
        fix = (
            f"Write one page per experiment you propose, {HYPOTHESIS_DIR}/<experiment-id>.md, from the template "
            f"{_HYPOTHESIS_TEMPLATE}, with research questions, hypotheses and status candidate"
        )
        if problem is None:
            problem = check_stage_report(workspace, mem.role, reviewed_stage)
            fix = "Fix the LaTeX report, build it with the build command from your instructions, check the PDF"
        if problem is None and report and get_role(mem.role).is_gate and mem.started_at:
            # A repeat review must not pass on the previous round's report.
            if source_mtime(workspace / report) < mem.started_at:
                problem = f"{report} was not updated in this review"
        if problem is None:
            self._report_failures.pop(run_key, None)
            session.emit(Event(
                type="report_built", session_id=session.session_id, agent_id=mem.agent_id,
                data={"path": report},
            ))
            return True
        failures += 1
        self._report_failures[run_key] = (fingerprint, failures)
        session.emit(Event(
            type="report_gate_failed", session_id=session.session_id, agent_id=mem.agent_id,
            data={"marker": marker, "problem": problem, "attempt": failures},
        ))
        if failures >= _MAX_REPORT_FAILURES:
            question = f"The stage hand-over was refused {failures} times: {problem[:600]}"
            session.set_attention(mem.agent_id, question)
            session.set_status(mem.agent_id, AgentStatus.paused)
            session.emit(Event(
                type="agent_attention", session_id=session.session_id, agent_id=mem.agent_id,
                data={"question": question, "source": "report_gate"},
            ))
            return False
        # One line: a newline would submit the message early in some CLIs.
        detail = " ".join(problem.split())[:900]
        sess.send_line(f"Marker not accepted: {detail}. {fix}, then print the marker again ({marker}).")
        return False

    def _stage_rejections(self, session: Session, stage: str) -> int:
        """How often gates have sent ``stage`` back in this run, restarts included."""
        records = (
            self.recorder.read_handoffs(session.session_id) if self.recorder
            else [vars(handoff) for handoff in session.handoffs]
        )
        target = self._find_agent_for_role(session, stage)
        return sum(
            1 for record in records
            if record.get("to_agent") == target and str(record.get("reason", "")).startswith("reject")
        )

    def _handle_handoff(
        self,
        session: Session,
        from_agent: str,
        kind: str,
        stage: str,
        reason: str = "",
    ) -> None:
        """Advance the pipeline or send a stage back after a gate verdict."""
        mem = session.get_agent(from_agent)
        if mem is None:
            return
        role = get_role(mem.role)

        if kind == "reject":
            target = self._find_agent_for_role(session, stage)
            prior_indices = [
                index for index, candidate in enumerate(session.pipeline[: session.stage_index])
                if candidate == stage and not get_role(candidate).is_gate
            ]
            if not target or not prior_indices:
                session.emit(Event(
                    type="handoff_blocked",
                    session_id=session.session_id,
                    agent_id=from_agent,
                    data={"target": target, "reason": "reviewed work stage not found"},
                ))
                return
            target_mem = session.get_agent(target)
            if target_mem is None or target_mem.role not in role.can_handoff_to:
                session.emit(Event(
                    type="handoff_blocked",
                    session_id=session.session_id,
                    agent_id=from_agent,
                    data={"target": target, "reason": "role boundary"},
                ))
                return
            with session._lock:
                session.stage_index = prior_indices[-1]
                session.done = False
                session.active_agent = target
            session.record_handoff(from_agent, target, f"reject: {reason}")
            rejections = self._stage_rejections(session, stage)
            if 0 < settings.max_stage_rejections <= rejections:
                question = (
                    f"{stage} has been sent back {rejections} times. Latest reason: {reason} "
                    "Read the critique, then resume the run to try again or change the brief."
                )
                session.set_attention(target, question)
                session.emit(Event(
                    type="agent_attention", session_id=session.session_id, agent_id=target,
                    data={"question": question, "source": "rejection_limit"},
                ))
                return
            self.restart_agent(
                session, target, resume=False,
                extra_prompt=(
                    f"The {mem.role} rejected your {stage}: {reason}. The full reasoning is in "
                    f"{report_path(mem.role, stage)}; read it first. Revise every blocking issue, keep the "
                    "work that was not criticised, and record what you changed."
                ),
            )
            return

        # done / approve -> advance to next pipeline stage.
        next_stage = session.advance_stage()
        if next_stage is None:
            session.done = True
            session.emit(Event(
                type="pipeline_done",
                session_id=session.session_id,
                data={"goal": session.goal},
            ))
            return
        target = self._find_agent_for_role(session, next_stage)
        if target:
            target_mem = session.get_agent(target)
            if target_mem is None or target_mem.role not in role.can_handoff_to:
                session.emit(Event(
                    type="handoff_blocked",
                    session_id=session.session_id,
                    agent_id=from_agent,
                    data={"target": target, "reason": "role boundary"},
                ))
                return
            session.record_handoff(from_agent, target, kind)
            extra_prompt = None
            if get_role(next_stage).is_gate:
                gate_instruction = (
                    "Challenge the reasoning and idea worth before acceptance review."
                    if next_stage == "critic"
                    else "Perform an independent acceptance audit after reading the critic report."
                )
                extra_prompt = (
                    f"Evaluate the just-completed `{stage}` stage for project goal: {session.goal}. "
                    f"{gate_instruction} Apply every strict criterion and verify external claims."
                )
            elif kind == "approve":
                extra_prompt = f"The {mem.role} approved `{stage}`. Begin `{next_stage}` using only approved artifacts."
            self.start_agent(session, target, extra_prompt=extra_prompt)

    def _find_agent_for_role(self, session: Session, role_key: str) -> Optional[str]:
        for aid, mem in session.agents.items():
            if mem.role == role_key:
                return aid
        return None
