"""Prompt text for every role, one Markdown file per role in this directory.

``base.md`` is shared by all agents, ``report_standard.md`` defines the LaTeX
report every stage hands over, ``controller.md`` steers the LLM controller, and
``<role>.md`` holds each role. An operator can override any of them from the
dashboard; overrides live in ``<config_dir>/prompts/<name>.md`` and apply to the
next agent launch without touching the files in this package.
"""
from __future__ import annotations

from pathlib import Path

from ..config import settings

_DIR = Path(__file__).resolve().parent
ROLE_KEYS: tuple[str, ...] = (
    "literature-survey", "methodology", "experiment-executor", "paper-writer", "critic", "reviewer",
)
PROMPT_NAMES: tuple[str, ...] = ("base", "report_standard", *ROLE_KEYS, "controller", "assistant", "explain")


def _default(name: str) -> str:
    return (_DIR / f"{name}.md").read_text(encoding="utf-8")


BASE_AGENT_PROMPT = _default("base")
REPORT_STANDARD = _default("report_standard")
CONTROLLER_SYSTEM_PROMPT = _default("controller")
ROLE_PROMPTS: dict[str, str] = {key: _default(key) for key in ROLE_KEYS}
_DEFAULTS: dict[str, str] = {
    "base": BASE_AGENT_PROMPT, "report_standard": REPORT_STANDARD,
    "controller": CONTROLLER_SYSTEM_PROMPT, "assistant": _default("assistant"), "explain": _default("explain"), **ROLE_PROMPTS,
}


def _override_path(name: str) -> Path:
    if name not in _DEFAULTS:
        raise KeyError(f"Unknown prompt: {name!r}. Known: {list(_DEFAULTS)}")
    return settings.config_dir / "prompts" / f"{name}.md"


def default_prompt(name: str) -> str:
    return _DEFAULTS[name]


def get_prompt(name: str) -> str:
    """The prompt in effect: the operator's override, else the packaged text."""
    path = _override_path(name)
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _DEFAULTS[name]


def is_customized(name: str) -> bool:
    return _override_path(name).is_file()


def set_prompt(name: str, text: str | None) -> None:
    """Store an override, or remove it when ``text`` is None or the default."""
    path = _override_path(name)
    if text is None or text == _DEFAULTS[name]:
        path.unlink(missing_ok=True)
        return
    if not text.strip():
        raise ValueError("a prompt cannot be empty; reset it to use the default")
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".pending")
    pending.write_text(text, encoding="utf-8")
    pending.replace(path)


def get_role_prompt(role_key: str) -> str:
    return get_prompt(role_key)


def build_agent_prompt(role_key: str, extra_prompt: str | None = None) -> str:
    parts = [get_prompt("base"), get_prompt("report_standard"), get_prompt(role_key)]
    if extra_prompt:
        parts.append(f"Runtime task/context:\n{extra_prompt}")
    return "\n\n".join(parts)
