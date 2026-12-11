# Day 06 technical viva: study notes

The viva is answered without notes. These are revision notes, and each point
links to an experiment you can rerun (`python study/pandas_study.py`, output in
`results/study_output.txt`) or a test in this project.

## 1. When should a missing value be imputed versus retained?

**Keep it missing** by default, and always in the cleaning step. A blank tells
you something: nobody rated the ticket, or the time wasn't recorded. Filling it
in hides that and makes the averages look more certain than they are. Keep it,
count it, and report averages with their denominators (`rated_tickets`,
`timed_tickets`).

**Impute only when all of these hold:**
- the analysis or model cannot handle missing values;
- you have a reason to believe the fill is close to the truth, such as values
  missing at random within a group;
- you fit the imputation on training data only, so test data does not leak into it;
- you add an indicator column (`rating_was_missing`) so the information isn't lost;
- you document it.

Never impute an identifier: a ticket with no ID is dropped. Never impute a
value that was *invalid* rather than missing (a rating of 6) without first
asking what went wrong.

In this project: `test_missing_values_are_not_filled_in`, and the "When
imputing would be justified" section in docs/CLEANING_RULES.md.

## 2. What is the difference between `loc` and `iloc`?

- `loc` selects by **label**: index labels and column names. Slices *include*
  the end label. Accepts boolean masks.
- `iloc` selects by **integer position**, 0-based. Slices *exclude* the end,
  like Python lists.

They only agree when the index happens to be 0..n-1. After filtering or
sorting they disagree: with index `[10, 20, 30, 40]`, `df.loc[20]` is the
second row and `df.iloc[0]` is the first, while `df.loc[0]` raises `KeyError`.
Study section 2 shows both. `cleaning.py` uses `.loc[mask, column] = ...` to
assign through a boolean mask on a working copy, never on the raw frame.

## 3. Why can joins create duplicate rows?

A merge returns one output row for **every matching pair** of keys. If a key
appears more than once on the right (a category listed twice in the
reference table), every left row with that key is repeated. Counts and sums
are then silently inflated. A many-to-many join multiplies on both sides.

How to prevent it:
- check the key is unique before joining (`read_category_reference` does);
- pass `validate="many_to_one"` (or `"one_to_one"`), and pandas raises `MergeError`;
- check `len(result) == len(left)` after a left join;
- for NaN keys, remember that pandas matches NaN with NaN in a merge.

Study section 9 shows 2 tickets becoming 4 rows. In this project:
`test_join_rejects_a_reference_with_a_repeated_key`,
`test_join_never_changes_the_row_count`.

## 4. What can go wrong when converting strings to numeric values?

- **Silent coercion:** `errors="coerce"` turns `"abc"` and `""` both into
  NaN, so "missing" and "invalid" can no longer be told apart. Keep the raw
  text and compare (`present & parsed.isna()` means invalid).
- **Locale formats:** `"1,5"` (1.5 in much of Europe) and `"1,500"` become NaN,
  or are read wrongly if someone strips commas.
- **Surprising valid values:** `"1e3"` → 1000, `"inf"` → infinity, `"-0"` →
  -0.0, `" 4 "` → 4. Check that numbers are finite and in range afterwards.
- **dtype changes:** an int column with one missing value becomes `float64`
  (5 → 5.0). Use nullable `Int64`.
- **read_csv guessing first:** by default `"NA"`, `"null"`, `"n/a"` become NaN,
  and a column of IDs like `"007"` becomes the integer 7. Read as `dtype=str`
  with `keep_default_na=False`, then convert on purpose.
- **Units and labels:** `"12h"`, `"$40"`, `"5 stars"` fail to parse; decide
  whether to strip them or reject them.
- **Underscores:** Python's `float("1_5")` is 15, but `pd.to_numeric("1_5")`
  fails. Different parsers disagree, so test the exact function you use.
- **Floats:** `0.1 + 0.2 != 0.3`, so compare with a tolerance (`pytest.approx`).

Study sections 5 and 6. In this project: `test_resolution_time_conversion` and
`test_customer_rating_conversion` (one case per pitfall).
