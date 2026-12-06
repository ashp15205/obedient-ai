#!/usr/bin/env python3
"""Unit tests for agent-log.py and scope-guard.py."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
AGENT_LOG_SCRIPT = SCRIPTS_DIR / "agent-log.py"
SCOPE_GUARD_SCRIPT = SCRIPTS_DIR / "scope-guard.py"
PRE_COMMIT_SCRIPT = SCRIPTS_DIR / "pre-commit-guard.py"


def load_module(name: str, path: Path) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


scope_guard = load_module("scope_guard", SCOPE_GUARD_SCRIPT)
pre_commit_guard = load_module("pre_commit_guard", PRE_COMMIT_SCRIPT)


class AgentLogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(AGENT_LOG_SCRIPT), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_append_and_sync_latest_first(self) -> None:
        r1 = self.run_cli(
            "append",
            "--repo", str(self.repo),
            "--agent", "claude-code",
            "--status", "DONE",
            "--scope", "src/a.py",
            "--touched", "src/a.py",
            "--summary", "first change",
            "--handoff", "codex check tests",
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)

        r2 = self.run_cli(
            "append",
            "--repo", str(self.repo),
            "--agent", "codex",
            "--status", "PARTIAL",
            "--scope", "tests/test_a.py",
            "--touched", "tests/test_a.py",
            "--summary", "second change",
            "--handoff", "fix edge case",
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)

        sync = self.run_cli("sync", "--repo", str(self.repo), "--limit", "5")
        self.assertEqual(sync.returncode, 0, sync.stderr)
        data = json.loads(sync.stdout)
        entries = data["latest_entries"]
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["agent"], "codex")
        self.assertEqual(entries[1]["agent"], "claude-code")

    def test_lock_collision_and_auto_unlock(self) -> None:
        l1 = self.run_cli("lock", "--repo", str(self.repo), "--agent", "claude-code", "--files", "src/app.py")
        self.assertEqual(l1.returncode, 0, l1.stderr)

        # Same agent re-locking another file merges write_scope rather than overwriting.
        l1_expand = self.run_cli("lock", "--repo", str(self.repo), "--agent", "claude-code", "--files", "src/util.py")
        self.assertEqual(l1_expand.returncode, 0, l1_expand.stderr)
        lock_data = json.loads((self.repo / ".agents/active-lock.json").read_text(encoding="utf-8"))
        self.assertEqual(lock_data["write_scope"], ["src/app.py", "src/util.py"])

        l2 = self.run_cli("lock", "--repo", str(self.repo), "--agent", "codex", "--files", "src/app.py")
        self.assertEqual(l2.returncode, 2)
        self.assertIn("LOCK_COLLISION", l2.stderr)

        # Appending as claude-code automatically releases its active lock.
        app = self.run_cli(
            "append",
            "--repo", str(self.repo),
            "--agent", "claude-code",
            "--status", "DONE",
            "--scope", "src/app.py",
            "--touched", "src/app.py",
            "--summary", "updated app",
        )
        self.assertEqual(app.returncode, 0, app.stderr)
        self.assertFalse((self.repo / ".agents/active-lock.json").exists())

    def test_verify_scope_git_repo(self) -> None:
        subprocess.run(["git", "init", str(self.repo)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.name", "test"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.email", "test@example.com"], check=True, capture_output=True)
        (self.repo / "tracked.txt").write_text("v1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.repo), "add", "tracked.txt"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-m", "init"], check=True, capture_output=True)

        # Modified tracked file has leading space in `git status --short` (" M tracked.txt")
        (self.repo / "tracked.txt").write_text("v2\n", encoding="utf-8")
        (self.repo / "allowed.txt").write_text("ok\n", encoding="utf-8")
        ok = self.run_cli("verify-scope", "--repo", str(self.repo), "--scope", "tracked.txt", "allowed.txt")
        self.assertEqual(ok.returncode, 0, ok.stderr)

        (self.repo / "rogue.txt").write_text("oops\n", encoding="utf-8")
        bad = self.run_cli("verify-scope", "--repo", str(self.repo), "--scope", "tracked.txt", "allowed.txt")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("rogue.txt", bad.stderr)


class ScopeGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_blocks_secret_read_and_bash(self) -> None:
        allowed, reason = scope_guard.check_payload({
            "tool_name": "Read",
            "tool_input": {"file_path": str(self.repo / ".env.local")},
            "cwd": str(self.repo),
        })
        self.assertFalse(allowed)
        self.assertIn("BLOCKED", reason)

        allowed_cmd, _ = scope_guard.check_payload({
            "tool_name": "Bash",
            "tool_input": {"command": 'cat "certs/my prod.pem"'},
            "cwd": str(self.repo),
        })
        self.assertFalse(allowed_cmd)

        allowed_src, _ = scope_guard.check_payload({
            "tool_name": "Read",
            "tool_input": {"file_path": str(self.repo / "src/user_secrets_manager.py")},
            "cwd": str(self.repo),
        })
        self.assertTrue(allowed_src)

    def test_enforces_active_lock_write_scope(self) -> None:
        lock_path = self.repo / ".agents/active-lock.json"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_text(json.dumps({"agent": "claude-code", "write_scope": ["src/main.py"]}), encoding="utf-8")

        ok, _ = scope_guard.check_payload({
            "tool_name": "Edit",
            "tool_input": {"file_path": str(self.repo / "src/main.py")},
            "cwd": str(self.repo),
        })
        self.assertTrue(ok)

        ok_log, _ = scope_guard.check_payload({
            "tool_name": "Write",
            "tool_input": {"file_path": str(self.repo / ".agents/history.jsonl")},
            "cwd": str(self.repo),
        })
        self.assertTrue(ok_log)

        bad, reason = scope_guard.check_payload({
            "tool_name": "Write",
            "tool_input": {"file_path": str(self.repo / "src/other.py")},
            "cwd": str(self.repo),
        })
        self.assertFalse(bad)
        self.assertIn("outside locked write_scope", reason)


class InstallerTests(unittest.TestCase):
    def test_install_target_with_hook_is_idempotent(self) -> None:
        install_sh = Path(__file__).resolve().parent.parent.parent / "install.sh"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            for _ in range(2):
                proc = subprocess.run(
                    ["bash", str(install_sh), "--target", str(target), "--with-hook"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)

            self.assertTrue((target / ".agents/skills/obedient-ai/SKILL.md").is_file())
            settings = json.loads((target / ".claude/settings.json").read_text(encoding="utf-8"))
            self.assertEqual(len(settings["hooks"]["PreToolUse"]), 1)

    def test_install_target_sets_git_pre_commit_hook(self) -> None:
        install_sh = Path(__file__).resolve().parent.parent.parent / "install.sh"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            subprocess.run(["git", "init", str(target)], check=True, capture_output=True)
            proc = subprocess.run(
                ["bash", str(install_sh), "--target", str(target), "--with-hook"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            hook_file = target / ".git/hooks/pre-commit"
            self.assertTrue(hook_file.is_file())
            self.assertIn("pre-commit-guard.py", hook_file.read_text(encoding="utf-8"))

            un = subprocess.run(
                ["bash", str(install_sh), "--target", str(target), "--uninstall"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(un.returncode, 0, un.stderr)
            self.assertFalse((target / ".agents/skills/obedient-ai").exists())
            self.assertFalse(hook_file.exists())
            settings_after = json.loads((target / ".claude/settings.json").read_text(encoding="utf-8"))
            self.assertNotIn("hooks", settings_after)


class StaleLockAndPreCommitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_stale_lock_expires_and_force_overrides(self) -> None:
        lock_path = self.repo / ".agents/active-lock.json"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_text(
            json.dumps({"ts": "2020-01-01T00:00:00Z", "agent": "claude-code", "write_scope": ["src/a.py"]}),
            encoding="utf-8",
        )
        p_expired = subprocess.run(
            [sys.executable, str(AGENT_LOG_SCRIPT), "lock", "--repo", str(self.repo), "--agent", "codex", "--files", "src/a.py"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p_expired.returncode, 0, p_expired.stderr)

        # Fresh lock from codex blocks antigravity unless --force is passed.
        p_blocked = subprocess.run(
            [sys.executable, str(AGENT_LOG_SCRIPT), "lock", "--repo", str(self.repo), "--agent", "antigravity", "--files", "src/a.py"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p_blocked.returncode, 2)

        p_forced = subprocess.run(
            [sys.executable, str(AGENT_LOG_SCRIPT), "lock", "--repo", str(self.repo), "--agent", "antigravity", "--files", "src/a.py", "--force"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p_forced.returncode, 0, p_forced.stderr)

    def test_pre_commit_blocks_secrets_and_scope_drift(self) -> None:
        ok, _ = pre_commit_guard.check_staged(self.repo, ["src/app.py"])
        self.assertTrue(ok)

        bad_secret, msg = pre_commit_guard.check_staged(self.repo, [".env.production"])
        self.assertFalse(bad_secret)
        self.assertIn("PRE_COMMIT_BLOCKED", msg)

        lock_path = self.repo / ".agents/active-lock.json"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_text(
            json.dumps({"ts": "2099-01-01T00:00:00Z", "agent": "codex", "write_scope": ["src/app.py"]}),
            encoding="utf-8",
        )
        bad_drift, msg_drift = pre_commit_guard.check_staged(self.repo, ["src/rogue.py"])
        self.assertFalse(bad_drift)
        self.assertIn("outside active write_scope", msg_drift)


if __name__ == "__main__":
    unittest.main()
