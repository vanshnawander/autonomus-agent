"""The reading library: a run's papers, ideas and what to read for each idea.

papers    joins bibliographic records, summary notes, PDFs, claims and code
ideas     splits the idea portfolio and orders the papers for each idea
progress  remembers which papers the person has read
"""
from .catalog import Library, PaperDetail, load_library, paper_detail, paper_pdf
from .figures import figure_box, render_page
from .ideas import Idea
from .progress import read_papers, set_read

__all__ = ["Idea", "Library", "PaperDetail", "load_library", "paper_detail", "paper_pdf", "figure_box", "render_page", "read_papers", "set_read"]
