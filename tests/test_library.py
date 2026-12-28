"""The reading library: joining agent-written files and ordering the papers."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orchestrator.app import build_app
from orchestrator.config import settings
from orchestrator.library.ideas import split_ideas
from orchestrator.library.papers import note_summary

IDEAS = """# Portfolio

Scope text.

## 1. Bits for facts
- Prior art: TaCQ 2504.07389 p.9 (one direction only); 2311.09755, 2405.20835 (calibration choice).

### Cost
Cheap.

## Idea 2 (Rank 2): Merging forecasts
- Prior art: arxiv-2603.09463.

## Parked: something else
Not now.
"""


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(settings, "workspace_root", tmp_path / "runs")
    monkeypatch.setattr(settings, "config_dir", tmp_path / "config")
    root = tmp_path / "runs" / "demo"
    literature = root / "outputs" / "literature"
    (literature / "papers").mkdir(parents=True)
    (root / "papers_pdf").mkdir()
    ids = ["2504.07389", "2311.09755", "2405.20835", "2603.09463", "2001.00001", "2002.00002"]
    rows = [{"source_id": i, "key": "a" + i.replace(".", ""), "title": f"Paper {i}", "authors": ["Last, First"],
             "first_submitted": "2025/04/01", "url": "javascript:alert(1)" if i == "2001.00001" else f"https://arxiv.org/abs/{i}"} for i in ids]
    (literature / "sources.jsonl").write_text("not json\n" + "\n".join(map(json.dumps, rows)) + '\n{"source_id": "../../etc/passwd"}\n')
    (literature / "ideas.md").write_text(IDEAS)
    (literature / "papers" / "2504.07389.md").write_text("# T\n\n## Problem\nWhich bits matter? More.\n\n## Method\n$x$\n")
    (literature / "papers" / "2002.00002.md").write_text("# T\n\n## Problem\nMerging forecasts for models.\n")
    (literature / "claims.csv").write_text('claim,source_id,page,quote\n"C1",2504.07389,9,"q"\n')
    (literature / "report.tex").write_text(r"\section{Ideas}\subsection{Rank 1: bits}\citep[p.~2]{a200100001,a250407389}\subsection{Rank 2: x} none")
    (root / "papers_pdf" / "2504.07389.pdf").write_bytes(b"%PDF-1.4 demo")
    return root


@pytest.fixture
def client() -> TestClient:
    return TestClient(build_app())


def test_reading_order_is_named_then_cited_then_background(run: Path, client: TestClient) -> None:
    library = client.get("/library/demo").json()
    assert [i["title"] for i in library["ideas"]] == ["Bits for facts", "Merging forecasts"]
    first, second = library["ideas"]
    assert "### Cost" in first["body"] and "Parked" in library["ideas_notes"] and "Parked" not in second["body"]
    reading = [(r["paper"], r["tier"], r["page"], r["why"]) for r in first["reading"][:4]]
    assert reading == [
        ("2504.07389", "core", 9, "one direction only"), ("2311.09755", "core", None, "calibration choice"),
        ("2405.20835", "core", None, "calibration choice"), ("2001.00001", "cited", None, None),
    ]
    assert [r["paper"] for r in second["reading"]][:2] == ["2603.09463", "2002.00002"]
    paper = next(p for p in library["papers"] if p["id"] == "2504.07389")
    assert paper["authors"] == ["First Last"] and paper["year"] == 2025 and paper["claims"] == 1 and paper["has_pdf"]
    assert paper["summary"] == "Which bits matter? More."


def test_agent_chosen_order_wins(run: Path, client: TestClient) -> None:
    lists = {"1": [{"paper": "2002.00002", "why": "Start here.", "page": 3}, {"paper": "unknown"}, "2504.07389"], "x": 3}
    (run / "outputs/literature/reading_lists.json").write_text(json.dumps(lists))
    idea = client.get("/library/demo").json()["ideas"][0]
    assert idea["curated"] and [(r["paper"], r["why"], r["page"]) for r in idea["reading"][:2]] == [
        ("2002.00002", "Start here.", 3), ("2504.07389", None, None)]


def test_paper_detail_pdf_and_progress(run: Path, client: TestClient) -> None:
    detail = client.get("/library/demo/paper", params={"id": "2504.07389"}).json()
    assert detail["claims"][0]["page"] == 9 and "## Method" in detail["note"]
    pdf = client.get("/library/demo/pdf", params={"id": "2504.07389"})
    assert pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"
    assert client.get("/library/demo/pdf", params={"id": "2311.09755"}).status_code == 404
    assert "2504.07389" in client.put("/library/demo/read", json={"paper": "2504.07389", "read": True}).json()
    assert client.get("/library").json()[0]["read"] == 1
    assert client.put("/library/demo/read", json={"paper": "2504.07389", "read": False}).json() == {}
    assert client.put("/library/demo/read", json={"paper": "nope", "read": True}).status_code == 404


def test_untrusted_records_cannot_reach_other_files_or_scripts(run: Path, client: TestClient, tmp_path: Path) -> None:
    secret = tmp_path / "secret.pdf"
    secret.write_bytes(b"%PDF secret")
    (run / "papers_pdf" / "2311.09755.pdf").symlink_to(secret)
    library = client.get("/library/demo").json()
    papers = {p["id"]: p for p in library["papers"]}
    assert "../../etc/passwd" not in papers and papers["2001.00001"]["url"] is None
    assert not papers["2311.09755"]["has_pdf"]
    assert client.get("/library/demo/pdf", params={"id": "2311.09755"}).status_code == 404
    assert client.get("/library/%2E%2E").status_code == 404


@pytest.mark.parametrize("heading, title", [
    ("## 1. A title", "A title"), ("## Idea 1 (Primary): A title", "A title"), ("## I1. A title", "A title"), ("## Idea 1 (Rank 1): A title", "A title"),
])
def test_known_heading_styles(heading: str, title: str) -> None:
    ideas, _ = split_ideas(f"# P\n\n{heading}\nBody\n")
    assert [(i.rank, i.title, i.body) for i in ideas] == [(1, title, "Body")]


def test_summary_falls_back_to_the_abstract() -> None:
    assert note_summary("# T\n\n## Abstract (extracted)\n\nWe study x.\n") == "We study x."
    assert note_summary("# T\n\nNothing here") is None


def test_pdfs_in_one_folder_per_paper_are_found(tmp_path: Path) -> None:
    from orchestrator.library.papers import find_pdfs

    folder = tmp_path / "outputs" / "literature" / "pdf"
    (folder / "2510.25741").mkdir(parents=True)
    (folder / "2510.25741" / "paper.pdf").write_bytes(b"%PDF-1.4")
    (folder / "empty").mkdir()
    (folder / "1406.6247v1.pdf").write_bytes(b"%PDF-1.4")
    found = find_pdfs(tmp_path)
    assert found["2510.25741"].name == "paper.pdf"
    assert found["1406.6247"].name == "1406.6247v1.pdf"
    assert "empty" not in found


def test_pdfs_named_by_record_or_kept_in_nested_folders_count_as_downloaded(run: Path, client: TestClient, tmp_path: Path) -> None:
    literature = run / "outputs" / "literature"
    (literature / "sources.jsonl").write_text("\n".join(map(json.dumps, [
        {"source_id": "a", "title": "A", "local_pdf": "outputs/literature/odd/name.pdf"},
        {"source_id": "b", "title": "B", "arxiv_id": "2001.00009"},
        {"source_id": "c", "title": "C", "pdf_path": "../outside.pdf"},
        {"source_id": "d", "title": "D", "pdf_path": "https://example.com/d.pdf"},
    ])))
    (literature / "odd").mkdir()
    (literature / "odd" / "name.pdf").write_bytes(b"%PDF a")
    (literature / "ext" / "papers" / "raw").mkdir(parents=True)
    (literature / "ext" / "papers" / "raw" / "2001.00009_Name.pdf").write_bytes(b"%PDF b")
    (run.parent / "outside.pdf").write_bytes(b"%PDF outside")
    papers = {p["id"]: p for p in client.get("/library/demo").json()["papers"]}
    assert [papers[i]["has_pdf"] for i in "abcd"] == [True, True, False, False]
    assert client.get("/library/demo/pdf", params={"id": "a"}).content == b"%PDF a"


def test_overview_figure_page_is_the_first_overview_caption() -> None:
    from orchestrator.library.figures import pick_page
    assert pick_page(["intro", "Figure 3: Loss curves", "Figure 1: Overview of our architecture"]) == 3
    assert pick_page(["Figure 5: table of results", "text"]) is None
    assert pick_page(["no figures here"]) is None


def test_figure_is_404_without_a_pdf(run: Path, client: TestClient) -> None:
    assert client.get("/library/demo/figure", params={"id": "2311.09755"}).status_code == 404


def test_figure_box_crops_to_the_figure_and_its_caption(tmp_path: Path) -> None:
    import shutil, subprocess
    from orchestrator.library.figures import figure_box, render_page
    if not (shutil.which("pdftotext") and shutil.which("pdftoppm") and shutil.which("pdflatex")):
        pytest.skip("poppler and LaTeX are needed")
    (tmp_path / "p.tex").write_text(r"\documentclass{article}\usepackage{tikz}\begin{document}"
        + "Words in a paragraph. " * 60 + r"\begin{figure}[h]\centering\begin{tikzpicture}\draw (0,0) rectangle (4,3);\end{tikzpicture}"
        r"\caption{Overview of our architecture.}\end{figure}" + "More words. " * 60 + r"\end{document}")
    subprocess.run(["pdflatex", "-interaction=batchmode", "p.tex"], cwd=tmp_path, check=True, capture_output=True)
    box = figure_box(tmp_path / "p.pdf", 1)
    assert box is not None and 100 < box.height < 400 and box.y > 50
    assert render_page(tmp_path / "p.pdf", 1, crop=box).startswith(b"\x89PNG")
