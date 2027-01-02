---
name: git-commit-message
description: Use when drafting or checking Git commit subjects, bodies, or footers in Conventional Commit format.
user-invocable: false
disable-slash-command: true
---

# Git Commit Message

Use this skill to format Git commit messages according to the Conventional
Commits specification.

## When to Use

- Use when drafting or reviewing commit subjects, scopes, bodies, or issue footers.
- Use when deciding whether a fix on `main` or `master` uses `hotfix` instead of `fix`.
- Do NOT use for pre-commit auditing, staging, or splitting changes — route to `git-commit`.
- Do NOT use when continuing a conflicted replay (`git rebase --continue`, `git cherry-pick --continue`, or `git revert --continue`) — route to `git-merge-conflicts`.

```text
type(scope): subject
```

- `scope` is optional.
- `subject` is imperative, under 50 characters, and has no trailing period.
- Separate the subject and body with a blank line.
- Keep body lines under 72 characters and explain why rather than what.
- Add issue footers only when referenced: `Closes #n`, `Fixes #n`, or `Refs #n`.

Types:

| Type | Purpose |
|---|---|
| `feat` | New feature |
| `fix` | Bug fix |
| `hotfix` | Emergency fix on `main` or `master` |
| `docs` | Documentation |
| `style` | Format or whitespace only |
| `refactor` | Restructure without behaviour change |
| `perf` | Performance improvement |
| `test` | Tests |
| `chore` | Maintenance or dependencies |
| `ci` | CI/CD pipeline |
| `revert` | Revert a prior commit |

Use `hotfix` instead of `fix` for a fix on `main` or `master`.

## Constraints

- Subject must use imperative mood: `add`, not `added` or `adding`.
- Subject must not use backticks or a trailing period.
- Body must not restate the subject.
- Do not add co-author, signed-off-by, or AI attribution trailers unless explicitly requested.

## Examples

```text
feat(auth): add OAuth login
```

```text
refactor(api): split user and session handlers

- user handler was doing session management, violating SRP
- session state now lives in SessionStore, injected at startup

Closes #89
```

## Maintenance Guide

- Update this skill if repository commit-type conventions, length limits, or footer rules change.
- Re-validate `evals/skills/git-commit-message/evals.json` with `python3 scripts/evals.py evals/skills/git-commit-message/evals.json --mode schema` and `--mode triggers` (default `--runner dry-run`) after edits; verify trigger routing with `--runner agy|claude` or manual review.

## References

- [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) (verified 2027-01-02) — upstream specification for `type(scope): subject` structure and footers. Local repository extensions not required by the upstream spec: `hotfix` replacing `fix` on `main`/`master`, 50/72 subject/body length caps, no backticks or trailing period in subjects, and no AI attribution/co-author trailers unless explicitly requested.
