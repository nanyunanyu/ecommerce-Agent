"""Server-side model configuration loading."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .llm_client import ModelClientError, ModelConfig

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_CONFIG_PATH = PROJECT_ROOT / "model_config.local.json"


@dataclass(frozen=True)
class ModelConfigState:
    """Loaded model configuration and UI-safe status metadata."""

    config: ModelConfig | None
    status: str
    message: str


def load_model_config(path: str | Path = DEFAULT_MODEL_CONFIG_PATH) -> ModelConfigState:
    """Load optional local model configuration from a JSON file."""
    config_path = Path(path)
    if not config_path.exists():
        return ModelConfigState(
            config=None,
            status="local_only",
            message="未找到 model_config.local.json，当前使用本地确定性分析。",
        )

    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return ModelConfigState(
            config=None,
            status="invalid",
            message=f"模型配置 JSON 格式无效：{exc.msg}。当前已回退本地分析。",
        )
    except OSError as exc:
        return ModelConfigState(
            config=None,
            status="invalid",
            message=f"无法读取模型配置：{exc}。当前已回退本地分析。",
        )

    if not isinstance(raw, dict):
        return ModelConfigState(
            config=None,
            status="invalid",
            message="模型配置必须是 JSON 对象。当前已回退本地分析。",
        )

    try:
        config = ModelConfig.from_values(raw.get("base_url"), raw.get("api_key"), raw.get("model"))
    except ModelClientError as exc:
        return ModelConfigState(
            config=None,
            status="invalid",
            message=f"模型配置无效：{exc} 当前已回退本地分析。",
        )

    if config is None:
        return ModelConfigState(
            config=None,
            status="local_only",
            message="模型配置为空，当前使用本地确定性分析。",
        )

    return ModelConfigState(
        config=config,
        status="enabled",
        message="模型增强已启用。",
    )
