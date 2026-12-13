"""AgentOS: policy-aware context budgeting for RAG and agent pipelines."""

from __future__ import annotations

from .adapters import to_anthropic_kwargs, to_openai_messages, to_prompt
from .core import AgentOS
from .errors import AgentOSError, PolicyError, PolicyViolationError, SourceError
from .models import ContextItem, ContextPlan, ContextResult, Decision, Metrics
from .optimizer import BudgetOptimizer
from .planner import RuleBasedPlanner, TaskRule
from .policy import SECRET_PATTERNS, ContextPolicy, load_policy
from .sources import CallableSource, ContextSource, InMemorySource

__version__ = "0.1.0"

__all__ = [
    "SECRET_PATTERNS",
    "AgentOS",
    "AgentOSError",
    "BudgetOptimizer",
    "CallableSource",
    "ContextItem",
    "ContextPlan",
    "ContextPolicy",
    "ContextResult",
    "ContextSource",
    "Decision",
    "InMemorySource",
    "Metrics",
    "PolicyError",
    "PolicyViolationError",
    "RuleBasedPlanner",
    "SourceError",
    "TaskRule",
    "__version__",
    "load_policy",
    "to_anthropic_kwargs",
    "to_openai_messages",
    "to_prompt",
]
