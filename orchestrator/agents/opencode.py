"""OpenCode adapter (OpenCode 1.x and 2.x).

OpenCode 2 changed three things this adapter depends on:

* The TUI attaches to a shared background service by default. That service
  keeps the environment it was started with, so a per-agent
  ``OPENCODE_CONFIG_CONTENT`` (the permission policy) and provider keys from
  the orchestrator's ``.env`` would be silently ignored. Every v2 invocation
  therefore passes ``--standalone`` to get a private server that reads the
  agent's own environment.
* The TUI no longer accepts ``--model``; the model is set through config.
* ``opencode export`` moved to ``opencode session export``.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Optional

from .base import AgentAdapter, Capabilities, LaunchContext, MenuState, tail_excerpt

# Read-only shell commands OpenCode may run without a confirmation menu. Every
# other command asks, so the controller and SafetyGate see it.
_READONLY_BASH = (
    "ls", "ls *", "pwd", "cat *", "head *", "tail *", "wc *", "grep *", "rg *", "find *",
    "git status*", "git diff*", "git log*", "git show*", "which *", "echo *",
)

# Flags that would bypass the injected permission policy: `--auto` approves
# everything not explicitly denied, and `--server` attaches to a server that
# was not started with this agent's environment.
_FORBIDDEN_FLAGS = ("--auto",)
_FORBIDDEN_VALUE_FLAGS = ("--server",)
# Only used when the installed version cannot be determined.
_ASSUMED_MAJOR = 2
_VERSION_RE = re.compile(r"(\d+)\.\d+")
_major_cache: dict[str, int] = {}
# Banner shown while OpenCode retries a failing provider call. It keeps the
# busy indicator up, so a permanent failure (a daily quota, for instance)
# would otherwise look like work in progress forever.
_RETRY_BANNER = re.compile(r"Retrying in \S+ · attempt (\d+) · (.+(?:\n[ \t]+(?!\S+ · )\S.*)?)")
_RETRY_ATTEMPTS_BEFORE_ESCALATION = 3
# Footer the TUI prints under each finished turn: `Build · <model> · 556ms`
# (also `11.2s`, `1m 26s`).
_TURN_FOOTER = re.compile(r"^[ \t]+\S+ · .+ · (?:\d+[hm] )*\d+(?:\.\d+)?(?:ms|s)\b")


def permission_config() -> dict:
    bash: dict[str, str] = {"*": "ask"}
    bash.update({pattern: "allow" for pattern in _READONLY_BASH})
    return {
        "permission": {
            "edit": "allow",
            "bash": bash,
            "webfetch": "allow",
            "external_directory": "ask",
        }
    }


def _clean_extra_args(args: list[str]) -> list[str]:
    cleaned: list[str] = []
    skip_next = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        if arg in _FORBIDDEN_FLAGS or arg.startswith(tuple(f"{flag}=" for flag in _FORBIDDEN_VALUE_FLAGS)):
            continue
        if arg in _FORBIDDEN_VALUE_FLAGS:
            skip_next = True
            continue
        cleaned.append(arg)
    return cleaned


class OpenCodeAdapter(AgentAdapter):
    name = "opencode"
    display_name = "OpenCode"
    description = "sst/opencode terminal agent; works with any provider configured in OpenCode."
    default_command = "opencode"
    model_hint = "provider/model from `opencode models`, e.g. openrouter/z-ai/glm-5.3-flash"
    notes = (
        "Permissions injected through OPENCODE_CONFIG_CONTENT: edits allowed, read-only shell "
        "commands allowed, every other shell command asks. Set your own OPENCODE_CONFIG_CONTENT "
        "to override. OpenCode 2 runs with --standalone so that policy and the orchestrator's "
        "provider keys apply. Session ids are discovered with `opencode session list`."
    )
    capabilities = Capabilities(resume=True, trace_export=True, session_id_capture=True)
    busy_markers = ("esc interrupt", "esc to interrupt")
    controller_guidance = (
        "OpenCode: full-screen TUI; the composer is the bordered box (┃) above the model/agent line. "
        "While a response streams the footer shows `esc interrupt` — wait. If the composer holds a "
        "complete unsent instruction while idle, press_enter once. Permission prompts show "
        "`Permission required` with `Allow once`, `Always allow` (`Allow always` in 1.x), `Reject`; "
        "press_enter accepts the highlighted `Allow once`, send_escape rejects and interrupts the "
        "turn. Never choose the always-allow option."
    )

    def major_version(self) -> int:
        """Major version of the installed CLI, cached per command."""
        command = self.command()
        if command not in _major_cache:
            major = _ASSUMED_MAJOR
            try:
                proc = subprocess.run(
                    shlex.split(command) + ["--version"],
                    capture_output=True, text=True, timeout=15, check=False,
                )
                match = _VERSION_RE.search(proc.stdout or proc.stderr or "")
                if match:
                    major = int(match.group(1))
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            _major_cache[command] = major
        return _major_cache[command]

    def _base_argv(self) -> list[str]:
        argv = shlex.split(self.command())
        if self.major_version() >= 2:
            argv.append("--standalone")
        return argv

    def build_argv(self, ctx: LaunchContext) -> list[str]:
        argv = self._base_argv()
        if ctx.resume_session_id:
            argv += ["--session", ctx.resume_session_id]
        model = ctx.model or self.default_model()
        if model and self.major_version() < 2:
            argv += ["--model", model]
        argv += _clean_extra_args(self.extra_args())
        argv += ["--prompt", ctx.prompt]
        return argv

    def prepare_env(self, env: dict[str, str], ctx: LaunchContext) -> dict[str, str]:
        env = super().prepare_env(env, ctx)
        raw = env.get("OPENCODE_CONFIG_CONTENT")
        if raw is None:
            config = permission_config()
        else:
            # An operator-supplied config replaces the default policy; only
            # the model is added to it, and only when it parses.
            try:
                config = json.loads(raw)
            except ValueError:
                return env
            if not isinstance(config, dict):
                return env
        model = ctx.model or self.default_model()
        if model and self.major_version() >= 2:
            config["model"] = model
            # `model` is only the default "when no session or agent model is
            # selected": the TUI can prefer its recently-used list over it.
            # The agent-level model always wins, so pin it there as well.
            agents = config.setdefault("agents", {})
            if isinstance(agents, dict) and isinstance(agents.setdefault("build", {}), dict):
                agents["build"]["model"] = model
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps(config)
        return env

    def error_state(self, screen: str) -> Optional[str]:
        retries = _RETRY_BANNER.findall(screen)
        if retries and int(retries[-1][0]) >= _RETRY_ATTEMPTS_BEFORE_ESCALATION:
            return f"still failing after {retries[-1][0]} retries: " + " ".join(retries[-1][1].split())[:360]
        # A failed turn ends the transcript with an `Error: <message>`
        # paragraph above the turn footer. Only the last turn counts, so an
        # error that a later turn recovered from is ignored.
        lines = screen.splitlines()
        footers = [index for index, line in enumerate(lines) if _TURN_FOOTER.match(line)]
        if not footers:
            return None
        block: list[str] = []
        for line in reversed(lines[max(0, footers[-1] - 14):footers[-1]]):
            text = line.strip()
            if not text:
                if block:
                    break
                continue  # blank separator between the paragraph and the footer
            if text.startswith(("┃", "│")) or _TURN_FOOTER.match(line):
                break
            block.append(text)
        block.reverse()
        if not block or not block[0].startswith("Error: "):
            return None
        return " ".join(block)[len("Error: "):][:400]

    def menu_state(self, screen: str) -> MenuState:
        if not ("Permission required" in screen and "Allow once" in screen):
            return MenuState()
        # The TUI marks the highlighted button with color only, which does not
        # survive screen rendering. "Allow once" is the default selection.
        return MenuState(active=True, approve_selected=True, excerpt=tail_excerpt(screen))

    def _sessions(self, cwd: Optional[str]) -> list[dict]:
        data = self._run_json(self._base_argv() + ["session", "list", "--format", "json"], cwd)
        return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []

    def discover_session_id(self, cwd: Optional[str], started_at: Optional[float]) -> Optional[str]:
        if started_at is None:
            return None
        threshold_ms = (started_at - 2) * 1000
        real_cwd = os.path.realpath(cwd) if cwd else None
        candidates = []
        for item in self._sessions(cwd):
            sid, created = item.get("id"), item.get("created")
            if not isinstance(sid, str) or not isinstance(created, (int, float)) or created < threshold_ms:
                continue
            directory = item.get("directory")
            if real_cwd and isinstance(directory, str) and os.path.realpath(directory) != real_cwd:
                continue
            candidates.append((created, sid))
        return max(candidates)[1] if candidates else None

    def export_trace(self, session_id: str, cwd: Optional[str], dest: Path) -> Optional[Path]:
        export = ["session", "export"] if self.major_version() >= 2 else ["export"]
        try:
            proc = subprocess.run(
                self._base_argv() + export + [session_id],
                cwd=cwd, capture_output=True, text=True, timeout=30, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(proc.stdout, encoding="utf-8")
        return dest
