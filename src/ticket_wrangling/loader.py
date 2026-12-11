"""Read raw and reference files. Raw data is read as text and never modified.

Every raw cell is loaded as a ``str`` with pandas' automatic NA detection switched
off (``keep_default_na=False``). pandas would otherwise turn ``"NA"``, ``"null"``
and ``""`` into ``NaN`` and guess numeric dtypes, so by the time cleaning ran we
could no longer tell "missing" from "invalid" or report the original value.
Deciding what counts as missing is a cleaning rule (see ``cleaning.MISSING_TOKENS``).
"""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .errors import InputFileError, SchemaError
from .schema import RawSchemaReport, validate_raw_schema

REFERENCE_COLUMNS: tuple[str, ...] = ("category", "owner_team", "sla_hours")


@dataclass(frozen=True)
class RawData:
    frame: pd.DataFrame
    schema: RawSchemaReport
    sha256: str


def sha256_of(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_raw_tickets(path: Path | str) -> RawData:
    """Load the raw ticket CSV as text and check its structure (Task A)."""
    path = Path(path)
    text, digest = _read_text(path)
    # Column names are matched case-insensitively and without surrounding spaces
    # ("Ticket_ID " == "ticket_id"). The repeated-name check runs on these
    # normalised names, so "Status" and "status" together are still rejected.
    header = [name.strip().lower() for name in next(csv.reader(io.StringIO(text)), [])]
    _check_field_counts(text, len(header), path.name)
    try:
        frame = pd.read_csv(
            io.StringIO(text),
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            skip_blank_lines=True,
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise InputFileError(f"{path.name} is not a well-formed CSV file: {exc}") from exc

    if len(frame.columns) == len(header):
        frame.columns = header  # also undoes pandas' "status.1" renaming of repeated names
    try:
        report = validate_raw_schema(header, frame)
    except SchemaError as exc:
        raise SchemaError(f"{path.name}: {exc}") from exc
    # The hash is of the exact bytes that were parsed, not a second read of the
    # file, so the manifest always describes the data that was actually processed.
    return RawData(frame=frame, schema=report, sha256=digest)


def read_category_reference(path: Path | str) -> pd.DataFrame:
    """Load the category lookup table (category -> owner team, SLA hours).

    The join key must be unique. A repeated category would make the join
    multiply ticket rows, so it is rejected here, before any join happens.
    """
    path = Path(path)
    text, _ = _read_text(path)
    reference = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    reference.columns = [str(c).strip().lower() for c in reference.columns]
    missing = [c for c in REFERENCE_COLUMNS if c not in reference.columns]
    if missing:
        raise SchemaError(f"{path.name}: missing reference column(s): {', '.join(missing)}.")

    reference = reference[list(REFERENCE_COLUMNS)].copy()
    reference["category"] = reference["category"].str.strip().str.lower().astype("string")
    reference["owner_team"] = reference["owner_team"].str.strip().astype("string")
    sla = pd.to_numeric(reference["sla_hours"].str.strip(), errors="coerce")
    if sla.isna().any() or (sla <= 0).any():
        raise SchemaError(f"{path.name}: sla_hours must be a positive number on every row.")
    reference["sla_hours"] = sla.astype("Float64")

    repeated = reference["category"][reference["category"].duplicated()]
    if len(repeated):
        raise SchemaError(f"{path.name}: category must be unique, repeated: {sorted(repeated)}.")
    return reference


def _check_field_counts(text: str, expected: int, name: str) -> None:
    """Every non-blank row must have exactly as many fields as the header.

    pandas does not enforce this. If the first data row has *more* fields than
    the header, it silently uses the extra leading fields as the index and
    shifts every value one column to the right (ticket_id gets the priority).
    Rows with *fewer* fields are silently padded with blanks. Both would pass
    the schema check and corrupt the data, so they are rejected here.
    """
    reader = csv.reader(io.StringIO(text))
    next(reader, None)
    for row in reader:
        if not row or not "".join(row).strip():
            continue  # blank line
        if len(row) != expected:
            raise InputFileError(
                f"{name} is not a well-formed CSV file: line {reader.line_num} has "
                f"{len(row)} fields, the header has {expected}. "
                "Check for an unquoted comma or a missing value separator."
            )


def _read_text(path: Path) -> tuple[str, str]:
    """Return the file's text and the SHA-256 of its bytes (one read)."""
    if not path.is_file():
        raise InputFileError(f"Input file not found: {path}")
    data = path.read_bytes()
    if not data.strip():
        raise InputFileError(f"{path.name} is empty.")
    try:
        # utf-8-sig accepts files saved by Excel with a byte-order mark.
        return data.decode("utf-8-sig"), hashlib.sha256(data).hexdigest()
    except UnicodeDecodeError as exc:
        raise InputFileError(
            f"{path.name} is not UTF-8 text (byte {exc.start}). Re-save it as UTF-8."
        ) from exc
