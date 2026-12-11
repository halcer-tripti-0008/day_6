"""Run the whole workflow: load raw -> validate schema -> clean -> quality -> summaries -> write.

Raw and processed data are kept apart:

* The raw file is only ever opened for reading. The SHA-256 of the bytes that
  were parsed is compared with the file after the run; the run fails if it changed.
* The output folder may not be the folder of the raw file or of the reference
  table, nor anywhere inside them.
* Each output file is written to a temporary name and renamed into place, so a
  crash never leaves a half-written file.
* Outputs carry no timestamps or absolute paths, so the same input always
  produces byte-identical files (tested in ``test_pipeline.py``).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .aggregation import build_summaries, overview
from .cleaning import CleaningResult, clean_tickets
from .errors import RawDataProtectionError
from .loader import read_category_reference, read_raw_tickets, sha256_of
from .quality import quality_report

RULES_VERSION = "day6-r1"
DECIMALS = 2

CLEANING_RULES: tuple[str, ...] = (
    "R1 trim cells; blank and missing tokens become missing",
    "R2 upper-case ticket_id; drop records without one",
    "R3 normalise labels (case, category aliases, status separators)",
    "R4 drop exact duplicate records, keep first",
    "R5 drop later records that reuse a ticket_id, keep first",
    "R6 labels outside the allowed sets become missing",
    "R7 unparseable, infinite or out-of-range numbers become missing",
    "R8 derive is_resolved from status (missing status stays missing)",
)


@dataclass(frozen=True)
class PipelineRun:
    cleaning: CleaningResult
    quality: dict[str, object]
    summaries: dict[str, pd.DataFrame]
    overview: dict[str, object]
    written: tuple[Path, ...]


def run_pipeline(input_path: Path | str, reference_path: Path | str, output_dir: Path | str) -> PipelineRun:
    input_path, reference_path, output_dir = Path(input_path), Path(reference_path), Path(output_dir)
    _check_output_location(output_dir, input_path, reference_path)

    raw = read_raw_tickets(input_path)
    reference = read_category_reference(reference_path)

    cleaning = clean_tickets(raw.frame)
    quality = quality_report(raw.frame, raw.schema, cleaning)
    summaries = build_summaries(cleaning.clean, reference)
    headline = overview(cleaning.clean)

    manifest = {
        "rules_version": RULES_VERSION,
        "cleaning_rules": list(CLEANING_RULES),
        "input_file": input_path.name,
        "input_sha256": raw.sha256,
        "reference_file": reference_path.name,
        "reference_sha256": sha256_of(reference_path),
        "pandas_version": pd.__version__,
        "rows": quality["rows"],
    }

    written = _write_outputs(output_dir, cleaning, quality, summaries, headline, manifest)

    # raw.sha256 is the hash of the exact bytes that were parsed at the start.
    if sha256_of(input_path) != raw.sha256:
        raise RawDataProtectionError(f"{input_path.name} changed during the run.")
    return PipelineRun(cleaning, quality, summaries, headline, written)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


def _check_output_location(output_dir: Path, *inputs: Path) -> None:
    """The output folder may not be, or be inside, the folder of any input file."""
    out = output_dir.resolve()
    for source in inputs:
        source_dir = source.resolve().parent
        if out == source_dir or source_dir in out.parents:
            raise RawDataProtectionError(
                f"Output folder {output_dir} is inside the input folder {source_dir.name}/ "
                f"(which holds {source.name}). Write processed data somewhere else "
                "(for example data/processed)."
            )


def _write_outputs(
    output_dir: Path,
    cleaning: CleaningResult,
    quality: dict[str, object],
    summaries: dict[str, pd.DataFrame],
    headline: dict[str, object],
    manifest: dict[str, object],
) -> tuple[Path, ...]:
    summary_dir = output_dir / "summaries"
    summary_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def csv(frame: pd.DataFrame, path: Path) -> None:
        rounded = frame.copy()
        for column in rounded.columns:
            if pd.api.types.is_float_dtype(rounded[column]):
                rounded[column] = rounded[column].round(DECIMALS)
        text(rounded.to_csv(index=False, lineterminator="\n"), path)

    def text(content: str, path: Path) -> None:
        # Write under a temporary name, then rename: a crash never leaves a half-written file.
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(content, encoding="utf-8", newline="\n")
        os.replace(tmp, path)
        written.append(path)

    csv(cleaning.clean, output_dir / "cleaned_tickets.csv")
    csv(cleaning.issues, output_dir / "cleaning_issues.csv")
    for name, frame in summaries.items():
        csv(frame, summary_dir / f"{name}.csv")
    text(_json(quality), output_dir / "quality_report.json")
    text(_json({**manifest, "overview": _rounded(headline)}), output_dir / "run_manifest.json")
    text(render_markdown(quality, summaries, headline), output_dir / "report.md")
    return tuple(written)


def _json(data: object) -> str:
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def _rounded(values: dict[str, object]) -> dict[str, object]:
    return {k: round(v, DECIMALS) if isinstance(v, float) else v for k, v in values.items()}


# ---------------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------------


def render_markdown(
    quality: dict[str, object], summaries: dict[str, pd.DataFrame], headline: dict[str, object]
) -> str:
    rows = quality["rows"]
    assert isinstance(rows, dict)
    lines = [
        "# Ticket data report",
        "",
        f"Raw rows: {rows['raw']}. Processed rows: {rows['processed']}. Dropped: "
        + ", ".join(f"{k} {v}" for k, v in rows["dropped"].items())
        + ".",
        "",
        "## Overview",
        "",
        _table(pd.DataFrame([_rounded(headline)])),
        "",
        "## Data-quality checks",
        "",
        "Checks on the raw data describe the input and may fail; checks on the processed data must pass.",
        "",
        _table(pd.DataFrame(quality["checks"])[["scope", "check", "passed", "detail"]]),
        "",
        "## Issues by rule",
        "",
        _table(pd.DataFrame(sorted(quality["issues_by_rule"].items()), columns=["rule", "count"])),  # type: ignore[union-attr]
        "",
        "## Columns: missing values before and after cleaning",
        "",
        _table(pd.DataFrame(quality["columns"]).T.rename_axis("column").reset_index()),
    ]
    titles = {
        "priority": "Priority summary",
        "status": "Status summary",
        "category": "Category summary (joined with the category reference)",
        "rating": "Rating distribution",
        "category_by_priority": "Tickets by category and priority",
    }
    for name, title in titles.items():
        lines += ["", f"## {title}", "", _table(summaries[name])]
    return "\n".join(lines) + "\n"


def _table(frame: pd.DataFrame) -> str:
    """Plain markdown table (avoids the optional ``tabulate`` dependency)."""

    def cell(value: object) -> str:
        if value is None or (not isinstance(value, (list, dict)) and pd.isna(value)):
            return ""
        if isinstance(value, float):
            return f"{value:.{DECIMALS}f}"
        return str(value)

    header = "| " + " | ".join(map(str, frame.columns)) + " |"
    divider = "|" + "|".join("---" for _ in frame.columns) + "|"
    body = ["| " + " | ".join(cell(v) for v in row) + " |" for row in frame.itertuples(index=False)]
    return "\n".join([header, divider, *body])
