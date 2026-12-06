# disciplined-agent

A strict 5-phase execution contract, terse output schema, and cross-agent audit log (`SKILL.md` + zero-dependency Python helpers) that stops AI coding agents from going rogue, leaking secrets, skipping planning, or overwriting each other's work.

## The Problem

AI coding agents—especially when switching between Claude Code, Codex, Cursor, or Antigravity on the same repository—tend to:
- Edit files outside what was asked
- Read secrets (`.env`, `*.pem`, keys) into context
- Jump straight into edits without mapping dependencies
- Run dependent tasks concurrently or independent tasks sequentially
- Waste tokens on ceremonial prose
- Leave no structured handoff log for the next agent

## The 5-Phase Contract

Every task follows one strict state machine defined in [disciplined-agent/SKILL.md](disciplined-agent/SKILL.md):

1. **`SYNC`** — Read the last 5 entries of `.agents/history.jsonl` (latest-first), check `.agents/active-lock.json` for collisions, and inspect `git status --short`.
2. **`DISCOVER`** — Read-only inspection. Zero writes. Stops immediately with `[STOP: AMBIGUITY]` (one question) if anything is unclear.
3. **`LOCK`** — Declares exact `write_scope`, `untouched_guard`, and a task DAG labeled `parallel`, `sequential`, or `gated` before any write.
4. **`EXECUTE`** — Executes within the locked boundary; triggers `[STOP: SCOPE_EXPANSION]` if an unscheduled file needs changes.
5. **`AUDIT & LOG`** — Verifies actual modified files via `git status --short` / `git diff --stat`, appends one single-line JSON record to `.agents/history.jsonl`, releases the lock, and emits `[AUDIT]`.

## Repository Layout

```text
.
├── install.sh
└── disciplined-agent/
    ├── SKILL.md                   # Execution contract & output schemas
    ├── scripts/
    │   ├── agent-log.py           # Multi-agent sync, lock/unlock, append, verify-scope CLI
    │   └── scope-guard.py         # PreToolUse hook blocking secrets & out-of-scope edits
    └── tests/
        └── test_disciplined_agent.py
```

## Quick Install

Install into a specific repository (`.agents/skills/disciplined-agent`) with the Claude Code `PreToolUse` hook:

```bash
./install.sh --target /path/to/your/repo --with-hook
```

Or install globally for Claude Code (`~/.claude/skills/disciplined-agent`):

```bash
./install.sh --global --with-hook
```

## CLI & Hook Usage

### Multi-Agent Log (`agent-log.py`)

```bash
# Read latest 5 handoff entries (newest first) + active lock + git status
python3 disciplined-agent/scripts/agent-log.py sync --limit 5

# Acquire / release write-scope lock (prevents multi-agent file collisions)
python3 disciplined-agent/scripts/agent-log.py lock --agent claude-code --files src/app.py
python3 disciplined-agent/scripts/agent-log.py unlock

# Append verified audit entry (auto-releases matching agent lock)
python3 disciplined-agent/scripts/agent-log.py append \
  --agent codex \
  --status DONE \
  --scope src/app.py \
  --touched src/app.py \
  --summary "Added input validation" \
  --handoff "Run integration tests"

# Check git working tree against locked scope
python3 disciplined-agent/scripts/agent-log.py verify-scope --scope src/app.py
```

### Hard Tool-Layer Enforcement (`scope-guard.py`)

`scope-guard.py` is a `PreToolUse` hook for Claude Code (`.claude/settings.json`) that blocks:
- Reading, editing, or shell-referencing `.env*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*credentials*`, `*secret*`, or `.ssh/`
- Writing or editing any file outside `write_scope` when `.agents/active-lock.json` exists (always allowing `.agents/history.jsonl` and `.agents/active-lock.json`)

## Running Tests

Requires Python 3.11+ (zero external packages):

```bash
python3 -m unittest discover -s disciplined-agent/tests -v
```
