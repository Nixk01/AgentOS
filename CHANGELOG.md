# Changelog

## 0.1.0 (2026-12-12)

First release (alpha).

* Core pipeline: plan, govern, retrieve, dedupe, optimize, render, with a hard token budget.
* Policy engine: allow/deny by source and label (globs), deny and redact by regex, max age,
  budget cap; deny wins, allow lists intersect, fail closed; YAML and JSON loading.
* Sources: `ContextSource` interface, `InMemorySource` (BM25), `CallableSource`; sync and async.
* Rule-based planner, budget optimizer with redundancy penalty, exact-duplicate removal.
* Decision trace and per-stage metrics on every `ContextResult`.
* Message helpers for OpenAI-style and Anthropic requests (no SDK dependency).
* `agentos demo` and `agentos benchmark` (synthetic dataset) with an evaluation harness.


### 0.1.0 release-candidate hardening

* Validate per-call token budgets and retrieval limits as positive integers.
* Enforce the configured candidate cap at the orchestration boundary.
* Validate optimizer weights, ranges, half-life and ordering configuration.
* Serialize adapter context as JSON untrusted data and strengthen default model instructions.
* Omit raw source and policy exception details from decision traces.
* Add regression coverage for invalid configuration, retrieval over-return and prompt boundaries.
* Fix empty-name policy `allow_sources` bypass in `EffectivePolicy.evaluate`.
* Reject boolean and non-finite values in `ContextPolicy.max_context_tokens` and `max_age_days`.
* Wrap invalid JSON/YAML policy parse errors in `PolicyError`.
* Handle malformed or mid-iteration failing `ContextSource` outputs as source errors rather than crashing.
* Propagate `asyncio.CancelledError` in `AgentOS.aprepare_context` instead of swallowing cancellation.
* Bound `CallableSource.retrieve` iteration with `islice` and normalize naive `now` datetimes in policy and optimizer.
