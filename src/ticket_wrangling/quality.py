"""Data-quality summary: null counts, uniqueness, range checks and row accounting.

The report compares the raw table (before) with the processed table (after) and
lists named checks with pass/fail. Some checks describe the *raw* data and are
expected to "fail" on a messy export. Those are informational. Checks on the
processed data must always pass; ``passed: false`` there means a bug.
"""

from __future__ import annotations

import pandas as pd

from .cleaning import MISSING_TOKENS, SET_MISSING, CleaningResult
from .schema import (
    ALLOWED_CATEGORIES,
    ALLOWED_STATUSES,
    PRIORITY_ORDER,
    RATING_SCALE,
    REQUIRED_COLUMNS,
    RawSchemaReport,
)

DROP_RULES: tuple[str, ...] = ("missing_ticket_id", "exact_duplicate", "conflicting_duplicate")


def quality_report(raw: pd.DataFrame, schema: RawSchemaReport, result: CleaningResult) -> dict[str, object]:
    clean, issues = result.clean, result.issues
    rule_counts = result.rule_counts()
    dropped = {rule: rule_counts.get(rule, 0) for rule in DROP_RULES}
    set_missing = issues[issues["action"] == SET_MISSING]

    columns = {}
    for column in REQUIRED_COLUMNS:
        text = raw[column].astype(str).str.strip().str.lower()
        columns[column] = {
            "raw_missing": int(text.isin(MISSING_TOKENS).sum()),
            "raw_unique": int(raw[column].astype(str).str.strip().nunique()),
            "invalid_set_to_missing": int((set_missing["column"] == column).sum()),
            "processed_missing": int(clean[column].isna().sum()),
            "processed_unique": int(clean[column].nunique()),
            "processed_dtype": str(clean[column].dtype),
        }

    ids = clean["ticket_id"]
    ratings = clean["customer_rating"].dropna()
    hours = clean["resolution_time_hours"].dropna()
    raw_ids = raw["ticket_id"].astype(str).str.strip().str.upper()
    raw_ids = raw_ids[~raw_ids.str.lower().isin(MISSING_TOKENS)]

    checks = [
        _check("raw: required columns present", True, ", ".join(REQUIRED_COLUMNS), "schema"),
        _check(
            "raw: ticket_id present on every row",
            columns["ticket_id"]["raw_missing"] == 0,
            f"{columns['ticket_id']['raw_missing']} row(s) without an ID",
            "raw",
        ),
        _check(
            "raw: ticket_id unique",
            not raw_ids.duplicated().any(),
            f"{int(raw_ids.duplicated().sum())} repeated ID(s)",
            "raw",
        ),
        _check(
            "raw: all values valid",
            set_missing.empty,
            f"{len(set_missing)} value(s) failed a type, range or allowed-value rule",
            "raw",
        ),
        _check(
            "processed: ticket_id non-null and unique",
            ids.notna().all() and ids.is_unique,
            f"{len(ids)} IDs, {ids.nunique()} distinct",
            "processed",
        ),
        _check(
            "processed: category in allowed set",
            clean["category"].dropna().isin(ALLOWED_CATEGORIES).all(),
            ", ".join(ALLOWED_CATEGORIES),
            "processed",
        ),
        _check(
            "processed: priority in allowed set",
            clean["priority"].dropna().isin(PRIORITY_ORDER).all(),
            ", ".join(PRIORITY_ORDER),
            "processed",
        ),
        _check(
            "processed: status in allowed set",
            clean["status"].dropna().isin(ALLOWED_STATUSES).all(),
            ", ".join(ALLOWED_STATUSES),
            "processed",
        ),
        _check(
            "processed: customer_rating in 1-5 and whole",
            ratings.isin(RATING_SCALE).all(),
            f"{len(ratings)} rated",
            "processed",
        ),
        _check(
            "processed: resolution_time_hours >= 0",
            bool((hours >= 0).all()),
            f"{len(hours)} with a time",
            "processed",
        ),
        _check(
            "processed: rows accounted for",
            result.raw_rows == len(clean) + sum(dropped.values()),
            f"{result.raw_rows} raw = {len(clean)} kept + {sum(dropped.values())} dropped",
            "processed",
        ),
    ]

    return {
        "rows": {
            "raw": result.raw_rows,
            "processed": int(len(clean)),
            "dropped": dropped,
        },
        "extra_columns_ignored": list(schema.extra_columns),
        "issues_by_rule": rule_counts,
        "columns": columns,
        "checks": checks,
        "processed_checks_passed": all(c["passed"] for c in checks if c["scope"] != "raw"),
    }


def _check(name: str, passed: object, detail: str, scope: str) -> dict[str, object]:
    return {"check": name, "passed": bool(passed), "detail": detail, "scope": scope}
