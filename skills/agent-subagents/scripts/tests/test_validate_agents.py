import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

import validate_agents as va


class TestValidateAgents(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)

    def test_valid_copilot_agent(self):
        p = self.tmp / "code-reviewer.agent.md"
        p.write_text(
            "---\n"
            "name: Code Reviewer\n"
            "description: Reviews code changes for security and quality.\n"
            "model:\n"
            "  - gpt-4o\n"
            "tools:\n"
            "  - read/readFile\n"
            "  - read/problems\n"
            "user-invocable: true\n"
            "---\n"
            "# Code Reviewer\n"
            "You are a code reviewer. Analyze diffs carefully.\n",
            encoding="utf-8",
        )
        res = va.validate_agent(p)
        self.assertFalse(any(s == "FAIL" for _, s, _ in res), res)

    def test_opencode_singular_permission_pass_and_plural_fail(self):
        good = self.tmp / "opencode-good.md"
        good.write_text(
            "---\n"
            "description: Audits diffs.\n"
            "mode: subagent\n"
            "permission:\n"
            "  read: allow\n"
            "  edit: deny\n"
            "---\n"
            "You are a read-only auditor agent for diffs.\n",
            encoding="utf-8",
        )
        res_good = dict((c, s) for c, s, _ in va.validate_agent(good, platform="opencode"))
        self.assertEqual(res_good.get("opencode-permission"), "PASS")

        bad = self.tmp / "opencode-bad.md"
        bad.write_text(
            "---\n"
            "description: Audits diffs.\n"
            "mode: subagent\n"
            "permissions:\n"
            "  read: allow\n"
            "---\n"
            "You are a read-only auditor agent for diffs.\n",
            encoding="utf-8",
        )
        res_bad = dict((c, (s, d)) for c, s, d in va.validate_agent(bad, platform="opencode"))
        self.assertEqual(res_bad["opencode-permission"][0], "FAIL")
        self.assertIn("singular 'permission'", res_bad["opencode-permission"][1])

    def test_hermes_yaml_blueprint_validates(self):
        p = self.tmp / "security-reviewer.yaml"
        p.write_text(
            "name: security-reviewer\n"
            "version: '1.0.0'\n"
            "description: Audits dependencies and secrets.\n"
            "model:\n"
            "  provider: openrouter\n"
            "  model_id: meta-llama/llama-3.3-70b-instruct\n"
            "tools:\n"
            "  allowed:\n"
            "    - filesystem_read\n"
            "system_prompt: |\n"
            "  You are an expert security auditor analyzing repository diffs.\n",
            encoding="utf-8",
        )
        res = va.validate_agent(p)
        self.assertFalse(any(s == "FAIL" for _, s, _ in res), res)

    def test_claude_isolation_checked(self):
        bad = self.tmp / "refactorer.md"
        bad.write_text(
            "---\n"
            "description: Refactors code.\n"
            "isolation: container\n"
            "disallowedTools:\n"
            "  - FileEdit\n"
            "---\n"
            "Refactor code cleanly and verify with unit tests.\n",
            encoding="utf-8",
        )
        res = dict((c, s) for c, s, _ in va.validate_agent(bad, platform="claude"))
        self.assertEqual(res["claude-isolation"], "FAIL")
        self.assertEqual(res["disallowedTools-format"], "PASS")

    def test_antigravity_strict_checks_and_autodetect(self):
        agy_dir = self.tmp / ".agents" / "agents"
        agy_dir.mkdir(parents=True)

        good = agy_dir / "clean-agent.md"
        good.write_text(
            "---\n"
            "name: clean-agent\n"
            "description: Clean Antigravity agent.\n"
            "subagent: true\n"
            "mainAgent: false\n"
            "model: flash\n"
            "commandExecutionPolicy: sandbox\n"
            "excludeDefaultComponents: true\n"
            "inheritMcp: false\n"
            "inheritCustomizations: false\n"
            "tools:\n"
            "  - read_file\n"
            "  - grep_search\n"
            "---\n"
            "You are a clean Antigravity agent for testing.\n",
            encoding="utf-8",
        )
        res_good = va.validate_agent(good)
        self.assertFalse(any(s in ("FAIL", "WARN") for _, s, _ in res_good), res_good)

        bad = agy_dir / "leaky-agent.md"
        bad.write_text(
            "---\n"
            "name: leaky-agent\n"
            "description: Bad keys and typo tool.\n"
            "mode: subagent\n"
            "temperature: 0.1\n"
            "model: claude-3-5-sonnet\n"
            "tools:\n"
            "  - view_fiel\n"
            "---\n"
            "You are a leaky Antigravity agent for testing.\n",
            encoding="utf-8",
        )
        res_bad = dict((c, s) for c, s, _ in va.validate_agent(bad))
        self.assertEqual(res_bad["documented-keys"], "FAIL")
        self.assertEqual(res_bad["model-tier"], "FAIL")
        self.assertEqual(res_bad["tool-names"], "WARN")

    def test_self_test_flag(self):
        self.assertEqual(va.main(["--self-test"]), 0)


if __name__ == "__main__":
    unittest.main()
