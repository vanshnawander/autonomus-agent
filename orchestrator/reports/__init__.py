"""Stage reports: where they live, how they are built, listed, and enforced.

contract  which document each role must hand over
latex     sandboxed pdfLaTeX/BibTeX builds
catalog   finds every report in a workspace for the API
gate      refuses a stage marker whose report does not build
"""
from .catalog import ReportEntry, find_reports, list_artifacts, resolve_artifact
from .contract import report_path
from .gate import check_stage_report, source_fingerprint
from .latex import BuildResult, build_report, latex_available

__all__ = [
    "BuildResult", "ReportEntry", "build_report", "check_stage_report", "find_reports",
    "latex_available", "list_artifacts", "report_path", "resolve_artifact", "source_fingerprint",
]
