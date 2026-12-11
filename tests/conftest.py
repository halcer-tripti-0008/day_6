from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

from ticket_wrangling.schema import REQUIRED_COLUMNS

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RAW = PROJECT_ROOT / "data" / "raw" / "tickets_raw.csv"
SAMPLE_REFERENCE = PROJECT_ROOT / "data" / "reference" / "categories.csv"

DEFAULTS = {
    "ticket_id": "T-1",
    "category": "billing",
    "priority": "low",
    "description": "text",
    "resolution_time_hours": "1",
    "customer_rating": "5",
    "status": "resolved",
}


def make_raw(*rows: dict[str, str]) -> pd.DataFrame:
    """A raw text table like ``read_raw_tickets`` returns. Unset fields use DEFAULTS."""
    records = [{**DEFAULTS, **row} for row in rows]
    return pd.DataFrame(records, columns=list(REQUIRED_COLUMNS), dtype=object)


@pytest.fixture
def raw_factory() -> Callable[..., pd.DataFrame]:
    return make_raw


@pytest.fixture
def reference() -> pd.DataFrame:
    from ticket_wrangling.loader import read_category_reference

    return read_category_reference(SAMPLE_REFERENCE)


@pytest.fixture
def write_csv(tmp_path: Path) -> Callable[[str, str], Path]:
    def write(content: str, name: str = "tickets.csv") -> Path:
        path = tmp_path / name
        path.write_text(content, encoding="utf-8", newline="")
        return path

    return write
