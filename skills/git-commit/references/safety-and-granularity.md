# Safety, Hygiene & Granularity Rules

Timeless reference rules for deciding **WHAT** belongs in a commit and **HOW** to stage and structure it. Commit message format and wording rules are intentionally excluded (see `git-commit-message`).

---

## 1. Repository-State Blockers

Do not run a normal commit when any of the following is active:

| State | Risk | Action |
|---|---|---|
| Merge / rebase / cherry-pick / revert / bisect / `am` in progress | Creating a normal commit or staging blindly breaks the operation | Stop and route to `git-merge-conflicts` (`merge_state.sh`) |
| Unmerged / conflict paths (`UU`, `AA`, `DD`, `AU`, `UA`, `DU`, `UD`) | Commits unresolved conflict markers into history | Stop and resolve conflicts first |
| Detached HEAD | Commit is not attached to any branch and is easy to lose | Confirm intentional detached commit or create/switch branch first |
| Directly on default branch (`main` / `master`) | Bypasses PR/review workflow if branch protection or feature-branch flow is expected | Warn and confirm before committing directly |
| Missing `user.name` / `user.email` | Commit fails or records wrong author identity | Configure identity before committing |
| Branch behind upstream (`behind > 0`) | Commit diverges immediately from remote | Warn before committing; sync choice belongs to `git-merge-strategies` |

---

## 2. Atomicity & Commit Splitting Heuristics

A commit should represent **one logical, reviewable, reversible change**.

- **Simple set of changes**: create **one commit**. Do not artificially split a small, cohesive edit into micro-commits.
- **Large set of changes**: break the changes down into **grouped batches of relevant changes per commit**, ordered so each batch stays reviewable and coherent on its own where practical.

### Signs to batch into separate commits

- **Behavior + unrelated refactor**: Refactors bury functional changes during review and rollback.
- **Formatting / whitespace sweep + logic change**: Diffs become unreadable and blame history is lost.
- **Multiple independent bug fixes or features**: Reverting one forces reverting the others.
- **Dependency/lockfile bumps + feature code** (unless the feature requires that dependency).
- **Documentation or config cleanup unrelated to the active change**.
- **Single file mixing two concerns**: Use hunk-level staging (`git add -p -- <path>` or targeted patch application to the index).

### When to keep changes together

- Implementation + its directly corresponding tests.
- Renaming/moving a symbol + updating its callers so the commit does not break the build.
- Generated artifacts or lockfile updates strictly required by the changed source/manifest.

---

## 3. Default Scope & Staging Tactics

### When nothing is staged (`staged_count == 0`)

- Commit **only** the changes the assistant actually made during the current session by default.
- Leave pre-existing unstaged or untracked changes untouched unless the user explicitly asks to include them.
- If a file mixes pre-existing edits with assistant-made edits, stage only the assistant's hunks (`git add -p -- <path>` or `git apply --cached`).
- If you cannot tell whether a change was pre-existing or made in this session, flag it and ask the user instead of assuming it should be committed.

| Situation | Preferred Command / Pattern | Avoid |
|---|---|---|
| Known, reviewed set of files | `git add -- <path1> <path2>` | `git add -A`, `git add .` (when unreviewed/untracked files exist) |
| Mixed concerns within one tracked file | `git add -p -- <path>` (or `git apply --cached`) | Staging the entire file |
| Pre-staged file should wait for a later commit | `git restore --staged -- <path>` *(after user approval)* | `git reset` without explicit paths |
| File exists in both staged and unstaged sets | Inspect both `git diff --cached -- <path>` and `git diff -- <path>` | Assuming working-tree diff equals what will be committed |
| Untracked local scratch/env file | Leave untracked (or propose `.gitignore` separately) | Staging it or deleting it unasked |

---

## 4. What NOT to Commit (Triage Guide)

Snapshot scanner hits are **signals to inspect**, not automatic verdicts:

| Signal | Why Risky | Triage Question |
|---|---|---|
| Secrets, tokens, private keys, `.env` files | History leaks persist even after a later removal commit | Is it a real credential or a safe placeholder/fixture (e.g. `.env.example`)? |
| Conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`) | Breaks syntax and indicates incomplete merge | Is this literal marker text in a test fixture or an unresolved conflict? |
| Debug statements (`debugger`, `breakpoint()`, `pdb.set_trace`, stray `console.log`) | Breaks prod behavior or pollutes logs | Was this added intentionally (logging/test) or left over from debugging? |
| Large or binary files | Bloats git history permanently | Is this an intentional tracked asset, or build output/cache/dump? |
| Deleted or emptied files | Can break runtime imports, scripts, or docs | Are all callers/references updated or removed? |
| Executable mode changes (`100644` ↔ `100755`) | Accidental `chmod` churn or non-executable scripts | Was the permission change intentional? |
| Symlinks | Committing unintended absolute or broken targets | Is the symlink target relative, valid, and intended? |
| Whitespace / line-ending errors | Noisy diffs and CI lint failures | Should trailing whitespace or CRLF drift be cleaned up before committing? |

---

## 5. Commit Mode & Hook Mechanics

- **New commit (default)**: Safe on any working branch when history should advance normally.
- **`--amend`**: Only appropriate for rewriting the tip commit **before** it is pushed/shared. Warn before amending any commit with an upstream remote.
- **Hooks (`pre-commit`, `commit-msg`, etc.)**:
  - Hooks are part of repository policy — let them run.
  - Never pass `--no-verify` unless the user explicitly instructs it.
  - If a hook fails or auto-formats files, inspect the updated diff and re-verify before re-running `git commit`.
- **Co-author / attribution trailers**: Never add AI co-author trailers unless explicitly requested.
- **Pushing**: Separate action from committing; never chain `git push` automatically.
