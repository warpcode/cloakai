#!/usr/bin/env python3
"""Unit and end-to-end tests for rule-injector.sh and rule_injector.py."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings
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

    def _init_git(self, repo=None):
        target = repo if repo is not None else self.root
        subprocess.run(["git", "init", "-q", "-b", "main", str(target)], check=True)
        subprocess.run(
            ["git", "-C", str(target), "config", "user.name", "Test User"], check=True
        )
        subprocess.run(
            ["git", "-C", str(target), "config", "user.email", "test@example.com"],
            check=True,
        )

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
            '---\napplyTo: "src/**/*.{ts,tsx}, src/[a,b].ts, docs/*.md"\n---\nBRACE\n',
        )
        self.assertIn(
            "BRACE",
            rule_injector.collect_injected_rules(["src/a/b.tsx"], root=self.root),
        )
        self.assertIn(
            "BRACE",
            rule_injector.collect_injected_rules(["src/,.ts"], root=self.root),
        )
        self.assertIn(
            "BRACE",
            rule_injector.collect_injected_rules(["docs/readme.md"], root=self.root),
        )
        self.assertEqual(
            rule_injector.split_top_level_commas("src/[a,b].ts, docs/*.md"),
            ["src/[a,b].ts", "docs/*.md"],
        )
        self.assertEqual(
            rule_injector.split_top_level_commas("src/[a,b.ts"),
            ["src/[a,b.ts"],
        )

    def test_leading_closing_bracket_in_flow_and_comma_split(self):
        sample = "[src/[]a,b].ts, docs/*.md]"
        self.assertEqual(rule_injector.find_matching_bracket(sample, 0), len(sample) - 1)
        self.assertEqual(
            rule_injector.split_top_level_commas("src/[]a,b].ts, docs/*.md"),
            ["src/[]a,b].ts", "docs/*.md"],
        )
        parsed = rule_injector.parse_frontmatter(f"---\npaths: {sample}\n---\nLEAD\n")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed[0], ["src/[]a,b].ts", "docs/*.md"])

    def test_body_thematic_breaks_and_embedded_yaml_preserved(self):
        self._write_rule(
            ".claude/rules",
            "breaks.md",
            '---\npaths: "**/*.md"\n---\nBefore\n---\nfoo: bar\n---\nAfter\n',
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
        self._write_rule(
            ".claude/rules",
            "yaml-esc.md",
            '---\npaths: ["a\\tb.ts", "c\\ad.ts"]\n---\nYAML_ESC\n',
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
        self.assertIn(
            "YAML_ESC", rule_injector.collect_injected_rules(["a\tb.ts"], root=self.root)
        )
        self.assertIn(
            "YAML_ESC", rule_injector.collect_injected_rules(["c\x07d.ts"], root=self.root)
        )

    def test_mid_token_apostrophe_does_not_open_quote(self):
        parsed_flow = rule_injector.parse_frontmatter("---\npaths: [it's/*.ts]\n---\nX\n")
        self.assertIsNotNone(parsed_flow)
        self.assertEqual(parsed_flow[0], ["it's/*.ts"])
        parsed_scalar = rule_injector.parse_frontmatter(
            "---\npaths: it's/*.ts # comment\n---\nX\n"
        )
        self.assertIsNotNone(parsed_scalar)
        self.assertEqual(parsed_scalar[0], ["it's/*.ts"])
        parsed_multi = rule_injector.parse_frontmatter(
            "---\npaths: [\n  it's/*.ts # comment\n]\n---\nX\n"
        )
        self.assertEqual(parsed_multi, (["it's/*.ts"], "X\n"))
        self.assertEqual(
            rule_injector.strip_comments_multiline("a\r# comment\nb"),
            "a\r\nb",
        )

    def test_negated_char_class_excludes_slash_and_leading_bracket(self):
        self._write_rule(
            ".claude/rules",
            "neg.md",
            '---\npaths: "src[!a]b.ts"\n---\nNEG\n',
        )
        self.assertEqual(rule_injector.collect_injected_rules(["src/b.ts"], root=self.root), "")
        self.assertIn("NEG", rule_injector.collect_injected_rules(["srcxb.ts"], root=self.root))

        for pat, match, reject in (
            ("src/[!]]b.ts", "src/xb.ts", "src/]b.ts"),
            ("src/[!]a]b.ts", "src/xb.ts", "src/ab.ts"),
            ("src/[^]]b.ts", "src/xb.ts", "src/x]b.ts"),
        ):
            rx = rule_injector.glob_to_regex(pat)
            self.assertIsNotNone(rx, msg=pat)
            self.assertIsNotNone(rx.match(match), msg=f"{pat} should match {match}")
            self.assertIsNone(rx.match(reject), msg=f"{pat} should reject {reject}")
            self.assertIsNone(rx.match("src//b.ts"), msg=f"{pat} should reject /")

    def test_char_class_backslash_and_set_operators_no_warnings(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            rx_bs = rule_injector.glob_to_regex(r"src/[\]b.ts")
            rx_neg_bs = rule_injector.glob_to_regex(r"src/[!\]b.ts")
            rx_and = rule_injector.glob_to_regex("src/[a&&b].ts")
            rx_tilde = rule_injector.glob_to_regex("src/[a~~b].ts")
            rx_or = rule_injector.glob_to_regex("src/[a||b].ts")
            rx_nested = rule_injector.glob_to_regex("src/[[a].ts")
            rx_dd1 = rule_injector.glob_to_regex("src/[a-z--m].ts")
            rx_dd2 = rule_injector.glob_to_regex("src/[a--m].ts")
            rx_dd3 = rule_injector.glob_to_regex("src/[!--0].ts")
            rx_neg_da = rule_injector.glob_to_regex("src/[!-a].ts")
            rx_neg_db = rule_injector.glob_to_regex("src/[!-b].ts")
            rx_neg_dcaret = rule_injector.glob_to_regex("src/[!-^].ts")
            rx_neg_ddot = rule_injector.glob_to_regex("src/[!-.].ts")
            rx_caret_ddot = rule_injector.glob_to_regex("src/[^-.].ts")
        self.assertEqual(caught, [], msg=[str(w.message) for w in caught])
        self.assertIsNotNone(rx_bs)
        self.assertIsNotNone(rx_bs.match("src/\\b.ts"))
        self.assertIsNotNone(rx_neg_bs)
        self.assertIsNone(rx_neg_bs.match("src/\\b.ts"))
        self.assertIsNotNone(rx_neg_bs.match("src/xb.ts"))
        self.assertIsNotNone(rx_and)
        self.assertIsNotNone(rx_tilde)
        self.assertIsNotNone(rx_or)
        self.assertIsNotNone(rx_nested)
        self.assertIsNotNone(rx_nested.match("src/[.ts"))
        self.assertIsNotNone(rx_nested.match("src/a.ts"))
        self.assertIsNotNone(rx_dd1)
        self.assertIsNotNone(rx_dd1.match("src/-.ts"))
        self.assertIsNone(rx_dd1.match("src/A.ts"))
        self.assertIsNotNone(rx_dd2)
        self.assertIsNotNone(rx_dd2.match("src/-.ts"))
        self.assertIsNone(rx_dd2.match("src/0.ts"))
        self.assertIsNotNone(rx_dd3)
        self.assertIsNotNone(rx_dd3.match("src/..ts"))
        self.assertIsNone(rx_dd3.match("src/-.ts"))
        self.assertIsNotNone(rx_neg_da)
        self.assertIsNone(rx_neg_da.match("src/-.ts"))
        self.assertIsNone(rx_neg_da.match("src/a.ts"))
        self.assertIsNone(rx_neg_da.match("src//.ts"))
        self.assertIsNotNone(rx_neg_da.match("src/0.ts"))
        self.assertIsNotNone(rx_neg_da.match("src/A.ts"))
        self.assertIsNotNone(rx_neg_da.match("src/b.ts"))
        self.assertIsNotNone(rx_neg_db)
        self.assertIsNotNone(rx_neg_db.match("src/a.ts"))
        self.assertIsNone(rx_neg_db.match("src/-.ts"))
        self.assertIsNone(rx_neg_db.match("src/b.ts"))
        self.assertIsNotNone(rx_neg_dcaret)
        self.assertIsNone(rx_neg_dcaret.match("src/-.ts"))
        self.assertIsNone(rx_neg_dcaret.match("src/^.ts"))
        self.assertIsNotNone(rx_neg_dcaret.match("src/0.ts"))
        self.assertIsNotNone(rx_neg_dcaret.match("src/A.ts"))
        for rx_dot in (rx_neg_ddot, rx_caret_ddot):
            self.assertIsNotNone(rx_dot)
            self.assertIsNotNone(rx_dot.match("src/0.ts"))
            self.assertIsNone(rx_dot.match("src/-.ts"))
            self.assertIsNone(rx_dot.match("src/..ts"))
            self.assertIsNone(rx_dot.match("src//.ts"))

    def test_star_and_question_do_not_cross_slash_and_strict_anchor(self):
        rx_star = rule_injector.glob_to_regex("src/*.ts")
        rx_q = rule_injector.glob_to_regex("src?a.ts")
        self.assertIsNotNone(rx_star.match("src/a.ts"))
        self.assertIsNone(rx_star.match("src/sub/a.ts"))
        self.assertIsNotNone(rx_q.match("srcXa.ts"))
        self.assertIsNone(rx_q.match("src/a.ts"))

        self._write_rule(
            ".claude/rules",
            "exact.md",
            '---\npaths: "src/a.ts"\n---\nEXACT\n',
        )
        self.assertEqual(rule_injector.collect_injected_rules(["src/a.ts\n"], root=self.root), "")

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

    def test_multiline_flow_sequence_commas_comments_and_trailers(self):
        self._write_rule(
            ".claude/rules",
            "bad-double.md",
            '---\npaths: [\n  "a.ts"\n  "b.ts"\n]\n---\nBAD_D\n',
        )
        self._write_rule(
            ".claude/rules",
            "bad-single.md",
            "---\npaths: [\n  's1.ts'\n  's2.ts'\n]\n---\nBAD_S\n",
        )
        self._write_rule(
            ".claude/rules",
            "bad-unquoted.md",
            "---\npaths: [\n  u1.ts\n  u2.ts\n]\n---\nBAD_U\n",
        )
        self._write_rule(
            ".claude/rules",
            "bad-trailer.md",
            '---\npaths: [\n  "t.ts",\n] trailing\n---\nBAD_T\n',
        )
        self._write_rule(
            ".claude/rules",
            "good-comments.md",
            '---\npaths: [\n  "c.ts", # first comment\n  "d.ts" # last\n]\n---\nGOOD_C\n',
        )
        self._write_rule(
            ".claude/rules",
            "quoted-hash.md",
            '---\npaths: [\n  "a\n# b.ts"\n]\n---\nQUOTED_HASH\n',
        )
        self.assertEqual(rule_injector.collect_injected_rules(["a.ts"], root=self.root), "")
        self.assertEqual(rule_injector.collect_injected_rules(["s1.ts"], root=self.root), "")
        self.assertEqual(rule_injector.collect_injected_rules(["u1.ts"], root=self.root), "")
        self.assertEqual(rule_injector.collect_injected_rules(["t.ts"], root=self.root), "")
        self.assertIn("GOOD_C", rule_injector.collect_injected_rules(["c.ts"], root=self.root))
        self.assertIn("GOOD_C", rule_injector.collect_injected_rules(["d.ts"], root=self.root))
        self.assertIn(
            "QUOTED_HASH",
            rule_injector.collect_injected_rules(["a\n# b.ts"], root=self.root),
        )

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
            '---\r\npaths:  # inline comment\r\n  - "src/api/**/*.ts"\r\n---\r\nAPI\r\n',
        )
        self.assertIn(
            "API", rule_injector.collect_injected_rules(["src/api/index.ts"], root=self.root)
        )
        self.assertIn(
            "API", rule_injector.collect_injected_rules(["src/api/v1/index.ts"], root=self.root)
        )

    def test_invalid_utf8_rule_file_does_not_crash(self):
        rule_dir = self.root / ".claude" / "rules"
        rule_dir.mkdir(parents=True, exist_ok=True)
        (rule_dir / "bad-utf8.md").write_bytes(b'---\npaths: "*.ts"\n---\nbad \xff\xfe byte\n')
        out = rule_injector.collect_injected_rules(["ok.ts"], root=self.root)
        self.assertIn("[RULE: bad-utf8.md]", out)
        self.assertIn("\ufffd", out)

    def test_end_to_end_wrapper_script_emits_valid_json(self):
        self._init_git()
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

    def test_wrapper_ascii_locale_non_ascii_and_subdir_cwd(self):
        self._init_git()
        self._write_rule(".claude/rules", "r.md", '---\npaths: "**/*.ts"\n---\nROOT_RULE\n')
        src_dir = self.root / "src"
        src_dir.mkdir()
        (src_dir / "café_file.ts").write_text("export const c = 1;\n", encoding="utf-8")

        env = {**os.environ, "PYTHONIOENCODING": "ascii"}
        res = subprocess.run(
            ["bash", str(INJECTOR_SH)],
            cwd=str(src_dir),
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        self.assertIn("ROOT_RULE", payload["hookSpecificOutput"]["additionalContext"])

    def test_wrapper_symlink_and_control_char_filenames(self):
        self._init_git()
        self._write_rule(".claude/rules", "tab.md", '---\npaths: "a\\tb.ts"\n---\nTAB_RULE\n')
        self._write_rule(".claude/rules", "bell.md", '---\npaths: "c\\ad.ts"\n---\nBELL_RULE\n')
        self._write_rule(".claude/rules", "ctrl.md", '---\npaths: "a\x01b.ts"\n---\nCTRL_RULE\n')
        for name in ("a\tb.ts", "a\x01b.ts", "c\x07d.ts"):
            (self.root / name).write_text("x\n", encoding="utf-8")

        sym_dir = self.root / "bin"
        sym_dir.mkdir()
        sym_path = sym_dir / "rule-injector.sh"
        sym_path.symlink_to(INJECTOR_SH)

        res = subprocess.run(
            ["bash", str(sym_path)],
            cwd=str(self.root),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        ctx = payload["hookSpecificOutput"]["additionalContext"]
        self.assertIn("TAB_RULE", ctx)
        self.assertIn("BELL_RULE", ctx)
        self.assertIn("CTRL_RULE", ctx)

    def test_wrapper_missing_python3_and_non_git_dir_fail_open(self):
        non_git = self.root / "non-git"
        non_git.mkdir()
        res_non_git = subprocess.run(
            ["bash", str(INJECTOR_SH)],
            cwd=str(non_git),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_non_git.returncode, 0, msg=res_non_git.stderr)
        self.assertEqual(json.loads(res_non_git.stdout), {})

        # Construct a PATH containing bash and core utilities but not python3.
        fake_bin = self.root / "no-python-bin"
        fake_bin.mkdir()
        for tool in ("dirname", "readlink", "git", "wc", "tr"):
            src = shutil.which(tool)
            if src:
                (fake_bin / tool).symlink_to(src)
        env = {**os.environ, "PATH": str(fake_bin)}
        res_no_py = subprocess.run(
            [shutil.which("bash"), str(INJECTOR_SH)],
            cwd=str(non_git),
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(res_no_py.returncode, 0, msg=res_no_py.stderr)
        self.assertEqual(json.loads(res_no_py.stdout), {})

    def test_wrapper_cdpath_and_all_git_nul_paths(self):
        # CDPATH pointing at a parent dir containing hooks/ must not duplicate SCRIPT_DIR.
        cdpath_root = self.root / "cdpath-root"
        hooks_copy = cdpath_root / "hooks"
        hooks_copy.mkdir(parents=True)
        shutil.copy2(INJECTOR_SH, hooks_copy / "rule-injector.sh")
        shutil.copy2(HOOKS_DIR / "rule_injector.py", hooks_copy / "rule_injector.py")
        cd_env = {**os.environ, "CDPATH": str(cdpath_root)}
        res_cd = subprocess.run(
            ["bash", "hooks/rule-injector.sh"],
            cwd=str(cdpath_root),
            capture_output=True,
            text=True,
            env=cd_env,
        )
        self.assertEqual(res_cd.returncode, 0, msg=res_cd.stderr)
        self.assertEqual(json.loads(res_cd.stdout), {})

        # Unborn repo: staged control-char file (git diff -z --cached).
        unborn_staged = self.root / "unborn-staged"
        unborn_staged.mkdir()
        self._init_git(unborn_staged)
        rule_dir = unborn_staged / ".claude" / "rules"
        rule_dir.mkdir(parents=True)
        (rule_dir / "tab.md").write_text('---\npaths: "a\\tb.ts"\n---\nTAB_STAGED\n', encoding="utf-8")
        (unborn_staged / "a\tb.ts").write_text("v1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(unborn_staged), "add", "a\tb.ts"], check=True)
        res_staged = subprocess.run(
            ["bash", str(INJECTOR_SH)], cwd=str(unborn_staged), capture_output=True, text=True
        )
        self.assertEqual(res_staged.returncode, 0, msg=res_staged.stderr)
        self.assertIn(
            "TAB_STAGED",
            json.loads(res_staged.stdout)["hookSpecificOutput"]["additionalContext"],
        )

        # Unborn repo: intent-to-add unstaged control-char file (git diff -z fallback).
        unborn_unstaged = self.root / "unborn-unstaged"
        unborn_unstaged.mkdir()
        self._init_git(unborn_unstaged)
        u_rule_dir = unborn_unstaged / ".claude" / "rules"
        u_rule_dir.mkdir(parents=True)
        (u_rule_dir / "bell.md").write_text(
            '---\npaths: "c\\ad.ts"\n---\nBELL_UNSTAGED\n', encoding="utf-8"
        )
        bell_file = unborn_unstaged / "c\x07d.ts"
        bell_file.write_text("v1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(unborn_unstaged), "add", "-N", "c\x07d.ts"], check=True)
        bell_file.write_text("v2\n", encoding="utf-8")
        res_unstaged = subprocess.run(
            ["bash", str(INJECTOR_SH)], cwd=str(unborn_unstaged), capture_output=True, text=True
        )
        self.assertEqual(res_unstaged.returncode, 0, msg=res_unstaged.stderr)
        self.assertIn(
            "BELL_UNSTAGED",
            json.loads(res_unstaged.stdout)["hookSpecificOutput"]["additionalContext"],
        )

        # Committed clean repo: git log -n 1 -z fallback.
        committed = self.root / "committed"
        committed.mkdir()
        self._init_git(committed)
        c_rule_dir = committed / ".claude" / "rules"
        c_rule_dir.mkdir(parents=True)
        (c_rule_dir / "ctrl.md").write_text(
            '---\npaths: "a\x01b.ts"\n---\nCTRL_LOG\n', encoding="utf-8"
        )
        ctrl_file = committed / "a\x01b.ts"
        ctrl_file.write_text("v1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(committed), "add", "."], check=True)
        subprocess.run(
            ["git", "-C", str(committed), "commit", "-q", "-m", "add ctrl file"], check=True
        )
        res_log = subprocess.run(
            ["bash", str(INJECTOR_SH)], cwd=str(committed), capture_output=True, text=True
        )
        self.assertEqual(res_log.returncode, 0, msg=res_log.stderr)
        self.assertIn(
            "CTRL_LOG",
            json.loads(res_log.stdout)["hookSpecificOutput"]["additionalContext"],
        )

        # Tracked modification: git diff -z --name-only HEAD.
        ctrl_file.write_text("v2\n", encoding="utf-8")
        res_mod = subprocess.run(
            ["bash", str(INJECTOR_SH)], cwd=str(committed), capture_output=True, text=True
        )
        self.assertEqual(res_mod.returncode, 0, msg=res_mod.stderr)
        self.assertIn(
            "CTRL_LOG",
            json.loads(res_mod.stdout)["hookSpecificOutput"]["additionalContext"],
        )


if __name__ == "__main__":
    unittest.main()
