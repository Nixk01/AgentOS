# Troubleshooting & FAQ

## Common Installation Issues

### `ModuleNotFoundError: No module named 'agentos'`
- Ensure you installed the package in the active Python environment (`pip install -e .` or `pip install agentos-context`).
- If running tests from a clone without installing, set `PYTHONPATH=src` (PowerShell: `$env:PYTHONPATH="src"`).

### `agentos: command not found`
- Activate your virtual environment, or invoke via `python -m agentos.cli --version`.

### PowerShell `running scripts is disabled on this system`
- Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` or invoke `.venv\Scripts\python.exe` directly without activating.

### `PolicyError: reading YAML policies needs: pip install 'agentos-context[yaml]'`
- Install the YAML extra: `pip install "agentos-context[yaml]"` (or use `.json` policy files, which work with zero extras).

---

## FAQ

**Does AgentOS call an LLM?**  
No. AgentOS has no LLM SDK dependencies and makes zero network calls. Your application passes `result` to your own model client.

**Why does `agentos-context` import as `agentos`?**  
`agentos-context` is the PyPI distribution name; `agentos` is the Python import package name.

**How accurate is the default token counter?**  
`approx_tokens` uses `ceil(len(text) / 4)` and can be off by 25% or more. Pass a real tokenizer (e.g., `tiktoken`) via `AgentOS(tokenizer=...)` for strict model token limits.
