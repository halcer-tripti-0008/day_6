"""Task C: summaries on small tables whose answers are worked out by hand."""

from __future__ import annotations

import pandas as pd
import pytest

from conftest import make_raw
from ticket_wrangling.aggregation import (
    MISSING,
    build_summaries,
    category_priority_matrix,
    category_summary,
    join_reference,
    overview,
    priority_summary,
    rating_summary,
    status_summary,
)
from ticket_wrangling.cleaning import clean_tickets

# Hand-checked example.
#   id  category   priority  hours  rating  status
#   A   billing    high      2      5       resolved
#   B   billing    high      6      3       open
#   C   billing    low       -      4       closed
#   D   technical  high      10     -       pending
#   E   -          -         4      2       -
EXAMPLE = make_raw(
    {
        "ticket_id": "A",
        "category": "billing",
        "priority": "high",
        "resolution_time_hours": "2",
        "customer_rating": "5",
        "status": "resolved",
    },
    {
        "ticket_id": "B",
        "category": "billing",
        "priority": "high",
        "resolution_time_hours": "6",
        "customer_rating": "3",
        "status": "open",
    },
    {
        "ticket_id": "C",
        "category": "billing",
        "priority": "low",
        "resolution_time_hours": "",
        "customer_rating": "4",
        "status": "closed",
    },
    {
        "ticket_id": "D",
        "category": "technical",
        "priority": "high",
        "resolution_time_hours": "10",
        "customer_rating": "",
        "status": "pending",
    },
    {
        "ticket_id": "E",
        "category": "",
        "priority": "",
        "resolution_time_hours": "4",
        "customer_rating": "2",
        "status": "",
    },
)


@pytest.fixture
def clean() -> pd.DataFrame:
    return clean_tickets(EXAMPLE).clean


def by(frame: pd.DataFrame, key: str) -> pd.DataFrame:
    return frame.set_index(key)


# --- priority -----------------------------------------------------------------


def test_priority_counts_include_empty_and_missing_groups(clean):
    summary = by(priority_summary(clean), "priority")
    assert summary.index.tolist() == ["low", "medium", "high", MISSING]
    assert summary["tickets"].tolist() == [1, 0, 3, 1]


def test_priority_averages_skip_missing_and_show_their_counts(clean):
    high = by(priority_summary(clean), "priority").loc["high"]
    assert high["timed_tickets"] == 3
    assert high["avg_resolution_hours"] == pytest.approx(6.0)  # (2 + 6 + 10) / 3
    assert high["rated_tickets"] == 2
    assert high["avg_rating"] == pytest.approx(4.0)  # (5 + 3) / 2; D has no rating


def test_empty_group_has_missing_averages_not_zero(clean):
    medium = by(priority_summary(clean), "priority").loc["medium"]
    assert medium["tickets"] == 0
    assert pd.isna(medium["avg_rating"])
    assert pd.isna(medium["resolution_rate_pct"])


def test_resolution_rate_ignores_unknown_status(clean):
    summary = by(priority_summary(clean), "priority")
    assert summary.loc["high", "resolution_rate_pct"] == pytest.approx(100 / 3)  # A of A, B, D
    assert pd.isna(summary.loc[MISSING, "resolution_rate_pct"])  # E: status unknown


def test_missing_group_is_hidden_when_empty():
    clean = clean_tickets(make_raw({"ticket_id": "A"}, {"ticket_id": "B"})).clean
    assert MISSING not in priority_summary(clean)["priority"].tolist()


# --- status --------------------------------------------------------------------


def test_status_counts_and_shares(clean):
    summary = by(status_summary(clean), "status")
    assert summary["tickets"].to_dict() == {
        "open": 1,
        "in_progress": 0,
        "pending": 1,
        "resolved": 1,
        "closed": 1,
        MISSING: 1,
    }
    assert summary["share_pct"].sum() == pytest.approx(100.0)


# --- category + join ---------------------------------------------------------------


def test_category_summary_with_reference(clean, reference):
    summary = by(category_summary(clean, reference), "category")
    billing = summary.loc["billing"]
    assert billing["tickets"] == 3
    assert billing["owner_team"] == "Finance Ops"
    assert billing["resolved"] == 2  # A resolved, C closed
    assert billing["resolution_rate_pct"] == pytest.approx(200 / 3)
    assert billing["avg_resolution_hours"] == pytest.approx(4.0)  # (2 + 6) / 2
    assert billing["sla_checked"] == 2
    assert billing["sla_breaches"] == 1  # B: 6h > 4h SLA
    assert billing["avg_rating"] == pytest.approx(4.0)  # (5 + 3 + 4) / 3

    technical = summary.loc["technical"]
    assert (technical["sla_hours"], technical["sla_breaches"]) == (8, 1)  # D: 10h > 8h

    assert summary.loc["account", "tickets"] == 0
    assert pd.isna(summary.loc[MISSING, "owner_team"])
    assert summary.loc[MISSING, "sla_checked"] == 0


def test_join_never_changes_the_row_count(clean, reference):
    joined = join_reference(clean, reference)
    assert len(joined) == len(clean)
    assert joined["ticket_id"].tolist() == clean["ticket_id"].tolist()  # order kept


def test_join_rejects_a_reference_with_a_repeated_key(clean, reference):
    doubled = pd.concat([reference, reference.iloc[[0]]], ignore_index=True)
    with pytest.raises(pd.errors.MergeError):
        join_reference(clean, doubled)


def test_ticket_without_category_survives_the_join(clean, reference):
    joined = join_reference(clean, reference).set_index("ticket_id")
    assert pd.isna(joined.loc["E", "owner_team"])
    assert pd.isna(joined.loc["E", "sla_breached"])  # no SLA known, so not "False"


def test_category_missing_from_reference_is_kept(clean, reference):
    partial = reference[reference["category"] != "technical"]
    summary = by(category_summary(clean, partial), "category")
    assert summary.loc["technical", "tickets"] == 1
    assert pd.isna(summary.loc["technical", "owner_team"])


# --- rating -------------------------------------------------------------------------


def test_rating_distribution_keeps_zero_buckets_and_missing(clean):
    summary = by(rating_summary(clean), "rating")
    assert summary["tickets"].to_dict() == {"1": 0, "2": 1, "3": 1, "4": 1, "5": 1, MISSING: 1}
    assert summary.loc["5", "share_of_rated_pct"] == pytest.approx(25.0)
    assert pd.isna(summary.loc[MISSING, "share_of_rated_pct"])


def test_category_priority_matrix(clean):
    matrix = category_priority_matrix(clean).set_index("category")
    assert matrix.loc["billing", ["low", "medium", "high"]].tolist() == [1, 0, 2]
    assert matrix.loc[MISSING, MISSING] == 1
    assert matrix.loc["total", "total"] == len(clean)
    assert (
        matrix.drop(index="total")["total"] == matrix.drop(index="total").drop(columns="total").sum(axis=1)
    ).all()


def test_overview(clean):
    assert overview(clean) == {
        "tickets": 5,
        "resolved": 2,
        "unresolved": 2,
        "unknown_status": 1,
        "rated_tickets": 4,
        "avg_rating": pytest.approx(3.5),
        "timed_tickets": 4,
        "avg_resolution_hours": pytest.approx(5.5),
        "median_resolution_hours": pytest.approx(5.0),
    }


# --- consistency and edge cases ---------------------------------------------------------


def test_every_summary_accounts_for_every_ticket(clean, reference):
    summaries = build_summaries(clean, reference)
    for name in ("priority", "status", "category", "rating"):
        assert summaries[name]["tickets"].sum() == len(clean), name


def test_empty_table_gives_zero_counts_and_missing_averages(reference):
    empty = clean_tickets(make_raw({"ticket_id": ""})).clean
    summaries = build_summaries(empty, reference)
    for name in ("priority", "status", "category", "rating"):
        assert summaries[name]["tickets"].sum() == 0, name
    assert summaries["priority"]["share_pct"].isna().all()
    assert summaries["category"]["avg_rating"].isna().all()
    assert overview(empty)["avg_rating"] is None


def test_matrix_of_an_empty_table_is_all_zero():
    # Regression: pd.crosstab on pandas 2.2 returned duplicate labels for an
    # empty table and the following reindex raised ValueError.
    empty = clean_tickets(make_raw({"ticket_id": ""})).clean
    matrix = category_priority_matrix(empty).set_index("category")
    assert matrix.index.tolist() == ["account", "billing", "shipping", "technical", "total"]
    assert matrix.columns.tolist() == ["low", "medium", "high", "total"]
    assert int(matrix.to_numpy().sum()) == 0
