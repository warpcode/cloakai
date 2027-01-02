---
name: agent-rules
description: Use when writing or validating rules/instructions (AGENTS.md, CLAUDE.md, .instructions.md, .mdc).
user-invocable: false
disable-slash-command: true
---

# Rules & Instructions Structure

Structural guide for persistent rule and instruction files: paths, extensions, frontmatter dialects, budgets, and precedence. Persistent rules supply **always-on (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`), path-scoped (`applyTo:`/`globs:`/`paths:`), or model-decision context**. Rules *guide* probabilistically; deterministic enforcement belongs in `agent-hooks` — see `../agent-skills/SKILL.md#artifact-decision-matrix` and `../agent-hooks/SKILL.md` (for simulating path-scoped rules via hooks). For prompt body craft, see `../agent-prompts/SKILL.md`.

## When to Use

- Use when authoring, validating, or migrating persistent rule and instruction files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.instructions.md`, `.mdc`, `.agents/rules/*.md`).
- Use when checking frontmatter dialects, scope precedence, or platform character/line budgets.
- Do NOT use for deterministic lifecycle gates or formatters — route to `agent-hooks`.
- Do NOT use for on-demand multi-file skill packages — route to `agent-skills`.
- Do NOT use for prompt body structure — route to `agent-prompts`.

## Platform Matrix

| Platform | Workspace Path | Global Path | Extension | Frontmatter Dialect |
|---|---|---|---|---|
| **Copilot / VS Code** | `.github/instructions/`, `.github/copilot-instructions.md`, `AGENTS.md` | VS Code Settings / `~/.copilot/` | `.instructions.md` | `applyTo:`, `description:`, `excludeAgent:` |
| **Cursor** | `.cursor/rules/`, `.cursorrules` *(legacy)* | Settings > User Rules | `.mdc` *(mandatory)* | `globs:`, `description:`, `alwaysApply:` |
| **Antigravity** | `.agents/rules/`, `GEMINI.md`, `AGENTS.md` | `~/.gemini/GEMINI.md`, `~/.gemini/config/rules/` | `.md` | `trigger:` / `activation:`, `globs:`, `description:` |
| **Claude Code** | `.claude/rules/`, `CLAUDE.md` | `~/.claude/CLAUDE.md`, `~/.claude/rules/` | `.md` | `paths:` (omitted = always on) |
| **OpenAI Codex** | `.codex/rules/*.rules`, `AGENTS.md` | `~/.codex/rules/`, `~/.codex/config.toml` | `.rules`, `.md` | Policy DSL; simulated via hooks |
| **OpenCode** | `AGENTS.md`, `opencode.json` (`instructions`) | `~/.config/opencode/AGENTS.md` | `.md`, `.json` | Multi-file glob array; plugin hooks |
| **Hermes Agent** | `AGENTS.md`, `.hermes.md`, `AGENTS.override.md` | `SOUL.md`, `~/.hermes/` | `.md` | Layered prompt hierarchy |

## Cross-Platform Dialect Mapping

Prefer one platform dialect per file. The only supported shared-file mix is pairing Copilot `applyTo` with Antigravity `trigger: glob` and comma-separated string `globs` (never add Cursor `alwaysApply` or Claude Code `paths`).

| Behavior | Copilot / VS Code | Cursor (`.mdc`) | Antigravity (`.md`) | Claude Code (`.md`) |
|---|---|---|---|---|
| **Path-scoped** | `applyTo: "src/api/**/*.ts"` | `globs: "src/api/**/*.ts"` + `alwaysApply: false` | `trigger: glob` + `globs: "..."` | `paths: ["src/api/**/*.ts"]` |
| **Always active** | `applyTo: "**"` (or root file) | `alwaysApply: true` | `trigger: always_on` | *(omit `paths` key)* |
| **Model decision** | `description: "..."` | `description: "..."` + `alwaysApply: false` | `trigger: model_decision` + `description: "..."` | *(use skill or root `CLAUDE.md`)* |
| **Manual / @mention** | UI attach menu | `alwaysApply: false` (no `globs`/`description`) | `trigger: manual` | *(reference path)* |
| **Agent exclusion** | `excludeAgent: "coding-agent"` | — | — | — |

## Platform Schemas, Quirks & Budgets

### GitHub Copilot / VS Code
- Docs: <https://code.visualstudio.com/docs/agent-customization/custom-instructions>
- Scoped files under `.github/instructions/` MUST end with `.instructions.md` (lowercase hyphenated stem).
- `excludeAgent`: `"code-review"` or `"coding-agent"`.
- `.github/copilot-instructions.md` applies repo-wide (keep concise; Copilot code-review caps at ~4,000 chars); `AGENTS.md` resolves nearest-wins. Target `< 300` lines per `.instructions.md`.

### Cursor
- Docs: <https://cursor.com/docs/rules>
- **Mandatory `.mdc` extension** — plain `.md` files in `.cursor/rules/` are completely ignored.
- 4-way activation matrix: `alwaysApply: true` = Always Active; `false` + `globs` = Auto-Attach; `false` + `description` = Apply Intelligently; `false` alone = Manual `@rule`. Target `< 500` lines.

### Google Antigravity
- Docs: <https://antigravity.google/docs/rules-workflows/#workspace-rules>
- Modular `.agents/rules/*.md` (also `.agent/rules/`, `.gemini/rules/`): `trigger` / `activation` in `always_on | glob | model_decision | manual`; `globs` / `glob_pattern` required for `glob`; `description` required for `model_decision`.
- Directory `GEMINI.md` / `AGENTS.md` (no frontmatter): walks upward from CWD to repo root, concatenating files. Supports `@path` inlining; deduplicated by canonical resolved path (symlink-safe).
- **Hard cap**: `12,000` characters per rule file.

### Claude Code
- Docs: <https://docs.anthropic.com/en/docs/claude-code>
- `.claude/rules/*.md`: `paths` restricts loading; omitting `paths` makes the rule always on.
- `CLAUDE.md` walks upward from CWD to git root (broadest first, most specific last). `@path` imports recurse up to depth **4**. Target `< 200` lines per `CLAUDE.md` and rule file.

### OpenAI Codex / ChatGPT
- Docs: <https://learn.chatgpt.com/docs/agent-configuration/rules>
- **Workspace trust required**: project `.codex/` rules and hooks are ignored in untrusted workspaces.
- `.codex/rules/*.rules` uses policy DSL (`policy tool_execution { deny pattern "rm -rf *", prompt pattern "git push*", require_approval true }`); explicit `deny` overrides `allow`.
- Simulate path-scoped markdown rules via `hooks.json` (`../agent-hooks/SKILL.md`).

### OpenCode
- Docs: <https://opencode.ai/docs/configuration>
- Uses `AGENTS.md` (`CLAUDE.md` fallback), plus `opencode.json` `instructions: ["docs/arch.md", ".github/instructions/*.instructions.md"]` (local files, globs, or URLs) and `permission` map.
- Simulate dynamic path-scoped rule injection with `@opencode-ai/plugin` (`../agent-hooks/SKILL.md`).

### Nous Hermes Agent
- Docs: <https://hermes-agent.nousresearch.com/docs/>
- Strict assembly precedence: `SOUL.md` (persona) > `.hermes.md` > `AGENTS.override.md` (gitignored personal overrides) > `AGENTS.md` > `CLAUDE.md` > `.cursorrules`.
- Walks `AGENTS.md` from git root **downward** to CWD so deeper directories refine/override parent rules.

## General Rules & Precedence

- **Scope hierarchy**: path-scoped rules > subdirectory `AGENTS.md` > root memory (`AGENTS.md`/`CLAUDE.md`/`.github/copilot-instructions.md`) > global defaults (`~/.agents/AGENTS.md`, `~/.gemini/GEMINI.md`). Explicit negative constraints override permissive defaults.
- **Activation priority** (token economy): glob/path scoping > model decision > manual `@mention` > always-on (universal non-negotiables only).
- **Single-dialect frontmatter**: Do not mix keys from multiple platform dialects in the same file, except the Copilot `applyTo` + Antigravity `trigger: glob`/`globs` shared-file pairing noted above.
- **Stay within platform budgets**: Link canonical repo files instead of inlining large blocks so files stay inside each harness's character or line cap.

## Maintenance Guide

- Re-verify platform rule locations, frontmatter dialects, and character/line caps whenever a supported harness updates its instruction loader.
- Keep cross-links to `../agent-skills/SKILL.md#artifact-decision-matrix`, `../agent-hooks/SKILL.md`, and `../agent-prompts/SKILL.md` accurate.
- Re-validate `evals/skills/agent-rules/evals.json` with `python3 scripts/evals.py evals/skills/agent-rules/evals.json --mode schema` and `--mode triggers` (default `--runner dry-run`, which validates trigger-entry structure only — it does not enforce minimum counts or score recall/FPR) after edits.

## References

- **GitHub Copilot / VS Code**: [Custom instructions docs](https://code.visualstudio.com/docs/agent-customization/custom-instructions) (verified 2027-01-02)
- **Cursor**: [Rules docs](https://cursor.com/docs/rules) (verified 2027-01-02)
- **Google Antigravity**: [Workspace rules docs](https://antigravity.google/docs/rules-workflows/#workspace-rules) (verified 2027-01-02)
- **Claude Code**: [Claude Code docs](https://docs.anthropic.com/en/docs/claude-code) (verified 2027-01-02)
- **OpenAI Codex / ChatGPT**: [Agent configuration & rules](https://learn.chatgpt.com/docs/agent-configuration/rules) (verified 2027-01-02)
- **OpenCode**: [Configuration docs](https://opencode.ai/docs/configuration) (verified 2027-01-02)
- **Nous Hermes Agent**: [Hermes Agent docs](https://hermes-agent.nousresearch.com/docs/) (verified 2027-01-02)
