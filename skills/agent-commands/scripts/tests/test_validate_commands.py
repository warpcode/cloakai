import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

import validate_commands as vc


class TestValidateCommands(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)

    def test_valid_prompt_md(self):
        p = self.tmp / "clean-branch.prompt.md"
        p.write_text(
            "---\n"
            "description: Delete merged local git branches\n"
            "argument-hint: \"[target-branch]\"\n"
            "---\n"
            "List branches merged into $1 using !`git branch --merged`.\n",
            encoding="utf-8",
        )
        res = vc.validate_command_file(p)
        self.assertTrue(all(s == "PASS" for _, s, _ in res), res)

    def test_valid_gemini_toml_and_basic_fallback(self):
        p = self.tmp / "explain-code.toml"
        p.write_text(
            'description = "Explain code"\n'
            'prompt = """\nExplain {{args}} clearly.\n"""\n',
            encoding="utf-8",
        )
        res = vc.validate_command_file(p)
        self.assertTrue(all(s == "PASS" for _, s, _ in res), res)
        parsed = vc._parse_basic_toml(p.read_text(encoding="utf-8"))
        self.assertEqual(parsed["description"], "Explain code")
        self.assertIn("{{args}}", parsed["prompt"])

    def test_valid_and_invalid_js_workflow(self):
        good = self.tmp / "audit-files.js"
        good.write_text(
            "export const meta = { name: 'audit', description: 'Audit files' };\n"
            "const out = await agent('Inspect files');\n"
            "return out;\n",
            encoding="utf-8",
        )
        res_good = dict((c, s) for c, s, _ in vc.validate_command_file(good))
        self.assertEqual(res_good["js-workflow"], "PASS")

        bad = self.tmp / "empty-workflow.js"
        bad.write_text("console.log('hi');\n", encoding="utf-8")
        res_bad = dict((c, s) for c, s, _ in vc.validate_command_file(bad))
        self.assertEqual(res_bad["js-workflow"], "FAIL")

    def test_dangerous_and_unquoted_preexec_rejected(self):
        danger_bt = self.tmp / "danger-bt.md"
        danger_bt.write_text("---\ndescription: Bad\n---\n!`rm -rf /`\n", encoding="utf-8")
        res_bt = dict((c, s) for c, s, _ in vc.validate_command_file(danger_bt))
        self.assertEqual(res_bt["shell-safety"], "FAIL")

        danger_line = self.tmp / "danger-line.md"
        danger_line.write_text("---\ndescription: Bad\n---\n!git push --force origin main\n", encoding="utf-8")
        res_line = dict((c, s) for c, s, _ in vc.validate_command_file(danger_line))
        self.assertEqual(res_line["shell-safety"], "FAIL")

        unquoted = self.tmp / "unquoted-arg.md"
        unquoted.write_text("---\ndescription: Bad\n---\n!`git diff $1`\n", encoding="utf-8")
        res_uq = dict((c, s) for c, s, _ in vc.validate_command_file(unquoted))
        self.assertEqual(res_uq["shell-safety"], "FAIL")

    def test_bad_filename_casing_rejected(self):
        p = self.tmp / "BadCasing_Command.md"
        p.write_text("---\ndescription: Valid\n---\nBody.\n", encoding="utf-8")
        res = dict((c, s) for c, s, _ in vc.validate_command_file(p))
        self.assertEqual(res["filename-format"], "FAIL")

    def test_self_test_flag(self):
        self.assertEqual(vc.main(["--self-test"]), 0)


if __name__ == "__main__":
    unittest.main()
