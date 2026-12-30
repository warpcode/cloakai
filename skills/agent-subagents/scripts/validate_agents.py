#!/usr/bin/env python3
"""validate_agents.py - Validate agent/subagent definitions across 7 platforms.

Supports Markdown frontmatter (*.md, *.agent.md) and Hermes YAML blueprints
(*.yaml, *.yml). Pass --platform antigravity (auto-enabled under
.agents/agents/ or .gemini/) to enforce Antigravity's strict documented keys,
model tiers, execution policies, and attested tool names (hang-risk check).

Checks performed:
  - Filename format (lowercase hyphenated, optional .agent suffix)
  - Valid YAML frontmatter (or pure YAML mapping for Hermes .yaml/.yml)
  - Required non-empty `description` and prompt body (>= 20 chars)
  - Platform checks:
      - OpenCode: `mode` in {primary, subagent, all}; singular `permission` map
        (rejects plural `permissions`)
      - Claude Code: `tools`/`disallowedTools` list/str; `isolation` == worktree
      - Copilot/VS Code: `tools` list/str; `model` string/list
      - Antigravity strict: documented keys only, `model` tier,
        `commandExecutionPolicy`, `workspace`, attested `tools` (WARN otherwise)

Usage:
    python3 validate_agents.py [--platform auto|antigravity|claude|copilot|opencode|hermes] <path> [...]
    python3 validate_agents.py --self-test
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*(\.agent)?$")

ANTIGRAVITY_DOCUMENTED_KEYS = {
    "name", "description", "tools", "mainAgent", "subagent", "model",
    "workspace", "commandExecutionPolicy", "mcpServers", "skills", "plugins",
    "excludeDefaultComponents", "inheritMcp", "inheritCustomizations",
}
ANTIGRAVITY_REQUIRED_KEYS = ("name", "description")
ANTIGRAVITY_MODEL_TIERS = {"inherit", "flash_lite", "flash", "pro"}
ANTIGRAVITY_EXEC_POLICIES = {"off", "auto", "eager", "sandbox"}
ANTIGRAVITY_ATTESTED_TOOLS = {
    # IDE / subagent docs
    "view_file", "replace_file_content", "grep_search", "run_command",
    "list_dir", "invoke_subagent", "google_web_search", "web_fetch",
    # Hub / CLI plugin runtime
    "read_file", "write_file", "edit_file", "send_message", "ask_question",
    "list_resources", "read_resource", "manage_task",
}

GENERAL_MODEL_TIERS = {
    "inherit", "flash_lite", "flash", "pro",
    "sonnet", "opus", "haiku", "gpt-4o", "gpt-4o-mini",
}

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
                data[key] = {}
            elif rest.startswith("[") and rest.endswith("]"):
                data[key] = [x.strip(" \"'") for x in rest[1:-1].split(",") if x.strip()]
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
    """Parse YAML mapping text."""
    if _yaml is not None:
        try:
            meta = _yaml.safe_load(text) or {}
        except _yaml.YAMLError as e:
            raise ValueError(f"invalid YAML: {e}") from e
        if not isinstance(meta, dict):
            raise ValueError("frontmatter is not a mapping")
        return meta
    return _parse_flat_yaml(text)


def split_agent_file(path: Path) -> tuple[dict[str, Any], list[str]]:
    """Return (metadata_dict, body_lines) for markdown frontmatter or Hermes YAML."""
    raw = path.read_text(encoding="utf-8")
    if path.suffix in (".yaml", ".yml"):
        meta = parse_frontmatter(raw)
        prompt = str(meta.get("system_prompt") or "")
        return meta, prompt.splitlines()

    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing '---' frontmatter opener on line 1")
    try:
        close = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ValueError("frontmatter not closed with '---'")
    return parse_frontmatter("\n".join(lines[1:close])), lines[close + 1 :]


def _detect_platform(file_path: Path, platform: str) -> str:
    if platform != "auto":
        return platform
    norm = file_path.as_posix()
    if file_path.suffix in (".yaml", ".yml") or ".hermes/agents/" in norm:
        return "hermes"
    if ".agents/agents/" in norm or "/.gemini/" in norm:
        return "antigravity"
    if ".claude/agents/" in norm:
        return "claude"
    if file_path.name.endswith(".agent.md") or ".github/agents/" in norm:
        return "copilot"
    if ".opencode/agent" in norm:
        return "opencode"
    return "general"


def validate_agent(file_path: str | Path, platform: str = "auto") -> list[tuple[str, str, str]]:
    """Validate a single agent file. Returns list of (check, status, detail)."""
    results: list[tuple[str, str, str]] = []

    def add(check: str, status: str, detail: str = "") -> None:
        results.append((check, status, detail))

    file_path = Path(file_path).resolve()
    if not file_path.is_file():
        return [("file-exists", "FAIL", f"File not found: {file_path}")]

    resolved_platform = _detect_platform(file_path, platform)

    if NAME_RE.match(file_path.stem):
        add("filename-format", "PASS")
    else:
        add("filename-format", "FAIL", f"{file_path.name!r} is not lowercase hyphen-separated")

    try:
        meta, body_lines = split_agent_file(file_path)
        add("frontmatter-yaml", "PASS")
    except Exception as e:
        return results + [("frontmatter-yaml", "FAIL", str(e))]

    desc = meta.get("description")
    if not desc or not str(desc).strip():
        add("description-present", "FAIL", "missing required 'description' in frontmatter")
    else:
        add("description-present", "PASS")

    body_text = "\n".join(body_lines).strip()
    if len(body_text) < 20:
        add("system-prompt-body", "FAIL", "system prompt body is empty or too short (< 20 chars)")
    else:
        add("system-prompt-body", "PASS")

    if resolved_platform == "antigravity":
        missing = [k for k in ANTIGRAVITY_REQUIRED_KEYS if not str(meta.get(k, "")).strip()]
        if missing:
            add("required-keys", "FAIL", f"missing or empty: {', '.join(missing)}")
        else:
            add("required-keys", "PASS")

        unknown = sorted(set(meta) - ANTIGRAVITY_DOCUMENTED_KEYS)
        if unknown:
            add(
                "documented-keys",
                "FAIL",
                f"undocumented key(s): {', '.join(unknown)}; "
                f"allowed: {', '.join(sorted(ANTIGRAVITY_DOCUMENTED_KEYS))}",
            )
        else:
            add("documented-keys", "PASS")

        model = meta.get("model")
        if model is not None:
            if str(model) in ANTIGRAVITY_MODEL_TIERS:
                add("model-tier", "PASS")
            else:
                add(
                    "model-tier",
                    "FAIL",
                    f"model {model!r} is not a documented tier ({'/'.join(sorted(ANTIGRAVITY_MODEL_TIERS))})",
                )

        policy = meta.get("commandExecutionPolicy")
        if policy is not None:
            if str(policy) in ANTIGRAVITY_EXEC_POLICIES:
                add("exec-policy", "PASS")
            else:
                add(
                    "exec-policy",
                    "FAIL",
                    f"commandExecutionPolicy {policy!r} is not documented "
                    f"({'/'.join(sorted(ANTIGRAVITY_EXEC_POLICIES))})",
                )

        tools = meta.get("tools") or []
        if isinstance(tools, list):
            unattested = sorted({str(t) for t in tools} - ANTIGRAVITY_ATTESTED_TOOLS)
            if unattested:
                add("tool-names", "WARN", f"not attested in docs (may hang agent): {', '.join(unattested)}")
            else:
                add("tool-names", "PASS")

        ws = meta.get("workspace")
        if ws is not None:
            if ws in ("inherit", "branch", "share"):
                add("workspace-mode", "PASS")
            else:
                add("workspace-mode", "FAIL", f"invalid workspace mode {ws!r}; expected inherit, branch, or share")
        return results

    # General / OpenCode / Claude / Copilot / Hermes checks
    if "mode" in meta:
        if meta["mode"] in ("primary", "subagent", "all"):
            add("opencode-mode", "PASS")
        else:
            add("opencode-mode", "FAIL", f"invalid mode {meta['mode']!r}; expected primary, subagent, or all")

    if "permissions" in meta:
        add("opencode-permission", "FAIL", "use singular 'permission' mapping (not 'permissions')")
    elif "permission" in meta:
        if isinstance(meta["permission"], dict):
            add("opencode-permission", "PASS")
        else:
            add("opencode-permission", "FAIL", "permission must be a mapping")

    for tool_key in ("tools", "disallowedTools"):
        if tool_key in meta:
            val = meta[tool_key]
            valid_types = (list, str, dict) if resolved_platform == "hermes" and tool_key == "tools" else (list, str)
            if isinstance(val, valid_types):
                add(f"{tool_key}-format", "PASS")
            else:
                add(f"{tool_key}-format", "FAIL", f"{tool_key} must be a list or string")

    if "isolation" in meta:
        if meta["isolation"] == "worktree":
            add("claude-isolation", "PASS")
        else:
            add("claude-isolation", "FAIL", f"invalid isolation {meta['isolation']!r}; expected 'worktree'")

    if "model" in meta:
        model = meta["model"]
        if isinstance(model, dict) and resolved_platform == "hermes":
            add("model-tier", "PASS")
        elif isinstance(model, str) and (
            model in GENERAL_MODEL_TIERS
            or model.startswith(("claude-", "gemini-", "gpt-", "anthropic/", "google/", "openai/"))
        ):
            add("model-tier", "PASS")
        elif isinstance(model, list):
            add("model-tier", "PASS")
        else:
            add("model-tier", "WARN", f"unrecognized model {model!r}; prefer standard tier aliases")

    if "workspace" in meta:
        if meta["workspace"] in ("inherit", "branch", "share"):
            add("workspace-mode", "PASS")
        else:
            add("workspace-mode", "FAIL", f"invalid workspace mode {meta['workspace']!r}; expected inherit, branch, or share")

    return results


_IN_SELF_TEST = False


def _self_test() -> int:
    """Run scripts/tests/test_validate_agents.py as the built-in self-test."""
    global _IN_SELF_TEST
    if _IN_SELF_TEST:
        return 0
    import unittest

    tests_dir = Path(__file__).resolve().parent / "tests"
    _IN_SELF_TEST = True
    try:
        suite = unittest.TestLoader().discover(str(tests_dir), pattern="test_validate_agents.py")
        result = unittest.TextTestRunner(verbosity=0).run(suite)
    finally:
        _IN_SELF_TEST = False
    ok = result.wasSuccessful() and result.testsRun > 0
    print(f"self-test : {'PASS' if ok else 'FAIL'} ({result.testsRun} tests)")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", help="Agent files or directories to validate")
    ap.add_argument(
        "--platform",
        choices=("auto", "antigravity", "claude", "copilot", "opencode", "hermes"),
        default="auto",
        help="Target platform schema (default: auto-detect from path/extension)",
    )
    ap.add_argument("--self-test", action="store_true", help="Run built-in self test and exit")
    args = ap.parse_args(argv)

    if args.self_test:
        return _self_test()

    if not args.paths:
        ap.error("no agent paths provided")

    all_files: list[Path] = []
    for p in args.paths:
        path = Path(p).resolve()
        if path.is_file():
            all_files.append(path)
        elif path.is_dir():
            for root, _, files in os.walk(path):
                for f in sorted(files):
                    if f.endswith((".md", ".agent.md", ".yaml", ".yml")) and not f.startswith("."):
                        all_files.append(Path(root) / f)

    if not all_files:
        print("No matching agent definition files found.")
        return 0

    failed = False
    for f in all_files:
        results = validate_agent(f, platform=args.platform)
        ok = not any(s == "FAIL" for _, s, _ in results)
        failed |= not ok
        print(f)
        for check, status, detail in results:
            print(f"  {check} : {status}" + (f" - {detail}" if detail else ""))
        print(f"  result : {'FAIL' if not ok else 'PASS'}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
