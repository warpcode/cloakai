---
name: agent-rules
description: Requirements and standards for authoring or editing modular/scoped AI rules files (for global or root memory files, see agent-global-rules.instructions.md).
applyTo: "**/instructions/*.md, **/*.instructions.md, **/.agents/rules/*.md, **/.claude/rules/*.md, **/.cursor/rules/*.mdc"
trigger: glob
globs: "**/instructions/*.md, **/*.instructions.md, **/.agents/rules/*.md, **/.claude/rules/*.md, **/.cursor/rules/*.mdc"
---

# Agent Rules Authoring Instructions

Follow these requirements whenever creating, updating, or reviewing a **modular/scoped rules file** (`rules/*`, `*.instructions.md`, `*.mdc`). For global or directory/root memory files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`), use [`agent-global-rules.instructions.md`](agent-global-rules.instructions.md) instead. For full platform schemas and budgets, consult [`skills/agent-rules/SKILL.md`](../skills/agent-rules/SKILL.md); for prompt body skeletons, see [`skills/agent-prompts/references/memory-and-rules.md`](../skills/agent-prompts/references/memory-and-rules.md).

## 1. Choose the Right Artifact First

Do NOT put everything into a rule file. Pick the narrowest mechanism that fits:

| Need | Artifact |
|---|---|
| Always-needed repo layout, bootstrap commands, non-negotiables | Root memory (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`) |
| Constraints that apply only when touching specific files | Path-scoped rule (`.instructions.md`, `.agents/rules/*.md`, `.claude/rules/*.md`, `.cursor/rules/*.mdc`) |
| Multi-step procedure, runbook, or on-demand domain knowledge | Skill (`SKILL.md`) |
| Deterministic binary block/allow or formatting check | Lifecycle hook (e.g. Claude Code `PreToolUse` / `PostToolUse`) |
| Heavy exploration or isolated context | Subagent |

## 2. Locations, Extensions, and Single-Dialect Rule

Match the target platform's exact path, extension, and frontmatter dialect:

| Platform | Workspace Path | Extension | Frontmatter Keys |
|---|---|---|---|
| **VS Code / Copilot** | `.github/instructions/` | `.instructions.md` | `applyTo:`, `description:`, optional `excludeAgent:` |
| **Google Antigravity** | `.agents/rules/` | `.md` | `trigger:` (`always_on` \| `glob` \| `model_decision` \| `manual`), `globs:`, `description:` |
| **Cursor** | `.cursor/rules/` | `.mdc` | `globs:`, `description:`, `alwaysApply:` |
| **Claude Code** | `.claude/rules/` | `.md` | `paths:` (omit for always-on) |

- **Keep dialects clean.** Prefer one platform dialect per file when targeting separate folders. When sharing a single rule file between VS Code Copilot and Antigravity, you may pair `applyTo` with `trigger: glob` and a comma-separated string `globs` (not a YAML list); avoid mixing Cursor (`alwaysApply`) or Claude Code (`paths`) keys into the same file.
- Keep `globs:` in Antigravity as a **comma-separated string** (e.g., `"**/*.ts, **/*.tsx"`), not a YAML array, to avoid unmarshaling errors.
- Use lowercase kebab-case filenames (e.g., `go.instructions.md`, `api-design.md`).
- User-level locations also exist: VS Code user-profile instructions folder (plus extra folders via `chat.instructionsFilesLocations`; optional `name:` key) and Claude Code `~/.claude/rules/`.
- Do **not** place global/root memory files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) inside `rules/*` — see [`agent-global-rules.instructions.md`](agent-global-rules.instructions.md).

## 3. Scoping & Activation Hierarchy

Choose the most restrictive activation mode that still fires reliably:

1. **Path/glob-scoped** (default choice) — attach only when matching files are read or edited. Keep globs narrow (e.g., `**/*.go`, `src/api/**/*.ts`, not `**/*`).
2. **Model-decision** — expose only a concise `description`; full body loads on demand.
3. **Manual (`@mention`)** — for specialized checklists invoked explicitly.
4. **Always-on** (last resort) — strictly for repo-wide non-negotiables.

Support varies: model-decision exists only in Antigravity (`trigger: model_decision`) and Cursor (`description` with no `globs`, `alwaysApply: false`); Claude Code rules are always-on or `paths`-scoped; Copilot instructions are `applyTo`-scoped or attached manually.

## 4. Writing Requirements

- **Make directives verifiable.** State concrete commands, types, filenames, or assertions instead of vague advice.
  - Bad: "Write clean code and test thoroughly."
  - Good: "Run `go vet ./...` and `go test ./...` before finishing Go edits."
- **Use explicit negative constraints** for hard boundaries: write `Do NOT ...` and name the required alternative, not "try to avoid...".
- **Use the pointer pattern.** Reference canonical files, specs, or templates instead of pasting large boilerplate blocks.
- **No secrets or credentials.** Never embed tokens, keys, `.env` values, or secret-shaped literals (e.g., `ghp_...`).
- **Respect precedence:** Files in scope are concatenated, not replaced; on conflict the more specific / later-loaded file generally wins (path-scoped rule > subdirectory > repo root > global), and higher-specificity `Do NOT` rules override permissive defaults. Exact behavior varies per tool.
- **Keep rules self-contained and concise.** Avoid duplicating instructions that already live in a higher-scope rule or linked skill.

## 5. Size & Token Budgets

Keep every scoped rule file under the target platform's budget:

| Platform | Target |
|---|---|
| **Antigravity (`.agents/rules/*.md`)** | `<= 12,000` characters (hard cap) |
| **Claude Code (`.claude/rules/*.md`)** | `< 200` lines |
| **GitHub Copilot (`.github/instructions/*.instructions.md`)** | `< 300` lines |
| **Cursor (`.cursor/rules/*.mdc`)** | `< 500` lines |

Only Antigravity's limit is enforced; the others are recommended targets. Copilot code review reads only the first ~4,000 characters of an instructions file — put critical review rules first.

If a rule grows past these limits, split it by sub-domain or move step-by-step procedures into a skill.

## 6. Validation Checklist

Before finishing any rule file edit:

- [ ] Correct directory, filename convention, and extension for the target platform.
- [ ] Valid YAML frontmatter in one platform dialect; the only allowed mix is Copilot `applyTo` + Antigravity `trigger: glob`/`globs` (never add `alwaysApply` or `paths`).
- [ ] Narrow, accurate glob pattern(s) tested against actual repo paths.
- [ ] Directives are concrete, verifiable, and free of vague filler or pasted boilerplate.
- [ ] No hardcoded secrets, tokens, or unapproved destructive command defaults.
- [ ] Within the target platform's character/line budget.
