import os
import subprocess
import tempfile
import unittest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PUSH_SH = os.path.join(SCRIPTS_DIR, "push.sh")
STASH_SH = os.path.join(SCRIPTS_DIR, "stash.sh")
STATUS_SH = os.path.join(SCRIPTS_DIR, "status.sh")
REPO_OVERVIEW_SH = os.path.join(SCRIPTS_DIR, "repo_overview.sh")


class TestPushScript(unittest.TestCase):
    def _init_repo_with_origin(self, tmpdir):
        origin_bare = os.path.join(tmpdir, "origin.git")
        repo = os.path.join(tmpdir, "repo")
        subprocess.run(["git", "init", "-q", "--bare", "--initial-branch=main", origin_bare], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.name", "Test"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", repo, "remote", "add", "origin", origin_bare], check=True)
        subprocess.run(["git", "-C", repo, "commit", "--allow-empty", "-q", "-m", "init"], check=True)
        subprocess.run(["git", "-C", repo, "push", "-q", "-u", "origin", "main"], check=True)
        return origin_bare, repo

    def test_push_help(self):
        res = subprocess.run([PUSH_SH, "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn("Usage:", res.stdout)
        self.assertIn("--dry-run", res.stdout)

    def test_push_dry_run(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(["git", "init", "-b", "main", tmpdir], capture_output=True, check=True)
            subprocess.run(["git", "-C", tmpdir, "config", "user.name", "Test"], capture_output=True, check=True)
            subprocess.run(["git", "-C", tmpdir, "config", "user.email", "test@example.com"], capture_output=True, check=True)
            subprocess.run(["git", "-C", tmpdir, "commit", "--allow-empty", "-m", "init"], capture_output=True, check=True)
            res = subprocess.run([PUSH_SH, "--dry-run"], cwd=tmpdir, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0)
            self.assertIn("Git Push (Dry Run)", res.stdout)
            self.assertIn("New remote branch", res.stdout)

    def test_push_new_branch_pushes_and_sets_upstream(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            origin_bare, repo = self._init_repo_with_origin(tmpdir)
            subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat/new-branch"], check=True)
            subprocess.run(["git", "-C", repo, "commit", "--allow-empty", "-q", "-m", "new work"], check=True)

            res = subprocess.run([PUSH_SH], cwd=repo, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
            self.assertNotIn("Nothing to push", res.stdout)
            self.assertIn("New remote branch (upstream set with -u)", res.stdout)

            remote_heads = subprocess.run(
                ["git", "-C", origin_bare, "branch", "--list", "feat/new-branch"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("feat/new-branch", remote_heads.stdout)
            upstream = subprocess.run(
                ["git", "-C", repo, "rev-parse", "--abbrev-ref", "@{u}"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(upstream.stdout.strip(), "origin/feat/new-branch")

    def test_push_new_branch_zero_new_commits_no_contradiction(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _, repo = self._init_repo_with_origin(tmpdir)
            subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat/empty-branch"], check=True)

            dry = subprocess.run([PUSH_SH, "--dry-run"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(dry.returncode, 0, msg=dry.stderr)
            self.assertIn("| Commits to Push | 0 |", dry.stdout)
            self.assertNotIn("**Commits to be pushed:**", dry.stdout)
            self.assertIn("No new commits", dry.stdout)

            res = subprocess.run([PUSH_SH], cwd=repo, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertIn("| Commits Pushed | 0 |", res.stdout)
            self.assertNotIn("**Pushed Commits:**", res.stdout)
            self.assertIn("No new commits", res.stdout)

    def test_push_ignores_local_branch_spoofing_remote_ref(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            origin_bare, repo = self._init_repo_with_origin(tmpdir)
            subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "origin/spoof"], check=True)
            subprocess.run(["git", "-C", repo, "commit", "--allow-empty", "-q", "-m", "spoof"], check=True)
            subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "spoof"], check=True)

            res = subprocess.run([PUSH_SH], cwd=repo, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout}\nstderr={res.stderr}")
            self.assertNotIn("Nothing to push", res.stdout)
            remote_heads = subprocess.run(
                ["git", "-C", origin_bare, "branch", "--list", "spoof"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("spoof", remote_heads.stdout)

    def test_push_failure_does_not_print_commits_pushed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _, repo = self._init_repo_with_origin(tmpdir)
            subprocess.run(["git", "-C", repo, "remote", "set-url", "origin", os.path.join(tmpdir, "missing.git")], check=True)
            subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat/fail-push"], check=True)
            subprocess.run(["git", "-C", repo, "commit", "--allow-empty", "-q", "-m", "unpushed"], check=True)

            res = subprocess.run([PUSH_SH], cwd=repo, capture_output=True, text=True)
            self.assertNotEqual(res.returncode, 0)
            self.assertNotIn("Commits Pushed", res.stdout)
            self.assertNotIn("upstream set with -u", res.stdout)

    def test_stash_drop_and_older_than_validation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(["git", "init", "-q", "-b", "main", tmpdir], check=True)
            res_drop = subprocess.run([STASH_SH, "--drop"], cwd=tmpdir, capture_output=True, text=True)
            self.assertNotEqual(res_drop.returncode, 0)
            self.assertIn("--older-than", res_drop.stderr)
            self.assertIn("Usage:", res_drop.stderr)

            for bad in ("abc", "08", "09", "010"):
                res_bad = subprocess.run([STASH_SH, "--older-than", bad], cwd=tmpdir, capture_output=True, text=True)
                self.assertNotEqual(res_bad.returncode, 0, msg=f"bad={bad}")
                self.assertIn("non-negative integer", res_bad.stderr)
                self.assertIn("Usage:", res_bad.stderr)

                res_eq_bad = subprocess.run([STASH_SH, f"--older-than={bad}"], cwd=tmpdir, capture_output=True, text=True)
                self.assertNotEqual(res_eq_bad.returncode, 0, msg=f"bad={bad}")
                self.assertIn("non-negative integer", res_eq_bad.stderr)
                self.assertIn("Usage:", res_eq_bad.stderr)

            res_missing = subprocess.run([STASH_SH, "--older-than"], cwd=tmpdir, capture_output=True, text=True)
            self.assertNotEqual(res_missing.returncode, 0)
            self.assertIn("non-negative integer", res_missing.stderr)
            self.assertIn("Usage:", res_missing.stderr)

            res_zero = subprocess.run([STASH_SH, "--older-than=0"], cwd=tmpdir, capture_output=True, text=True)
            self.assertEqual(res_zero.returncode, 0, msg=res_zero.stderr)

    def test_status_and_repo_overview_reject_invalid_flags(self):
        res_status = subprocess.run([STATUS_SH, "--bad-flag"], capture_output=True, text=True)
        self.assertNotEqual(res_status.returncode, 0)
        self.assertIn("Unknown argument", res_status.stderr)

        res_overview = subprocess.run([REPO_OVERVIEW_SH, "--bad-flag"], capture_output=True, text=True)
        self.assertNotEqual(res_overview.returncode, 0)
        self.assertIn("Unknown argument", res_overview.stderr)

        for args in (["--commits"], ["--commits", "abc"], ["--commits", "0"], ["--commits", "-1"], ["--commits=0"]):
            res_commits = subprocess.run([REPO_OVERVIEW_SH, *args], capture_output=True, text=True)
            self.assertNotEqual(res_commits.returncode, 0, msg=f"args={args}")
            self.assertIn("positive integer", res_commits.stderr)
            self.assertIn("Usage:", res_commits.stderr)

        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(["git", "init", "-q", "-b", "main", tmpdir], check=True)
            subprocess.run(["git", "-C", tmpdir, "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", tmpdir, "config", "user.email", "test@example.com"], check=True)
            subprocess.run(["git", "-C", tmpdir, "commit", "--allow-empty", "-q", "-m", "init"], check=True)
            res_eq = subprocess.run([REPO_OVERVIEW_SH, "--commits=5"], cwd=tmpdir, capture_output=True, text=True)
            self.assertEqual(res_eq.returncode, 0, msg=res_eq.stderr)


if __name__ == "__main__":
    unittest.main()
