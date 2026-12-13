"""Wrap an existing retriever (here a fake vector store) and use policies from a file.

python examples/custom_source.py
"""

import json
import tempfile
from pathlib import Path

from agentos import AgentOS, CallableSource, load_policy


def my_vector_search(query: str, limit: int):
    """Stand-in for your vector DB client. Return dicts or ContextItem objects."""
    return [
        {
            "id": "doc-1",
            "content": "Retries use exponential backoff, max 5 attempts.",
            "score": 0.91,
        },
        {"id": "doc-2", "content": "Internal note: admin password=hunter2hunter2", "score": 0.88},
    ][:limit]


policy_file = Path(tempfile.mkdtemp()) / "policy.json"
policy_file.write_text(
    json.dumps(
        {
            "policies": [
                {
                    "name": "docs",
                    "deny_patterns": ["(?i)password\\s*[:=]\\s*\\S+"],
                    "max_context_tokens": 200,
                }
            ]
        }
    )
)

result = AgentOS().prepare_context(
    "how do retries work?",
    [CallableSource("vector_docs", my_vector_search)],
    load_policy(policy_file),
)
print(result.explain())
print(result.context)
