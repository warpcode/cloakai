---
name: git-commit
description: Use when auditing changes to stage, splitting commits, or checking repository state before running git commit.
user-invocable: true
disable-slash-command: false
argument-hint: "[paths... | --check-only | --split]"
---

# Git Commit

Phase-gated checklist for verifying **WHAT** to commit and **HOW** to commit before running `git commit`. Read-only until Phase 6, where staging and committing require explicit user approval.

> **Message formatting boundary**: This skill does not prescribe commit message style, subject lines, bodies, or footers itself. At Phase 5, load `git-commit-message` (or relevant repo commit-message context) yourself to draft the proposed commit message(s) rather than asking the user to write them from scratch.

## When to Use

- Use when auditing working-tree changes, deciding what to stage, checking for secrets/artifacts, or splitting commits before running `git commit`.
- Use when running `/git-commit` (including `--check-only` or `--split`).
- Do NOT use solely for Conventional Commit formatting — route to `git-commit-message`.
- Do NOT use for resolving merge, rebase, cherry-pick, or revert conflicts — route to `git-merge-conflicts`.
- Do NOT use for generic Git CLI inspection or pushing — route to `git-cli`.

## Prerequisites

- `git` CLI available in the active working tree.
- `python3` available to run `@scripts/commit_snapshot.py`.

## Core Invariants

1. **Gather before judging**: Always run `@scripts/commit_snapshot.py` first so state, diffs, risk flags, and hooks come from one consistent snapshot.
2. **Never blind-stage**: Never use `git add -A` or `git add .` when unrelated, untracked, or uninspected changes exist; stage explicit paths or hunks.
3. **Default to own changes when nothing is staged**: When `staged_count == 0`, only include changes the assistant actually made in the current session; leave pre-existing changes out unless the user explicitly asks to include them. When provenance is unclear, ask rather than guessing.
4. **Zero silent omissions**: Surface every entry in `gaps[]` (missing identity, unrun checks, skipped oversized diffs, unknown upstream) explicitly — never default gaps to passing.
5. **No hardcoded message rules**: Never embed commit message templates, types, length limits, or phrasing rules inside this skill — load `git-commit-message` (or repo context) when drafting proposed messages at Phase 5.
6. **Respect hooks and history**: Never pass `--no-verify`, `--amend` pushed commits, add AI co-author trailers, or run `git push` without explicit user approval.
7. **Gated mutations**: Never run `git commit` or discard/unstage user-staged work before Phase 5 approval.

## Gather-First Snapshot Script (`<skill-dir>/scripts/`)

Run directly with `--help` or `--self-test` without reading source code:

| Script | Invocation | Purpose | Run When | Output Schema |
|---|---|---|---|---|
| `@scripts/commit_snapshot.py` | `python3 <skill-dir>/scripts/commit_snapshot.py [--repo-dir <dir>] [--max-file-bytes <n>] [--max-diff-lines <n>] [--json \| --markdown] [--self-test]` | Collect one read-only snapshot of repo/HEAD state, in-progress operations, author & signing config, active hooks, staged/unstaged/untracked/unmerged files, partial-staging overlap, sensitive filenames, redacted artifact hits, whitespace issues, risk flags, and explicit `gaps[]` | Phase 0 before inspecting diffs or proposing what to commit, and Phase 6 to confirm post-commit state | JSON `{repo, head, in_progress_ops, author, hooks, summary, files, partially_staged_paths, sensitive_files, artifact_hits, whitespace_issues, risk_flags, gaps}` (exit `0` ok / `1` not a git repo or error) |

## Pre-Commit Workflow (Phases 0–6)

Consult `@references/safety-and-granularity.md` for splitting heuristics, staging tactics, and triage rules.

### Phase 0: Repository State & Context Gate *(HOW — safe checkout?)*

**Why**: Committing in the wrong branch state, mid-rebase, or without identity/hook awareness corrupts history or fails silently.

1. Run `python3 <skill-dir>/scripts/commit_snapshot.py --json` (or `--markdown` for a compact summary).
2. Check **hard blockers** in `in_progress_ops` and `files.unmerged`:
   - If any merge, rebase, cherry-pick, revert, bisect, `am`, or unmerged path is active, **stop** and route to `git-merge-conflicts` (`merge_state.sh`).
3. Check **branch & sync context** in `head`:
   - Flag `head.detached` (commits risk becoming orphaned).
   - Flag `head.on_default_branch` (warn before committing directly to the default branch).
   - Flag `head.behind > 0` (branch lags its upstream).
4. Check **author & hook context** in `author` and `hooks`:
   - Flag missing `author.name_set` or `author.email_set`.
   - Note `author.gpg_sign_configured`, `hooks.active_hooks`, and `hooks.pre_commit_config_present`.

**Exit Gate**: Snapshot captured; no active conflict/rebase blocker; branch, upstream, identity, and hook status noted.

### Phase 1: Change Inventory & Scope Audit *(WHAT changed?)*

**Why**: Blindly staging everything sweeps unrelated work, experiments, or scratch files into the commit.

1. Inspect `files.staged`, `files.unstaged`, `files.untracked`, and `partially_staged_paths`. If all file lists are empty, report a clean working tree and stop.
2. Inspect changed paths and scope before deciding inclusion:
   - Check `--stat` / `--name-only` first and **skip** reading or running `git diff` on any file listed in `sensitive_files` or suspected to hold credentials.
   - Use targeted `git diff --cached -- <path>` and `git diff -- <path>` for small non-sensitive text changes.
   - For large diffs, use `git-cli` `git-diff-triage.py` or `--stat` before reading hunks.
   - For untracked text files, inspect selectively (never dump large binaries or suspected secrets).
3. Classify every changed or untracked path as:
   - **Include** — belongs directly to the intended change.
   - **Separate commit** — legitimate work, distinct concern (defer to Phase 3 split plan).
   - **Leave out** — unrelated WIP, scratch/temp file, or generated artifact.
   - **Investigate** — unclear ownership, unexpected deletion, or suspicious diff.
4. Apply the **default scope rule**:
   - If `staged_count > 0`: treat the existing staged selection as intentional; ask before unstaging anything or adding extra unstaged files.
   - If `staged_count == 0`: default **only** to changes the assistant actually made in the current session. Classify pre-existing unstaged/untracked changes as **Leave out** unless the user explicitly asked to include them. If ownership is uncertain, mark the path **Investigate** and ask rather than guessing.

**Exit Gate**: Every changed and untracked path has a deliberate classification.

### Phase 2: Risk, Hygiene & Blocker Scan *(WHAT NOT to commit)*

**Why**: Catching secrets, conflict leftovers, broken artifacts, or unwanted deletions before staging prevents irreversible history leaks.

1. **Secrets & sensitive files** (`sensitive_files`, `artifact_hits` with `secret`, `private_key`, `env_assignment`): rely on the redacted snapshot only; do **not** read raw sensitive files or unredacted diffs into context, exclude real credentials, and recommend rotation if exposed.
2. **Conflict markers** (`conflict_marker`): block staging until resolved and verified.
3. **Debug leftovers** (`debug_statement`): confirm intentional logging/test code vs leftover debugging instrumentation.
4. **Large, binary, or generated files** (`large: true`, `binary: true`): confirm intentional tracked assets vs build outputs, caches, or dumps.
5. **Deleted, mode-changed, or symlinked files** (`status: D`, `mode_change: true`, `symlink: true`): confirm intentional removals, check dangling references, and verify symlink targets.
6. **Whitespace & line-ending issues** (`whitespace_issues`): flag trailing whitespace, mixed indentation, or missing final newlines where relevant.

**Exit Gate**: Every flagged item is triaged as `safe to keep`, `fix before committing`, `exclude`, or `blocker`.

### Phase 3: Atomicity & Staging Strategy *(HOW to commit)*

**Why**: Cohesive, explicit commits are easy to review, revert, and bisect; mixed commits hide bugs and break rollback.

1. **Simple vs. large batching check**:
   - **Simple set of changes**: create **one commit** — do not over-split a small, cohesive change.
   - **Large set of changes**: break down into **grouped batches of relevant changes per commit**, keeping each change with its directly related tests/callers and grouping unrelated concerns (features, fixes, refactors, formatting sweeps, docs, config, or dependencies) into separate ordered batches.
   - When `--split` is passed, explicitly evaluate and propose multi-commit batch boundaries whenever two or more separable concerns exist.
   - Order batches so each intermediate commit leaves the repository coherent where practical.
2. **Explicit staging tactics**:
   - Whole files: `git add -- <path>...`
   - Mixed concerns inside one file (or `partially_staged_paths`): `git add -p -- <path>` or `git apply --cached`
   - Unstaging an unintended pre-staged file (after approval): `git restore --staged -- <path>`
   - Untracked files to exclude: leave untracked (propose `.gitignore` separately if needed)
3. **Commit mode & mechanics**:
   - Default to a **new commit**.
   - Use `--amend` **only** when revising the latest unpublished local commit (never pushed/shared commits).
   - Never use `--no-verify` unless the user explicitly instructs it.
   - If `--check-only` was requested, stop after Phase 5 without executing.

**Exit Gate**: Exact commit grouping, staging commands, and commit mode are specified.

### Phase 4: Verification Gate *(Does staged state match checks?)*

**Why**: Unverified commits break mainline; partial staging can hide failures that only appear without unstaged hunks.

1. Run the cheapest relevant check (tests, linter, build, validator) for the staged scope and record the command and exit code. Skip only when purely non-executable and state why; log unrun/unavailable checks as `GAP`.
2. **Partial-staging caveat**: when `partially_staged_paths` is non-empty or unstaged edits coexist with staged edits, warn that dirty-tree checks test the **working tree**, not the staged snapshot alone.

**Exit Gate**: Verification status recorded (`PASS`, `FAIL`, `N/A (<reason>)`, or `GAP (<reason>)`).

### Phase 5: Commit Plan Proposal & Approval Gate

**Why**: Committing mutates local history; explicit approval ensures the user controls both scope and message.

Present a concise summary before mutating anything:

1. **Context**: branch, default-branch/detached/behind warnings, active hooks, signing flag, and author status.
2. **Plan** (`single commit` / `amend` / `batched into N commits`): files/hunks per commit batch, staging command(s), and files/hunks left out (explicitly noting any pre-existing changes excluded by default).
3. **Findings & Gaps**: triaged risk/artifact items, whitespace issues, verification result, and every `gaps[]` entry.
4. **Proposed message(s)**: load `git-commit-message` (and any relevant repo history/context) to draft a proposed commit message for each batch and include it in the proposal. Do not ask the user to supply a message from scratch.
5. **Approval prompt**: wait for explicit approval of the plan, commit mode, and proposed message(s) before staging/committing (if `--check-only`, stop here).

**Exit Gate**: User approves the exact plan, commit mode, and message(s).

### Phase 6: Execute & Post-Commit Check *(Only after approval)*

**Why**: Confirming the landed commit catches partial-staging slips, hook edits, and leftover files immediately.

1. For each approved commit (one batch at a time when batched):
   - Stage only the approved paths/hunks and commit with the user-approved message (never add AI co-author trailers unless explicitly requested).
   - If a hook fails or modifies files, do **not** bypass with `--no-verify`; report the failure, inspect changes, and re-verify before retrying.
2. Run `python3 <skill-dir>/scripts/commit_snapshot.py --json` (and `git show --stat HEAD` if helpful) to confirm the commit landed on the expected branch with the expected files and remaining tree state.
3. Do **not** push automatically; route pushing to `git-cli` (`push.sh`) with separate approval.

**Exit Gate**: Commit confirmed on the expected branch with expected files, and remaining working-tree state reported.

## Composed Knowledge Centres

- `git-merge-conflicts` — conflict detection and recovery (`merge_state.sh`).
- `git-cli` — large-diff triage (`git-diff-triage.py`), CLI status/history, and pushing (`push.sh`).
- `git-branch-strategies` — branching, parent selection, and branch cleanup.
- `git-worktrees` — worktree isolation and tests inside worktrees.
- `git-commit-message` — commit message format and wording (loaded at Phase 5 when drafting proposed commit messages).
- `code-security-audit` — deeper review when sensitive files or secret hits require investigation.

## Maintenance Guide

- Run `python3 <skill-dir>/scripts/commit_snapshot.py --self-test` and `python3 -m unittest discover -s <skill-dir>/scripts/tests -p "test_*.py"` after updating snapshot flags or heuristics.
- Keep Phase 5 aligned with `git-commit-message` without embedding message rules in this file.
- Re-validate `evals/skills/git-commit/evals.json` with `python3 scripts/evals.py evals/skills/git-commit/evals.json --mode schema` and `--mode triggers` (default `--runner dry-run`) after edits; verify trigger routing after `description` changes with `--runner agy|claude` or manual review.
