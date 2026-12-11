"""Errors the pipeline raises on purpose. Anything else is a bug."""

from __future__ import annotations


class TicketWranglingError(Exception):
    """Base class: the input or the setup cannot be processed."""


class SchemaError(TicketWranglingError):
    """The raw file's structure, or the processed table, breaks the schema."""


class ProcessedDataError(SchemaError):
    """The *processed* table breaks the schema. The input is not to blame: this
    is a bug in the cleaning code, and the CLI reports it with exit code 1."""


class InputFileError(TicketWranglingError):
    """The input file cannot be read (missing, empty, bad encoding, malformed CSV)."""


class RawDataProtectionError(TicketWranglingError):
    """A write would touch the raw data folder, or the raw file changed during a run."""
