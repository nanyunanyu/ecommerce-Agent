# 电商经营诊断 Agent

这是一个基于 `synthetic_ecommerce_sales_2025.csv` 的本地电商经营诊断 Agent。它支持命令行和 Web 两种方式，能够用中文问题快速获得销售总览、趋势、品类、地区、折扣、客户体验和退货风险诊断。

## 数据集

默认读取当前目录下的：

```text
synthetic_ecommerce_sales_2025.csv
```

核心字段包括：

- `order_id`、`customer_id`
- `product_category`、`product_price`、`quantity`
- `order_date`、`region`、`payment_method`
- `delivery_days`、`is_returned`、`customer_rating`
- `discount_percent`、`revenue`

## 安装依赖

```bash
pip install -r requirements.txt
```

## 后端模型配置

模型地址、API Key 和模型名由后端本地配置文件管理，前端页面不会展示这些配置，也不会保存密钥。

复制示例文件：

```bash
copy model_config.example.json model_config.local.json
```

或在 macOS / Linux / Git Bash 中使用：

```bash
cp model_config.example.json model_config.local.json
```

编辑 `model_config.local.json`：

```json
{
  "base_url": "https://api.example.com/v1",
  "api_key": "你的真实密钥",
  "model": "你的模型名"
}
```

说明：

- `model_config.local.json` 已加入 `.gitignore`，避免误提交密钥。
- 如果不创建 `model_config.local.json`，系统仍可运行，并自动使用本地确定性分析。
- 如果配置文件无效，Web 页面会显示模型配置异常，并回退到本地分析。
- 模型接口按 OpenAI-compatible Chat Completions 协议调用：后端会自动拼接 `/chat/completions`；如果你填的是完整 `/chat/completions` 地址，也会直接使用。
- 为避免把密钥发到不安全地址，模型地址默认必须是 HTTPS；只有 `localhost`、`127.0.0.1`、`::1` 本机调试地址允许 HTTP。
- 模型地址不能包含用户名、密码、查询参数或 URL 片段。
- 使用外部模型服务时，用户问题、本地确定性分析结果，以及精简后的聚合看板上下文（KPI、月度营收、Top 品类/地区、退货风险分层等）会发送给该模型服务。

## Web 看板

启动本地 Web 应用：

```bash
python -m uvicorn ecommerce_agent.web:app --host 127.0.0.1 --port 8000
```

然后访问：

```text
http://127.0.0.1:8000
```

Web 页面包含：

- 马卡龙浅色主题看板。
- KPI 卡片：总营收、订单数、销量、客单价、退货率、评分、配送。
- 图表：月度营收趋势、品类营收、地区营收、品类退货率。
- 退货风险分层表：按品类、评分段、配送段、折扣段展示高风险组合。
- 经营问答：用户直接提问，系统自动使用后端模型配置或本地回退。
- 本地对话历史：历史保存在当前浏览器 localStorage 中，不写入后端文件。

### 对话历史

Web 前端使用浏览器本地存储保存最近 50 条问答：

```text
ecommerce_agent_chat_history
```

特点：

- 刷新页面后仍可查看历史。
- 点击历史记录可以恢复当时的问题和回答。
- 可在页面中清空历史。
- 历史不发送到后端持久化，也不会写入项目文件。

## 命令行使用方式

查看默认经营总览：

```bash
python main.py
```

问一个问题：

```bash
python main.py --question "哪些品类退货风险最高？"
python main.py -q "最近营收趋势如何？"
python main.py -q "折扣对经营有什么影响？"
```

进入交互模式：

```bash
python main.py --interactive
```

查看示例问题：

```bash
python main.py --examples
```

## 当前能力

- 经营总览：总营收、订单数、销量、客单价、评分、配送、退货率。
- 趋势诊断：月度营收、峰值月份、近期变化、环比下滑月份。
- 品类诊断：品类营收排行、退货率、评分表现。
- 区域诊断：地区营收排行、配送时长、退货率。
- 折扣诊断：折扣带营收、退货率和折扣/营收相关性。
- 客户体验诊断：评分、配送天数和退货之间的关系。
- 轻量退货风险分析：按品类、评分段、配送段、折扣段找高风险分层。
- Web 看板：结构化 KPI、图表、风险分层、浏览器问答和本地历史。
- 模型增强：后端读取本地模型配置，将本地分析结果交给模型整理成更自然的运营建议。

## 设计说明

核心分析仍然是确定性的：`ecommerce_agent.analytics.EcommerceAnalyzer` 用规则识别问题意图，再调用 pandas 分析函数生成中文诊断。Web 层只是新的使用界面，复用同一套数据加载和分析逻辑。

模型调用是可选增强层：后端会先生成本地分析结果，再把问题、分析结果和精简看板上下文发送给后端配置的模型服务。模型不可用、配置缺失或配置无效时，系统会回退到本地分析结果。

## 测试

```bash
python -m unittest discover -s tests -v
```
