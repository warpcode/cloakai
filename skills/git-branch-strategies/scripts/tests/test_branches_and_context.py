#!/usr/bin/env python3
"""Unit tests for branches.sh and context.sh in git-branch-strategies skill."""

import os
import re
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
        self.context_dirs = []

    def tearDown(self):
        for path in self.context_dirs:
            shutil.rmtree(path, ignore_errors=True)
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _track_context_dir(self, stdout):
        match = re.search(r"Files are in `([^`]+)/`", stdout)
        if match:
            self.context_dirs.append(match.group(1))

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

    def test_context_help_direct_exec_and_short_flag(self):
        for flag in ("--help", "-h"):
            res = subprocess.run(
                [CONTEXT_SH, flag],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=f"{flag}: {res.stderr}")
            self.assertIn("Usage:", res.stdout)
            self.assertNotIn("FAILED", res.stdout)

    def test_context_rejects_unknown_flag(self):
        res = subprocess.run(
            [CONTEXT_SH, "--bad-flag", "main"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("Unknown argument: --bad-flag", res.stderr)
        self.assertIn("Usage:", res.stderr)

    def test_context_remote_check_exact_ref_and_origin_prefix(self):
        repo = self._init_repo_with_origin()
        _git(repo, "checkout", "-q", "-b", "feature-x")
        with open(os.path.join(repo, "feat.txt"), "w", encoding="utf-8") as fh:
            fh.write("feature work\n")
        _git(repo, "add", "feat.txt")
        _git(repo, "commit", "-q", "-m", "feature commit")
        _git(repo, "push", "-q", "origin", "feature-x")

        _git(repo, "checkout", "-q", "-b", "feat/sub-extra", "main")
        _git(repo, "commit", "--allow-empty", "-q", "-m", "slashed extra")
        _git(repo, "push", "-q", "origin", "feat/sub-extra")

        _git(repo, "checkout", "-q", "-b", "feature", "main")
        _git(repo, "checkout", "-q", "-b", "feat/sub", "main")

        res_miss = subprocess.run(
            [CONTEXT_SH, "main", "feature"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self._track_context_dir(res_miss.stdout)
        self.assertEqual(res_miss.returncode, 0, msg=res_miss.stderr)
        self.assertIn("| Head on origin | No |", res_miss.stdout)

        res_hit = subprocess.run(
            [CONTEXT_SH, "origin/main", "feature-x"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self._track_context_dir(res_hit.stdout)
        self.assertEqual(res_hit.returncode, 0, msg=res_hit.stderr)
        self.assertIn("| Base on origin | Yes |", res_hit.stdout)
        self.assertIn("| Head on origin | Yes |", res_hit.stdout)

        res_slash_miss = subprocess.run(
            [CONTEXT_SH, "main", "feat/sub"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self._track_context_dir(res_slash_miss.stdout)
        self.assertEqual(res_slash_miss.returncode, 0, msg=res_slash_miss.stderr)
        self.assertIn("| Head on origin | No |", res_slash_miss.stdout)

    def test_context_reports_unreachable_origin_separately(self):
        repo = self._init_repo_with_origin()
        _git(repo, "remote", "set-url", "origin", os.path.join(self.tmp_dir, "missing.git"))
        _git(repo, "checkout", "-q", "-b", "local-only", "main")

        res = subprocess.run(
            [CONTEXT_SH, "main", "local-only"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self._track_context_dir(res.stdout)
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("| Base on origin | Unknown (origin unreachable) |", res.stdout)
        self.assertIn("| Head on origin | Unknown (origin unreachable) |", res.stdout)
        self.assertIn("failed to query origin", res.stderr)

    def test_branches_recognizes_and_skips_worktree_checked_out_merged_branch(self):
        repo = self._init_repo_with_origin()
        _git(repo, "checkout", "-q", "-b", "wt-merged")
        _git(repo, "checkout", "-q", "-b", "normal-merged", "main")
        _git(repo, "checkout", "-q", "main")
        wt_path = os.path.join(self.tmp_dir, "wt-merged-dir")
        _git(repo, "worktree", "add", wt_path, "wt-merged")

        # Detached worktree should not break worktree branch detection.
        detached_path = os.path.join(self.tmp_dir, "wt-detached")
        _git(repo, "worktree", "add", "--detach", detached_path, "HEAD")

        res = subprocess.run(
            ["bash", BRANCHES_SH, "--delete-merged"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertEqual(res.stderr, "")
        wt_line = [ln for ln in res.stdout.splitlines() if ln.startswith("| wt-merged |")][0]
        self.assertTrue(wt_line.endswith("| Yes |"), msg=f"Unexpected row: {wt_line}")
        self.assertIn("Skipped (checked out in another worktree): wt-merged", res.stdout)

        wt_branches = _git(repo, "branch", "--list", "wt-merged").stdout.strip()
        self.assertIn("wt-merged", wt_branches)
        normal_branches = _git(repo, "branch", "--list", "normal-merged").stdout.strip()
        self.assertEqual(normal_branches, "")

    def test_branches_detached_only_worktree_deletes_normal_merged(self):
        repo = self._init_repo_with_origin()
        _git(repo, "checkout", "-q", "-b", "normal-merged", "main")
        _git(repo, "checkout", "-q", "main")
        detached_path = os.path.join(self.tmp_dir, "wt-detached-only")
        _git(repo, "worktree", "add", "--detach", detached_path, "HEAD")

        res = subprocess.run(
            ["bash", BRANCHES_SH, "--delete-merged"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertEqual(res.stderr, "")
        self.assertEqual(_git(repo, "branch", "--list", "normal-merged").stdout.strip(), "")
        self.assertNotIn("Skipped (checked out in another worktree):", res.stdout)

    def test_branches_pipe_in_branch_name_not_split(self):
        repo = self._init_repo_with_origin()
        pipe_branch = "pipe|branch"
        _git(repo, "checkout", "-q", "-b", pipe_branch, "main")
        _git(repo, "checkout", "-q", "main")

        res = subprocess.run(
            ["bash", BRANCHES_SH, "--delete-merged"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertNotIn("branch 'pipe' not found", res.stdout + res.stderr)
        self.assertIn(f"| {pipe_branch} |", res.stdout)
        self.assertNotIn("| pipe | branch |", res.stdout)
        self.assertEqual(_git(repo, "branch", "--list", pipe_branch).stdout.strip(), "")

    def test_context_fetches_remote_only_base_in_single_branch_clone(self):
        origin_bare = os.path.join(self.tmp_dir, "single-origin.git")
        subprocess.run(
            ["git", "init", "-q", "--bare", "--initial-branch=main", origin_bare],
            check=True,
        )
        seed = os.path.join(self.tmp_dir, "seed")
        subprocess.run(["git", "init", "-q", "-b", "main", seed], check=True)
        _git(seed, "config", "user.name", "Test User")
        _git(seed, "config", "user.email", "test@example.com")
        _git(seed, "remote", "add", "origin", origin_bare)
        with open(os.path.join(seed, "README.md"), "w", encoding="utf-8") as fh:
            fh.write("base\n")
        _git(seed, "add", "README.md")
        _git(seed, "commit", "-q", "-m", "initial")
        _git(seed, "push", "-q", "-u", "origin", "main")
        _git(seed, "checkout", "-q", "-b", "other-base")
        _git(seed, "push", "-q", "origin", "other-base")
        _git(seed, "checkout", "-q", "main")
        with open(os.path.join(seed, "README.md"), "a", encoding="utf-8") as fh:
            fh.write("main update\n")
        _git(seed, "add", "README.md")
        _git(seed, "commit", "-q", "-m", "advance main")
        _git(seed, "push", "-q", "origin", "main")

        clone = os.path.join(self.tmp_dir, "single-clone")
        subprocess.run(
            ["git", "clone", "-q", "--single-branch", "--branch", "main", origin_bare, clone],
            check=True,
        )
        _git(clone, "config", "user.name", "Test User")
        _git(clone, "config", "user.email", "test@example.com")
        _git(clone, "checkout", "-q", "-b", "feat/x")
        with open(os.path.join(clone, "feat.txt"), "w", encoding="utf-8") as fh:
            fh.write("new feature\n")
        _git(clone, "add", "feat.txt")
        _git(clone, "commit", "-q", "-m", "add feat.txt")

        res = subprocess.run(
            [CONTEXT_SH, "origin/other-base", "feat/x"],
            cwd=clone,
            capture_output=True,
            text=True,
        )
        self._track_context_dir(res.stdout)
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        self.assertIn("| Base on origin | Yes |", res.stdout)
        match = re.search(r"Files are in `([^`]+)/`", res.stdout)
        self.assertIsNotNone(match, msg=res.stdout)
        ctx_dir = match.group(1)
        with open(os.path.join(ctx_dir, "commits.log"), encoding="utf-8") as fh:
            self.assertTrue(fh.read().strip(), "commits.log should not be empty")
        with open(os.path.join(ctx_dir, "changes.diff"), encoding="utf-8") as fh:
            self.assertIn("feat.txt", fh.read())

        # Force-push rewritten other-base on origin and verify non-origin-prefixed base updates.
        _git(seed, "checkout", "-q", "other-base")
        with open(os.path.join(seed, "README.md"), "w", encoding="utf-8") as fh:
            fh.write("rewritten base\n")
        _git(seed, "add", "README.md")
        _git(seed, "commit", "-q", "--amend", "-m", "rewritten other-base")
        _git(seed, "push", "-q", "--force", "origin", "other-base")
        expected_sha = _git(seed, "rev-parse", "other-base").stdout.strip()

        res_fp = subprocess.run(
            [CONTEXT_SH, "other-base", "feat/x"],
            cwd=clone,
            capture_output=True,
            text=True,
        )
        self._track_context_dir(res_fp.stdout)
        self.assertEqual(res_fp.returncode, 0, msg=f"stdout={res_fp.stdout}\nstderr={res_fp.stderr}")
        self.assertIn("| Base on origin | Yes |", res_fp.stdout)
        self.assertEqual(
            _git(clone, "rev-parse", "refs/remotes/origin/other-base").stdout.strip(),
            expected_sha,
        )
        match_fp = re.search(r"Files are in `([^`]+)/`", res_fp.stdout)
        self.assertIsNotNone(match_fp, msg=res_fp.stdout)
        with open(os.path.join(match_fp.group(1), "commits.log"), encoding="utf-8") as fh:
            self.assertTrue(fh.read().strip(), "commits.log should not be empty after force-push")

        # Force-push a second time and verify cached origin/<base> also refreshes.
        with open(os.path.join(seed, "README.md"), "w", encoding="utf-8") as fh:
            fh.write("rewritten base 2\n")
        _git(seed, "add", "README.md")
        _git(seed, "commit", "-q", "--amend", "-m", "rewritten other-base 2")
        _git(seed, "push", "-q", "--force", "origin", "other-base")
        expected_sha_2 = _git(seed, "rev-parse", "other-base").stdout.strip()

        res_fp2 = subprocess.run(
            [CONTEXT_SH, "origin/other-base", "feat/x"],
            cwd=clone,
            capture_output=True,
            text=True,
        )
        self._track_context_dir(res_fp2.stdout)
        self.assertEqual(res_fp2.returncode, 0, msg=f"stdout={res_fp2.stdout}\nstderr={res_fp2.stderr}")
        self.assertEqual(
            _git(clone, "rev-parse", "refs/remotes/origin/other-base").stdout.strip(),
            expected_sha_2,
        )


if __name__ == "__main__":
    unittest.main()
