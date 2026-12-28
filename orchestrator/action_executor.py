"""Carry out one controller decision, or wait for a human to approve it."""
from __future__ import annotations

import threading
import time
from typing import Optional

from .agents import get_adapter
from .pty_manager import PTYSession
from .roles import get_role
from .schemas import ActionType, AgentStatus, ControllerDecision, Event, FeedbackMode
from .session_store import Session


class ActionExecutor:
    """Mixin for the Orchestrator."""

    # ------------------------------------------------------------------ execution

    def _execute_decision(self, session: Session, agent_id: str, decision: ControllerDecision) -> None:
        sess = self.pty.get(agent_id, session.session_id)
        if decision.action == ActionType.wait:
            return  # the control loop waits, because it must keep reading the terminal
        if decision.action == ActionType.mark_done:
            # Completion is a state transition, not a terminal keystroke. Only
            # validated output markers in _check_markers may advance the stage.
            session.emit(Event(
                type="controller_mark_done_rejected",
                session_id=session.session_id,
                agent_id=agent_id,
                data={"reason": "completion requires a validated stage marker"},
            ))
            if sess and sess.is_alive():
                mem = session.get_agent(agent_id)
                stage = mem.role if mem else "stage"
                sess.send_line(
                    f"Completion was not accepted. Verify all artifacts, then print exactly "
                    f"`AGENT_DONE {stage}` on its own line, without the backticks."
                )
            return
        if decision.action == ActionType.terminate:
            self.stop_agent(session, agent_id)
            return
        if decision.action == ActionType.ask_human:
            session.set_attention(agent_id, decision.reason)
            session.set_status(agent_id, AgentStatus.paused)
            session.emit(Event(
                type="agent_attention",
                session_id=session.session_id,
                agent_id=agent_id,
                data={"question": decision.reason, "risk": decision.risk.value},
            ))
            # Legacy event name kept for existing consumers.
            session.emit(Event(
                type="human_approval_needed",
                session_id=session.session_id,
                agent_id=agent_id,
                data={"question": decision.reason, "risk": decision.risk.value},
            ))
            return
        if decision.action == ActionType.ask_other_agent:
            target = decision.target_agent
            if target:
                session.emit(Event(
                    type="agent_to_agent",
                    session_id=session.session_id,
                    agent_id=agent_id,
                    data={"target": target, "message": decision.text},
                ))
                # Mediate: send the question to the other agent's terminal.
                target_sess = self.pty.get(target, session.session_id)
                if target_sess and target_sess.is_alive():
                    target_sess.send_line(decision.text or "")
                else:
                    # Queue as feedback for when that agent runs.
                    session.add_feedback(target, decision.text or "", FeedbackMode.context)
            return
        if decision.action == ActionType.transfer_to_agent:
            # Pipeline transitions are state changes and must come only from a
            # stage-matched marker handled by _check_markers. Letting the LLM
            # controller transfer directly can replay a stale marker visible in
            # a resumed terminal and bypass the reviewer gate.
            session.emit(Event(
                type="controller_transfer_rejected",
                session_id=session.session_id,
                agent_id=agent_id,
                data={
                    "target": decision.target_agent,
                    "reason": "handoff requires a validated stage marker",
                },
            ))
            if sess and sess.is_alive():
                mem = session.get_agent(agent_id)
                if mem and get_role(mem.role).is_gate:
                    reviewed_stage = self._reviewed_stage_for_gate(session)
                    if reviewed_stage is None:
                        return
                    sess.send_line(
                        "Do not transfer directly. Finish the current gate and print exactly "
                        f"`APPROVE {reviewed_stage}` or `REJECT {reviewed_stage}: <actionable reasons>` "
                        "on its own line, without the backticks."
                    )
            return
        # Terminal keystroke actions.
        if sess and sess.is_alive():
            menu = get_adapter(session.cli_for(agent_id)).menu_state(sess.capture_visible_screen())
            confirms_menu = (
                decision.action == ActionType.press_enter
                or (
                    decision.action == ActionType.press_key
                    and (decision.key or "").lower() in {"1", "enter", "return"}
                )
            )
            if menu.active and confirms_menu:
                # Only a highlighted one-time approval may be confirmed; never a
                # "don't ask again"/"allow always" option.
                if menu.approve_selected:
                    sess.send_enter()
                return
            self._apply_action(sess, decision.action, decision.text, decision.key)

    @staticmethod
    def _apply_action(
        sess: PTYSession,
        action: ActionType,
        text: Optional[str] = None,
        key: Optional[str] = None,
    ) -> None:
        if action == ActionType.send_text:
            sess.send_text(text or "")
        elif action == ActionType.send_line:
            sess.send_line(text or "")
        elif action == ActionType.press_enter:
            sess.send_enter()
        elif action == ActionType.press_key:
            sess.press_key(key or "enter")
        elif action == ActionType.send_ctrl_c:
            sess.send_ctrl_c()
        elif action == ActionType.send_escape:
            sess.send_escape()

    # ------------------------------------------------------------------ approval wait

    def _wait_for_approval(
        self,
        session: Session,
        agent_id: str,
        approval_id: str,
        stop_evt: threading.Event,
    ) -> Optional[bool]:
        """Block until resolved and return True for approval, False for denial."""
        while not stop_evt.is_set():
            verdict = self.safety.consume_resolution(approval_id)
            if verdict is not None:
                return verdict
            items = self.safety.pending(session_id=session.session_id)
            if not any(i.id == approval_id for i in items):
                # Missing without an explicit verdict is treated as denial.
                return False
            time.sleep(0.5)
        return None
