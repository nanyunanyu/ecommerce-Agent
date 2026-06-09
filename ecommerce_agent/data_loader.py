"""Data loading and schema validation for ecommerce sales data."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd

REQUIRED_COLUMNS = {
    "order_id",
    "customer_id",
    "product_category",
    "product_price",
    "quantity",
    "order_date",
    "region",
    "payment_method",
    "delivery_days",
    "is_returned",
    "customer_rating",
    "discount_percent",
    "revenue",
}

NUMERIC_COLUMNS = [
    "product_price",
    "quantity",
    "delivery_days",
    "is_returned",
    "customer_rating",
    "discount_percent",
    "revenue",
]

DEFAULT_DATA_PATH = Path(__file__).resolve().parent.parent / "synthetic_ecommerce_sales_2025.csv"


class SalesDataError(ValueError):
    """Raised when the sales CSV cannot be used by the analyzer."""


def load_sales_data(path: str | Path = DEFAULT_DATA_PATH) -> pd.DataFrame:
    """Load the sales CSV, validate required columns, and normalize types."""
    csv_path = Path(path)
    if not csv_path.exists():
        raise SalesDataError(f"Data file not found: {csv_path}")

    data = pd.read_csv(csv_path)
    missing = sorted(REQUIRED_COLUMNS.difference(data.columns))
    if missing:
        raise SalesDataError(f"Missing required columns: {', '.join(missing)}")
    if data.empty:
        raise SalesDataError("Sales data is empty")

    data = data.copy()
    data["order_date"] = pd.to_datetime(data["order_date"], errors="coerce")
    if data["order_date"].isna().any():
        bad_rows = int(data["order_date"].isna().sum())
        raise SalesDataError(f"Invalid order_date values in {bad_rows} row(s)")

    for column in NUMERIC_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")
        if data[column].isna().any():
            bad_rows = int(data[column].isna().sum())
            raise SalesDataError(f"Invalid numeric values in {column}: {bad_rows} row(s)")

    _ensure_in(data, "is_returned", {0, 1})
    _ensure_positive(data, "quantity")
    _ensure_between(data, "product_price", minimum=0)
    _ensure_between(data, "delivery_days", minimum=0)
    _ensure_between(data, "customer_rating", minimum=0, maximum=5)
    _ensure_between(data, "discount_percent", minimum=0, maximum=100)
    _ensure_between(data, "revenue", minimum=0)

    data["is_returned"] = data["is_returned"].astype(int)
    data["year_month"] = data["order_date"].dt.to_period("M").astype(str)
    data["year"] = data["order_date"].dt.year
    return data


def _ensure_in(data: pd.DataFrame, column: str, allowed: Iterable[int]) -> None:
    allowed_values = set(allowed)
    invalid = ~data[column].isin(allowed_values)
    if invalid.any():
        bad_rows = int(invalid.sum())
        raise SalesDataError(f"Invalid {column} values in {bad_rows} row(s); expected one of {sorted(allowed_values)}")


def _ensure_positive(data: pd.DataFrame, column: str) -> None:
    invalid = data[column] <= 0
    if invalid.any():
        bad_rows = int(invalid.sum())
        raise SalesDataError(f"Invalid {column} values in {bad_rows} row(s); expected > 0")


def _ensure_between(data: pd.DataFrame, column: str, *, minimum: float, maximum: float | None = None) -> None:
    invalid = data[column] < minimum
    expectation = f">= {minimum:g}"
    if maximum is not None:
        invalid = invalid | (data[column] > maximum)
        expectation = f"between {minimum:g} and {maximum:g}"
    if invalid.any():
        bad_rows = int(invalid.sum())
        raise SalesDataError(f"Invalid {column} values in {bad_rows} row(s); expected {expectation}")
