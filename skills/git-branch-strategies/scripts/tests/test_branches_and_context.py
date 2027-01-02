#!/usr/bin/env python3
"""Unit tests for branches.sh and context.sh in git-branch-strategies skill."""

import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BRANCHES_SH = os.path.join(SCRIPTS_DIR, "branches.sh")
CONTEXT_SH = os.path.join(SCRIPTS_DIR, "context.sh")


def _git(cwd, *args):
    return subprocess.run(
        ["git", "-C", cwd, *args],
        capture_output=True,
        text=True,
        check=True,
    )


class TestBranchesAndContext(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="test_branches_context_")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _init_repo_with_origin(self):
        origin_bare = os.path.join(self.tmp_dir, "origin.git")
        subprocess.run(
            ["git", "init", "-q", "--bare", "--initial-branch=main", origin_bare],
            check=True,
        )
        repo = os.path.join(self.tmp_dir, "repo")
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
        _git(repo, "config", "user.name", "Test User")
        _git(repo, "config", "user.email", "test@example.com")
        _git(repo, "remote", "add", "origin", origin_bare)
        with open(os.path.join(repo, "README.md"), "w", encoding="utf-8") as fh:
            fh.write("base\n")
        _git(repo, "add", "README.md")
        _git(repo, "commit", "-q", "-m", "initial")
        _git(repo, "push", "-q", "-u", "origin", "main")
        return repo

    def test_context_help_exits_zero_without_failed_banner(self):
        res = subprocess.run(
            ["bash", CONTEXT_SH, "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("Usage:", res.stdout)
        self.assertNotIn("FAILED", res.stdout)

    def test_context_remote_check_uses_exact_ref_match(self):
        repo = self._init_repo_with_origin()
        _git(repo, "checkout", "-q", "-b", "feature-x")
        with open(os.path.join(repo, "feat.txt"), "w", encoding="utf-8") as fh:
            fh.write("feature work\n")
        _git(repo, "add", "feat.txt")
        _git(repo, "commit", "-q", "-m", "feature commit")
        _git(repo, "push", "-q", "origin", "feature-x")

        _git(repo, "checkout", "-q", "-b", "feat", "main")
        res = subprocess.run(
            ["bash", CONTEXT_SH, "main", "feat"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        self.assertIn("| Head on origin | No |", res.stdout)

    def test_branches_recognizes_and_skips_worktree_checked_out_merged_branch(self):
        repo = self._init_repo_with_origin()
        _git(repo, "checkout", "-q", "-b", "wt-merged")
        _git(repo, "checkout", "-q", "main")
        wt_path = os.path.join(self.tmp_dir, "wt-merged-dir")
        _git(repo, "worktree", "add", wt_path, "wt-merged")

        res = subprocess.run(
            ["bash", BRANCHES_SH, "--delete-merged"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("| wt-merged |", res.stdout)
        wt_line = [ln for ln in res.stdout.splitlines() if ln.startswith("| wt-merged |")][0]
        self.assertTrue(wt_line.endswith("| Yes |"), msg=f"Unexpected row: {wt_line}")
        self.assertIn("No merged local branches to delete.", res.stdout)


if __name__ == "__main__":
    unittest.main()
