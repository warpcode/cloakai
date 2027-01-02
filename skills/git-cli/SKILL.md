---
name: git-cli
description: >
  Use when running Git CLI inspection, diff, stash, history, or recovery
  commands and triaging Git errors.
user-invocable: false
disable-slash-command: true
---

# Git CLI Commands & Triage

Guide for Git CLI syntax, output triage, bundled command wrappers, and repository recovery recipes for the day-to-day inspect → stage → commit → branch → sync → integrate loop.

> Confirm with the user before any destructive or remote-mutating command (`git push`, `git reset --hard`, `git clean -f`, branch deletion, or force-push). Never rebase or force-push shared/public branches.

## When to Use

- Use when looking up Git CLI syntax for status, diff, log, staging, branches, remote sync, stash, search, tags, config, or submodules.
- Use when triaging repository state or recovering from a broken state (detached HEAD, lost commits via reflog, botched rebase).
- Use when summarizing repository status, history, diffs, stashes, or object size with bundled scripts.
- Use when pushing commits safely with preflight commit preview.
- Do NOT use for choosing branch topology, parent branches, or branch names — route to `git-branch-strategies`.
- Do NOT use for creating or cleaning up isolated worktrees — route to `git-worktrees`.
- Do NOT use for choosing merge types or syncing a branch with remote merge strategy — route to `git-merge-strategies`.
- Do NOT use for resolving merge, rebase, cherry-pick, or revert conflicts — route to `git-merge-conflicts`.
- Do NOT use for staging strategy or commit approval gates — route to `git-commit`.
- Do NOT use for commit message formatting — route to `git-commit-message`.

## Prerequisites

- `git` CLI available in the active working tree.
- `gh` CLI (authenticated) when using authentication hints or remote PR workflows.

## Bundled Scripts

Run bundled helper scripts relative to this skill's directory (`<skill-dir>/scripts/...`) instead of chaining individual `git` calls:

| Script | Purpose | Run when |
|--------|---------|----------|
| `@scripts/status.sh` | Working tree state, branch, staged/unstaged changes, push/pull counts | Before commit workflow or checking local status |
| `@scripts/repo_overview.sh` | One-shot repo state: remotes, recent commits, tags, worktrees, stashes, config | "Give me the lay of the land" |
| `@scripts/git-diff-triage.py` | Token-efficient diff (full for small files, headers only for large) | Reviewing staged/unstaged changes or large diffs |
| `@scripts/stash.sh` | Stash list with message, age, changed files (optional `--older-than N`, `--drop`) | "What's in my stash?", stash inspection/cleanup |
| `@scripts/push.sh` | Safe push with preflight commit preview and status reporting | "Push commits", "push branch" |
| `@scripts/repo_size.sh` | Object count & repo size report (optional `--aggressive` maintenance) | "How big is the repo?", git object statistics/cleanup |

Branch-specific helpers live in `git-branch-strategies` (`scripts/branches.sh`, `scripts/branch_diff.sh`, `scripts/branch_base_check.sh`, `scripts/context.sh`, `scripts/audit_repo_branches.py`).

All bundled scripts support `--raw` (or `--raw-output`) where applicable for unformatted, machine-readable output suitable for parsing or piping. Scripts with optional mutation operations (`--drop`, `--aggressive`) are report/dry-run by default — present the report and get user approval before running with a destructive flag.

## Common Commands

Everyday Git commands an AI agent uses, grouped by workflow. Format output as: diffs in MD code blocks, logs as bullet lists, metadata as key-value pairs.

### Inspect State

| Operation | Command | Notes |
|-----------|---------|-------|
| Working tree status | `git status` | Always the first command; shows branch, staged/unstaged/untracked |
| Short status | `git status -sb` | Branch + ahead/behind in one line |
| Unstaged diff | `git diff` | Working tree vs index |
| Staged diff | `git diff --staged` | Index vs HEAD — what a commit would contain |
| Diff a specific file | `git diff -- <path>` | Scope to one path |
| Recent history | `git log --oneline -10` | Compact one-line log |
| History with graph | `git log --oneline --graph --all -20` | Branch topology |
| Show a commit | `git show <hash>` | Full diff + metadata |
| Show commit stat | `git show --stat <hash>` | Files changed summary |
| Unpushed commits | `git log --oneline @{u}..HEAD` | Commits ahead of remote (requires upstream tracking; otherwise use `git log --oneline HEAD --not --remotes`) |
| Compare branches | `git diff <b1>..<b2>` | Diff between two refs |
| Who changed a line | `git blame <file>` | Per-line attribution |

> **Tip:** For one-shot token-efficient summaries, use this skill's bundled scripts:
> - `@scripts/repo_overview.sh` — remotes, recent commits, tags, worktrees, stashes, config
> - `@scripts/status.sh` — working tree state, branch, staged/unstaged summary, and push/pull counts
> - `@scripts/git-diff-triage.py` — token-efficient diff for staged/unstaged changes
>
> For branch tracking, divergence, and cleanup, use `git-branch-strategies` (`scripts/branches.sh`, `scripts/branch_diff.sh`).

### Stage & Unstage

| Operation | Command | Notes |
|-----------|---------|-------|
| Stage a file | `git add <path>` | |
| Stage all | `git add -A` | Includes deletions and untracked; review before use |
| Stage interactively | `git add -p` | Hunk-by-hunk staging |
| Unstage a file | `git restore --staged <path>` | Keeps working-tree changes |
| Discard a change | `git restore <path>` | ⚠️ Destructive — confirm first |
| Remove a file | `git rm <path>` | Stages the deletion |
| Rename/move | `git mv <old> <new>` | Stages the rename |

### Commit

| Operation | Command | Notes |
|-----------|---------|-------|
| Commit staged changes | `git commit -m "<msg>"` | Only staged changes |
| Commit from file | `git commit -F <file>` | Message from file — see `git-commit-message` |
| Amend last commit | `git commit --amend` | ⚠️ Only if not yet pushed |
| Show last commit | `git show HEAD` | |

### Branch & Switch

| Operation | Command | Notes |
|-----------|---------|-------|
| List branches | `git branch -a` | Local + remote |
| List with upstreams | `git branch -vv` | Tracking + ahead/behind |
| Current branch | `git branch --show-current` | |
| Create + switch | `git switch -c <name>` | Modern `checkout -b` |
| Switch branch | `git switch <name>` | |
| Delete merged branch | `git branch -d <name>` | Safe — refuses if unmerged |
| Delete unmerged branch | `git branch -D <name>` | ⚠️ Destructive — confirm first |
| Rename branch | `git branch -m <new>` | |

### Remote Sync

| Operation | Command | Notes |
|-----------|---------|-------|
| List remotes | `git remote -v` | |
| Fetch remote refs | `git fetch` | Updates remote-tracking refs only |
| Fetch + merge | `git pull` | Defaults to merge — see `git-merge-strategies` |
| Fetch + rebase | `git pull --rebase` | Linear history |
| Push branch | `git push` | ⚠️ Requires user permission; prefer `scripts/push.sh` |
| Push + set upstream | `git push -u origin <branch>` | First push of a new branch |
| Force-push with lease | `git push --force-with-lease` | ⚠️ Only safe force-push form |
| Delete remote branch | `git push origin --delete <branch>` | ⚠️ Confirm first |

### Integrate

| Operation | Command | Notes |
|-----------|---------|-------|
| Merge a branch | `git merge <branch>` | See `git-merge-strategies` |
| Abort a merge | `git merge --abort` | See `git-merge-conflicts` for conflicts |
| Rebase onto branch | `git rebase <branch>` | ⚠️ Never on shared branches |
| Abort a rebase | `git rebase --abort` | |
| Continue a rebase | `git add <files> && GIT_EDITOR=true git rebase --continue` | After resolving conflicts |
| Cherry-pick a commit | `git cherry-pick <hash>` | Apply one commit onto HEAD |

### Stash

| Operation | Command | Notes |
|-----------|---------|-------|
| Stash changes | `git stash push -m "<msg>"` | |
| List stashes | `git stash list` | |
| View a stash | `git stash show -p stash@{0}` | |
| Apply + drop | `git stash pop` | |
| Apply without drop | `git stash apply` | |
| Drop a stash | `git stash drop stash@{0}` | |

> **Tip:** Use `@scripts/stash.sh` to view stashes with age and file lists, or filter/drop aged stashes via `@scripts/stash.sh --older-than N [--drop]`.

### Search

| Operation | Command | Notes |
|-----------|---------|-------|
| Search tracked code | `git grep <pattern>` | Faster than grep on tracked files |
| Find when a string changed | `git log -S "<string>" --oneline` | Pickaxe search |
| Search commit messages | `git log --grep="<text>" --oneline` | |
| Commits touching a file | `git log --oneline -- <path>` | |

### Tags

| Operation | Command | Notes |
|-----------|---------|-------|
| List tags | `git tag` | |
| Create annotated tag | `git tag -a <name> -m "<msg>"` | |
| Push a tag | `git push origin <name>` | ⚠️ Confirm first |

### Config

| Operation | Command | Notes |
|-----------|---------|-------|
| Read a setting | `git config --get <key>` | |
| Set repo setting | `git config <key> <value>` | Repo-scoped |
| Set global setting | `git config --global <key> <value>` | User-scoped |
| List effective config | `git config --list` | |

### Worktrees & Submodules

| Operation | Command | Notes |
|-----------|---------|-------|
| List worktrees | `git worktree list` | |
| Add a worktree | `git worktree add <path> <branch>` | See `git-worktrees` |
| Remove a worktree | `git worktree remove <path>` | See `git-worktrees` |
| List submodules | `git submodule status` | |
| Init submodules | `git submodule update --init --recursive` | After a fresh clone |

## Triage: Error Recovery Recipes

### Detached HEAD

Symptom: `HEAD detached at <oid>` — you're on a commit, not a branch.

| Situation | Command |
|-----------|---------|
| Inspect without committing | `git checkout <default-branch>` (or current branch) |
| Discard changes made here | `git checkout <default-branch> && git branch -D <tmp>` |
| Keep the work as a new branch | `git checkout -b <new-branch>` |

### Lost Commits (reflog recovery)

Any commit reachable in the last ~90 days can be recovered:

```bash
git reflog                 # find the commit/hash of the lost state
git checkout <sha>         # inspect
git branch <name> <sha>    # restore it as a branch
```

`git reflog` is the first resort for "I lost my commits". Never assume a hard reset is irreversible — the reflog outlives it.

### Merge Conflicts

Detailed conflict resolution (markers, strategies, abort options) lives in the `git-merge-conflicts` skill. For one-shot detection of in-progress state and conflict triage, use `git-merge-conflicts` (`scripts/merge_state.sh`). Brief: `git status` shows unmerged paths; accept ours/theirs via `git checkout --ours/--theirs <file> && git add <file>`; abort with `git merge --abort` (merge) or `git rebase --abort` (rebase).

### Broken / Botched Rebase

| Situation | Command |
|-----------|---------|
| Abort the rebase entirely | `git rebase --abort` |
| Continue after resolving a step | `git add <files> && GIT_EDITOR=true git rebase --continue` |
| Recover after an accidental shared rebase | `git reset --hard origin/<branch>` ⚠️ Destructive — confirm first |

Never resolve a rebase conflict without explicit user confirmation of each step.

## Execution Standards

1. **Parse** — Extract intent, select operation, validate params.
2. **Execute** — Run command, capture output, handle errors.
3. **Format** — Diffs as MD code blocks, logs as bullet lists, metadata as key-value pairs.
4. **Error handling** — Suggest auth (`gh auth login`) when needed; summarize or limit large output.

## Safety Constraints

- Destructive operations (`reset --hard`, `clean -f`, `push --force`) always require user confirmation and a warning.
- Prefer `--force-with-lease` over `--force`.
- Never rebase or force-push shared/public branches.
- Never run `git rebase` or other interactive commands without `-c core.editor=true` or `GIT_EDITOR=true` to prevent interactive terminal hangs.
- Never run `git commit` or `git push` without explicit user permission.

## Gotchas

- **Never hard-code `main` or `master`:** resolve the repository default branch dynamically instead of assuming a branch name.
- **Do not use `git diff` output as a substitute for a staged snapshot:** `git diff` shows working tree vs index; use `git diff --staged` for what a commit would contain.
- **Do not confuse `git restore` with unstaging:** `git restore <path>` discards working-tree changes; `git restore --staged <path>` only unstages.
- **Do not resolve conflicts from CLI recipes alone:** route conflict states to `git-merge-conflicts` and run `merge_state.sh` first.
- **Large diffs waste context:** use `git-diff-triage.py` or `--stat` before reading full hunks.

## Exit Checklist

- [ ] Operation validated against the current repository state and branch.
- [ ] Destructive or remote-mutating actions were warned about and explicitly approved.
- [ ] Shared/public branches were not rebased or force-pushed.
- [ ] Conflicts or merge-strategy decisions were routed to the right specialized skill.
- [ ] Output formatted as diffs (code blocks), logs (bullets), and metadata (key-value pairs).

## Maintenance Guide

- Update this skill when bundled script flags or defaults change, or when Git CLI behavior/error messages shift.
- Keep the specialized Git skills (`git-branch-strategies`, `git-worktrees`, `git-merge-strategies`, `git-merge-conflicts`) routing aligned without duplicating full procedures.
- Re-validate `evals/skills/git-cli/evals.json` with `python3 scripts/evals.py evals/skills/git-cli/evals.json --mode schema` after editing the description or workflow steps.
