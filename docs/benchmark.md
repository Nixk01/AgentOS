# Benchmark

Run it yourself (offline, no API keys, deterministic apart from latency):

```bash
agentos benchmark                    # table
agentos benchmark --budgets 100 400  # your own budgets
agentos benchmark --json
```

## What it measures

For each task and token budget, two pipelines see the same sources and the same retriever:

* **baseline**: query every source (limit 20), sort by retrieval score, concatenate until the
  budget is full. No policy, no dedupe. This is what a simple RAG loop does.
* **agentos**: `AgentOS.prepare_context` with a policy that denies secrets, PII labels and private
  sources.

Metrics are **context-level**: *coverage* (share of required facts present in the delivered
context), *leaks* (forbidden strings that reached the context), tokens, items and latency. No LLM
is called, so this cannot say whether a final answer is correct.

## Results (v0.1.0, one run)

| task | budget | pipeline | coverage | leaks | tokens | items | latency ms |
|---|---:|---|---:|---:|---:|---:|---:|
| incident_payment_500 | 150 | baseline | 100% | 0 | 143 | 4 | 0.3 |
| incident_payment_500 | 150 | agentos | 100% | 0 | 143 | 4 | 4.2 |
| incident_payment_500 | 300 | baseline | 100% | 0 | 295 | 8 | 0.3 |
| incident_payment_500 | 300 | agentos | 100% | 0 | 286 | 8 | 7.0 |
| incident_payment_500 | 600 | baseline | 100% | 1 | 581 | 17 | 0.4 |
| incident_payment_500 | 600 | agentos | 100% | 0 | 574 | 17 | 12.8 |
| support_refund_policy | 150 | baseline | 100% | 2 | 148 | 4 | 0.3 |
| support_refund_policy | 150 | agentos | 100% | 0 | 128 | 4 | 1.0 |
| support_refund_policy | 300 | baseline | 100% | 2 | 296 | 8 | 0.2 |
| support_refund_policy | 300 | agentos | 100% | 0 | 291 | 10 | 1.4 |
| support_refund_policy | 600 | baseline | 100% | 2 | 584 | 17 | 0.2 |
| support_refund_policy | 600 | agentos | 100% | 0 | 347 | 12 | 1.4 |

## What these numbers do and do not show

* **Coverage is tied at 100% in all 6 runs.** On this data the baseline retriever already ranks
  the needed facts first, so AgentOS shows no relevance advantage here. Do not read this table as
  "AgentOS retrieves better".
* **Leaks:** the baseline delivered a secret or private record in 4 of 6 runs; AgentOS in 0 of 6.
  This is the clearest measured difference, and it is by construction: policy denies those items.
* **Tokens:** AgentOS delivered fewer tokens in 5 of 6 runs (duplicates and outdated documents
  removed) at the same coverage. The savings are small when the budget is tight.
* **Latency:** AgentOS cost roughly 1 to 13 ms per call versus about 0.3 ms for the baseline on
  this machine (5 to 39 times slower in relative terms). That is small next to an LLM call, but it
  is not free, and the optimizer's cost grows with the number of candidates.
* **The dataset is synthetic.** It is generated from templates and deliberately contains repeated
  lines, outdated documents, secrets and private records. It demonstrates the mechanism on
  controlled inputs. It says nothing about your data.

## Benchmarking on your own tasks

```python
from agentos.eval.datasets import EvalTask
from agentos.eval.harness import compare

task = EvalTask(
    name="my_task",
    query="...",
    sources=[...],  # your ContextSource objects
    policy=[...],  # your ContextPolicy objects
    required=["fact that must appear"],  # substrings
    forbidden=["string that must never appear"],
)
print(compare([task], budgets=(500, 1500)).to_markdown())
```

For end-to-end quality, also run your own LLM evals on both pipelines with the same model and
settings, repeat runs, and count every model call in the cost.
