#!/usr/bin/env python3
"""audit_bundled_scripts.py - Audit empirical usage of a skill's bundled scripts across conversations.

Connects to ai-conversation-review's search_tools.py to determine how frequently
agents actually execute a skill's bundled scripts in real conversation sessions.
Identifies:
  - ACTIVE scripts: frequently executed by agents.
  - LOW USAGE scripts: executed rarely (1-3 times); candidates for consolidation
    into composite workflow scripts to reduce tool call round-trips.
  - NEVER USED / OBSOLETE scripts: 0 executions across scanned sessions;
    candidates for deprecation and removal.

Usage:
  audit_bundled_scripts.py <skill-dir> [options]

Options:
  --sessions <N>    Number of most recent conversation sessions to scan (default: 200)
  --all             Scan all available sessions
  --json            Output results as structured JSON
  --strict          Exit 1 if any NEVER_USED or ORPHAN scripts are detected
  -h, --help        Show this help message and exit
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


def find_search_tools_script() -> Optional[Path]:
    """Locate search_tools.py from ai-conversation-review."""
    # 1. Relative sibling skill directory (.github/skills/ai-conversation-review or ~/.gemini/config/skills/...)
    curr = Path(__file__).resolve()
    # ../../../ai-conversation-review/scripts/search_tools.py
    cand1 = curr.parent.parent.parent / "ai-conversation-review" / "scripts" / "search_tools.py"
    if cand1.is_file():
        return cand1

    # 2. User config path
    cand2 = Path.home() / ".gemini/config/skills/ai-conversation-review/scripts/search_tools.py"
    if cand2.is_file():
        return cand2

    # 3. Search under workspace skills
    cand3 = Path.cwd() / ".github/skills/ai-conversation-review/scripts/search_tools.py"
    if cand3.is_file():
        return cand3

    return None


def get_bundled_scripts(skill_dir: Path) -> List[Path]:
    """Find all runnable script files in <skill-dir>/scripts/ excluding tests and caches."""
    scripts_dir = skill_dir / "scripts"
    if not scripts_dir.is_dir():
        return []

    valid_extensions = {".sh", ".py", ".bash", ".zsh", ".awk"}
    scripts = []
    for p in sorted(scripts_dir.iterdir()):
        if not p.is_file():
            continue
        if p.name.startswith(".") or p.name.startswith("test_"):
            continue
        if p.suffix in valid_extensions:
            scripts.append(p)
    return scripts


def check_skill_references(skill_dir: Path, script_name: str) -> bool:
    """Check if script is referenced in SKILL.md, references/**/*.md, or workflows/**/*.md."""
    candidates: List[Path] = []
    skill_md = skill_dir / "SKILL.md"
    if skill_md.is_file():
        candidates.append(skill_md)
    for subdir in ("references", "workflows"):
        d = skill_dir / subdir
        if d.is_dir():
            candidates.extend(p for p in sorted(d.rglob("*.md")) if p.is_file())
    for doc in candidates:
        try:
            if script_name in doc.read_text(encoding="utf-8", errors="replace"):
                return True
        except Exception:
            pass
    return False


def _query_search_tools(script_names: List[str], sessions: int, scan_all: bool) -> Dict[str, Any]:
    """Run ai-conversation-review's search_tools.py once and return parsed JSON."""
    search_tools_bin = find_search_tools_script()
    if not search_tools_bin:
        raise RuntimeError("Could not find search_tools.py in ai-conversation-review skill.")

    cmd = [
        sys.executable,
        str(search_tools_bin),
        "--scripts", ",".join(script_names),
        "--json",
    ]
    cmd.append("--all" if scan_all else "--sessions")
    if not scan_all:
        cmd.append(str(sessions))

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"search_tools.py failed:\n{proc.stderr}")

    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Failed to parse search_tools.py output: {e}\n{proc.stdout}")


def _classify_scripts(
    skill_dir: Path, scripts: List[Path], results: Dict[str, Any]
) -> Dict[str, Any]:
    """Classify each bundled script as ACTIVE, LOW_USAGE, NEVER_USED, or ORPHAN."""
    audit_report: Dict[str, Any] = {}
    for s_path in scripts:
        s_name = s_path.name
        s_data = results.get(s_name, {})
        invocations = s_data.get("invocations", 0)
        in_docs = check_skill_references(skill_dir, s_name)

        if invocations >= 5:
            status = "ACTIVE"
            recommendation = "Keep (frequently invoked in agent workflows)"
        elif invocations > 0:
            status = "LOW_USAGE"
            recommendation = "Consider consolidating into a composite script to reduce tool round-trips"
        elif in_docs:
            status = "NEVER_USED"
            recommendation = "Documented but never invoked; evaluate utility or consider removal"
        else:
            status = "ORPHAN"
            recommendation = "Undocumented and never invoked; strong candidate for removal (dead code)"

        audit_report[s_name] = {
            "path": str(s_path.relative_to(skill_dir)),
            "invocations": invocations,
            "sessions": s_data.get("sessions", 0),
            "in_documentation": in_docs,
            "status": status,
            "last_seen": s_data.get("last_seen"),
            "recommendation": recommendation,
            "samples": s_data.get("samples", []),
        }
    return audit_report


def audit_skill_scripts(
    skill_dir: Path,
    sessions: int = 200,
    scan_all: bool = False,
) -> Dict[str, Any]:
    """Audit empirical usage of skill's bundled scripts across conversations."""
    skill_dir = skill_dir.resolve()
    scripts = get_bundled_scripts(skill_dir)
    if not scripts:
        return {
            "skill": skill_dir.name,
            "scripts_count": 0,
            "scanned_sessions": 0,
            "scripts": {},
            "verdict": "NO_SCRIPTS",
        }

    data = _query_search_tools([s.name for s in scripts], sessions=sessions, scan_all=scan_all)
    return {
        "skill": skill_dir.name,
        "skill_path": str(skill_dir),
        "scripts_count": len(scripts),
        "scanned_sessions": data.get("scanned_sessions", sessions),
        "matched_sessions": data.get("matched_sessions", 0),
        "scripts": _classify_scripts(skill_dir, scripts, data.get("results", {})),
    }


def audit_multiple_skills(
    skill_dirs: List[Path],
    sessions: int = 200,
    scan_all: bool = False,
) -> Dict[str, Any]:
    """Audit empirical usage of multiple skills' bundled scripts in a single batch query."""
    skill_dirs = [d.resolve() for d in skill_dirs]
    per_skill = {sd: get_bundled_scripts(sd) for sd in skill_dirs}
    all_script_names = sorted({s.name for scripts in per_skill.values() for s in scripts})

    if not all_script_names:
        reports = {
            sd.name: {
                "skill": sd.name,
                "skill_path": str(sd),
                "scripts_count": 0,
                "scanned_sessions": 0,
                "matched_sessions": 0,
                "scripts": {},
                "verdict": "NO_SCRIPTS",
            }
            for sd in skill_dirs
        }
        return {"skills": reports, "total_skills": len(skill_dirs), "total_scripts": 0}

    data = _query_search_tools(all_script_names, sessions=sessions, scan_all=scan_all)
    results = data.get("results", {})
    reports = {
        sd.name: {
            "skill": sd.name,
            "skill_path": str(sd),
            "scripts_count": len(scripts),
            "scanned_sessions": data.get("scanned_sessions", sessions),
            "matched_sessions": data.get("matched_sessions", 0),
            "scripts": _classify_scripts(sd, scripts, results),
        }
        for sd, scripts in per_skill.items()
    }
    return {
        "skills": reports,
        "total_skills": len(skill_dirs),
        "total_scripts": sum(len(s) for s in per_skill.values()),
        "scanned_sessions": data.get("scanned_sessions", sessions),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit empirical usage of skill bundled scripts across conversations.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("skill_dirs", type=Path, nargs="+", help="Path(s) to skill director(y/ies)")
    parser.add_argument("--sessions", type=int, default=200, help="Number of recent sessions to scan (default: 200)")
    parser.add_argument("--all", action="store_true", help="Scan all available conversation sessions")
    parser.add_argument("--json", action="store_true", help="Output results in structured JSON")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if NEVER_USED or ORPHAN scripts exist")

    args = parser.parse_args()

    for d in args.skill_dirs:
        if not d.is_dir():
            print(f"Error: '{d}' is not a directory.", file=sys.stderr)
            return 1

    try:
        if len(args.skill_dirs) == 1:
            report = audit_skill_scripts(args.skill_dirs[0], sessions=args.sessions, scan_all=args.all)
            multi = False
        else:
            report = audit_multiple_skills(args.skill_dirs, sessions=args.sessions, scan_all=args.all)
            multi = True
    except Exception as e:
        print(f"Error during script audit: {e}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2))
        if args.strict:
            if multi:
                has_obsolete = any(
                    item["status"] in ("NEVER_USED", "ORPHAN")
                    for s_rep in report.get("skills", {}).values()
                    for item in s_rep.get("scripts", {}).values()
                )
            else:
                has_obsolete = any(
                    item["status"] in ("NEVER_USED", "ORPHAN")
                    for item in report.get("scripts", {}).values()
                )
            return 1 if has_obsolete else 0
        return 0

    skills_to_show = report.get("skills", {report.get("skill"): report}) if multi else {report.get("skill"): report}
    any_obsolete = False

    for s_name, s_rep in skills_to_show.items():
        print(f"# Bundled Script Usage Audit: `{s_name}`")
        print(f"- **Scanned Sessions:** {s_rep['scanned_sessions']} | **Bundled Scripts:** {s_rep['scripts_count']}\n")

        if not s_rep.get("scripts"):
            print("No bundled scripts found in skill.\n")
            continue

        print("| Script | Invocations | Sessions | Documented | Status | Recommendation |")
        print("|---|---:|---:|:---:|---|---|")

        for s_script, data in s_rep["scripts"].items():
            doc_icon = "Yes" if data["in_documentation"] else "No"
            status = data["status"]
            if status in ("NEVER_USED", "ORPHAN"):
                any_obsolete = True
                badge = f"❌ {status}"
            elif status == "LOW_USAGE":
                badge = f"⚠️ {status}"
            else:
                badge = f"✅ {status}"

            print(f"| `{s_script}` | {data['invocations']} | {data['sessions']} | {doc_icon} | {badge} | {data['recommendation']} |")
        print()

    if any_obsolete:
        print("> [!WARNING] Unused or orphan scripts detected. Review for potential removal or consolidation.")

    if args.strict and any_obsolete:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

