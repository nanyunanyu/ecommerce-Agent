"""JSON-safe dashboard data for the ecommerce web app."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from .analytics import EcommerceAnalyzer


def build_dashboard_payload(data: pd.DataFrame, analyzer: EcommerceAnalyzer) -> dict[str, Any]:
    """Build KPI, chart, and risk data for the browser dashboard."""
    total_revenue = _float(data["revenue"].sum())
    total_orders = _int(len(data))
    total_units = _int(data["quantity"].sum())
    avg_order_value = _safe_divide(total_revenue, total_orders)
    return_rate = _float(data["is_returned"].mean())
    avg_rating = _float(data["customer_rating"].mean())
    avg_delivery = _float(data["delivery_days"].mean())

    monthly = _monthly_revenue(data)
    category = _group_revenue(data, "product_category").head(8)
    region = _group_revenue(data, "region").head(8)
    category_return = _group_return_rate(data, "product_category").head(8)
    risk_segments = analyzer.return_risk_segments().head(12)

    return {
        "summary": {
            "date_start": str(data["order_date"].min().date()),
            "date_end": str(data["order_date"].max().date()),
            "records": total_orders,
        },
        "kpis": [
            _kpi("revenue", "总营收", total_revenue, _money(total_revenue)),
            _kpi("orders", "订单数", total_orders, f"{total_orders:,}"),
            _kpi("units", "销量", total_units, f"{total_units:,}"),
            _kpi("aov", "客单价", avg_order_value, _money(avg_order_value)),
            _kpi("return_rate", "退货率", return_rate, _percent(return_rate)),
            _kpi("rating", "平均评分", avg_rating, f"{avg_rating:.2f}/5"),
            _kpi("delivery", "平均配送", avg_delivery, f"{avg_delivery:.1f} 天"),
        ],
        "charts": {
            "monthly_revenue": {
                "labels": monthly["year_month"].tolist(),
                "revenue": [_float(value) for value in monthly["revenue"].tolist()],
                "orders": [_int(value) for value in monthly["orders"].tolist()],
                "return_rate": [_float(value) for value in monthly["return_rate"].tolist()],
            },
            "category_revenue": _bar_series(category, "product_category", "revenue"),
            "region_revenue": _bar_series(region, "region", "revenue"),
            "category_return_rate": _bar_series(category_return, "product_category", "return_rate"),
        },
        "risk_segments": [_risk_segment(row) for _, row in risk_segments.iterrows()],
    }


def build_model_context(data: pd.DataFrame, analyzer: EcommerceAnalyzer) -> dict[str, Any]:
    """Return a compact, model-friendly summary of the local analysis."""
    payload = build_dashboard_payload(data, analyzer)
    return {
        "summary": payload["summary"],
        "kpis": payload["kpis"],
        "monthly_revenue": payload["charts"]["monthly_revenue"],
        "top_categories_by_revenue": _records_from_series(payload["charts"]["category_revenue"]),
        "top_regions_by_revenue": _records_from_series(payload["charts"]["region_revenue"]),
        "top_categories_by_return_rate": _records_from_series(payload["charts"]["category_return_rate"]),
        "top_return_risk_segments": payload["risk_segments"][:8],
    }


def _monthly_revenue(data: pd.DataFrame) -> pd.DataFrame:
    return (
        data.groupby("year_month", as_index=False)
        .agg(revenue=("revenue", "sum"), orders=("order_id", "count"), return_rate=("is_returned", "mean"))
        .sort_values("year_month")
    )


def _group_revenue(data: pd.DataFrame, column: str) -> pd.DataFrame:
    return (
        data.groupby(column, as_index=False)
        .agg(revenue=("revenue", "sum"), orders=("order_id", "count"))
        .sort_values("revenue", ascending=False)
    )


def _group_return_rate(data: pd.DataFrame, column: str) -> pd.DataFrame:
    return (
        data.groupby(column, as_index=False)
        .agg(return_rate=("is_returned", "mean"), orders=("order_id", "count"))
        .sort_values("return_rate", ascending=False)
    )


def _bar_series(frame: pd.DataFrame, label_column: str, value_column: str) -> dict[str, list[Any]]:
    return {
        "labels": [str(value) for value in frame[label_column].tolist()],
        "values": [_float(value) for value in frame[value_column].tolist()],
    }


def _risk_segment(row: pd.Series) -> dict[str, Any]:
    return {
        "product_category": str(row["product_category"]),
        "rating_band": str(row["rating_band"]),
        "delivery_band": str(row["delivery_band"]),
        "discount_band": str(row["discount_band"]),
        "orders": _int(row["orders"]),
        "return_rate": _float(row["return_rate"]),
        "revenue": _float(row["revenue"]),
    }


def _records_from_series(series: dict[str, list[Any]]) -> list[dict[str, Any]]:
    return [
        {"label": label, "value": value}
        for label, value in zip(series["labels"], series["values"], strict=False)
    ]


def _kpi(key: str, label: str, value: float | int, formatted: str) -> dict[str, Any]:
    return {"key": key, "label": label, "value": value, "formatted": formatted}


def _safe_divide(numerator: float, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return _float(numerator / denominator)


def _float(value: Any) -> float:
    number = float(value)
    if math.isnan(number) or math.isinf(number):
        return 0.0
    return number


def _int(value: Any) -> int:
    return int(value)


def _money(value: float) -> str:
    return f"${value:,.2f}"


def _percent(value: float) -> str:
    return f"{value:.1%}"
