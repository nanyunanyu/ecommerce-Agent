"""Command-line interface for the ecommerce operations agent."""

from __future__ import annotations

import argparse
from pathlib import Path

from .analytics import EcommerceAnalyzer
from .data_loader import DEFAULT_DATA_PATH, SalesDataError, load_sales_data

EXAMPLE_QUESTIONS = [
    "整体经营情况怎么样？",
    "最近营收趋势如何？",
    "哪些品类表现最好？",
    "哪些地区退货风险高？",
    "折扣对经营有什么影响？",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ecommerce operations diagnosis agent for sales CSV data.",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=DEFAULT_DATA_PATH,
        help="Path to the ecommerce sales CSV file.",
    )
    parser.add_argument(
        "--question",
        "-q",
        help="Ask one business question and print the diagnosis.",
    )
    parser.add_argument(
        "--interactive",
        "-i",
        action="store_true",
        help="Start an interactive question loop.",
    )
    parser.add_argument(
        "--examples",
        action="store_true",
        help="Print example questions and exit.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.examples:
        print("可以尝试这些问题：")
        for question in EXAMPLE_QUESTIONS:
            print(f"- {question}")
        return 0

    try:
        analyzer = EcommerceAnalyzer(load_sales_data(args.data))
    except SalesDataError as exc:
        parser.error(str(exc))

    if args.interactive:
        return _interactive_loop(analyzer)

    question = args.question or "整体经营情况怎么样？"
    answer = analyzer.answer(question)
    print(answer.text)
    return 0


def _interactive_loop(analyzer: EcommerceAnalyzer) -> int:
    print("电商经营诊断 Agent 已启动。输入问题，或输入 exit 退出。")
    print("示例：" + " / ".join(EXAMPLE_QUESTIONS[:3]))
    while True:
        try:
            question = input("\n问题> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if question.lower() in {"exit", "quit", "q", "退出"}:
            return 0
        answer = analyzer.answer(question)
        print("\n" + answer.text)


if __name__ == "__main__":
    raise SystemExit(main())
