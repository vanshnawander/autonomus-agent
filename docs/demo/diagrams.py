"""Draw the diagrams in docs/assets as plain SVG (no fonts or scripts from other sites).

    python docs/demo/diagrams.py
"""
from __future__ import annotations

from html import escape
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
COLORS = {  # fill, stroke
    "work": ("#e8edff", "#3553c9"), "gate": ("#fff3dc", "#c27c0e"), "person": ("#e3f6ea", "#2a8a4e"),
    "tool": ("#f1f1f4", "#6b6b78"), "bad": ("#fde8e8", "#c0392b"),
}


class Svg:
    def __init__(self, width: int, height: int, title: str) -> None:
        self.width, self.height, self.title, self.parts = width, height, title, []

    def box(self, x, y, w, h, lines, kind="tool", bold_first=True, size=14) -> None:
        fill, stroke = COLORS[kind]
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        lines = [lines] if isinstance(lines, str) else lines
        top = y + h / 2 - (len(lines) - 1) * (size + 2) / 2 + size * 0.35
        for i, line in enumerate(lines):
            weight = "600" if i == 0 and bold_first else "400"
            fs = size if i == 0 else size - 2
            self.parts.append(f'<text x="{x + w / 2}" y="{top + i * (size + 2)}" text-anchor="middle" font-size="{fs}" font-weight="{weight}" fill="#1d1d24">{escape(line)}</text>')

    def text(self, x, y, text, size=13, anchor="middle", color="#444", weight="400") -> None:
        self.parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(text)}</text>')

    def arrow(self, x1, y1, x2, y2, label="", dashed=False, color="#555", dy=-6) -> None:
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.8"{dash} marker-end="url(#a)"/>')
        if label:
            self.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, 12, color="#555")

    def path(self, d, label="", lx=0, ly=0, dashed=True, color="#c0392b") -> None:
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"{dash} marker-end="url(#a{"r" if color == "#c0392b" else ""})"/>')
        if label:
            self.text(lx, ly, label, 12, color=color)

    def save(self, name: str) -> None:
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" width="{self.width}" role="img" '
                f'aria-label="{escape(self.title)}" font-family="{FONT}"><title>{escape(self.title)}</title>'
                '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#555"/></marker>'
                '<marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#c0392b"/></marker></defs>'
                f'<rect width="{self.width}" height="{self.height}" rx="12" fill="#ffffff"/>')
        (ASSETS / name).write_text(head + "".join(self.parts) + "</svg>\n", encoding="utf-8")


def pipeline() -> None:
    s = Svg(1080, 270, "Four stages, each followed by a critic and a reviewer, with a person approving risky steps")
    names = [("Literature", "survey"), ("Method-", "ology"), ("Experi-", "ments"), ("Paper", "writing")]
    names = [("Literature survey", "papers, ideas"), ("Methodology", "plan, baselines"), ("Experiments", "code, results"), ("Paper", "LaTeX, PDF")]
    x = 20
    for i, (name, sub) in enumerate(names):
        s.box(x, 70, 116, 62, [name, sub], "work", size=13)
        s.box(x + 124, 70, 50, 62, ["Critic"], "gate", size=12)
        s.box(x + 182, 70, 62, 62, ["Reviewer"], "gate", size=12)
        s.arrow(x + 116, 101, x + 124, 101)
        s.arrow(x + 174, 101, x + 182, 101)
        if i < 3:
            s.arrow(x + 244, 101, x + 262, 101)
        s.path(f"M{x + 213} 70 C{x + 213} 22 {x + 58} 22 {x + 58} 70", "sent back with reasons" if i == 0 else "", x + 135, 22)
        x += 262
    s.box(20, 160, 1040, 44, ["You approve risky commands, answer questions and can step in at any point"], "person", bold_first=False)
    s.text(540, 232, "A stage moves on only when its agent prints the exact marker (AGENT_DONE, APPROVE) and its LaTeX report builds. Every attempt is kept.", 13)
    s.save("pipeline.svg")


def architecture() -> None:
    s = Svg(1060, 470, "How the dashboard, orchestrator, controller, safety gate and agent CLIs fit together")
    s.box(20, 20, 220, 70, ["Dashboard", "projects, library, approvals"], "person")
    s.box(20, 140, 220, 70, ["FastAPI + SessionStore", "REST, events, saved state"], "work")
    s.arrow(130, 90, 130, 140, "HTTP / SSE", dy=-4)
    s.box(330, 140, 240, 70, ["Control loop", "one per agent: watch, decide, act"], "work")
    s.arrow(240, 175, 330, 175)
    s.box(330, 20, 240, 70, ["Controller (LLM)", "reads the screen, picks one action"], "tool")
    s.arrow(450, 140, 450, 90, "screen / action", dy=-4)
    s.box(660, 140, 190, 70, ["Safety gate", "risk rules on every key"], "gate")
    s.arrow(570, 175, 660, 175, "action")
    s.box(20, 300, 1020, 62, [""], "tool", bold_first=False)
    s.text(530, 322, "Agent CLIs, each in its own pseudo-terminal and adapter", 14, color="#1d1d24", weight="600")
    for i, name in enumerate(["Claude Code", "Codex", "OpenCode", "Antigravity", "Devin", "your plugin"]):
        s.box(40 + i * 168, 332, 150, 22, [name], "work", bold_first=False, size=13)
    s.arrow(755, 210, 755, 300, "approved keystrokes", dy=-2)
    s.arrow(450, 210, 450, 300, "screen text", dy=-4)
    s.box(20, 410, 1020, 42, ["Workspace and recorder: the brief, reports, papers and code, plus every screen, decision and keystroke"], "tool", bold_first=False)
    s.arrow(530, 362, 530, 410)
    s.box(900, 140, 140, 70, ["You", "if risk is high"], "person")
    s.arrow(850, 175, 900, 175, dashed=True)
    s.save("architecture.svg")


def approval() -> None:
    s = Svg(1060, 250, "What happens when an agent shows a permission menu")
    s.box(20, 100, 170, 70, ["Agent asks", "“Run this command?”"], "tool")
    s.box(230, 100, 170, 70, ["Adapter", "finds the menu, reads", "the request"], "work")
    s.box(440, 100, 170, 70, ["Safety gate", "scores the command"], "gate")
    s.box(650, 100, 170, 70, ["Controller", "approves or asks"], "tool")
    s.box(860, 40, 180, 60, ["Enter: approve once"], "person", bold_first=False)
    s.box(860, 170, 180, 60, ["Waits for you"], "bad", bold_first=False)
    for a, b in ((190, 230), (400, 440), (610, 650)):
        s.arrow(a, 135, b, 135)
    s.arrow(820, 120, 860, 75)
    s.arrow(820, 150, 860, 200)
    s.text(842, 62, "routine", 12, "end", "#2a8a4e")
    s.text(842, 222, "risky", 12, "end", "#c0392b")
    s.text(530, 245, "“Always allow” options are never chosen. If the screen changes while the controller thinks, its keystroke is discarded.", 13)
    s.save("approval-flow.svg")


if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    pipeline(), architecture(), approval()
