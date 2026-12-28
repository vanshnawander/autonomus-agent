"""Google Antigravity CLI (`agy`) adapter."""
from __future__ import annotations

import os
import re
import shlex
import shutil
from pathlib import Path
from typing import Optional

from .base import AgentAdapter, Capabilities, LaunchContext, MenuState, StartupAction, screen_lines, tail_excerpt

# "Requesting permission for:\n   <command>\nRun this command?\n> 1. Yes, run command"
_MENU_QUESTION = re.compile(r"Requesting permission for:", re.IGNORECASE)
_MENU_OPTION_YES = re.compile(r"(?m)^\s*>?\s*1\.\s+Yes")
_MENU_YES_SELECTED = re.compile(r"(?m)^\s*>\s*1\.\s+Yes")
_TRUST_QUESTION = "Do you trust the contents of this project?"
_TRUST_YES_SELECTED = re.compile(r"(?m)^\s*>\s*Yes, I trust this folder")
# The banner is drawn under the dialog once it is answered, and the dialog text stays on screen.
_BANNER = re.compile(r"Antigravity CLI \d")
# Failures the CLI cannot recover from. The model retries "unavailable" nine times with growing waits.
_ERROR_LINE = re.compile(
    r"^[\s⎿●⚠\u2800-\u28ff]*((?:Model unavailable \(attempt \d+/\d+\)|(?:Quota|Rate limit|Usage limit)\b.{0,60}(?:exceeded|reached|exhausted)|"
    r"Authentication (?:failed|required)).*)$",
    re.IGNORECASE | re.MULTILINE,
)
_FORBIDDEN_ARGS = {"--dangerously-skip-permissions", "--mode=auto", "--remote-control", "--remote-agent", "-p", "--print", "--prompt"}


class AntigravityAdapter(AgentAdapter):
    name = "antigravity"
    display_name = "Antigravity CLI"
    description = "Google's Antigravity CLI (`agy`), Gemini models, interactive with accept-edits mode."
    default_command = "agy"
    model_hint = "Model id from `agy models`, e.g. gemini-4-hydrogen-low"
    notes = (
        "Runs `agy --mode accept-edits --prompt-interactive <prompt>`: file edits are approved, shell commands "
        "surface as approval menus for the controller and safety gate. The folder-trust dialog is accepted only for "
        "workspaces under DEVIN_ORCH_WORKSPACE_ROOT. Resume uses `--conversation <id>`; the id is found from the "
        "newest conversation file. Check the model works with `agy -p hi --model <id>` first: some are unavailable."
    )
    capabilities = Capabilities(resume=True, trace_export=True, session_id_capture=True)
    busy_markers = ("esc to cancel",)
    controller_guidance = (
        "Antigravity CLI: the composer is the `>` line between two horizontal rules; the footer reads `? for shortcuts` "
        "when idle and `esc to cancel` while working (spinner lines such as `Generating...` or `Running command...`) — "
        "wait. Shell commands ask `Requesting permission for:` then `Run this command?` with `> 1. Yes, run command`, "
        "two 'always allow' options and `4. No, cancel`. press_enter approves the highlighted option once; send_escape "
        "rejects. Never choose an 'always allow' option."
    )

    def mode(self) -> str:
        return os.environ.get(f"{self.env_prefix}_MODE", "accept-edits")

    def build_argv(self, ctx: LaunchContext) -> list[str]:
        argv = shlex.split(self.command())
        if ctx.resume_session_id:
            argv += ["--conversation", ctx.resume_session_id]
        if model := ctx.model or self.default_model():
            argv += ["--model", model]
        mode = self.mode()
        argv += ["--mode", mode if mode in {"accept-edits", "plan"} else "accept-edits"]
        argv += [arg for arg in self.extra_args() if arg not in _FORBIDDEN_ARGS]
        return argv + ["--prompt-interactive", ctx.prompt]

    def startup_action(self, screen: str, trusted_workspace: bool) -> Optional[StartupAction]:
        if _TRUST_QUESTION not in screen or not trusted_workspace:
            return None
        # The dialog is not cleared when answered; only the one with no banner below it is open.
        if _BANNER.search(screen.rsplit(_TRUST_QUESTION, 1)[1]):
            return None
        if _TRUST_YES_SELECTED.search(screen):
            return StartupAction("accept folder trust for the orchestrator workspace", ("\r",))
        return StartupAction("select 'Yes, I trust this folder'", ("\x1b[A",))

    def menu_state(self, screen: str) -> MenuState:
        # Only the lowest request counts: earlier ones stay in the scrollback.
        if not (_MENU_QUESTION.search(screen) and _MENU_OPTION_YES.search(screen)):
            return MenuState()
        start = list(_MENU_QUESTION.finditer(screen))[-1].start()
        box = screen[start:]
        if "Run this command?" not in box and not _MENU_OPTION_YES.search(box):
            return MenuState()
        request = "\n".join(line.strip() for line in box.splitlines()[1:] if line.strip()).split("Run this command?")[0].strip()
        return MenuState(
            active=True,
            approve_selected=_MENU_YES_SELECTED.search(box) is not None,
            excerpt=tail_excerpt(screen),
            request=request or None,
        )

    def error_state(self, screen: str) -> Optional[str]:
        tail = screen_lines(screen)[-8:]
        found = _ERROR_LINE.search("\n".join(tail))
        if not found:
            return None
        # "Sign-in update needed" is a warning the CLI shows above work that still succeeds, so it is
        # not an error on its own; a stalled model is, and the warning is the likely reason.
        return found.group(1).strip()[:300]

    # ------------------------------------------------------------------ sessions

    @staticmethod
    def _conversations() -> Path:
        return Path(os.environ.get("ANTIGRAVITY_HOME", Path.home() / ".gemini" / "antigravity-cli")) / "conversations"

    def discover_session_id(self, cwd: Optional[str], started_at: Optional[float]) -> Optional[str]:
        root = self._conversations()
        if started_at is None or not root.is_dir():
            return None
        found = []
        for path in root.glob("*.db"):
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            if mtime >= started_at - 2:
                found.append((mtime, path.stem))
        return min(found)[1] if found else None

    def last_activity(self, session_id: str) -> Optional[float]:
        try:
            return (self._conversations() / f"{session_id}.db").stat().st_mtime
        except OSError:
            return None

    def export_trace(self, session_id: str, cwd: Optional[str], dest: Path) -> Optional[Path]:
        source = self._conversations() / f"{session_id}.db"
        if not source.is_file():
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        return dest
