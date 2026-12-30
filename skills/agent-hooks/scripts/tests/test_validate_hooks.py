import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

import validate_hooks as vh


class TestValidateHooks(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)

    def test_valid_claude_and_copilot_os_overrides(self):
        p = self.tmp / "claude.json"
        p.write_text(json.dumps({
            "hooks": {
                "PreToolUse": [{
                    "matcher": "Bash|Edit",
                    "hooks": [{"type": "command", "linux": "./check.sh", "timeoutSec": 10}],
                }]
            }
        }), encoding="utf-8")
        self.assertEqual(vh.validate_hook_config(p), [])

    def test_valid_antigravity_named_map(self):
        p = self.tmp / "antigravity.json"
        p.write_text(json.dumps({
            "safety-gate": {
                "enabled": True,
                "PreToolUse": [{
                    "matcher": "run_command",
                    "hooks": [{"type": "command", "command": "./check.sh"}],
                }],
            },
            "injector": {
                "PreInvocation": [{"type": "command", "command": "./inject.sh"}],
            },
        }), encoding="utf-8")
        self.assertEqual(vh.validate_hook_config(p), [])

    def test_valid_cursor_v1(self):
        p = self.tmp / "cursor.json"
        p.write_text(json.dumps({
            "version": 1,
            "hooks": {
                "preToolUse": [{"command": "./check.sh"}],
                "stop": [{"command": "./verify.sh"}],
            },
        }), encoding="utf-8")
        self.assertEqual(vh.validate_hook_config(p), [])

    def test_invalid_event_missing_command_and_bad_timeout(self):
        p = self.tmp / "bad.json"
        p.write_text(json.dumps({
            "hooks": {
                "BogusEvent": [{"hooks": [{"type": "command", "timeoutSec": "slow"}]}]
            }
        }), encoding="utf-8")
        errs = vh.validate_hook_config(p)
        self.assertTrue(any("Unrecognized lifecycle event" in e for e in errs), errs)
        self.assertTrue(any("missing required 'command'" in e for e in errs), errs)
        self.assertTrue(any("timeoutSec" in e for e in errs), errs)

    def test_opencode_ts_and_js_plugins_scanned(self):
        ts = self.tmp / "guard.ts"
        ts.write_text('export const Guard: Plugin = async () => ({ "tool.execute.before": async () => {} });\n')
        js = self.tmp / "guard.js"
        js.write_text('export const Guard = async () => ({ "tool.execute.before": async () => {} });\n')
        passed, failed = vh.validate_file_or_dir(self.tmp)
        self.assertEqual((passed, failed), (2, 0))

    def test_self_test_flag(self):
        self.assertEqual(vh.main(["--self-test"]), 0)


if __name__ == "__main__":
    unittest.main()
