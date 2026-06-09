# Web 版电商经营诊断 Agent 优化设计

## Context

当前项目已经有一个可正常显示的 FastAPI Web 看板，包含 KPI、图表、退货风险表和经营问答。用户希望在现有基础上做三项优化：

1. 模型地址、API Key、模型名改为后端本地配置，前端不再显示配置表单，普通用户可直接提问。
2. 前端从当前深色作战台风格改为马卡龙配色。
3. 对话历史保存在用户本地浏览器中。

本次优化目标是提升使用体验和安全边界：密钥不暴露在前端；界面更柔和、亲和；用户刷新页面后仍能看到自己的历史问答。

## Recommended Approach

采用“后端本地配置 + 前端无配置表单 + 浏览器 localStorage 历史”的方案。

- 后端读取项目本地配置文件 `model_config.local.json`。
- 提供可提交的示例文件 `model_config.example.json`。
- 将真实配置文件加入 `.gitignore`，避免误提交 API Key。
- `/api/answer` 不再接收 `base_url`、`api_key`、`model` 字段，而是从后端 app state 或配置加载器获取模型配置。
- 前端只保留用户提问入口，不显示模型配置。
- 前端将问答历史保存到浏览器 `localStorage`，不会发送到后端持久化。
- 视觉主题改为浅色马卡龙仪表盘。

## Backend Design

### Configuration File

新增 `model_config.example.json`：

```json
{
  "base_url": "https://api.example.com/v1",
  "api_key": "replace-with-your-api-key",
  "model": "your-model-name"
}
```

用户本地创建 `model_config.local.json`：

```json
{
  "base_url": "https://api.example.com/v1",
  "api_key": "真实密钥",
  "model": "真实模型名"
}
```

新增 `.gitignore`，至少包含：

```text
model_config.local.json
__pycache__/
*.pyc
.superpowers/
```

### Config Loader

新增或扩展一个小模块，例如 `ecommerce_agent/model_config.py`。

职责：

- 读取项目根目录的 `model_config.local.json`。
- 如果文件不存在，返回 `None`，系统进入纯本地分析模式。
- 如果文件存在但 JSON 无效或字段不完整，返回可读错误，不让应用崩溃。
- 复用 `llm_client.ModelConfig.from_values()` 做 URL 和字段校验。
- 不打印 API Key，不在错误消息中回显 API Key。

### Web App State

扩展 `ecommerce_agent/web.py` 的 `AppState`：

```python
@dataclass(frozen=True)
class AppState:
    data: pd.DataFrame | None
    analyzer: EcommerceAnalyzer | None
    model_config: ModelConfig | None = None
    model_config_error: str | None = None
    load_error: str | None = None
```

`_load_state()` 同时加载数据集和模型配置：

- 数据加载失败：页面显示数据错误。
- 模型配置不存在：页面显示“本地分析模式”。
- 模型配置有效：页面显示“模型增强已启用”。
- 模型配置无效：页面显示“模型配置异常，已回退本地分析”。

### API Contract

`POST /api/answer` 请求体变为：

```json
{
  "question": "最近营收趋势如何？"
}
```

后端流程：

1. 校验问题非空。
2. 调用 `EcommerceAnalyzer.answer(question)` 得到本地分析。
3. 如果后端有有效 `model_config`，调用模型生成增强回答。
4. 如果没有模型配置或模型调用失败，返回本地分析。

响应仍保留当前状态契约：

```json
{
  "route": "trend",
  "local_answer": "...",
  "model_answer": "...或 null",
  "used_model": true,
  "model_status": "enhanced | local_only | enhancement_failed",
  "error": null
}
```

新增 `GET /api/model-status` 或将模型状态放入 `GET /api/dashboard`：

```json
{
  "status": "enabled | local_only | invalid",
  "message": "模型增强已启用"
}
```

推荐放入 `GET /api/dashboard`，减少前端额外请求。

## Frontend Design

### Layout Changes

删除现有模型配置卡片：

- 移除模型地址输入框。
- 移除模型名输入框。
- 移除 API Key 输入框。
- 移除相关安全提示文案。

替换为“Agent 状态”卡片：

- 数据集状态：默认数据集已就绪。
- 模型状态：模型增强已启用 / 本地分析模式 / 模型配置异常。
- 历史状态：本浏览器已保存 N 条对话。

问答区保持原有位置，但更强调“直接提问”：

- 示例问题按钮保留。
- 文案改为“直接询问经营问题，系统会自动使用后端模型配置”。
- 若模型不可用，提示“已回退本地确定性分析”。

### Macaron Visual Theme

整体视觉方向：浅色、柔和、轻盈，但仍像经营工具而不是玩具页面。

建议颜色变量：

```css
:root {
  --bg: #fff8f2;
  --panel: rgba(255, 255, 255, 0.78);
  --text: #3d405b;
  --muted: #7b8198;
  --mint: #b8f2e6;
  --pink: #ffd6e8;
  --blue: #cde7ff;
  --lavender: #ddd6ff;
  --lemon: #fff3b0;
  --peach: #ffd7ba;
  --line: rgba(129, 140, 170, 0.22);
}
```

Implementation notes:

- 背景使用奶油白到淡粉、淡蓝的柔和渐变。
- 卡片使用半透明白色、轻阴影、大圆角。
- KPI 卡片使用不同马卡龙色点缀。
- 图表颜色改为粉、蓝、薄荷、淡紫、鹅黄。
- 按钮使用粉蓝或薄荷渐变。
- 错误提示用柔和珊瑚色，不使用强烈红色。
- 文本保持足够对比度，避免浅色主题可读性不足。

## Local Chat History

前端使用 `localStorage` 保存历史：

```text
ecommerce_agent_chat_history
```

每条记录结构：

```json
{
  "id": "timestamp-or-random-id",
  "question": "最近营收趋势如何？",
  "route": "trend",
  "answer": "展示给用户的回答",
  "local_answer": "本地确定性分析",
  "model_status": "enhanced",
  "used_model": true,
  "error": null,
  "created_at": "2026-06-06T..."
}
```

前端行为：

- 页面加载时读取 localStorage，渲染历史列表。
- 每次成功提交问题后，将记录追加到历史。
- 历史最多保留最近 50 条，避免 localStorage 过大。
- 点击历史项时，恢复该问题和回答显示。
- 提供“清空历史”按钮。
- 不把历史发送给后端，也不写服务器文件。

## Error Handling

- `model_config.local.json` 不存在：正常运行，`model_status=local_only`。
- 配置文件 JSON 无效：页面显示模型配置异常，但仍允许本地分析。
- 配置字段不完整：页面显示模型配置异常，但仍允许本地分析。
- 模型调用失败：回答返回本地分析，前端提示增强失败原因。
- localStorage 不可用：前端仍可问答，只是不保存历史，并显示轻量提示。

## Files to Modify

新增：

- `.gitignore`
- `model_config.example.json`
- `ecommerce_agent/model_config.py`

修改：

- `ecommerce_agent/web.py`
- `ecommerce_agent/templates/dashboard.html`
- `ecommerce_agent/static/app.css`
- `ecommerce_agent/static/app.js`
- `tests/test_web.py`
- `README.md`

现有核心分析文件保持不变，除非测试发现必须调整：

- `ecommerce_agent/analytics.py`
- `ecommerce_agent/data_loader.py`
- `ecommerce_agent/dashboard.py`
- `ecommerce_agent/llm_client.py`

## Testing Plan

自动化测试：

- `python -m unittest discover -s tests -v`

新增/调整测试覆盖：

1. 无 `model_config.local.json` 时，`POST /api/answer` 返回 `local_only`。
2. 注入有效 `model_config` 时，`POST /api/answer` 调用模型客户端并返回 `enhanced`。
3. 注入无效模型配置时，API 回退本地分析并返回 `enhancement_failed` 或 dashboard model status 为 invalid。
4. `GET /api/dashboard` 返回模型状态字段。
5. 前端请求体不再包含 `base_url`、`api_key`、`model`。

手动验证：

1. 创建 `model_config.local.json`。
2. 启动：
   ```bash
   python -m uvicorn ecommerce_agent.web:app --host 127.0.0.1 --port 8000
   ```
3. 打开 `http://127.0.0.1:8000`。
4. 确认前端不显示模型配置表单。
5. 确认马卡龙配色生效。
6. 直接提问，确认可得到模型增强或本地回退回答。
7. 刷新页面，确认历史仍在浏览器里。
8. 点击清空历史，确认 localStorage 被清理。

## Out of Scope

本次不做：

- 用户登录。
- 后端会话数据库。
- 多用户隔离。
- 云端同步对话历史。
- 前端编辑后端模型配置。
- 多模型切换 UI。

## Self-Review

- 无 TBD/TODO 占位。
- 架构与用户确认的选择一致：项目本地配置文件 + 浏览器 localStorage 历史 + 马卡龙主题。
- 明确了密钥不在前端显示、不进入 localStorage、不提交到仓库。
- 明确了模型配置缺失、无效和调用失败的回退行为。
- 范围足够聚焦，可作为单次实现计划执行。
