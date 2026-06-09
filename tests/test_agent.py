from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from ecommerce_agent.analytics import EcommerceAnalyzer
from ecommerce_agent.data_loader import SalesDataError, load_sales_data


COLUMNS = [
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
]


def sample_data() -> pd.DataFrame:
    rows = [
        [1, "c1", "Fashion", 100, 2, "2025-01-01", "Asia", "PayPal", 7, 1, 2.5, 20, 160],
        [2, "c2", "Fashion", 120, 1, "2025-01-15", "Asia", "CreditCard", 8, 1, 2.8, 20, 96],
        [3, "c3", "Electronics", 200, 1, "2025-02-01", "Europe", "PayPal", 2, 0, 4.8, 0, 200],
        [4, "c4", "Home", 80, 3, "2025-02-10", "Europe", "Cash", 3, 0, 4.2, 5, 228],
        [5, "c5", "Fashion", 90, 1, "2025-03-01", "Asia", "PayPal", 9, 1, 2.2, 15, 76.5],
        [6, "c6", "Sports", 50, 4, "2025-03-15", "North America", "Cash", 4, 0, 3.7, 0, 200],
    ]
    return pd.DataFrame(rows, columns=COLUMNS)


class DataLoaderTests(unittest.TestCase):
    def test_load_sales_data_normalizes_types(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sales.csv"
            sample_data().to_csv(path, index=False)

            data = load_sales_data(path)

            self.assertIn("year_month", data.columns)
            self.assertEqual(str(data.loc[0, "year_month"]), "2025-01")
            self.assertTrue(pd.api.types.is_datetime64_any_dtype(data["order_date"]))
            self.assertTrue(pd.api.types.is_integer_dtype(data["is_returned"]))

    def test_load_sales_data_rejects_missing_columns(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sales.csv"
            sample_data().drop(columns=["revenue"]).to_csv(path, index=False)

            with self.assertRaises(SalesDataError):
                load_sales_data(path)

    def test_load_sales_data_rejects_empty_csv(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sales.csv"
            pd.DataFrame(columns=COLUMNS).to_csv(path, index=False)

            with self.assertRaises(SalesDataError):
                load_sales_data(path)

    def test_load_sales_data_rejects_invalid_domain_values(self) -> None:
        invalid_cases = [
            ("is_returned", 2),
            ("quantity", 0),
            ("product_price", -1),
            ("delivery_days", -1),
            ("customer_rating", 8),
            ("discount_percent", 150),
            ("revenue", -1),
        ]
        for column, value in invalid_cases:
            with self.subTest(column=column):
                with TemporaryDirectory() as tmp:
                    path = Path(tmp) / "sales.csv"
                    data = sample_data()
                    data.loc[0, column] = value
                    data.to_csv(path, index=False)

                    with self.assertRaises(SalesDataError):
                        load_sales_data(path)


class AnalyzerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.analyzer = EcommerceAnalyzer(sample_data().assign(
            order_date=pd.to_datetime(sample_data()["order_date"]),
            year_month=sample_data()["order_date"].str.slice(0, 7),
            year=2025,
        ))

    def test_overview_contains_key_metrics(self) -> None:
        text = self.analyzer.overview()

        self.assertIn("经营诊断总览", text)
        self.assertIn("总营收", text)
        self.assertIn("退货率", text)

    def test_question_routes_to_return_risk(self) -> None:
        answer = self.analyzer.answer("哪些地区退货风险最高？")

        self.assertEqual(answer.route, "return_risk")
        self.assertIn("退货风险分析", answer.text)

    def test_question_routes_to_trend(self) -> None:
        answer = self.analyzer.answer("最近营收趋势如何？")

        self.assertEqual(answer.route, "trend")
        self.assertIn("营收趋势诊断", answer.text)

    def test_analyzer_rejects_empty_data(self) -> None:
        with self.assertRaises(ValueError):
            EcommerceAnalyzer(pd.DataFrame(columns=COLUMNS))

    def test_return_risk_report_prioritizes_highest_return_category(self) -> None:
        text = self.analyzer.return_risk_report()

        self.assertIn("高风险品类：Fashion 100.0%", text)

    def test_customer_experience_avoids_nan_text(self) -> None:
        tiny = sample_data().head(1).assign(
            order_date=pd.to_datetime(sample_data().head(1)["order_date"]),
            year_month=sample_data().head(1)["order_date"].str.slice(0, 7),
            year=2025,
        )
        text = EcommerceAnalyzer(tiny).customer_experience_report()

        self.assertNotIn("nan", text.lower())


if __name__ == "__main__":
    unittest.main()
