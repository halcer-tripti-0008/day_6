"""Command line: ``python -m ticket_wrangling --input ... --reference ... --output-dir ...``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .errors import ProcessedDataError, TicketWranglingError
from .pipeline import run_pipeline


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ticket-wrangling", description=__doc__)
    parser.add_argument("--input", default="data/raw/tickets_raw.csv")
    parser.add_argument("--reference", default="data/reference/categories.csv")
    parser.add_argument("--output-dir", default="data/processed")
    args = parser.parse_args(argv)

    try:
        run = run_pipeline(args.input, args.reference, args.output_dir)
    except ProcessedDataError as exc:
        print(f"internal error (please report): {exc}", file=sys.stderr)
        return 1
    except TicketWranglingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    rows = run.quality["rows"]
    print(f"raw rows: {rows['raw']}  processed rows: {rows['processed']}  dropped: {rows['dropped']}")  # type: ignore[index]
    print(f"issues by rule: {run.quality['issues_by_rule']}")
    print(f"processed checks passed: {run.quality['processed_checks_passed']}")
    for path in run.written:
        print(f"wrote {path.as_posix()}")
    return 0 if run.quality["processed_checks_passed"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
