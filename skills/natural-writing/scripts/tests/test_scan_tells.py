#!/usr/bin/env python3
"""Unit tests for scan_tells.py in natural-writing skill."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCAN_TELLS_PY = os.path.join(SCRIPTS_DIR, "scan_tells.py")


class TestScanTells(unittest.TestCase):
    def test_help_exits_zero(self):
        res = subprocess.run(
            [sys.executable, SCAN_TELLS_PY, "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("usage:", res.stdout.lower())
        self.assertIn("--json", res.stdout)
        self.assertIn("Exit codes:", res.stdout)

    def test_json_file_scan_detects_tells_and_schema(self):
        sample = "Certainly! This tool serves as a guide to delve into metrics.\n"
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as fh:
            fh.write(sample)
            path = fh.name
        try:
            for args in ([path, "--json"], ["--json", path]):
                res = subprocess.run(
                    [sys.executable, SCAN_TELLS_PY, *args],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0, msg=f"args={args} stderr={res.stderr}")
                payload = json.loads(res.stdout)
                for key in ("words", "hits", "per_100_words", "by_category", "format_warnings", "details"):
                    self.assertIn(key, payload)
                self.assertGreaterEqual(payload["hits"], 3)
                matches = {item["match"].lower() for item in payload["details"]}
                self.assertIn("delve", matches)
                self.assertIn("serves as", matches)
                self.assertIn("certainly!", matches)
        finally:
            os.unlink(path)

    def test_default_text_output_format(self):
        sample = "This tool serves as a guide to delve into metrics.\n"
        res = subprocess.run(
            [sys.executable, SCAN_TELLS_PY],
            input=sample,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertIn("Words:", res.stdout)
        self.assertIn("Hits:", res.stdout)
        self.assertIn("Per 100 words:", res.stdout)
        self.assertIn("delve", res.stdout)

    def test_json_stdin_clean_prose_and_dash_stdin(self):
        clean = "The parser reads JSON lines from stdin and exits 1 on malformed input.\n"
        for args in (["--json"], ["--json", "-"]):
            res = subprocess.run(
                [sys.executable, SCAN_TELLS_PY, *args],
                input=clean,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=f"args={args} stderr={res.stderr}")
            payload = json.loads(res.stdout)
            self.assertEqual(payload["hits"], 0)
            self.assertEqual(payload["details"], [])

    def test_dash_prefixed_filename_with_end_of_options(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dash_file = os.path.join(tmpdir, "-dash.txt")
            with open(dash_file, "w", encoding="utf-8") as fh:
                fh.write("We will delve into the report.\n")
            res = subprocess.run(
                [sys.executable, SCAN_TELLS_PY, "--json", "--", "-dash.txt"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["hits"], 1)

    def test_missing_and_empty_filename_exit_one(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = os.path.join(tmpdir, "missing.txt")
            for bad_arg in (missing, ""):
                res = subprocess.run(
                    [sys.executable, SCAN_TELLS_PY, bad_arg],
                    input="should not be read\n",
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 1, msg=f"bad_arg={bad_arg!r}")
                self.assertIn("Error reading", res.stderr)

    def test_invalid_utf8_file_and_stdin_exit_one(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_file = os.path.join(tmpdir, "invalid.bin")
            with open(bad_file, "wb") as fh:
                fh.write(b"\xff\xfe\x00invalid")
            res_file = subprocess.run(
                [sys.executable, SCAN_TELLS_PY, bad_file],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_file.returncode, 1)
            self.assertIn("Error reading", res_file.stderr)
            self.assertNotIn("Traceback", res_file.stderr)

        res_stdin = subprocess.run(
            [sys.executable, SCAN_TELLS_PY],
            input=b"\xff\xfe\x00invalid",
            capture_output=True,
        )
        self.assertEqual(res_stdin.returncode, 1)
        stderr_text = res_stdin.stderr.decode("utf-8", errors="replace")
        self.assertIn("Error reading stdin", stderr_text)
        self.assertNotIn("Traceback", stderr_text)

    def test_usage_errors_exit_two(self):
        for args in (["--unknown"], ["a.txt", "b.txt"]):
            res = subprocess.run(
                [sys.executable, SCAN_TELLS_PY, *args],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 2, msg=f"args={args}")

    def test_ascii_stdout_handles_non_ascii_matches(self):
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as fh:
            fh.write("Claim with residue 【1†source】.\n")
            path = fh.name
        try:
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "ascii"
            res_json = subprocess.run(
                [sys.executable, SCAN_TELLS_PY, "--json", path],
                capture_output=True,
                text=True,
                encoding="ascii",
                env=env,
            )
            self.assertEqual(res_json.returncode, 0, msg=res_json.stderr)
            self.assertNotIn("Traceback", res_json.stderr)
            payload = json.loads(res_json.stdout)
            self.assertGreaterEqual(payload["hits"], 1)
            self.assertEqual(
                payload["details"],
                [{"category": "link_residue", "match": "\u30101\u2020", "line": 1}],
            )

            res_text = subprocess.run(
                [sys.executable, SCAN_TELLS_PY, path],
                capture_output=True,
                text=True,
                encoding="ascii",
                env=env,
            )
            self.assertEqual(res_text.returncode, 0, msg=res_text.stderr)
            self.assertNotIn("Traceback", res_text.stderr)
            self.assertIn("link_residue", res_text.stdout)

            res_stdin = subprocess.run(
                [sys.executable, SCAN_TELLS_PY, "--json", "-"],
                input="Claim with residue \u30101\u2020source\u3011.\n".encode("utf-8"),
                capture_output=True,
                env=env,
            )
            self.assertEqual(res_stdin.returncode, 0, msg=res_stdin.stderr.decode("ascii", errors="replace"))
            self.assertEqual(res_stdin.stderr, b"")
            stdin_payload = json.loads(res_stdin.stdout.decode("ascii"))
            self.assertEqual(
                stdin_payload["details"],
                [{"category": "link_residue", "match": "\u30101\u2020", "line": 1}],
            )
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
