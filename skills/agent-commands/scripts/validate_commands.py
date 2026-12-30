#!/usr/bin/env python3
"""validate_commands.py - Validate slash commands, TOML prompts, and JS workflows.

Supports Markdown (*.md, *.prompt.md), Gemini CLI TOML (*.toml), and Claude Code
scripted JS workflows (*.js).

Checks performed:
  - Filename matches lowercase hyphen-separated convention (optional .prompt suffix)
  - Valid YAML frontmatter (.md), TOML (.toml), or JS workflow exports (.js)
  - Non-empty `description` and non-empty body / prompt instructions
  - Pre-execution shell safety for !`...` and line-start OpenCode !<cmd>:
    blocks destructive commands and unquoted user arg interpolation

Usage:
    python3 validate_commands.py <path-to-command-or-dir> [...]
    python3 validate_commands.py --self-test
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*(\.prompt)?$")
DANGEROUS_SHELL_RE = re.compile(
    r"\b(rm\s+-[rf]{1,2}|git\s+push\s+(?:.*--force|-f)|mkfs|dd\s+if=|drop\s+database|drop\s+table)\b",
    re.I,
)
PRE_EXEC_BACKTICK_RE = re.compile(r"!`([^`]+)`")
PRE_EXEC_LINE_RE = re.compile(r"^\s*!(?![`\[])(.+)$", re.M)
UNQUOTED_ARG_RE = re.compile(r"(?<!['\"])(?:\$ARGUMENTS|\$[1-9]|\{\{args\}\})(?!['\"])")
JS_WORKFLOW_RE = re.compile(r"\b(?:agent\s*\(|pipeline\s*\(|parallel\s*\(|export\s+const\s+meta\b)")

try:
    import yaml as _yaml
except ImportError:
    _yaml = None

try:
    import tomllib as _toml
except ImportError:
    try:
        import tomli as _toml
    except ImportError:
        _toml = None


def _parse_flat_yaml(text: str) -> dict[str, Any]:
    """Minimal YAML parser fallback for flat command frontmatter."""
    data: dict[str, Any] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                val = val[1:-1]
            data[key] = val
    return data


def _parse_basic_toml(text: str) -> dict[str, Any]:
    """Basic fallback TOML parser for key = value and triple-quoted strings."""
    data: dict[str, Any] = {}
    m_desc = re.search(r'^description\s*=\s*(["\'])(.*?)\1', text, re.M)
    if m_desc:
        data["description"] = m_desc.group(2)
    m_prompt_ml = re.search(r'^prompt\s*=\s*("""|\'\'\')(.*?)\1', text, re.M | re.S)
    if m_prompt_ml:
        data["prompt"] = m_prompt_ml.group(2).strip()
    else:
        m_prompt = re.search(r'^prompt\s*=\s*(["\'])(.*?)\1', text, re.M)
        if m_prompt:
            data["prompt"] = m_prompt.group(2)
    return data


def split_command_file(path: Path) -> tuple[dict[str, Any], str]:
    """Split command file into metadata dict and prompt body."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".toml":
        if _toml is not None:
            data = _toml.loads(text)
            return data, str(data.get("prompt", ""))
        data = _parse_basic_toml(text)
        return data, str(data.get("prompt", ""))

    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text

    end_idx = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), -1)
    if end_idx == -1:
        raise ValueError("unclosed frontmatter: missing closing '---'")

    fm_text = "\n".join(lines[1:end_idx])
    body = "\n".join(lines[end_idx + 1 :]).strip()

    if _yaml is not None:
        try:
            meta = _yaml.safe_load(fm_text) or {}
        except Exception as e:
            raise ValueError(f"YAML parse error: {e}") from e
        if not isinstance(meta, dict):
            raise ValueError("frontmatter must be a mapping")
    else:
        meta = _parse_flat_yaml(fm_text)

    return meta, body


def validate_command_file(path: str | Path) -> list[tuple[str, str, str]]:
    """Validate a single command or JS workflow file."""
    results: list[tuple[str, str, str]] = []

    def add(check: str, status: str, detail: str = "") -> None:
        results.append((check, status, detail))

    path = Path(path).resolve()
    if not path.is_file():
        return [("file-exists", "FAIL", f"file not found: {path}")]

    if NAME_RE.match(path.stem):
        add("filename-format", "PASS")
    else:
        add("filename-format", "FAIL", f"'{path.name}' is not lowercase hyphen-separated")

    if path.suffix == ".js":
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            add("js-workflow", "FAIL", "workflow file is empty")
        elif JS_WORKFLOW_RE.search(content):
            add("js-workflow", "PASS")
        else:
            add("js-workflow", "FAIL", "missing workflow primitives (meta, agent(), pipeline(), or parallel())")
        return results

    try:
        meta, body = split_command_file(path)
        add("frontmatter-syntax", "PASS")
    except Exception as e:
        add("frontmatter-syntax", "FAIL", str(e))
        return results

    desc = meta.get("description")
    if desc and str(desc).strip():
        add("description-present", "PASS")
    else:
        add("description-present", "FAIL", "missing or empty 'description'")

    if body and body.strip():
        add("body-instructions", "PASS")
    else:
        add("body-instructions", "FAIL", "command body / instructions is empty")

    pre_exec_cmds = PRE_EXEC_BACKTICK_RE.findall(body) + PRE_EXEC_LINE_RE.findall(body)
    dangerous = [cmd.strip() for cmd in pre_exec_cmds if DANGEROUS_SHELL_RE.search(cmd)]
    unsafe_interp = [cmd.strip() for cmd in pre_exec_cmds if UNQUOTED_ARG_RE.search(cmd)]
    if dangerous:
        add("shell-safety", "FAIL", f"dangerous command in pre-exec: {', '.join(dangerous)}")
    elif unsafe_interp:
        add("shell-safety", "FAIL", f"unquoted user argument in pre-exec: {', '.join(unsafe_interp)}")
    else:
        add("shell-safety", "PASS")

    return results


_IN_SELF_TEST = False


def run_self_tests() -> int:
    """Run scripts/tests/test_validate_commands.py as the built-in self-test."""
    global _IN_SELF_TEST
    if _IN_SELF_TEST:
        return 0
    import unittest

    tests_dir = Path(__file__).resolve().parent / "tests"
    _IN_SELF_TEST = True
    try:
        suite = unittest.TestLoader().discover(str(tests_dir), pattern="test_validate_commands.py")
        result = unittest.TextTestRunner(verbosity=0).run(suite)
    finally:
        _IN_SELF_TEST = False
    ok = result.wasSuccessful() and result.testsRun > 0
    print(f"self-test : {'PASS' if ok else 'FAIL'} ({result.testsRun} tests)")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate slash command and JS workflow definitions.")
    parser.add_argument("--self-test", action="store_true", help="Run self-tests and exit")
    parser.add_argument("paths", nargs="*", help="Command files or directories to validate")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_tests()

    if not args.paths:
        parser.print_help()
        return 1

    has_fail = False
    for p_str in args.paths:
        p = Path(p_str)
        if p.is_dir():
            targets = sorted(f for f in p.rglob("*") if f.is_file() and f.suffix in (".md", ".toml", ".js"))
        elif p.is_file():
            targets = [p]
        else:
            print(f"Error: path not found: {p}", file=sys.stderr)
            has_fail = True
            continue

        for target in targets:
            print(str(target))
            res = validate_command_file(target)
            for check, status, detail in res:
                suffix = f" - {detail}" if detail else ""
                print(f"  {check} : {status}{suffix}")
                if status == "FAIL":
                    has_fail = True
            overall = "FAIL" if any(s == "FAIL" for _, s, _ in res) else "PASS"
            print(f"  result : {overall}")

    return 1 if has_fail else 0


if __name__ == "__main__":
    sys.exit(main())
