"""Day 6: a repeatable pandas pipeline for support-ticket data."""

from .aggregation import build_summaries, join_reference, overview
from .cleaning import CleaningResult, clean_tickets
from .loader import read_category_reference, read_raw_tickets
from .pipeline import run_pipeline
from .quality import quality_report

__all__ = [
    "CleaningResult",
    "build_summaries",
    "clean_tickets",
    "join_reference",
    "overview",
    "quality_report",
    "read_category_reference",
    "read_raw_tickets",
    "run_pipeline",
]
