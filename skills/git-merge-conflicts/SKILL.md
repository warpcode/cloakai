---
name: git-merge-conflicts
description: >
  Use when resolving Git merge, rebase, or cherry-pick conflicts, unmerged
  paths, or conflict markers.
user-invocable: false
disable-slash-command: true
---

# Git Merge Conflicts

Guide for detecting, resolving, aborting, and recovering from Git conflicts during `merge`, `rebase`, `cherry-pick`, or `revert` operations.

> Confirm with the user before accepting either side wholesale, discarding conflict work, or aborting/resetting an operation.

## When to Use

- Use when a repository is in a `MERGING`, `REBASING`, `CHERRY-PICKING`, or `REVERTING` state.
- Use when files contain conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`) or `git status` reports unmerged paths.
- Use when choosing between accepting ours/theirs, manually combining changes, aborting, or recovering a pre-conflict state via reflog.
- Do NOT use for general Git operations (branching, worktrees, pushing, merge strategy selection) — route to the specialized Git skills (`git-branch-strategies`, `git-worktrees`, `git-cli`, `git-merge-strategies`).
- Do NOT use for formatting Conventional Commit messages — route to `git-commit-message`.

## Prerequisites

- `git` CLI available in the active working tree.

## Detecting Conflicts

Run the bundled `@scripts/merge_state.sh` script as the **first** call before reading diffs or reconstructing state with multiple `git` commands:

```bash
bash <skill-dir>/scripts/merge_state.sh [--raw|--raw-output] [-h|--help]
```

| Signal | Command | Meaning |
|---|---|---|
| In-progress state and conflict triage | `bash <skill-dir>/scripts/merge_state.sh` | Detects operation, conflicting files, and abort/continue commands in one call (`--raw`/`--raw-output` prints `git status --porcelain=v2`; `-h`/`--help` shows usage) |
| Merge conflict status | `git status` | Lists files in `both modified` or `unmerged` state |
| Conflict markers | `git diff` / `git diff <file>` | Shows `<<<<<<<`, `=======`, and `>>>>>>>` blocks |
| Unmerged paths only | `git diff --name-only --diff-filter=U` | Prints conflicting filenames only |

## Conflict Marker Anatomy

```text
<<<<<<< HEAD (current branch)
Your version
=======
Their version
>>>>>>> branch-name (incoming)
```

- **Ours (current/local):** lines between `<<<<<<<` and `=======`.
- **Theirs (incoming):** lines between `=======` and `>>>>>>>`.
- **Incoming label:** the ref or branch name after `>>>>>>>` identifies the incoming side.

> **Rebase flips meaning:** during `git rebase`, Git checks out the target/upstream branch as `HEAD` and replays your commits onto it, so `--ours` (`<<<<<<<`) is the **target/upstream branch** and `--theirs` (`>>>>>>>`) is the **commit being replayed**. Always double-check which side is which before running `--ours` or `--theirs`.

## Resolution Strategies

| Approach | Command | Use when | Confirm? |
|---|---|---|---|
| Accept ours | `git checkout --ours <file> && git add <file>` | Current branch version is correct | Yes |
| Accept theirs | `git checkout --theirs <file> && git add <file>` | Incoming version is correct | Yes |
| Manual merge | Edit `<file>` to combine both sides, then `git add <file>` | Both sides contain required changes | Yes |
| Rewrite | Edit `<file>` with a new combined solution, then `git add <file>` | Neither side is sufficient as written | Yes |
| Visual merge | `git mergetool <file>` | Prefer a GUI diff/merge tool | Yes |

Only after inspecting `merge_state.sh` output should you read the conflicting blobs and propose how divergent edits combine.

## Merge vs. Rebase Conflicts

| Context | Symptom | Abort | Continue |
|---|---|---|---|
| `git merge` | Files have conflict markers | `git merge --abort` | Resolve all files, `git add`, then `git commit` |
| `git rebase` | Files have conflict markers per replayed commit | `git rebase --abort` | Resolve each file, `git add`, then `GIT_EDITOR=true git rebase --continue` |
| `git cherry-pick` | Files have conflict markers | `git cherry-pick --abort` | Resolve each file, `git add`, then `GIT_EDITOR=true git cherry-pick --continue` |
| `git revert` | Files have conflict markers | `git revert --abort` | Resolve each file, `git add`, then `GIT_EDITOR=true git revert --continue` |

- **Step through rebase conflicts sequentially:** rebase replays one commit at a time, so repeat resolve, `git add`, and `GIT_EDITOR=true git rebase --continue` until complete.

## Aborting & Recovery

| Context | Command | Notes |
|---|---|---|
| During `git merge` | `git merge --abort` | Safe rollback to pre-merge state |
| During `git rebase` | `git rebase --abort` | Safe rollback to pre-rebase state |
| During `git cherry-pick` | `git cherry-pick --abort` | Safe rollback to pre-cherry-pick state |
| During `git revert` | `git revert --abort` | Safe rollback to pre-revert state |
| After partial edits, no commit | `git reset --hard` | **Destructive** — warn and confirm first |

Recover commits or accidentally aborted merges/rebases via reflog (typically retained for ~90 days):

```bash
git reflog                       # locate the pre-conflict HEAD
git checkout <sha>               # inspect the state
git branch recovery-branch <sha> # save as a branch before resetting
```

## Gotchas

- **Never auto-resolve conflicts without user confirmation:** choosing how divergent revisions compose is a judgement call with potential data loss.
- **Stage every resolved file before continuing:** omitting `git add` causes `git rebase --continue` (and similar `--continue` commands) to fail.
- **Run continue commands non-interactively:** pass `GIT_EDITOR=true` (or `-c core.editor=true`) to prevent terminal editor hangs.
- **Do not apply `git-commit-message` to `git rebase --continue`:** continuing a rebase replays an existing commit rather than authoring a new one; approval rules still apply.
- **Prefer operation-specific `--abort` over `git reset --hard`:** `--abort` preserves unrelated working-tree state where possible without forcing a destructive reset.

## Prevention

- **Keep branches short-lived:** long-running branches diverge further and produce larger conflicts.
- **Sync frequently against the active base branch:** resolve the repo default branch dynamically (or the epic/parent branch in stacked workflows) instead of hardcoding `main`.
- **Coordinate concurrent edits:** check with teammates before pushing to shared branches when editing the same files.

## Exit Checklist

- [ ] `merge_state.sh` was run first to identify the operation and unmerged paths.
- [ ] User confirmed the resolution strategy (or abort/reset) before mutating.
- [ ] `git diff --name-only --diff-filter=U` returns no paths (unless aborted).
- [ ] No leftover `<<<<<<<`, `=======`, or `>>>>>>>` markers remain in resolved files.
- [ ] All resolved files were staged with `git add` before continuing or committing.
- [ ] Operation completed cleanly or aborted back to the expected state.

## Maintenance Guide

- Review if `scripts/merge_state.sh` changes flags or output format, or when Git conflict behavior changes.
- Keep `git-commit` and other Git skill routing aligned with this skill so conflict-resolution queries land here without duplicating full procedures.
- Re-validate `evals/skills/git-merge-conflicts/evals.json` with `python3 scripts/evals.py evals/skills/git-merge-conflicts/evals.json --mode schema` after editing description or workflow steps.
