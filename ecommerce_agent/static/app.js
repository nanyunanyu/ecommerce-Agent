const charts = {};
const HISTORY_KEY = "ecommerce_agent_chat_history";
const MAX_HISTORY_ITEMS = 50;
let chatHistory = [];

window.addEventListener("DOMContentLoaded", () => {
  const kpiGrid = document.querySelector("#kpiGrid");
  if (!kpiGrid) {
    return;
  }

  chatHistory = loadHistory();
  bindQuestionForm();
  bindExampleChips();
  bindHistoryActions();
  renderHistory();
  loadDashboard();
});

async function loadDashboard() {
  try {
    const response = await fetch("/api/dashboard");
    if (!response.ok) {
      throw new Error(await response.text());
    }
    const dashboard = await response.json();
    renderKpis(dashboard.kpis);
    renderDateRange(dashboard.summary);
    renderModelStatus(dashboard.model);
    renderCharts(dashboard.charts);
    renderRiskTable(dashboard.risk_segments);
  } catch (error) {
    showStatus(`看板加载失败：${error.message}`, true);
  }
}

function renderKpis(kpis) {
  const grid = document.querySelector("#kpiGrid");
  grid.innerHTML = kpis
    .map((kpi) => `
      <article class="kpi-card">
        <div class="kpi-label">${escapeHtml(kpi.label)}</div>
        <div class="kpi-value">${escapeHtml(kpi.formatted)}</div>
      </article>
    `)
    .join("");
}

function renderDateRange(summary) {
  const dateRange = document.querySelector("#dateRange");
  dateRange.textContent = `${summary.date_start} → ${summary.date_end} · ${formatNumber(summary.records)} records`;
}

function renderModelStatus(model) {
  const title = document.querySelector("#modelStatusTitle");
  const text = document.querySelector("#modelStatusText");
  const row = document.querySelector("#modelStatusRow");
  if (!title || !text || !row) {
    return;
  }

  const status = model?.status || "local_only";
  title.textContent = status === "enabled" ? "模型增强已启用" : status === "invalid" ? "模型配置异常" : "本地分析模式";
  text.textContent = model?.message || "当前使用本地确定性分析。";
  row.classList.toggle("danger", status === "invalid");
}

function renderCharts(chartsPayload) {
  const monthly = chartsPayload.monthly_revenue;
  createOrReplaceChart("monthlyRevenueChart", {
    type: "line",
    data: {
      labels: monthly.labels,
      datasets: [
        {
          label: "营收",
          data: monthly.revenue,
          borderColor: "#ff8fbd",
          backgroundColor: "rgba(255, 214, 232, 0.44)",
          fill: true,
          tension: 0.34,
          pointRadius: 2,
          yAxisID: "y",
        },
        {
          label: "退货率",
          data: monthly.return_rate.map((value) => value * 100),
          borderColor: "#75b8f2",
          backgroundColor: "rgba(205, 231, 255, 0.32)",
          tension: 0.34,
          pointRadius: 2,
          yAxisID: "y1",
        },
      ],
    },
    options: lineOptions(),
  });

  createBarChart("categoryRevenueChart", chartsPayload.category_revenue, "品类营收", "#b8f2e6", formatCurrency);
  createBarChart("regionRevenueChart", chartsPayload.region_revenue, "地区营收", "#ddd6ff", formatCurrency);
  createBarChart("categoryReturnChart", chartsPayload.category_return_rate, "品类退货率", "#ffd7ba", formatPercentAxis);
}

function createBarChart(canvasId, series, label, color, formatter) {
  createOrReplaceChart(canvasId, {
    type: "bar",
    data: {
      labels: series.labels,
      datasets: [
        {
          label,
          data: series.values,
          borderRadius: 12,
          borderSkipped: false,
          backgroundColor: color,
        },
      ],
    },
    options: barOptions(formatter),
  });
}

function createOrReplaceChart(canvasId, config) {
  const canvas = document.querySelector(`#${canvasId}`);
  if (!canvas || typeof Chart === "undefined") {
    return;
  }
  if (charts[canvasId]) {
    charts[canvasId].destroy();
  }
  charts[canvasId] = new Chart(canvas, config);
}

function lineOptions() {
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { labels: { color: "#7d849b" } },
      tooltip: {
        callbacks: {
          label: (context) => context.dataset.yAxisID === "y1"
            ? `${context.dataset.label}: ${context.parsed.y.toFixed(1)}%`
            : `${context.dataset.label}: ${formatCurrency(context.parsed.y)}`,
        },
      },
    },
    scales: {
      x: { ticks: { color: "#7d849b", maxRotation: 0 }, grid: { color: "rgba(126, 137, 166, 0.08)" } },
      y: { ticks: { color: "#7d849b", callback: (value) => compactCurrency(value) }, grid: { color: "rgba(126, 137, 166, 0.12)" } },
      y1: { position: "right", ticks: { color: "#75b8f2", callback: (value) => `${value}%` }, grid: { drawOnChartArea: false } },
    },
  };
}

function barOptions(formatter) {
  return {
    indexAxis: "y",
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: { callbacks: { label: (context) => formatter(context.parsed.x) } },
    },
    scales: {
      x: { ticks: { color: "#7d849b", callback: (value) => formatter(value) }, grid: { color: "rgba(126, 137, 166, 0.1)" } },
      y: { ticks: { color: "#3d405b" }, grid: { display: false } },
    },
  };
}

function renderRiskTable(segments) {
  const body = document.querySelector("#riskTable");
  body.innerHTML = segments
    .map((segment) => `
      <tr>
        <td>${escapeHtml(segment.product_category)}</td>
        <td>${escapeHtml(segment.rating_band)}</td>
        <td>${escapeHtml(segment.delivery_band)}</td>
        <td>${escapeHtml(segment.discount_band)}</td>
        <td>${formatNumber(segment.orders)}</td>
        <td>${formatPercent(segment.return_rate)}</td>
      </tr>
    `)
    .join("");
}

function bindQuestionForm() {
  const form = document.querySelector("#questionForm");
  const button = document.querySelector("#askButton");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = document.querySelector("#question").value.trim();
    if (!question) {
      showStatus("请输入一个经营问题。", true);
      return;
    }

    button.disabled = true;
    showStatus("正在生成诊断…", false);
    try {
      const response = await fetch("/api/answer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.detail || "请求失败");
      }
      renderAnswer(payload);
      saveHistoryItem(question, payload);
    } catch (error) {
      showStatus(error.message, true);
    } finally {
      button.disabled = false;
    }
  });
}

function bindExampleChips() {
  document.querySelectorAll(".example-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelector("#question").value = chip.dataset.question;
      document.querySelector("#question").focus();
    });
  });
}

function bindHistoryActions() {
  const clearButton = document.querySelector("#clearHistoryButton");
  if (!clearButton) {
    return;
  }
  clearButton.addEventListener("click", () => {
    chatHistory = [];
    persistHistory(chatHistory);
    renderHistory();
    showStatus("已清空当前浏览器的对话历史。", false);
  });
}

function renderAnswer(payload) {
  const routeBadge = document.querySelector("#routeBadge");
  const answerCard = document.querySelector("#answerCard");
  const localDetails = document.querySelector("#localDetails");
  const localAnswer = document.querySelector("#localAnswer");
  const statusText = payload.model_status === "enhanced"
    ? "模型增强回答已生成。"
    : payload.model_status === "enhancement_failed"
      ? payload.error
      : "已显示本地分析结果。";

  routeBadge.textContent = payload.route;
  answerCard.innerHTML = "";
  const title = document.createElement("h3");
  title.textContent = payload.model_status === "enhanced" ? "模型增强诊断" : "本地确定性诊断";
  const content = document.createElement("div");
  content.className = "markdown-body";
  content.innerHTML = renderMarkdown(payload.model_answer || payload.local_answer);
  answerCard.append(title, content);

  localAnswer.textContent = payload.local_answer;
  localDetails.hidden = false;
  showStatus(statusText, payload.model_status === "enhancement_failed");
}

function saveHistoryItem(question, payload) {
  const answer = payload.model_answer || payload.local_answer;
  const item = {
    id: `${Date.now()}-${Math.floor(Math.random() * 100000)}`,
    question,
    route: payload.route,
    answer,
    local_answer: payload.local_answer,
    model_status: payload.model_status,
    used_model: payload.used_model,
    error: payload.error,
    created_at: new Date().toISOString(),
  };
  chatHistory = [item, ...chatHistory].slice(0, MAX_HISTORY_ITEMS);
  persistHistory(chatHistory);
  renderHistory();
}

function renderHistory() {
  const list = document.querySelector("#historyList");
  const count = document.querySelector("#historyCount");
  if (count) {
    count.textContent = `当前浏览器 ${chatHistory.length} 条记录`;
  }
  if (!list) {
    return;
  }
  if (!chatHistory.length) {
    list.innerHTML = `<p class="empty-history">暂无历史。提问后会自动保存在当前浏览器。</p>`;
    return;
  }
  list.innerHTML = chatHistory.map((item) => `
    <div class="history-item" data-id="${escapeHtml(item.id)}">
      <button type="button" class="history-restore" data-id="${escapeHtml(item.id)}">
        <div class="history-question">${escapeHtml(item.question)}</div>
        <div class="history-meta">
          <span>${escapeHtml(statusLabel(item.model_status))}</span>
          <span>${escapeHtml(formatTime(item.created_at))}</span>
        </div>
      </button>
      <button type="button" class="history-delete" data-id="${escapeHtml(item.id)}" title="删除该记录" aria-label="删除该记录">×</button>
    </div>
  `).join("");
  list.querySelectorAll(".history-restore").forEach((button) => {
    button.addEventListener("click", () => restoreHistoryItem(button.dataset.id));
  });
  list.querySelectorAll(".history-delete").forEach((button) => {
    button.addEventListener("click", () => deleteHistoryItem(button.dataset.id));
  });
}

function deleteHistoryItem(id) {
  const next = chatHistory.filter((entry) => entry.id !== id);
  if (next.length === chatHistory.length) {
    return;
  }
  chatHistory = next;
  persistHistory(chatHistory);
  renderHistory();
  showStatus("已删除该条本地历史记录。", false);
}

function restoreHistoryItem(id) {
  const item = chatHistory.find((entry) => entry.id === id);
  if (!item) {
    return;
  }
  document.querySelector("#question").value = item.question;
  renderAnswer({
    route: item.route,
    local_answer: item.local_answer,
    model_answer: item.used_model ? item.answer : null,
    used_model: item.used_model,
    model_status: item.model_status,
    error: item.error,
  });
  showStatus("已从本地历史恢复该问答。", false);
}

function loadHistory() {
  try {
    const raw = window.localStorage.getItem(HISTORY_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.slice(0, MAX_HISTORY_ITEMS) : [];
  } catch (_error) {
    showStatus("当前浏览器无法读取本地历史，问答仍可正常使用。", true);
    return [];
  }
}

function persistHistory(history) {
  try {
    window.localStorage.setItem(HISTORY_KEY, JSON.stringify(history));
  } catch (_error) {
    showStatus("当前浏览器无法保存本地历史，问答仍可正常使用。", true);
  }
}

function statusLabel(status) {
  if (status === "enhanced") {
    return "模型增强";
  }
  if (status === "enhancement_failed") {
    return "回退本地";
  }
  return "本地分析";
}

function formatTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "刚刚";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function showStatus(message, isError) {
  const status = document.querySelector("#answerStatus");
  if (!status) {
    return;
  }
  status.textContent = message || "";
  status.classList.toggle("error", Boolean(isError));
}

function formatCurrency(value) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(value);
}

function compactCurrency(value) {
  if (Math.abs(value) >= 1_000_000) {
    return `$${(value / 1_000_000).toFixed(1)}M`;
  }
  if (Math.abs(value) >= 1_000) {
    return `$${(value / 1_000).toFixed(0)}K`;
  }
  return `$${value}`;
}

function formatNumber(value) {
  return new Intl.NumberFormat("en-US").format(value);
}

function formatPercent(value) {
  return `${(value * 100).toFixed(1)}%`;
}

function formatPercentAxis(value) {
  return `${(value * 100).toFixed(1)}%`;
}

function renderMarkdown(text) {
  const raw = String(text ?? "");
  const fallback = `<p>${escapeHtml(raw).replaceAll("\n", "<br>")}</p>`;
  const marked = window.marked;
  const purify = window.DOMPurify;
  if (!marked || !purify || typeof purify.sanitize !== "function") {
    return fallback;
  }
  try {
    let html;
    if (typeof marked.parse === "function") {
      html = marked.parse(raw, { breaks: true, gfm: true });
    } else if (typeof marked === "function") {
      html = marked(raw, { breaks: true, gfm: true });
    } else {
      return fallback;
    }
    return purify.sanitize(html);
  } catch (_error) {
    return fallback;
  }
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
