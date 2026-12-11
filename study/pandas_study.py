"""Day 6 study notes as runnable code. Run: python study/pandas_study.py

Each section prints what it demonstrates. The output is saved in
results/study_output.txt. These are the experiments behind the viva answers.
"""

from __future__ import annotations

import io

import pandas as pd


def section(title: str) -> None:
    print(f"\n=== {title} ===")


# 1. Series and DataFrames ------------------------------------------------------------

section("1. Series, DataFrame, dtypes")
df = pd.DataFrame(
    {
        "ticket_id": ["T-3", "T-1", "T-2", "T-4"],
        "priority": ["high", "low", "medium", "low"],
        "hours": [5.0, 1.5, None, 3.0],
    },
    index=[10, 20, 30, 40],
)
print(df)
print(df.dtypes.to_string())
print("one column is a Series:", type(df["hours"]).__name__)

section("2. loc (labels) vs iloc (positions)")
print("df.loc[20]   -> row whose LABEL is 20:", df.loc[20, "ticket_id"])
print("df.iloc[0]   -> FIRST row by position:", df.iloc[0]["ticket_id"])
print("df.loc[10:30] includes the end label:", df.loc[10:30, "ticket_id"].tolist())
print("df.iloc[0:2]  excludes the end position:", df.iloc[0:2]["ticket_id"].tolist())
print("boolean mask works with loc:", df.loc[df["priority"] == "low", "ticket_id"].tolist())

section("3. filtering, sorting, selecting")
print(df[df["hours"] > 2].sort_values("hours", ascending=False)[["ticket_id", "hours"]])
print(
    "NaN is not > 2 and not <= 2 -> T-2 is in neither filter:", df.loc[df["hours"] <= 2, "ticket_id"].tolist()
)

section("4. copy vs view")
subset = df[df["priority"] == "low"].copy()
subset["hours"] = 0
print("after editing the .copy(), original hours unchanged:", df["hours"].tolist())

# 2. Cleaning -----------------------------------------------------------------------

section("5. read_csv guesses: NA strings and numeric types")
text = "id,rating,note\nA,5,NA\nB,,null\nC,4.0,ok\n"
guessed = pd.read_csv(io.StringIO(text))
literal = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
print("default read  :", guessed.to_dict("records"), guessed.dtypes.to_dict())
print("text, no NA   :", literal.to_dict("records"))
print("-> by default the note 'NA' became NaN and rating became float64 (5 -> 5.0)")

section("6. what can go wrong with to_numeric")
raw = pd.Series(["3", " 4 ", "1,5", "1e3", "inf", "abc", "", "0x10"])
converted = pd.to_numeric(raw, errors="coerce")
print(pd.DataFrame({"raw": raw, "to_numeric(coerce)": converted}).to_string())
print("-> '1,5' silently NaN (locale), '1e3' -> 1000, 'inf' is a float, 'abc' and '' both NaN:")
print("   after coercion you cannot tell missing from invalid unless you compare with the raw text.")
try:
    pd.to_numeric(raw)
except ValueError as exc:
    print("errors='raise' stops at the first bad value:", exc)
print(
    "int column with a missing value becomes float:",
    pd.Series([1, None]).dtype,
    "| nullable Int64 keeps ints:",
    pd.Series([1, None], dtype="Int64").tolist(),
)

section("7. duplicates")
dups = pd.DataFrame({"id": ["T-1", "t-1 ", "T-1", "T-2"], "p": ["low", "low", "high", "low"]})
print("exact duplicates before normalising:", int(dups.duplicated().sum()))
norm = dups.assign(id=dups["id"].str.strip().str.upper())
print("exact duplicates after normalising :", int(norm.duplicated().sum()))
print("rows sharing an id                 :", int(norm["id"].duplicated().sum()))

# 3. Aggregation and joins -------------------------------------------------------------

section("8. groupby drops NaN keys unless told not to")
g = pd.DataFrame({"cat": ["a", "a", None, "b"], "x": [1, 2, 3, 4]})
print("default      :", g.groupby("cat")["x"].sum().to_dict())
print("dropna=False :", g.groupby("cat", dropna=False)["x"].sum().to_dict())

section("9. joins can duplicate rows")
tickets = pd.DataFrame({"id": ["T-1", "T-2"], "category": ["billing", "billing"]})
teams = pd.DataFrame({"category": ["billing", "billing"], "team": ["Finance", "Finance (old)"]})
joined = tickets.merge(teams, on="category", how="left")
print(f"{len(tickets)} tickets x 2 matching reference rows -> {len(joined)} rows:")
print(joined)
try:
    tickets.merge(teams, on="category", how="left", validate="many_to_one")
except pd.errors.MergeError as exc:
    print("validate='many_to_one' catches it:", exc)

section("10. reshaping: pivot_table / crosstab / melt")
long = pd.DataFrame({"cat": ["a", "a", "b"], "prio": ["low", "high", "low"]})
wide = pd.crosstab(long["cat"], long["prio"])
print(wide)
print(wide.reset_index().melt(id_vars="cat", value_name="tickets"))
