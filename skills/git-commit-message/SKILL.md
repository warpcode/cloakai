---
name: git-commit-message
description: >
  Format Git commit messages using the Conventional Commit format. Use when
  drafting or checking commit subjects, bodies, or footers.
user-invocable: false
disable-slash-command: true
---

# Git Commit Message

Use this skill to format Git commit messages according to the Conventional
Commits specification.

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
