#!/usr/bin/env python3
"""Unit tests for merge_state.sh in git-merge-conflicts skill."""

import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MERGE_STATE_SH = os.path.join(SCRIPTS_DIR, "merge_state.sh")


def _git(cwd, *args, check=True):
    return subprocess.run(
        ["git", "-C", cwd, *args],
        capture_output=True,
        text=True,
        check=check,
    )


class TestMergeStateScript(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="test_merge_state_")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _init_repo(self):
        repo = os.path.join(self.tmp_dir, "repo")
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
        _git(repo, "config", "user.name", "Test User")
        _git(repo, "config", "user.email", "test@example.com")
        with open(os.path.join(repo, "file.txt"), "w", encoding="utf-8") as fh:
            fh.write("line1\n")
        _git(repo, "add", "file.txt")
        _git(repo, "commit", "-q", "-m", "initial")
        return repo

    def _create_conflict_branches(self, repo):
        _git(repo, "checkout", "-q", "-b", "side")
        with open(os.path.join(repo, "file.txt"), "w", encoding="utf-8") as fh:
            fh.write("side change\n")
        _git(repo, "add", "file.txt")
        _git(repo, "commit", "-q", "-m", "side change")

        _git(repo, "checkout", "-q", "main")
        with open(os.path.join(repo, "file.txt"), "w", encoding="utf-8") as fh:
            fh.write("main change\n")
        _git(repo, "add", "file.txt")
        _git(repo, "commit", "-q", "-m", "main change")

    def test_help_outside_git_repo_exits_zero(self):
        non_repo = os.path.join(self.tmp_dir, "non-repo")
        os.makedirs(non_repo)
        res = subprocess.run(
            ["bash", MERGE_STATE_SH, "--help"],
            cwd=non_repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("Usage:", res.stdout)

    def test_outside_git_repo_exits_one_with_message(self):
        non_repo = os.path.join(self.tmp_dir, "non-repo")
        os.makedirs(non_repo)
        res = subprocess.run(
            ["bash", MERGE_STATE_SH],
            cwd=non_repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("Not inside a git work tree.", res.stderr)

    def test_unknown_flag_exits_one(self):
        res = subprocess.run(
            ["bash", MERGE_STATE_SH, "--bogus"],
            cwd=self.tmp_dir,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("Unknown argument: --bogus", res.stderr)

    def test_clean_repo_reports_clean(self):
        repo = self._init_repo()
        res = subprocess.run(
            ["bash", MERGE_STATE_SH],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("# Operation State: CLEAN", res.stdout)

    def test_merge_conflict_detected_with_abort_hint(self):
        repo = self._init_repo()
        self._create_conflict_branches(repo)
        _git(repo, "merge", "side", check=False)

        res = subprocess.run(
            ["bash", MERGE_STATE_SH],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("# Operation State: IN_PROGRESS (merge)", res.stdout)
        self.assertIn("file.txt", res.stdout)
        self.assertIn("git merge --abort", res.stdout)

    def test_rebase_conflict_detected_with_non_interactive_continue(self):
        repo = self._init_repo()
        self._create_conflict_branches(repo)
        _git(repo, "checkout", "-q", "side")
        _git(repo, "rebase", "main", check=False)

        res = subprocess.run(
            ["bash", MERGE_STATE_SH],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("# Operation State: IN_PROGRESS (rebase)", res.stdout)
        self.assertIn("file.txt", res.stdout)
        self.assertIn("GIT_EDITOR=true git rebase --continue", res.stdout)

    def test_linked_worktree_merge_conflict_detected(self):
        repo = self._init_repo()
        self._create_conflict_branches(repo)
        wt_path = os.path.join(self.tmp_dir, "wt-side")
        _git(repo, "worktree", "add", wt_path, "side")
        _git(wt_path, "merge", "main", check=False)

        res = subprocess.run(
            ["bash", MERGE_STATE_SH],
            cwd=wt_path,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("# Operation State: IN_PROGRESS (merge)", res.stdout)
        self.assertIn("file.txt", res.stdout)

    def test_raw_output_emits_porcelain_v2(self):
        repo = self._init_repo()
        with open(os.path.join(repo, "untracked.txt"), "w", encoding="utf-8") as fh:
            fh.write("new\n")
        res = subprocess.run(
            ["bash", MERGE_STATE_SH, "--raw"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("? untracked.txt", res.stdout)


if __name__ == "__main__":
    unittest.main()
