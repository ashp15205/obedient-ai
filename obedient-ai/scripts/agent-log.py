#!/usr/bin/env python3
"""Zero-dependency CLI for multi-agent sync, scope locking, and audit logging."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

__version__ = "v0.0.2"

_fcntl: Any
_msvcrt: Any
try:
    import fcntl

    _fcntl = fcntl
except ImportError:
    _fcntl = None

if _fcntl is None:
    try:
        import msvcrt

        _msvcrt = msvcrt
    except ImportError:
        _msvcrt = None
else:
    _msvcrt = None


def _flock(fh: IO[str]) -> None:
    if _fcntl is not None:
        _fcntl.flock(fh.fileno(), _fcntl.LOCK_EX)
    elif _msvcrt is not None:
        try:
            fh.seek(0)
            _msvcrt.locking(fh.fileno(), _msvcrt.LK_LOCK, 1)
        except OSError:
            pass


def _funlock(fh: IO[str]) -> None:
    if _fcntl is not None:
        _fcntl.flock(fh.fileno(), _fcntl.LOCK_UN)
    elif _msvcrt is not None:
        try:
            fh.seek(0)
            _msvcrt.locking(fh.fileno(), _msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

VALID_AGENTS = {"claude-code", "codex", "cursor", "antigravity", "gemini", "other"}
VALID_STATUSES = {"DONE", "PARTIAL", "BLOCKED"}
DEFAULT_LOCK_TTL_SECONDS = 1800
LOG_REL = Path(".agents/history.jsonl")
LOCK_REL = Path(".agents/active-lock.json")


def is_lock_expired(lock_data: dict[str, Any], ttl_seconds: int) -> bool:
    """Return True if lock_data timestamp is older than ttl_seconds."""
    if ttl_seconds <= 0:
        return False
    raw_ts = lock_data.get("ts")
    if not isinstance(raw_ts, str):
        return False
    try:
        lock_dt = datetime.strptime(raw_ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return (datetime.now(timezone.utc) - lock_dt).total_seconds() > ttl_seconds


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_git(repo: Path, args: list[str]) -> tuple[int, str]:
    """Run a git subcommand inside repo; return (returncode, stdout)."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode, proc.stdout.rstrip("\r\n")
    except FileNotFoundError:
        return 1, ""


def git_metadata(repo: Path) -> tuple[bool, str, str, list[str]]:
    """Return (is_git, branch, short_sha, status_lines)."""
    rc, _ = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0:
        return False, "-", "-", []
    _, branch = run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
    _, sha = run_git(repo, ["rev-parse", "--short", "HEAD"])
    _, status_out = run_git(repo, ["status", "--short"])
    lines = [ln for ln in status_out.splitlines() if ln.strip()]
    return True, branch or "-", sha or "-", lines


def normalize_rel(repo: Path, raw_path: str) -> str:
    """Normalize a path relative to repo root using forward slashes."""
    p = Path(raw_path)
    if p.is_absolute():
        try:
            p = p.resolve().relative_to(repo.resolve())
        except ValueError:
            return p.as_posix()
    s = p.as_posix()
    while s.startswith("./"):
        s = s[2:]
    return s.lstrip("/")


def cmd_sync(args: argparse.Namespace) -> int:
    """Print latest-first agent log entries, active lock, and repo status."""
    repo = Path(args.repo).resolve()
    log_path = repo / LOG_REL
    lock_path = repo / LOCK_REL
    is_git, branch, sha, status_lines = git_metadata(repo)

    entries: list[dict[str, Any]] = []
    if log_path.exists() and args.limit > 0:
        raw_lines = [ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        for ln in reversed(raw_lines[-args.limit:]):
            try:
                entries.append(json.loads(ln))
            except json.JSONDecodeError:
                entries.append({"raw": ln, "parse_error": True})

    active_lock = None
    if lock_path.exists():
        try:
            active_lock = json.loads(lock_path.read_text(encoding="utf-8"))
            if isinstance(active_lock, dict) and is_lock_expired(active_lock, DEFAULT_LOCK_TTL_SECONDS):
                active_lock["expired"] = True
        except json.JSONDecodeError:
            active_lock = {"parse_error": True}

    out = {
        "git": {"enabled": is_git, "branch": branch, "commit": sha, "dirty_count": len(status_lines), "status": status_lines},
        "active_lock": active_lock,
        "latest_entries": entries,
    }
    print(json.dumps(out, indent=2))
    return 0


def cmd_lock(args: argparse.Namespace) -> int:
    """Acquire an active write-scope lock if no conflicting agent lock exists."""
    repo = Path(args.repo).resolve()
    lock_path = repo / LOCK_REL
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    requested = [normalize_rel(repo, f) for f in args.files]

    merged_scope = requested
    if lock_path.exists():
        try:
            existing = json.loads(lock_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}
        owner = existing.get("agent")
        existing_files = set(existing.get("write_scope", []))
        overlap = sorted(existing_files.intersection(requested))
        expired = is_lock_expired(existing, args.ttl)
        if owner and owner != args.agent and overlap and not args.force and not expired:
            print(
                f"LOCK_COLLISION: agent={owner} holds lock on {overlap}",
                file=sys.stderr,
            )
            return 2
        if owner == args.agent and not expired:
            merged_scope = sorted(existing_files | set(requested))

    payload = {
        "ts": utc_now_iso(),
        "agent": args.agent,
        "write_scope": merged_scope,
    }
    tmp_path = lock_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, lock_path)
    print(f"LOCKED {args.agent}: {len(requested)} file(s)")
    return 0


def cmd_unlock(args: argparse.Namespace) -> int:
    """Release the active write-scope lock."""
    repo = Path(args.repo).resolve()
    lock_path = repo / LOCK_REL
    if lock_path.exists():
        lock_path.unlink()
        print("UNLOCKED")
    else:
        print("NO_ACTIVE_LOCK")
    return 0


def cmd_append(args: argparse.Namespace) -> int:
    """Validate and atomically append a single-line audit record to .agents/history.jsonl."""
    if args.agent not in VALID_AGENTS:
        print(f"INVALID_AGENT: {args.agent} (expected one of {sorted(VALID_AGENTS)})", file=sys.stderr)
        return 2
    if args.status not in VALID_STATUSES:
        print(f"INVALID_STATUS: {args.status} (expected one of {sorted(VALID_STATUSES)})", file=sys.stderr)
        return 2

    repo = Path(args.repo).resolve()
    log_path = repo / LOG_REL
    log_path.parent.mkdir(parents=True, exist_ok=True)
    _, branch, sha, _ = git_metadata(repo)

    scope_list = [normalize_rel(repo, x) for x in args.scope if x.strip()]
    touched_list = [normalize_rel(repo, x) for x in args.touched if x.strip()]

    record = {
        "ts": utc_now_iso(),
        "agent": args.agent,
        "branch": branch,
        "commit": sha,
        "status": args.status,
        "scope_locked": scope_list,
        "files_touched": touched_list,
        "summary": args.summary.strip()[:120],
        "handoff": args.handoff.strip()[:120],
    }
    line = json.dumps(record, separators=(",", ":")) + "\n"

    with log_path.open("a", encoding="utf-8") as fh:
        _flock(fh)
        try:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())
        finally:
            _funlock(fh)

    # Release matching agent's active lock automatically on audit completion.
    lock_path = repo / LOCK_REL
    if lock_path.exists():
        try:
            existing = json.loads(lock_path.read_text(encoding="utf-8"))
            if existing.get("agent") == args.agent:
                lock_path.unlink()
        except (json.JSONDecodeError, OSError):
            pass

    print(f"LOGGED {record['ts']} {args.agent} {args.status}")
    return 0


def cmd_verify_scope(args: argparse.Namespace) -> int:
    """Verify git working-tree changes stay within the locked write scope."""
    repo = Path(args.repo).resolve()
    is_git, _, _, status_lines = git_metadata(repo)
    if not is_git:
        print("VERIFY_SKIPPED: not a git repository")
        return 0

    allowed = {normalize_rel(repo, p) for p in args.scope}
    allowed.update({LOG_REL.as_posix(), LOCK_REL.as_posix()})

    violations: list[str] = []
    for ln in status_lines:
        raw = ln[3:].strip()
        if " -> " in raw:
            raw = raw.split(" -> ", 1)[1].strip()
        norm = normalize_rel(repo, raw)
        if norm not in allowed:
            violations.append(norm)

    if violations:
        print(f"SCOPE_VIOLATION: {violations}", file=sys.stderr)
        return 2
    print("SCOPE_OK")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Disciplined Agent multi-agent log & lock helper.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync", help="Read latest-first audit log entries and repo status.")
    p_sync.add_argument("--repo", default=".")
    p_sync.add_argument("--limit", type=int, default=5)
    p_sync.set_defaults(func=cmd_sync)

    p_lock = sub.add_parser("lock", help="Acquire write-scope lock.")
    p_lock.add_argument("--repo", default=".")
    p_lock.add_argument("--agent", required=True)
    p_lock.add_argument("--files", nargs="+", required=True)
    p_lock.add_argument("--ttl", type=int, default=DEFAULT_LOCK_TTL_SECONDS, help="Lock expiry in seconds (0 disables).")
    p_lock.add_argument("--force", action="store_true", help="Override an active lock from another agent.")
    p_lock.set_defaults(func=cmd_lock)

    p_unlock = sub.add_parser("unlock", help="Release active write-scope lock.")
    p_unlock.add_argument("--repo", default=".")
    p_unlock.set_defaults(func=cmd_unlock)

    p_append = sub.add_parser("append", help="Append audit record to .agents/history.jsonl.")
    p_append.add_argument("--repo", default=".")
    p_append.add_argument("--agent", required=True)
    p_append.add_argument("--status", required=True)
    p_append.add_argument("--scope", nargs="*", default=[])
    p_append.add_argument("--touched", nargs="*", default=[])
    p_append.add_argument("--summary", required=True)
    p_append.add_argument("--handoff", default="none")
    p_append.set_defaults(func=cmd_append)

    p_verify = sub.add_parser("verify-scope", help="Check git status against locked write scope.")
    p_verify.add_argument("--repo", default=".")
    p_verify.add_argument("--scope", nargs="+", required=True)
    p_verify.set_defaults(func=cmd_verify_scope)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    func = args.func
    return int(func(args))


if __name__ == "__main__":
    raise SystemExit(main())
