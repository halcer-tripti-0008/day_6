"""Task A: the ticket schema, defined once, and the checks that enforce it.

Two contracts are checked:

* ``validate_raw_schema`` runs *before* any transformation. The raw file must
  have every required column, no repeated column names, and at least a header.
  It does not look at values: bad values are the cleaning step's job, and they
  are reported there, not rejected here.
* ``validate_clean_schema`` runs *after* cleaning, as a post-condition. Every
  value must now have the right dtype and be inside its allowed set or range,
  and ticket IDs must be unique. If it fails, the cleaning code has a bug.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .errors import ProcessedDataError, SchemaError

# ---------------------------------------------------------------------------
# Column definitions
# ---------------------------------------------------------------------------

REQUIRED_COLUMNS: tuple[str, ...] = (
    "ticket_id",
    "category",
    "priority",
    "description",
    "resolution_time_hours",
    "customer_rating",
    "status",
)

ALLOWED_CATEGORIES: tuple[str, ...] = ("account", "billing", "shipping", "technical")
PRIORITY_ORDER: tuple[str, ...] = ("low", "medium", "high")
ALLOWED_STATUSES: tuple[str, ...] = ("open", "in_progress", "pending", "resolved", "closed")
RESOLVED_STATUSES: frozenset[str] = frozenset({"resolved", "closed"})
RATING_SCALE: tuple[int, ...] = (1, 2, 3, 4, 5)

STRING = pd.StringDtype()
PRIORITY_DTYPE = pd.CategoricalDtype(categories=list(PRIORITY_ORDER), ordered=True)


@dataclass(frozen=True)
class ColumnSpec:
    """What one column of the *processed* table must look like."""

    name: str
    dtype: object
    nullable: bool = True
    allowed: tuple[object, ...] | None = None
    minimum: float | None = None
    maximum: float | None = None
    unique: bool = False


# Column order of the processed table. ``source_row`` keeps lineage back to
# the raw file (1-based record number, header not counted); ``is_resolved`` is derived.
CLEAN_SCHEMA: tuple[ColumnSpec, ...] = (
    ColumnSpec("source_row", "Int64", nullable=False, minimum=1, unique=True),
    ColumnSpec("ticket_id", STRING, nullable=False, unique=True),
    ColumnSpec("category", STRING, allowed=ALLOWED_CATEGORIES),
    ColumnSpec("priority", PRIORITY_DTYPE, allowed=PRIORITY_ORDER),
    ColumnSpec("description", STRING),
    ColumnSpec("resolution_time_hours", "Float64", minimum=0),
    ColumnSpec("customer_rating", "Int64", allowed=RATING_SCALE),
    ColumnSpec("status", STRING, allowed=ALLOWED_STATUSES),
    ColumnSpec("is_resolved", "boolean"),
)
CLEAN_COLUMNS: tuple[str, ...] = tuple(spec.name for spec in CLEAN_SCHEMA)


@dataclass(frozen=True)
class RawSchemaReport:
    """Result of the pre-transformation check (only produced when it passes)."""

    rows: int
    columns: tuple[str, ...]
    extra_columns: tuple[str, ...]


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


def validate_raw_schema(header: list[str], raw: pd.DataFrame) -> RawSchemaReport:
    """Check the raw file's structure before anything is transformed.

    ``header`` is the header line exactly as written in the file. It is passed
    separately because ``pd.read_csv`` silently renames a repeated column
    (``status``, ``status.1``), which would hide the problem.
    """
    names = [name.strip() for name in header]
    if not any(names):
        raise SchemaError("The file has no header row.")

    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise SchemaError(f"Repeated column name(s): {', '.join(repeated)}.")

    missing = [column for column in REQUIRED_COLUMNS if column not in names]
    if missing:
        raise SchemaError(
            f"Missing required column(s): {', '.join(missing)}. Expected: {', '.join(REQUIRED_COLUMNS)}."
        )

    non_text = [c for c in REQUIRED_COLUMNS if not _is_text_column(raw[c])]
    if non_text:
        # The loader reads every cell as text; anything else means the caller
        # bypassed it and pandas has already guessed (and possibly changed) values.
        raise SchemaError(f"Raw columns must be read as text, got non-text: {', '.join(non_text)}.")

    extra = tuple(name for name in names if name not in REQUIRED_COLUMNS)
    return RawSchemaReport(rows=len(raw), columns=tuple(names), extra_columns=extra)


def validate_clean_schema(clean: pd.DataFrame) -> None:
    """Post-condition on the processed table. Raises ``ProcessedDataError`` listing every violation."""
    problems: list[str] = []

    if tuple(clean.columns) != CLEAN_COLUMNS:
        raise ProcessedDataError(
            f"Processed columns are {list(clean.columns)}, expected {list(CLEAN_COLUMNS)}."
        )

    for spec in CLEAN_SCHEMA:
        column = clean[spec.name]
        if column.dtype != spec.dtype:
            problems.append(f"{spec.name}: dtype {column.dtype}, expected {spec.dtype}")
            continue
        present = column.dropna()
        if not spec.nullable and len(present) != len(column):
            problems.append(f"{spec.name}: {len(column) - len(present)} missing value(s)")
        if spec.allowed is not None:
            bad = present[~present.isin(spec.allowed)]
            if len(bad):
                problems.append(f"{spec.name}: values outside allowed set: {sorted(map(str, bad.unique()))}")
        if spec.minimum is not None and (present < spec.minimum).any():
            problems.append(f"{spec.name}: values below {spec.minimum}")
        if spec.maximum is not None and (present > spec.maximum).any():
            problems.append(f"{spec.name}: values above {spec.maximum}")
        if spec.unique and present.duplicated().any():
            problems.append(f"{spec.name}: repeated values {sorted(map(str, present[present.duplicated()]))}")

    if problems:
        raise ProcessedDataError("Processed data breaks the schema: " + "; ".join(problems))


def _is_text_column(column: pd.Series) -> bool:
    return bool(pd.api.types.is_string_dtype(column) or column.dtype == object)
