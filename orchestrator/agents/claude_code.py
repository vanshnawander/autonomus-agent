"""Claude Code adapter."""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import uuid
from pathlib import Path
from typing import Optional

from ..config import settings
from ..usage import claude_last_activity
from .base import (
    AgentAdapter, Capabilities, LaunchContext, MenuState, StartupAction, screen_lines, tail_excerpt,
)

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_RESUME_HINT = re.compile(rf"claude\s+(?:--resume|-r)\s+({_UUID})")
# Tool permission prompt: "Do you want to proceed?" / "Do you want to make this
# edit to x?" followed by numbered options ending in "No, and tell Claude ...".
_MENU_QUESTION = re.compile(r"Do you want to (?:proceed|make this edit|create|run|allow|fetch)", re.IGNORECASE)
# A spinner line can be left over behind the option ("1. Yesling…"), so the word
# may run on. _YES_WORD: do not end these patterns with \b.
_MENU_OPTION_YES = re.compile(r"(?m)^\s*(?:❯\s*)?1\.\s+Yes")
_MENU_YES_SELECTED = re.compile(r"(?m)^\s*❯\s*1\.\s+Yes")
# The request starts below the last full-width rule. A line that continues the
# one above, because the terminal wrapped it, has an extra space after the bar.
_MENU_RULE = re.compile(r"(?m)^\s*─{40,}\s*$")
_MENU_HIDDEN = re.compile(r"\bmore lines?\b")
_WRAPPED = re.compile(r"[ \t]*\n[ \t]*│ {2,}(?=\S)")
_BAR = re.compile(r"(?m)^[ \t]*│ ?")
# Failures Claude Code cannot recover from by itself. They must start a line so
# that a paper or log mentioning them in passing does not count.
_ERROR_LINE = re.compile(
    r"^[\s⎿●⏺]*((?:You(?:'|’)ve (?:hit|reached) your .{0,40}limit|Claude (?:AI )?usage limit reached|"
    r"\S+ limit reached\b|Credit balance is too low|Invalid API key|Please run /login|"
    r"API Error: (?:401|403|429)).*)$",
    re.IGNORECASE | re.MULTILINE,
)
_REPO = Path(__file__).resolve().parents[2]
# Primary-source hosts agents may read without asking the controller each time.
_READ_DOMAINS = (
    "arxiv.org", "export.arxiv.org", "openreview.net", "aclanthology.org", "proceedings.mlr.press",
    "proceedings.neurips.cc", "papers.nips.cc", "huggingface.co", "github.com", "raw.githubusercontent.com",
    "transformer-circuits.pub", "doi.org",
)
_TRUST_YES_SELECTED = re.compile(r"(?m)^\s*❯\s*Yes, I trust this folder")


class ClaudeCodeAdapter(AgentAdapter):
    name = "claude-code"
    display_name = "Claude Code"
    description = "Anthropic's Claude Code CLI. Session id is assigned at launch, so resume is deterministic."
    default_command = "claude"
    model_hint = "Model alias or id, e.g. opus, sonnet, claude-opus-5-6"
    notes = (
        "Permission mode acceptEdits (override with DEVIN_ORCH_CLAUDE_CODE_PERMISSION_MODE); shell "
        "commands surface as approval menus for the controller and safety gate. The folder-trust "
        "dialog is accepted automatically only for workspaces under DEVIN_ORCH_WORKSPACE_ROOT."
    )
    capabilities = Capabilities(resume=True, trace_export=True, session_id_capture=True)
    busy_markers = ("esc to interrupt",)
    # Markers inherited when the orchestrator itself runs under Claude Code make
    # the child think it is a nested session (e.g. transcript saving disabled).
    strip_env = (
        "CLAUDECODE",
        "CLAUDE_CODE_ENTRYPOINT",
        "CLAUDE_CODE_CHILD_SESSION",
        "CLAUDE_CODE_SESSION_ID",
        "CLAUDE_CODE_SESSION_ATTENDED",
        "CLAUDE_CODE_MESSAGING_SOCKET",
        "CLAUDE_CODE_MESSAGING_TOKEN",
        "CLAUDE_CODE_EXECPATH",
        "CLAUDE_CODE_SSE_PORT",
        "CLAUDE_PID",
    )
    controller_guidance = (
        "Claude Code: the composer is the line starting with `❯` between two horizontal rules. "
        "While working, the footer shows `esc to interrupt` — wait. Tool permission prompts read "
        "`Do you want to proceed?` with `❯ 1. Yes`, `2. Yes, and don't ask again ...`, sometimes "
        "`Yes, and switch to auto mode`, and `No`. press_enter approves the highlighted option once; "
        "send_escape rejects. Never choose a 'don't ask again' or 'auto mode' option. Subagents of "
        "this session show their prompts here too; judge them the same way."
    )

    def permission_mode(self) -> str:
        return os.environ.get(f"{self.env_prefix}_PERMISSION_MODE", "acceptEdits")

    @staticmethod
    def allowed_tools() -> list[str]:
        """Calls that need no controller turn: our helpers, templates, logs, and paper sites.

        Everything else in the shell still surfaces as an approval prompt.
        """
        helpers = [
            f"Bash({settings.python_executable} {_REPO / 'orchestrator' / name}:*)"
            for name in ("searxng.py", "build_report.py")
        ]
        readable = (_REPO / "report_template", _REPO / "paper_template", settings.log_dir.resolve())
        helpers += [f"Read(/{path}/**)" for path in readable]
        return helpers + [f"WebFetch(domain:{domain})" for domain in _READ_DOMAINS]

    @staticmethod
    def blocking_plugins() -> list[str]:
        """Installed plugins that hook permission requests.

        Such a hook waits for an answer in the plugin's own app. A background
        subagent shows no prompt until the hook returns, so it would hang where
        neither the controller nor a person can see it. These plugins are off
        for orchestrated agents only; the user's own sessions keep them.
        """
        root = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
        try:
            installed = json.loads((root / "plugins" / "installed_plugins.json").read_text(encoding="utf-8"))["plugins"]
        except (OSError, ValueError, KeyError):
            return []
        found = []
        for name, installs in installed.items():
            for install in installs:
                try:
                    hooks = json.loads((Path(install["installPath"]) / "hooks" / "hooks.json").read_text(encoding="utf-8"))
                except (OSError, ValueError, KeyError, TypeError):
                    continue
                if (hooks.get("hooks") or {}).get("PermissionRequest"):
                    found.append(name)
                    break
        return sorted(found)

    def prepare_env(self, env: dict[str, str], ctx: LaunchContext) -> dict[str, str]:
        env = super().prepare_env(env, ctx)
        # Subagents use the agent's model, so a chosen model is also the ceiling.
        if model := ctx.model or self.default_model():
            env["CLAUDE_CODE_SUBAGENT_MODEL"] = model
        # A greyed-out suggested reply looks like a typed, unsent message to
        # anything that reads the terminal, and Enter does not send it.
        env["CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION"] = "false"
        return env

    def last_activity(self, session_id: str) -> Optional[float]:
        return claude_last_activity(session_id)

    def new_session_id(self) -> Optional[str]:
        return str(uuid.uuid4())

    def build_argv(self, ctx: LaunchContext) -> list[str]:
        argv = shlex.split(self.command())
        if ctx.resume_session_id:
            argv += ["--resume", ctx.resume_session_id]
        elif ctx.new_session_id:
            argv += ["--session-id", ctx.new_session_id]
        model = ctx.model or self.default_model()
        if model:
            argv += ["--model", model]
        argv += ["--permission-mode", ctx.permission_mode or self.permission_mode()]
        argv += ["--allowedTools", ",".join(self.allowed_tools())]
        if blocking := self.blocking_plugins():
            argv += ["--settings", json.dumps({"enabledPlugins": dict.fromkeys(blocking, False)})]
        argv += [arg for arg in self.extra_args() if arg not in _FORBIDDEN_ARGS]
        argv += ["--", ctx.prompt]
        return argv

    def startup_action(self, screen: str, trusted_workspace: bool) -> Optional[StartupAction]:
        if "Yes, I trust this folder" not in screen or not trusted_workspace:
            return None
        if _TRUST_YES_SELECTED.search(screen):
            return StartupAction("accept folder trust for the orchestrator workspace", ("\r",))
        # The default selection is "No, exit"; move down first and confirm on
        # the next observation once "Yes" is visibly selected.
        return StartupAction("select 'Yes, I trust this folder'", ("\x1b[B",))

    def menu_state(self, screen: str) -> MenuState:
        if not (_MENU_QUESTION.search(screen) and _MENU_OPTION_YES.search(screen)):
            return MenuState()
        return MenuState(
            active=True,
            approve_selected=_MENU_YES_SELECTED.search(screen) is not None,
            excerpt=tail_excerpt(screen),
            request=self._menu_request(screen),
        )

    @staticmethod
    def _menu_request(screen: str) -> Optional[str]:
        """The whole request, with wrapped command lines joined again."""
        rules = list(_MENU_RULE.finditer(screen))
        box = screen[rules[-1].end():] if rules else ""
        if not _MENU_QUESTION.search(box) or _MENU_HIDDEN.search(box):
            return None
        joined = _BAR.sub("", _WRAPPED.sub(" ", box))
        return "\n".join(line.rstrip() for line in joined.splitlines() if line.strip(" ╌"))

    def error_state(self, screen: str) -> Optional[str]:
        found = _ERROR_LINE.search("\n".join(screen_lines(screen)[-15:]))
        return found.group(1).strip()[:300] if found else None

    def extract_session_id(self, text: str) -> Optional[str]:
        match = _RESUME_HINT.search(text)
        return match.group(1) if match else None

    def export_trace(self, session_id: str, cwd: Optional[str], dest: Path) -> Optional[Path]:
        base = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
        matches = sorted(base.glob(f"*/{session_id}.jsonl"), key=lambda p: p.stat().st_mtime)
        if not matches:
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(matches[-1], dest)
        return dest


# Flags that would let environment config bypass the controller's approvals.
_FORBIDDEN_ARGS = {
    "--dangerously-skip-permissions",
    "--allow-dangerously-skip-permissions",
    "-p",
    "--print",
}
