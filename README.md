# Ticket Data Wrangling: Day 06

*30-Day ML/DL Foundation to GenAI Engineering · Pandas data wrangling*

A repeatable **pandas** pipeline that turns a messy support-ticket export into a
clean, checked table, an issue log, a data-quality report, and summaries by
priority, status, category and rating.

- **Raw stays raw.** The input is read-only, checksummed, and never written to.
- **Nothing is guessed.** Missing values stay missing; invalid values are cleared *and* logged with their original text.
- **Same input, same bytes.** Reruns produce byte-identical output.

---

## Quick start

```bash
# 1. install (Python 3.10+, pandas 2.2+)
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 2. run the pipeline on the sample data
python -m ticket_wrangling

# 3. run the tests
python -m pytest
```

> **Windows note:** on this machine, Windows Application Control blocks pandas' DLLs
> (`DLL load failed … Application Control policy`). Run the project in WSL instead.
> The `uv` setup used here: `uv venv ~/.venvs/day6 && VIRTUAL_ENV=~/.venvs/day6 uv pip install -e ".[dev]"`.

### Command line

```bash
python -m ticket_wrangling \
    --input      data/raw/tickets_raw.csv \
    --reference  data/reference/categories.csv \
    --output-dir data/processed
```

| Exit code | Meaning |
|---|---|
| `0` | Success |
| `1` | Internal error: the processed data failed its own checks (a bug in the code, not the input) |
| `2` | The input can't be used (missing or empty file, bad encoding, malformed CSV, wrong columns, unsafe output folder). The message says why, with no traceback. |

---

## How it works

```
data/raw/tickets_raw.csv ─► read as text ─► Task A: schema check ─► Task B: clean (R1–R8) ─► post-condition check
                                                                              │
data/reference/categories.csv ───────────────────────── left join ────────────┤  Task C
                                                                              ▼
                                       data/processed/  (cleaned table, issue log, quality report, summaries)
```

| Step | Module | What it guarantees |
|---|---|---|
| **Load** | `loader.py` | UTF-8 (BOM ok). Every cell read as text, with pandas' NA guessing off. Every row has as many fields as the header. Column names are matched ignoring case and spaces. |
| **A · Schema** | `schema.py` | Before cleaning: required columns present, no repeated names. After cleaning: exact dtypes, allowed values, ranges, unique non-null `ticket_id`. |
| **B · Clean** | `cleaning.py` | Rules R1–R8 below. Input never modified. Every drop or rejection logged. |
| **Quality** | `quality.py` | Null counts before and after, uniqueness, range checks, and row accounting (`raw = kept + dropped`). |
| **C · Summaries** | `aggregation.py` | Priority / status / category / rating summaries, category × priority matrix, overview. |
| **Write** | `pipeline.py` | Refuses to write into an input folder. Each file is written under a temporary name and renamed into place. Raw checksum verified after the run. |

### Cleaning rules

| # | Rule | Result |
|---|---|---|
| R1 | Trim cells; blank, `NA`, `N/A`, `null`, `none`, `nan`, `-` mean missing | `<NA>` (not an issue) |
| R2 | Upper-case `ticket_id`; no ID → can't be tracked | row dropped · logged |
| R3 | Lower-case labels; `tech`→`technical`, `acct`→`account`; `In Progress`→`in_progress` | normalised |
| R4 | Exact duplicate record (after R1–R3) | later copies dropped · logged |
| R5 | Same ID, different content | first kept, rest dropped · logged |
| R6 | Category / priority / status not allowed | `<NA>` · logged with raw value |
| R7 | Number unparseable (`bad`, `1,5`), infinite, out of range, rating not whole | `<NA>` · logged with raw value |
| R8 | `is_resolved` from status (`resolved`, `closed`) | missing status → `<NA>`, not `False` |

The reasons behind each rule, and a record-by-record walk through the sample,
are in **[docs/CLEANING_RULES.md](docs/CLEANING_RULES.md)**.

### Summary conventions
- A missing label gets its own `(missing)` row. Allowed labels with no tickets show `0`.
- Averages skip `<NA>`, and the count used is shown next to each one (`timed_tickets`, `rated_tickets`).
- `resolution_rate_pct` = resolved ÷ tickets with a *known* status.
- The category join uses `validate="many_to_one"` and checks that the row count is unchanged. Unmapped categories are kept.
- Values are rounded to 2 decimals only when written to files.

---

## Outputs (`data/processed/`)

| File | Contents |
|---|---|
| `cleaned_tickets.csv` | Processed table, with `source_row` linking each row back to the raw file |
| `cleaning_issues.csv` | One row per dropped record or rejected value: record, ticket, column, rule, raw value, action |
| `quality_report.json` | Row accounting, per-column null and unique counts, named pass/fail checks |
| `summaries/*.csv` | `priority`, `status`, `category`, `rating`, `category_by_priority` |
| `report.md` | All of the above as one readable report |
| `run_manifest.json` | Input and reference SHA-256, rules version, pandas version, row counts (no timestamps, no absolute paths) |

### Sample result

32 raw records → **29 processed** (1 with no ID, 1 exact duplicate, 1 conflicting
duplicate dropped), and 8 values rejected. Full report:
[data/processed/report.md](data/processed/report.md).

| Priority | Tickets | Resolution rate | Avg hours (n) | Avg rating (n) |
|---|---|---|---|---|
| low | 9 | 88.89% | 2.88 (8) | 4.25 (8) |
| medium | 11 | 70.00% | 4.62 (8) | 3.88 (8) |
| high | 7 | 42.86% | 6.10 (5) | 3.86 (7) |
| (missing) | 2 | 0.00% | 6.00 (2) | 3.00 (2) |

---

## Testing

```bash
python -m pytest                     # 132 tests
python -m pytest --cov               # 97% line+branch coverage
ruff check src tests study && ruff format --check src tests study
bash scripts/collect_results.sh      # regenerate results/ and data/processed/
                                     # (set PY_MIN=<python with pandas 2.2> to also test the minimum version)
```

Warnings count as errors (`filterwarnings = ["error"]`), so a pandas
`SettingWithCopyWarning` or `FutureWarning` fails the suite.

| Test file | Covers |
|---|---|
| `test_schema.py` | Missing, repeated or differently-cased columns; empty, header-only, blank-line, BOM and non-UTF-8 files; wrong field counts; unclosed quotes; post-condition violations; reference table checks |
| `test_cleaning.py` | Each rule R1–R8; missing tokens; `1e1`, `1,5`, `inf`, `-0`, `4.0`, `4.5`, `0`, `6`; case and whitespace duplicates; raw input unchanged; deterministic output |
| `test_aggregation.py` | A 5-row example checked by hand; empty and missing groups; join row count and duplicate keys; every summary accounts for every ticket; zero-row table |
| `test_pipeline.py` | Golden numbers for the sample (worked out by hand); byte-identical reruns; raw and reference folders protected; no temporary files left; raw change detected; CLI exit codes |

**Verified on** pandas 3.1.2 and pandas 2.2.3 (Python 3.12, WSL Ubuntu): 132 passed on each.
Evidence is in [`results/`](results/).

### Bugs found and fixed

| Bug | Root cause → fix |
|---|---|
| A row with extra fields was silently shifted one column right (`ticket_id` became `"low"`) | `pd.read_csv` treats extra leading fields as an index → the loader now checks every row's field count with the `csv` module ([log](results/bug_field_shift.log)) |
| Pipeline crashed on pandas 2.2 when every row was dropped | `pd.crosstab` returns duplicate labels for empty categoricals on 2.2 → replaced with `groupby(observed=False).size().unstack()` |
| A bug in the cleaning code was reported as "bad input" (exit 2) | Post-condition raised the generic `SchemaError` → new `ProcessedDataError`, exit 1 |
| Manifest checksum came from a second read of the file | Could describe different bytes than those parsed → the checksum is now taken from the parsed bytes |
| Output could be written into the reference folder; a crash could leave half-written files | Guard covers every input folder; writes are temp file + `os.replace` |
| `Ticket_ID` / `Status ` headers were rejected | Column names are now matched ignoring case and spaces (repeated names are still rejected after normalising) |

---

## Project layout

```
data/
  raw/tickets_raw.csv           messy sample export (never written by code)
  reference/categories.csv      category → owner team, SLA hours
  processed/                    pipeline output (regenerated on every run)
src/ticket_wrangling/           loader · schema · cleaning · quality · aggregation · pipeline · cli · errors
tests/                          test_schema · test_cleaning · test_aggregation · test_pipeline
study/pandas_study.py           study experiments: loc/iloc, to_numeric, duplicates, joins, reshaping
docs/CLEANING_RULES.md          rules, reasons, worked example
results/                        test, coverage, lint and pipeline logs; bug log; study output
scripts/collect_results.sh      regenerate results/
DAILY_REPORT.md · VIVA_ANSWERS.md
```

## Assumptions

- The input is UTF-8 CSV with a header row. Ticket IDs are case-insensitive.
- File order is the only reliable tie-breaker for duplicates, because there is no "last updated" column.
- Allowed values (categories, priorities, statuses, rating 1–5 whole, hours ≥ 0) are defined in `schema.py`. A new category must be added there **and** in `categories.csv`.
- "Resolved" means status `resolved` or `closed`.

## Limitations

- The whole file is loaded into memory. Very large exports would need chunked reading and a duplicate check that works across chunks.
- Duplicates are resolved by file order, not business logic. Conflicts are logged for review.
- Unknown categories are rejected, not fuzzy-matched. Only the listed aliases are mapped.
- No checks across columns (for example, a `resolved` ticket without a resolution time is accepted).
- `source_row` is the record number among data rows (header and blank lines not counted). It differs from the file line number when there are blank lines or multi-line quoted fields.
- Output is byte-identical for the same input **and pandas version**. The manifest records the version.
