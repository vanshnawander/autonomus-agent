"""Stage reports: where they live, how they are built, listed, and enforced.

contract  which document each role must hand over
latex     sandboxed pdfLaTeX/BibTeX builds
catalog   finds every report in a workspace for the API
gate      refuses a stage marker whose report does not build
hypotheses  one page per experiment: research questions and hypotheses
"""
from .catalog import ReportEntry, find_reports, list_artifacts, resolve_artifact
from .contract import report_path
from .gate import check_handover, check_stage_report, source_fingerprint
from .hypotheses import HYPOTHESIS_DIR, HypothesisPage, list_hypotheses
from .latex import BuildResult, build_report, latex_available

__all__ = [
    "HYPOTHESIS_DIR", "BuildResult", "HypothesisPage", "ReportEntry", "build_report", "check_handover",
    "check_stage_report", "find_reports", "latex_available", "list_artifacts", "list_hypotheses", "report_path",
    "resolve_artifact", "source_fingerprint",
]
