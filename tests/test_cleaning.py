"""Task B: every cleaning rule, its edge cases, and the guarantees around it."""

from __future__ import annotations

import pandas as pd
import pytest

from conftest import make_raw
from ticket_wrangling.cleaning import clean_tickets


def rules(result) -> list[str]:
    return result.issues["rule"].tolist()


def only(result):
    assert len(result.clean) == 1
    return result.clean.iloc[0]


# --- guarantees ---------------------------------------------------------------


def test_raw_input_is_not_modified():
    raw = make_raw(
        {"ticket_id": " t-1 ", "category": "TECH", "customer_rating": "4.5"},
        {"ticket_id": "", "resolution_time_hours": "bad"},
    )
    before = raw.copy(deep=True)
    clean_tickets(raw)
    pd.testing.assert_frame_equal(raw, before)


def test_same_input_gives_identical_output():
    raw = make_raw({"ticket_id": "T-1"}, {"ticket_id": "t-1", "status": "x"}, {"ticket_id": "T-2"})
    first, second = clean_tickets(raw), clean_tickets(raw)
    pd.testing.assert_frame_equal(first.clean, second.clean)
    pd.testing.assert_frame_equal(first.issues, second.issues)


def test_source_row_traces_back_to_the_raw_record():
    raw = make_raw({"ticket_id": ""}, {"ticket_id": "T-1"}, {"ticket_id": "T-2"})
    clean = clean_tickets(raw).clean
    assert clean["source_row"].tolist() == [2, 3]


def test_every_dropped_row_is_logged_and_counted():
    raw = make_raw({"ticket_id": ""}, {"ticket_id": "T-1"}, {"ticket_id": "T-1"}, {"ticket_id": "T-2"})
    result = clean_tickets(raw)
    dropped = result.issues[result.issues["action"].str.startswith("row dropped")]
    assert len(result.clean) + len(dropped) == len(raw)


# --- R1: trimming and missing tokens -------------------------------------------


@pytest.mark.parametrize("token", ["", "   ", "NA", "n/a", "N/A", "NULL", "None", "nan", "NaN", "-"])
def test_missing_tokens_become_missing_without_an_issue(token):
    result = clean_tickets(make_raw({"resolution_time_hours": token, "status": token}))
    row = only(result)
    assert pd.isna(row["resolution_time_hours"])
    assert pd.isna(row["status"])
    assert rules(result) == []  # missing is not invalid


def test_cells_are_trimmed():
    row = only(
        clean_tickets(make_raw({"ticket_id": "  T-9 ", "category": " billing ", "description": "  hi "}))
    )
    assert (row["ticket_id"], row["category"], row["description"]) == ("T-9", "billing", "hi")


# --- missing values are kept, never imputed --------------------------------------


def test_missing_values_are_not_filled_in():
    raw = make_raw(
        {
            "ticket_id": "T-1",
            "customer_rating": "",
            "resolution_time_hours": "",
            "category": "",
            "priority": "",
            "status": "",
            "description": "",
        },
    )
    row = only(clean_tickets(raw))
    for column in (
        "customer_rating",
        "resolution_time_hours",
        "category",
        "priority",
        "status",
        "description",
        "is_resolved",
    ):
        assert pd.isna(row[column]), column


def test_rejected_values_become_missing_not_a_default():
    clean = clean_tickets(make_raw({"customer_rating": "6"})).clean
    assert clean["customer_rating"].isna().all()  # not clipped to 5, not set to a mean


# --- R2: ticket IDs -------------------------------------------------------------


def test_record_without_ticket_id_is_dropped_and_logged():
    result = clean_tickets(make_raw({"ticket_id": " "}, {"ticket_id": "T-2"}))
    assert result.clean["ticket_id"].tolist() == ["T-2"]
    issue = result.issues.iloc[0]
    assert (issue["source_row"], issue["rule"], issue["action"]) == (1, "missing_ticket_id", "row dropped")


def test_ticket_ids_are_upper_cased():
    assert only(clean_tickets(make_raw({"ticket_id": "t-7"})))["ticket_id"] == "T-7"


# --- R4/R5: duplicates ------------------------------------------------------------


def test_exact_duplicate_is_dropped_even_with_different_case_and_spacing():
    raw = make_raw({"ticket_id": "T-1", "status": "Resolved"}, {"ticket_id": " t-1", "status": "resolved "})
    result = clean_tickets(raw)
    assert len(result.clean) == 1
    assert rules(result) == ["exact_duplicate"]


def test_conflicting_duplicate_keeps_the_first_and_names_it():
    raw = make_raw({"ticket_id": "T-1", "priority": "high"}, {"ticket_id": "T-1", "priority": "low"})
    result = clean_tickets(raw)
    assert only(result)["priority"] == "high"
    issue = result.issues.iloc[0]
    assert issue["rule"] == "conflicting_duplicate"
    assert "first seen at record 1" in issue["action"]


def test_three_copies_report_each_dropped_copy():
    raw = make_raw({"ticket_id": "T-1"}, {"ticket_id": "T-1"}, {"ticket_id": "T-1", "priority": "high"})
    assert rules(clean_tickets(raw)) == ["exact_duplicate", "conflicting_duplicate"]


# --- R3/R6: labels ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [("TECH", "technical"), ("Technical", "technical"), ("acct", "account"), ("Shipping", "shipping")],
)
def test_category_variants_are_normalised(raw_value, expected):
    assert only(clean_tickets(make_raw({"category": raw_value})))["category"] == expected


def test_unknown_category_is_set_missing_and_original_value_logged():
    result = clean_tickets(make_raw({"category": "Marketing"}))
    assert pd.isna(only(result)["category"])
    issue = result.issues.iloc[0]
    assert (issue["rule"], issue["raw_value"], issue["action"]) == (
        "invalid_category",
        "Marketing",
        "set to missing",
    )


@pytest.mark.parametrize("raw_value", ["In Progress", "in-progress", "IN_PROGRESS", "in  progress"])
def test_status_separators_are_normalised(raw_value):
    assert only(clean_tickets(make_raw({"status": raw_value})))["status"] == "in_progress"


@pytest.mark.parametrize(("column", "value"), [("priority", "urgent"), ("status", "done")])
def test_labels_outside_the_allowed_set_are_rejected(column, value):
    result = clean_tickets(make_raw({column: value}))
    assert pd.isna(only(result)[column])
    assert rules(result) == [f"invalid_{column}"]


def test_priority_is_an_ordered_category():
    clean = clean_tickets(
        make_raw({"ticket_id": "A", "priority": "HIGH"}, {"ticket_id": "B", "priority": "low"})
    ).clean
    assert clean["priority"].cat.ordered
    assert clean["priority"].min() == "low"


# --- R7: numbers --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected", "rule"),
    [
        ("3", 3.0, None),
        ("2.5", 2.5, None),
        ("1e1", 10.0, None),  # scientific notation is a valid number
        ("0", 0.0, None),  # boundary
        ("-0", 0.0, None),  # negative zero is stored as 0.0
        ("1,5", None, "invalid_number"),  # no locale guessing: 1.5 or 15?
        ("bad", None, "invalid_number"),
        ("12h", None, "invalid_number"),
        ("inf", None, "non_finite_number"),
        ("-inf", None, "non_finite_number"),
        ("-2", None, "out_of_range"),
    ],
)
def test_resolution_time_conversion(text, expected, rule):
    result = clean_tickets(make_raw({"resolution_time_hours": text}))
    value = only(result)["resolution_time_hours"]
    if expected is None:
        assert pd.isna(value)
        assert rules(result) == [rule]
        assert result.issues.iloc[0]["raw_value"] == text
    else:
        assert value == expected
        assert str(value) != "-0.0"
        assert rules(result) == []


@pytest.mark.parametrize(
    ("text", "expected", "rule"),
    [
        ("1", 1, None),
        ("5", 5, None),
        ("4.0", 4, None),
        ("0", None, "out_of_range"),
        ("6", None, "out_of_range"),
        ("4.5", None, "not_whole_number"),
        ("five", None, "invalid_number"),
        ("inf", None, "non_finite_number"),
    ],
)
def test_customer_rating_conversion(text, expected, rule):
    result = clean_tickets(make_raw({"customer_rating": text}))
    value = only(result)["customer_rating"]
    if expected is None:
        assert pd.isna(value)
        assert rules(result) == [rule]
    else:
        assert value == expected
        assert rules(result) == []


def test_numeric_dtypes_are_nullable():
    clean = clean_tickets(make_raw({"customer_rating": ""})).clean
    assert str(clean["customer_rating"].dtype) == "Int64"
    assert str(clean["resolution_time_hours"].dtype) == "Float64"


def test_one_record_can_have_several_issues_in_rule_order():
    result = clean_tickets(
        make_raw({"category": "x", "priority": "y", "resolution_time_hours": "z", "customer_rating": "9"})
    )
    assert rules(result) == ["invalid_category", "invalid_priority", "invalid_number", "out_of_range"]


# --- R8: derived column ----------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "expected"),
    [("resolved", True), ("closed", True), ("open", False), ("pending", False), ("", None), ("bogus", None)],
)
def test_is_resolved(status, expected):
    value = only(clean_tickets(make_raw({"status": status})))["is_resolved"]
    assert pd.isna(value) if expected is None else value == expected


# --- edge cases --------------------------------------------------------------------


def test_all_rows_dropped_gives_an_empty_valid_table():
    result = clean_tickets(make_raw({"ticket_id": ""}, {"ticket_id": "-"}))
    assert result.clean.empty
    assert rules(result) == ["missing_ticket_id", "missing_ticket_id"]


def test_extra_raw_columns_and_non_default_index_are_handled():
    raw = make_raw({"ticket_id": "T-1"}, {"ticket_id": "T-2"}).assign(note="x")
    raw.index = [10, 20]
    clean = clean_tickets(raw).clean
    assert clean.index.tolist() == [0, 1]
    assert clean["source_row"].tolist() == [1, 2]
