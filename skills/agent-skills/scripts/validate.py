#!/usr/bin/env python3
"""
validate.py

Purpose: validate agent skill packages (folders containing SKILL.md)
against the key rules documented in ../SKILL.md:

  - SKILL.md exists; frontmatter delimited by '---' and parses as YAML
  - frontmatter `name`: present, lowercase hyphen-separated,
    matches the folder name exactly
  - frontmatter `description`: present, <=200 chars recommended (WARN >200,
    FAIL >1024 platform cap), states when to use the skill
  - body <=500 lines (progressive-disclosure budget)
  - every referenced resource path (references/, workflows/, templates/,
    scripts/, assets/) exists relative to the skill folder; fenced code blocks
    are ignored so illustrative examples do not false-positive
  - bundled scripts compile: *.py -> py_compile.compile (in-process),
    *.sh -> bash -n, *.zsh -> zsh -n
  - workflow scriptability: SKILL.md does not hand-roll loops and does not
    document long command chains the agent must execute one call at a time
    (WARN only - prose guidance to bundle workflows into scripts)
  - evals/evals.json validity: schema, positive/negative triggers, assertions,
    and 100% workflows/*.md coverage (WARN if missing/legacy unless --strict-evals)
  - bundled script usage: empirical conversation usage check via search_tools.py
    identifying active, low usage, and obsolete scripts (--audit-script-usage,
    default 200 sessions)

YAML parsing uses PyYAML when installed; otherwise falls back to a
minimal parser covering the flat key/value + block-scalar subset that
skill frontmatter actually uses.

Usage:
    ./validate.py <skill-dir> [<skill-dir> ...]
    ./validate.py --audit-script-usage [--sessions 200] <skill-dir>
    ./validate.py --self-test

Each check prints "<check> : PASS|FAIL|WARN"; exit status is 1 if any
check fails.
"""

import argparse
import json
import os
import py_compile
import re
import subprocess
import shutil
import sys
import tempfile
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
try:
    from audit_bundled_scripts import audit_skill_scripts, get_bundled_scripts
except Exception:
    audit_skill_scripts = None
    get_bundled_scripts = None

WARN_DESC_CHARS = 200
MAX_DESC_CHARS = 1024
MAX_BODY_LINES = 500

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TRIGGER_RE = re.compile(r"\buse (this skill )?when\b|\btriggers?\b", re.I)

# Scriptability heuristics. These detect the *narration-only* workflow defect:
# a SKILL.md that documents a multi-step command chain for the agent to run one
# invocation at a time, instead of bundling it into a script. Guidance, not
# enforcement - hence WARN.
#
# Matching is line-oriented so a prohibition ("never run `python3 -c`", "use the
# bundle instead of hand-rolling the loop") is not mistaken for a prescription.
CODEISH_RE = re.compile(r"[;{}]|\bdo\b|\bdone\b|\$\(|`|\$\[")
# A shell loop needs shell structure after the keyword: an arithmetic form, a
# glob/quoted head, or a variable followed by `in`/`;`. This keeps English
# ("for the workflow", "for each PR") out of the results.
LOOP_RE = re.compile(
    r"^\s*(?:\$\(\()?\s*(?:for|while|until)\s+"
    r"(?:\(\(|\{|\$|\"|'|\[\[|\w+\s+in\s|\w+\s*;\s*do|\w+\s+in\b)"
    r"|^\s*\$\(\(\s*(?:for|while)\b"
)
INLINE_PY_RE = re.compile(r"python3?\s+-c\s+['\"]")
JQ_CHAIN_RE = re.compile(r"\|\s*(?:jq|grep|awk|sed)\b[^|]*\|\s*(?:jq|grep|awk|sed)\b")
# A documented instruction line ("1. run ...", "- execute ...") that ends in a
# shell-ish command *invoked bare* - not quoted as an inline code reference.
# Two or more of these outside a fenced block means the agent is being told to
# chain invocations. A prohibition ("no `gh`", "never run git push") or a passing
# mention in backticks is not a chain.
INSTRUCTION_CMD_RE = re.compile(
    r"^\s*(?:\d+\.|[-*])\s+[^`\n]{0,90}?"
    r"(?<![`\w])(?:gh|git|jq|curl|aws|kubectl|docker|glab|hub|ghcr)\s+[a-z][\w-]*"
)
# Prose that forbids or merely mentions the pattern rather than prescribing it.
# Split by strictness: PROHIBITION_RE is unambiguous and suppresses every
# finding; NEGATION_RE is weaker and only suppresses inline-code and chain
# findings, where a passing mention is the common false positive.
_PROHIBITION = (
    r"\b(?:never|avoid|instead\s+of|rather\s+than|anti-?pattern|forbidden"
    r"|prohibited|prohibit\w*|do\s*n[o']t|must\s+not|eliminat\w+|ban\w*"
    r"|block\w*|❌|✗|✘)\b"
)
# Unambiguous prohibition: suppresses every finding on the line.
PROHIBITION_RE = re.compile(_PROHIBITION, re.I)
# Weaker hedging ("no `gh`", "flag any use of") plus the prohibitions. Only
# suppresses inline-code and chain findings, where passing mentions dominate.
NEGATION_RE = re.compile(
    r"\b(?:no|not|cannot|only|flag|wrong|bad|❌|✗|✘)\b|" + _PROHIBITION, re.I
)
MAX_SCRIPTABILITY_CHAIN = 2
RESOURCE_RE = re.compile(
    r"(?<![\w/.])@?((?:\.\./[a-z0-9]+(?:-[a-z0-9]+)*/)?(?:references|workflows|templates|scripts|assets)/[\w][\w./-]*[.\w])"
)
SCRIPT_CHECKS = {
    ".sh": ["bash", "-n"],
    ".zsh": ["zsh", "-n"],
}

try:
    import yaml as _yaml
except ImportError:
    _yaml = None


def _scan_scalar(rest):
    """Walk a scalar string, tracking quote states and bracket/brace depths.
    Returns (cleaned_val, rest_tail). Raises ValueError if quotes or depth
    are unbalanced."""
    i = 0
    n = len(rest)
    in_quote = None
    stack = []
    end_idx = None
    is_quoted_scalar = rest.startswith('"') or rest.startswith("'")
    is_flow_collection = rest.startswith("[") or rest.startswith("{")

    while i < n:
        ch = rest[i]

        if in_quote:
            if ch == "\\" and i + 1 < n and rest[i + 1] in ('"', "'", "\\"):
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
                i += 1
                if is_quoted_scalar and end_idx is None:
                    end_idx = i
                continue
            i += 1
            continue

        if ch in ('"', "'"):
            if is_quoted_scalar or is_flow_collection:
                in_quote = ch
            i += 1
            continue

        if ch == "#" and not stack:
            # YAML 1.2 §6.6: A '#' begins a comment when preceded by whitespace or at start of unquoted scalar
            if i == 0 or rest[i - 1] in (" ", "\t"):
                if end_idx is None:
                    end_idx = i
                break

        if is_flow_collection and ch in ("[", "{"):
            stack.append(ch)
            i += 1
            continue

        if is_flow_collection and ch in ("]", "}"):
            if not stack:
                raise ValueError("unexpected closing delimiter")
            top = stack.pop()
            if (ch == "]" and top != "[") or (ch == "}" and top != "{"):
                raise ValueError("mismatched closing delimiter")
            i += 1
            if not stack and end_idx is None:
                # Top level collection ended; record candidate end_idx
                end_idx = i
            continue

        i += 1

    if in_quote:
        raise ValueError("unclosed quote")
    if stack:
        raise ValueError("unclosed bracket/brace depth")

    if end_idx is None:
        end_idx = n

    val_part = rest[:end_idx].strip()
    tail_part = rest[end_idx:].strip()

    if tail_part and not tail_part.startswith("#"):
        raise ValueError(f"invalid trailing content after delimiter: {tail_part!r}")

    return val_part, tail_part


def _parse_flat_yaml(text):
    """Minimal YAML subset parser: flat keys, quoted/plain scalars and
    > / | block scalars - enough for SKILL.md frontmatter."""
    data = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z][\w-]*): *(.*)$", line)
        if not m:
            raise ValueError(f"cannot parse frontmatter line: {line!r}")
        key, rest = m.group(1), m.group(2).strip()

        # Reject tab character anywhere in separator whitespace
        colon_idx = line.find(":")
        if colon_idx != -1 and "\t" in line[colon_idx + 1 : len(line) - len(line[colon_idx + 1 :].lstrip())]:
            raise ValueError(f"invalid tab separator after key: {line!r}")

        # Block scalar indicator: '>' or '|', an optional chomping indicator
        # ('-' strip, '+' keep) and an optional explicit indent digit. All
        # valid YAML combinations are accepted, e.g. '>-', '>+', '|2'.
        block_ind = re.match(r"^[>|]([+-]?[0-9]?)$", rest)
        if block_ind:
            chunk = []
            while i < len(lines) and (
                not lines[i].strip() or lines[i][:1] in (" ", "\t")
            ):
                chunk.append(lines[i].strip())
                i += 1
            joiner = " " if rest.startswith(">") else "\n"
            data[key] = joiner.join(c for c in chunk if c)
        else:
            if rest.startswith(">") or rest.startswith("|"):
                raise ValueError(f"invalid block scalar indicator: {line!r}")

            try:
                val, _ = _scan_scalar(rest)
            except ValueError as e:
                raise ValueError(f"invalid YAML value in line {line!r}: {e}") from e

            if (val.startswith('"') and val.endswith('"')) or (
                val.startswith("'") and val.endswith("'")
            ):
                data[key] = val[1:-1]
            else:
                data[key] = val
    return data


def parse_frontmatter(text):
    """Return the frontmatter as a dict. Raise ValueError on bad structure."""
    meta = {}
    if _yaml is not None:
        try:
            meta = _yaml.safe_load(text) or {}
        except _yaml.YAMLError as e:
            raise ValueError(f"invalid YAML: {e}") from e
        if not isinstance(meta, dict):
            raise ValueError("frontmatter is not a mapping")
    else:
        meta = _parse_flat_yaml(text)
    return meta


def split_skill_md(path):
    """Return (meta, body_lines) from a SKILL.md path."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing '---' frontmatter opener on line 1")
    try:
        close = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ValueError("frontmatter not closed with '---'")
    meta = parse_frontmatter("\n".join(lines[1:close]))
    return meta, lines[close + 1 :]


def strip_fenced_blocks(lines):
    """Drop fenced code blocks so example paths are not validated."""
    out, fence_char, fence_len = [], None, 0
    for ln in lines:
        stripped = ln.lstrip()
        m = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
        if m:
            marker, tail = m.group(1), m.group(2)
            if fence_char is None:
                if marker[0] == "`" and "`" in tail:
                    out.append(ln)
                    continue
                fence_char, fence_len = marker[0], len(marker)
                continue
            elif marker[0] == fence_char and len(marker) >= fence_len and not tail.strip():
                fence_char, fence_len = None, 0
                continue
        if fence_char is None:
            out.append(ln)
    return out


def validate_skill(skill_dir, audit_script_usage=False, sessions=200, strict_evals=False, skip_tests=False):
    """Return a list of (check, status, detail); status is PASS/FAIL/WARN."""
    results = []

    def add(check, status, detail=""):
        results.append((check, status, detail))

    skill_dir = Path(skill_dir).resolve()
    md = skill_dir / "SKILL.md"
    if not md.is_file():
        return [("skill-md-exists", "FAIL", "SKILL.md not found")]

    try:
        meta, body_lines = split_skill_md(md)
        add("frontmatter-yaml", "PASS")
    except ValueError as e:
        return [("frontmatter-yaml", "FAIL", str(e))]

    name = meta.get("name")
    folder = skill_dir.name
    if not name:
        add("name-format", "FAIL", "missing required key: name")
        add("name-matches-folder", "FAIL", "no frontmatter name to compare")
    else:
        name = str(name)
        if NAME_RE.match(name):
            add("name-format", "PASS")
        else:
            add("name-format", "FAIL", f"{name!r} is not lowercase hyphen-separated")
        if name == folder:
            add("name-matches-folder", "PASS")
        else:
            add("name-matches-folder", "FAIL", f"{name!r} != folder name {folder!r}")

    desc = meta.get("description")
    if not desc:
        add("description-length", "FAIL", "missing required key: description")
        add("description-trigger", "FAIL", "missing required key: description")
    else:
        desc = str(desc)
        if len(desc) > MAX_DESC_CHARS:
            add("description-length", "FAIL", f"{len(desc)} chars > {MAX_DESC_CHARS}")
        elif len(desc) > WARN_DESC_CHARS:
            add(
                "description-length",
                "WARN",
                f"{len(desc)} chars > {WARN_DESC_CHARS} token-efficiency budget "
                f"(keep as small as possible with single-clause 'Use when ...' <= {WARN_DESC_CHARS} chars)",
            )
        else:
            add("description-length", "PASS")
        if TRIGGER_RE.search(desc):
            add("description-trigger", "PASS")
        else:
            add("description-trigger", "FAIL",
                "does not state when to use the skill "
                "(expected phrasing like 'Use when...' / 'triggers')")

    if len(body_lines) > MAX_BODY_LINES:
        add("body-lines", "FAIL", f"{len(body_lines)} lines > {MAX_BODY_LINES}")
    else:
        add("body-lines", "PASS")

    missing = []
    seen = set()

    def _scan_resources(lines, source_label=None):
        for ln in strip_fenced_blocks(lines):
            for ref in RESOURCE_RE.findall(ln):
                ref = ref.rstrip(".")
                key = (source_label, ref)
                if key in seen:
                    continue
                seen.add(key)
                if not (skill_dir / ref).exists():
                    missing.append(f"{source_label}: {ref}" if source_label else ref)

    _scan_resources(body_lines)
    for subdir_name in ("references", "workflows", "templates"):
        subdir = skill_dir / subdir_name
        if not subdir.is_dir():
            continue
        for md_file in sorted(subdir.rglob("*.md")):
            if not md_file.is_file():
                continue
            rel_source = str(md_file.relative_to(skill_dir))
            _scan_resources(
                md_file.read_text(encoding="utf-8").splitlines(),
                source_label=rel_source,
            )

    if missing:
        add("resources-exist", "FAIL", "missing: " + ", ".join(missing))
    else:
        add("resources-exist", "PASS")

    broken = []
    pyc_dir = Path(tempfile.gettempdir()) / "skill_validate_pyc"
    pyc_dir.mkdir(exist_ok=True)

    for root, dirs, files in os.walk(skill_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            p = Path(root) / f
            if p.suffix == ".py":
                # In-process compilation for Python files avoids ~60ms subprocess overhead per file
                try:
                    cfile = pyc_dir / f"{p.stem}_{abs(hash(str(p)))}.pyc"
                    py_compile.compile(str(p), cfile=str(cfile), doraise=True)
                except py_compile.PyCompileError as e:
                    detail = str(getattr(e, "msg", e)).strip().splitlines()
                    msg = detail[-1] if detail else str(e)
                    broken.append(f"{p.relative_to(skill_dir)}: {msg}")
                except Exception as e:
                    detail = str(e).strip().splitlines()
                    msg = detail[-1] if detail else str(e)
                    broken.append(f"{p.relative_to(skill_dir)}: {msg}")
            else:
                checker = SCRIPT_CHECKS.get(p.suffix)
                if not checker:
                    continue
                proc = subprocess.run(checker + [str(p)], capture_output=True, text=True)
                if proc.returncode != 0:
                    detail = (proc.stderr or proc.stdout).strip().splitlines()
                    msg = detail[-1] if detail else "see stderr"
                    broken.append(f"{p.relative_to(skill_dir)}: {msg}")
                elif p.suffix == ".sh" and shutil.which("shellcheck"):
                    sc_proc = subprocess.run(["shellcheck", str(p)], capture_output=True, text=True)
                    if sc_proc.returncode != 0:
                        detail = (sc_proc.stderr or sc_proc.stdout).strip().splitlines()
                        msg = detail[-1] if detail else "shellcheck failed"
                        broken.append(f"{p.relative_to(skill_dir)} (shellcheck): {msg}")

    tests_dir = skill_dir / "scripts" / "tests"
    if not skip_tests and tests_dir.is_dir():
        scripts_dir = skill_dir / "scripts"
        env = os.environ.copy()
        env["PYTHONPATH"] = "."
        venv_py = scripts_dir / ".venv" / "bin" / "python"
        if (scripts_dir / "pyproject.toml").is_file() and shutil.which("uv"):
            cmd = ["uv", "run", "--locked", "python", "-m", "unittest", "discover", "-s", "tests"]
        elif (scripts_dir / "pyproject.toml").is_file() and venv_py.is_file():
            cmd = [str(venv_py), "-m", "unittest", "discover", "-s", "tests"]
        else:
            cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
        test_proc = subprocess.run(
            cmd,
            cwd=str(scripts_dir),
            env=env,
            capture_output=True,
            text=True,
        )
        if test_proc.returncode != 0:
            detail = (test_proc.stderr or test_proc.stdout).strip().splitlines()
            msg = detail[-1] if detail else "tests failed"
            broken.append(f"scripts/tests: {msg}")

    if broken:
        add("scripts-compile", "FAIL", "; ".join(broken))
    else:
        add("scripts-compile", "PASS")

    scripts_dir = skill_dir / "scripts"
    if scripts_dir.is_dir():
        runnable_scripts = [
            p.name for p in scripts_dir.glob("*")
            if p.is_file()
            and p.suffix in (".py", ".sh", ".zsh")
            and not p.name.startswith("test_")
        ]
        if runnable_scripts:
            skill_text = md.read_text(encoding="utf-8")
            unmentioned = [s for s in runnable_scripts if s not in skill_text]
            if unmentioned:
                add("orphan-scripts", "WARN", f"runnable scripts not mentioned in SKILL.md: {', '.join(unmentioned)}")
            else:
                add("orphan-scripts", "PASS")

    results.append(_check_scriptability(body_lines)[0])
    results.append(_check_evals(skill_dir, name or folder, strict_evals=strict_evals))
    if audit_script_usage:
        results.append(_check_bundled_script_usage(skill_dir, sessions=sessions))
    return results


def _check_evals(skill_dir, skill_name, strict_evals=False):
    """Validate evals/evals.json presence, schema, trigger sets, and workflow coverage."""
    evals_path = skill_dir / "evals" / "evals.json"
    legacy_path = skill_dir / "evals.json"
    wf_dir = skill_dir / "workflows"
    wf_files = sorted(
        p.relative_to(skill_dir).as_posix()
        for p in wf_dir.rglob("*.md")
        if p.is_file()
    ) if wf_dir.is_dir() else []
    wf_set = set(wf_files)

    if not evals_path.is_file():
        if legacy_path.is_file():
            status = "FAIL" if strict_evals else "WARN"
            return ("evals-valid", status, "legacy evals.json at skill root; move to evals/evals.json")
        if wf_files:
            return ("evals-valid", "FAIL", f"workflows present ({', '.join(wf_files)}) but evals/evals.json is missing")
        status = "FAIL" if strict_evals else "WARN"
        return ("evals-valid", status, "missing evals/evals.json")

    try:
        data = json.loads(evals_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return ("evals-valid", "FAIL", f"invalid evals/evals.json: {e}")

    if not isinstance(data, dict):
        return ("evals-valid", "FAIL", "evals/evals.json root must be a JSON object")
    if data.get("skill_name") != skill_name:
        return ("evals-valid", "FAIL", f"evals/evals.json skill_name {data.get('skill_name')!r} != {skill_name!r}")

    evals = data.get("evals")
    if not isinstance(evals, list) or not evals:
        return ("evals-valid", "FAIL", "evals/evals.json must contain a non-empty 'evals' list")

    warns = []
    fails = []
    if len(evals) < 3:
        msg = f"evals list has {len(evals)} case(s); expected >= 3"
        (fails if strict_evals else warns).append(msg)

    eval_wfs = set()
    seen_ids = set()
    for idx, item in enumerate(evals):
        if not isinstance(item, dict):
            fails.append(f"evals[{idx}] must be an object")
            continue
        raw_id = item.get("id")
        if not ((isinstance(raw_id, int) and not isinstance(raw_id, bool)) or (isinstance(raw_id, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]+", raw_id)))):
            fails.append(f"evals[{idx}].id {raw_id!r} must be an integer or [A-Za-z0-9_-]+ string")
        elif str(raw_id) in seen_ids:
            fails.append(f"evals[{idx}].id {raw_id!r} is duplicated")
        else:
            seen_ids.add(str(raw_id))
        for req in ("name", "prompt", "expected_output"):
            val = item.get(req)
            if not isinstance(val, str) or not val.strip():
                fails.append(f"evals[{idx}] missing non-empty {req!r}")
        assertions = item.get("assertions")
        if assertions is None or (isinstance(assertions, list) and len(assertions) == 0):
            msg = f"evals[{idx}] missing assertions"
            (fails if strict_evals else warns).append(msg)
        elif not isinstance(assertions, list) or not all(isinstance(a, str) and a.strip() for a in assertions):
            fails.append(f"evals[{idx}].assertions must be a list of non-empty strings")
        wf_ref = item.get("workflow")
        if wf_ref is not None:
            if not isinstance(wf_ref, str) or wf_ref not in wf_set:
                fails.append(f"evals[{idx}].workflow {wf_ref!r} must be a canonical path under workflows/")
            else:
                eval_wfs.add(wf_ref)
        files = item.get("files")
        if files is not None:
            if not isinstance(files, list):
                fails.append(f"evals[{idx}].files must be a list")
            else:
                for f in files:
                    if not isinstance(f, str) or not f.strip() or f.strip() in (".", "./") or Path(f).is_absolute():
                        fails.append(f"evals[{idx}].files invalid or missing path: {f!r}")
                        continue
                    resolved = (skill_dir / f).resolve()
                    if not resolved.is_relative_to(skill_dir) or resolved == skill_dir or not resolved.exists():
                        fails.append(f"evals[{idx}].files invalid or missing path: {f!r}")

    triggers = data.get("triggers")
    trig_wfs = set()
    if triggers is None:
        msg = "evals/evals.json missing 'triggers' list"
        (fails if strict_evals else warns).append(msg)
    elif not isinstance(triggers, list):
        fails.append("evals/evals.json 'triggers' must be a list")
    else:
        pos = 0
        neg = 0
        for idx, t in enumerate(triggers):
            if not isinstance(t, dict):
                fails.append(f"triggers[{idx}] must be an object")
                continue
            q = t.get("query")
            st = t.get("should_trigger")
            if not isinstance(q, str) or not q.strip():
                fails.append(f"triggers[{idx}] missing non-empty 'query'")
            if not isinstance(st, bool):
                fails.append(f"triggers[{idx}] 'should_trigger' must be boolean")
            elif st:
                pos += 1
            else:
                neg += 1
                if t.get("expected_skill") == skill_name:
                    fails.append(f"triggers[{idx}] negative query sets expected_skill to {skill_name!r}")
            ewf = t.get("expected_workflow")
            if ewf is not None:
                if not isinstance(ewf, str) or ewf not in wf_set:
                    fails.append(f"triggers[{idx}].expected_workflow {ewf!r} must be a canonical path under workflows/")
                elif st is True:
                    trig_wfs.add(ewf)
        if pos < 5 or neg < 5:
            msg = f"triggers need >= 5 positive and >= 5 negative queries (got {pos}+/{neg}-)"
            (fails if strict_evals else warns).append(msg)

    if wf_files:
        uncovered_eval = [w for w in wf_files if w not in eval_wfs]
        uncovered_trig = [w for w in wf_files if w not in trig_wfs]
        if uncovered_eval:
            fails.append(f"workflows missing from evals[].workflow: {', '.join(uncovered_eval)}")
        if uncovered_trig:
            fails.append(f"workflows missing from positive triggers[].expected_workflow: {', '.join(uncovered_trig)}")

    if fails:
        return ("evals-valid", "FAIL", "; ".join(fails))
    if warns:
        return ("evals-valid", "WARN", "; ".join(warns))
    return ("evals-valid", "PASS", "")


def _scriptability_findings(prose_lines):
    """Return scriptability findings for the prose lines of a SKILL.md.

    Each finding is a string. Fenced code is assumed already stripped.
    """
    findings = []
    chain_count = 0

    for i, line in enumerate(prose_lines, start=1):
        if not line.strip():
            continue
        # A line that forbids the pattern is guidance, not a prescription.
        prohibited = bool(PROHIBITION_RE.search(line))
        hedged = bool(NEGATION_RE.search(line))

        # Loops are matched strictly: only an explicit prohibition suppresses
        # them, because "for ... in" prose is easy to over-read.
        if not prohibited and LOOP_RE.search(line) and CODEISH_RE.search(line):
            findings.append(f"shell loop in SKILL.md (~line {i}): "
                            f"{line.strip()[:60]!r}")

        # Inline code and pipe chains are matched leniently: a passing mention
        # ("flag any use of `python3 -c`") is far more common than a real
        # prescription, so weaker hedging words suppress them too.
        if not hedged:
            if INLINE_PY_RE.search(line):
                findings.append(f"inline python3 -c in SKILL.md (~line {i}): "
                                f"{line.strip()[:60]!r}")
            if JQ_CHAIN_RE.search(line):
                findings.append(f"chained pipe filter in SKILL.md (~line {i}): "
                                f"{line.strip()[:60]!r}")

        if INSTRUCTION_CMD_RE.match(line) and not hedged:
            chain_count += 1

    if chain_count >= MAX_SCRIPTABILITY_CHAIN:
        findings.append(
            f"{chain_count} documented instruction lines each end in a command "
            "- the agent is chaining invocations. Consider a bundle script."
        )
    return findings


def _check_scriptability(body_lines):
    """Return a list holding one (check, status, detail) scriptability result.

    WARN when SKILL.md documents a workflow the agent must execute one call at a
    time, instead of bundling it into a script. Detects hand-rolled loops and
    documented command chains - the two shapes that make an agent burn hundreds
    of tool calls re-deriving a procedure it could have run once.

    Advisory by design (WARN, never FAIL): the check is heuristic, and a
    prohibition that mentions a loop in order to forbid it must not be flagged.
    """
    findings = _scriptability_findings(strip_fenced_blocks(body_lines))
    if findings:
        return [("workflow-scriptability", "WARN", "; ".join(findings))]
    return [("workflow-scriptability", "PASS", "")]


def _check_bundled_script_usage(skill_dir, sessions=200):
    """Audit empirical usage of a skill's bundled scripts in recent conversations.

    Identifies ACTIVE, LOW_USAGE, and NEVER_USED/ORPHAN scripts.
    WARN when obsolete or orphan scripts are found that should be removed or consolidated.
    """
    skill_dir = Path(skill_dir).resolve()
    if audit_skill_scripts is None or get_bundled_scripts is None:
        return ("bundled-script-usage", "WARN", "audit_bundled_scripts module unavailable")

    scripts = get_bundled_scripts(skill_dir)
    if not scripts:
        return ("bundled-script-usage", "PASS", "no bundled scripts to audit")

    try:
        report = audit_skill_scripts(skill_dir, sessions=sessions)
    except Exception as e:
        return ("bundled-script-usage", "WARN", f"audit failed: {e}")

    scripts_data = report.get("scripts", {})
    obsolete = [
        f"{name} ({d['status']})"
        for name, d in scripts_data.items()
        if d.get("status") in ("NEVER_USED", "ORPHAN")
    ]
    low_usage = [
        f"{name} ({d['invocations']} calls)"
        for name, d in scripts_data.items()
        if d.get("status") == "LOW_USAGE"
    ]
    scanned = report.get("scanned_sessions", sessions)
    if obsolete:
        detail = (
            f"scanned {scanned} sessions: {len(obsolete)} obsolete script(s) [{', '.join(obsolete)}]; "
            f"consider removal or consolidation"
        )
        return ("bundled-script-usage", "WARN", detail)
    elif low_usage:
        detail = (
            f"scanned {scanned} sessions: {len(scripts_data)} script(s) active/low-usage [{', '.join(low_usage)}]"
        )
        return ("bundled-script-usage", "PASS", detail)
    else:
        return (
            "bundled-script-usage",
            "PASS",
            f"scanned {scanned} sessions: all {len(scripts_data)} script(s) active",
        )


_IN_SELF_TEST = False


def _self_test():
    """Run scripts/tests/test_validate_skills.py as the built-in self-test."""
    global _IN_SELF_TEST
    if _IN_SELF_TEST:
        return 0
    import unittest

    tests_dir = Path(__file__).resolve().parent / "tests"
    _IN_SELF_TEST = True
    try:
        suite = unittest.TestLoader().discover(str(tests_dir), pattern="test_validate_skills.py")
        result = unittest.TextTestRunner(verbosity=0).run(suite)
    finally:
        _IN_SELF_TEST = False
    ok = result.wasSuccessful() and result.testsRun > 0
    print(f"self-test : {'PASS' if ok else 'FAIL'} ({result.testsRun} tests)")
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("skills", nargs="*", help="skill directories to validate")
    ap.add_argument(
        "--self-test", action="store_true", help="run built-in assertions and exit"
    )
    ap.add_argument(
        "--audit-script-usage",
        action="store_true",
        help="audit empirical usage of bundled scripts across conversations (default: 200 sessions)",
    )
    ap.add_argument(
        "--sessions",
        type=int,
        default=200,
        help="max recent conversation sessions to scan for script audit (default: 200)",
    )
    ap.add_argument(
        "--strict-evals",
        action="store_true",
        help="fail if evals/evals.json is missing, legacy, or lacks triggers/assertions",
    )
    ap.add_argument(
        "--skip-tests",
        action="store_true",
        help="skip executing scripts/tests/ (useful when tests already ran separately)",
    )
    ap.add_argument(
        "--json",
        action="store_true",
        help="output results as structured JSON",
    )
    args = ap.parse_args(argv)

    if args.self_test:
        return _self_test()
    if not args.skills:
        ap.error("no skill directories given")

    failed = False
    all_results = {}
    for d in args.skills:
        results = validate_skill(
            d,
            audit_script_usage=args.audit_script_usage,
            sessions=args.sessions,
            strict_evals=args.strict_evals,
            skip_tests=args.skip_tests,
        )
        ok = not any(s == "FAIL" for _, s, _ in results)
        failed |= not ok
        if args.json:
            all_results[str(d)] = {
                "ok": ok,
                "checks": [
                    {"check": check, "status": status, "detail": detail}
                    for check, status, detail in results
                ],
            }
        else:
            print(d)
            for check, status, detail in results:
                print(f"  {check} : {status}" + (f" - {detail}" if detail else ""))
            print(f"  result : {'FAIL' if not ok else 'PASS'}")

    if args.json:
        import json
        print(json.dumps({"results": all_results, "failed": failed}, indent=2))

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
