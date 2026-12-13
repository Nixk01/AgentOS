from __future__ import annotations

import json
from datetime import datetime

import pytest

from agentos import CallableSource, ContextItem, InMemorySource
from agentos.cli import main
from agentos.eval.datasets import default_tasks
from agentos.eval.harness import compare


def test_bm25_ranks_relevant_first_and_normalizes():
    s = InMemorySource("kb")
    s.add("the payment gateway timed out", id="1")
    s.add("payment payment payment gateway gateway timeout", id="2")
    s.add("lunch menu", id="3")
    hits = s.retrieve("payment gateway timeout")
    assert hits[0].score == 1.0 and {h.id for h in hits} == {"1", "2"}
    assert all(0 < h.score <= 1 for h in hits)


def test_retrieve_edge_cases():
    s = InMemorySource("kb")
    assert s.retrieve("anything") == []
    s.add("hello world")
    assert s.retrieve("") == [] and s.retrieve("the a of") == []
    assert s.retrieve("hello", limit=0) == []


def test_naive_timestamps_become_utc():
    item = ContextItem(id="1", content="x", source="s", timestamp=datetime(2026, 1, 1))
    assert item.timestamp.tzinfo is not None


def test_source_requires_name():
    with pytest.raises(ValueError):
        InMemorySource("  ")


def test_callable_source_fills_defaults():
    src = CallableSource(
        "v", lambda q, n: [{"content": "hi"}, ContextItem(id="z", content="yo", source="")]
    )
    a, b = src.retrieve("q")
    assert a.source == "v" and a.id == "v-0" and b.source == "v"


def test_benchmark_has_no_leaks_with_agentos_and_is_deterministic():
    r1 = compare(default_tasks(), budgets=(200, 500), repeats=1)
    r2 = compare(default_tasks(), budgets=(200, 500), repeats=1)
    assert all(c.agentos.leaks == 0 for c in r1.comparisons)
    assert all(c.agentos.coverage == 1.0 for c in r1.comparisons)
    strip = lambda r: [(c.baseline.leaks, c.agentos.tokens, c.agentos.items) for c in r.comparisons]  # noqa: E731
    assert strip(r1) == strip(r2)
    assert any(c.baseline.leaks > 0 for c in r1.comparisons)  # the baseline really does leak here
    assert "| agentos |" in r1.to_markdown()


def test_cli_demo_and_version(capsys):
    assert main(["demo", "--budget", "200"]) == 0
    out = capsys.readouterr().out
    assert "context delivered" in out and "sk-live-" not in out
    with pytest.raises(SystemExit):
        main(["--version"])
    assert "agentos 0.1.0" in capsys.readouterr().out


def test_cli_benchmark_json(capsys):
    assert main(["benchmark", "--budgets", "200", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["comparisons"][0]["budget"] == 200


def test_cli_without_command_prints_help(capsys):
    assert main([]) == 0
    assert "usage" in capsys.readouterr().out.lower()
