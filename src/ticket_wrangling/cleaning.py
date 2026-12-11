"""Task B: documented, reproducible cleaning rules.

``clean_tickets`` takes the raw text table and returns a *new* processed table
plus an issue log. It never modifies its input. The rules run in this order
(the full reasoning is in docs/CLEANING_RULES.md):

  R1  Trim every cell. Blank cells and the tokens in MISSING_TOKENS mean "missing".
  R2  Upper-case ticket IDs. A record with no ticket ID cannot be tracked: drop it.
  R3  Normalise labels: lower-case; known category aliases; status spaces/hyphens -> "_".
  R4  Exact duplicate records (identical after R1-R3): keep the first, drop the rest.
  R5  Same ticket ID with different content: keep the first, drop the rest.
  R6  Category, priority or status outside the allowed set: set to missing.
  R7  Numbers: unparseable, infinite, out of range or (rating) not whole: set to missing.
  R8  Derive ``is_resolved`` from status (missing status -> missing, not False).

Missing values are never imputed. A missing or rejected value stays ``<NA>`` in
the processed table, and the summaries count it in its own "(missing)" group or
leave it out of averages, always with the count shown. Every value that a rule
changes or drops gets one row in the issue log, with the original text.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .schema import (
    ALLOWED_CATEGORIES,
    ALLOWED_STATUSES,
    CLEAN_COLUMNS,
    PRIORITY_DTYPE,
    PRIORITY_ORDER,
    REQUIRED_COLUMNS,
    RESOLVED_STATUSES,
    STRING,
    validate_clean_schema,
)

# Compared after trimming and lower-casing. "N/A" in a cell means "nobody filled
# this in"; it is not the two-letter text "N/A".
MISSING_TOKENS: frozenset[str] = frozenset({"", "na", "n/a", "null", "none", "nan", "-"})

# Only spellings we have seen in exports and whose meaning is unambiguous.
# Anything else outside ALLOWED_CATEGORIES is rejected (R6), not guessed.
CATEGORY_ALIASES: dict[str, str] = {"tech": "technical", "acct": "account"}

ISSUE_COLUMNS: tuple[str, ...] = ("source_row", "ticket_id", "column", "rule", "raw_value", "action")

DROPPED = "row dropped"
SET_MISSING = "set to missing"


@dataclass(frozen=True)
class CleaningResult:
    clean: pd.DataFrame
    issues: pd.DataFrame
    raw_rows: int

    def rule_counts(self) -> dict[str, int]:
        return {str(k): int(v) for k, v in self.issues["rule"].value_counts().sort_index().items()}


def clean_tickets(raw: pd.DataFrame) -> CleaningResult:
    """Apply R1-R8 to a raw text table. Returns new frames; ``raw`` is not changed."""
    log = _IssueLog()

    # Work on a copy of the required columns only. ``source_row`` is the record's
    # 1-based position among the raw data rows, kept so every output row and
    # every issue can be traced back to the raw file.
    work = raw.loc[:, list(REQUIRED_COLUMNS)].copy()
    work.insert(0, "source_row", pd.array(np.arange(1, len(work) + 1), dtype="Int64"))
    work = work.reset_index(drop=True)

    # R1: trim, and recognise missing-value tokens.
    for column in REQUIRED_COLUMNS:
        text = work[column].astype(STRING).str.strip()
        work[column] = text.mask(text.str.lower().isin(MISSING_TOKENS))
    original = work.copy()  # trimmed text, kept for reporting raw values in the issue log

    # R2: ticket IDs.
    work["ticket_id"] = work["ticket_id"].str.upper()
    no_id = work["ticket_id"].isna()
    log.add(work[no_id], "ticket_id", "missing_ticket_id", DROPPED)
    work = work[~no_id].copy()

    # R3: normalise labels so case and spelling variants compare equal.
    work["category"] = work["category"].str.lower().replace(CATEGORY_ALIASES)
    work["priority"] = work["priority"].str.lower()
    work["status"] = work["status"].str.lower().str.replace(r"[\s\-]+", "_", regex=True)

    # R4: exact duplicates (all required columns equal after R1-R3).
    exact = work.duplicated(subset=list(REQUIRED_COLUMNS), keep="first")
    log.add(work[exact], "ticket_id", "exact_duplicate", f"{DROPPED}; identical to an earlier record")
    work = work[~exact].copy()

    # R5: conflicting duplicates. File order decides which record is kept; the
    # dropped ones stay visible in the issue log for someone to review.
    conflict = work["ticket_id"].duplicated(keep="first")
    first_seen = work.drop_duplicates("ticket_id").set_index("ticket_id")["source_row"]
    for _, row in work[conflict].iterrows():
        log.add_one(
            row["source_row"],
            row["ticket_id"],
            "ticket_id",
            "conflicting_duplicate",
            f"{DROPPED}; ticket ID first seen at record {first_seen[row['ticket_id']]}",
        )
    work = work[~conflict].copy()

    # R6: labels outside the allowed sets.
    for column, allowed in (
        ("category", ALLOWED_CATEGORIES),
        ("priority", PRIORITY_ORDER),
        ("status", ALLOWED_STATUSES),
    ):
        invalid = work[column].notna() & ~work[column].isin(allowed)
        log.add(work[invalid], column, f"invalid_{column}", SET_MISSING, original)
        work.loc[invalid, column] = pd.NA

    # R7: numbers.
    hours = _to_number(work["resolution_time_hours"])
    hours = _reject(work, log, original, "resolution_time_hours", hours, hours < 0, "out_of_range")
    work["resolution_time_hours"] = (hours + 0.0).astype("Float64")  # + 0.0 turns -0.0 into 0.0

    rating = _to_number(work["customer_rating"])
    rating = _reject(
        work, log, original, "customer_rating", rating, (rating < 1) | (rating > 5), "out_of_range"
    )
    rating = _reject(work, log, original, "customer_rating", rating, rating % 1 != 0, "not_whole_number")
    work["customer_rating"] = rating.astype("Int64")

    # R8: derived column. Unknown status means unknown resolution, not "unresolved".
    work["is_resolved"] = work["status"].isin(RESOLVED_STATUSES).astype("boolean").mask(work["status"].isna())

    clean = work.reset_index(drop=True)
    clean["priority"] = clean["priority"].astype(PRIORITY_DTYPE)
    for column in ("ticket_id", "category", "description", "status"):
        clean[column] = clean[column].astype(STRING)
    clean = clean.loc[:, list(CLEAN_COLUMNS)]
    validate_clean_schema(clean)  # post-condition: a failure here is a bug in this module
    return CleaningResult(clean=clean, issues=log.frame(), raw_rows=len(raw))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _to_number(text: pd.Series) -> pd.Series:
    """Parse text to float64. Missing stays NaN; unparseable becomes NaN (and is
    caught by ``_reject`` because the text was present). No locale guessing:
    "1,5" is rejected rather than read as 1.5 or 15."""
    values = text.astype(object).where(text.notna(), "").to_numpy(dtype=object)
    return pd.Series(pd.to_numeric(values, errors="coerce"), index=text.index, dtype="float64")


def _reject(
    work: pd.DataFrame,
    log: _IssueLog,
    original: pd.DataFrame,
    column: str,
    numbers: pd.Series,
    out_of_range: pd.Series,
    range_rule: str,
) -> pd.Series:
    """Log and clear values that are present as text but are not acceptable numbers."""
    present = work[column].notna()
    unparseable = present & numbers.isna()
    non_finite = present & np.isinf(numbers)
    bad_range = present & numbers.notna() & ~non_finite & out_of_range.fillna(False).astype(bool)

    for mask, rule in (
        (unparseable, "invalid_number"),
        (non_finite, "non_finite_number"),
        (bad_range, range_rule),
    ):
        log.add(work[mask], column, rule, SET_MISSING, original)
    rejected = unparseable | non_finite | bad_range
    # Clear the source text too, so a value rejected once is not checked again.
    work.loc[rejected, column] = pd.NA
    return numbers.mask(rejected)


class _IssueLog:
    def __init__(self) -> None:
        self._rows: list[dict[str, object]] = []

    def add(
        self,
        rows: pd.DataFrame,
        column: str,
        rule: str,
        action: str,
        original: pd.DataFrame | None = None,
    ) -> None:
        for index, row in rows.iterrows():
            raw_value = None if original is None else original.at[index, column]
            self.add_one(row["source_row"], row["ticket_id"], column, rule, action, raw_value)

    def add_one(
        self,
        source_row: object,
        ticket_id: object,
        column: str,
        rule: str,
        action: str,
        raw_value: object = None,
    ) -> None:
        self._rows.append(
            {
                "source_row": source_row,
                "ticket_id": None if pd.isna(ticket_id) else ticket_id,
                "column": column,
                "rule": rule,
                "raw_value": None if raw_value is None or pd.isna(raw_value) else raw_value,
                "action": action,
            }
        )

    def frame(self) -> pd.DataFrame:
        issues = pd.DataFrame(self._rows, columns=list(ISSUE_COLUMNS))
        issues["source_row"] = issues["source_row"].astype("Int64")
        for column in ISSUE_COLUMNS[1:]:
            issues[column] = issues[column].astype(STRING)
        # Stable sort: within one record, issues keep the order the rules ran in.
        return issues.sort_values("source_row", kind="mergesort").reset_index(drop=True)
