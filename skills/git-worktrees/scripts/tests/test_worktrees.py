#!/usr/bin/env python3
"""Unit and integration tests for worktrees.sh in git-worktrees skill."""

import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "worktrees.sh")
)


class TestWorktreesScript(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.repo = os.path.join(self.tmpdir, "repo")
        os.makedirs(self.repo)

        # Initialize a main git repository
        self.git("init", cwd=self.repo)
        self.git("config", "user.name", "Test User", cwd=self.repo)
        self.git("config", "user.email", "test@example.com", cwd=self.repo)

        # Create an initial commit
        readme = os.path.join(self.repo, "README.md")
        with open(readme, "w") as f:
            f.write("# Test Repo\n")
        self.git("add", "README.md", cwd=self.repo)
        self.git("commit", "-m", "Initial commit", cwd=self.repo)
        self.default_branch = self.git("branch", "--show-current", cwd=self.repo).strip()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def git(self, *args, cwd=None):
        cmd = ["git"] + list(args)
        res = subprocess.run(
            cmd,
            cwd=cwd or self.repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        return res.stdout

    def run_script(self, *args, cwd=None, env=None):
        cmd = [SCRIPT_PATH] + list(args)
        res = subprocess.run(
            cmd,
            cwd=cwd or self.repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        return res

    def test_raw_output(self):
        wt_path = os.path.join(self.tmpdir, "wt1")
        self.git("worktree", "add", "-b", "feature1", wt_path)

        res = self.run_script("--raw")
        self.assertEqual(res.returncode, 0)
        self.assertIn(f"worktree {self.repo}", res.stdout)
        self.assertIn(f"worktree {wt_path}", res.stdout)

    def test_formatted_report_active_worktrees(self):
        wt_path = os.path.join(self.tmpdir, "wt-active")
        self.git("worktree", "add", "-b", "feature-active", wt_path)

        res = self.run_script()
        self.assertEqual(res.returncode, 0)
        self.assertIn("# Worktrees", res.stdout)
        self.assertIn("## Active Worktrees", res.stdout)
        self.assertIn(self.repo, res.stdout)
        self.assertIn(wt_path, res.stdout)
        self.assertIn("## Stale Worktrees", res.stdout)
        self.assertIn("None detected.", res.stdout)

    def test_stale_worktree_detection(self):
        wt_path = os.path.join(self.tmpdir, "wt-stale")
        self.git("worktree", "add", "-b", "feature-stale", wt_path)

        # Delete directory to mark worktree prunable/stale
        shutil.rmtree(wt_path)

        res = self.run_script()
        self.assertEqual(res.returncode, 0)
        self.assertIn("## Stale Worktrees", res.stdout)
        self.assertIn(f"  - {wt_path}", res.stdout)
        self.assertNotIn("None detected.", res.stdout)

    def test_non_destructive_by_default(self):
        wt_path = os.path.join(self.tmpdir, "wt-keep")
        self.git("worktree", "add", "-b", "feature-keep", wt_path)

        res = self.run_script()
        self.assertEqual(res.returncode, 0)
        self.assertTrue(os.path.exists(wt_path))

    def test_default_report_does_not_prune_stale_metadata(self):
        wt_path = os.path.join(self.tmpdir, "wt-stale-keep")
        self.git("worktree", "add", "-b", "feature-stale-keep", wt_path)
        shutil.rmtree(wt_path)

        res = self.run_script()
        self.assertEqual(res.returncode, 0)
        self.assertIn("pass --prune", res.stdout)
        porcelain = self.git("worktree", "list", "--porcelain")
        self.assertIn(wt_path, porcelain)

    def test_prune_flag_prunes_stale_metadata(self):
        wt_path = os.path.join(self.tmpdir, "wt-stale-prune")
        self.git("worktree", "add", "-b", "feature-stale-prune", wt_path)
        shutil.rmtree(wt_path)

        res = self.run_script("--prune")
        self.assertEqual(res.returncode, 0)
        porcelain = self.git("worktree", "list", "--porcelain")
        self.assertNotIn(wt_path, porcelain)

    def test_remove_flag_execution(self):
        wt_path = os.path.join(self.tmpdir, "wt-remove")
        self.git("worktree", "add", "-b", "feature-remove", wt_path)
        self.assertTrue(os.path.exists(wt_path))

        res = self.run_script("--remove", wt_path)
        self.assertEqual(res.returncode, 0)
        self.assertIn(f"## Remove worktree: {wt_path}", res.stdout)
        self.assertFalse(os.path.exists(wt_path))

    def test_remove_dirty_worktree_fails_and_preserves_dir(self):
        wt_path = os.path.join(self.tmpdir, "wt-dirty")
        self.git("worktree", "add", "-b", "feature-dirty", wt_path)
        dirty_file = os.path.join(wt_path, "dirty.txt")
        with open(dirty_file, "w") as f:
            f.write("untracked modifications\n")

        res = self.run_script("--remove", wt_path)
        self.assertNotEqual(res.returncode, 0)
        self.assertTrue(os.path.exists(wt_path))
        self.assertTrue(os.path.exists(dirty_file))

    def test_create_clean_merge(self):
        self.git("checkout", "-b", "feature-clean", cwd=self.repo)
        fpath = os.path.join(self.repo, "clean.txt")
        with open(fpath, "w") as f:
            f.write("clean\n")
        self.git("add", "clean.txt", cwd=self.repo)
        self.git("commit", "-m", "Clean feature", cwd=self.repo)
        self.git("checkout", self.default_branch, cwd=self.repo)

        wt_path = os.path.join(self.tmpdir, "wt-created-clean")
        res = self.run_script(
            "--create", "feature-clean",
            "--base", self.default_branch,
            "--path", wt_path,
            "--no-fetch",
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("# Worktree Created: Success", res.stdout)
        self.assertTrue(os.path.exists(wt_path))
        self.assertTrue(os.path.exists(os.path.join(wt_path, "clean.txt")))

    def test_create_conflict_detection(self):
        self.git("checkout", "-b", "feature-conflict", cwd=self.repo)
        readme = os.path.join(self.repo, "README.md")
        with open(readme, "w") as f:
            f.write("# Feature Edit\n")
        self.git("add", "README.md", cwd=self.repo)
        self.git("commit", "-m", "Feature readme", cwd=self.repo)
        self.git("checkout", self.default_branch, cwd=self.repo)

        with open(readme, "w") as f:
            f.write("# Master Edit\n")
        self.git("add", "README.md", cwd=self.repo)
        self.git("commit", "-m", "Master readme", cwd=self.repo)

        wt_path = os.path.join(self.tmpdir, "wt-created-conflict")
        res = self.run_script(
            "--create", "feature-conflict",
            "--base", self.default_branch,
            "--path", wt_path,
            "--no-fetch",
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("# Worktree Created: Conflict Detected", res.stdout)
        self.assertIn("README.md", res.stdout)

    def test_create_already_checked_out_branch_error(self):
        wt_path = os.path.join(self.tmpdir, "wt-second")
        # Default branch is currently checked out in self.repo
        res = self.run_script(
            "--create", self.default_branch,
            "--path", wt_path,
            "--no-fetch",
            cwd=self.repo,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("git worktree add failed:", res.stderr)
        self.assertFalse(os.path.exists(wt_path))

    def test_create_unknown_base_ref_error(self):
        # Create a repo with a non-standard branch name and no origin
        custom_repo = os.path.join(self.tmpdir, "custom-repo")
        os.makedirs(custom_repo)
        self.git("init", "-b", "trunk", cwd=custom_repo)
        self.git("config", "user.name", "Test User", cwd=custom_repo)
        self.git("config", "user.email", "test@example.com", cwd=custom_repo)
        with open(os.path.join(custom_repo, "README.md"), "w") as f:
            f.write("# Trunk Repo\n")
        self.git("add", "README.md", cwd=custom_repo)
        self.git("commit", "-m", "Initial commit on trunk", cwd=custom_repo)

        wt_path = os.path.join(self.tmpdir, "wt-trunk")
        res = self.run_script(
            "--create", "feature-trunk",
            "--path", wt_path,
            "--no-fetch",
            cwd=custom_repo,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Could not determine base ref; pass --base <ref>.", res.stderr)
        self.assertFalse(os.path.exists(wt_path))

    def test_repo_option(self):
        # Run from outside the git repository (tmpdir) using -C and --repo
        res_c = self.run_script("-C", self.repo, "--raw", cwd=self.tmpdir)
        self.assertEqual(res_c.returncode, 0)
        self.assertIn(f"worktree {self.repo}", res_c.stdout)

        res_repo = self.run_script("--repo", self.repo, "--raw", cwd=self.tmpdir)
        self.assertEqual(res_repo.returncode, 0)
        self.assertIn(f"worktree {self.repo}", res_repo.stdout)

    def test_not_inside_work_tree_error(self):
        res = self.run_script("--raw", cwd=self.tmpdir)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Not inside a git work tree", res.stderr)
        self.assertIn("Specify a repository path with -C <dir> or --repo <dir>", res.stderr)

    def test_create_prefers_origin_head_over_legacy_master(self):
        origin_bare = os.path.join(self.tmpdir, "origin-dev.git")
        subprocess.run(
            ["git", "init", "-q", "--bare", "--initial-branch=develop", origin_bare],
            check=True,
        )
        repo = os.path.join(self.tmpdir, "repo-dev")
        subprocess.run(["git", "init", "-q", "-b", "master", repo], check=True)
        self.git("config", "user.name", "Test User", cwd=repo)
        self.git("config", "user.email", "test@example.com", cwd=repo)
        self.git("remote", "add", "origin", origin_bare, cwd=repo)
        with open(os.path.join(repo, "README.md"), "w", encoding="utf-8") as f:
            f.write("base\n")
        self.git("add", "README.md", cwd=repo)
        self.git("commit", "-q", "-m", "base", cwd=repo)
        self.git("checkout", "-q", "-b", "develop", cwd=repo)
        with open(os.path.join(repo, "develop.txt"), "w", encoding="utf-8") as f:
            f.write("develop branch\n")
        self.git("add", "develop.txt", cwd=repo)
        self.git("commit", "-q", "-m", "develop commit", cwd=repo)
        self.git("push", "-q", "-u", "origin", "develop", cwd=repo)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop", cwd=repo)
        self.git("checkout", "-q", "master", cwd=repo)

        wt_path = os.path.join(self.tmpdir, "wt-origin-head")
        res = self.run_script("--create", "feat/from-head", "--path", wt_path, "--no-fetch", cwd=repo)
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        self.assertIn("origin/develop", res.stdout)
        self.assertTrue(os.path.exists(os.path.join(wt_path, "develop.txt")))

    def test_create_unfetched_origin_head_fetches_before_resolving(self):
        origin_bare = os.path.join(self.tmpdir, "origin-unfetched.git")
        subprocess.run(
            ["git", "init", "-q", "--bare", "--initial-branch=develop", origin_bare],
            check=True,
        )
        seed = os.path.join(self.tmpdir, "seed")
        subprocess.run(["git", "init", "-q", "-b", "master", seed], check=True)
        self.git("config", "user.name", "Test User", cwd=seed)
        self.git("config", "user.email", "test@example.com", cwd=seed)
        self.git("remote", "add", "origin", origin_bare, cwd=seed)
        with open(os.path.join(seed, "README.md"), "w", encoding="utf-8") as f:
            f.write("base\n")
        self.git("add", "README.md", cwd=seed)
        self.git("commit", "-q", "-m", "base", cwd=seed)
        self.git("push", "-q", "origin", "master", cwd=seed)
        self.git("checkout", "-q", "-b", "develop", cwd=seed)
        with open(os.path.join(seed, "dev_only.txt"), "w", encoding="utf-8") as f:
            f.write("develop\n")
        self.git("add", "dev_only.txt", cwd=seed)
        self.git("commit", "-q", "-m", "dev", cwd=seed)
        self.git("push", "-q", "origin", "develop", cwd=seed)

        # Client clone has origin/HEAD pointing at origin/develop without fetching develop locally yet.
        client = os.path.join(self.tmpdir, "client")
        subprocess.run(["git", "init", "-q", "-b", "master", client], check=True)
        self.git("config", "user.name", "Test User", cwd=client)
        self.git("config", "user.email", "test@example.com", cwd=client)
        self.git("remote", "add", "origin", origin_bare, cwd=client)
        self.git("fetch", "-q", "origin", "master", cwd=client)
        self.git("checkout", "-q", "-b", "master-tmp", "origin/master", cwd=client)
        self.git("branch", "-f", "master", "origin/master", cwd=client)
        self.git("checkout", "-q", "master", cwd=client)
        self.git("branch", "-D", "master-tmp", cwd=client)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop", cwd=client)

        real_git = shutil.which("git")
        self.assertIsNotNone(real_git)
        fake_bin = os.path.join(self.tmpdir, "fake-bin")
        os.makedirs(fake_bin)
        fetch_log = os.path.join(self.tmpdir, "fetch.log")
        wrapper = os.path.join(fake_bin, "git")
        with open(wrapper, "w", encoding="utf-8") as fh:
            fh.write(
                "#!/usr/bin/env bash\n"
                f'if [[ "${{1:-}}" == "fetch" ]]; then printf "%s\\n" "$*" >> "{fetch_log}"; fi\n'
                f'exec "{real_git}" "$@"\n'
            )
        os.chmod(wrapper, 0o755)
        env = {**os.environ, "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}"}

        wt_path = os.path.join(self.tmpdir, "wt-fetched-head")
        res = self.run_script("--create", "feat/fetched-head", "--path", wt_path, cwd=client, env=env)
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
        self.assertIn("origin/develop", res.stdout)
        self.assertTrue(os.path.exists(os.path.join(wt_path, "dev_only.txt")))
        with open(fetch_log, encoding="utf-8") as fh:
            fetch_lines = [ln.strip() for ln in fh if ln.strip()]
        self.assertEqual(fetch_lines.count("fetch origin develop"), 1, msg=f"fetches={fetch_lines}")
        self.assertEqual(fetch_lines.count("fetch origin feat/fetched-head"), 1, msg=f"fetches={fetch_lines}")

    def test_create_dangling_origin_head_falls_back_safely(self):
        origin_bare = os.path.join(self.tmpdir, "origin-dangling.git")
        subprocess.run(
            ["git", "init", "-q", "--bare", "--initial-branch=main", origin_bare],
            check=True,
        )
        repo = os.path.join(self.tmpdir, "repo-dangling")
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
        self.git("config", "user.name", "Test User", cwd=repo)
        self.git("config", "user.email", "test@example.com", cwd=repo)
        self.git("remote", "add", "origin", origin_bare, cwd=repo)
        with open(os.path.join(repo, "main.txt"), "w", encoding="utf-8") as f:
            f.write("main\n")
        self.git("add", "main.txt", cwd=repo)
        self.git("commit", "-q", "-m", "main", cwd=repo)
        self.git("push", "-q", "-u", "origin", "main", cwd=repo)
        self.git("checkout", "-q", "-b", "stale-local", cwd=repo)
        with open(os.path.join(repo, "stale.txt"), "w", encoding="utf-8") as f:
            f.write("stale\n")
        self.git("add", "stale.txt", cwd=repo)
        self.git("commit", "-q", "-m", "stale", cwd=repo)
        self.git("checkout", "-q", "main", cwd=repo)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/stale-local", cwd=repo)

        # With fetching enabled, dangling origin/HEAD must NOT fall back to stale-local.
        wt_fetch = os.path.join(self.tmpdir, "wt-dangling-fetch")
        res_fetch = self.run_script("--create", "feat/dangling-fetch", "--path", wt_fetch, cwd=repo)
        self.assertEqual(res_fetch.returncode, 0, msg=f"stdout={res_fetch.stdout}\nstderr={res_fetch.stderr}")
        self.assertIn("origin/main", res_fetch.stdout)
        self.assertFalse(os.path.exists(os.path.join(wt_fetch, "stale.txt")))

        # Offline (--no-fetch) allows local branch fallback when origin/HEAD points at it.
        wt_offline = os.path.join(self.tmpdir, "wt-dangling-offline")
        res_offline = self.run_script(
            "--create", "feat/dangling-offline", "--path", wt_offline, "--no-fetch", cwd=repo
        )
        self.assertEqual(res_offline.returncode, 0, msg=f"stdout={res_offline.stdout}\nstderr={res_offline.stderr}")
        self.assertIn("stale-local", res_offline.stdout)
        self.assertTrue(os.path.exists(os.path.join(wt_offline, "stale.txt")))

    def test_missing_option_values_and_dash_prefixed_paths(self):
        for flag in ("--remove", "--base", "--create", "--path", "--repo", "-C"):
            res = self.run_script(flag)
            self.assertNotEqual(res.returncode, 0, msg=f"Expected failure for {flag}")
            self.assertIn("requires a value", res.stderr, msg=f"flag={flag} stderr={res.stderr}")

        for args in (["--base", ""], ["-C", ""], ["--create", ""]):
            res = self.run_script(*args)
            self.assertNotEqual(res.returncode, 0, msg=f"Expected failure for {args}")
            self.assertIn("requires a value", res.stderr)

        for args in (["--base", "--no-fetch"], ["--create", "--base"]):
            res = self.run_script(*args)
            self.assertNotEqual(res.returncode, 0, msg=f"Expected failure for {args}")
            self.assertIn("cannot start with '-'", res.stderr)

        # Dash-prefixed relative paths must work for --path, --remove, and -C.
        dash_repo = os.path.join(self.tmpdir, "-dashrepo")
        subprocess.run(["git", "init", "-q", "-b", "main", dash_repo], check=True)
        self.git("config", "user.name", "Test User", cwd=dash_repo)
        self.git("config", "user.email", "test@example.com", cwd=dash_repo)
        with open(os.path.join(dash_repo, "README.md"), "w", encoding="utf-8") as f:
            f.write("dash\n")
        self.git("add", "README.md", cwd=dash_repo)
        self.git("commit", "-q", "-m", "dash", cwd=dash_repo)

        res_c = self.run_script("-C", "-dashrepo", "--raw", cwd=self.tmpdir)
        self.assertEqual(res_c.returncode, 0, msg=res_c.stderr)
        self.assertIn("-dashrepo", res_c.stdout)

        res_create = self.run_script(
            "--create", "feat/dash-wt", "--base", self.default_branch, "--path", "-wtdir", "--no-fetch", cwd=self.repo
        )
        self.assertEqual(res_create.returncode, 0, msg=f"stdout={res_create.stdout}\nstderr={res_create.stderr}")
        self.assertTrue(os.path.isdir(os.path.join(self.repo, "-wtdir")))

        res_remove = self.run_script("--remove", "-wtdir", cwd=self.repo)
        self.assertEqual(res_remove.returncode, 0, msg=f"stdout={res_remove.stdout}\nstderr={res_remove.stderr}")
        self.assertFalse(os.path.exists(os.path.join(self.repo, "-wtdir")))


if __name__ == "__main__":
    unittest.main()
