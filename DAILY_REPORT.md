# Day 06 Daily Report: Pandas Data Wrangling

**Program:** 30-Day ML/DL Foundation to GenAI Engineering
**Date:** 2026-12-11
**Project:** Ticket data wrangling pipeline (`day6-ticket-wrangling`)

> Draft. The facts (what was built, test numbers, the bug) are filled in. The
> sections marked ✍️ are about your own understanding: rewrite them in your own
> words before you submit.

## Topics learned
- Series and DataFrames: dtypes, `loc` vs `iloc`, boolean filtering, sorting, `.copy()`.
- Cleaning: reading raw data as text, missing-value tokens, `to_numeric` pitfalls, nullable dtypes (`Int64`, `Float64`, `boolean`, `string`), ordered categoricals, duplicates.
- Aggregation and joins: `groupby` with `observed=False` / missing groups, `merge(validate=...)`, `crosstab`, `melt`.
- Data quality: schema checks before and after transformation, range and uniqueness checks, null counts, row accounting.

## What I can explain without notes ✍️
- _e.g. why missing and invalid values are handled differently_
- _e.g. why the join uses `validate="many_to_one"`_
- _e.g. how the pipeline proves the raw file is unchanged_

## Implementation completed
| Task | Done |
|---|---|
| A: Schema and types | `schema.py`: column specs with dtype, allowed values, ranges and uniqueness. `validate_raw_schema` runs before any transformation (columns, repeated names, text dtypes); the loader also checks encoding and field counts. `validate_clean_schema` is a post-condition on the output. |
| B: Cleaning rules | `cleaning.py`: rules R1–R8, documented in `docs/CLEANING_RULES.md`. Missing values are never imputed. Every dropped row and rejected value is logged with its raw text. Raw input is never modified (copy + SHA-256 check + output-folder guard). |
| C: Aggregation report | Priority, status, category (joined with an owner/SLA reference table) and rating summaries, a category × priority matrix, and an overview. Written as CSV, JSON and a markdown report. |
| D: Regression tests | 132 tests: unit tests for each rule and edge case, hand-checked aggregation examples, golden numbers on the sample file, reproducibility (byte-identical reruns), raw-data protection, CLI. |

## Tests and experiment results
- `pytest`: **132 passed** on pandas 3.1.2 (`results/test_results.txt`) and on pandas 2.2.3, the minimum supported version (`results/test_results_min_pandas.txt`).
- Coverage **97%** (see `results/coverage.txt`). `ruff check` and `ruff format --check` clean (see `results/ruff.txt`).
- Pipeline on the sample: 32 raw → 29 processed, 11 issues logged, all processed-data checks passed. Raw SHA-256 identical before and after. Writing into `data/raw/` refused with exit code 2 (see `results/pipeline_run.log`).
- Study experiments: `results/study_output.txt`.

## One bug or challenge and its root cause
**Symptom:** the test expecting a row with 9 fields (header has 7) to be
rejected failed with `DID NOT RAISE InputFileError`.

**Root cause:** when the first data row has more fields than the header,
`pd.read_csv` treats the extra leading fields as an index and shifts every
value right, with no error or warning. `ticket_id` became `"low"` and `status`
became `"fields"`. The frame still had all 7 required columns, so the schema
check passed. Short rows were silently padded with blanks.

**Fix:** the loader now counts fields per row with the `csv` module before
pandas parses the file, and rejects any mismatch with the line number. I added
regression tests for extra fields, missing fields, a bad row later in the file,
and an unclosed quote, then reran the suite (all passed). The reproduction is in
`results/bug_field_shift.log`.

**Second bug, found in review:** the suite passed on pandas 3.1.2, but
`pyproject.toml` claimed `pandas>=2.2`. On pandas 2.2.3, one test failed with
`ValueError: cannot reindex on an axis with duplicate labels`. Root cause:
`pd.crosstab` on an empty table returns duplicate labels on 2.2, so a file where
every row is dropped would have crashed the pipeline. I replaced it with
`groupby(observed=False).size().unstack()`, added a regression test, and now
both versions pass. The review also fixed the exit code for internal errors,
took the manifest checksum from the parsed bytes, protected the reference
folder, made writes atomic, and made column-name matching case-insensitive
(see the README, "Bugs found and fixed").

## One design decision and why
**Read every raw cell as text, with pandas' NA detection off.** By default
`read_csv` turns `"NA"`, `"null"` and `""` into NaN and guesses numeric dtypes.
After that you cannot tell a blank rating from an invalid one, or report the
original value. Reading as text moves those decisions into documented cleaning
rules (R1, R7), and the issue log can show exactly what was in the file.

## Blocker and what I tried
pandas would not import on Windows: `DLL load failed ... An Application Control
policy has blocked this file`. I tried several numpy and pandas versions.
numpy 2.3.5 loaded, but every pandas 3.x wheel for Windows ARM64 was blocked.
I switched to WSL Ubuntu. Its Python had no `venv`/`pip` and `sudo` needed a
password, so I installed `uv` in the user's home directory and created the
environment with it. Everything was then built and tested under WSL
(pandas 3.1.2, Python 3.12).

## Tomorrow's plan ✍️
- _your plan_
