# Installation

* **Distribution name:** `agentos-context`
* **Import name:** `agentos`
* **Python:** `>=3.10` (3.10, 3.11, 3.12, 3.13)
* **Runtime dependency:** `pydantic>=2.5,<3`

## Standard Install (PyPI — once published)

**Windows PowerShell**
```powershell
py -m pip install agentos-context
python -c "import agentos; print(agentos.__version__)"
```

**macOS / Linux**
```bash
python3 -m pip install agentos-context
python3 -c "import agentos; print(agentos.__version__)"
```

## Optional Extras

* **YAML policy files (`load_policy("policy.yaml")`):**
  ```bash
  pip install "agentos-context[yaml]"
  ```
* **Development tools (`pytest`, `ruff`, `mypy`, `pyyaml`, `types-PyYAML`):**
  ```bash
  pip install -e ".[dev]"
  ```

## Installing from Source or Local Wheel

Until `agentos-context==0.1.0` is published on PyPI:

```bash
git clone https://github.com/aspathak2705/AgentOS.git
cd AgentOS
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[yaml]"
```

Or install a built wheel directly:
```bash
pip install dist/agentos_context-0.1.0-py3-none-any.whl
```

See [Troubleshooting](troubleshooting.md) if you hit `ModuleNotFoundError`, PowerShell execution policy errors, or CLI path issues.
