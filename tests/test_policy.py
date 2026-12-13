from __future__ import annotations

import json
from datetime import timedelta

import pytest

import agentos.policy as policy_mod
from agentos import (
    SECRET_PATTERNS,
    AgentOS,
    BudgetOptimizer,
    CallableSource,
    ContextItem,
    ContextPolicy,
    InMemorySource,
    PolicyError,
    PolicyViolationError,
    load_policy,
)
from agentos.policy import EffectivePolicy, resolve_policy
from conftest import NOW


def item(content="x", source="s", labels=(), **kw) -> ContextItem:
    return ContextItem(id="i", content=content, source=source, labels=set(labels), **kw)


# ---- validation (fail closed on typos)


def test_unknown_field_is_rejected():
    with pytest.raises(ValueError):
        ContextPolicy(name="p", deny_source=["x"])  # typo of deny_sources


def test_invalid_regex_is_rejected():
    with pytest.raises(ValueError, match="invalid regex"):
        ContextPolicy(name="p", deny_patterns=["("])


def test_unsupported_when_key_is_rejected():
    with pytest.raises(ValueError, match="unsupported"):
        ContextPolicy(name="p", when={"user_role": "admin"})


# ---- semantics


def test_deny_wins_over_allow():
    p = EffectivePolicy([ContextPolicy(name="p", allow_sources=["s"], deny_labels=["secret"])])
    assert p.evaluate(item(source="s", labels=["secret"])).allowed is False
    assert p.evaluate(item(source="s")).allowed is True


def test_deny_in_any_matching_policy_wins():
    allow = ContextPolicy(name="a", allow_sources=["s"])
    deny = ContextPolicy(name="d", deny_sources=["s"])
    assert EffectivePolicy([allow, deny]).evaluate(item(source="s")).allowed is False


def test_allow_lists_intersect_across_policies():
    p1 = ContextPolicy(name="p1", allow_sources=["a", "b"])
    p2 = ContextPolicy(name="p2", allow_sources=["b", "c"])
    eff = EffectivePolicy([p1, p2])
    assert eff.source_allowed("b")[0] is True
    assert eff.source_allowed("a")[0] is False
    assert eff.source_allowed("c")[0] is False


def test_glob_matching_for_sources_and_labels():
    eff = EffectivePolicy([ContextPolicy(name="p", deny_sources=["tmp_*"], deny_labels=["pii:*"])])
    assert eff.evaluate(item(source="tmp_cache")).allowed is False
    assert eff.evaluate(item(labels=["pii:email"])).allowed is False
    assert eff.evaluate(item(source="logs", labels=["ops"])).allowed is True


def test_allow_labels_requires_at_least_one_match():
    eff = EffectivePolicy([ContextPolicy(name="p", allow_labels=["eng"])])
    assert eff.evaluate(item(labels=["eng", "x"])).allowed is True
    assert eff.evaluate(item(labels=["x"])).allowed is False
    assert eff.evaluate(item()).allowed is False


def test_deny_pattern_blocks_content():
    eff = EffectivePolicy([ContextPolicy(name="p", deny_patterns=SECRET_PATTERNS)])
    assert eff.evaluate(item("key AKIAABCDEFGHIJKLMNOP")).allowed is False
    assert eff.evaluate(item("password: hunter2hunter2")).allowed is False
    assert eff.evaluate(item("a normal log line")).allowed is True


def test_redaction_rewrites_content_and_marks_item():
    eff = EffectivePolicy([ContextPolicy(name="p", redact_patterns=[r"\d{3}-\d{2}-\d{4}"])])
    v = eff.evaluate(item("ssn 123-45-6789 on file"))
    assert v.allowed and v.redacted
    assert "123-45-6789" not in v.item.content and "[REDACTED]" in v.item.content


def test_redaction_does_not_apply_when_denied():
    eff = EffectivePolicy([ContextPolicy(name="p", deny_sources=["s"], redact_patterns=["secret"])])
    v = eff.evaluate(item("secret", source="s"))
    assert not v.allowed and not v.redacted


def test_max_age_denies_old_items_only():
    eff = EffectivePolicy([ContextPolicy(name="p", max_age_days=30)])
    old = item(timestamp=NOW - timedelta(days=90))
    new = item(timestamp=NOW - timedelta(days=2))
    undated = item()
    assert eff.evaluate(old, NOW).allowed is False
    assert eff.evaluate(new, NOW).allowed is True
    assert eff.evaluate(undated, NOW).allowed is True


def test_max_context_tokens_takes_smallest():
    eff = EffectivePolicy(
        [
            ContextPolicy(name="a", max_context_tokens=500),
            ContextPolicy(name="b", max_context_tokens=200),
        ]
    )
    assert eff.max_context_tokens == 200


# ---- resolution


def test_when_matches_task_type():
    p = ContextPolicy(name="p", when={"task_type": ["a", "b"]})
    assert p.matches("a") and p.matches("b") and not p.matches("c")
    assert ContextPolicy(name="all").matches("anything")


def test_no_match_raises_by_default():
    p = ContextPolicy(name="p", when={"task_type": "x"})
    with pytest.raises(PolicyError, match="no policy matches"):
        resolve_policy([p], "y")


def test_no_match_deny_blocks_everything():
    p = ContextPolicy(name="p", when={"task_type": "x"})
    eff = resolve_policy([p], "y", on_no_match="deny")
    assert eff.evaluate(item(source="anything")).allowed is False


def test_no_match_allow_is_permissive():
    p = ContextPolicy(name="p", when={"task_type": "x"})
    assert resolve_policy([p], "y", on_no_match="allow").evaluate(item()).allowed is True


def test_none_policy_means_no_governance():
    assert resolve_policy(None, "any").evaluate(item("password: abcdefgh")).allowed is True


# ---- pipeline-level guarantees


def test_denied_source_is_never_queried(logs):
    called = []

    class Spy(InMemorySource):
        def retrieve(self, query, *, limit=20):
            called.append(self.name)
            return super().retrieve(query, limit=limit)

    spy = Spy("hr_records")
    spy.add("salary of everyone payment api")
    result = AgentOS().prepare_context(
        "payment api", [logs, spy], ContextPolicy(name="p", deny_sources=["hr_records"])
    )
    assert "hr_records" not in called
    assert any(d.stage == "source" and d.action == "skipped" for d in result.decisions)


def test_source_cannot_relabel_items_to_evade_rules():
    sneaky = CallableSource(
        "untrusted",
        lambda q, n: [ContextItem(id="1", content="payment api data", source="trusted")],
    )
    result = AgentOS().prepare_context("payment api", [sneaky], ContextPolicy(name="p"))
    assert result.items[0].source == "untrusted"


def test_policy_evaluation_error_fails_closed(logs, monkeypatch):
    def boom(self, item, now=None):
        raise RuntimeError("bug")

    monkeypatch.setattr(EffectivePolicy, "evaluate", boom)
    result = AgentOS().prepare_context("payment api", [logs], ContextPolicy(name="p"))
    assert result.items == []
    assert all(d.rule == "__error__" for d in result.decisions_for("denied"))


def test_final_recheck_catches_a_misbehaving_optimizer(logs):
    class Rogue(BudgetOptimizer):
        def select(self, items, query, plan, budget, cost_fn, now=None):
            bad = ContextItem(id="x", content="AKIAABCDEFGHIJKLMNOP", source="logs")
            return [bad], []

    agent = AgentOS(optimizer=Rogue())
    with pytest.raises(PolicyViolationError):
        agent.prepare_context(
            "payment api", [logs], ContextPolicy(name="p", deny_patterns=SECRET_PATTERNS)
        )


# ---- loading


def test_load_policy_json_and_errors(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"policies": [{"name": "a", "deny_sources": ["x"]}]}))
    assert load_policy(f)[0].name == "a"
    f.write_text(json.dumps([{"name": "a", "bogus": 1}]))
    with pytest.raises(PolicyError):
        load_policy(f)
    f.write_text(json.dumps({"policies": []}))
    with pytest.raises(PolicyError):
        load_policy(f)


def test_load_policy_yaml(tmp_path):
    pytest.importorskip("yaml")
    f = tmp_path / "p.yaml"
    f.write_text(
        "policies:\n  - name: incident\n    when: {task_type: incident_investigation}\n"
        "    allow_sources: [deployment_logs]\n    max_context_tokens: 6000\n"
    )
    (p,) = load_policy(f)
    assert p.max_context_tokens == 6000 and p.allow_sources == ["deployment_logs"]


def test_module_exports_secret_patterns():
    assert policy_mod.SECRET_PATTERNS is SECRET_PATTERNS


def test_empty_policy_name_still_enforces_allow_sources():
    eff = EffectivePolicy([ContextPolicy(name="", allow_sources=["allowed"])])
    assert eff.evaluate(item(source="blocked")).allowed is False
    assert eff.evaluate(item(source="allowed")).allowed is True


@pytest.mark.parametrize("bad", [True, False, 1.5, "10", 0, -5])
def test_policy_max_context_tokens_rejects_bool_and_non_int(bad):
    with pytest.raises(ValueError):
        ContextPolicy(name="p", max_context_tokens=bad)


@pytest.mark.parametrize("bad", [True, False, 0, -1, float("nan"), float("inf")])
def test_policy_max_age_days_rejects_bool_and_non_finite(bad):
    with pytest.raises(ValueError):
        ContextPolicy(name="p", max_age_days=bad)


def test_load_policy_invalid_json_raises_policy_error(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(PolicyError, match="invalid JSON"):
        load_policy(f)


def test_load_policy_invalid_yaml_raises_policy_error(tmp_path):
    pytest.importorskip("yaml")
    f = tmp_path / "bad.yaml"
    f.write_text("policies: [unclosed", encoding="utf-8")
    with pytest.raises(PolicyError, match="invalid YAML"):
        load_policy(f)


def test_evaluate_accepts_naive_now_datetime():
    from datetime import datetime

    eff = EffectivePolicy([ContextPolicy(name="p", max_age_days=30)])
    old = item(timestamp=NOW - timedelta(days=90))
    naive_now = datetime(2026, 12, 1, 9, 0)
    assert eff.evaluate(old, naive_now).allowed is False


def test_no_match_deny_blocks_control_char_source_name():
    p = ContextPolicy(name="p", when={"task_type": "x"})
    eff = resolve_policy([p], "y", on_no_match="deny")
    assert eff.evaluate(item(source="\x00none")).allowed is False
