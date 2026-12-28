"""Settings an operator can change from the dashboard.

Every entry maps to an environment variable the rest of the code already reads.
Changes are stored in ``<config_dir>/settings.json`` and win over ``.env``;
resetting one restores the value the process started with. Secrets, executable
paths, and the high-risk approval gate are deliberately not listed: they cannot
be changed over HTTP.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from threading import Lock
from typing import Any, Optional

from .agents import list_adapters
from .config import settings


@dataclass(frozen=True)
class Spec:
    key: str
    label: str
    help: str
    type: str = "string"  # string | number | boolean | select
    default: Any = ""
    attr: Optional[str] = None
    minimum: float = 0
    maximum: float = 1e9
    restart_required: bool = False


@dataclass(frozen=True)
class Group:
    id: str
    title: str
    description: str
    specs: tuple[Spec, ...]


SECRETS = (
    ("OPENROUTER_API_KEY", "Controller API key", "Set OPENROUTER_API_KEY (or DEVIN_ORCH_LLM_API_KEY) in .env, then restart the server."),
)


def _groups() -> tuple[Group, ...]:
    models = tuple(
        Spec(f"{a.env_prefix}_MODEL", f"{a.display_name} model", a.model_hint or "Empty uses the CLI's own default.",
             attr="devin_model" if a.name == "devin" else None,
             default="swe-2-high" if a.name == "devin" else "")
        for a in list_adapters()
    )
    return (
        Group("agents", "Agents", "Which CLI does the work, and with which model. Applies to the next agent start.", (
            Spec("DEVIN_ORCH_AGENT_CLI", "Default agent CLI", "Used by new runs unless the run or agent picks another.",
                 "select", "claude-code", "default_agent_cli"),
            *models,
        )),
        Group("controller", "Controller", "The small model that watches terminals and answers routine prompts.", (
            Spec("DEVIN_ORCH_LLM_MODEL", "Model", "Model id at the configured endpoint, or a Claude model such as claude-haiku-5-5 to use your Claude Code login.", "string",
                 "z-ai/glm-5.3-flash", "llm_model"),
            Spec("DEVIN_ORCH_LLM_FALLBACK_MODEL", "Fallback model",
                 "Claude model used when the endpoint refuses the key or has no credit. Empty turns it off.", "string",
                 "claude-haiku-5-5", "llm_fallback_model"),
            Spec("DEVIN_ORCH_LLM_TEMP", "Temperature", "0 is most repeatable.", "number", 0.2, "llm_temperature", 0, 2),
            Spec("DEVIN_ORCH_LLM_REASONING", "Reasoning effort",
                 "Low answers in about 2 seconds; agents wait for every answer. Only used with OpenRouter.",
                 "select", "low", "llm_reasoning_effort"),
            Spec("DEVIN_ORCH_LLM_MAX_TOKENS", "Output token cap", "0 uses the provider's default, which can reserve a lot of credit.", "number", 4000,
                 "llm_max_tokens", 0, 200000),
        )),
        Group("assistant", "Reading assistant", "Answers your questions about the paper or report you have open.", (
            Spec("DEVIN_ORCH_ASSISTANT_MODEL", "Model", "A Claude model; it runs on your Claude Code login.", "string",
                 "claude-sonnet-5-6", "assistant_model"),
        )),
        Group("limits", "Limits and escalation", "When an agent is retried and when it stops to ask you.", (
            Spec("DEVIN_ORCH_MAX_RETRIES", "Restarts after a crash", "Times an agent process is restarted.", "number", 2,
                 "max_retries", 0, 20),
            Spec("DEVIN_ORCH_MAX_STAGE_REJECTIONS", "Rejections before asking you",
                 "Times one stage may be sent back. 0 means no limit.", "number", 5, "max_stage_rejections", 0, 100),
            Spec("DEVIN_ORCH_AGENT_TIMEOUT", "Agent time limit (seconds)", "0 means no limit.", "number", 0,
                 "agent_timeout_s", 0, 2_000_000),
            Spec("DEVIN_ORCH_STALL_ALERT", "No-progress alert (seconds)",
                 "Tells you when an agent and its subagents record nothing for this long. 0 turns it off.", "number", 1200,
                 "stall_alert_s", 0, 86400),
            Spec("DEVIN_ORCH_MAX_IDLE_WAITS", "Idle checks before asking you", "0 turns this off.", "number", 30,
                 "max_idle_waits_without_input", 0, 10000),
            Spec("DEVIN_ORCH_MAX_LOW_CONF_WAITS", "Unsure decisions before asking you",
                 "Consecutive low-confidence waits.", "number", 3, "max_low_confidence_waits", 1, 100),
        )),
        Group("reports", "Reports", "What a stage has to hand over.", (
            Spec("DEVIN_ORCH_REQUIRE_LATEX_REPORTS", "Require a compiled LaTeX report",
                 "A stage cannot finish until its report builds, and the survey not until it has written a "
                 "hypothesis page.", "boolean", True, "require_latex_reports"),
        )),
        Group("machine", "This machine", "How experiments treat the computer they run on.", (
            Spec("DEVIN_ORCH_GPU_FAN_BOOST", "Full fan speed while the GPU works",
                 "On when a run uses this computer's GPU, off a minute after it stops. MSI laptops only; needs scripts/setup_fan_control.sh once.",
                 "boolean", True, "gpu_fan_boost"),
        )),
        Group("services", "Services", "Local services the agents use.", (
            Spec("SEARXNG_URL", "SearXNG address", "http(s) address of the search service.", "string",
                 "http://127.0.0.1:8080", "searxng_url"),
        )),
        Group("terminal", "Terminal", "Timing for reading agent terminals.", (
            Spec("DEVIN_ORCH_QUIET_MS", "Quiet time (ms)", "Silence before a terminal counts as idle.", "number", 1200,
                 "quiet_ms", 100, 60000),
            Spec("DEVIN_ORCH_COLS", "Columns", "Width of new terminals.", "number", 120, "terminal_cols", 60, 400),
            Spec("DEVIN_ORCH_ROWS", "Rows", "Height of new terminals.", "number", 40, "terminal_rows", 20, 200),
        )),
    )


class RuntimeSettings:
    """Reads, validates, applies, and stores operator overrides."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._path = settings.config_dir / "settings.json"
        self._specs = {spec.key: spec for group in _groups() for spec in group.specs}
        self._started_with = {key: os.environ.get(key) for key in self._specs}
        self._overrides: dict[str, Any] = {}
        for key, value in self._load().items():
            if key in self._specs:
                try:
                    self._overrides[key] = self._validate(self._specs[key], value)
                except ValueError:
                    continue
                self._apply(self._specs[key], self._overrides[key])

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _options(spec: Spec) -> Optional[list[str]]:
        if spec.key == "DEVIN_ORCH_LLM_REASONING":
            return ["low", "medium", "high", "default"]
        return [a.name for a in list_adapters()] if spec.key == "DEVIN_ORCH_AGENT_CLI" else None

    def _validate(self, spec: Spec, value: Any) -> Any:
        if spec.type == "boolean":
            if not isinstance(value, bool):
                raise ValueError(f"{spec.label} must be true or false")
            return value
        if spec.type == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{spec.label} must be a number")
            if not spec.minimum <= value <= spec.maximum:
                raise ValueError(f"{spec.label} must be between {spec.minimum:g} and {spec.maximum:g}")
            if isinstance(spec.default, int) and value != int(value):
                raise ValueError(f"{spec.label} must be a whole number")
            return int(value) if isinstance(spec.default, int) else float(value)
        if not isinstance(value, str) or len(value) > 300 or any(ord(c) < 32 for c in value):
            raise ValueError(f"{spec.label} must be a single line of text")
        value = value.strip()
        options = self._options(spec)
        if options is not None and value not in options:
            raise ValueError(f"{spec.label} must be one of {', '.join(options)}")
        if spec.key == "SEARXNG_URL" and not value.startswith(("http://", "https://")):
            raise ValueError(f"{spec.label} must start with http:// or https://")
        if spec.key.endswith("_MODEL") and value.startswith("-"):
            raise ValueError(f"{spec.label} is not a model name")
        return value

    @staticmethod
    def _apply(spec: Spec, value: Any) -> None:
        text = str(value).lower() if isinstance(value, bool) else str(value)
        os.environ[spec.key] = text
        if spec.attr:
            setattr(settings, spec.attr, value)

    def _baseline(self, spec: Spec) -> Any:
        raw = self._started_with[spec.key]
        if raw is None:
            return spec.default
        if spec.type == "boolean":
            return raw.lower() in ("1", "true", "yes")
        if spec.type == "number":
            return int(raw) if isinstance(spec.default, int) else float(raw)
        return raw

    def _reset(self, spec: Spec) -> None:
        self._apply(spec, self._baseline(spec))
        if self._started_with[spec.key] is None:
            os.environ.pop(spec.key, None)

    def update(self, values: dict[str, Any]) -> None:
        """Apply all changes, or none when any of them is invalid."""
        unknown = sorted(set(values) - set(self._specs))
        if unknown:
            raise ValueError(f"unknown setting: {', '.join(unknown)}")
        checked = {k: None if v is None else self._validate(self._specs[k], v) for k, v in values.items()}
        with self._lock:
            merged = dict(self._overrides)
            for key, value in checked.items():
                if value is None:
                    merged.pop(key, None)
                else:
                    merged[key] = value
            self._path.parent.mkdir(parents=True, exist_ok=True)
            pending = self._path.with_suffix(".pending")
            pending.write_text(json.dumps(merged, indent=2, sort_keys=True), encoding="utf-8")
            pending.replace(self._path)
            self._overrides = merged
            for key, value in checked.items():
                if value is None:
                    self._reset(self._specs[key])
                else:
                    self._apply(self._specs[key], value)

    def describe(self) -> dict:
        groups = []
        for group in _groups():
            rows = []
            for spec in group.specs:
                if spec.key in self._overrides:
                    source, value = "override", self._overrides[spec.key]
                else:
                    source = "default" if self._started_with[spec.key] is None else "env"
                    value = self._baseline(spec)
                rows.append({
                    "key": spec.key, "label": spec.label, "help": spec.help, "type": spec.type,
                    "options": self._options(spec), "value": value, "default": spec.default,
                    "source": source, "restart_required": spec.restart_required,
                })
            groups.append({"id": group.id, "title": group.title, "description": group.description, "settings": rows})
        return {
            "groups": groups,
            "secrets": [
                {"key": key, "label": label, "help": text,
                 "configured": bool(settings.llm_api_key and settings.llm_api_key != "missing")}
                for key, label, text in SECRETS
            ],
        }
