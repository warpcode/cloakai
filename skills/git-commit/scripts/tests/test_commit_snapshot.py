"""Unit tests for commit_snapshot.py."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import commit_snapshot  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
    )


def _init_repo(repo: Path, *, branch: str = "feature/test", with_commit: bool = True) -> None:
    subprocess.run(["git", "init", "-b", branch, str(repo)], check=True, capture_output=True)
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@example.com")
    if with_commit:
        (repo / "README.md").write_text("hello\n", encoding="utf-8")
        _git(repo, "add", "README.md")
        _git(repo, "commit", "-m", "initial")


class CommitSnapshotTests(unittest.TestCase):
    def test_clean_repo_and_initial_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo, with_commit=False)
            snap = commit_snapshot.build_snapshot(repo)
            self.assertTrue(snap["repo"]["is_initial_commit"])
            self.assertTrue(snap["summary"]["clean"])

            (repo / "a.txt").write_text("ok\n", encoding="utf-8")
            _git(repo, "add", "a.txt")
            _git(repo, "commit", "-m", "init")
            snap2 = commit_snapshot.build_snapshot(repo)
            self.assertFalse(snap2["repo"]["is_initial_commit"])
            self.assertTrue(snap2["summary"]["clean"])

    def test_partial_staging_sensitive_redaction_and_whitespace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            f = repo / "mod.py"
            f.write_text("x = 1\n", encoding="utf-8")
            _git(repo, "add", "mod.py")
            _git(repo, "commit", "-m", "add mod")

            f.write_text("x = 1\nbreakpoint()  \n", encoding="utf-8")
            _git(repo, "add", "mod.py")
            f.write_text(
                "x = 1\nbreakpoint()  \napi_key = \"do_not_leak_99999\"\n",
                encoding="utf-8",
            )
            (repo / ".env").write_text("SECRET=abc123456\n", encoding="utf-8")
            (repo / ".env.example").write_text("SECRET=placeholder\n", encoding="utf-8")

            snap = commit_snapshot.build_snapshot(repo)
            self.assertEqual(snap["partially_staged_paths"], ["mod.py"])
            self.assertEqual(snap["sensitive_files"], [".env"])
            self.assertIn("partially_staged_files", snap["risk_flags"])
            self.assertIn("artifact_hits_detected", snap["risk_flags"])
            self.assertIn("whitespace_errors_detected", snap["risk_flags"])
            self.assertNotIn("do_not_leak_99999", json.dumps(snap))

    def test_in_progress_merge_marker_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            git_dir = repo / ".git"
            (git_dir / "MERGE_HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
            snap = commit_snapshot.build_snapshot(repo)
            self.assertIn("merge", snap["in_progress_ops"])
            self.assertIn("in_progress_op", snap["risk_flags"])

    def test_active_hook_detected_and_sample_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            hook = repo / ".git" / "hooks" / "pre-commit"
            hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            os.chmod(hook, hook.stat().st_mode | stat.S_IXUSR)
            snap = commit_snapshot.build_snapshot(repo)
            self.assertEqual(snap["hooks"]["active_hooks"], ["pre-commit"])
            self.assertIn("hooks_active", snap["risk_flags"])

    def test_large_file_flag_and_non_repo_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "blob.bin").write_bytes(b"\x00" * 2048)
            snap = commit_snapshot.build_snapshot(repo, max_file_bytes=1024)
            self.assertIn("large_files_detected", snap["risk_flags"])
            self.assertTrue(snap["files"]["untracked"][0]["large"])
            self.assertTrue(snap["files"]["untracked"][0]["binary"])

        with tempfile.TemporaryDirectory() as non_repo:
            with self.assertRaises(RuntimeError):
                commit_snapshot.build_snapshot(Path(non_repo))


if __name__ == "__main__":
    unittest.main()
