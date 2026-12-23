"""Reading assistant: answers questions about the document a person has open.

context  collects the text of a paper, an idea, or a report
threads  stores each document's conversation and its token use
service  streams an answer from Claude through the Claude Code login
explain  writes and keeps a step-by-step explanation of a paper
"""
from .context import Material, UnknownItem, load_material
from .explain import Explanation, explain, read_explanation
from .service import Busy, ask
from .threads import clear_thread, read_thread

__all__ = ["Busy", "Explanation", "Material", "UnknownItem", "ask", "clear_thread", "explain", "load_material",
           "read_explanation", "read_thread"]
