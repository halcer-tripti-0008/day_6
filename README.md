# Day 06: Pandas data wrangling for support tickets

*30-Day ML/DL Foundation to GenAI Engineering, Day 6*

This upgrades the ticket processor from Days 1–4 into a repeatable **pandas**
pipeline. It reads a messy ticket export, checks its structure, cleans it with
documented rules, checks the result, and writes summaries by priority, status,
category and rating. The raw file is never modified, and the same input always
produces byte-identical output.

```
data/raw/tickets_raw.csv ──► load as text ──► schema check ──► clean (R1–R8) ──► post-condition check
   (read-only)                                                    │
data/reference/categories.csv ──────────────────── left join ─────┤
                                                                  ▼
                       data/processed/  cleaned_tickets.csv, cleaning_issues.csv,
                                        quality_report.json, report.md,
                                        summaries/{priority,status,category,rating,category_by_priority}.csv,
                                        run_manifest.json
```

## Acceptance criteria and where each one is met

| Criterion | Evidence |
|---|---|
| Cleaning steps are reproducible and documented | Rules R1–R8 in [docs/CLEANING_RULES.md](docs/CLEANING_RULES.md) and in the `cleaning.py` docstring. `test_two_runs_produce_byte_identical_outputs` and `test_same_input_gives_identical_output` |
| Missing values are not silently replaced | Missing stays `<NA>` (nullable dtypes). Rejected values are logged with their raw text in `cleaning_issues.csv`. Tests: `test_missing_values_are_not_filled_in`, `test_rejected_values_become_missing_not_a_default`, `test_processed_csv_reloads_with_the_same_values` |
| Aggregations are correct and testable | Pure functions in `aggregation.py`, tested on a 5-row example checked by hand and on the 32-row sample (golden numbers worked out by hand). `test_every_summary_accounts_for_every_ticket` |
| Raw and processed data are distinct | `data/raw/` vs `data/processed/`. SHA-256 compared before and after every run. Writing inside the raw folder is refused. Tests: `test_raw_file_is_unchanged_by_a_run`, `test_output_inside_raw_folder_is_refused`, `test_raw_input_is_not_modified` |
| Tests cover edge cases | 124 tests: empty, header-only and blank-line files; BOM; non-UTF-8; wrong field counts; repeated or missing columns; missing tokens; `1,5`, `1e1`, `inf`, `-0`, `4.0`, `4.5`; case and whitespace duplicates; empty groups; zero-row summaries; duplicate join keys |

## Setup

pandas needs compiled extensions. **On this Windows machine, Windows
Application Control blocks the pandas DLLs**, so the project was built and
tested in WSL (Ubuntu). Any normal Python 3.10+ environment works.

**WSL / Linux / macOS**
```bash
cd /mnt/d/day_6_task                     # or wherever the project is
python3 -m venv .venv && source .venv/bin/activate   # or: uv venv && source .venv/bin/activate
pip install -e ".[dev]"
```

**Windows (where Application Control allows it)**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Run

```bash
python -m ticket_wrangling                       # defaults below
python -m ticket_wrangling --input data/raw/tickets_raw.csv \
                           --reference data/reference/categories.csv \
                           --output-dir data/processed
```

Exit codes: `0` success; `1` a processed-data check failed (a bug); `2` the input
could not be used. The message says why, with no traceback.

## Test

```bash
python -m pytest                 # 124 tests
python -m pytest --cov           # coverage (97%)
ruff check src tests study && ruff format --check src tests study
bash scripts/collect_results.sh  # regenerate results/ and data/processed/ in one go
```

Warnings are treated as errors (`filterwarnings = ["error"]`), so a pandas
`SettingWithCopyWarning` or `FutureWarning` fails the suite.

## Project layout

```
data/raw/tickets_raw.csv          raw export (never written by code)
data/reference/categories.csv     category -> owner team, SLA hours (join table)
data/processed/                   pipeline output (regenerated on every run)
src/ticket_wrangling/
  schema.py        Task A: column specs, validate_raw_schema, validate_clean_schema
  loader.py        read raw as text; encoding, field-count and reference checks
  cleaning.py      Task B: rules R1–R8, issue log
  quality.py       data-quality summary: nulls, uniqueness, ranges, row accounting
  aggregation.py   Task C: priority/status/category/rating summaries, join, crosstab
  pipeline.py      orchestration, raw-data protection, writers, markdown report
  cli.py           command line
tests/             Task D: test_schema, test_cleaning, test_aggregation, test_pipeline
study/pandas_study.py   study-session experiments (loc/iloc, to_numeric, joins…)
docs/CLEANING_RULES.md  rules, assumptions, worked example
results/           test output, coverage, lint, pipeline run log, bug log, study output
```

## Sample results (data/raw/tickets_raw.csv)

32 raw records → **29 processed**: 1 without an ID, 1 exact duplicate and 1
conflicting duplicate dropped. 8 values rejected and set to missing. The full
report is in [data/processed/report.md](data/processed/report.md).

| Priority | Tickets | Resolution rate | Avg hours (n) | Avg rating (n) |
|---|---|---|---|---|
| low | 9 | 88.89% | 2.88 (8) | 4.25 (8) |
| medium | 11 | 70.00% | 4.62 (8) | 3.88 (8) |
| high | 7 | 42.86% | 6.10 (5) | 3.86 (7) |
| (missing) | 2 | 0.00% | 6.00 (2) | 3.00 (2) |

## Assumptions

- The raw export is UTF-8 CSV with a header row. Column names match exactly
  (after trimming). Ticket IDs are case-insensitive.
- File order is the only reliable tie-breaker for duplicates (there is no
  "last updated" column), so the first record wins.
- The allowed categories, statuses, aliases and missing tokens are the ones in
  `schema.py` / `cleaning.py`. A new category must be added there and in
  `data/reference/categories.csv`.
- A rating is a whole number from 1 to 5. Resolution time is hours, >= 0, with
  no upper limit.
- "Resolved" means status `resolved` or `closed`.

## Limitations

- The whole file is loaded into memory. That's fine for exports up to a few
  hundred thousand rows; larger ones would need `chunksize` and a duplicate
  check that works across chunks.
- Duplicates are resolved by file order, not by business logic (newest update,
  most complete row). Conflicts are logged for a human to review.
- Unknown categories are rejected, not mapped. A misspelling not in
  `CATEGORY_ALIASES` becomes missing.
- No check across columns (for example, a `resolved` ticket with no
  resolution time is accepted).
- `description` is free text and is not validated. Descriptions are never
  copied into the issue log.
- Output files are byte-identical for the same input **and the same pandas
  version**. The manifest records the pandas version for this reason.
- Built and tested on pandas 3.1.2 / Python 3.12 (WSL Ubuntu, aarch64).
  `pyproject.toml` allows pandas >= 2.2, but 2.x was not tested here.
