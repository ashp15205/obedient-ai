#!/usr/bin/env python3
"""Git pre-commit hook blocking staged secrets and active-lock scope drift."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

__version__ = "v0.0.2"

SECRET_PATTERNS = (
    re.compile(r"(^|[\\/])\.env($|\.)", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx)$", re.IGNORECASE),
    re.compile(r"(^|[\\/])\.?(credentials|secrets?)([._\\/]|$)", re.IGNORECASE),
    re.compile(r"(^|[\\/])\.ssh([\\/]|$)", re.IGNORECASE),
)
ALWAYS_ALLOWED = {".agents/history.jsonl", ".agents/active-lock.json"}
DEFAULT_LOCK_TTL_SECONDS = 1800


def is_secret_path(path_str: str) -> bool:
    """Return True if staged path matches any protected credential/secret pattern."""
    return any(rx.search(path_str) for rx in SECRET_PATTERNS)


def is_lock_expired(lock_data: dict[str, Any], ttl_seconds: int = DEFAULT_LOCK_TTL_SECONDS) -> bool:
    """Return True if lock_data timestamp is older than ttl_seconds."""
    raw_ts = lock_data.get("ts")
    if not isinstance(raw_ts, str):
        return False
    try:
        lock_dt = datetime.strptime(raw_ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return (datetime.now(timezone.utc) - lock_dt).total_seconds() > ttl_seconds


def staged_files(repo: Path) -> list[str]:
    """Return staged file paths relative to repo root."""
    proc = subprocess.run(
        ["git", "-C", str(repo), "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]


def check_staged(repo: Path, files: list[str]) -> tuple[bool, str]:
    """Validate staged files against secret patterns and non-expired active-lock.json."""
    for path in files:
        if is_secret_path(path):
            return False, f"PRE_COMMIT_BLOCKED: staged secret path '{path}' is forbidden"

    lock_path = repo / ".agents/active-lock.json"
    if lock_path.exists():
        try:
            lock_data = json.loads(lock_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return False, "PRE_COMMIT_BLOCKED: .agents/active-lock.json is corrupted"
        if isinstance(lock_data, dict) and not is_lock_expired(lock_data):
            allowed = {p.lstrip("/") for p in lock_data.get("write_scope", [])}
            allowed.update(ALWAYS_ALLOWED)
            drift = [f for f in files if f not in allowed]
            if drift:
                return False, f"PRE_COMMIT_BLOCKED: staged files outside active write_scope: {drift}"

    return True, ""


def main() -> int:
    repo = Path(".").resolve()
    files = staged_files(repo)
    if not files:
        return 0
    ok, reason = check_staged(repo, files)
    if not ok:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
