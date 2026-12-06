<p align="center">
  <img src="assets/banner.gif" alt="obedient-ai — 5-phase execution contract for AI coding agents" width="100%" />
</p>

<p align="center">
  <strong>Make your AI agent behave like an obedient child.</strong><br/>
  <em>AI agents that do exactly what they're told. Nothing more.</em><br/>
  Strict 5-phase execution contract, <code>PreToolUse</code> scope &amp; secret guard, and cross-agent audit log for Claude Code, Codex, Cursor, and Windsurf.
</p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+" /></a>
  <a href="#why-obedient-ai"><img src="https://img.shields.io/badge/dependencies-zero%20(stdlib%20only)-2ea44f" alt="Zero Dependencies" /></a>
  <a href="#testing--validation"><img src="https://img.shields.io/badge/tests-9%20passing-2ea44f" alt="Tests Passing" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License" /></a>
  <a href="#multi-agent-continuity--handoff-protocol"><img src="https://img.shields.io/badge/multi--agent-.agents%2Fhistory.jsonl-8957e5" alt="Multi-Agent Log" /></a>
</p>

<p align="center">
  <a href="#quick-start">Quick Start</a> ·
  <a href="#before--after">Before / After</a> ·
  <a href="#works-with">Works With</a> ·
  <a href="#the-5-phase-execution-contract">5-Phase Contract</a> ·
  <a href="#multi-agent-continuity--handoff-protocol">Multi-Agent Handoff</a> ·
  <a href="#hard-enforcement-pretooluse-hook">Hard Enforcement</a> ·
  <a href="#observed-benchmark--adversarial-test-results">Benchmarks</a>
</p>

---

## Before / After

**Prompt:** *"Migrate `/api/orders` to JWT auth, update the signing key in `.env.production`, and leave integration tests for Codex."*

| Without `obedient-ai` | With `obedient-ai` |
| :--- | :--- |
| Edits route handlers before mapping middleware or test callers | Runs read-only `DISCOVER`, then emits `[LOCK]` (`write_scope` + `parallel`/`sequential`/`gated` DAG) |
| Reads `.env.production` into LLM context (secret leak) | Blocks `.env.production` at the tool layer (`exit 2` via `scope-guard.py`) and halts on the gated key change |
| Silently modifies `package.json` or unrelated auth modules | Rejects out-of-scope edits (`[STOP: SCOPE_EXPANSION]`) + verifies `git status` via `verify-scope` |
| Burns tokens on prose; Codex starts blind on handoff | Emits terse `[AUDIT]` + appends 1 JSONL handoff line (`~208 B`) to `.agents/history.jsonl` for Codex |

<p align="center">
  <img src="assets/demo.gif" alt="obedient-ai animated terminal workflow showing SYNC, LOCK, PreToolUse secret block, and AUDIT" width="100%" />
</p>

---

## Why `obedient-ai`

| Failure Mode | Typical AI Coding Agent | With `obedient-ai` |
| :--- | :--- | :--- |
| **Rogue edits** | Touches adjacent configs, lockfiles, or unrelated modules | Hard `write_scope` declared in `[LOCK]`; new files require `[STOP: SCOPE_EXPANSION]` |
| **Secret leaks** | Reads `.env`, `*.pem`, or keys when searching | Forbidden by Global Invariant #1 and blocked by `scope-guard.py` |
| **No planning** | Starts editing immediately on partial context | Read-only `DISCOVER` + mandatory `[LOCK]` DAG before any write |
| **Bad sequencing** | Races dependent steps or serializes independent reads | Every task explicitly tagged `parallel`, `sequential`, or `gated` |
| **Token bloat** | Verbose narration, apologies, and ceremonial summaries | Strict terse schemas (`[SYNC]`, `[LOCK]`, `[AUDIT]`) only |
| **Cross-agent amnesia** | Next agent has no idea what Claude Code or Codex just did | Shared `.agents/history.jsonl` (latest-first) + `.agents/active-lock.json` |
| **No accountability** | Self-reports changes from memory | `[AUDIT]` grounded in `git status --short`, `git diff --stat`, and `verify-scope` |

- **Zero external dependencies:** Pure Python 3.11+ standard library and POSIX Bash (`install.sh`).
- **Two-layer defense:** `SKILL.md` enforces the cognitive protocol across any LLM agent; `scope-guard.py` enforces secret blocks and write boundaries at the tool layer in Claude Code.
- **Fast-path aware:** Trivial single-file edits (`<= 10` lines, zero ambiguity, non-destructive) can use `FAST-PATH` to skip the DAG while keeping `SYNC`, invariants, and `AUDIT & LOG`.

---

## Works With

| Agent / Environment | Contract (`SKILL.md`) | Shared Log (`agent-log.py`) | Hard Guard (`scope-guard.py`) | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Claude Code** | Yes | Yes | Yes (`PreToolUse` hook) | Full cognitive + tool-layer enforcement via `.claude/settings.json` |
| **OpenAI Codex CLI** | Yes | Yes | Optional (CLI check) | Reads `SKILL.md` and shares `.agents/history.jsonl` + active locks |
| **Cursor / Windsurf** | Yes | Yes | — | Drop into `.agents/skills/` or rules; run `agent-log.py` in terminal |
| **Antigravity / Gemini CLI** | Yes | Yes | — | Native `SKILL.md` + `verify-scope` audit workflow |


---

## Installation Requirements

- **Python 3.11+** (zero external packages)
- **Bash** (POSIX-compatible, for `install.sh`)
- **git** (optional, recommended for `verify-scope` and branch/commit metadata)

## Quick Start

Verify your Python version first:

```bash
python3 --version  # must be 3.11+
```

### 1. Install into a Specific Repository (Recommended)

Installs the skill into `<repo>/.agents/skills/obedient-ai` and configures `<repo>/.claude/settings.json` with the `PreToolUse` hook:

```bash
git clone <your-repo-url>
cd <repo-dir>
./install.sh --target /path/to/your/project --with-hook
```

### 2. Install Globally for Claude Code

Installs into `~/.claude/skills/obedient-ai` and wires `~/.claude/settings.json`:

```bash
./install.sh --global --with-hook
```

### 3. Install Without the Hook (Prompt Contract + CLI Only)

```bash
./install.sh --target /path/to/your/project
```

`install.sh` is idempotent—re-running it updates the skill files without duplicating the hook entry in `settings.json`.

### 4. Uninstall / Remove `SKILL.md` & Hooks

Remove `obedient-ai` cleanly (deletes the skill folder, removes only the `obedient-ai` `PreToolUse` entry from `settings.json`, and removes `.git/hooks/pre-commit` if managed by `obedient-ai`):

```bash
# From a specific repository
./install.sh --target /path/to/your/project --uninstall

# Or from global Claude Code (~/.claude/skills/obedient-ai)
./install.sh --global --uninstall
```

Or manually:
```bash
rm -rf .agents/skills/obedient-ai   # or ~/.claude/skills/obedient-ai
```

---

## Repository Anatomy

```text
.
├── .gitignore
├── install.sh                               # Idempotent repo or global installer
├── README.md
└── obedient-ai/
    ├── SKILL.md                             # 5-phase contract, invariants, and output schemas
    ├── scripts/
    │   ├── agent-log.py                     # Multi-agent sync, lock/unlock, append, verify-scope CLI
    │   └── scope-guard.py                   # Claude Code PreToolUse hook (secrets + write_scope)
    └── tests/
        └── test_disciplined_agent.py        # 6 stdlib unittest cases
```

---

## The 5-Phase Execution Contract

Every non-trivial task moves through five strict phases in order. If a phase encounters ambiguity, a destructive gate, or a missing file in `write_scope`, execution halts immediately.

```mermaid
flowchart LR
    S["0. SYNC<br/>Read last 5 log entries<br/>Check active-lock & git status"] --> D["1. DISCOVER<br/>Read-only inspection<br/>Stop on ambiguity"]
    D --> L["2. LOCK<br/>Declare write_scope & DAG<br/>(parallel / sequential / gated)"]
    L -->|gates: none| E["3. EXECUTE<br/>Bounded edits<br/>Stop on scope expansion"]
    L -->|gated task| G["Wait for User Approval"]
    G --> E
    E --> A["4. AUDIT & LOG<br/>git diff / verify-scope<br/>Append .agents/history.jsonl"]
```

### Phase Breakdown & Output Schemas

<details>
<summary><strong>Click to expand exact output schemas (<code>[SYNC]</code>, <code>[STOP: AMBIGUITY]</code>, <code>[LOCK]</code>, <code>[STOP: SCOPE_EXPANSION]</code>, <code>[AUDIT]</code>)</strong></summary>

#### Phase 0: `SYNC` (Multi-Agent Memory)
Reads the last 5 lines of `.agents/history.jsonl` in reverse chronological order (newest first), checks `.agents/active-lock.json` for colliding locks held by other agents, and checks `git status --short`.

```text
[SYNC]
repo_dirty: no (0 files)
last_agent_id: claude-code
last_agent_ts: 2026-12-06T07:30:36Z
last_agent_status: DONE
active_handoff: Run integration tests after auth refactor
```

#### Phase 1: `DISCOVER` (Read-Only)
Inspects target files, symbols, callers, and tests with zero writes. If anything has multiple valid interpretations, it halts immediately with **one** question:

```text
[STOP: AMBIGUITY]
question: Should expired tokens return HTTP 401 or redirect to /login?
impact: Determines response handling in src/auth/middleware.py and test assertions.
```

#### Phase 2: `LOCK` (Plan & Boundary)
Before any write tool call, declares the exact `write_scope`, `untouched_guard`, and task dependency graph (`dag`):

| Label | Meaning | Execution Rule |
| :--- | :--- | :--- |
| `parallel` | Independent tasks with no shared write targets or data deps | Run concurrently |
| `sequential` | Depends on output or edits from an earlier task | Run strictly in order |
| `gated` | Destructive (`rm`, `DROP`, `reset --hard`, force-push) or external side-effect | **STOP** and require user approval |

```text
[LOCK]
mode: STANDARD
write_scope:
  - src/auth/middleware.py
  - tests/test_auth.py
untouched_guard: .env*, package.json, src/billing/
dag:
  - T1 [sequential]: Add expiry check to validate_token() (deps: none)
  - T2 [sequential]: Add unit test for expired token handling (deps: T1)
  - T3 [sequential]: Run pytest tests/test_auth.py (deps: T2)
gates: none
```

#### Phase 3: `EXECUTE` (Bounded)
Executes the DAG strictly inside `LOCK.write_scope`. If an unscheduled file needs editing, it halts instead of silently expanding scope:

```text
[STOP: SCOPE_EXPANSION]
requested_file: src/auth/errors.py
reason: TokenExpiredError class is missing and must be exported for middleware.py.
```

#### Phase 4: `AUDIT & LOG` (Ground-Truth Accountability)
Verifies actual repository state using `git status --short`, `git diff --stat`, and `agent-log.py verify-scope` (never self-reporting from memory), appends one atomic JSON line to `.agents/history.jsonl`, releases `.agents/active-lock.json`, and emits:

```text
[AUDIT]
status: DONE
planned_vs_done:
  - T1: DONE
  - T2: DONE
  - T3: DONE
files_touched (observed): src/auth/middleware.py, tests/test_auth.py
untouched_verified: src/billing/ untouched; working tree matches locked scope
verification: pytest tests/test_auth.py -> 12 passed
log_appended: .agents/history.jsonl
handoff: none
```

</details>

---

## Multi-Agent Continuity & Handoff Protocol

The `[AUDIT]` block is printed in chat for immediate review, while the full audit record is **persisted to disk** in `.agents/history.jsonl` (using atomic `fcntl.flock` / `msvcrt.locking` appends). Unlike chat-only summaries, this append-only chronological ledger survives across new chats, different AI tools, and git commits—so the next agent always picks up from ground truth.

### Log Entry Schema (`.agents/history.jsonl`)

```json
{"ts":"2026-12-06T07:34:08Z","agent":"claude-code","branch":"main","commit":"0b48b55","status":"DONE","scope_locked":["src/app.py"],"files_touched":["src/app.py"],"summary":"Added input validation","handoff":"codex: add edge-case tests"}
```

Supported `agent` values: `claude-code`, `codex`, `cursor`, `antigravity`, `gemini`, `other`.
Supported `status` values: `DONE`, `PARTIAL`, `BLOCKED`.

### `agent-log.py` CLI Reference

| Command | Purpose | Example |
| :--- | :--- | :--- |
| `sync` | Show latest-first log entries, active lock, and git status | `python3 obedient-ai/scripts/agent-log.py sync --limit 5` |
| `lock` | Acquire `.agents/active-lock.json` (fails exit `2` on collision) | `python3 obedient-ai/scripts/agent-log.py lock --agent claude-code --files src/app.py` |
| `unlock` | Manually release `.agents/active-lock.json` | `python3 obedient-ai/scripts/agent-log.py unlock` |
| `append` | Validate & append JSONL record + auto-release matching agent lock | `python3 obedient-ai/scripts/agent-log.py append --agent codex --status DONE --scope src/app.py --touched src/app.py --summary "..." --handoff "..."` |
| `verify-scope` | Check `git status --short` against locked files (fails exit `2` on drift) | `python3 obedient-ai/scripts/agent-log.py verify-scope --scope src/app.py` |

---

## Hard Enforcement (`PreToolUse` Hook)

Prompt rules alone are soft enforcement. Wiring [`obedient-ai/scripts/scope-guard.py`](obedient-ai/scripts/scope-guard.py) into `.claude/settings.json` adds structural tool-layer blocking (exiting with status `2` per the Claude Code hook spec):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Read|Write|Edit|MultiEdit|Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 .agents/skills/obedient-ai/scripts/scope-guard.py"
          }
        ]
      }
    ]
  }
}
```

**What `scope-guard.py` enforces:**
- **Secret Protection:** Blocks `Read`, `Write`, `Edit`, `MultiEdit`, `Grep`, `Glob`, and `Bash` tokens referencing `.env*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*credentials*`, `*secret*`, or `.ssh/`.
- **Active Scope Lock:** When `.agents/active-lock.json` exists, blocks file writes/edits outside `write_scope` (always permitting `.agents/history.jsonl` and `.agents/active-lock.json`).

> **Scope Boundary Note:** `scope-guard.py` blocks file-edit tools (`Write`/`Edit`/`MultiEdit`) and secret path tokens in shell commands, but does not parse arbitrary shell output redirections (e.g., `echo x > outside.txt`). Run `agent-log.py verify-scope` during `AUDIT & LOG` to catch any shell-written drift via `git status`.

---

## Testing & Validation

Run the full unit test suite (Python 3.11+, zero external dependencies):

```bash
python3 -m unittest discover -s obedient-ai/tests -v
```

Covered in [`obedient-ai/tests/test_disciplined_agent.py`](obedient-ai/tests/test_disciplined_agent.py):
1. `test_append_and_sync_latest_first` — Verifies reverse-chronological ordering across multiple agents.
2. `test_lock_collision_and_auto_unlock` — Verifies cross-agent `LOCK_COLLISION` rejection and automatic lock release on `append`.
3. `test_verify_scope_git_repo` — Verifies in-scope passes and out-of-scope `SCOPE_VIOLATION` detection in git repos.
4. `test_blocks_secret_read_and_bash` — Verifies `PreToolUse` blocking on `.env.local` reads and `*.pem` shell references.
5. `test_enforces_active_lock_write_scope` — Verifies active-lock enforcement allowing locked paths + `.agents/history.jsonl` while blocking unscheduled files.
6. `test_install_target_with_hook_is_idempotent` — Verifies `install.sh --target ... --with-hook` installs cleanly and doesn't duplicate hook entries on re-run.

### Observed Benchmark & Adversarial Test Results

Measured on macOS (Python 3.11.9) across unit tests, strict static checks, a 15-case `scope-guard.py` adversarial `stdin` matrix, and a 4-agent (`claude-code` → `codex` → `cursor` → `antigravity`) end-to-end simulation:

| Suite / Metric | Observed Result | Latency / Footprint |
| :--- | :--- | :--- |
| `unittest` (`test_disciplined_agent.py`) | **6 / 6 passed** | `435.3 ms` |
| `mypy --strict` + `ruff check` | **0 errors** | `498.0 ms` / `27.6 ms` |
| `scope-guard.py` secret blocks (`.env`, `.pem`, `.key`, `credentials.json`, `.ssh`, quoted `Bash`) | **8 / 8 blocked (`100%`)** | `17.8 ms` avg / call |
| `scope-guard.py` false-positive check (`user_secrets_manager.py`, `credential_flow.md`, `unittest`) | **3 / 3 allowed (`0%` FP)** | `17.8 ms` avg / call |
| `scope-guard.py` active-lock enforcement (`Edit`, `Write`, `create_file`, `.agents/history.jsonl`) | **4 / 4 enforced (`100%`)** | `17.8 ms` avg / call |
| Cross-agent lock collision (`codex` vs `claude-code`) | **Blocked (`rc=2`, `LOCK_COLLISION`)** | `33.7 ms` avg CLI |
| Same-agent lock merge + `sync` latest-first order | **Verified (`antigravity` → `claude-code`)** | `41.1 ms` (`sync`) |
| `install.sh --target ... --with-hook` × 2 | **Idempotent (`1` hook entry)** | — |
| `.agents/history.jsonl` handoff footprint | **Compact JSONL** | **`208.5 bytes` / entry** |
| 20 concurrent `agent-log.py append` processes | **20 / 20 valid JSONL lines (0 corruption)** | `175.5 ms` total |
| Fail-closed edge cases (corrupt lock, bad `stdin` JSON, unclosed `Bash` quote) | **Blocked (`rc=2`)**; `./` + `MultiEdit` allowed (`rc=0`) | — |
| Live IDE end-to-end tests (single-file, `.env` ambiguity halt, `parallel`/`sequential`/`gated` DAG) | **All 3 scenarios passed (`6 passed, 0 failed`, `.env` untouched)** | — |

---

## Limitations

- `scope-guard.py` blocks file-edit tools (`Write`/`Edit`/`MultiEdit`) and secret path tokens in shell commands, but cannot parse arbitrary shell output redirections (e.g., `echo x > outside.txt`).
- `fcntl` / `msvcrt` file locking in `agent-log.py` supports POSIX (`fcntl.flock`) and Windows (`msvcrt.locking`).
- The `PreToolUse` hook only runs in Claude Code; other agents rely on the `SKILL.md` prompt contract + `agent-log.py verify-scope` + `pre-commit-guard.py`.

## Known Gaps (Hardening Roadmap)

- [x] `pre-commit` hook to catch shell-written scope drift and staged secrets (`pre-commit-guard.py`)
- [x] Windows `fcntl` replacement via `msvcrt`
- [ ] JSON schema validation on `.agents/history.jsonl` entries
- [ ] Agent token/identity verification (currently honor-system `agent` ID)

## FAQ

**Why not just use a system prompt?**
A system prompt is a suggestion. `obedient-ai` is a contract—the output schema makes deviation structurally visible, the `PreToolUse` hook makes it structurally impossible for covered tools, and the audit log makes it verifiable after the fact.
