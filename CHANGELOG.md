# Changelog

## v0.0.1 (2026-12-06)

- Initial release of `obedient-ai/SKILL.md` (5-phase contract: `SYNC`, `DISCOVER`, `LOCK`, `EXECUTE`, `AUDIT & LOG`).
- Added `obedient-ai/scripts/agent-log.py` for latest-first multi-agent log syncing, scope locking, and `verify-scope`.
- Added `obedient-ai/scripts/scope-guard.py` (`PreToolUse` hook for Claude Code).
- Added `install.sh` for idempotent per-repo or global installation.
- Added 6 unit tests in `obedient-ai/tests/test_disciplined_agent.py`.
