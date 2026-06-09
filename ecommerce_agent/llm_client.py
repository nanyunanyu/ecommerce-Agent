"""OpenAI-compatible model client for optional web answer enhancement."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

LOCAL_HTTP_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ModelClientError(RuntimeError):
    """Raised when a model request cannot produce a usable answer."""


@dataclass(frozen=True)
class ModelConfig:
    """Runtime model settings supplied by the user from the web UI."""

    base_url: str
    api_key: str
    model: str

    @classmethod
    def from_values(cls, base_url: str | None, api_key: str | None, model: str | None) -> "ModelConfig | None":
        cleaned = {
            "base_url": (base_url or "").strip(),
            "api_key": (api_key or "").strip(),
            "model": (model or "").strip(),
        }
        if not any(cleaned.values()):
            return None
        if not all(cleaned.values()):
            raise ModelClientError("模型配置未填写完整：模型地址、API Key 和模型名都需要提供。")
        _validate_base_url(cleaned["base_url"])
        return cls(**cleaned)


async def complete_with_model(
    config: ModelConfig,
    question: str,
    local_answer: str,
    dashboard_context: dict[str, Any],
    *,
    timeout_seconds: float = 60.0,
) -> str:
    """Ask an OpenAI-compatible chat-completions model to refine the local answer."""
    endpoint = _chat_completions_url(config.base_url)
    payload = {
        "model": config.model,
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是一个电商经营分析助手。你必须基于用户提供的数据分析结果回答，"
                    "不能编造 CSV 中没有的事实。回答要用中文，先给结论，再给 3-5 条可执行建议。"
                    "如果当前上下文不足以回答某个细节，要明确说明需要更多数据。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"用户问题：{question}\n\n"
                    f"本地确定性分析结果：\n{local_answer}\n\n"
                    "结构化看板上下文 JSON：\n"
                    f"{json.dumps(dashboard_context, ensure_ascii=False)}"
                ),
            },
        ],
    }
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            response = await client.post(endpoint, headers=headers, json=payload)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        if status_code in {401, 403}:
            raise ModelClientError("模型服务拒绝访问，请检查 API Key 和模型权限。") from exc
        if status_code == 404:
            raise ModelClientError("模型接口地址不存在，请检查 base_url 是否兼容 /chat/completions。") from exc
        raise ModelClientError(f"模型服务返回 HTTP {status_code}，请检查模型地址和模型名。") from exc
    except httpx.TimeoutException as exc:
        raise ModelClientError(
            "模型响应超时：该问题推理耗时较长，请重试或换用更快的模型。"
        ) from exc
    except httpx.RequestError as exc:
        raise ModelClientError("无法连接模型服务，请检查模型地址和网络状态。") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise ModelClientError("模型服务返回了非 JSON 响应。") from exc

    content = _extract_message_content(data)
    if not content:
        raise ModelClientError("模型响应为空，请检查模型服务返回格式。")
    return content.strip()


def _validate_base_url(base_url: str) -> None:
    parts = urlsplit(base_url)
    if not parts.scheme or not parts.netloc:
        raise ModelClientError("模型地址必须是完整 URL，例如 https://api.example.com/v1。")
    if parts.username or parts.password:
        raise ModelClientError("模型地址不能包含用户名或密码。")
    if parts.query or parts.fragment:
        raise ModelClientError("模型地址不能包含查询参数或片段。")
    hostname = parts.hostname or ""
    if parts.scheme == "https":
        return
    if parts.scheme == "http" and hostname in LOCAL_HTTP_HOSTS:
        return
    raise ModelClientError("模型地址必须使用 HTTPS；仅本机 localhost/127.0.0.1 调试可使用 HTTP。")


def _chat_completions_url(base_url: str) -> str:
    trimmed = base_url.strip().rstrip("/")
    if trimmed.endswith("/chat/completions"):
        return trimmed
    return f"{trimmed}/chat/completions"


def _extract_message_content(data: dict[str, Any]) -> str:
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return ""
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(_content_part_text(part) for part in content)
    return ""


def _content_part_text(part: Any) -> str:
    if isinstance(part, dict):
        value = part.get("text", "")
        return value if isinstance(value, str) else ""
    return ""


def redacted_url(url: str) -> str:
    """Return a URL without query parameters for safe display."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
