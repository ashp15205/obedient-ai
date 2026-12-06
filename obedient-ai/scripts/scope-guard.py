#!/usr/bin/env python3
"""PreToolUse hook enforcing secret-file blocks and .agents/active-lock.json write scope."""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any

__version__ = "v0.0.1"

SECRET_PATTERNS = (
    re.compile(r"(^|[\\/])\.env($|\.)", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx)$", re.IGNORECASE),
    re.compile(r"(^|[\\/])\.?(credentials|secrets?)([._\\/]|$)", re.IGNORECASE),
    re.compile(r"(^|[\\/])\.ssh([\\/]|$)", re.IGNORECASE),
)

WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "write_file", "edit_file", "create_file"}
READ_TOOLS = {"Read", "read_file", "Grep", "Glob"}
SHELL_TOOLS = {"Bash", "run_command"}
ALWAYS_ALLOWED_WRITES = {".agents/history.jsonl", ".agents/active-lock.json"}


def is_secret_path(path_str: str) -> bool:
    """Return True if path matches any protected credential/secret pattern."""
    return any(rx.search(path_str) for rx in SECRET_PATTERNS)


def normalize_rel(cwd: Path, raw_path: str) -> str:
    """Normalize raw_path relative to cwd using POSIX slashes."""
    p = Path(raw_path)
    if p.is_absolute():
        try:
            p = p.resolve().relative_to(cwd.resolve())
        except ValueError:
            return p.as_posix()
    s = p.as_posix()
    while s.startswith("./"):
        s = s[2:]
    return s.lstrip("/")


def extract_path(tool_input: dict[str, Any]) -> str:
    """Extract target path from common tool payload keys."""
    for key in ("file_path", "path", "Path", "target_file"):
        val = tool_input.get(key)
        if isinstance(val, str) and val:
            return val
    return ""


def check_payload(payload: dict[str, Any]) -> tuple[bool, str]:
    """Return (allowed, block_reason) for a PreToolUse hook JSON payload."""
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}
    cwd = Path(payload.get("cwd") or ".").resolve()

    if tool_name in SHELL_TOOLS:
        cmd = tool_input.get("command") or tool_input.get("CommandLine") or ""
        try:
            tokens = shlex.split(cmd)
        except ValueError:
            tokens = re.split(r"\s+", cmd)
        for token in tokens:
            if token and is_secret_path(token):
                return False, f"BLOCKED: shell command references protected secret path '{token}'"
        return True, ""

    target = extract_path(tool_input)
    if not target:
        return True, ""

    if (tool_name in READ_TOOLS or tool_name in WRITE_TOOLS) and is_secret_path(target):
        return False, f"BLOCKED: access to protected secret path '{target}' is forbidden"

    if tool_name in WRITE_TOOLS:
        lock_file = cwd / ".agents/active-lock.json"
        if lock_file.exists():
            try:
                lock_data = json.loads(lock_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return False, "BLOCKED: .agents/active-lock.json is corrupted"
            scope = {normalize_rel(cwd, p) for p in lock_data.get("write_scope", [])}
            scope.update(ALWAYS_ALLOWED_WRITES)
            rel_target = normalize_rel(cwd, target)
            if rel_target not in scope:
                return False, f"BLOCKED: '{rel_target}' is outside locked write_scope {sorted(scope)}"

    return True, ""


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f"scope-guard: invalid JSON input: {exc}", file=sys.stderr)
        return 2

    allowed, reason = check_payload(payload)
    if not allowed:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
