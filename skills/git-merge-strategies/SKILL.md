---
name: git-merge-strategies
description: >
  Use when choosing or executing Git merge, fast-forward, rebase, or
  squash-on-merge integration strategies.
user-invocable: false
disable-slash-command: true
---

# Git Merge Strategies

Reference for how changes are integrated into a branch: explicit merges,
fast-forward merges, rebase, and squash-on-merge. Use this skill when the query
involves choosing or executing how changes land in a branch.

> Confirm with the user before running any history-rewriting, destructive, or
> remote-mutating merge command (including `git push`, `--force-with-lease`,
> and `pr_sync.sh`). Never rebase shared/public branches.

## When to Use

- Use when choosing a merge type for a branch, PR, release, or `git pull`.
- Use when executing explicit merges, fast-forward merges, rebases, or squash merges.
- Use when syncing a branch with its remote or a PR branch with its base ref.
- Do NOT use for merge-conflict detection or resolution — route to
  `git-merge-conflicts`.
- Do NOT use for branch topology, parent selection, or naming — route to `git-branch-strategies`.
- Do NOT use for Conventional Commit message formatting — route to `git-commit-message`.

## Prerequisites

- `git` CLI available in the active working tree.
- `gh` CLI and the sibling `git-worktrees` skill scripts are required for `pr_sync.sh`.

## Merge Types

### Explicit Merges

Creates a new merge commit with two parents, preserving branch context and
explicitly showing where the merge happened without rewriting existing commits.
Git fast-forwards by default when the target branch has not diverged, so pass
`--no-ff` to guarantee a merge commit.

```bash
git merge --no-ff feature/branch
```

- Creates a merge commit with two parents
- Preserves full history and context
- Best for: shared branches, release branches, when history fidelity matters

### Implicit Merges (Fast-Forward)

When the target branch has not diverged, Git can fast-forward the branch
pointer without creating a merge commit.

```bash
git merge feature/branch   # fast-forwards if possible
```

- No merge commit; linear history
- Best for: short-lived feature branches, clean history preference

### Implicit Merges (Rebase)

Rebase replays commits from the source branch on top of the target branch,
producing linear history without a merge commit.

```bash
git rebase main             # rebase feature branch onto main
git checkout main
git merge feature/branch    # fast-forward
```

- Linear history, no merge commit
- Best for: personal branches, cleanup, `git pull`
- **Never rebase shared/public branches**

### Squash on Merge

Squash-on-merge combines all commits from the source branch into a single new
commit on the target branch. No merge commit is created.

```bash
git merge --squash feature/branch
git commit
```

- Single commit on target branch
- Best for: keeping history clean, when individual commits are not meaningful
- Loses individual commit history from the source branch

## Decision Matrix

These defaults apply only when no project-specific rules specify a different
merge type. Always defer to explicit project/team conventions when they exist.

### Process-Based Defaults

| Scenario | Default Merge Type | Rationale |
|----------|-------------------|-----------|
| `git pull` (sync with remote) | Implicit (rebase or fast-forward) | Keeps local history clean; no merge commit noise |
| Update feature branch from main | Explicit | Preserves context of when the branch was synced |
| Merge feature branch into another feature branch | Explicit | Shows integration point; preserves both branch histories |
| Merge sub-branches into parent branch | Explicit | Maintains audit trail of what was merged when |
| Release a completed feature branch | Squash | Condenses feature work into a single commit on the release branch |

### Merge Type Summary

| Merge Type | History | Merge Commit | Use Case |
|------------|---------|--------------|----------|
| Explicit merge | Preserved | Yes | Shared branches, releases, integration points |
| Fast-forward | Linear | No | Short-lived branches, `git pull` |
| Rebase | Linear | No | Personal branches, cleanup, `git pull` |
| Squash | Condensed | No | Clean history, single commit, releases |

## Bundled Scripts

Run scripts relative to this skill's directory (`<skill-dir>/scripts/...`):

| Script | Purpose | Invocation |
|---|---|---|
| `@scripts/sync.sh` | Safely sync the current branch with remote changes via fetch and non-interactive rebase, auto-stashing tracked modifications | `bash <skill-dir>/scripts/sync.sh [--dry-run] [remote] [branch]` |
| `@scripts/pr_sync.sh` | Merge a base ref into a PR branch in an isolated worktree, then validate and push | `bash <skill-dir>/scripts/pr_sync.sh [-R\|--repo <owner/repo>] [--base <ref>] [--run-validate] [--continue \| --abort] <pr-or-branch>` (options may precede or follow `<pr-or-branch>`) |

`pr_sync.sh` delegates worktree creation/cleanup and optional validation to the
sibling `git-worktrees` skill (`<skill-dir>/../git-worktrees/scripts/worktrees.sh`
and `wt_test.sh`). Set `GIT_WORKTREES_SCRIPTS` if those helpers live elsewhere.

```bash
# Report divergence without mutating state
bash <skill-dir>/scripts/sync.sh --dry-run

# Sync the current branch against its upstream
bash <skill-dir>/scripts/sync.sh

# Merge the auto-detected default branch into a PR branch and push (obtain user approval first)
bash <skill-dir>/scripts/pr_sync.sh 123
```

`sync.sh` is report/dry-run safe with `--dry-run` and never force-pushes.
`pr_sync.sh` pushes to `origin` on success and on `--continue`; obtain explicit
user approval, and use `--run-validate` only for trusted branches.

## Safety

- NEVER rebase shared/public branches.
- NEVER force-push without `--force-with-lease` and user confirmation.
- NEVER run `git commit` or `git push` without explicit user permission.
- Recover from botched rebases with `git rebase --abort` or the reflog (see
  `git-merge-conflicts`).
- Run rebase and other Git commands non-interactively (`GIT_EDITOR=true` or
  `-c core.editor=true`) so an editor never hangs.

## Gotchas

- **History preservation is a policy choice, not a Git default:** explicit
  merges and squash merges produce different audit trails; pick according to
  the decision matrix and team conventions.
- **Rebase rewrites commit SHAs:** never use it on shared branches or branches
  other people have checked out.
- **Squash loses source commits:** the individual commits are not reachable
  from the target branch after landing.
- **Hard-coding `main`/`master` breaks repos with other defaults:** resolve the
  default branch dynamically; `pr_sync.sh --base` defaults to the repository
  default branch.

## Exit Checklist

- [ ] Merge type matches project conventions or the decision matrix.
- [ ] Shared/public branches were not rebased or force-pushed.
- [ ] User approved any destructive, commit, push, or history-rewriting action.
- [ ] Any conflicts were routed to `git-merge-conflicts` rather than resolved
      blindly.
- [ ] Working tree/worktree left clean after scripted sync operations.

## Maintenance Guide

- Update this skill if `scripts/sync.sh` or `scripts/pr_sync.sh` change their
  flags, defaults, or push behavior.
- Keep routing in `git-branch-strategies` and other Git skills pointing here for
  merge-type questions without duplicating the full decision matrix there.
- Keep `scripts/pr_sync.sh` aligned with the sibling `git-worktrees` scripts if
  their flags or locations change.
- Re-validate `evals/skills/git-merge-strategies/evals.json` with
  `python3 scripts/evals.py evals/skills/git-merge-strategies/evals.json --mode schema`
  after editing the description or workflow steps.
