#!/usr/bin/env python3
"""Unit and end-to-end tests for rule-injector.sh and rule_injector.py."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOOKS_DIR))

import rule_injector  # noqa: E402

INJECTOR_SH = HOOKS_DIR / "rule-injector.sh"


class TestRuleInjector(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory(prefix="test_rule_injector_")
        self.root = Path(self.tmp_dir.name)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _write_rule(self, rel_dir, name, content):
        rule_dir = self.root / rel_dir
        rule_dir.mkdir(parents=True, exist_ok=True)
        path = rule_dir / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_quoted_comma_separated_apply_to_and_globs_split(self):
        self._write_rule(
            ".github/instructions",
            "cs.instructions.md",
            '---\napplyTo: "**/*.ts,**/*.tsx"\n---\nCS\n',
        )
        self._write_rule(
            ".agents/rules",
            "ag.md",
            '---\nglobs: "src/**/*.ts, docs/**/*.md"\n---\nAG\n',
        )
        self._write_rule(
            ".claude/rules",
            "paths-unsplit.md",
            '---\npaths: "a,b.ts"\n---\nUNSPLIT\n',
        )
        res_tsx = rule_injector.collect_injected_rules(["src/app.tsx"], root=self.root)
        self.assertIn("[RULE: cs.instructions.md]\nCS", res_tsx)
        res_md = rule_injector.collect_injected_rules(["docs/guide.md"], root=self.root)
        self.assertIn("[RULE: ag.md]\nAG", res_md)
        res_a = rule_injector.collect_injected_rules(["a"], root=self.root)
        self.assertNotIn("UNSPLIT", res_a)
        res_ab = rule_injector.collect_injected_rules(["a,b.ts"], root=self.root)
        self.assertIn("[RULE: paths-unsplit.md]\nUNSPLIT", res_ab)

    def test_braces_and_brackets_preserved_during_comma_split(self):
        self._write_rule(
            ".github/instructions",
            "brace.instructions.md",
            '---\napplyTo: "src/**/*.{ts,tsx}, docs/*.md"\n---\nBRACE\n',
        )
        self.assertIn(
            "BRACE",
            rule_injector.collect_injected_rules(["src/a/b.tsx"], root=self.root),
        )
        self.assertIn(
            "BRACE",
            rule_injector.collect_injected_rules(["docs/readme.md"], root=self.root),
        )

    def test_body_thematic_breaks_and_embedded_yaml_preserved(self):
        self._write_rule(
            ".claude/rules",
            "breaks.md",
            "---\npaths: \"**/*.md\"\n---\nBefore\n---\nfoo: bar\n---\nAfter\n",
        )
        out = rule_injector.collect_injected_rules(["README.md"], root=self.root)
        self.assertIn("Before\n---\nfoo: bar\n---\nAfter", out)

    def test_yaml_quote_escaping_rules(self):
        self._write_rule(
            ".claude/rules",
            "single-bs.md",
            "---\npaths: ['foo\\', 'bar.ts']\n---\nSINGLE_BS\n",
        )
        self._write_rule(
            ".claude/rules",
            "double-bs.md",
            '---\npaths: ["foo\\\\", "bar2.ts"]\n---\nDOUBLE_BS\n',
        )
        self._write_rule(
            ".claude/rules",
            "double-q.md",
            '---\npaths: "src/\\"q\\".ts"\n---\nDOUBLE_Q\n',
        )
        self._write_rule(
            ".claude/rules",
            "single-q.md",
            "---\npaths: 'it''s/*.ts'\n---\nSINGLE_Q\n",
        )
        self.assertIn("SINGLE_BS", rule_injector.collect_injected_rules(["bar.ts"], root=self.root))
        self.assertIn("SINGLE_BS", rule_injector.collect_injected_rules(["foo\\"], root=self.root))
        self.assertIn("DOUBLE_BS", rule_injector.collect_injected_rules(["bar2.ts"], root=self.root))
        self.assertIn("DOUBLE_BS", rule_injector.collect_injected_rules(["foo\\"], root=self.root))
        self.assertIn(
            "DOUBLE_Q", rule_injector.collect_injected_rules(['src/"q".ts'], root=self.root)
        )
        self.assertIn(
            "SINGLE_Q", rule_injector.collect_injected_rules(["it's/file.ts"], root=self.root)
        )

    def test_negated_char_class_excludes_slash(self):
        self._write_rule(
            ".claude/rules",
            "neg.md",
            '---\npaths: "src[!a]b.ts"\n---\nNEG\n',
        )
        self.assertEqual(rule_injector.collect_injected_rules(["src/b.ts"], root=self.root), "")
        self.assertIn("NEG", rule_injector.collect_injected_rules(["srcxb.ts"], root=self.root))

    def test_single_item_braces_are_literal(self):
        self._write_rule(
            ".claude/rules",
            "single-brace.md",
            '---\npaths: "src/foo{1}.ts"\n---\nLITERAL_BRACE\n',
        )
        self.assertIn(
            "LITERAL_BRACE",
            rule_injector.collect_injected_rules(["src/foo{1}.ts"], root=self.root),
        )
        self.assertEqual(
            rule_injector.collect_injected_rules(["src/foo1.ts"], root=self.root),
            "",
        )

    def test_unclosed_frontmatter_never_matches(self):
        self._write_rule(
            ".claude/rules",
            "unclosed.md",
            '---\npaths: "**/*.ts"\nBody\n',
        )
        self.assertEqual(rule_injector.collect_injected_rules(["a.ts"], root=self.root), "")

    def test_unquoted_bracket_globs_not_flow_sequences(self):
        self._write_rule(
            ".claude/rules",
            "b1.md",
            "---\npaths: [a-z]*.ts\n---\nB1\n",
        )
        self._write_rule(
            ".claude/rules",
            "b2.md",
            "---\npaths: [ab]/[cd]\n---\nB2\n",
        )
        self.assertIn("B1", rule_injector.collect_injected_rules(["foo.ts"], root=self.root))
        self.assertIn("B2", rule_injector.collect_injected_rules(["a/c"], root=self.root))

    def test_multiline_flow_sequence_requires_commas(self):
        self._write_rule(
            ".claude/rules",
            "bad-flow.md",
            '---\npaths: [\n  "a.ts"\n  "b.ts"\n]\n---\nBAD\n',
        )
        self._write_rule(
            ".claude/rules",
            "good-flow.md",
            '---\npaths: [\n  "c.ts",\n  "d.ts"\n]\n---\nGOOD\n',
        )
        self.assertEqual(rule_injector.collect_injected_rules(["a.ts"], root=self.root), "")
        self.assertIn("GOOD", rule_injector.collect_injected_rules(["d.ts"], root=self.root))

    def test_unclosed_char_class_treated_as_literal(self):
        self._write_rule(
            ".claude/rules",
            "unclosed-cls.md",
            '---\npaths: "src/[abc"\n---\nCLS\n',
        )
        self.assertIn(
            "CLS", rule_injector.collect_injected_rules(["src/[abc"], root=self.root)
        )
        self.assertEqual(rule_injector.collect_injected_rules(["src/a"], root=self.root), "")

    def test_zero_depth_globstar_crlf_and_block_list(self):
        self._write_rule(
            ".claude/rules",
            "api.md",
            "---\r\npaths:  # inline comment\r\n  - \"src/api/**/*.ts\"\r\n---\r\nAPI\r\n",
        )
        self.assertIn(
            "API", rule_injector.collect_injected_rules(["src/api/index.ts"], root=self.root)
        )
        self.assertIn(
            "API", rule_injector.collect_injected_rules(["src/api/v1/index.ts"], root=self.root)
        )

    def test_end_to_end_wrapper_script_emits_valid_json(self):
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.root)], check=True)
        self._write_rule(
            ".github/instructions",
            "ts.instructions.md",
            '---\napplyTo: "**/*.ts,**/*.tsx"\n---\nRule line 1\n---\nRule line 2\n',
        )
        src_dir = self.root / "src"
        src_dir.mkdir()
        (src_dir / "app.tsx").write_text("export const x = 1;\n", encoding="utf-8")

        res = subprocess.run(
            ["bash", str(INJECTOR_SH)],
            cwd=str(self.root),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertEqual(res.stderr, "")
        payload = json.loads(res.stdout)
        ctx = payload["hookSpecificOutput"]["additionalContext"]
        self.assertIn("[RULE: ts.instructions.md]", ctx)
        self.assertIn("Rule line 1\n---\nRule line 2", ctx)


if __name__ == "__main__":
    unittest.main()
