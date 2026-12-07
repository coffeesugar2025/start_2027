# Backend

FastAPI backend for Enterprise HR Agent Platform.

## Local run

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e '.[dev]'
uvicorn app.main:app --reload
```

## Test

```bash
python -m compileall -q app tests
pytest -q
```

The local demo defaults to a deterministic mock model and in-memory business repository. Configure `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, and `OPENAI_MODEL` to enable the optional LangChain OpenAI adapter. Do not send employee personal or sensitive data to an external model unless the organization has approved the provider, purpose, data-processing terms, and controls.
