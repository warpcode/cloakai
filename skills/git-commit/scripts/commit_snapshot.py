#!/usr/bin/env python3
"""Read-only git pre-commit snapshot gatherer.

Collects repository state, branch/upstream metadata, in-progress operations,
author/signing configuration, active hooks, staged/unstaged/untracked/unmerged
files, partial-staging overlap, sensitive filenames, redacted artifact hits,
whitespace issues, risk flags, and explicit retrieval gaps in a single call.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SENSITIVE_EXACT_NAMES = {
    ".env",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "credentials.json",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_rsa",
}
SENSITIVE_SAFE_SUFFIXES = (".example", ".sample", ".template", ".dist")
SENSITIVE_EXTENSIONS = (".pem", ".key", ".p12", ".pfx", ".kdbx", ".keystore")

ARTIFACT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("conflict_marker", re.compile(r"^(?:<{7}|>{7}|={7})(?:\s|$)")),
    (
        "private_key",
        re.compile(r"-----BEGIN (?:RSA |DSA |EC |OPENSSH |PGP )?PRIVATE KEY-----"),
    ),
    (
        "secret",
        re.compile(
            r"(?i)(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
            r"sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,})"
        ),
    ),
    (
        "env_assignment",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret|token|password|passwd)\b\s*[:=]\s*['\"]?[^\s'\"]{8,}"
        ),
    ),
    (
        "debug_statement",
        re.compile(
            r"(?:\bdebugger\s*;|\bbreakpoint\s*\(\s*\)|\bpdb\.set_trace\s*\(\s*\)|"
            r"\bconsole\.log\s*\(|\bbinding\.pry\b)"
        ),
    ),
)

IN_PROGRESS_MARKERS: tuple[tuple[str, str], ...] = (
    ("merge", "MERGE_HEAD"),
    ("cherry-pick", "CHERRY_PICK_HEAD"),
    ("revert", "REVERT_HEAD"),
    ("bisect", "BISECT_LOG"),
    ("rebase-merge", "rebase-merge"),
    ("rebase-apply", "rebase-apply"),
)

DEFAULT_MAX_FILE_BYTES = 1_048_576
DEFAULT_MAX_DIFF_LINES = 2_000


def run_git(
    repo_dir: Path,
    args: list[str],
    *,
    check: bool = False,
) -> subprocess.CompletedProcess[bytes]:
    cmd = ["git", "-c", "core.quotepath=false", "-C", str(repo_dir), *args]
    return subprocess.run(cmd, capture_output=True, check=check)


def decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace").strip()


def is_sensitive_path(rel_path: str) -> bool:
    name = os.path.basename(rel_path).lower()
    if name in SENSITIVE_EXACT_NAMES:
        return True
    if name.startswith(".env.") and not name.endswith(SENSITIVE_SAFE_SUFFIXES):
        return True
    return name.endswith(SENSITIVE_EXTENSIONS)


def get_config_value(repo_dir: Path, key: str) -> str | None:
    proc = run_git(repo_dir, ["config", "--get", key])
    if proc.returncode != 0:
        return None
    val = decode(proc.stdout)
    return val if val else None


def detect_in_progress_ops(git_dir: Path) -> list[str]:
    ops: list[str] = []
    for name, marker in IN_PROGRESS_MARKERS:
        marker_path = git_dir / marker
        if marker_path.exists():
            if name == "rebase-apply" and (marker_path / "applying").exists():
                ops.append("am")
            else:
                ops.append(name)
    return ops


def detect_default_branch(repo_dir: Path, gaps: list[str]) -> str | None:
    proc = run_git(repo_dir, ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
    if proc.returncode == 0:
        ref = decode(proc.stdout)
        return ref.removeprefix("origin/")
    for candidate in ("main", "master"):
        if run_git(repo_dir, ["show-ref", "--verify", "--quiet", f"refs/heads/{candidate}"]).returncode == 0:
            gaps.append(
                f"origin/HEAD is unset; inferred default branch '{candidate}' from local refs"
            )
            return candidate
    gaps.append("Could not determine repository default branch (origin/HEAD unset)")
    return None


def get_head_info(repo_dir: Path, gaps: list[str]) -> tuple[dict[str, Any], bool]:
    rev_proc = run_git(repo_dir, ["rev-parse", "HEAD"])
    has_head = rev_proc.returncode == 0
    sha = decode(rev_proc.stdout) if has_head else None
    short_sha = sha[:7] if sha else None

    branch_proc = run_git(repo_dir, ["symbolic-ref", "--short", "-q", "HEAD"])
    detached = has_head and branch_proc.returncode != 0
    branch = decode(branch_proc.stdout) if branch_proc.returncode == 0 else None

    default_branch = detect_default_branch(repo_dir, gaps)
    on_default = bool(branch and default_branch and branch == default_branch)

    upstream: str | None = None
    ahead: int | None = None
    behind: int | None = None
    if has_head and branch:
        up_proc = run_git(
            repo_dir,
            ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
        )
        if up_proc.returncode == 0:
            upstream = decode(up_proc.stdout)
            counts_proc = run_git(
                repo_dir,
                ["rev-list", "--left-right", "--count", "HEAD...@{upstream}"],
            )
            if counts_proc.returncode == 0:
                parts = decode(counts_proc.stdout).split()
                if len(parts) == 2:
                    ahead, behind = int(parts[0]), int(parts[1])
            else:
                gaps.append(f"Could not compute ahead/behind counts against {upstream}")
        else:
            gaps.append(f"Branch '{branch}' has no configured upstream tracking ref")

    return (
        {
            "sha": sha,
            "short_sha": short_sha,
            "detached": detached,
            "branch": branch,
            "default_branch": default_branch,
            "on_default_branch": on_default,
            "upstream": upstream,
            "ahead": ahead,
            "behind": behind,
        },
        not has_head,
    )


def get_author_info(repo_dir: Path, gaps: list[str]) -> dict[str, Any]:
    name = get_config_value(repo_dir, "user.name")
    email = get_config_value(repo_dir, "user.email")
    gpg_sign = get_config_value(repo_dir, "commit.gpgsign")
    gpg_key = get_config_value(repo_dir, "user.signingkey")
    if not name or not email:
        missing = []
        if not name:
            missing.append("user.name")
        if not email:
            missing.append("user.email")
        gaps.append(f"Git author config missing: {', '.join(missing)}")
    gpg_enabled = (gpg_sign or "").lower() == "true"
    if gpg_enabled and not gpg_key:
        gaps.append("commit.gpgsign is true but user.signingkey is unset (signing may fail)")
    return {
        "name_set": bool(name),
        "email_set": bool(email),
        "name": name,
        "email": email,
        "gpg_sign_configured": gpg_enabled,
        "gpg_key_set": bool(gpg_key),
    }


def get_hooks_info(repo_dir: Path, git_dir: Path, gaps: list[str]) -> dict[str, Any]:
    hooks_path_cfg = get_config_value(repo_dir, "core.hooksPath")
    if hooks_path_cfg:
        raw = Path(hooks_path_cfg)
        hooks_dir = raw if raw.is_absolute() else (repo_dir / raw)
    else:
        hooks_dir = git_dir / "hooks"

    active_hooks: list[str] = []
    if hooks_dir.is_dir():
        try:
            for entry in sorted(hooks_dir.iterdir()):
                if entry.name.endswith(".sample") or not entry.is_file():
                    continue
                try:
                    if os.access(entry, os.X_OK):
                        active_hooks.append(entry.name)
                except OSError:
                    gaps.append(f"Could not inspect hook permissions: {entry.name}")
        except OSError as exc:
            gaps.append(f"Could not list hooks directory '{hooks_dir}': {exc}")
    elif hooks_path_cfg:
        gaps.append(f"Configured core.hooksPath does not exist: {hooks_path_cfg}")

    pre_commit_cfg = any(
        (repo_dir / name).is_file()
        for name in (".pre-commit-config.yaml", ".pre-commit-config.yml")
    )
    return {
        "hooks_path": str(hooks_dir),
        "active_hooks": active_hooks,
        "pre_commit_config_present": pre_commit_cfg,
    }


def parse_numstat(repo_dir: Path, cached: bool, gaps: list[str]) -> dict[str, dict[str, Any]]:
    args = ["diff", "--numstat", "-z"]
    if cached:
        args.insert(1, "--cached")
    proc = run_git(repo_dir, args)
    if proc.returncode != 0:
        scope = "staged" if cached else "unstaged"
        gaps.append(f"git diff --numstat failed for {scope} changes")
        return {}
    tokens = proc.stdout.split(b"\x00")
    stats: dict[str, dict[str, Any]] = {}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if not tok:
            i += 1
            continue
        decoded = tok.decode("utf-8", errors="replace")
        parts = decoded.split("\t", 2)
        if len(parts) != 3:
            i += 1
            continue
        add_s, del_s, path = parts
        if path == "" and i + 2 < len(tokens):
            # Rename record: "add\tdel\t\0old\0new\0"
            path = tokens[i + 2].decode("utf-8", errors="replace")
            i += 3
        else:
            i += 1
        binary = add_s == "-" or del_s == "-"
        stats[path] = {
            "binary": binary,
            "additions": None if binary else int(add_s),
            "deletions": None if binary else int(del_s),
        }
    return stats


def file_meta(repo_dir: Path, rel_path: str, max_file_bytes: int, gaps: list[str]) -> dict[str, Any]:
    full = repo_dir / rel_path
    try:
        st = full.lstat()
    except FileNotFoundError:
        return {"size_bytes": None, "large": False, "symlink": False}
    except OSError as exc:
        gaps.append(f"Could not stat '{rel_path}': {exc}")
        return {"size_bytes": None, "large": False, "symlink": False}
    is_link = stat.S_ISLNK(st.st_mode)
    size = st.st_size if (stat.S_ISREG(st.st_mode) or is_link) else None
    large = bool(size is not None and not is_link and size > max_file_bytes)
    return {"size_bytes": size, "large": large, "symlink": is_link}


def is_probably_binary(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            chunk = fh.read(8192)
        return b"\x00" in chunk
    except OSError:
        return False


def parse_status(
    repo_dir: Path,
    max_file_bytes: int,
    gaps: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    proc = run_git(repo_dir, ["status", "--porcelain=v2", "-z", "-uall"])
    if proc.returncode != 0:
        raise RuntimeError(f"git status failed: {decode(proc.stderr)}")

    staged_stats = parse_numstat(repo_dir, cached=True, gaps=gaps)
    unstaged_stats = parse_numstat(repo_dir, cached=False, gaps=gaps)

    staged: list[dict[str, Any]] = []
    unstaged: list[dict[str, Any]] = []
    untracked: list[dict[str, Any]] = []
    unmerged: list[dict[str, Any]] = []

    tokens = proc.stdout.split(b"\x00")
    i = 0
    while i < len(tokens):
        raw = tokens[i]
        i += 1
        if not raw:
            continue
        line = raw.decode("utf-8", errors="replace")
        tag = line[:2]
        if tag == "1 ":
            parts = line.split(" ", 8)
            if len(parts) < 9:
                continue
            _, xy, sub, m_head, m_index, m_work, _, _, path = parts
            orig_path = None
        elif tag == "2 ":
            parts = line.split(" ", 9)
            if len(parts) < 10:
                continue
            _, xy, sub, m_head, m_index, m_work, _, _, _, path = parts
            orig_path = tokens[i].decode("utf-8", errors="replace") if i < len(tokens) else None
            i += 1
        elif tag == "u ":
            parts = line.split(" ", 10)
            if len(parts) >= 11:
                unmerged.append({"path": parts[10], "status": parts[1]})
            continue
        elif tag == "? ":
            path = line[2:]
            meta = file_meta(repo_dir, path, max_file_bytes, gaps)
            binary = (
                False
                if meta["symlink"]
                else (
                    is_probably_binary(repo_dir / path)
                    if meta["size_bytes"] is not None
                    else False
                )
            )
            untracked.append(
                {
                    "path": path,
                    "symlink": meta["symlink"],
                    "size_bytes": meta["size_bytes"],
                    "large": meta["large"],
                    "binary": binary,
                    "sensitive_name": is_sensitive_path(path),
                }
            )
            continue
        else:
            continue

        x, y = xy[0], xy[1]
        is_sub = sub.startswith("S")
        meta = file_meta(repo_dir, path, max_file_bytes, gaps)

        if x != ".":
            ns = staged_stats.get(path, {"binary": False, "additions": None, "deletions": None})
            mode_change = m_head != "000000" and m_index != "000000" and m_head != m_index
            is_symlink = m_index == "120000" or meta["symlink"]
            staged.append(
                {
                    "path": path,
                    "orig_path": orig_path,
                    "status": x,
                    "binary": ns["binary"],
                    "additions": ns["additions"],
                    "deletions": ns["deletions"],
                    "mode_change": mode_change,
                    "symlink": is_symlink,
                    "submodule": is_sub or m_index == "160000",
                    "size_bytes": meta["size_bytes"],
                    "large": meta["large"],
                    "sensitive_name": is_sensitive_path(path),
                }
            )
        if y != ".":
            ns = unstaged_stats.get(path, {"binary": False, "additions": None, "deletions": None})
            mode_change = m_index != "000000" and m_work != "000000" and m_index != m_work
            is_symlink = m_work == "120000" or meta["symlink"]
            unstaged.append(
                {
                    "path": path,
                    "orig_path": None,
                    "status": y,
                    "binary": ns["binary"],
                    "additions": ns["additions"],
                    "deletions": ns["deletions"],
                    "mode_change": mode_change,
                    "symlink": is_symlink,
                    "submodule": is_sub or m_work == "160000",
                    "size_bytes": meta["size_bytes"],
                    "large": meta["large"],
                    "sensitive_name": is_sensitive_path(path),
                }
            )

    return staged, unstaged, untracked, unmerged


def redact_snippet(line: str, kind: str) -> str:
    stripped = line.strip()
    if kind in ("secret", "private_key", "env_assignment"):
        if "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            return f"{key}=<REDACTED>"
        if ":" in stripped and kind == "env_assignment":
            key = stripped.split(":", 1)[0].strip()
            return f"{key}: <REDACTED>"
        return f"<{kind.upper()}_REDACTED>"
    return stripped[:120]


def scan_diff_artifacts(
    repo_dir: Path,
    *,
    cached: bool,
    max_diff_lines: int,
    gaps: list[str],
) -> list[dict[str, Any]]:
    scope = "staged" if cached else "unstaged"
    args = ["diff", "-U0", "--no-color", "--no-ext-diff"]
    if cached:
        args.insert(1, "--cached")
    proc = run_git(repo_dir, args)
    if proc.returncode != 0:
        gaps.append(f"Artifact scan failed for {scope} diff")
        return []

    hits: list[dict[str, Any]] = []
    cur_path: str | None = None
    cur_line = 0
    lines_seen_for_file = 0
    truncated_files: set[str] = set()
    hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

    for raw in proc.stdout.splitlines():
        line = raw.decode("utf-8", errors="replace")
        if line.startswith("+++ "):
            target = line[4:]
            cur_path = None if target == "/dev/null" else target.removeprefix("b/")
            cur_line = 0
            lines_seen_for_file = 0
            continue
        if line.startswith("@@ "):
            m = hunk_re.match(line)
            if m:
                cur_line = int(m.group(1))
            continue
        if not cur_path or line.startswith("--- ") or line.startswith("diff --git "):
            continue
        if line.startswith("+"):
            lines_seen_for_file += 1
            if lines_seen_for_file > max_diff_lines:
                if cur_path not in truncated_files:
                    truncated_files.add(cur_path)
                    gaps.append(
                        f"Artifact scan truncated for {scope} '{cur_path}' at {max_diff_lines} added lines"
                    )
                cur_line += 1
                continue
            content = line[1:]
            for kind, pat in ARTIFACT_PATTERNS:
                if pat.search(content):
                    hits.append(
                        {
                            "scope": scope,
                            "path": cur_path,
                            "line": cur_line,
                            "kind": kind,
                            "snippet": redact_snippet(content, kind),
                        }
                    )
                    break
            cur_line += 1
    return hits


def scan_whitespace(repo_dir: Path, *, cached: bool, gaps: list[str]) -> list[str]:
    scope = "staged" if cached else "unstaged"
    args = ["diff", "--check", "--no-color", "--no-ext-diff"]
    if cached:
        args.insert(1, "--cached")
    proc = run_git(repo_dir, args)
    if proc.returncode == 0:
        return []
    if proc.returncode == 2:
        return [
            f"[{scope}] {ln.decode('utf-8', errors='replace')}"
            for ln in proc.stdout.splitlines()
            if ln.strip()
        ][:50]
    gaps.append(f"git diff --check failed unexpectedly for {scope} changes")
    return []


def build_snapshot(
    repo_dir: Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_diff_lines: int = DEFAULT_MAX_DIFF_LINES,
) -> dict[str, Any]:
    gaps: list[str] = []
    root_proc = run_git(repo_dir, ["rev-parse", "--show-toplevel"])
    if root_proc.returncode != 0:
        raise RuntimeError(f"Not a git repository: {repo_dir}")
    root = Path(decode(root_proc.stdout))

    git_dir_proc = run_git(root, ["rev-parse", "--git-dir"])
    if git_dir_proc.returncode != 0:
        raise RuntimeError(f"Could not resolve .git dir for {root}")
    raw_git_dir = decode(git_dir_proc.stdout)
    git_dir = Path(raw_git_dir) if Path(raw_git_dir).is_absolute() else (root / raw_git_dir)

    bare_proc = run_git(root, ["rev-parse", "--is-bare-repository"])
    is_bare = decode(bare_proc.stdout) == "true"

    head, is_initial = get_head_info(root, gaps)
    in_progress_ops = detect_in_progress_ops(git_dir)
    author = get_author_info(root, gaps)
    hooks = get_hooks_info(root, git_dir, gaps)
    staged, unstaged, untracked, unmerged = parse_status(root, max_file_bytes, gaps)

    staged_paths = {item["path"] for item in staged}
    unstaged_paths = {item["path"] for item in unstaged}
    partially_staged = sorted(staged_paths & unstaged_paths)

    sensitive_files = sorted(
        {
            item["path"]
            for bucket in (staged, unstaged, untracked)
            for item in bucket
            if item.get("sensitive_name")
        }
    )

    artifact_hits = scan_diff_artifacts(
        root, cached=True, max_diff_lines=max_diff_lines, gaps=gaps
    ) + scan_diff_artifacts(
        root, cached=False, max_diff_lines=max_diff_lines, gaps=gaps
    )
    whitespace_issues = scan_whitespace(root, cached=True, gaps=gaps) + scan_whitespace(
        root, cached=False, gaps=gaps
    )

    has_large = any(
        item.get("large") for bucket in (staged, unstaged, untracked) for item in bucket
    )
    has_deleted = any(
        item.get("status") == "D" for bucket in (staged, unstaged) for item in bucket
    )

    risk_flags: list[str] = []
    if in_progress_ops:
        risk_flags.append("in_progress_op")
    if unmerged:
        risk_flags.append("unmerged_conflicts")
    if head["detached"]:
        risk_flags.append("detached_head")
    if head["on_default_branch"]:
        risk_flags.append("on_default_branch")
    if not author["name_set"] or not author["email_set"]:
        risk_flags.append("missing_author_identity")
    if head["behind"] is not None and head["behind"] > 0:
        risk_flags.append("behind_upstream")
    if staged and unstaged:
        risk_flags.append("mixed_staged_and_unstaged")
    if partially_staged:
        risk_flags.append("partially_staged_files")
    if untracked:
        risk_flags.append("untracked_files_present")
    if sensitive_files:
        risk_flags.append("sensitive_files_detected")
    if has_large:
        risk_flags.append("large_files_detected")
    if artifact_hits:
        risk_flags.append("artifact_hits_detected")
    if whitespace_issues:
        risk_flags.append("whitespace_errors_detected")
    if has_deleted:
        risk_flags.append("deleted_files_present")
    if hooks["active_hooks"] or hooks["pre_commit_config_present"]:
        risk_flags.append("hooks_active")

    summary = {
        "staged_count": len(staged),
        "unstaged_count": len(unstaged),
        "untracked_count": len(untracked),
        "unmerged_count": len(unmerged),
        "staged_additions": sum(x["additions"] or 0 for x in staged),
        "staged_deletions": sum(x["deletions"] or 0 for x in staged),
        "unstaged_additions": sum(x["additions"] or 0 for x in unstaged),
        "unstaged_deletions": sum(x["deletions"] or 0 for x in unstaged),
        "partially_staged_count": len(partially_staged),
        "artifact_hit_count": len(artifact_hits),
        "whitespace_issue_count": len(whitespace_issues),
        "clean": not (staged or unstaged or untracked or unmerged),
    }

    return {
        "repo": {
            "root": str(root),
            "git_dir": str(git_dir),
            "is_bare": is_bare,
            "is_initial_commit": is_initial,
        },
        "head": head,
        "in_progress_ops": in_progress_ops,
        "author": author,
        "hooks": hooks,
        "summary": summary,
        "files": {
            "staged": staged,
            "unstaged": unstaged,
            "untracked": untracked,
            "unmerged": unmerged,
        },
        "partially_staged_paths": partially_staged,
        "sensitive_files": sensitive_files,
        "artifact_hits": artifact_hits,
        "whitespace_issues": whitespace_issues,
        "risk_flags": risk_flags,
        "gaps": gaps,
    }


def format_markdown(snapshot: dict[str, Any]) -> str:
    head = snapshot["head"]
    summary = snapshot["summary"]
    lines = [
        "# Pre-Commit Snapshot",
        "",
        f"- **Repo**: `{snapshot['repo']['root']}`",
        f"- **Branch**: `{head['branch'] or 'DETACHED'}`"
        f" (HEAD `{head['short_sha'] or 'NONE'}`, default `{head['default_branch'] or 'unknown'}`)",
        f"- **Upstream**: `{head['upstream'] or 'none'}`"
        + (
            f" (ahead {head['ahead']}, behind {head['behind']})"
            if head["ahead"] is not None
            else ""
        ),
        f"- **Counts**: staged={summary['staged_count']}, unstaged={summary['unstaged_count']}, "
        f"untracked={summary['untracked_count']}, unmerged={summary['unmerged_count']}",
        f"- **Risk flags**: {', '.join(snapshot['risk_flags']) if snapshot['risk_flags'] else 'none'}",
    ]
    if snapshot["in_progress_ops"]:
        lines.append(f"- **In-progress ops**: {', '.join(snapshot['in_progress_ops'])}")
    if snapshot["partially_staged_paths"]:
        lines.append(
            f"- **Partially staged**: {', '.join(snapshot['partially_staged_paths'])}"
        )
    if snapshot["sensitive_files"]:
        lines.append(f"- **Sensitive files**: {', '.join(snapshot['sensitive_files'])}")
    if snapshot["artifact_hits"]:
        lines.extend(["", "## Artifact Hits (redacted)", ""])
        for hit in snapshot["artifact_hits"]:
            lines.append(
                f"- [{hit['scope']}] `{hit['path']}:{hit['line']}` ({hit['kind']}): `{hit['snippet']}`"
            )
    if snapshot["whitespace_issues"]:
        lines.extend(["", "## Whitespace Issues", ""])
        for issue in snapshot["whitespace_issues"]:
            lines.append(f"- {issue}")
    if snapshot["gaps"]:
        lines.extend(["", "## Gaps", ""])
        for gap in snapshot["gaps"]:
            lines.append(f"- {gap}")
    return "\n".join(lines) + "\n"


def self_test() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test User"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)

        tracked = repo / "app.py"
        tracked.write_text("line1\nline2\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "app.py"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-m", "init"], check=True, capture_output=True)

        # Partially staged file + debug leftover + whitespace issue + secret assignment
        tracked.write_text("line1\nline2\nconsole.log('hi')   \n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "app.py"], check=True)
        tracked.write_text(
            "line1\nline2\nconsole.log('hi')   \napi_key = \"supersecretvalue123\"\n",
            encoding="utf-8",
        )
        # Sensitive untracked file + safe example file
        (repo / ".env").write_text("TOKEN=123456789\n", encoding="utf-8")
        (repo / ".env.example").write_text("TOKEN=placeholder\n", encoding="utf-8")

        snap = build_snapshot(repo)
        assert snap["head"]["branch"] == "main"
        assert snap["partially_staged_paths"] == ["app.py"]
        assert ".env" in snap["sensitive_files"]
        assert ".env.example" not in snap["sensitive_files"]
        assert "partially_staged_files" in snap["risk_flags"]
        assert "sensitive_files_detected" in snap["risk_flags"]
        assert "artifact_hits_detected" in snap["risk_flags"]
        assert "whitespace_errors_detected" in snap["risk_flags"]
        kinds = {h["kind"] for h in snap["artifact_hits"]}
        assert "debug_statement" in kinds
        assert "env_assignment" in kinds
        serialized = json.dumps(snap)
        assert "supersecretvalue123" not in serialized
        md = format_markdown(snap)
        assert "# Pre-Commit Snapshot" in md
    print("self-test: PASS")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect a read-only pre-commit snapshot (state, files, risk flags, and gaps)."
    )
    parser.add_argument("--repo-dir", default=".", help="Path inside target git repo (default: .)")
    parser.add_argument(
        "--max-file-bytes",
        type=int,
        default=DEFAULT_MAX_FILE_BYTES,
        help=f"Threshold in bytes for large-file warning (default: {DEFAULT_MAX_FILE_BYTES})",
    )
    parser.add_argument(
        "--max-diff-lines",
        type=int,
        default=DEFAULT_MAX_DIFF_LINES,
        help=f"Max added lines scanned per file for artifacts (default: {DEFAULT_MAX_DIFF_LINES})",
    )
    output_group = parser.add_mutually_exclusive_group()
    output_group.add_argument("--json", action="store_true", help="Emit JSON output (default)")
    output_group.add_argument("--markdown", action="store_true", help="Emit compact Markdown summary")
    parser.add_argument("--self-test", action="store_true", help="Run built-in self-test and exit")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if args.max_file_bytes < 1 or args.max_diff_lines < 1:
        print("Error: thresholds must be positive integers", file=sys.stderr)
        return 1
    try:
        snapshot = build_snapshot(
            Path(args.repo_dir),
            max_file_bytes=args.max_file_bytes,
            max_diff_lines=args.max_diff_lines,
        )
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.markdown:
        sys.stdout.write(format_markdown(snapshot))
    else:
        sys.stdout.write(json.dumps(snapshot, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
