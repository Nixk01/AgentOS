"""Command line entry point: ``agentos demo`` and ``agentos benchmark``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from . import __version__
from .core import AgentOS
from .eval.datasets import REFERENCE_NOW, incident_task
from .eval.harness import compare


def _demo(budget: int) -> int:
    task = incident_task()
    agent = AgentOS(budget, clock=lambda: REFERENCE_NOW)
    result = agent.prepare_context(task.query, task.sources, task.policy)
    print(f"Query: {task.query}\n")
    print(result.explain(max_lines=25))
    print("\n--- context delivered to your LLM ---\n")
    print(result.context)
    return 0


def _benchmark(budgets: Sequence[int], as_json: bool) -> int:
    report = compare(budgets=budgets)
    if as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report.to_markdown())
        print(
            "Synthetic data: shows the mechanism on controlled inputs, not performance on yours.\n"
            "Coverage/leaks are context-level; no LLM is called."
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentos", description=__doc__)
    parser.add_argument("--version", action="version", version=f"agentos {__version__}")
    sub = parser.add_subparsers(dest="command")

    demo = sub.add_parser("demo", help="run the built-in incident example offline")
    demo.add_argument("--budget", type=int, default=300, help="token budget (default 300)")

    bench = sub.add_parser("benchmark", help="compare naive baseline vs AgentOS (synthetic data)")
    bench.add_argument("--budgets", type=int, nargs="+", default=[150, 300, 600])
    bench.add_argument("--json", action="store_true", help="emit JSON instead of a table")

    args = parser.parse_args(argv)
    if args.command == "demo":
        return _demo(args.budget)
    if args.command == "benchmark":
        return _benchmark(args.budgets, args.json)
    parser.print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
