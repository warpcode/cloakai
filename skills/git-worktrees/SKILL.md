---
name: git-worktrees
description: >
  Use when creating, inspecting, validating in, or cleaning up isolated Git
  worktrees and workspace isolation.
user-invocable: false
disable-slash-command: true
---

# Git Worktrees & Workspace Isolation

Guide for detecting existing workspace isolation, selecting native worktree tools vs. manual Git worktrees, verifying `.gitignore` safety, and managing worktrees via bundled scripts.

> **Core principle:** Detect existing isolation first. Prefer native harness worktree tools when available; fall back to manual Git worktrees only when no native tool exists.

## When to Use

- Use when creating an isolated worktree or branch workspace for a task.
- Use when inspecting, pruning, or removing existing worktrees.
- Use when running builds or tests inside an isolated worktree.
- Use when verifying `.gitignore` safety for project-local worktree directories.
- Do NOT use for branch topology, parent selection, or naming — route to `git-branch-strategies`.
- Do NOT use for syncing or merging a PR branch — route to `git-merge-strategies`.
- Do NOT use for generic Git CLI syntax or recovery recipes — route to `git-cli`.

## Prerequisites

- `git` CLI available in a repository with at least one commit.
- A native harness worktree tool when available (preferred over raw `git worktree add`).

## Isolation Detection & Submodule Guard

Check whether the current directory is already an isolated linked worktree before creating anything:

```bash
GIT_DIR=""; GIT_COMMON=""; BRANCH=""
GIT_DIR_RAW=$(git rev-parse --git-dir 2>/dev/null) \
  && GIT_DIR=$(CDPATH="" cd -- "$GIT_DIR_RAW" && pwd -P)
GIT_COMMON_RAW=$(git rev-parse --git-common-dir 2>/dev/null) \
  && GIT_COMMON=$(CDPATH="" cd -- "$GIT_COMMON_RAW" && pwd -P)
BRANCH=$(git branch --show-current 2>/dev/null || true)
```

**Submodule guard:** `GIT_DIR != GIT_COMMON` is also true inside Git submodules. Verify you are not in a submodule before concluding you are in a worktree:

```bash
# Non-empty output means you are in a submodule, not a linked worktree
git rev-parse --show-superproject-working-tree 2>/dev/null
```

- **If `GIT_DIR != GIT_COMMON` (and not a submodule):** Already in a linked worktree. Do not create a second nested worktree. Note whether `HEAD` is on a branch or detached.
- **If `GIT_DIR == GIT_COMMON` (or inside a submodule):** In a normal repo checkout. Confirm workspace isolation preference before creating a worktree unless instructions already declare one.

## Native Tools vs. Manual Git Worktree Fallback

### Native Worktree Tools Preference

If your harness provides a native worktree tool (e.g., `EnterWorktree`, `WorktreeCreate`, `/worktree`, or `--worktree`), use it rather than running `git worktree add` directly. Native tools manage directory placement, branch creation, and cleanup; bypassing them creates phantom state the harness cannot track.

### Manual Git Worktree Fallback

When no native worktree tool is available, follow this directory selection priority:

1. Declared worktree directory preference in repo/user instructions (use without asking).
2. Existing project-local worktree directory (`.worktrees` takes precedence over `worktrees` if both exist).
3. Default to `.worktrees/` at the project root (or `/tmp/wt-<branch>` when external isolation is preferred).

#### Safety Verification & `.gitignore` Gate

For project-local worktree directories, verify the directory is ignored before creating the worktree:

```bash
git check-ignore -q .worktrees 2>/dev/null || git check-ignore -q worktrees 2>/dev/null
```

If not ignored, add the directory to `.gitignore` and commit that change before creating the worktree so worktree contents are never accidentally committed.

#### Manual Creation

```bash
worktree_path="$LOCATION/$BRANCH_NAME"
git worktree add "$worktree_path" -b "$BRANCH_NAME" <base-ref>
```

Avoid naming the variable `path`: in zsh `path` is tied to `PATH`, so assigning it immediately removes `git` from command lookup.

If `git worktree add` fails with a sandbox permission error, report the block and only retry outside the sandbox when authorized by the user.

## Bundled Scripts

Run bundled helper scripts relative to this skill's directory (`<skill-dir>/scripts/...`):

| Script | Purpose | Invocation |
|---|---|---|
| `@scripts/worktrees.sh` | Create, list, prune, or remove isolated worktrees | `bash <skill-dir>/scripts/worktrees.sh [-C\|--repo <dir>] [--create <branch>] [--base <ref>] [--path <dir>] [--no-fetch] [--remove <path>] [--prune] [--raw\|--raw-output] [-h\|--help]` |
| `@scripts/wt_test.sh` | Run a command or test suite inside a worktree with execution summary | `bash <skill-dir>/scripts/wt_test.sh <worktree-path> <command...>` |

For merging a base ref into a PR branch inside an isolated worktree, use the `git-merge-strategies` skill (`scripts/pr_sync.sh`), which delegates to these worktree helpers (override the helper location with `GIT_WORKTREES_SCRIPTS` only if needed).

### Common Invocations

```bash
# Create an isolated worktree for a branch from a specific base ref
bash <skill-dir>/scripts/worktrees.sh --create <branch> [--base <ref>] [--path <dir>]

# Offline / skip remote fetch during --create
bash <skill-dir>/scripts/worktrees.sh --create <branch> --base <ref> --no-fetch

# Inspect active and stale worktrees (dry-run by default; --prune removes stale metadata)
bash <skill-dir>/scripts/worktrees.sh [-C|--repo /path/to/repo] [--raw|--raw-output]
bash <skill-dir>/scripts/worktrees.sh --prune
bash <skill-dir>/scripts/worktrees.sh --help

# Remove a linked worktree (preserves dirty trees; --force is not supported)
bash <skill-dir>/scripts/worktrees.sh --remove <path>

# Forced removal of a dirty worktree requires explicit approval:
# git worktree remove --force <path>

# Execute tests or builds inside an isolated worktree
bash <skill-dir>/scripts/wt_test.sh <worktree-path> <command...>
```

> [!NOTE]
> **Sandbox Permissions**: If a sandboxed environment restricts `/tmp` or path globs during worktree creation or script execution, report the sandbox error to the user and only request elevated access when authorized.

## Quick Reference

| Situation | Action |
|---|---|
| Already in linked worktree | Skip worktree creation |
| Inside a submodule | Treat as normal checkout (submodule guard) |
| Native worktree tool available | Use native tool instead of `git worktree add` |
| No native tool available | Follow manual directory priority + `.gitignore` gate |
| `.worktrees/` and `worktrees/` both exist | `.worktrees/` wins |
| Directory not ignored | Add to `.gitignore` and commit before creating worktree |
| Permission error on create | Report sandbox block; retry outside sandbox only when authorized |
| Dirty worktree removal | `worktrees.sh --remove` refuses dirty trees; only use `git worktree remove --force` after explicit approval |

## Safety

- Confirm with the user before removing a linked worktree, pruning stale worktree metadata, or forcing removal of a dirty worktree.
- Never create nested worktrees when already inside a linked worktree.
- Verify the project-local worktree directory is ignored before creating a worktree.

## Gotchas

| Excuse | Reality |
|---|---|
| "Obviously not in a worktree — skip detection" | Harness isolation and submodules both fool eyeballing; run `GIT_DIR` vs `GIT_COMMON` and the submodule guard. |
| "`git worktree add` is faster than a native tool" | Bypassing native tools creates phantom state the harness cannot track or clean up. |
| "The worktree directory is surely ignored already" | Always verify with `git check-ignore`; an unignored worktree commits the whole checkout. |
| "Any directory name works" | Explicit instructions beat project-local `.worktrees/`, which beats `worktrees/`. |
| "The workspace is fresh — baseline tests can wait" | A dirty baseline makes later failures ambiguous; verify baseline health early. |

## Exit Checklist

- [ ] Confirmed whether the current checkout is already an isolated worktree (and not a submodule).
- [ ] Used a native worktree tool when available; otherwise followed directory priority and `.gitignore` gate.
- [ ] Worktree directory is ignored before creation.
- [ ] User approved any removal, prune, or forced cleanup.
- [ ] Any tests or builds ran inside the isolated worktree.

## Maintenance Guide

- Update this skill if `scripts/worktrees.sh` or `scripts/wt_test.sh` change flags, defaults, or output format, or when harness-native worktree tooling changes.
- Keep `git-merge-strategies` (`pr_sync.sh`) and other Git skill routing aligned with this skill without duplicating worktree procedures.
- Re-validate `evals/skills/git-worktrees/evals.json` with `python3 scripts/evals.py evals/skills/git-worktrees/evals.json --mode schema` after editing the description or workflow steps.
