# Security Architecture & Limitations

See [SECURITY.md](../SECURITY.md) for vulnerability reporting and supported versions.

## Security Guarantees (In Scope)

1. **Fail-closed policy resolution**: Invalid fields, bad regexes, `bool` limits, `NaN`/`inf` ages, and empty-name `allow_sources` cannot silently widen access. If policies are provided and none match `task_type`, `AgentOS` raises `PolicyError` by default.
2. **Deny always wins**: Any matching `deny_sources`, `deny_labels`, `deny_patterns`, or `max_age_days` rule blocks the item regardless of relevance score.
3. **Denied sources are not queried**: `AgentOS` filters `sources` before calling `retrieve` / `aretrieve`.
4. **Source identity cannot be spoofed**: `AgentOS` overwrites `item.source` with the registered `src.name`.
5. **Defense-in-depth re-check**: After optimization, `AgentOS` re-evaluates selected items and raises `PolicyViolationError` if a denied item appears.
6. **Exception sanitization**: Raw source and policy exception messages are omitted from `Decision` traces and `SourceError` to prevent accidental credential/DSN leakage.

## Limitations (Out of Scope)

- **Prompt injection**: `to_openai_messages`, `to_anthropic_kwargs`, and `to_prompt` JSON-encode `result.context` and instruct the model to treat it as untrusted data. **This is a mitigation, not a complete prompt-injection guarantee.** Enforce tenant/user permissions inside your retrievers.
- **Best-effort secret detection**: `SECRET_PATTERNS` catches common formats only; never rely on regexes as your primary access control.
- **Direct prompt additions**: AgentOS cannot govern text your application appends outside `prepare_context` / `aprepare_context`.
