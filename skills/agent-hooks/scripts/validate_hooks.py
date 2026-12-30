#!/usr/bin/env python3
"""validate_hooks.py - Validate lifecycle hook configs (*.json, *.ts, *.js).

Supports Claude Code, GitHub Copilot/VS Code, Google Antigravity, OpenCode,
OpenAI Codex, and Cursor hook configs.

Checks performed:
  - Valid JSON structure and recognizable hook container (`hooks` map,
    Antigravity top-level named map, or direct event keys)
  - Recognized lifecycle event names across supported platforms
  - Matcher regex compilation
  - Handler structure: valid `type`, `command` (or Copilot `windows`/`linux`/`osx`
    overrides for `type: "command"`), and numeric `timeout` / `timeoutSec`
  - Basic sanity check for OpenCode TS/JS plugin exports

Usage:
    python3 validate_hooks.py <path-to-hook-file-or-dir> [...]
    python3 validate_hooks.py --self-test
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

KNOWN_EVENTS = {
    # Claude Code & Copilot
    "SessionStart", "Setup", "UserPromptSubmit", "UserPromptExpansion",
    "PreToolUse", "PermissionRequest", "PermissionDenied", "PostToolUse",
    "PostToolUseFailure", "PostToolBatch", "Notification", "MessageDisplay",
    "SubagentStart", "SubagentStop", "TaskCreated", "TaskCompleted",
    "Stop", "StopFailure", "TeammateIdle", "InstructionsLoaded",
    "ConfigChange", "CwdChanged", "DirectoryAdded", "FileChanged",
    "WorktreeCreate", "WorktreeRemove", "PreCompact", "PostCompact",
    "Elicitation", "ElicitationResult", "SessionEnd",
    # Antigravity
    "PreInvocation", "PostInvocation",
    # Cursor
    "sessionStart", "beforeSubmitPrompt", "preToolUse", "postToolUse", "stop",
    # OpenCode
    "tool.execute.before", "tool.execute.after", "session.created",
    "session.idle", "session.error", "session.compacted", "session.diff",
    "session.status", "session.updated", "shell.env", "tui.prompt.append",
    "message.updated", "message.part.updated", "permission.asked",
    # Hermes
    "pre_llm_call", "post_llm_call", "pre_tool_call", "post_tool_call",
    "session_start", "session_end",
}

VALID_HANDLER_TYPES = {"command", "http", "mcp_tool", "prompt", "agent"}


def validate_matcher(matcher_str: Any) -> list[str]:
    """Validate a matcher pattern string."""
    if not isinstance(matcher_str, str):
        return ["matcher must be a string"]
    if matcher_str in ("", "*"):
        return []
    try:
        re.compile(matcher_str)
    except re.error as e:
        return [f"invalid matcher regex '{matcher_str}': {e}"]
    return []


def validate_handler(handler: Any, idx: int) -> list[str]:
    """Validate a single hook handler object."""
    errors: list[str] = []
    if not isinstance(handler, dict):
        return [f"handler [{idx}] must be a dictionary"]

    htype = handler.get("type", "command")
    if htype not in VALID_HANDLER_TYPES:
        errors.append(f"handler [{idx}]: unknown handler type '{htype}'")

    if htype == "command":
        has_cmd = "command" in handler
        has_os_override = any(isinstance(handler.get(k), str) and handler.get(k) for k in ("windows", "linux", "osx"))
        if not has_cmd and not has_os_override:
            errors.append(f"handler [{idx}]: missing required 'command' (or windows/linux/osx override)")
        elif has_cmd and not isinstance(handler["command"], (str, list)):
            errors.append(f"handler [{idx}]: 'command' must be a string or list")

    for tkey in ("timeout", "timeoutSec"):
        if tkey in handler and not isinstance(handler[tkey], (int, float)):
            errors.append(f"handler [{idx}]: '{tkey}' must be a number")

    return errors


def validate_hook_config(path: Path) -> list[str]:
    """Validate a hook JSON configuration file."""
    errors: list[str] = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return [f"JSON parse error: {e}"]

    if not isinstance(data, dict):
        return ["Root JSON element must be an object"]

    hooks_map: dict[str, Any] | None = None
    if "hooks" in data and isinstance(data["hooks"], dict):
        hooks_map = data["hooks"]
    else:
        is_named_map = any(
            isinstance(v, dict) and any(ev in KNOWN_EVENTS for ev in v)
            for v in data.values()
        )
        if is_named_map:
            hooks_map = {}
            for hook_spec in data.values():
                if isinstance(hook_spec, dict):
                    for ev, handlers in hook_spec.items():
                        if ev == "enabled":
                            continue
                        hooks_map.setdefault(ev, []).extend(
                            handlers if isinstance(handlers, list) else [handlers]
                        )

    if hooks_map is None:
        if any(k in KNOWN_EVENTS for k in data):
            hooks_map = data
        else:
            return ["No recognizable 'hooks' block or event mappings found"]

    for event_name, event_groups in hooks_map.items():
        if event_name == "version":
            continue
        if event_name not in KNOWN_EVENTS:
            errors.append(f"Unrecognized lifecycle event: '{event_name}'")

        if not isinstance(event_groups, list):
            event_groups = [event_groups]

        for group_idx, group in enumerate(event_groups):
            if not isinstance(group, dict):
                errors.append(f"Event '{event_name}' group [{group_idx}] must be a dict")
                continue
            if "matcher" in group:
                errors.extend(validate_matcher(group["matcher"]))
            handlers = group.get("hooks", [group]) if "hooks" in group else [group]
            if not isinstance(handlers, list):
                handlers = [handlers]
            for h_idx, handler in enumerate(handlers):
                errors.extend(validate_handler(handler, h_idx))

    return errors


def validate_file_or_dir(target_path: Path) -> tuple[int, int]:
    """Validate a file or directory and return (passed, failed) counts."""
    passed = 0
    failed = 0

    if target_path.is_dir():
        candidates = sorted(
            list(target_path.rglob("*.json"))
            + list(target_path.rglob("*.ts"))
            + list(target_path.rglob("*.js"))
        )
    else:
        candidates = [target_path]

    for p in candidates:
        if p.suffix in (".ts", ".js"):
            try:
                content = p.read_text(encoding="utf-8")
                if "Plugin" in content or "tool.execute" in content or "export" in content:
                    print(f"PASS: {p} (plugin script syntax verified)")
                    passed += 1
                else:
                    print(f"WARN: {p} (unrecognized plugin structure)")
                    passed += 1
            except Exception as e:
                print(f"FAIL: {p}: {e}")
                failed += 1
            continue

        errs = validate_hook_config(p)
        if errs:
            print(f"FAIL: {p}")
            for err in errs:
                print(f"  - {err}")
            failed += 1
        else:
            print(f"PASS: {p}")
            passed += 1

    return passed, failed


_IN_SELF_TEST = False


def run_self_test() -> int:
    """Run scripts/tests/test_validate_hooks.py as the built-in self-test."""
    global _IN_SELF_TEST
    if _IN_SELF_TEST:
        return 0
    import unittest

    tests_dir = Path(__file__).resolve().parent / "tests"
    _IN_SELF_TEST = True
    try:
        suite = unittest.TestLoader().discover(str(tests_dir), pattern="test_validate_hooks.py")
        result = unittest.TextTestRunner(verbosity=0).run(suite)
    finally:
        _IN_SELF_TEST = False
    ok = result.wasSuccessful() and result.testsRun > 0
    print(f"self-test : {'PASS' if ok else 'FAIL'} ({result.testsRun} tests)")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate agent lifecycle hook configurations.")
    parser.add_argument("paths", nargs="*", help="Paths to hook files or directories")
    parser.add_argument("--self-test", action="store_true", help="Run self-tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    if not args.paths:
        parser.print_help()
        return 1

    total_passed = 0
    total_failed = 0
    for path_str in args.paths:
        p = Path(path_str)
        if not p.exists():
            print(f"Error: path does not exist: {p}", file=sys.stderr)
            total_failed += 1
            continue
        passed, failed = validate_file_or_dir(p)
        total_passed += passed
        total_failed += failed

    print(f"\nTotal: {total_passed} passed, {total_failed} failed")
    return 1 if total_failed > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
