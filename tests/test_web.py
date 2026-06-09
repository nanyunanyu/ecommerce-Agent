from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

import pandas as pd
from fastapi.testclient import TestClient

from ecommerce_agent.analytics import EcommerceAnalyzer
from ecommerce_agent.llm_client import ModelConfig
from ecommerce_agent.model_config import ModelConfigState, load_model_config
from ecommerce_agent.web import AppState, create_app

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = PROJECT_ROOT / "ecommerce_agent" / "templates" / "dashboard.html"
APP_JS_PATH = PROJECT_ROOT / "ecommerce_agent" / "static" / "app.js"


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
    data = pd.DataFrame(rows, columns=COLUMNS)
    return data.assign(
        order_date=pd.to_datetime(data["order_date"]),
        year_month=data["order_date"].str.slice(0, 7),
        year=2025,
    )


def app_with_model_state(model_state: ModelConfigState | None = None) -> TestClient:
    data = sample_data()
    state = AppState(data=data, analyzer=EcommerceAnalyzer(data), model_config_state=model_state)
    return TestClient(create_app(state))


class WebAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = app_with_model_state()

    def test_dashboard_page_renders_without_frontend_model_config(self) -> None:
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("电商经营诊断 Agent", response.text)
        self.assertIn("本地对话历史", response.text)
        self.assertIn("运行状态", response.text)
        self.assertNotIn('id="baseUrl"', response.text)
        self.assertNotIn('id="modelName"', response.text)
        self.assertNotIn('id="apiKey"', response.text)

    def test_dashboard_api_returns_payload_and_model_status(self) -> None:
        response = self.client.get("/api/dashboard")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("summary", payload)
        self.assertIn("kpis", payload)
        self.assertIn("charts", payload)
        self.assertIn("risk_segments", payload)
        self.assertIn("model", payload)
        self.assertGreater(len(payload["kpis"]), 0)
        self.assertIn("monthly_revenue", payload["charts"])
        self.assertEqual(payload["model"]["status"], "local_only")

    def test_answer_without_backend_model_config_uses_local_analysis(self) -> None:
        response = self.client.post("/api/answer", json={"question": "哪些品类退货风险最高？"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["route"], "return_risk")
        self.assertFalse(payload["used_model"])
        self.assertEqual(payload["model_status"], "local_only")
        self.assertIsNone(payload["model_answer"])
        self.assertIsNone(payload["error"])
        self.assertIn("退货风险分析", payload["local_answer"])

    def test_blank_question_is_rejected(self) -> None:
        response = self.client.post("/api/answer", json={"question": "   "})

        self.assertEqual(response.status_code, 400)
        self.assertIn("问题不能为空", response.json()["detail"])

    def test_answer_with_backend_model_config_uses_model_client(self) -> None:
        client = app_with_model_state(ModelConfigState(
            config=ModelConfig(base_url="https://model.example/v1", api_key="secret-key", model="demo-model"),
            status="enabled",
            message="模型增强已启用。",
        ))
        fake_model = AsyncMock(return_value="这是模型增强回答。")
        with patch("ecommerce_agent.web.complete_with_model", fake_model):
            response = client.post("/api/answer", json={"question": "最近营收趋势如何？"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["used_model"])
        self.assertEqual(payload["model_status"], "enhanced")
        self.assertEqual(payload["model_answer"], "这是模型增强回答。")
        self.assertIsNone(payload["error"])
        fake_model.assert_awaited_once()
        _, args, _ = fake_model.mock_calls[0]
        self.assertEqual(args[0].model, "demo-model")

    def test_answer_with_invalid_backend_model_config_reports_failure(self) -> None:
        client = app_with_model_state(ModelConfigState(
            config=None,
            status="invalid",
            message="模型配置无效，已回退本地分析。",
        ))
        response = client.post("/api/answer", json={"question": "最近营收趋势如何？"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["used_model"])
        self.assertEqual(payload["model_status"], "enhancement_failed")
        self.assertIn("模型配置无效", payload["error"])

    def test_frontend_assets_do_not_submit_model_credentials(self) -> None:
        template = TEMPLATE_PATH.read_text(encoding="utf-8")
        script = APP_JS_PATH.read_text(encoding="utf-8")

        for token in ('id="baseUrl"', 'id="modelName"', 'id="apiKey"'):
            self.assertNotIn(token, template)
        for token in ("base_url", "api_key", "#baseUrl", "#modelName", "#apiKey"):
            self.assertNotIn(token, script)

    def test_frontend_assets_define_local_chat_history(self) -> None:
        template = TEMPLATE_PATH.read_text(encoding="utf-8")
        script = APP_JS_PATH.read_text(encoding="utf-8")

        self.assertIn("historyList", template)
        self.assertIn("clearHistoryButton", template)
        self.assertIn("ecommerce_agent_chat_history", script)
        self.assertIn("window.localStorage.getItem", script)
        self.assertIn("window.localStorage.setItem", script)
        self.assertIn("restoreHistoryItem", script)


class ModelConfigLoaderTests(unittest.TestCase):
    def test_missing_model_config_uses_local_only(self) -> None:
        with TemporaryDirectory() as tmp:
            state = load_model_config(Path(tmp) / "model_config.local.json")

        self.assertIsNone(state.config)
        self.assertEqual(state.status, "local_only")

    def test_valid_model_config_loads_enabled_state(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "model_config.local.json"
            path.write_text(
                json.dumps({
                    "base_url": "https://model.example/v1",
                    "api_key": "secret-key",
                    "model": "demo-model",
                }),
                encoding="utf-8",
            )

            state = load_model_config(path)

        self.assertEqual(state.status, "enabled")
        self.assertIsNotNone(state.config)
        self.assertEqual(state.config.model, "demo-model")

    def test_invalid_json_reports_invalid_state(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "model_config.local.json"
            path.write_text("{bad json", encoding="utf-8")

            state = load_model_config(path)

        self.assertIsNone(state.config)
        self.assertEqual(state.status, "invalid")
        self.assertIn("JSON", state.message)

    def test_unsafe_model_config_url_reports_invalid_state(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "model_config.local.json"
            path.write_text(
                json.dumps({
                    "base_url": "http://model.example/v1",
                    "api_key": "secret-key",
                    "model": "demo-model",
                }),
                encoding="utf-8",
            )

            state = load_model_config(path)

        self.assertIsNone(state.config)
        self.assertEqual(state.status, "invalid")
        self.assertIn("HTTPS", state.message)


if __name__ == "__main__":
    unittest.main()
