---
name: git-expert
description: >
  Use when executing local Git operations or routing to Git branching,
  worktree, CLI, merge, conflict, or commit skills.
user-invocable: false
disable-slash-command: true
---

# Git Expert

Routing hub and shared safety rules for local Git operations. Specialized Git guidance and scripts live in the focused Git skills below; load only the skill(s) needed for the query rather than pulling in all of them.

## When to Use

- Use when executing local Git operations or checking repository state.
- Use when unsure which specialized Git skill applies.
- Do NOT duplicate specialized procedures here — route to the owning skill below.

## Routing

| Sub-domain | Skill | When |
|---|---|---|
| CLI syntax, status/diff/log, stash, recovery | `git-cli` | Command syntax, status/diff/log, detached HEAD, reflog, rebase recovery, stash, safe pushing |
| Branching strategies, parent selection, branch cleanup | `git-branch-strategies` | Mainline/trunk, GitHub Flow, Git Flow, epic-tree & dependency-stacked branching, naming rules, branch lineage, merge vs rebase |
| Worktrees & workspace isolation | `git-worktrees` | Detect existing isolation, native vs manual worktrees, `.gitignore` safety, worktree lifecycle, tests in worktrees |
| Commit scope, staging, and approval workflow | `git-commit` | Pre-commit snapshot, staging boundaries, split/amend decisions, commit approval gate |
| Commit subject/body formatting | `git-commit-message` | Conventional Commit types, commit message drafting from staged diff |
| Merge type selection and merge-sync automation | `git-merge-strategies` | Explicit, fast-forward, rebase, squash-on-merge, decision matrices, `sync.sh`, `pr_sync.sh` |
| Merge, rebase, cherry-pick, revert conflicts | `git-merge-conflicts` | Conflict markers, resolution strategies, abort/recovery workflows, `merge_state.sh` |

## Shared Resources

Bundled scripts live with their owning specialized skill:

- `git-cli`: `scripts/status.sh`, `scripts/repo_overview.sh`, `scripts/git-diff-triage.py`, `scripts/stash.sh`, `scripts/push.sh`
- `git-branch-strategies`: `scripts/branch_base_check.sh`, `scripts/branch_diff.sh`, `scripts/branches.sh`, `scripts/context.sh`, `scripts/audit_repo_branches.py`
- `git-worktrees`: `scripts/worktrees.sh`, `scripts/wt_test.sh`
- `git-merge-strategies`: `scripts/sync.sh`, `scripts/pr_sync.sh`
- `git-merge-conflicts`: `scripts/merge_state.sh`

Only the generic repository size helper remains here:

| Script | Purpose | Run when |
|--------|---------|----------|
| `@scripts/repo_size.sh` | Object count & repo size report (optional `--aggressive` maintenance) | "How big is the repo?", git object statistics/cleanup |

All bundled scripts support `--raw` (or `--raw-output`) where applicable for unformatted, machine-readable output suitable for parsing or piping.

Scripts with optional mutation operations (`--aggressive`, `--drop`, `--delete-merged`, `--prune`) are **report/dry-run by default** — they never mutate without an explicit flag. Always present the informational report and get user approval before running with a destructive flag.

### Default branch

Never hard-code `main` or `master`. Resolve it first:

```bash
git symbolic-ref --short refs/remotes/origin/HEAD | sed 's#origin/##'
```

Use `git-merge-conflicts` (`scripts/merge_state.sh`) or dynamic base detection for merge-tree probes.

**Conflict resolution: route to `git-merge-conflicts` (`scripts/merge_state.sh` first, always).**
When a user reports a conflict ("fix my pull conflict", "unmerged paths", "rebase conflict") or
`git status` output shows `MERGING`/`REBASING`/`CHERRY-PICKING`/`REVERTING`, run
`git-merge-conflicts`'s `scripts/merge_state.sh` as the *first* call and follow `git-merge-conflicts`
for marker anatomy, resolution strategies, and abort/recovery guidance. Do not reconstruct the
situation from `git status` + `git log` + `git diff --diff-filter=U` plus a `git show <sha>:<path>`
per side — that is four calls and ~25 KB of context where the script answers it in one. Only then
read the conflicted blobs themselves; choosing how two divergent revisions compose is judgement and
stays with you.

`git rebase --continue` is not new commit authoring — the rules in `git-commit-message` do not apply to it.
Approval is still required where the repo instructions demand it, and always pass
`GIT_EDITOR=true` (or `-c core.editor=true`) so the editor never opens.

## Safety Rules

The following commands MUST NEVER be run without explicit user knowledge and
permission:
- `git push` (all variants, including `--force`)
- `git reset --hard`
- `git clean -f` / `git clean -fd`
- `git branch -D`
- `git checkout .` / `git restore .`

Additional rules:
- Always warn before suggesting destructive commands such as `git rebase
  --force-rebase` or `git clean -f`.
- NEVER run `git commit` without explicit user permission.
- NEVER add an LLM or AI co-author trailer unless the user explicitly requests it.
- NEVER rebase or force-push shared/public branches.
- Prefer `git push --force-with-lease` over `git push --force`.
- Select the parent base branch according to the active branching strategy
  (repo default branch for mainline/trunk streaming, or the epic/upstream
  dependency branch for epic-tree and stacked workflows — see
  `git-branch-strategies`), never from an unrelated branch that happens to be
  checked out.
- **Non-Interactive Git Execution**: Never run `git rebase` or other interactive
  commands without `-c core.editor=true` or `GIT_EDITOR=true` to prevent
  interactive terminal hangs.

## Maintenance Guide

- Keep routing rows aligned when Git skills are added, renamed, or split.
- Keep shared safety rules here and avoid duplicating specialized procedures from the owning skills.
