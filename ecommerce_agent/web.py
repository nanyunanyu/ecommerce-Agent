"""FastAPI web interface for the ecommerce operations agent."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from .analytics import EcommerceAnalyzer
from .cli import EXAMPLE_QUESTIONS
from .dashboard import build_dashboard_payload, build_model_context
from .data_loader import DEFAULT_DATA_PATH, SalesDataError, load_sales_data
from .llm_client import ModelClientError, complete_with_model
from .model_config import ModelConfigState, load_model_config

PACKAGE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = PACKAGE_DIR / "templates"
STATIC_DIR = PACKAGE_DIR / "static"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@dataclass(frozen=True)
class AppState:
    """Loaded dataset, analyzer, and optional model configuration."""

    data: pd.DataFrame | None
    analyzer: EcommerceAnalyzer | None
    model_config_state: ModelConfigState | None = None
    load_error: str | None = None


class AnswerRequest(BaseModel):
    question: str


def create_app(state: AppState | None = None) -> FastAPI:
    """Create a FastAPI app, optionally with injected state for tests."""
    web_app = FastAPI(title="电商经营诊断 Agent")
    web_app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    if state is not None:
        web_app.state.ecommerce_state = _normalize_state(state)

    @web_app.get("/", response_class=HTMLResponse)
    def dashboard_page(request: Request) -> HTMLResponse:
        """Render the browser dashboard shell."""
        current = _state_from_app(request.app)
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "examples": EXAMPLE_QUESTIONS,
                "load_error": current.load_error,
            },
        )

    @web_app.get("/api/examples")
    def examples() -> dict[str, list[str]]:
        """Return example questions for the UI."""
        return {"examples": EXAMPLE_QUESTIONS}

    @web_app.get("/api/dashboard")
    def dashboard_data(request: Request) -> dict[str, Any]:
        """Return structured KPI, chart, risk, and model-status data."""
        current = _require_state(request.app)
        payload = build_dashboard_payload(current.data, current.analyzer)
        payload["model"] = _model_status_payload(current.model_config_state)
        return payload

    @web_app.post("/api/answer")
    async def answer_question(payload: AnswerRequest, request: Request) -> dict[str, Any]:
        """Answer a business question with local analysis and optional model enhancement."""
        question = payload.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="问题不能为空。")

        current = _require_state(request.app)
        local = current.analyzer.answer(question)
        response: dict[str, Any] = {
            "route": local.route,
            "local_answer": local.text,
            "model_answer": None,
            "used_model": False,
            "model_status": "local_only",
            "error": None,
        }

        model_state = current.model_config_state or _default_model_config_state()
        if model_state.status == "local_only":
            return response
        if model_state.status == "invalid" or model_state.config is None:
            response["model_status"] = "enhancement_failed"
            response["error"] = model_state.message
            return response

        try:
            response["model_answer"] = await complete_with_model(
                model_state.config,
                question,
                local.text,
                build_model_context(current.data, current.analyzer),
            )
            response["used_model"] = True
            response["model_status"] = "enhanced"
        except ModelClientError as exc:
            response["model_status"] = "enhancement_failed"
            response["error"] = str(exc)
        return response

    return web_app


def _load_state(path: Path = DEFAULT_DATA_PATH) -> AppState:
    model_config_state = load_model_config()
    try:
        data = load_sales_data(path)
        analyzer = EcommerceAnalyzer(data)
    except (SalesDataError, ValueError) as exc:
        return AppState(data=None, analyzer=None, model_config_state=model_config_state, load_error=str(exc))
    return AppState(data=data, analyzer=analyzer, model_config_state=model_config_state)


def _normalize_state(state: AppState) -> AppState:
    if state.model_config_state is not None:
        return state
    return AppState(
        data=state.data,
        analyzer=state.analyzer,
        model_config_state=_default_model_config_state(),
        load_error=state.load_error,
    )


def _default_model_config_state() -> ModelConfigState:
    return ModelConfigState(config=None, status="local_only", message="当前使用本地确定性分析。")


def _model_status_payload(model_config_state: ModelConfigState | None) -> dict[str, str]:
    state = model_config_state or _default_model_config_state()
    return {"status": state.status, "message": state.message}


def _state_from_app(web_app: FastAPI) -> AppState:
    if not hasattr(web_app.state, "ecommerce_state"):
        web_app.state.ecommerce_state = _load_state()
    return web_app.state.ecommerce_state


def _require_state(web_app: FastAPI) -> AppState:
    current = _state_from_app(web_app)
    if current.load_error or current.data is None or current.analyzer is None:
        raise HTTPException(status_code=500, detail=current.load_error or "数据集未加载。")
    return current


app = create_app()
