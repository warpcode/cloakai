---
name: agent-global-rules
description: Requirements and standards for authoring or editing global, repo-root, and directory-scoped AI memory files (AGENTS.md, CLAUDE.md, GEMINI.md, .github/copilot-instructions.md).
applyTo: "**/AGENTS.md, **/CLAUDE.md, **/GEMINI.md, **/.github/copilot-instructions.md"
trigger: glob
globs: "**/AGENTS.md, **/CLAUDE.md, **/GEMINI.md, **/.github/copilot-instructions.md"
---

# Agent Global & Root Rules Authoring Instructions

Follow these requirements whenever creating, updating, or reviewing **always-on global, repo-root, or directory-scoped memory files** (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`). For conditional/path-scoped rules (`rules/*`, `*.instructions.md`, `*.mdc`), use [`agent-rules.instructions.md`](agent-rules.instructions.md) instead.

## 1. Keep Global Memory Separate from Scoped Rules

Because these files load on every turn across matching sessions, only include baseline context that truly applies everywhere:

| Belongs Here | Move Elsewhere |
|---|---|
| Universal safety & approval guardrails | File-type or path-specific conventions → scoped rule ([`agent-rules.instructions.md`](agent-rules.instructions.md)) |
| Repo layout, key entry points, build/test commands | Multi-step runbooks & tool workflows → Skill (`SKILL.md`) |
| Cross-cutting conflict hierarchy & source-of-truth order | Deterministic allow/block checks or formatters → Lifecycle hook (e.g. Claude Code `PreToolUse` / `PostToolUse`) |
| High-signal routing pointers to skills/docs | Large templates, schemas, or example code → link instead of pasting |

## 2. Recognized Locations & Format

| Scope | File Paths |
|---|---|
| **User / Global** | `~/.agents/AGENTS.md` (local convention; sync/symlink to tool paths), `~/.codex/AGENTS.md`, `~/.claude/CLAUDE.md`, `~/.gemini/GEMINI.md`, `~/.copilot/copilot-instructions.md` |
| **Repo Root** | `AGENTS.md`, `CLAUDE.md`, `CLAUDE.local.md`, `.claude/CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md` |
| **Subdirectory (hierarchical)** | `<dir>/AGENTS.md` (also read by Codex and Copilot coding agent / VS Code), `<dir>/CLAUDE.md`, `<dir>/GEMINI.md` |

- **Plain Markdown only.** Do NOT add trigger/glob frontmatter (`applyTo`, `globs`, `paths`, `trigger`, `alwaysApply`).
- **Never place** `AGENTS.md`, `CLAUDE.md`, or `GEMINI.md` inside `rules/*` directories.
- **Single source of truth.** Prefer `AGENTS.md` for shared cross-agent rules; keep tool-specific files (`CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`) limited to genuinely tool-specific differences or pointers to `AGENTS.md`. Claude Code does not read `AGENTS.md` natively — make `CLAUDE.md` import it with `@AGENTS.md`.
- **Subdirectory files are deltas.** Only document constraints that override or extend parent directory rules; do not repeat root content.

## 3. Writing Requirements

- **Optimize ruthlessly for token cost.** Every line consumes context on every turn. Delete prose, history, and rationale that does not change agent behavior.
- **Make directives verifiable.** State exact commands, paths, and invariants (e.g., "Run `go test ./...` before committing"), not vague advice ("write good code").
- **Use explicit negative constraints** for non-negotiables: state `Do NOT ...` and name the required alternative.
- **Use the pointer pattern.** Link canonical docs, ADRs, or skill names instead of duplicating their contents.
- **No secrets or credentials.** Never include tokens, keys, `.env` values, or secret-shaped literals.
- **Respect precedence:** Files in scope are concatenated, not replaced; on conflict the more specific / later-loaded file generally wins (path-scoped rule > subdirectory > repo root > global). Exact behavior varies per tool.

## 4. Size & Context Budgets

| File / Platform | Limit |
|---|---|
| **Antigravity (`AGENTS.md` / `GEMINI.md`)** | `<= 12,000` characters per rule file |
| **Codex (`AGENTS.md`)** | `32 KiB` combined across loaded files by default (`project_doc_max_bytes`) |
| **Claude Code (`CLAUDE.md`)** | `< 200` lines |
| **Cross-agent root (`AGENTS.md`, `copilot-instructions.md`)** | Target `< 200` lines; split details into linked docs or skills |

## 5. Validation Checklist

Before finishing any global/root memory file edit:

- [ ] Located at a recognized global, root, or subdirectory path (not inside `rules/*`).
- [ ] Plain Markdown with no trigger/glob frontmatter (`applyTo`, `globs`, `paths`, `trigger`, `alwaysApply`).
- [ ] Every line applies broadly to that scope; file-specific or procedural guidance moved to a scoped rule or skill.
- [ ] No duplication of parent-level rules or linked docs.
- [ ] Directives are concrete, verifiable, and free of secrets.
- [ ] Within the platform's byte/line budget.
- [ ] Run `python3 skills/ai-authoring/scripts/validate_rules.py <path-to-file>` where supported.
