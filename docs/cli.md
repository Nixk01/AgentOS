# CLI Reference

AgentOS installs the `agentos` command-line tool (`python -m agentos.cli`).

## `agentos --version`

Prints the installed package version:

```text
agentos 0.1.0
```

## `agentos demo`

Runs the built-in offline incident-investigation example (`incident_task`).

```bash
agentos demo [--budget N]
```

* `--budget`: Positive integer token budget (default: `300`).

## `agentos benchmark`

Compares a naive baseline ("top-k until budget full") against `AgentOS.prepare_context` on two deterministic synthetic tasks (`incident_payment_500`, `support_refund_policy`).

```bash
agentos benchmark [--budgets B1 B2 ...] [--json]
```

* `--budgets`: One or more positive integer budgets (default: `150 300 600`).
* `--json`: Emit JSON instead of a Markdown table.

See [Benchmarks](benchmark.md) for how to interpret the output.
