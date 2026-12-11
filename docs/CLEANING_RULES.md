# Cleaning rules and assumptions

This document is the contract for `src/ticket_wrangling/cleaning.py`. If a rule
changes, change it here, bump `RULES_VERSION` in `pipeline.py`, and update the
golden numbers in `tests/test_pipeline.py`.

## Principles

1. **Raw data is read-only.** The raw file is only ever opened for reading,
   every cell is read as text, and pandas' own NA guessing is switched off. The
   pipeline compares the SHA-256 of the parsed bytes with the file after the
   run, and refuses to write inside the raw or reference folder.
2. **Missing values are kept, not imputed.** A blank or rejected value becomes
   `<NA>` and stays `<NA>` in the processed table. No means, medians, zeros or
   "unknown" strings are filled in. Summaries show missing values as their own
   `(missing)` group, and every average shows how many values it is based on.
3. **Missing and invalid are different things.** A blank cell is *missing* and
   is only counted. A value that is present but fails a rule (`"bad"`, `-2`,
   `"urgent"`) is *invalid*: it is set to missing **and** logged with its
   original text in `cleaning_issues.csv`.
4. **No guessing.** Only listed aliases are mapped. Anything else outside the
   allowed values is rejected. For example, `"1,5"` is rejected rather than
   read as 1.5 or 15.
5. **Every change is traceable.** Each processed row keeps `source_row` (its
   record number in the raw file), and each dropped row or rejected value has
   one row in the issue log.

## Schema (Task A)

The raw file must have these columns. Extra columns are allowed, reported, and
not carried into the processed data.

| Column | Processed dtype | Allowed / range | Missing allowed? |
|---|---|---|---|
| `source_row` (added) | `Int64` | >= 1, unique | no |
| `ticket_id` | `string` | unique | no (row dropped) |
| `category` | `string` | account, billing, shipping, technical | yes |
| `priority` | ordered `category` | low < medium < high | yes |
| `description` | `string` | free text | yes |
| `resolution_time_hours` | `Float64` | finite, >= 0 | yes |
| `customer_rating` | `Int64` | 1, 2, 3, 4, 5 | yes |
| `status` | `string` | open, in_progress, pending, resolved, closed | yes |
| `is_resolved` (derived) | `boolean` | | yes, when status is missing |

Checked **before** transformation (`validate_raw_schema`, plus the loader):
file exists and is not empty, UTF-8 (a BOM is accepted), well-formed CSV,
**every row has as many fields as the header**, no repeated column names, all
required columns present, cells read as text. Column names are matched
ignoring case and surrounding spaces (`Ticket_ID ` = `ticket_id`); the
repeated-name check runs after that normalisation.

Checked **after** cleaning (`validate_clean_schema`), as a post-condition:
exact column order, exact dtypes, allowed sets, ranges, non-null and unique
`ticket_id`. If this fails, the cleaning code has a bug.

Nullable dtypes (`Int64`, `Float64`, `boolean`, `string`) are used so that a
missing rating stays `<NA>`. With plain NumPy dtypes it would turn the column
into `float64`, and a missing boolean would have to become `False`.

## Rules (Task B), in the order they run

| # | Rule | Action | Issue logged |
|---|---|---|---|
| R1 | Trim every cell. Empty, whitespace-only and the tokens `na`, `n/a`, `null`, `none`, `nan`, `-` (any case) mean missing. | becomes `<NA>` | no (it is missing, not invalid) |
| R2 | Upper-case `ticket_id`. No ID means the ticket cannot be tracked or de-duplicated. | **row dropped** | `missing_ticket_id` |
| R3 | Lower-case labels. Category aliases `tech`→`technical`, `acct`→`account`. Status: spaces and hyphens become `_` (`In Progress`→`in_progress`). | normalised | no |
| R4 | Exact duplicate: all seven columns equal after R1–R3. | later copies **dropped** | `exact_duplicate` |
| R5 | Conflicting duplicate: same `ticket_id`, different content. | later rows **dropped**, first kept | `conflicting_duplicate` (names the record kept) |
| R6 | `category` / `priority` / `status` outside the allowed set. | set to `<NA>` | `invalid_category` / `invalid_priority` / `invalid_status` + raw value |
| R7 | Numbers. Not parseable, `inf`, below 0 hours, rating outside 1–5, or a rating that is not a whole number. `4.0` is accepted as 4; `-0` is stored as 0. | set to `<NA>` | `invalid_number`, `non_finite_number`, `out_of_range`, `not_whole_number` + raw value |
| R8 | `is_resolved` = status in {resolved, closed}. Missing status gives `<NA>`, not `False`. | derived | no |

### Why these choices

- **Drop rows without an ID** instead of inventing one: an invented ID cannot
  be joined to anything and would hide the fact that the export is broken.
- **Keep the first duplicate.** The export has no "last updated" column, so file
  order is the only reproducible tie-breaker. The dropped rows stay in the
  issue log for someone to review.
- **Duplicate detection runs after normalisation (R3)**, so `t-1` / `T-1 ` and
  `Resolved` / `resolved` count as the same record.
- **Rejected values become missing instead of being clipped.** A rating of 6
  is not "really a 5". We don't know what was meant.
- **Ratings must be whole numbers.** The survey scale is 1–5 in steps of 1, so
  4.5 points to a data-entry or export problem.

### When imputing *would* be justified (not done here)

Imputation belongs to the modelling step, not to cleaning. It needs a stated
reason, such as "resolution time is missing at random within a category", and
should be done on training data only, with an indicator column. This pipeline
produces the honest table that such a step would start from.

## Summaries (Task C)

- Missing labels appear as a `(missing)` row when they have tickets. Allowed
  labels with no tickets still appear, with `tickets = 0`.
- Averages skip `<NA>`. `timed_tickets` and `rated_tickets` give the
  denominators.
- `resolution_rate_pct` = resolved ÷ tickets with a known status.
- The category summary uses a left join with `data/reference/categories.csv`
  (`validate="many_to_one"`, row count checked). A ticket with no category, or
  with a category missing from the reference, is kept with an empty owner team.
- `sla_breaches` counts tickets whose `resolution_time_hours` is greater than
  the category's `sla_hours`. `sla_checked` counts tickets where both values
  are known.
- Values are rounded to 2 decimals only when written to files.

## Worked example: data/raw/tickets_raw.csv

32 raw records → 29 processed (3 dropped). Every number below is asserted in
`tests/test_pipeline.py`.

| Record | Raw value | Rule | Result |
|---|---|---|---|
| 3 | `Account`, `Low`, `Resolved` | R3 | account, low, resolved |
| 4 | `tech`, `HIGH` | R3 | technical, high |
| 7 | hours `bad` | R7 `invalid_number` | hours `<NA>` |
| 9 | ` billing ` | R1 | billing |
| 11 | `In Progress` | R3 | in_progress |
| 12, 18 | rating blank | R1 | rating `<NA>` (missing, not an issue) |
| 14 | priority `urgent` | R6 | priority `<NA>` |
| 15 | rating `4.0` | R7 | 4 |
| 16 | hours `-2` | R7 `out_of_range` | `<NA>` |
| 17 | rating `6` | R7 `out_of_range` | `<NA>` |
| 21 | category and priority blank | R1 | both `<NA>`, counted as `(missing)` |
| 22 | no ticket ID | R2 | dropped |
| 23 | `T-002` again, different content | R5 | dropped, first seen at record 2 |
| 24 | description and status blank | R1 | kept as `<NA>`; `is_resolved` `<NA>` |
| 26 | `T-024` exact copy of record 25 | R4 | dropped |
| 27 | `t-025`, `marketing` | R2, R6 | T-025, category `<NA>` |
| 28 | hours `1,5` | R7 `invalid_number` | `<NA>` |
| 29 | hours `inf` | R7 `non_finite_number` | `<NA>` |
| 30 | rating `4.5` | R7 `not_whole_number` | `<NA>` |
| 31 | hours `N/A` | R1 | `<NA>` (missing token) |
| 32 | hours blank, `in-progress` | R1, R3 | `<NA>`, in_progress |

Results: priority low 9 / medium 11 / high 7 / (missing) 2. Status:
resolved 14, closed 4, open 6, in_progress 2, pending 2, (missing) 1. Average
rating 98 / 25 = 3.92. Average resolution time 102.5 / 23 = 4.46 h, median 3.5 h.
