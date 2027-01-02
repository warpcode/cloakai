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

    def test_json_file_scan_detects_tells_and_schema(self):
        sample = "Certainly! This tool serves as a guide to delve into metrics.\n"
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as fh:
            fh.write(sample)
            path = fh.name
        try:
            res = subprocess.run(
                [sys.executable, SCAN_TELLS_PY, path, "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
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

    def test_json_stdin_clean_prose_has_zero_hits(self):
        clean = "The parser reads JSON lines from stdin and exits 1 on malformed input.\n"
        res = subprocess.run(
            [sys.executable, SCAN_TELLS_PY, "--json"],
            input=clean,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["hits"], 0)
        self.assertEqual(payload["details"], [])

    def test_missing_file_exits_one(self):
        missing = os.path.join(tempfile.gettempdir(), "nonexistent-scan-tells-input.txt")
        res = subprocess.run(
            [sys.executable, SCAN_TELLS_PY, missing],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("Error reading", res.stderr)


if __name__ == "__main__":
    unittest.main()
