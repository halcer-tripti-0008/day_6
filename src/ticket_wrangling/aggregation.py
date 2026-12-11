"""Task C: priority, status, category and rating summaries of the processed table.

Conventions, so every number can be checked by hand:

* A missing label is never dropped silently. It gets its own ``(missing)`` row,
  shown only when it has tickets.
* A known label with no tickets is still listed, with ``tickets = 0``.
* Averages skip missing values. Next to every average is the count it was
  computed from (``timed_tickets``, ``rated_tickets``), so you can see when an
  average rests on only a few values.
* ``resolution_rate_pct`` = resolved / tickets with a known status. Tickets with
  an unknown status are not counted as unresolved.
* Values are not rounded here. Rounding happens only when files are written.
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

from .schema import ALLOWED_CATEGORIES, ALLOWED_STATUSES, PRIORITY_ORDER, RATING_SCALE

MISSING = "(missing)"


# ---------------------------------------------------------------------------
# Join (category reference)
# ---------------------------------------------------------------------------


def join_reference(clean: pd.DataFrame, reference: pd.DataFrame) -> pd.DataFrame:
    """Add owner team and SLA to every ticket with a left join on ``category``.

    ``validate="many_to_one"`` makes pandas raise ``MergeError`` if a category
    appears twice in the reference table. Without it, every ticket in that
    category would silently appear twice. The row-count check is a second guard.
    """
    joined = clean.merge(reference, on="category", how="left", validate="many_to_one")
    if len(joined) != len(clean):  # pragma: no cover - validate= already prevents this
        raise AssertionError(f"join changed the row count: {len(clean)} -> {len(joined)}")
    breached = joined["resolution_time_hours"] > joined["sla_hours"]
    joined["sla_breached"] = breached.astype("boolean")
    return joined


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------


def priority_summary(clean: pd.DataFrame) -> pd.DataFrame:
    return _group_summary(clean, "priority", PRIORITY_ORDER)


def status_summary(clean: pd.DataFrame) -> pd.DataFrame:
    summary = _group_summary(clean, "status", ALLOWED_STATUSES)
    return summary[
        [
            "status",
            "tickets",
            "share_pct",
            "timed_tickets",
            "avg_resolution_hours",
            "rated_tickets",
            "avg_rating",
        ]
    ]


def category_summary(clean: pd.DataFrame, reference: pd.DataFrame) -> pd.DataFrame:
    """Per category: volume, resolution, rating, plus owner team and SLA breaches from the join."""
    joined = join_reference(clean, reference)
    summary = _group_summary(joined, "category", ALLOWED_CATEGORIES)

    labels = _labels(joined["category"], ALLOWED_CATEGORIES)
    grouped = joined.groupby(labels, observed=False)
    extra = pd.DataFrame(
        {
            "sla_checked": grouped["sla_breached"].count(),
            "sla_breaches": grouped["sla_breached"].sum(),
        }
    ).reset_index(names="category")
    extra["category"] = extra["category"].astype(str)

    summary = summary.merge(extra, on="category", how="left", validate="one_to_one")
    ref = reference.set_index("category")
    summary["owner_team"] = summary["category"].map(ref["owner_team"]).astype("string")
    summary["sla_hours"] = summary["category"].map(ref["sla_hours"]).astype("Float64")
    summary["sla_checked"] = summary["sla_checked"].astype("int64")
    summary["sla_breaches"] = summary["sla_breaches"].astype("int64")
    return summary[
        [
            "category",
            "owner_team",
            "tickets",
            "share_pct",
            "resolved",
            "known_status",
            "resolution_rate_pct",
            "timed_tickets",
            "avg_resolution_hours",
            "sla_hours",
            "sla_checked",
            "sla_breaches",
            "rated_tickets",
            "avg_rating",
        ]
    ]


def rating_summary(clean: pd.DataFrame) -> pd.DataFrame:
    """Rating distribution 1-5 (zero rows kept) plus a ``(missing)`` row when needed."""
    ratings = clean["customer_rating"]
    counts = ratings.value_counts().reindex(list(RATING_SCALE), fill_value=0)
    rated = int(counts.sum())
    out = pd.DataFrame({"rating": [str(r) for r in RATING_SCALE], "tickets": counts.to_numpy()})
    out["share_of_rated_pct"] = _percent(out["tickets"], rated)
    missing = int(ratings.isna().sum())
    if missing:
        row = pd.DataFrame(
            {
                "rating": [MISSING],
                "tickets": [missing],
                "share_of_rated_pct": pd.array([pd.NA], dtype="Float64"),
            }
        )
        out = pd.concat([out, row], ignore_index=True)
    out["tickets"] = out["tickets"].astype("int64")
    return out


def category_priority_matrix(clean: pd.DataFrame) -> pd.DataFrame:
    """Ticket counts, category x priority (long -> wide with ``unstack``), with totals.

    Not ``pd.crosstab``: on pandas 2.2 it returns duplicate labels for an empty
    table, and the ``reindex`` below then fails. Grouping by both categorical
    labels with ``observed=False`` always yields every combination, even with no rows.
    """
    pairs = pd.DataFrame(
        {
            "category": _labels(clean["category"], ALLOWED_CATEGORIES),
            "priority": _labels(clean["priority"], PRIORITY_ORDER),
        }
    )
    matrix = pairs.groupby(["category", "priority"], observed=False).size().unstack("priority")
    matrix.index = matrix.index.astype(str)
    matrix.columns = matrix.columns.astype(str)
    matrix = matrix.reindex(
        index=[*ALLOWED_CATEGORIES, MISSING], columns=[*PRIORITY_ORDER, MISSING], fill_value=0
    )
    if matrix.loc[MISSING].sum() == 0:
        matrix = matrix.drop(index=MISSING)
    if matrix[MISSING].sum() == 0:
        matrix = matrix.drop(columns=MISSING)
    matrix["total"] = matrix.sum(axis=1)
    matrix.loc["total"] = matrix.sum(axis=0)
    matrix.index.name = "category"
    matrix.columns.name = None
    return matrix.astype("int64").reset_index()


def overview(clean: pd.DataFrame) -> dict[str, object]:
    """Headline numbers for the report."""
    resolved = clean["is_resolved"]
    ratings = clean["customer_rating"]
    hours = clean["resolution_time_hours"]
    return {
        "tickets": int(len(clean)),
        "resolved": int(resolved.sum()),
        "unresolved": int((~resolved).sum()),  # NA stays NA under ~ and is skipped by sum
        "unknown_status": int(resolved.isna().sum()),
        "rated_tickets": int(ratings.count()),
        "avg_rating": _scalar(ratings.mean()),
        "timed_tickets": int(hours.count()),
        "avg_resolution_hours": _scalar(hours.mean()),
        "median_resolution_hours": _scalar(hours.median()),
    }


def build_summaries(clean: pd.DataFrame, reference: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {
        "priority": priority_summary(clean),
        "status": status_summary(clean),
        "category": category_summary(clean, reference),
        "rating": rating_summary(clean),
        "category_by_priority": category_priority_matrix(clean),
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _labels(column: pd.Series, order: Sequence[str]) -> pd.Series:
    """Missing -> ``(missing)``, as an ordered categorical so groups sort in schema order."""
    values = column.astype(object).where(column.notna(), MISSING)
    return pd.Series(
        pd.Categorical(values, categories=[*order, MISSING], ordered=True),
        index=column.index,
        name=column.name,
    )


def _group_summary(clean: pd.DataFrame, key: str, order: Sequence[str]) -> pd.DataFrame:
    labels = _labels(clean[key], order)
    grouped = clean.groupby(labels, observed=False)
    out = pd.DataFrame(
        {
            "tickets": grouped.size(),
            "resolved": grouped["is_resolved"].sum(),
            "known_status": grouped["is_resolved"].count(),
            "timed_tickets": grouped["resolution_time_hours"].count(),
            "avg_resolution_hours": grouped["resolution_time_hours"].mean(),
            "rated_tickets": grouped["customer_rating"].count(),
            "avg_rating": grouped["customer_rating"].mean(),
        }
    )
    out.index = out.index.astype(str)
    out = out.reset_index(names=key)
    if out.loc[out[key] == MISSING, "tickets"].sum() == 0:
        out = out[out[key] != MISSING].reset_index(drop=True)

    for column in ("tickets", "resolved", "known_status", "timed_tickets", "rated_tickets"):
        out[column] = out[column].astype("int64")
    for column in ("avg_resolution_hours", "avg_rating"):
        out[column] = out[column].astype("Float64")
    out.insert(2, "share_pct", _percent(out["tickets"], int(len(clean))))
    out.insert(
        out.columns.get_loc("known_status") + 1,
        "resolution_rate_pct",
        _ratio_pct(out["resolved"], out["known_status"]),
    )
    return out


def _percent(part: pd.Series, total: int) -> pd.Series:
    if total == 0:
        return pd.Series(pd.NA, index=part.index, dtype="Float64")
    return (part.astype("Float64") / total) * 100


def _ratio_pct(part: pd.Series, whole: pd.Series) -> pd.Series:
    denominator = whole.astype("Float64").where(whole > 0)  # 0 -> <NA>, never a 0/0 division
    return (part.astype("Float64") / denominator) * 100


def _scalar(value: object) -> float | None:
    return None if pd.isna(value) else float(value)  # type: ignore[arg-type]
