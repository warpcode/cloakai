#!/usr/bin/env python3
"""Unit and integration tests for pr_sync.sh in git-merge-strategies skill."""

import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PR_SYNC_SH = os.path.join(SCRIPTS_DIR, "pr_sync.sh")


def _pr_sync_tmp_dir():
    return (os.environ.get("TMPDIR") or "/tmp").rstrip("/") or "/"


def _git(cwd, *args):
    return subprocess.run(
        ["git", "-C", cwd, *args],
        capture_output=True,
        text=True,
        check=True,
    )


class TestPrSyncScript(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="test_pr_sync_")
        self.wt_paths = []

    def tearDown(self):
        for wt_path in self.wt_paths:
            shutil.rmtree(wt_path, ignore_errors=True)
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _init_repo_with_origin(self, default_branch="main"):
        origin_bare = os.path.join(self.tmp_dir, "origin.git")
        subprocess.run(
            ["git", "init", "-q", "--bare", f"--initial-branch={default_branch}", origin_bare],
            check=True,
        )
        repo = os.path.join(self.tmp_dir, "repo")
        subprocess.run(["git", "init", "-q", "-b", default_branch, repo], check=True)
        _git(repo, "config", "user.name", "Test User")
        _git(repo, "config", "user.email", "test@example.com")
        _git(repo, "remote", "add", "origin", origin_bare)
        with open(os.path.join(repo, "README.md"), "w", encoding="utf-8") as f:
            f.write("initial\n")
        _git(repo, "add", "README.md")
        _git(repo, "commit", "-q", "-m", "init")
        _git(repo, "push", "-q", "-u", "origin", default_branch)
        _git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", f"refs/remotes/origin/{default_branch}")
        return repo, origin_bare

    def test_help_does_not_advertise_hardcoded_origin_master(self):
        res = subprocess.run([PR_SYNC_SH, "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn("--base <ref>", res.stdout)
        self.assertNotIn("origin/master", res.stdout)

    def test_git_worktrees_scripts_override_is_used(self):
        override_dir = os.path.join(self.tmp_dir, "override-scripts")
        os.makedirs(override_dir)
        with open(os.path.join(override_dir, "worktrees.sh"), "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/env bash\necho OVERRIDE_WORKTREES_USED\n")
        with open(os.path.join(override_dir, "wt_test.sh"), "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/env bash\nexit 0\n")

        branch = f"override-check-{os.getpid()}"
        wt_path = os.path.join(_pr_sync_tmp_dir(), f"wt-{branch}")
        self.wt_paths.append(wt_path)
        os.makedirs(wt_path, exist_ok=True)

        env = os.environ.copy()
        env["GIT_WORKTREES_SCRIPTS"] = override_dir
        res = subprocess.run(
            [PR_SYNC_SH, branch, "--abort"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        self.assertIn("OVERRIDE_WORKTREES_USED", res.stdout)

    def test_invalid_git_worktrees_scripts_override_fails(self):
        missing_dir = os.path.join(self.tmp_dir, "missing-scripts")
        env = os.environ.copy()
        env["GIT_WORKTREES_SCRIPTS"] = missing_dir
        res = subprocess.run(
            [PR_SYNC_SH, "some-branch", "--abort"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Required git-worktrees helper script", res.stderr)

    def test_default_base_resolves_origin_head_main_and_syncs(self):
        repo, origin_bare = self._init_repo_with_origin("main")
        branch = f"feat/sync-main-{os.getpid()}"
        self.wt_paths.append(os.path.join(_pr_sync_tmp_dir(), f"wt-{branch.replace('/', '-')}"))

        _git(repo, "checkout", "-q", "-b", branch)
        with open(os.path.join(repo, "feature.txt"), "w", encoding="utf-8") as f:
            f.write("feature work\n")
        _git(repo, "add", "feature.txt")
        _git(repo, "commit", "-q", "-m", "feature commit")
        _git(repo, "push", "-q", "origin", branch)

        # Advance main in a separate clone so local origin/main is stale
        adv = os.path.join(self.tmp_dir, "adv")
        subprocess.run(["git", "clone", "-q", origin_bare, adv], check=True)
        _git(adv, "config", "user.name", "Test User")
        _git(adv, "config", "user.email", "test@example.com")
        _git(adv, "checkout", "-q", "main")
        with open(os.path.join(adv, "main_update.txt"), "w", encoding="utf-8") as f:
            f.write("from main\n")
        _git(adv, "add", "main_update.txt")
        _git(adv, "commit", "-q", "-m", "main advances")
        _git(adv, "push", "-q", "origin", "main")

        _git(repo, "checkout", "-q", "main")
        res = subprocess.run(
            [PR_SYNC_SH, branch],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        self.assertIn("Attempting to merge origin/main", res.stdout)

        # Verify remote PR branch now includes main_update.txt
        _git(repo, "fetch", "-q", "origin", branch)
        ls_tree = _git(repo, "ls-tree", "--name-only", f"origin/{branch}").stdout.splitlines()
        self.assertIn("main_update.txt", ls_tree)
        self.assertIn("feature.txt", ls_tree)

    def test_non_origin_remote_base_is_fetched_before_merge(self):
        repo, _ = self._init_repo_with_origin("main")
        upstream_bare = os.path.join(self.tmp_dir, "upstream.git")
        subprocess.run(["git", "init", "-q", "--bare", "--initial-branch=main", upstream_bare], check=True)
        _git(repo, "remote", "add", "upstream", upstream_bare)
        _git(repo, "push", "-q", "upstream", "main")
        _git(repo, "fetch", "-q", "upstream", "main")

        branch = f"feat/sync-upstream-{os.getpid()}"
        self.wt_paths.append(os.path.join(_pr_sync_tmp_dir(), f"wt-{branch.replace('/', '-')}"))

        _git(repo, "checkout", "-q", "-b", branch)
        with open(os.path.join(repo, "pr.txt"), "w", encoding="utf-8") as f:
            f.write("pr change\n")
        _git(repo, "add", "pr.txt")
        _git(repo, "commit", "-q", "-m", "pr change")
        _git(repo, "push", "-q", "origin", branch)

        # Advance upstream/main without fetching in repo
        adv = os.path.join(self.tmp_dir, "adv_upstream")
        subprocess.run(["git", "clone", "-q", upstream_bare, adv], check=True)
        _git(adv, "config", "user.name", "Test User")
        _git(adv, "config", "user.email", "test@example.com")
        with open(os.path.join(adv, "upstream_only.txt"), "w", encoding="utf-8") as f:
            f.write("upstream commit\n")
        _git(adv, "add", "upstream_only.txt")
        _git(adv, "commit", "-q", "-m", "upstream advance")
        _git(adv, "push", "-q", "origin", "main")

        _git(repo, "checkout", "-q", "main")
        res = subprocess.run(
            [PR_SYNC_SH, branch, "--base", "upstream/main"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        _git(repo, "fetch", "-q", "origin", branch)
        ls_tree = _git(repo, "ls-tree", "--name-only", f"origin/{branch}").stdout.splitlines()
        self.assertIn("upstream_only.txt", ls_tree)

    def test_slashed_local_base_does_not_attempt_remote_fetch(self):
        repo, _ = self._init_repo_with_origin("main")
        _git(repo, "checkout", "-q", "-b", "epic/402-demo")
        with open(os.path.join(repo, "epic.txt"), "w", encoding="utf-8") as f:
            f.write("epic commit\n")
        _git(repo, "add", "epic.txt")
        _git(repo, "commit", "-q", "-m", "epic commit")

        branch = f"issue/sub-sync-{os.getpid()}"
        self.wt_paths.append(os.path.join(_pr_sync_tmp_dir(), f"wt-{branch.replace('/', '-')}"))
        _git(repo, "checkout", "-q", "-b", branch, "main")
        with open(os.path.join(repo, "sub.txt"), "w", encoding="utf-8") as f:
            f.write("sub work\n")
        _git(repo, "add", "sub.txt")
        _git(repo, "commit", "-q", "-m", "sub commit")
        _git(repo, "push", "-q", "origin", branch)

        _git(repo, "checkout", "-q", "main")
        res = subprocess.run(
            [PR_SYNC_SH, branch, "--base", "epic/402-demo"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        _git(repo, "fetch", "-q", "origin", branch)
        ls_tree = _git(repo, "ls-tree", "--name-only", f"origin/{branch}").stdout.splitlines()
        self.assertIn("epic.txt", ls_tree)
        self.assertIn("sub.txt", ls_tree)

    def test_option_first_argument_order_and_missing_value(self):
        repo, _ = self._init_repo_with_origin("main")
        _git(repo, "checkout", "-q", "-b", "epic/402-optfirst")
        with open(os.path.join(repo, "epic.txt"), "w", encoding="utf-8") as f:
            f.write("epic commit\n")
        _git(repo, "add", "epic.txt")
        _git(repo, "commit", "-q", "-m", "epic commit")

        branch = f"issue/optfirst-{os.getpid()}"
        custom_tmp = os.path.join(self.tmp_dir, "custom-tmp")
        os.makedirs(custom_tmp)
        env = os.environ.copy()
        env["TMPDIR"] = custom_tmp
        self.wt_paths.append(os.path.join(custom_tmp, f"wt-{branch.replace('/', '-')}"))

        _git(repo, "checkout", "-q", "-b", branch, "main")
        with open(os.path.join(repo, "sub.txt"), "w", encoding="utf-8") as f:
            f.write("sub work\n")
        _git(repo, "add", "sub.txt")
        _git(repo, "commit", "-q", "-m", "sub commit")
        _git(repo, "push", "-q", "origin", branch)

        _git(repo, "checkout", "-q", "main")
        res = subprocess.run(
            [PR_SYNC_SH, "--base", "epic/402-optfirst", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        expected_wt = os.path.join(custom_tmp, f"wt-{branch.replace('/', '-')}")
        self.assertIn(expected_wt, res.stdout)
        self.assertFalse(os.path.exists(expected_wt))
        _git(repo, "fetch", "-q", "origin", branch)
        ls_tree = _git(repo, "ls-tree", "--name-only", f"origin/{branch}").stdout.splitlines()
        self.assertIn("epic.txt", ls_tree)
        self.assertIn("sub.txt", ls_tree)

        bad_cases = (
            (["--base"], "requires a value"),
            (["--base", ""], "requires a value"),
            (["--base", "--continue", branch], "cannot start with '-'"),
            (["-R"], "requires a value"),
            (["--repo", "--abort", branch], "cannot start with '-'"),
            ([branch, "--continue", "--abort"], "mutually exclusive"),
            (["--run-validate"], "Missing required"),
            ([branch, "extra-arg"], "Unexpected extra argument"),
        )
        for args, expected in bad_cases:
            res_bad = subprocess.run([PR_SYNC_SH, *args], cwd=repo, capture_output=True, text=True)
            self.assertNotEqual(res_bad.returncode, 0, msg=f"args={args}")
            self.assertIn(expected, res_bad.stderr, msg=f"args={args} stderr={res_bad.stderr}")
            self.assertIn("Usage:", res_bad.stderr, msg=f"args={args} stderr={res_bad.stderr}")

        res_bad_base = subprocess.run(
            [PR_SYNC_SH, "--base", "nonexistent-ref", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertNotEqual(res_bad_base.returncode, 0)
        self.assertIn("does not resolve to a commit", res_bad_base.stderr)

        safe_name = branch.replace("/", "-")
        env_multi = env.copy()
        env_multi["TMPDIR"] = custom_tmp + "///"
        res_multi = subprocess.run(
            [PR_SYNC_SH, "--abort", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env_multi,
        )
        self.assertEqual(res_multi.returncode, 0, msg=res_multi.stderr)
        self.assertIn(f"No worktree found at {custom_tmp}/wt-{safe_name}.", res_multi.stdout)
        self.assertNotIn("///wt-", res_multi.stdout)
        self.assertNotIn("//wt-", res_multi.stdout)

        env_root = env.copy()
        env_root["TMPDIR"] = "/"
        res_root = subprocess.run(
            [PR_SYNC_SH, "--abort", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env_root,
        )
        self.assertEqual(res_root.returncode, 0, msg=res_root.stderr)
        self.assertIn(f"No worktree found at /wt-{safe_name}.", res_root.stdout)
        self.assertNotIn("//wt-", res_root.stdout)

        env_dash = env.copy()
        env_dash["TMPDIR"] = "-bad"
        res_dash = subprocess.run(
            [PR_SYNC_SH, "--abort", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env_dash,
        )
        self.assertNotEqual(res_dash.returncode, 0)
        self.assertIn("TMPDIR cannot start with '-'", res_dash.stderr)

    def test_end_of_options_and_continue_merge_head_behavior(self):
        repo, _ = self._init_repo_with_origin("main")
        branch = f"feat/cont-{os.getpid()}"
        custom_tmp = os.path.join(self.tmp_dir, "cont-tmp") + "/"
        os.makedirs(custom_tmp)
        env = os.environ.copy()
        env["TMPDIR"] = custom_tmp
        wt_path = os.path.join(custom_tmp.rstrip("/"), f"wt-{branch.replace('/', '-')}")
        self.wt_paths.append(wt_path)

        # Create a conflicting branch and verify -- works as option terminator.
        _git(repo, "checkout", "-q", "-b", branch, "main")
        with open(os.path.join(repo, "README.md"), "w", encoding="utf-8") as f:
            f.write("branch\n")
        _git(repo, "add", "README.md")
        _git(repo, "commit", "-q", "-m", "branch edit")
        _git(repo, "push", "-q", "origin", branch)

        _git(repo, "checkout", "-q", "main")
        with open(os.path.join(repo, "README.md"), "w", encoding="utf-8") as f:
            f.write("main edit\n")
        _git(repo, "add", "README.md")
        _git(repo, "commit", "-q", "-m", "main edit")

        res_conflict = subprocess.run(
            [PR_SYNC_SH, "--base", "main", "--", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertNotEqual(res_conflict.returncode, 0)
        self.assertIn("Merge conflict encountered", res_conflict.stdout)

        # Resolve and commit manually (no MERGE_HEAD): --continue skips commit cleanly.
        with open(os.path.join(wt_path, "README.md"), "w", encoding="utf-8") as f:
            f.write("resolved\n")
        _git(wt_path, "add", "README.md")
        _git(wt_path, "commit", "-q", "-m", "manual merge commit")

        res_no_merge_head = subprocess.run(
            [PR_SYNC_SH, "--continue", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(res_no_merge_head.returncode, 0, msg=f"stdout={res_no_merge_head.stdout}\nstderr={res_no_merge_head.stderr}")
        self.assertIn("No merge commit pending", res_no_merge_head.stdout)
        self.assertNotIn("Committing resolved merge...", res_no_merge_head.stdout)
        self.assertFalse(os.path.exists(wt_path))

        # Re-create conflict, stage resolution, and break commit via hook so MERGE_HEAD commit failure aborts push.
        _git(repo, "checkout", "-q", "main")
        with open(os.path.join(repo, "README.md"), "w", encoding="utf-8") as f:
            f.write("main edit 2\n")
        _git(repo, "add", "README.md")
        _git(repo, "commit", "-q", "-m", "main edit 2")

        subprocess.run(
            [PR_SYNC_SH, "--base", "main", "--", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env,
        )
        with open(os.path.join(wt_path, "README.md"), "w", encoding="utf-8") as f:
            f.write("resolved 2\n")
        _git(wt_path, "add", "README.md")
        hook_path = os.path.join(repo, ".git", "hooks", "pre-commit")
        with open(hook_path, "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/env bash\nexit 1\n")
        os.chmod(hook_path, 0o755)

        res_fail_commit = subprocess.run(
            [PR_SYNC_SH, "--continue", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertNotEqual(res_fail_commit.returncode, 0)
        self.assertIn("Committing resolved merge...", res_fail_commit.stdout)
        self.assertNotIn("Pushing", res_fail_commit.stdout)


if __name__ == "__main__":
    unittest.main()
