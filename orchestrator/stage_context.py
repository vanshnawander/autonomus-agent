"""Runtime context appended to a role's prompt when its agent starts."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .config import settings
from .reports import HYPOTHESIS_DIR, report_path
from .reports.hypotheses import TEMPLATE as HYPOTHESIS_TEMPLATE
from .roles import Role
from .session_store import AgentMemory, Session

_REPO = Path(__file__).resolve().parent.parent
_SEARCH_ROLES = {"literature-survey", "methodology", "critic", "reviewer"}
_HYPOTHESIS_READERS = {
    "literature-survey", "methodology", "experiment-executor", "paper-writer", "critic", "reviewer",
}


def search_command() -> str:
    return f"{settings.python_executable} {_REPO / 'orchestrator' / 'searxng.py'}"


def build_command() -> str:
    return f"{settings.python_executable} {_REPO / 'orchestrator' / 'build_report.py'}"


def _server_broker() -> str:
    helper = _REPO / "orchestrator" / "server_inventory.py"
    call = f"{settings.python_executable} {helper} --file {settings.server_inventory_file}"
    return (
        f"Private server inventory is configured at {settings.server_inventory_file}. "
        f"Inspect its redacted capabilities with `{call} inspect`. Execute remote work only through "
        f"`{call} run <server> -- <command>`. Never read or print the inventory directly, and never invoke "
        "ssh, scp, sftp, rsync, or sshpass yourself. Treat its workdir, command allowlist, and "
        "runtime limit as hard boundaries."
    )


def build_stage_context(
    session: Session,
    mem: AgentMemory,
    role: Role,
    reviewed_stage: Optional[str] = None,
    audit_dir: Optional[Path] = None,
    extra_prompt: Optional[str] = None,
) -> str:
    parts = [
        f"Project goal:\n{session.goal}",
        "Project constraints:\n" + ("\n".join(f"- {item}" for item in session.constraints) or "- None declared"),
    ]
    if session.workspace:
        parts.append(f"Project workspace: {session.workspace}")
    if session.project_brief_path:
        parts.append(f"Read {session.project_brief_path} in full before acting; it is the immutable project brief.")
    if mem.extra_prompt:
        parts.append(f"Persistent instruction for this role:\n{mem.extra_prompt}")
    if extra_prompt:
        parts.append(f"Current-stage instruction:\n{extra_prompt}")
    parts.append(
        "Write notes, instructions for subagents and other prose with your file-writing tool, not inside a shell "
        "command. The safety gate reads whole commands, so prose that merely mentions a dangerous command stops "
        "the run until the owner answers. This is no way around the gate: commands you do run stay subject to it."
    )
    if role.key in _SEARCH_ROLES:
        parts.append(
            f"Mandatory search command: {search_command()} "
            f"'<query>' --url {settings.searxng_url} --output outputs/literature/search_log.jsonl. "
            "Use it for discovery; primary-source retrieval remains a separate verified step."
        )
    report = report_path(role.key, reviewed_stage)
    if report and mem.kind == "pipeline":
        skeleton = "" if role.key == "paper-writer" else (
            f" Copy the skeleton {_REPO / 'report_template' / 'report.tex'} to start.")
        parts.append(
            f"LaTeX report for this stage: `{report}`.{skeleton} "
            f"Build command: {build_command()} {report}"
        )
    if mem.kind == "pipeline" and role.key in _HYPOTHESIS_READERS:
        parts.append(f"Hypothesis pages: `{HYPOTHESIS_DIR}/<experiment-id>.md`. Template: {HYPOTHESIS_TEMPLATE}")
    if role.key == "critic" and audit_dir is not None:
        parts.append(
            f"Read-only process-audit exception: inspect {audit_dir} to evaluate the prior stage's "
            "terminal actions and controller decisions. Do not modify anything there. To see which risky commands "
            f"ran, use `{settings.python_executable} {_REPO / 'orchestrator' / 'audit_commands.py'} {audit_dir} [agent]`; "
            "it is short and counts uploads, deletions and remote commands itself, so run it alone, without a pipe or filter. "
            "Do not write such words in a shell command of your own, the safety gate would stop it."
        )
    if role.key == "experiment-executor" and settings.server_inventory_file.is_file():
        parts.append(_server_broker())
    return "\n\n".join(parts)
