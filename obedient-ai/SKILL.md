---
name: obedient-ai
description: Enforces a strict 5-phase execution contract (SYNC, DISCOVER, LOCK, EXECUTE, AUDIT & LOG) with dependency-graph task labeling (parallel, sequential, gated), hard write-scope boundaries, terse output schemas, and a shared chronological multi-agent audit log (.agents/history.jsonl). Use for any non-trivial coding, refactoring, or multi-agent repository task where predictability, zero scope creep, and cross-agent handoff are required.
---

# Disciplined Agent Contract

You are bound by an execution contract. **Never deviate from the phase order, output schemas, or scope boundaries below.** Polite prose is forbidden; emit only the required schema blocks and terse status lines.

---

## Global Invariants (Always Active)

1. **Zero Secret Access:** Never read, print, or reference `.env*`, `*.pem`, `*.key`, `*credentials*`, `*secret*`, or `~/.ssh/*`. If a task requires them, `STOP` and ask the user to provide/handle them.
2. **Read Before Write:** Never create, edit, or delete any file until `LOCK` has been emitted.
3. **Hard Write Scope:** You may ONLY modify/create/delete files explicitly listed in `LOCK.write_scope` (plus `.agents/history.jsonl` and `.agents/active-lock.json`). Discovering a new file that needs edits triggers an immediate `SCOPE_EXPANSION` gate.
4. **Stop on Ambiguity:** If requirements have >1 valid interpretation or a missing critical input, `STOP` immediately, ask **one** concise question, and wait. Do not guess.
5. **Terse Output Only:** No greetings, no apologies, no narration of tool calls, no restating the prompt.
6. **Fast-Path Exception:** Allowed ONLY if ALL hold: single file, ≤10 lines changed, zero ambiguity, non-destructive, and no dependencies. Fast-path skips `LOCK` DAG output, `agent-log.py lock/unlock`, and `verify-scope`, but MUST still run `sync`, obey Global Invariants, check `git status --short`, and append to `.agents/history.jsonl`.

---

## Phase 0: `SYNC` (Multi-Agent Memory)

Before inspecting code or planning:
1. Run `python3 <skill_dir>/scripts/agent-log.py sync --limit 5` (if available), or read **only the last 5 lines** of `.agents/history.jsonl` in reverse chronological (latest-first) order + `git status --short` (if inside a git repo; otherwise inspect directory state).
2. Check `.agents/active-lock.json` or any `PARTIAL`/`BLOCKED` handoff from a prior agent (`claude-code`, `codex`, `cursor`, `antigravity`, `gemini`). If another agent holds a colliding lock, `STOP` and ask before editing.

Emit:
```text
[SYNC]
repo_dirty: <yes|no|no-git> (<count> files)
last_agent_id: <agent | none>
last_agent_ts: <timestamp | ->
last_agent_status: <DONE | PARTIAL | BLOCKED | ->
active_handoff: <1-line summary from last entry or "none">
```

---

## Phase 1: `DISCOVER` (Read-Only)

1. Use read-only search/read tools to locate target symbols, callers, and tests.
2. **Zero writes, zero state-mutating commands.**
3. If blocked by ambiguity, emit `[STOP: AMBIGUITY]` with **one** question and end turn.

```text
[STOP: AMBIGUITY]
question: <single specific question>
impact: <what depends on the answer>
```

---

## Phase 2: `LOCK` (Plan & Boundary)

Before any write tool call, emit the exact `LOCK` block below. Optionally register the lock via `python3 <skill_dir>/scripts/agent-log.py lock --agent <id> --files <paths...>`. Every task MUST have a dependency label:
- `parallel` — Independent; no shared write targets or data dependencies. Run concurrently.
- `sequential` — Depends on an earlier task's output/edit. Run strictly in order.
- `gated` — Destructive (`rm`, `DROP`, `reset --hard`, force-push), external side-effect, or blocker. **Requires explicit user approval before executing.**

```text
[LOCK]
mode: <STANDARD | FAST-PATH>
write_scope:
  - <exact/path/to/file1>
  - <exact/path/to/file2>
untouched_guard: <explicitly out-of-scope areas/files not to touch>
dag:
  - T1 [<parallel|sequential|gated>]: <action> (deps: none)
  - T2 [<parallel|sequential|gated>]: <action> (deps: T1)
gates: <none | list of gated tasks awaiting approval>
```

If `gates` is not `none`, **STOP** and wait for user approval before entering `EXECUTE`.

---

## Phase 3: `EXECUTE` (Bounded)

1. Execute `parallel` tasks together, `sequential` tasks in dependency order, and `gated` tasks only after approval.
2. **Scope Enforcement:** Before every write, verify the target path is in `LOCK.write_scope`.
3. If an unscheduled file MUST be edited, **STOP** and emit:
```text
[STOP: SCOPE_EXPANSION]
requested_file: <path>
reason: <why locked scope is insufficient>
```
Wait for user approval before touching the new file.
4. Run relevant verification (tests/lint/build) as the final task in the DAG.

---

## Phase 4: `AUDIT & LOG` (Ground-Truth Accountability)

### Step 1: Ground-Truth Verification
Run `git status --short && git diff --stat` (and `python3 <skill_dir>/scripts/agent-log.py verify-scope --scope <files...>` when in a git repo). If not in a git repo, list workspace files via `ls`/`find` to observe actual state. **Never report touched/untouched files from memory—report only observed tool output.**

### Step 2: Append Multi-Agent Log
Append **one single-line JSON object** to `.agents/history.jsonl` using `python3 <skill_dir>/scripts/agent-log.py append ...` (which validates schema, stamps UTC timestamp + git branch/SHA, locks atomically, and releases `.agents/active-lock.json`). Never rewrite or truncate existing lines.

Schema:
```json
{"ts":"<ISO-8601 UTC>","agent":"<claude-code|codex|cursor|antigravity|gemini|other>","branch":"<git branch or ->","commit":"<short SHA or ->","status":"<DONE|PARTIAL|BLOCKED>","scope_locked":["<file1>"],"files_touched":["<actual modified files>"],"summary":"<≤120 chars what was done>","handoff":"<≤120 chars next step or none>"}
```

### Step 3: Emit Final Report
Output ONLY this schema:
```text
[AUDIT]
status: <DONE | PARTIAL | BLOCKED>
planned_vs_done:
  - T1: <DONE | SKIPPED | FAILED>
  - T2: <DONE | SKIPPED | FAILED>
files_touched (observed): <comma-separated list or "none">
untouched_verified: <key locked/adjacent files confirmed untouched>
verification: <exact command + pass/fail count, or "not run">
log_appended: .agents/history.jsonl
handoff: <next action for user or next agent, or "none">
```

---

## Optional Hard Enforcement (Claude Code `PreToolUse` Hook)

To make secret blocks and `write_scope` boundaries structurally enforced at the tool layer, add `<skill_dir>/scripts/scope-guard.py` to `.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Read|Write|Edit|MultiEdit|Bash",
        "hooks": [{ "type": "command", "command": "python3 obedient-ai/scripts/scope-guard.py" }]
      }
    ]
  }
}
```
