# Contributing to obedient-ai

Contributions are welcome. Please keep changes minimal, zero-dependency (Python 3.11+ stdlib only), and covered by unit tests.

## Adding Support for a New Agent

1. Add the agent identifier to `VALID_AGENTS` in `obedient-ai/scripts/agent-log.py`.
2. Document its integration level in `README.md` (`Works With` table).
3. If the agent supports tool hooks, add a dedicated hook adapter or document the wiring in `install.sh`.

## Pull Request Checklist

```bash
python3 -m unittest discover -s obedient-ai/tests -v
mypy --strict obedient-ai/scripts/agent-log.py obedient-ai/scripts/scope-guard.py obedient-ai/tests/test_disciplined_agent.py
ruff check obedient-ai
```
