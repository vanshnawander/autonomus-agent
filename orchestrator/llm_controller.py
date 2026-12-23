"""LLM controller.

The controller is the brain. Each turn it receives a compact snapshot of one
agent's terminal state and returns a single structured JSON action. It never
runs inside the terminal — it watches terminals and decides what to send.

We use the OpenAI client (works against OpenAI, OpenRouter, a local server, etc.
via DEVIN_ORCH_LLM_BASE_URL). The response is parsed into `ControllerDecision`
with a strict schema; on any parse failure we fall back to a safe "wait".
"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Optional

from openai import APIStatusError, OpenAI

from . import claude_completion
from .agents import get_adapter
from .config import settings
from .prompts import CONTROLLER_SYSTEM_PROMPT, get_prompt
from .schemas import ActionType, AgentState, ControllerDecision, Risk

log = logging.getLogger(__name__)


# The controller's system prompt is imported from prompts.py (single source of
# truth for all prompt text). Kept as a module-level alias for backward compat.
SYSTEM_PROMPT = CONTROLLER_SYSTEM_PROMPT

# The JSON schema we ask the model to fill. We also validate with pydantic.
_RESPONSE_SCHEMA = {
    "type": "object",
    "required": ["state", "action", "reason"],
    "properties": {
        "state": {
            "type": "string",
            "enum": [s.value for s in AgentState],
        },
        "action": {
            "type": "string",
            "enum": [a.value for a in ActionType],
        },
        "target_agent": {"type": ["string", "null"]},
        "text": {"type": ["string", "null"]},
        "key": {"type": ["string", "null"]},
        "duration_ms": {"type": ["integer", "null"]},
        "confidence": {"type": "number"},
        "risk": {
            "type": "string",
            "enum": [r.value for r in Risk],
        },
        "reason": {"type": "string"},
    },
}


# The key or credit is the problem, so retrying the same endpoint can't help.
_ACCOUNT_ERRORS = {401, 402, 403}
_FALLBACK_S = 1800


def _json_object(text: str) -> str:
    """The JSON object in an answer that may carry a code fence or a sentence."""
    start, end = text.find("{"), text.rfind("}")
    return text[start:end + 1] if 0 <= start < end else text


class LLMController:
    """Calls the LLM and returns a `ControllerDecision`."""

    # While the endpoint refuses the account, Claude answers instead.
    _endpoint_retry_at = 0.0

    def __init__(self) -> None:
        kwargs = {"api_key": settings.llm_api_key or "missing"}
        if settings.llm_base_url:
            kwargs["base_url"] = settings.llm_base_url
        self._client = OpenAI(**kwargs, timeout=20.0, max_retries=0)
        self.last_error: Optional[str] = None
        self.consecutive_errors = 0
        # Each agent loop calls decide() on its own thread.
        self._usage = threading.local()

    def take_usage(self) -> Optional[dict]:
        """Token counts of this thread's last decide() call, once."""
        usage = getattr(self._usage, "last", None)
        self._usage.last = None
        return usage

    def _note_usage(self, resp) -> None:
        usage = getattr(resp, "usage", None)
        if usage is None:
            return
        details = getattr(usage, "prompt_tokens_details", None)
        cached = int(getattr(details, "cached_tokens", 0) or 0)
        self._usage.last = {
            "model": settings.llm_model, "input": max(0, int(usage.prompt_tokens or 0) - cached),
            "cache_read": cached, "output": int(usage.completion_tokens or 0), "requests": 1,
        }

    def ping(self) -> tuple[bool, str]:
        """One tiny request, so an operator can check key, model, and endpoint."""
        started = time.monotonic()
        try:
            if settings.llm_model.startswith(claude_completion.PREFIX):
                claude_completion.complete(get_adapter("claude-code").command(), settings.llm_model, "Reply with OK.", "OK?")
                return True, f"{settings.llm_model} answered in {time.monotonic() - started:.1f} s"
            resp = self._client.chat.completions.create(
                model=settings.llm_model, max_tokens=64,
                messages=[{"role": "user", "content": "Reply with OK."}],
            )
            if not getattr(resp, "choices", None):
                raise RuntimeError(f"provider returned no choices: {getattr(resp, 'error', None)}")
        except Exception as exc:  # noqa: BLE001 - reported to the operator
            return False, f"{type(exc).__name__}: {exc}"[:400]
        return True, f"{settings.llm_model} answered in {time.monotonic() - started:.1f} s"

    def _answer(self, user_msg: str) -> str:
        """The model's raw answer, from Claude Code or the configured endpoint."""
        schema = "Respond with a JSON object matching this schema:\n" + json.dumps(_RESPONSE_SCHEMA)
        if settings.llm_model.startswith(claude_completion.PREFIX):
            return self._ask_claude(settings.llm_model, schema, user_msg)
        if time.monotonic() < self._endpoint_retry_at:
            return self._ask_claude(settings.llm_fallback_model, schema, user_msg)
        try:
            return self._ask_endpoint(schema, user_msg)
        except APIStatusError as exc:
            if exc.status_code not in _ACCOUNT_ERRORS or not self._can_fall_back():
                raise
            log.warning("Controller endpoint refused the account (%s); using %s for %d minutes",
                        exc.status_code, settings.llm_fallback_model, _FALLBACK_S // 60)
            self._endpoint_retry_at = time.monotonic() + _FALLBACK_S
            return self._ask_claude(settings.llm_fallback_model, schema, user_msg)

    @staticmethod
    def _can_fall_back() -> bool:
        return bool(settings.llm_fallback_model) and claude_completion.available(get_adapter("claude-code").command())

    def _ask_claude(self, model: str, schema: str, user_msg: str) -> str:
        text, self._usage.last = claude_completion.complete(
            get_adapter("claude-code").command(), model, get_prompt("controller") + "\n\n" + schema, user_msg)
        return text

    def _ask_endpoint(self, schema: str, user_msg: str) -> str:
        request = {
            "model": settings.llm_model,
            "temperature": settings.llm_temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": get_prompt("controller")},
                {"role": "system", "content": schema},
                {"role": "user", "content": user_msg},
            ],
        }
        if settings.llm_reasoning_effort != "default" and "openrouter.ai" in settings.llm_base_url:
            request["extra_body"] = {"reasoning": {"effort": settings.llm_reasoning_effort}}
        if settings.llm_max_tokens > 0:
            request["max_tokens"] = settings.llm_max_tokens
        resp = self._client.chat.completions.create(**request)
        self._note_usage(resp)
        if not getattr(resp, "choices", None):
            # Some gateways answer HTTP 200 with an error body and no choices.
            detail = getattr(resp, "error", None) or "empty response"
            raise RuntimeError(f"provider returned no choices: {detail}")
        return resp.choices[0].message.content or "{}"

    def decide(self, snapshot: dict, visible_terminal: str, recent_output: str) -> ControllerDecision:
        """Ask the LLM for the next action. Always returns a ControllerDecision."""
        user_msg = json.dumps(
            {
                **snapshot,
                "visible_terminal": visible_terminal,
                "recent_output": recent_output,
            },
            ensure_ascii=False,
            indent=2,
        )
        try:
            raw = self._answer(user_msg)
            data = json.loads(_json_object(raw))
            # `state` only labels the decision. A near-miss such as "working" must
            # not cost a retry; action and risk stay strictly validated.
            if isinstance(data, dict) and data.get("state") not in {state.value for state in AgentState}:
                data["state"] = AgentState.thinking.value
            decision = ControllerDecision.model_validate(data)
            self.last_error = None
            self.consecutive_errors = 0
            return decision
        except Exception as exc:  # noqa: BLE001 - we must never crash the loop
            self.consecutive_errors += 1
            self.last_error = f"{type(exc).__name__}: {exc}"[:500]
            permanent = getattr(exc, "status_code", None) in {400, 401, 403, 404}
            exhausted = permanent or self.consecutive_errors >= 3
            log.warning("LLM controller failed (%s); attempt %s", self.last_error, self.consecutive_errors)
            return ControllerDecision(
                state=AgentState.needs_human if exhausted else AgentState.thinking,
                action=ActionType.ask_human if exhausted else ActionType.wait,
                duration_ms=min(1000 * 2 ** min(self.consecutive_errors, 4), 10000),
                confidence=0.0,
                risk=Risk.unknown,
                reason=(f"controller error: {self.last_error}. "
                        + ("Controller suspended; repair configuration and resume the agent."
                           if exhausted else "Retrying after bounded backoff.")),
            )



# A no-LLM fallback controller used in tests / when no API key is configured.
# It only knows how to wait and escalate — never sends input autonomously.
class NullController:
    """Safe stub: always waits, escalates to human on idle."""

    def ping(self) -> tuple[bool, str]:
        return False, "No controller API key is configured."

    def decide(self, snapshot: dict, visible_terminal: str, recent_output: str) -> ControllerDecision:
        return ControllerDecision(
            state=AgentState.thinking,
            action=ActionType.wait,
            duration_ms=1000,
            confidence=0.0,
            risk=Risk.low,
            reason="null controller: no LLM configured",
        )


def make_controller() -> LLMController | NullController:
    if settings.llm_api_key and settings.llm_api_key != "missing":
        return LLMController()
    log.warning(
        "No DEVIN_ORCH_LLM_API_KEY / OPENAI_API_KEY set; using NullController. "
        "The orchestrator will run but never send autonomous input."
    )
    return NullController()
