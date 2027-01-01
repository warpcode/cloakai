---
name: git-branch-strategies
description: >
  Use when choosing Git branching strategies, parent branches, branch names,
  or maintaining epic-tree and stacked branch chains.
user-invocable: false
disable-slash-command: true
---

# Git Branch Strategies

Guide for multi-strategy branching topologies, parent-branch selection, branch naming rules, stacked-chain hygiene, and the merge-vs-rebase decision.

> Confirm with the user before pruning refs, deleting branches, or force-pushing. Never rebase or force-push shared/public branches.

## When to Use

- Use when selecting a branching strategy (mainline/trunk, GitHub Flow, Git Flow, epic-tree/stacked).
- Use when choosing a parent base ref, creating or naming a branch, or verifying branch lineage.
- Use when propagating updates across epic and stacked dependency branches.
- Use when auditing, listing, or pruning branches.
- Do NOT use for selecting or executing merge types (explicit, fast-forward, rebase, squash) — route to `git-merge-strategies`.
- Do NOT use for merge, rebase, cherry-pick, or revert conflict resolution — route to `git-merge-conflicts`.
- Do NOT use for worktree creation or cleanup — route to `git-worktrees`.
- Do NOT use for generic Git CLI syntax or recovery recipes — route to `git-cli`.

## Prerequisites

- `git` CLI available in the active working tree.
- `gh` CLI (authenticated) and network access for `audit_repo_branches.py`.

## Branch Strategy Selection

Select the strategy that matches the repository's release cadence, concurrency, and dependency structure. Do not assume a single strategy fits every task.

| Branch Strategy | Best for | Characteristics |
|----------|----------|-----------------|
| **Mainline / Trunk Streaming** | CI/CD, rapid integration, independent changes | Short-lived feature branches cut from and merged directly into `main`/`master` (or direct trunk commits guarded by feature flags) |
| **GitHub Flow** | Continuous deployment, small-to-medium teams | One mainline branch; short-lived feature branches; PR per change; deploy from mainline |
| **Git Flow** | Releases on a fixed cadence | `develop` + `feature/*` + `release/*` + `hotfix/*`; `main`/`master` holds only released code |
| **Epic-Tree & Dependency-Stacked** | Multi-issue epics with parallel and dependent work | Long-lived `epic/<id>-<slug>` off `main`/`master`; independent `issue/*` branches off the epic; dependent `issue/*` branches stacked off upstream dependency branches |

### Decision heuristic

```text
IF work is a multi-issue epic or has explicit issue dependencies → Epic-Tree / Dependency-Stacked
ELSE IF releases follow a fixed versioned cadence → Git Flow
ELSE IF continuous delivery with short-lived PRs → GitHub Flow
ELSE IF CI/CD with rapid trunk integration / feature flags → Mainline / Trunk Streaming
```

## Epic-Tree & Dependency-Stacked Branching

Use this topology when breaking a larger initiative into an epic branch and multiple child issue branches—some independent, others blocked on upstream issues:

```mermaid
flowchart BT
  main["main / master"]
  epic["epic/<id>-<slug>"]
  sub1["issue/<a-slug> (independent)"]
  sub2["issue/<b-slug> (independent)"]
  dep["issue/<c-slug> (depends on #a)"]
  epic --> main
  sub1 --> epic
  sub2 --> epic
  dep --> sub1
```

### Parent Selection Rules

| Branch role | Parent base ref | Merge target |
|---|---|---|
| Epic integration branch (`epic/<id>-<slug>`) | `origin/<default-branch>` (`main` / `master`) | `<default-branch>` |
| Independent sub-issue (`issue/<a-slug>`, `issue/<b-slug>`) | `epic/<id>-<slug>` (or `origin/epic/<id>-<slug>`) | `epic/<id>-<slug>` |
| Dependent sub-issue (`issue/<c-slug>`) | Upstream dependency branch (`issue/<a-slug>`) | Upstream dependency branch (or `epic/<id>-<slug>` once upstream lands) |

Resolve the default branch dynamically rather than hard-coding `main` or `master`:

```bash
git symbolic-ref --short refs/remotes/origin/HEAD | sed 's#origin/##'
```

Verify parent lineage before opening a PR by passing the intended parent to `@scripts/branch_base_check.sh`:

```bash
bash <skill-dir>/scripts/branch_base_check.sh --base <parent-ref> --head <branch>
```

### Cascading Rebase & Merge-Up Hygiene

1. **Merge completed children up the chain**: Once `issue/<a-slug>` is approved, merge it into `epic/<id>-<slug>` (or retarget `issue/<c-slug>` onto `epic/<id>-<slug>` after updating `issue/<c-slug>`).
2. **Propagate upstream updates down stacked chains**: When `issue/<a-slug>` receives new commits or review fixes, update `issue/<c-slug>` promptly so conflicts stay small.
3. **Retarget PR bases explicitly**: Ensure each PR's base branch in GitHub matches its actual parent branch (`epic/<id>-<slug>` or upstream `issue/*`) rather than defaulting blindly to `main`/`master`.

### Squash vs. Merge-Commit Trade-Offs in Stacked Chains

| Integration style | Effect on downstream stacked branches | Recommended recovery / workflow |
|---|---|---|
| **Merge commit (`--no-ff`)** | Preserves shared commit SHAs between parent and child | Child branch can `git merge <parent>` or `git rebase <parent>` cleanly without duplicate-commit conflicts |
| **Squash merge** | Rewrites upstream commits into a single new SHA on the parent | Plain `git rebase <parent>` replays already-landed upstream commits as conflicts; use `git rebase --onto <new-parent> <old-parent-tip> <child>` instead |

Prefer merge commits (or fast-forward merges) when integrating intermediate stacked branches into an active `epic/<id>-<slug>`, and reserve squash-merging for the final `epic/<id>-<slug>` → `main`/`master` landing—or plan explicit `--onto` rebases whenever an intermediate branch is squashed.

### Handling Upstream Base Updates

When `main`/`master` advances while an epic is in flight:

1. Sync `epic/<id>-<slug>` with `origin/<default-branch>` (prefer `git merge origin/<default-branch>` if the epic is shared so collaborators' branches keep shared history).
2. Cascade the updated `epic/<id>-<slug>` into open `issue/*` child branches.
3. Cascade updates from each upstream `issue/*` branch down into any dependent `issue/*` branches.
4. Re-run `branch_base_check.sh --base <parent-ref>` and test suites at each affected level before merging up.

## Branch Naming Rules

Enforce before branch creation. No special characters (`git` allows most, but naming rules keep things safe and greppable).

| Branch type | Pattern | Example |
|-------------|---------|---------|
| Epic | `epic/<id>-<slug>` | `epic/400-git-unification` |
| Issue / Sub-issue | `issue/<id>-<slug>` | `issue/402-branch-strategies` |
| Feature | `feat/<ticket>-<slug>` | `feat/tic-1234-oauth-login` |
| Fix | `fix/<ticket>-<slug>` | `fix/tic-4567-null-jwt` |
| Hotfix | `hotfix/<slug>` | `hotfix/logout-timeout` |
| Release | `release/<version>` | `release/v2.1.0` |
| Chore | `chore/<slug>` | `chore/dep-upgrade` |

Rules:
- Use hyphens between words, no spaces, no `/` in the slug portion itself.
- Include the ticket/issue ID when one exists or is provided — it makes cross-referencing trivial.
- Do not name branches after the person; name them after the work.

## Merge vs Rebase

See the `git-merge-strategies` skill for the full breakdown of merge types (explicit, fast-forward, rebase, squash) and when to use each.

**Rule: Merge (public), Rebase (private).**

| Scenario | Rebase | Merge |
|----------|--------|-------|
| Update feature branch from main | ✅ | ❌ |
| Integrate feature into main | ❌ | ✅ |
| Clean local commits (squash WIP) | ✅ | ❌ |
| Shared branch | ❌ | ✅ |
| Public history | ❌ | ✅ |
| Private branch | ✅ | Either |

## Bundled Scripts

Run bundled helper scripts relative to this skill's directory (`<skill-dir>/scripts/...`):

| Script | Purpose | Invocation |
|---|---|---|
| `@scripts/branch_base_check.sh` | Fail if the head branch does not descend from the target base (defaults to repo default branch) | `bash <skill-dir>/scripts/branch_base_check.sh [--base REF] [--head REF] [--json]` |
| `@scripts/branch_diff.sh` | Branch comparison vs base: divergence, commits, and file diffs; optional diff triage | `bash <skill-dir>/scripts/branch_diff.sh [--base <ref>] [--diff] [--raw]` |
| `@scripts/branches.sh` | Branch overview: last commit, upstream, ahead/behind, merged status (optional `--prune`, `--delete-merged`) | `bash <skill-dir>/scripts/branches.sh [--prune] [--delete-merged] [--raw]` |
| `@scripts/context.sh` | Collect commits, diffstat, and full diff for base/head branches into temp files | `bash <skill-dir>/scripts/context.sh <base_branch> <head_branch>` |
| `@scripts/audit_repo_branches.py` | Classify every remote branch as `KEEP`/`DELETE_MERGED`/`DELETE_STALE`/`SUPERSEDED`/`REVIEW`/`REVIEW_STALE` against `--base <ref>`; detects sibling conflicts; emits ready-to-run delete commands for safe branches | `python3 <skill-dir>/scripts/audit_repo_branches.py --repo <owner/name> [--base <ref>] [--json] [--fetch]` |

`branch_diff.sh --diff` delegates to `git-diff-triage.py` in the sibling `git-cli` skill (`<skill-dir>/../git-cli/scripts/git-diff-triage.py`). Set `GIT_CLI_SCRIPTS` to a directory containing `git-diff-triage.py` if that helper lives elsewhere; an invalid override fails loudly.

Scripts with optional mutation operations (`--prune`, `--delete-merged`) are report/dry-run by default — present the report and get user approval before running with a mutating flag. All bundled scripts support `--raw` (or `--raw-output`) where applicable.

### Common Operations

```bash
# Update a feature branch (resolve the default branch dynamically)
git fetch origin && git rebase origin/<default-branch>

# Interactive rebase (clean history; requires a TTY/user interaction)
git rebase -i HEAD~5   # edit last 5 commits

# Squash all local commits
git rebase -i $(git merge-base HEAD <default-branch>)

# Compare branch to base (PR preparation)
bash <skill-dir>/scripts/branch_diff.sh [--base <ref>]

# Branch overview & cleanup (mutating flags require confirmation)
bash <skill-dir>/scripts/branches.sh
bash <skill-dir>/scripts/branches.sh --prune --delete-merged

# Verify a branch descends from its intended parent before opening a PR
bash <skill-dir>/scripts/branch_base_check.sh --base <parent-ref> --head <branch>
```

`git rebase -i` requires a TTY/user interaction and hangs waiting on the editor in non-interactive agent environments; use `GIT_EDITOR=true` or `-c core.editor=true` only for non-interactive steps, and ask the user to drive interactive steps. Interactive rebase commands: `pick` keep, `reword` edit message, `edit` amend, `squash` merge into previous, `fixup` merge discarding message, `drop` remove.

### Classifying branches: use blob comparison, never `--is-ancestor` or `git cherry`

Both misreport squash-merged work as **unmerged**, so a branch whose PR is already merged looks safe to keep and a branch with landed work looks live:

- a squash merge creates a *new* commit, so the branch tip is never an ancestor of base;
- `git cherry` compares patch-ids, and a squash of three commits matches none of the three originals.

Verified: a repo whose PR #71 was merged was reported unmerged by both. `audit_repo_branches.py` compares the blob hash of every changed file against the base branch instead.

**Never bind a shell loop variable to `path` in zsh.** `path` is tied to `PATH`, so the assignment removes `git` from `PATH` and every existence check in the loop silently returns "absent" — which reads as a confident, complete answer. Use `audit_repo_branches.py`, or name the variable something else.

**`REVIEW_STALE` must never be auto-deleted.** A closed branch that is far behind base but whose files still differ holds *unlanded work* — typically test coverage that never landed because the tree was restructured underneath it. Port the coverage forward, then delete. This is regression-tested in `scripts/tests/test_audit_repo_branches.py`.

For push workflow automation, use `git-cli` (`scripts/push.sh`). For merging a base ref into a PR branch, use `git-merge-strategies` (`scripts/pr_sync.sh`).

## Safety

- NEVER rebase shared/public branches.
- NEVER force-push without `--force-with-lease` and user confirmation.
- NEVER delete unmerged branches or run `audit_repo_branches.py` delete commands without user confirmation.
- Recover from botched rebases with `git rebase --abort` or the reflog (see `git-cli`).
- Select the parent base branch according to the active branching strategy, never from an unrelated branch that happens to be checked out.

## Gotchas

- **Squash merges break plain rebases on stacked chains:** use `git rebase --onto <new-parent> <old-parent-tip> <child>` after an intermediate branch is squashed.
- **Hard-coding `main`/`master` breaks repos with other defaults:** resolve the default branch dynamically and pass explicit `--base`/`--head` refs.
- **Branch ancestry is cheap to verify before `gh pr create` and expensive after:** run `branch_base_check.sh` before opening a PR.
- **`REVIEW_STALE` is unlanded work, not garbage:** never auto-delete it.
- **Shared epics should sync with merge commits:** cascading rebases rewrite history for collaborators.

## Exit Checklist

- [ ] Branching strategy and parent base ref match the repository's topology.
- [ ] Branch names follow the naming rules and include ticket/issue IDs when available.
- [ ] Parent lineage verified with `branch_base_check.sh` before PR creation.
- [ ] User approved any prune, branch deletion, rebase, or force-push action.
- [ ] Stacked-chain updates were propagated to dependent branches and tests re-run.

## Maintenance Guide

- Update this skill if branching conventions, parent-selection rules, or bundled script flags change.
- Keep `git-merge-strategies`, `git-merge-conflicts`, and `github` routing aligned with this skill without duplicating full procedures.
- Re-validate `evals/skills/git-branch-strategies/evals.json` with `python3 scripts/evals.py evals/skills/git-branch-strategies/evals.json --mode schema` after editing the description or workflow steps.
