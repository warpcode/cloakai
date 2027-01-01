import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import evals


class TestEvalRunner(unittest.TestCase):
    def test_repo_skill_eval_packages_resolve_to_their_own_skills(self):
        for eval_path in sorted((REPO_ROOT / "evals" / "skills").glob("*/evals.json")):
            with self.subTest(eval_path=eval_path):
                resolved, skill_dir, data = evals.resolve_eval_path(str(eval_path))
                self.assertEqual(resolved, eval_path.resolve())
                self.assertEqual(skill_dir, REPO_ROOT / "skills" / eval_path.parent.name)
                self.assertEqual(data["skill_name"], eval_path.parent.name)

    def test_path_is_required(self):
        with io.StringIO() as output, redirect_stdout(output):
            with self.assertRaises(SystemExit) as raised:
                evals.main([])
        self.assertEqual(raised.exception.code, 2)

    def test_wrong_category_or_folder_is_rejected(self):
        with self.assertRaises(ValueError):
            evals.resolve_eval_path("skills/github/evals/evals.json")
        with self.assertRaises(ValueError):
            evals.resolve_eval_path("evals/other/evals.json")

    def test_cli_validates_one_explicit_eval_package(self):
        rc = evals.main(["evals/skills/github/evals.json", "--json"])
        self.assertEqual(rc, 0)

    def test_mismatched_skill_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_root = Path(temp)
            eval_root = temp_root / "evals" / "skills" / "github"
            eval_root.mkdir(parents=True)
            skill_root = temp_root / "skills" / "github"
            skill_root.mkdir(parents=True)
            (skill_root / "SKILL.md").write_text(
                "---\nname: github\ndescription: Test skill.\n---\n",
                encoding="utf-8",
            )
            (eval_root / "evals.json").write_text(
                json.dumps({"skill_name": "wrong", "evals": []}),
                encoding="utf-8",
            )

            old_root = evals.REPO_ROOT
            evals.REPO_ROOT = temp_root
            try:
                with self.assertRaises(ValueError):
                    evals.resolve_eval_path(str(eval_root / "evals.json"))
            finally:
                evals.REPO_ROOT = old_root


if __name__ == "__main__":
    unittest.main()
