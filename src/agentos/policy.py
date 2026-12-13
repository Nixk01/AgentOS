"""Context policy engine.

Design rules (these are the security contract):

* **Deny wins.** If any matching policy denies an item, it is denied. Relevance scores and
  optimization never override a denial.
* **Allow lists intersect.** If several matching policies each define an allow list, an item
  must satisfy *every* one of them.
* **Fail closed.** Invalid policies raise at construction time (unknown fields and bad regexes
  included). If no policy matches the task and ``on_no_match="raise"`` (the default), AgentOS
  raises instead of passing everything through. An error while evaluating an item denies it.
* **Policy runs before optimization**, and the final selection is re-checked afterwards.

The engine only governs context that flows through AgentOS. It cannot see text your
application adds to the prompt by other means.
"""

from __future__ import annotations

import fnmatch
import math
import re
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .errors import PolicyError
from .models import ContextItem

# Best-effort patterns for common credentials. They reduce accidental leakage; they are NOT a
# guarantee. Keep real secrets out of your context sources.
SECRET_PATTERNS: list[str] = [
    r"AKIA[0-9A-Z]{16}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"gh[pousr]_[A-Za-z0-9]{30,}",
    r"sk-[A-Za-z0-9_\-]{20,}",
    r"(?i)bearer\s+[a-z0-9\-._~+/]{20,}=*",
    r"(?i)\b(api[_-]?key|secret|password|passwd|token)\b\s*[:=]\s*\S{6,}",
]

REDACTION = "[REDACTED]"


class ContextPolicy(BaseModel):
    """One named set of rules.

    ``when`` selects the policy by task type, e.g. ``{"task_type": "incident_investigation"}``
    or ``{"task_type": ["a", "b"]}``. An empty ``when`` matches every task.

    Source and label rules accept shell-style globs (``"logs_*"``).
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    when: dict[str, str | list[str]] = Field(default_factory=dict)
    allow_sources: list[str] = Field(default_factory=list)
    deny_sources: list[str] = Field(default_factory=list)
    allow_labels: list[str] = Field(default_factory=list)
    deny_labels: list[str] = Field(default_factory=list)
    deny_patterns: list[str] = Field(default_factory=list)
    redact_patterns: list[str] = Field(default_factory=list)
    max_age_days: float | None = Field(default=None, gt=0)
    max_context_tokens: int | None = Field(default=None, gt=0)

    @field_validator("max_age_days", mode="before")
    @classmethod
    def _validate_max_age_days(cls, v: Any) -> Any:
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError("max_age_days must be a finite positive number")
        return v

    @field_validator("max_context_tokens", mode="before")
    @classmethod
    def _validate_max_context_tokens(cls, v: Any) -> Any:
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError("max_context_tokens must be a positive integer")
        return v

    @field_validator("when")
    @classmethod
    def _when_keys(cls, v: dict[str, str | list[str]]) -> dict[str, str | list[str]]:
        unknown = set(v) - {"task_type"}
        if unknown:
            raise ValueError(f"unsupported 'when' keys: {sorted(unknown)} (supported: task_type)")
        return v

    @field_validator("deny_patterns", "redact_patterns")
    @classmethod
    def _compile(cls, v: list[str]) -> list[str]:
        for pattern in v:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"invalid regex {pattern!r}: {exc}") from exc
        return v

    def matches(self, task_type: str) -> bool:
        wanted = self.when.get("task_type")
        if wanted is None:
            return True
        allowed = [wanted] if isinstance(wanted, str) else wanted
        return task_type in allowed


def load_policy(path: str | Path) -> list[ContextPolicy]:
    """Load policies from a ``.json`` or ``.yaml``/``.yml`` file.

    The file holds either ``{"policies": [...]}``, a single policy object, or a list of policies.
    YAML needs the optional ``agentos-context[yaml]`` extra.
    """
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    data: Any
    if p.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise PolicyError(
                "reading YAML policies needs: pip install 'agentos-context[yaml]'"
            ) from exc
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise PolicyError(f"{p}: invalid YAML: {exc}") from exc
    else:
        import json

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise PolicyError(f"{p}: invalid JSON: {exc}") from exc
    if isinstance(data, dict) and "policies" in data:
        data = data["policies"]
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list) or not data:
        raise PolicyError(f"{p}: expected a policy, a list of policies, or {{'policies': [...]}}")
    try:
        return [ContextPolicy.model_validate(entry) for entry in data]
    except ValueError as exc:
        raise PolicyError(f"{p}: {exc}") from exc


def _glob_any(value: str, patterns: Iterable[str]) -> str | None:
    for pattern in patterns:
        if fnmatch.fnmatchcase(value, pattern):
            return pattern
    return None


class Verdict(BaseModel):
    """Result of evaluating one item against the effective policy."""

    model_config = ConfigDict(extra="forbid")

    allowed: bool
    item: ContextItem
    rule: str | None = None
    reasons: list[str] = Field(default_factory=list)
    redacted: bool = False


class EffectivePolicy:
    """The merged result of every policy that matched the current task."""

    def __init__(self, policies: Sequence[ContextPolicy]) -> None:
        self.policies = list(policies)
        self.names = [p.name for p in policies]
        self._deny_sources = [(p.name, s) for p in policies for s in p.deny_sources]
        self._deny_labels = [(p.name, s) for p in policies for s in p.deny_labels]
        self._deny_patterns = [
            (p.name, pat, re.compile(pat)) for p in policies for pat in p.deny_patterns
        ]
        self._redact = [(p.name, re.compile(pat)) for p in policies for pat in p.redact_patterns]
        self._allow_source_groups = [(p.name, p.allow_sources) for p in policies if p.allow_sources]
        self._allow_label_groups = [(p.name, p.allow_labels) for p in policies if p.allow_labels]
        ages = [p.max_age_days for p in policies if p.max_age_days is not None]
        self.max_age_days = min(ages) if ages else None
        caps = [p.max_context_tokens for p in policies if p.max_context_tokens is not None]
        self.max_context_tokens = min(caps) if caps else None

    @classmethod
    def permissive(cls) -> EffectivePolicy:
        """No policy at all: everything is allowed. Used only when the caller passes none."""
        return cls([])

    def source_allowed(self, source_name: str) -> tuple[bool, str | None, str]:
        """Can this source be queried at all? Returns (allowed, rule, reason)."""
        for rule, pattern in self._deny_sources:
            if fnmatch.fnmatchcase(source_name, pattern):
                return False, rule, f"source matches deny_sources '{pattern}'"
        for rule, patterns in self._allow_source_groups:
            if _glob_any(source_name, patterns) is None:
                return False, rule, "source is not in allow_sources"
        return True, None, ""

    def evaluate(self, item: ContextItem, now: datetime | None = None) -> Verdict:
        """Apply every rule. Any deny wins. Redactions apply only to allowed items."""
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        reasons: list[str] = []
        rule: str | None = None

        def deny(rule_name: str, reason: str) -> None:
            nonlocal rule
            rule = rule or rule_name
            reasons.append(reason)

        ok, src_rule, src_reason = self.source_allowed(item.source)
        if not ok:
            deny(src_rule if src_rule is not None else "__source__", src_reason)
        for rule_name, pattern in self._deny_labels:
            hit = next(
                (lbl for lbl in sorted(item.labels) if fnmatch.fnmatchcase(lbl, pattern)), None
            )
            if hit:
                deny(rule_name, f"label '{hit}' matches deny_labels '{pattern}'")
        for rule_name, patterns in self._allow_label_groups:
            if not any(fnmatch.fnmatchcase(lbl, pat) for lbl in item.labels for pat in patterns):
                deny(rule_name, "item has none of the allow_labels")
        for rule_name, raw, compiled in self._deny_patterns:
            if compiled.search(item.content):
                deny(rule_name, f"content matches deny_patterns {raw!r}")
        if self.max_age_days is not None and item.timestamp is not None:
            age_days = (now - item.timestamp).total_seconds() / 86400
            if age_days > self.max_age_days:
                deny(self.names[0], f"item is {age_days:.0f} days old (max {self.max_age_days:g})")

        if reasons:
            return Verdict(allowed=False, item=item, rule=rule, reasons=reasons)

        content = item.content
        redacted = False
        for _, compiled in self._redact:
            content, n = compiled.subn(REDACTION, content)
            redacted = redacted or n > 0
        out = item.model_copy(update={"content": content}) if redacted else item
        return Verdict(allowed=True, item=out, redacted=redacted)


def resolve_policy(
    policies: ContextPolicy | Sequence[ContextPolicy] | None,
    task_type: str,
    on_no_match: Literal["raise", "deny", "allow"] = "raise",
) -> EffectivePolicy:
    """Pick the policies that apply to ``task_type`` and merge them.

    ``policies=None`` means the caller opted out of governance entirely (everything allowed).
    If policies were supplied but none match, behavior follows ``on_no_match``: ``"raise"``
    (default, fail closed), ``"deny"`` (empty context) or ``"allow"``.
    """
    if policies is None:
        return EffectivePolicy.permissive()
    plist = [policies] if isinstance(policies, ContextPolicy) else list(policies)
    matched = [p for p in plist if p.matches(task_type)]
    if matched:
        return EffectivePolicy(matched)
    if on_no_match == "allow":
        return EffectivePolicy.permissive()
    if on_no_match == "deny":
        return EffectivePolicy([ContextPolicy(name="__deny_all__", deny_sources=["*"])])
    names = [p.name for p in plist]
    raise PolicyError(
        f"no policy matches task_type={task_type!r} (policies: {names}). "
        "Add a matching policy, a catch-all policy with an empty 'when', or set "
        "on_no_policy_match='deny'/'allow'."
    )
