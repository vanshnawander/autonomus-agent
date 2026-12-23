"""Start a throwaway server with sample projects, for screenshots and for trying the UI.

    python docs/demo/serve.py            # then open http://127.0.0.1:8790

Agents are small scripts and the controller follows fixed rules, so nothing is
sent to a model except questions typed into the reading assistant. All data
goes to a new temporary folder; real projects and settings are not touched.
Three public papers are downloaded from arXiv on the first start.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

HOME = Path(tempfile.mkdtemp(prefix="research-demo-"))
os.environ.update({
    "DEVIN_ORCH_CONFIG_DIR": str(HOME / "config"), "DEVIN_ORCH_LOG_DIR": str(HOME / "logs"),
    "DEVIN_ORCH_WORKSPACE_ROOT": str(HOME / "runs"),
})
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import uvicorn  # noqa: E402

from orchestrator.app import build_app  # noqa: E402
from orchestrator.reports import build_report  # noqa: E402
from orchestrator.schemas import ActionType, AgentState, ControllerDecision, Risk  # noqa: E402

PORT = 8790
RUN = "long-document-attention"
PDFS = Path(tempfile.gettempdir()) / "research-demo-papers"

PAPERS = [
    ("1706.03762", "Attention Is All You Need", ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar", "Jakob Uszkoreit"], 2017, "NeurIPS 2017", "foundations"),
    ("2004.05150", "Longformer: The Long-Document Transformer", ["Iz Beltagy", "Matthew E. Peters", "Arman Cohan"], 2020, "arXiv", "sparse attention"),
    ("2205.14135", "FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness", ["Tri Dao", "Daniel Y. Fu", "Stefano Ermon", "Atri Rudra", "Christopher Ré"], 2022, "NeurIPS 2022", "exact attention"),
]

NOTES = {
    "1706.03762": r"""# Attention Is All You Need

## Problem
Recurrent models read a sequence one step at a time, which limits parallel training. Can a translation model use attention alone?

## Method
Every token compares its query with all keys and averages the values (p. 4):

$$\mathrm{Attention}(Q,K,V)=\mathrm{softmax}\!\left(\frac{QK^\top}{\sqrt{d_k}}\right)V$$

Dividing by $\sqrt{d_k}$ keeps large dot products from pushing the softmax into regions with tiny gradients (p. 4). A layer costs $O(n^2 \cdot d)$ for $n$ tokens of width $d$ (p. 6), which is what later long-document work tries to reduce.

## Main findings
- 28.4 BLEU on WMT 2014 English-to-German (p. 1).
- The big models trained for 3.5 days on 8 P100 GPUs (p. 8).

## Limitations
Tested mainly on translation of sentences. Long documents are not studied.

## Relation to other papers
2004.05150 removes most of the $n^2$ comparisons. 2205.14135 keeps all of them and changes how memory is used.
""",
    "2004.05150": r"""# Longformer: The Long-Document Transformer

## Problem
Full self-attention grows with the square of the length, so documents of thousands of tokens do not fit. Can attention scale linearly and stay accurate?

## Method
Each token attends to a window of $w$ neighbours, plus a few task-chosen tokens with global attention. The cost is $O(n \cdot w)$ instead of $O(n^2)$ (p. 3). The document models use a window of 512 tokens (p. 6).

## Main findings
- Attention scales linearly with sequence length (p. 1).
- Consistently better than RoBERTa on long-document tasks (p. 1).

## Limitations
The window and the global tokens are chosen by hand for each task.

## Relation to other papers
Changes the attention pattern of 1706.03762. Compare with 2205.14135, which is exact.
""",
    "2205.14135": r"""# FlashAttention

## Problem
Approximate attention often fails to run faster in practice. Is memory traffic, not arithmetic, the real limit?

## Method
Computes exact attention block by block in fast on-chip memory, so the $n \times n$ matrix is never written to the slower GPU memory (p. 4).

## Main findings
- BERT-large trains 15% faster than the MLPerf 1.1 record (p. 3).
- GPT-2 trains up to 3 times faster than the baseline (p. 3).

## Limitations
Needs a GPU kernel written for each attention variant.

## Baselines
Standard attention in PyTorch and Megatron-LM; several approximate attention methods.

## Metrics
Training time, forward and backward run time, memory traffic.

## Code
https://github.com/HazyResearch/flash-attention

## Relation to other papers
Same output as 1706.03762. Shows that cheaper arithmetic, as in 2004.05150, does not guarantee a shorter run time.

## Teaching note
A graphics card can calculate faster than it can fetch numbers from its main memory. This method works through attention in small blocks that fit in the fast memory on the chip, and never writes the huge table of scores out. The answer is exactly the same; only the waiting is shorter.
""",
}

CLAIMS = [
    ("2205.14135", 3, "FlashAttention trains BERT-large 15% faster than the MLPerf 1.1 speed record.", "We train BERT-large (seq. length 512) 15% faster than the training speed record in MLPerf 1.1", "high"),
    ("2205.14135", 6, "Memory access is the main factor in attention run time.", "HBM access is the primary factor affecting runtime.", "high"),
    ("2004.05150", 1, "Longformer's attention cost grows linearly with length.", "an attention mechanism that scales linearly with sequence length", "high"),
    ("1706.03762", 4, "Unscaled dot products can make gradients very small.", "the dot products grow large in magnitude, pushing the softmax function into regions where it has extremely small gradients", "medium"),
]

IDEAS = """# Ranked ideas

Sample content for a demonstration, not research advice.

## 1. Does memory traffic or arithmetic limit long documents?
- **Idea.** Measure run time of full, windowed and exact blocked attention at equal length, and split it into arithmetic and memory access.
- **Closest prior art.** 2205.14135 p. 6 (measures memory access as the main factor, up to 1K tokens); 2004.05150 p. 3 (cuts the number of comparisons).
- **Falsifiable hypothesis.** Above 4,000 tokens, memory access explains more than half of the difference between methods.
- **Smallest decisive experiment.** Three attention kernels, four lengths, one GPU, five repeats.
- **Kill.** The share stays under one third at every length.

## 2. How wide must an attention window be?
- **Idea.** Find the smallest window that keeps full-attention accuracy for each document length.
- **Closest prior art.** 2004.05150 p. 6 (fixed window of 512).
- **Falsifiable hypothesis.** The needed window grows more slowly than the square root of the length.
"""

SURVEY = r"""\documentclass[11pt]{article}
\usepackage{researchreport}
\begin{document}
\reporttitle{Long documents are limited by memory traffic as much as by arithmetic}{Literature survey}{long-document-attention}{Sample report}
\begin{summarybox}
\textbf{Question.} What stops attention from handling long documents quickly?

\textbf{Answer.} The cost of comparing every pair of tokens grows with the square of the length. Two routes exist: compare fewer pairs, or keep all pairs and move less data. The second is exact and was faster at the lengths its authors tested.

\textbf{Confidence.} Medium. The papers use different hardware and lengths.

\textbf{Next.} Measure both routes on one machine at equal length.
\end{summarybox}
\section{Background a reader needs}
For $n$ tokens of width $d$, attention compares every query with every key:
\[ \mathrm{Attention}(Q,K,V)=\mathrm{softmax}\left(\frac{QK^\top}{\sqrt{d_k}}\right)V . \]
The matrix $QK^\top$ has $n^2$ entries, so doubling the length makes four times as many comparisons.
\section{Findings}
\begin{finding}{Fewer comparisons do not guarantee a shorter run time}{medium}
A windowed layer needs $n\cdot w$ comparisons instead of $n^2$. Reading and writing the attention matrix can still take longer than the arithmetic itself.
\end{finding}
\section{Comparison}
\begin{table}[h]\centering\caption{Two routes to longer documents.}
\begin{tabular}{@{}llll@{}}\toprule Paper & Comparisons & Exact & Main lever \\ \midrule
Transformer (2017) & $n^2$ & yes & none \\ Longformer (2020) & $n\cdot w$ & no & fewer pairs \\ FlashAttention (2022) & $n^2$ & yes & less data movement \\ \bottomrule\end{tabular}\end{table}
\end{document}
"""

CRITIQUE = SURVEY[:SURVEY.index(r"\reporttitle")] + r"""\reporttitle{The survey is sound; its first experiment needs one more control}{Critique}{long-document-attention}{Sample report}
\begin{summarybox}
\textbf{Question.} Is the survey good enough to design experiments on?

\textbf{Answer.} Yes. All twelve checked claims match their sources. The first idea should also hold the number of attention heads fixed.
\end{summarybox}
\section{Repairable flaws}
\begin{caveat}
The comparison table mixes results from different GPUs. Say so in the caption.
\end{caveat}
\end{document}
"""

AGENT = '''import sys, time
role, work = sys.argv[1], sys.argv[2]
say = lambda *lines: [(print(line, flush=True), time.sleep(0.15)) for line in lines]
say("Demo agent: " + role, "")
if role == "methodology":
    say("● Read outputs/literature/report.tex", "● Read outputs/literature/ideas.md", "",
        "  The plan compares three attention kernels at four lengths.", "  I need a benchmark package before I can write the timing script.", "",
        " Bash command", "", "   python -m pip install pytest-benchmark", "   Install the timing helper into the project environment", "",
        " Do you want to proceed?", " ❯ 1. Yes", "   2. No", "")
    input()
    print("\\033[2J\\033[H", end="")
    say("● Installed pytest-benchmark", "● Writing the timing script…")
elif role in ("critic", "reviewer"):
    say("● Checked 12 claims against their papers", "● Rebuilt the report", "", "APPROVE " + work)
else:
    say("● Read 3 papers", "● Wrote outputs/literature/report.tex", "", "AGENT_DONE " + work)
while True:
    time.sleep(1)
'''


class DemoController:
    """Asks for the person's approval at a permission menu and otherwise waits."""

    last_error = None

    def decide(self, snapshot: dict, visible_terminal: str, recent_output: str) -> ControllerDecision:
        menu = "Do you want to proceed?" in visible_terminal
        return ControllerDecision(
            state=AgentState.waiting_for_input if menu else AgentState.thinking,
            action=ActionType.press_enter if menu else ActionType.wait, duration_ms=1500, confidence=0.9,
            risk=Risk.medium if menu else Risk.low,
            reason="The agent wants to install a package into the project environment." if menu else "The agent is working.",
        )

    def ping(self) -> tuple[bool, str]:
        return True, "Demo controller"


def write_material() -> None:
    PDFS.mkdir(exist_ok=True)
    root = HOME / "runs" / RUN
    literature = root / "outputs" / "literature"
    (literature / "papers").mkdir(parents=True)
    (root / "papers_pdf").mkdir()
    rows = []
    for paper_id, title, authors, year, venue, topic in PAPERS:
        saved = PDFS / f"{paper_id}.pdf"
        if not saved.is_file():
            urllib.request.urlretrieve(f"https://arxiv.org/pdf/{paper_id}", saved)
        (root / "papers_pdf" / saved.name).write_bytes(saved.read_bytes())
        (literature / "papers" / f"{paper_id}.md").write_text(NOTES[paper_id], encoding="utf-8")
        rows.append({"source_id": paper_id, "title": title, "authors": authors, "year": year, "venue": venue, "group": topic,
                     "url": f"https://arxiv.org/abs/{paper_id}"})
    (literature / "sources.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (literature / "claims.csv").write_text("source_id,page,claim,quote,confidence\n" + "".join(
        ",".join(json.dumps(v, ensure_ascii=False) if isinstance(v, str) else str(v) for v in row) + "\n" for row in CLAIMS), encoding="utf-8")
    (literature / "ideas.md").write_text(IDEAS, encoding="utf-8")
    (literature / "reading_lists.json").write_text(json.dumps({
        "1": [{"paper": "2205.14135", "page": 4, "why": "Explains why memory access, not arithmetic, sets the run time."},
              {"paper": "2004.05150", "page": 3, "why": "The main alternative: compare fewer pairs of tokens."},
              {"paper": "1706.03762", "page": 4, "why": "Defines the attention both papers start from."}],
        "2": [{"paper": "2004.05150", "page": 6, "why": "Uses one fixed window size, which this idea questions."}],
    }), encoding="utf-8")
    critique = root / "outputs" / "critiques" / "literature-survey"
    critique.mkdir(parents=True)
    for path, text in ((literature / "report.tex", SURVEY), (critique / "report.tex", CRITIQUE)):
        path.write_text(text, encoding="utf-8")
        build_report(path)


def start_projects() -> None:
    """Create the sample projects through the public API once the server is up."""
    script = HOME / "agent.py"
    script.write_text(AGENT, encoding="utf-8")

    def create(run: str, goal: str, roles: list[tuple[str, str, str]]) -> None:
        agents = [{"agent_id": name, "role": role, "command": f"{sys.executable} {script} {role} {stage}"} for name, role, stage in roles]
        body = json.dumps({"session_id": run, "workspace": run, "goal": goal, "approval_mode": "manual", "agents": agents}).encode()
        request = urllib.request.Request(f"http://127.0.0.1:{PORT}/sessions", body, {"Content-Type": "application/json"})
        urllib.request.urlopen(request).read()

    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health").read()
            break
        except OSError:
            time.sleep(0.1)
    survey = [("survey", "literature-survey", "literature-survey"), ("critic", "critic", "literature-survey"), ("reviewer", "reviewer", "literature-survey")]
    create("tokenizer-robustness", "How do spelling mistakes change the way text is split into tokens?", survey)
    create(RUN, "Find what limits attention on long documents, and test the most promising fix on one GPU.",
           [*survey, ("methodology", "methodology", "methodology")])
    print(f"Demo ready: http://127.0.0.1:{PORT}  (data in {HOME})", flush=True)


if __name__ == "__main__":
    write_material()
    app = build_app()
    app.state.orch.controller = DemoController()
    threading.Thread(target=start_projects, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
