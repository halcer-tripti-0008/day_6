"""Regression tests on the committed sample, the data-quality report, and raw/processed separation.

The expected numbers below were worked out by hand from data/raw/tickets_raw.csv
(see docs/CLEANING_RULES.md, "Worked example"). If a code change moves any of
them, either the change is a bug or the rules changed and the doc must change too.
"""

from __future__ import annotations

import json
import shutil

import pandas as pd
import pytest

from conftest import SAMPLE_RAW, SAMPLE_REFERENCE
from ticket_wrangling.cli import main
from ticket_wrangling.errors import RawDataProtectionError
from ticket_wrangling.loader import sha256_of
from ticket_wrangling.pipeline import run_pipeline


@pytest.fixture(scope="module")
def sample_run(tmp_path_factory):
    return run_pipeline(SAMPLE_RAW, SAMPLE_REFERENCE, tmp_path_factory.mktemp("processed"))


# --- golden numbers --------------------------------------------------------------


def test_row_accounting(sample_run):
    assert sample_run.quality["rows"] == {
        "raw": 32,
        "processed": 29,
        "dropped": {"missing_ticket_id": 1, "exact_duplicate": 1, "conflicting_duplicate": 1},
    }


def test_issue_counts_by_rule(sample_run):
    assert sample_run.quality["issues_by_rule"] == {
        "conflicting_duplicate": 1,  # T-002 second copy
        "exact_duplicate": 1,  # T-024 second copy
        "invalid_category": 1,  # marketing
        "invalid_number": 2,  # "bad", "1,5"
        "invalid_priority": 1,  # urgent
        "missing_ticket_id": 1,
        "non_finite_number": 1,  # inf
        "not_whole_number": 1,  # rating 4.5
        "out_of_range": 2,  # hours -2, rating 6
    }


def test_priority_summary(sample_run):
    summary = sample_run.summaries["priority"].set_index("priority")
    assert summary["tickets"].to_dict() == {"low": 9, "medium": 11, "high": 7, "(missing)": 2}
    assert summary.loc["low", "resolved"] == 8
    assert summary.loc["low", "avg_resolution_hours"] == pytest.approx(23 / 8)
    assert summary.loc["high", "avg_rating"] == pytest.approx(27 / 7)


def test_status_summary(sample_run):
    summary = sample_run.summaries["status"].set_index("status")
    assert summary["tickets"].to_dict() == {
        "open": 6,
        "in_progress": 2,
        "pending": 2,
        "resolved": 14,
        "closed": 4,
        "(missing)": 1,
    }


def test_category_summary(sample_run):
    s = sample_run.summaries["category"].set_index("category")
    assert s["tickets"].to_dict() == {
        "account": 6,
        "billing": 7,
        "shipping": 6,
        "technical": 8,
        "(missing)": 2,
    }
    assert s.loc["billing", "resolution_rate_pct"] == pytest.approx(500 / 7)
    assert s.loc["billing", "avg_resolution_hours"] == pytest.approx(3.4)
    assert s.loc["technical", "avg_rating"] == pytest.approx(3.5)
    assert s.loc["shipping", "avg_resolution_hours"] == pytest.approx(32.5 / 6)
    assert s["sla_breaches"].to_dict() == {
        "account": 1,
        "billing": 1,
        "shipping": 1,
        "technical": 2,
        "(missing)": 0,
    }


def test_rating_summary(sample_run):
    s = sample_run.summaries["rating"].set_index("rating")
    assert s["tickets"].to_dict() == {"1": 0, "2": 2, "3": 5, "4": 11, "5": 7, "(missing)": 4}


def test_overview(sample_run):
    o = sample_run.overview
    assert (o["tickets"], o["resolved"], o["unresolved"], o["unknown_status"]) == (29, 18, 10, 1)
    assert o["avg_rating"] == pytest.approx(98 / 25)
    assert o["avg_resolution_hours"] == pytest.approx(102.5 / 23)
    assert o["median_resolution_hours"] == pytest.approx(3.5)


# --- data-quality report ---------------------------------------------------------


def test_quality_columns(sample_run):
    cols = sample_run.quality["columns"]
    assert cols["ticket_id"]["raw_missing"] == 1
    assert cols["customer_rating"] == {
        "raw_missing": 2,
        "invalid_set_to_missing": 2,
        "processed_missing": 4,
        "raw_unique": 8,
        "processed_unique": 4,
        "processed_dtype": "Int64",
    }
    # blank and "N/A" (2) + rejected "bad", "1,5", "inf", "-2" (4) = 6 missing after cleaning
    assert cols["resolution_time_hours"]["processed_missing"] == 6


def test_quality_checks(sample_run):
    checks = {c["check"]: c["passed"] for c in sample_run.quality["checks"]}
    assert checks["raw: ticket_id unique"] is False  # the raw export has repeats...
    assert checks["processed: ticket_id non-null and unique"] is True  # ...the processed table does not
    assert sample_run.quality["processed_checks_passed"] is True


# --- raw vs processed, reproducibility ----------------------------------------------


def test_raw_file_is_unchanged_by_a_run(tmp_path):
    before = sha256_of(SAMPLE_RAW)
    run_pipeline(SAMPLE_RAW, SAMPLE_REFERENCE, tmp_path / "out")
    assert sha256_of(SAMPLE_RAW) == before


def test_two_runs_produce_byte_identical_outputs(tmp_path):
    first = run_pipeline(SAMPLE_RAW, SAMPLE_REFERENCE, tmp_path / "a")
    second = run_pipeline(SAMPLE_RAW, SAMPLE_REFERENCE, tmp_path / "b")
    assert len(first.written) == len(second.written) == 10
    for a, b in zip(first.written, second.written, strict=True):
        assert a.read_bytes() == b.read_bytes(), a.name


def test_output_inside_raw_folder_is_refused(tmp_path):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    raw_copy = shutil.copy(SAMPLE_RAW, raw_dir / "tickets.csv")
    for target in (raw_dir, raw_dir / "processed"):
        with pytest.raises(RawDataProtectionError):
            run_pipeline(raw_copy, SAMPLE_REFERENCE, target)
    assert sorted(p.name for p in raw_dir.iterdir()) == ["tickets.csv"]


def test_processed_csv_reloads_with_the_same_values(tmp_path):
    run = run_pipeline(SAMPLE_RAW, SAMPLE_REFERENCE, tmp_path)
    reloaded = pd.read_csv(tmp_path / "cleaned_tickets.csv", dtype={"customer_rating": "Int64"})
    assert len(reloaded) == len(run.cleaning.clean)
    assert reloaded["customer_rating"].isna().sum() == 4  # missing stays empty, not 0
    assert reloaded["ticket_id"].tolist() == run.cleaning.clean["ticket_id"].tolist()


def test_manifest_has_no_absolute_paths(tmp_path):
    run_pipeline(SAMPLE_RAW, SAMPLE_REFERENCE, tmp_path)
    manifest = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["input_file"] == "tickets_raw.csv"
    assert manifest["input_sha256"] == sha256_of(SAMPLE_RAW)
    assert str(tmp_path) not in (tmp_path / "run_manifest.json").read_text(encoding="utf-8")


# --- CLI -----------------------------------------------------------------------------


def test_cli_success(tmp_path, capsys):
    code = main(
        ["--input", str(SAMPLE_RAW), "--reference", str(SAMPLE_REFERENCE), "--output-dir", str(tmp_path)]
    )
    assert code == 0
    assert "processed rows: 29" in capsys.readouterr().out


def test_cli_reports_bad_input_without_a_traceback(tmp_path, capsys):
    (tmp_path / "in").mkdir()
    bad = tmp_path / "in" / "bad.csv"  # own folder: output may not sit inside the input's folder
    bad.write_text("ticket_id,status\nT-1,open\n", encoding="utf-8")
    code = main(
        ["--input", str(bad), "--reference", str(SAMPLE_REFERENCE), "--output-dir", str(tmp_path / "o")]
    )
    assert code == 2
    assert "Missing required column" in capsys.readouterr().err


# --- fixes from the review (regression) -------------------------------------------


def test_output_inside_reference_folder_is_refused(tmp_path):
    ref_dir = tmp_path / "reference"
    ref_dir.mkdir()
    ref_copy = shutil.copy(SAMPLE_REFERENCE, ref_dir / "categories.csv")
    with pytest.raises(RawDataProtectionError, match="categories.csv"):
        run_pipeline(SAMPLE_RAW, ref_copy, ref_dir / "out")


def test_no_temporary_files_are_left_behind(tmp_path):
    run_pipeline(SAMPLE_RAW, SAMPLE_REFERENCE, tmp_path)
    assert not list(tmp_path.rglob("*.tmp"))


def test_raw_file_changing_during_the_run_is_detected(tmp_path, monkeypatch):
    import ticket_wrangling.pipeline as pipeline

    monkeypatch.setattr(pipeline, "sha256_of", lambda path: "0" * 64)  # "file changed"
    with pytest.raises(RawDataProtectionError, match="changed during the run"):
        run_pipeline(SAMPLE_RAW, SAMPLE_REFERENCE, tmp_path)


def test_cli_reports_a_processing_bug_with_exit_code_1(tmp_path, capsys, monkeypatch):
    import ticket_wrangling.cli as cli
    from ticket_wrangling.errors import ProcessedDataError

    def broken(*_args):
        raise ProcessedDataError("Processed data breaks the schema: customer_rating: values above 5")

    monkeypatch.setattr(cli, "run_pipeline", broken)
    assert cli.main(["--output-dir", str(tmp_path)]) == 1
    assert "internal error" in capsys.readouterr().err
