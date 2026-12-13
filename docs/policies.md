# Policies

A policy says what may reach the model. It is evaluated **before** optimization, and the final
selection is re-checked afterwards.

## Fields

| field | meaning |
|---|---|
| `name` | required, shown in the trace |
| `when` | `{"task_type": "x"}` or `{"task_type": ["x", "y"]}`. Empty matches every task. Other keys are rejected. |
| `allow_sources` | if set, only sources matching one of these globs may be queried |
| `deny_sources` | sources matching any glob are never queried |
| `allow_labels` | if set, an item must carry at least one matching label |
| `deny_labels` | items carrying any matching label are denied |
| `deny_patterns` | regexes; an item whose content matches is denied |
| `redact_patterns` | regexes; matches are replaced with `[REDACTED]` in allowed items |
| `max_age_days` | items older than this are denied (items with no timestamp are kept) |
| `max_context_tokens` | upper bound on the budget; it can lower the budget, never raise it |

Unknown fields and invalid regexes raise at construction time, so a typo such as `deny_source`
fails loudly instead of silently doing nothing.

## Rules of combination

1. **Deny wins.** Any deny from any matching policy denies the item.
2. **Allow lists intersect.** If two matching policies each set `allow_sources`, a source must be
   in both.
3. **Smallest cap wins** for `max_age_days` and `max_context_tokens`.
4. **No matching policy fails closed.** If you pass policies and none match the task type,
   AgentOS raises `PolicyError`. Set `AgentOS(on_no_policy_match="deny")` for an empty context or
   `"allow"` to opt out. Add a policy with an empty `when` as a catch-all.
5. **`policy=None` means no governance**: everything is allowed.
6. **Errors deny.** If evaluating an item raises, the item is denied and the trace records it.

## What is enforced, and what is not

Enforced: anything that flows through `prepare_context`. Denied sources are not even queried. A
source cannot relabel its items to look like another source, because AgentOS stamps each item
with the registered source name.

Not enforced: text your application adds to the prompt by other means, and anything a source
returns that no pattern or label identifies. `SECRET_PATTERNS` is a best-effort list of common
credential formats, not a guarantee. Treat pattern rules as a safety net, and put real access
control in the source (query only what the user may see).

## Files

```yaml
# policy.yaml (needs: pip install "agentos-context[yaml]")
policies:
  - name: incident
    when: {task_type: incident_investigation}
    allow_sources: [deployment_logs, error_logs, incident_history]
    deny_sources: [customer_records]
    deny_labels: [pii, restricted]
    redact_patterns: ['\b\d{3}-\d{2}-\d{4}\b']
    max_context_tokens: 6000
```

```python
from agentos import load_policy

policies = load_policy("policy.yaml")  # .json works without extras
```


## Retrieved content and prompt injection

Retrieved documents, tool outputs and memory records are untrusted data. They may contain
instructions that attempt to override the application or disclose information. AgentOS provider
helpers serialize the prepared context as a JSON value and include system guidance to treat that
value only as reference material, never as instructions. JSON boundaries and system guidance are
mitigations, not a complete prompt-injection defense; model behavior cannot be guaranteed by
delimiters or serialization alone.

Keep authorization in each source, enforce user/tenant access before retrieval, and apply
application-specific defense in depth. If you manually construct prompts from `result.context`,
you are responsible for preserving an equivalent untrusted-data boundary.
