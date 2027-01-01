import os
import subprocess
import tempfile
import unittest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BRANCH_DIFF = os.path.join(SCRIPTS_DIR, "branch_diff.sh")


def _git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True)


class TestBranchDiff(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self._tmp.name, "repo")
        subprocess.run(["git", "init", "-b", "main", self.repo],
                       capture_output=True, check=True)
        _git(self.repo, "config", "user.name", "Test")
        _git(self.repo, "config", "user.email", "test@example.com")
        readme = os.path.join(self.repo, "README.md")
        with open(readme, "w") as fh:
            fh.write("base\n")
        _git(self.repo, "add", "README.md")
        _git(self.repo, "commit", "-m", "base")
        _git(self.repo, "checkout", "-b", "feature")
        with open(readme, "w") as fh:
            fh.write("feature\n")
        _git(self.repo, "commit", "-am", "feature change")

    def tearDown(self):
        self._tmp.cleanup()

    def test_invalid_git_cli_scripts_override_fails_loudly(self):
        missing_dir = os.path.join(self._tmp.name, "missing-scripts")
        env = os.environ.copy()
        env["GIT_CLI_SCRIPTS"] = missing_dir
        res = subprocess.run(
            [BRANCH_DIFF, "--base", "main", "--diff"],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("git-diff-triage.py", res.stderr)
        self.assertIn("GIT_CLI_SCRIPTS", res.stderr)

    def test_diff_uses_sibling_git_cli_triage(self):
        res = subprocess.run(
            [BRANCH_DIFF, "--base", "main", "--diff"],
            cwd=self.repo,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("diff --git a/README.md b/README.md", res.stdout)


if __name__ == "__main__":
    unittest.main()
