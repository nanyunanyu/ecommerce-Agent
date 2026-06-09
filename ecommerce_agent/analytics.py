"""Deterministic ecommerce analysis used by the command-line agent."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import pandas as pd


@dataclass(frozen=True)
class Answer:
    """A rendered answer and the analysis route that produced it."""

    route: str
    text: str


class EcommerceAnalyzer:
    """Analyze ecommerce sales data and answer common business questions."""

    def __init__(self, data: pd.DataFrame) -> None:
        if data.empty:
            raise ValueError("Sales data is empty")
        self.data = data.copy()

    def answer(self, question: str) -> Answer:
        """Route a user question to the best available analysis."""
        normalized = question.lower().strip()
        if not normalized:
            return Answer("overview", self.overview())

        if _contains_any(normalized, ["退货", "return", "risk", "风险"]):
            return Answer("return_risk", self.return_risk_report())
        if _contains_any(normalized, ["趋势", "trend", "monthly", "month", "月份", "增长", "下滑"]):
            return Answer("trend", self.trend_report())
        if _contains_any(normalized, ["品类", "category", "类目", "产品"]):
            return Answer("category", self.category_report())
        if _contains_any(normalized, ["地区", "region", "区域", "市场"]):
            return Answer("region", self.region_report())
        if _contains_any(normalized, ["折扣", "discount", "优惠"]):
            return Answer("discount", self.discount_report())
        if _contains_any(normalized, ["评分", "rating", "满意", "delivery", "履约", "配送"]):
            return Answer("experience", self.customer_experience_report())
        return Answer("overview", self.overview())

    def overview(self) -> str:
        total_revenue = self.data["revenue"].sum()
        total_orders = len(self.data)
        total_units = self.data["quantity"].sum()
        avg_order_value = total_revenue / total_orders
        return_rate = self.data["is_returned"].mean()
        avg_rating = self.data["customer_rating"].mean()
        avg_delivery = self.data["delivery_days"].mean()
        date_min = self.data["order_date"].min().date()
        date_max = self.data["order_date"].max().date()

        best_categories = self._group_summary("product_category").head(3)
        best_regions = self._group_summary("region").head(3)
        risky_categories = self._group_summary("product_category", sort_by="return_rate").head(3)

        lines = [
            "经营诊断总览",
            f"- 数据范围：{date_min} 至 {date_max}，共 {total_orders:,} 笔订单。",
            f"- 总营收：{_money(total_revenue)}；销量：{int(total_units):,} 件；客单价：{_money(avg_order_value)}。",
            f"- 平均评分：{avg_rating:.2f}/5；平均配送：{avg_delivery:.1f} 天；退货率：{return_rate:.1%}。",
            "- 收入贡献最高的品类：" + _format_group_list(best_categories, "product_category", "revenue"),
            "- 收入贡献最高的地区：" + _format_group_list(best_regions, "region", "revenue"),
            "- 退货率偏高的品类：" + _format_group_list(risky_categories, "product_category", "return_rate", percent=True),
            "建议：优先复盘高收入品类的折扣效率，同时对退货率高的品类检查配送时长、评分和促销力度。",
        ]
        return "\n".join(lines)

    def trend_report(self) -> str:
        monthly = (
            self.data.groupby("year_month", as_index=False)
            .agg(revenue=("revenue", "sum"), orders=("order_id", "count"), return_rate=("is_returned", "mean"))
            .sort_values("year_month")
        )
        monthly["revenue_change"] = monthly["revenue"].pct_change()
        top_month = monthly.sort_values("revenue", ascending=False).iloc[0]
        recent = monthly.tail(6)
        recent_change = _safe_pct_change(recent["revenue"].iloc[0], recent["revenue"].iloc[-1])
        weakest = monthly.dropna(subset=["revenue_change"]).sort_values("revenue_change").head(3)

        lines = [
            "营收趋势诊断",
            f"- 峰值月份：{top_month['year_month']}，营收 {_money(top_month['revenue'])}，订单 {int(top_month['orders']):,} 笔。",
            f"- 最近 6 个月营收变化：{recent_change:+.1%}。",
            "- 最近 6 个月走势：" + _format_months(recent),
            "- 环比下滑最明显月份：" + _format_declines(weakest),
            "建议：把峰值月份拆到品类和地区层面复盘；对下滑月份检查是否存在退货率上升或折扣减少。",
        ]
        return "\n".join(lines)

    def category_report(self) -> str:
        summary = self._group_summary("product_category")
        best = summary.head(5)
        worst_rating = summary.sort_values("avg_rating").head(3)
        high_return = summary.sort_values("return_rate", ascending=False).head(3)

        lines = [
            "品类经营诊断",
            "- 营收 Top 5：" + _format_group_list(best, "product_category", "revenue"),
            "- 退货率最高：" + _format_group_list(high_return, "product_category", "return_rate", percent=True),
            "- 评分较低：" + _format_group_list(worst_rating, "product_category", "avg_rating", suffix="/5"),
            "建议：把高营收但高退货的品类列为第一优先级；低评分品类需要看商品描述、质量和履约承诺是否一致。",
        ]
        return "\n".join(lines)

    def region_report(self) -> str:
        summary = self._group_summary("region")
        best = summary.head(5)
        high_delivery = summary.sort_values("avg_delivery_days", ascending=False).head(3)
        high_return = summary.sort_values("return_rate", ascending=False).head(3)

        lines = [
            "区域经营诊断",
            "- 营收 Top 5：" + _format_group_list(best, "region", "revenue"),
            "- 配送较慢地区：" + _format_group_list(high_delivery, "region", "avg_delivery_days", suffix=" 天"),
            "- 退货率较高地区：" + _format_group_list(high_return, "region", "return_rate", percent=True),
            "建议：区域策略不要只看营收，退货率和配送天数一起看；配送慢且退货高的地区适合先优化物流承诺和库存位置。",
        ]
        return "\n".join(lines)

    def discount_report(self) -> str:
        data = self.data.copy()
        data["discount_band"] = pd.cut(
            data["discount_percent"],
            bins=[-1, 0, 5, 10, 15, 20, 100],
            labels=["0%", "1-5%", "6-10%", "11-15%", "16-20%", "20%+"],
        )
        summary = (
            data.groupby("discount_band", observed=False)
            .agg(revenue=("revenue", "sum"), orders=("order_id", "count"), return_rate=("is_returned", "mean"), avg_rating=("customer_rating", "mean"))
            .reset_index()
            .sort_values("revenue", ascending=False)
        )
        best = summary.head(3)
        risky = summary.sort_values("return_rate", ascending=False).head(3)

        lines = [
            "折扣效率诊断",
            "- 营收贡献最高折扣带：" + _format_group_list(best, "discount_band", "revenue"),
            "- 退货率最高折扣带：" + _format_group_list(risky, "discount_band", "return_rate", percent=True),
            "- 折扣与营收相关系数：" + f"{self.data['discount_percent'].corr(self.data['revenue']):.2f}" + "。",
            "建议：如果高折扣带没有带来明显营收贡献，优先缩小促销范围；如果高折扣带退货率高，需要检查是否吸引了低意向订单。",
        ]
        return "\n".join(lines)

    def customer_experience_report(self) -> str:
        delivery_corr = _format_number(_safe_corr(self.data["delivery_days"], self.data["customer_rating"]))
        return_corr = _format_number(_safe_corr(self.data["customer_rating"], self.data["is_returned"]))
        slow = self.data[self.data["delivery_days"] >= self.data["delivery_days"].quantile(0.75)]
        fast = self.data[self.data["delivery_days"] <= self.data["delivery_days"].quantile(0.25)]

        lines = [
            "客户体验诊断",
            f"- 平均评分：{self.data['customer_rating'].mean():.2f}/5；平均配送：{self.data['delivery_days'].mean():.1f} 天。",
            f"- 配送天数与评分相关系数：{delivery_corr}；评分与退货相关系数：{return_corr}。",
            f"- 慢配送订单退货率：{_format_rate(slow['is_returned'].mean())}；快配送订单退货率：{_format_rate(fast['is_returned'].mean())}。",
            "建议：优先关注配送慢、评分低、退货高同时出现的品类/地区组合，这类问题通常比单点低评分更影响利润。",
        ]
        return "\n".join(lines)

    def return_risk_report(self) -> str:
        summary = self.return_risk_segments()
        risky = summary.head(8)
        overall = self.data["is_returned"].mean()
        category = self._group_summary("product_category", sort_by="return_rate").head(3)
        region = self._group_summary("region", sort_by="return_rate").head(3)

        lines = [
            "退货风险分析",
            f"- 全局退货率：{overall:.1%}。",
            "- 高风险品类：" + _format_group_list(category, "product_category", "return_rate", percent=True),
            "- 高风险地区：" + _format_group_list(region, "region", "return_rate", percent=True),
            "- 高风险分层：" + _format_risk_segments(risky),
            "建议：先对高风险分层抽样看订单详情；常见动作是收紧高风险促销、改善商品页预期、给慢配送地区更保守的到达承诺。",
        ]
        return "\n".join(lines)

    def return_risk_segments(self) -> pd.DataFrame:
        data = self.data.copy()
        data["rating_band"] = pd.cut(
            data["customer_rating"],
            bins=[0, 2.5, 3.5, 4.2, 5],
            labels=["low", "mid", "good", "great"],
            include_lowest=True,
        )
        data["delivery_band"] = pd.cut(
            data["delivery_days"],
            bins=[0, 3, 6, 10, 999],
            labels=["fast", "normal", "slow", "very_slow"],
            include_lowest=True,
        )
        data["discount_band"] = pd.cut(
            data["discount_percent"],
            bins=[-1, 0, 10, 20, 100],
            labels=["none", "light", "heavy", "extreme"],
        )
        summary = (
            data.groupby(["product_category", "rating_band", "delivery_band", "discount_band"], observed=True)
            .agg(orders=("order_id", "count"), return_rate=("is_returned", "mean"), revenue=("revenue", "sum"))
            .reset_index()
        )
        min_orders = max(5, int(len(data) * 0.003))
        return summary[summary["orders"] >= min_orders].sort_values(["return_rate", "orders"], ascending=[False, False])

    def _group_summary(self, column: str, sort_by: str = "revenue") -> pd.DataFrame:
        return (
            self.data.groupby(column)
            .agg(
                revenue=("revenue", "sum"),
                orders=("order_id", "count"),
                units=("quantity", "sum"),
                return_rate=("is_returned", "mean"),
                avg_rating=("customer_rating", "mean"),
                avg_delivery_days=("delivery_days", "mean"),
            )
            .reset_index()
            .sort_values(sort_by, ascending=False)
        )


def _contains_any(text: str, needles: Iterable[str]) -> bool:
    return any(needle in text for needle in needles)


def _money(value: float) -> str:
    return f"${value:,.2f}"


def _format_number(value: float) -> str:
    if pd.isna(value):
        return "样本不足"
    return f"{float(value):.2f}"


def _format_rate(value: float) -> str:
    if pd.isna(value):
        return "样本不足"
    return f"{float(value):.1%}"


def _format_group_list(
    frame: pd.DataFrame,
    label_column: str,
    value_column: str,
    *,
    percent: bool = False,
    suffix: str = "",
) -> str:
    items: list[str] = []
    for _, row in frame.iterrows():
        value = row[value_column]
        if value_column == "revenue":
            rendered = _money(float(value))
        elif percent:
            rendered = f"{float(value):.1%}"
        else:
            rendered = f"{float(value):.2f}{suffix}"
        items.append(f"{row[label_column]} {rendered}")
    return "；".join(items) + "。"


def _format_months(frame: pd.DataFrame) -> str:
    return "；".join(f"{row['year_month']} {_money(row['revenue'])}" for _, row in frame.iterrows()) + "。"


def _format_declines(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "没有足够月份计算环比。"
    return "；".join(f"{row['year_month']} {row['revenue_change']:+.1%}" for _, row in frame.iterrows()) + "。"


def _format_risk_segments(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "没有满足最小样本量的高风险分层。"
    items: list[str] = []
    for _, row in frame.iterrows():
        items.append(
            f"{row['product_category']} / 评分{row['rating_band']} / 配送{row['delivery_band']} / 折扣{row['discount_band']} "
            f"退货率{row['return_rate']:.1%}({int(row['orders'])}单)"
        )
    return "；".join(items) + "。"


def _safe_corr(left: pd.Series, right: pd.Series) -> float:
    if len(left) < 2 or len(right) < 2:
        return float("nan")
    if left.nunique(dropna=True) < 2 or right.nunique(dropna=True) < 2:
        return float("nan")
    return float(left.corr(right))


def _safe_pct_change(start: float, end: float) -> float:
    if start == 0:
        return 0.0
    return (end - start) / start
