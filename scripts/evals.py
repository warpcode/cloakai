#!/usr/bin/env python3
"""
Run the evaluation package at an explicit repository eval path.

Usage:
  python3 scripts/evals.py evals/skills/<skill-name>/evals.json
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"eval file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"eval file root must be a JSON object: {path}")
    return data


def skill_name_from_markdown(skill_dir: Path) -> str:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        raise ValueError(f"skill SKILL.md not found: {skill_md}")

    lines = skill_md.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"missing YAML frontmatter in {skill_md}")

    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("name:"):
            name = line.split(":", 1)[1].strip().strip("\"'")
            if name:
                return name
    raise ValueError(f"missing skill name in frontmatter: {skill_md}")


def resolve_eval_path(raw_path: str) -> tuple[Path, Path, dict]:
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = (REPO_ROOT / path).resolve()
    else:
        path = path.resolve()

    rel = path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path
    parts = rel.parts
    if len(parts) < 4 or parts[:2] != ("evals", "skills") or parts[-1] != "evals.json":
        raise ValueError("eval path must be evals/skills/<skill-folder>/evals.json")

    folder_name = parts[2]
    eval_dir = path.parent
    if eval_dir != REPO_ROOT.joinpath("evals", "skills", folder_name):
        raise ValueError("eval path must use evals/skills/<skill-folder>/evals.json")

    skill_dir = REPO_ROOT / "skills" / folder_name
    data = read_json(path)
    skill_name = data.get("skill_name")
    if not isinstance(skill_name, str) or not skill_name.strip():
        raise ValueError(f"missing skill_name in {path}")
    if skill_name != folder_name:
        raise ValueError(
            f"skill_name '{skill_name}' does not match eval folder '{folder_name}'"
        )

    markdown_name = skill_name_from_markdown(skill_dir)
    if markdown_name != skill_name:
        raise ValueError(
            f"skill_name '{skill_name}' does not match SKILL.md name '{markdown_name}'"
        )
    return path, skill_dir, data


def validate_eval_package(path: Path, skill_dir: Path, data: dict) -> dict:
    errors = []
    triggers = data.get("triggers")
    if triggers is not None and not isinstance(triggers, list):
        errors.append("triggers must be a JSON array")

    evals = data.get("evals")
    if not isinstance(evals, list):
        errors.append("evals must be a JSON array")
        evals = []

    for index, case in enumerate(evals):
        label = f"evals[{index}]"
        if not isinstance(case, dict):
            errors.append(f"{label} must be a JSON object")
            continue
        for key in ("id", "name", "prompt", "expected_output"):
            if key not in case:
                errors.append(f"{label} missing {key}")
        for ref in case.get("files", []):
            if not isinstance(ref, str) or not ref:
                errors.append(f"{label}.files contains an invalid path")
                continue
            target = (skill_dir / ref).resolve()
            if not target.is_relative_to(skill_dir.resolve()) or not target.exists():
                errors.append(f"{label}.files invalid or missing path: {ref}")

    return {
        "ok": not errors,
        "eval_path": str(path),
        "skill_path": str(skill_dir),
        "skill_name": data["skill_name"],
        "eval_count": len(evals),
        "errors": errors,
    }


def run_trigger_prompts(path: Path, skill_dir: Path, data: dict, runner: str) -> dict:
    result = validate_eval_package(path, skill_dir, data)
    if not result["ok"]:
        return result
    triggers = data.get("triggers")
    if not isinstance(triggers, list):
        result["ok"] = False
        result["errors"] = ["triggers must be a JSON array"]
        return result

    if runner != "dry-run":
        exe = shutil.which(runner)
        if not exe:
            raise ValueError(f"runner not found on PATH: {runner}")

    prompts = []
    for case in triggers:
        if not isinstance(case, dict) or "query" not in case:
            return {
                "ok": False,
                "eval_path": str(path),
                "skill_path": str(skill_dir),
                "skill_name": data["skill_name"],
                "eval_count": len(data.get("evals", [])),
                "errors": ["each trigger must be a JSON object with a query"],
            }
        prompt = (
            f"Routing evaluation for skill '{data['skill_name']}'.\n"
            f"Query: {case['query']}\n"
            f"Expected to trigger: {bool(case.get('should_trigger'))}"
        )
        prompts.append({"query": case["query"], "prompt": prompt})

    if runner != "dry-run":
        for item in prompts:
            proc = subprocess.run(
                [runner, "-p", item["prompt"]],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"{runner} exited {proc.returncode}: "
                    f"{(proc.stderr or proc.stdout).strip()}"
                )
            item["response"] = proc.stdout.strip()

    result["triggers_count"] = len(prompts)
    result["prompts"] = prompts
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run or validate one explicit eval package"
    )
    parser.add_argument(
        "eval_path",
        nargs="?",
        help="Eval JSON path, for example evals/skills/github/evals.json",
    )
    parser.add_argument(
        "--mode",
        choices=("schema", "triggers"),
        default="schema",
        help="schema validates the package; triggers prepares/runs trigger prompts",
    )
    parser.add_argument(
        "--runner",
        choices=("dry-run", "agy", "claude"),
        default="dry-run",
        help="trigger prompt runner (dry-run by default)",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args(argv)

    if not args.eval_path:
        parser.error("eval_path is required; evals are never run in bulk")

    try:
        path, skill_dir, data = resolve_eval_path(args.eval_path)
        if args.mode == "schema":
            result = validate_eval_package(path, skill_dir, data)
        else:
            result = run_trigger_prompts(path, skill_dir, data, args.runner)
    except (ValueError, RuntimeError) as exc:
        result = {"ok": False, "errors": [str(exc)]}

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result["ok"]:
            print(f"PASS: {result['skill_name']} ({result['eval_count']} evals)")
        else:
            print("FAIL:")
            for error in result["errors"]:
                print(f"  - {error}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
