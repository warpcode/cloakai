import os
import subprocess
import unittest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SYNC_SH = os.path.join(SCRIPTS_DIR, "sync.sh")


class TestSyncScript(unittest.TestCase):
    def test_sync_help(self):
        res = subprocess.run([SYNC_SH, "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn("Usage:", res.stdout)
        self.assertIn("--dry-run", res.stdout)


if __name__ == "__main__":
    unittest.main()
