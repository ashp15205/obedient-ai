# Changelog

## v0.0.2 (2026-12-06)

- Added stale lock TTL auto-expiry (`--ttl`, default `1800s`) and `--force` override to `agent-log.py lock`.
- Added Windows `msvcrt.locking` fallback alongside POSIX `fcntl.flock` in `agent-log.py`.
- Added `obedient-ai/scripts/pre-commit-guard.py` and wired `.git/hooks/pre-commit` in `install.sh --target ... --with-hook`.
- Streamlined `FAST-PATH` in `obedient-ai/SKILL.md` to skip `lock`/`unlock` and `verify-scope` on trivial edits while preserving `sync`, invariants, and `history.jsonl` logging.
- Added unit tests for stale lock expiry, `--force`, `pre-commit-guard.py`, and `.git/hooks/pre-commit` installation (9 tests total).

## v0.0.1 (2026-12-06)

- Initial release of `obedient-ai/SKILL.md` (5-phase contract: `SYNC`, `DISCOVER`, `LOCK`, `EXECUTE`, `AUDIT & LOG`).
- Added `obedient-ai/scripts/agent-log.py` for latest-first multi-agent log syncing, scope locking, and `verify-scope`.
- Added `obedient-ai/scripts/scope-guard.py` (`PreToolUse` hook for Claude Code).
- Added `install.sh` for idempotent per-repo or global installation.
- Added 6 unit tests in `obedient-ai/tests/test_disciplined_agent.py`.
