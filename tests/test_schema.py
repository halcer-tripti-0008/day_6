"""Task A: structure is checked before any transformation; the processed table is checked after."""

from __future__ import annotations

import pandas as pd
import pytest

from conftest import make_raw
from ticket_wrangling.cleaning import clean_tickets
from ticket_wrangling.errors import InputFileError, SchemaError
from ticket_wrangling.loader import read_category_reference, read_raw_tickets
from ticket_wrangling.schema import CLEAN_COLUMNS, REQUIRED_COLUMNS, validate_clean_schema

HEADER = ",".join(REQUIRED_COLUMNS)
ROW = "T-1,billing,low,text,1,5,resolved"


def test_valid_file_loads_every_cell_as_text(write_csv):
    raw = read_raw_tickets(write_csv(f"{HEADER}\n{ROW}\n"))
    assert raw.schema.rows == 1
    assert raw.frame.loc[0, "customer_rating"] == "5"  # text, not the integer 5


def test_na_like_text_is_not_turned_into_nan_by_the_loader(write_csv):
    raw = read_raw_tickets(write_csv(f"{HEADER}\nT-1,billing,low,NA,null,,resolved\n"))
    assert raw.frame.loc[0, "description"] == "NA"
    assert raw.frame.loc[0, "resolution_time_hours"] == "null"
    assert raw.frame.loc[0, "customer_rating"] == ""


def test_missing_required_column_is_rejected_before_cleaning(write_csv):
    header = HEADER.replace(",status", "")
    with pytest.raises(SchemaError, match="Missing required column.*status"):
        read_raw_tickets(write_csv(f"{header}\nT-1,billing,low,text,1,5\n"))


def test_repeated_column_name_is_rejected(write_csv):
    # pandas alone would silently rename the second one to "status.1".
    with pytest.raises(SchemaError, match="Repeated column.*status"):
        read_raw_tickets(write_csv(f"{HEADER},status\n{ROW},open\n"))


def test_extra_columns_are_reported_and_not_carried_into_processed_data(write_csv):
    raw = read_raw_tickets(write_csv(f"{HEADER},agent_email\n{ROW},a@example.com\n"))
    assert raw.schema.extra_columns == ("agent_email",)
    assert "agent_email" not in clean_tickets(raw.frame).clean.columns


def test_header_only_file_gives_an_empty_but_valid_table(write_csv):
    raw = read_raw_tickets(write_csv(f"{HEADER}\n"))
    result = clean_tickets(raw.frame)
    assert result.raw_rows == 0
    assert result.clean.empty
    assert tuple(result.clean.columns) == CLEAN_COLUMNS


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "empty"),
        (b"   \n\n", "empty"),
        (f"{HEADER}\nT-1,caf\xe9\n".encode("latin-1"), "not UTF-8"),
        (f"{HEADER}\n{ROW},extra,fields\n".encode(), "line 2 has 9 fields"),
        (f"{HEADER}\nT-1,billing,low\n".encode(), "line 2 has 3 fields"),
        (f"{HEADER}\n{ROW}\nT-2,billing,low,a, b,1,5,open\n".encode(), "line 3 has 8 fields"),
        (f'{HEADER}\nT-1,billing,low,"unclosed,1,5,open\n'.encode(), "not a well-formed CSV"),
    ],
)
def test_unreadable_files_raise_input_file_error(tmp_path, content, message):
    path = tmp_path / "bad.csv"
    path.write_bytes(content)
    with pytest.raises(InputFileError, match=message):
        read_raw_tickets(path)


def test_extra_fields_are_not_silently_shifted_into_other_columns(write_csv):
    # Regression: pandas used the first two fields as an index and shifted the
    # rest one column right, so ticket_id became "low". See results/bug_field_shift.log.
    with pytest.raises(InputFileError):
        read_raw_tickets(write_csv(f"{HEADER}\n{ROW},extra,fields\n"))


def test_blank_lines_are_allowed(write_csv):
    assert read_raw_tickets(write_csv(f"{HEADER}\n\n{ROW}\n\n")).schema.rows == 1


def test_missing_file_raises_input_file_error(tmp_path):
    with pytest.raises(InputFileError, match="not found"):
        read_raw_tickets(tmp_path / "nope.csv")


def test_byte_order_mark_is_accepted(tmp_path):
    path = tmp_path / "bom.csv"
    path.write_bytes(f"{HEADER}\n{ROW}\n".encode("utf-8-sig"))
    assert list(read_raw_tickets(path).frame.columns) == list(REQUIRED_COLUMNS)


def test_raw_schema_rejects_frames_whose_types_pandas_already_guessed():
    from ticket_wrangling.schema import validate_raw_schema

    guessed = make_raw({}).assign(customer_rating=[5])  # int64, not text
    with pytest.raises(SchemaError, match="text"):
        validate_raw_schema(list(REQUIRED_COLUMNS), guessed)


# --- post-condition on processed data ---------------------------------------


def test_clean_output_passes_its_own_schema():
    validate_clean_schema(clean_tickets(make_raw({"ticket_id": "T-1"}, {"ticket_id": "T-2"})).clean)


@pytest.mark.parametrize(
    ("tamper", "message"),
    [
        (lambda df: df.assign(customer_rating=pd.array([7, 5], dtype="Int64")), "customer_rating"),
        (lambda df: df.assign(ticket_id=pd.array(["T-1", "T-1"], dtype="string")), "repeated"),
        (lambda df: df.assign(resolution_time_hours=[1.0, 2.0]), "dtype"),
        (lambda df: df.assign(category=pd.array(["billing", "sales"], dtype="string")), "allowed"),
        (lambda df: df.drop(columns="status"), "columns"),
    ],
)
def test_clean_schema_catches_broken_processed_data(tamper, message):
    clean = clean_tickets(make_raw({"ticket_id": "T-1"}, {"ticket_id": "T-2"})).clean
    with pytest.raises(SchemaError, match=message):
        validate_clean_schema(tamper(clean))


# --- reference table ---------------------------------------------------------


def test_reference_with_repeated_category_is_rejected(write_csv):
    path = write_csv("category,owner_team,sla_hours\nbilling,A,4\nBilling,B,6\n", "ref.csv")
    with pytest.raises(SchemaError, match="unique"):
        read_category_reference(path)


@pytest.mark.parametrize("sla", ["four", "0", "-1", ""])
def test_reference_sla_must_be_a_positive_number(write_csv, sla):
    path = write_csv(f"category,owner_team,sla_hours\nbilling,A,{sla}\n", "ref.csv")
    with pytest.raises(SchemaError, match="sla_hours"):
        read_category_reference(path)


# --- column-name normalisation (regression) ------------------------------------


def test_column_names_match_case_insensitively(write_csv):
    header = "Ticket_ID, Category ,PRIORITY,description,resolution_time_hours,customer_rating,Status"
    raw = read_raw_tickets(write_csv(f"{header}\n{ROW}\n"))
    assert list(raw.frame.columns) == list(REQUIRED_COLUMNS)
    assert clean_tickets(raw.frame).clean.loc[0, "ticket_id"] == "T-1"


def test_names_differing_only_in_case_count_as_repeated(write_csv):
    with pytest.raises(SchemaError, match="Repeated column.*status"):
        read_raw_tickets(write_csv(f"{HEADER},Status\n{ROW},open\n"))


def test_broken_processed_data_raises_processed_data_error():
    from ticket_wrangling.errors import ProcessedDataError

    clean = clean_tickets(make_raw({"ticket_id": "T-1"})).clean
    with pytest.raises(ProcessedDataError):
        validate_clean_schema(clean.drop(columns="status"))
