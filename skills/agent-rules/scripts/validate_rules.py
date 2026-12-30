#!/usr/bin/env python3
"""validate_rules.py - Validate AI rules and instruction files across 7 platforms.

Checks performed:
  - Filename format (lowercase hyphenated, platform extension)
  - Valid YAML frontmatter and non-empty rule body (>= 10 chars)
  - Platform-specific frontmatter field checks:
      - Copilot (.instructions.md): `applyTo` (str/list), `excludeAgent`
      - Cursor (.mdc): `.mdc` extension, `alwaysApply` (bool), `globs` (str/list)
      - Antigravity: `trigger`/`activation` enum, `globs` for glob mode, `description` for model_decision
      - Claude Code: `paths` (str/list)
  - Mixed-dialect warning when keys from >=2 distinct platform dialects coexist
  - Character & line budget warnings (Antigravity > 12,000 chars, Claude > 200 lines, Cursor > 500 lines)

Usage:
    python3 validate_rules.py <path-to-rule-file-or-dir> [...]
    python3 validate_rules.py --self-test
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*(\.instructions)?$")
ROOT_MEMORY_FILES = {"AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules", "SOUL.md", ".hermes.md"}

try:
    import yaml as _yaml
except ImportError:
    _yaml = None


def _parse_flat_yaml(text: str) -> dict[str, Any]:
    """Minimal YAML parser fallback when PyYAML is unavailable."""
    data: dict[str, Any] = {}
    lines = text.splitlines()
    i = 0
    current_key: str | None = None

    while i < len(lines):
        line = lines[i]
        i += 1
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if re.match(r"^\s+-\s+", line):
            val = re.sub(r"^\s*-\s+", "", stripped).strip("\"'")
            if current_key:
                if not isinstance(data.get(current_key), list):
                    data[current_key] = []
                data[current_key].append(val)
            continue

        m = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if m:
            key, rest = m.group(1), m.group(2).strip()
            current_key = key
            if not rest:
                data[key] = [] if key in ("paths", "globs", "applyTo") else {}
            elif rest.startswith("[") and rest.endswith("]"):
                data[key] = [x.strip(" \"'") for x in rest[1:-1].split(",") if x.strip()]
            elif rest.lower() == "true":
                data[key] = True
            elif rest.lower() == "false":
                data[key] = False
            elif rest in (">", "|"):
                chunk = []
                while i < len(lines) and (not lines[i].strip() or lines[i][:1] in (" ", "\t")):
                    chunk.append(lines[i].strip())
                    i += 1
                data[key] = (" " if rest == ">" else "\n").join(c for c in chunk if c)
            else:
                data[key] = rest.strip("\"'")
    return data


def parse_frontmatter(text: str) -> dict[str, Any]:
    if _yaml is not None:
        try:
            meta = _yaml.safe_load(text) or {}
        except _yaml.YAMLError as e:
            raise ValueError(f"invalid YAML: {e}") from e
        if not isinstance(meta, dict):
            raise ValueError("frontmatter is not a mapping")
        return meta
    return _parse_flat_yaml(text)


def split_rule_file(path: Path) -> tuple[dict[str, Any], list[str], int, int]:
    """Return (frontmatter_dict, body_lines, total_chars, total_lines)."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, lines, len(text), len(lines)

    close = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if close is None:
        raise ValueError("frontmatter opener '---' missing closing '---'")
    return parse_frontmatter("\n".join(lines[1:close])), lines[close + 1 :], len(text), len(lines)


def _check_filename_format(file_path: Path, is_root_memory: bool, add) -> None:
    if not is_root_memory and not file_path.name.startswith("."):
        clean_stem = file_path.name
        for ext in (".instructions.md", ".mdc", ".md", ".rules"):
            if clean_stem.endswith(ext):
                clean_stem = clean_stem[: -len(ext)]
                break
        if NAME_RE.match(clean_stem):
            add("filename-format", "PASS")
        else:
            add("filename-format", "FAIL", f"{file_path.name!r} does not follow lowercase-hyphenated naming")


def _check_cursor_rules(file_path: Path, meta: dict[str, Any], add) -> None:
    if file_path.name.endswith(".mdc") or ".cursor/rules" in file_path.as_posix():
        if file_path.name.endswith(".mdc"):
            add("cursor-extension", "PASS")
        else:
            add("cursor-extension", "FAIL", "Cursor rules must use the .mdc extension")

        if "alwaysApply" in meta:
            if isinstance(meta["alwaysApply"], bool):
                add("cursor-always-apply", "PASS")
            else:
                add("cursor-always-apply", "FAIL", "'alwaysApply' must be a boolean (true/false)")

        if "globs" in meta:
            if isinstance(meta["globs"], (str, list)):
                add("cursor-globs", "PASS")
            else:
                add("cursor-globs", "FAIL", "'globs' must be a string or list of glob patterns")


def _check_copilot_rules(file_path: Path, meta: dict[str, Any], add) -> None:
    if file_path.name.endswith(".instructions.md") or ".github/instructions" in file_path.as_posix():
        if file_path.name.endswith(".instructions.md"):
            add("copilot-extension", "PASS")
        else:
            add("copilot-extension", "WARN", "Copilot scoped instructions should use .instructions.md")

        if "applyTo" in meta:
            if isinstance(meta["applyTo"], (str, list)):
                add("copilot-apply-to", "PASS")
            else:
                add("copilot-apply-to", "FAIL", "'applyTo' must be a string or list of glob patterns")

        if "excludeAgent" in meta:
            if meta["excludeAgent"] in ("code-review", "coding-agent"):
                add("copilot-exclude-agent", "PASS")
            else:
                add("copilot-exclude-agent", "WARN", f"unrecognized excludeAgent {meta['excludeAgent']!r}")


def _check_antigravity_rules(meta: dict[str, Any], add) -> None:
    trigger = meta.get("trigger") or meta.get("activation")
    if trigger is not None:
        if trigger in ("always_on", "glob", "model_decision", "manual"):
            add("antigravity-trigger", "PASS")
        else:
            add(
                "antigravity-trigger",
                "FAIL",
                f"invalid trigger {trigger!r}; expected always_on, glob, model_decision, or manual",
            )

        if trigger == "glob" and not (meta.get("globs") or meta.get("glob_pattern")):
            add("antigravity-glob-pattern", "FAIL", "trigger: glob requires 'globs' or 'glob_pattern' field")
        elif trigger == "model_decision" and not meta.get("description"):
            add("antigravity-description", "WARN", "trigger: model_decision recommends 'description'")


def _check_claude_rules(meta: dict[str, Any], add) -> None:
    if "paths" in meta:
        if isinstance(meta["paths"], (list, str)):
            add("claude-paths", "PASS")
        else:
            add("claude-paths", "FAIL", "'paths' must be a list or string of glob patterns")


def _check_mixed_dialect(meta: dict[str, Any], add) -> None:
    dialects = []
    if "applyTo" in meta or "excludeAgent" in meta:
        dialects.append("copilot")
    if "alwaysApply" in meta:
        dialects.append("cursor")
    if "paths" in meta:
        dialects.append("claude")
    if "trigger" in meta or "activation" in meta:
        dialects.append("antigravity")
    if len(dialects) >= 2:
        add("mixed-dialect", "WARN", f"frontmatter mixes platform dialects: {', '.join(dialects)}")


def _check_line_budget(file_path: Path, total_lines: int, add) -> None:
    posix = file_path.as_posix()
    if file_path.name.endswith(".mdc") or ".cursor/rules/" in posix:
        if total_lines > 500:
            add("line-budget", "WARN", f"{total_lines} lines exceeds Cursor 500-line guideline")
    elif file_path.name == "CLAUDE.md" or ".claude/rules/" in posix:
        if total_lines > 200:
            add("line-budget", "WARN", f"{total_lines} lines exceeds Claude 200-line guideline")


def validate_rule(file_path: str | Path) -> list[tuple[str, str, str]]:
    """Validate a single rule file. Returns list of (check, status, detail)."""
    results: list[tuple[str, str, str]] = []

    def add(check: str, status: str, detail: str = "") -> None:
        results.append((check, status, detail))

    file_path = Path(file_path).resolve()
    if not file_path.is_file():
        return [("file-exists", "FAIL", f"File not found: {file_path}")]

    is_root_memory = file_path.name in ROOT_MEMORY_FILES
    _check_filename_format(file_path, is_root_memory, add)

    try:
        meta, body_lines, total_chars, total_lines = split_rule_file(file_path)
        add("frontmatter-yaml", "PASS")
    except Exception as e:
        return results + [("frontmatter-yaml", "FAIL", str(e))]

    body_text = "\n".join(body_lines).strip()
    if len(body_text) < 10:
        add("body-content", "FAIL", "rule body is empty or too short (< 10 chars)")
    else:
        add("body-content", "PASS")

    if total_chars > 12000:
        add("character-budget", "WARN", f"total characters ({total_chars}) exceeds Antigravity 12,000 char cap")
    else:
        add("character-budget", "PASS")

    _check_line_budget(file_path, total_lines, add)

    if is_root_memory and not meta:
        return results

    _check_mixed_dialect(meta, add)
    _check_cursor_rules(file_path, meta, add)
    _check_copilot_rules(file_path, meta, add)
    _check_antigravity_rules(meta, add)
    _check_claude_rules(meta, add)
    return results


_IN_SELF_TEST = False


def _self_test() -> int:
    """Run scripts/tests/test_validate_rules.py as the built-in self-test."""
    global _IN_SELF_TEST
    if _IN_SELF_TEST:
        return 0
    import unittest

    tests_dir = Path(__file__).resolve().parent / "tests"
    _IN_SELF_TEST = True
    try:
        suite = unittest.TestLoader().discover(str(tests_dir), pattern="test_validate_rules.py")
        result = unittest.TextTestRunner(verbosity=0).run(suite)
    finally:
        _IN_SELF_TEST = False
    ok = result.wasSuccessful() and result.testsRun > 0
    print(f"self-test : {'PASS' if ok else 'FAIL'} ({result.testsRun} tests)")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", help="Rule files or directories to validate")
    ap.add_argument("--self-test", action="store_true", help="Run built-in self test and exit")
    args = ap.parse_args(argv)

    if args.self_test:
        return _self_test()

    if not args.paths:
        ap.error("no rule paths provided")

    all_files: list[Path] = []
    for p in args.paths:
        path = Path(p).resolve()
        if path.is_file():
            all_files.append(path)
        elif path.is_dir():
            for root, _, files in os.walk(path):
                for f in sorted(files):
                    if (
                        f.endswith((".instructions.md", ".mdc", ".md", ".rules"))
                        and not f.startswith(".")
                        or f in ROOT_MEMORY_FILES
                    ):
                        all_files.append(Path(root) / f)

    if not all_files:
        print("No matching rule or instruction files found.")
        return 0

    failed = False
    for f in all_files:
        results = validate_rule(f)
        ok = not any(s == "FAIL" for _, s, _ in results)
        failed |= not ok
        print(f)
        for check, status, detail in results:
            print(f"  {check} : {status}" + (f" - {detail}" if detail else ""))
        print(f"  result : {'FAIL' if not ok else 'PASS'}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
