"""Stage markers agents print to signal the orchestrator."""
from __future__ import annotations

import re

# Markers agents print to signal the orchestrator. TUIs decorate transcript
# lines (Claude Code `●`/`⏺`, Codex `•`, OpenCode `┃` borders), so a marker may
# follow such a prefix. Prompt-echo prefixes (`>`, `❯`, `›`) are deliberately
# not accepted so a quoted instruction can never advance the pipeline.
_DECOR = r"^[ \t●⏺•·┃│▌▎]*"
_TRAIL = r"[ \t┃│]*$"
_DONE_RE = re.compile(_DECOR + r"AGENT_DONE\s+([A-Za-z0-9_-]+)" + _TRAIL, re.IGNORECASE | re.MULTILINE)
_QUESTION_RE = re.compile(_DECOR + r"AGENT_QUESTION:\s*(.+?)" + _TRAIL, re.IGNORECASE | re.MULTILINE)
_APPROVE_RE = re.compile(_DECOR + r"APPROVE\s+([A-Za-z0-9_-]+)" + _TRAIL, re.IGNORECASE | re.MULTILINE)
_REJECT_RE = re.compile(_DECOR + r"REJECT\s+([A-Za-z0-9_-]+):\s*(.+?)" + _TRAIL, re.IGNORECASE | re.MULTILINE)
