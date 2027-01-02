---
name: agent-commands
description: Use when creating, validating, or migrating slash commands or .prompt.md files.
user-invocable: false
disable-slash-command: true
---

# Slash Command Structure & Migration

Deprecation status and conversion guide for moving legacy standalone command files to Agent Skills, plus schemas for the two active standalone command/workflow formats (OpenCode commands and Claude Code scripted JS workflows). For container selection, see `../agent-skills/SKILL.md#artifact-decision-matrix`. For prompt body craft, see `../agent-prompts/SKILL.md`.

`../agent-skills/SKILL.md#invocation-control` is the single source of truth for mapping manual-only or model-only invocation behavior to target keys — avoid duplicating exact skill frontmatter key names here.

## When to Use

- Use when migrating deprecated standalone command files (`.prompt.md`, `.agents/workflows/*.md`, `.claude/commands/*.md`, `.cursor/commands/*.md`, `.codex/prompts/*.md`, `.gemini/commands/*.toml`) into Agent Skills.
- Use when authoring or auditing active `.opencode/commands/*.md` commands or `.claude/workflows/*.js` scripted workflows.
- Do NOT use for general `SKILL.md` package layout or evals — route to `agent-skills`.
- Do NOT use for custom subagent schemas — route to `agent-subagents`.
- Do NOT use for prompt body structure — route to `agent-prompts`.

## Status & Conversion Matrix

| Harness | Status | From | To |
|---|---|---|---|
| **Google Antigravity** | Deprecated | `.agents/workflows/<name>.md` | `.agents/skills/<name>/SKILL.md` (`../agent-skills/SKILL.md#google-antigravity`) |
| **Claude Code** | Merged (legacy) | `.claude/commands/<name>.md` | `.claude/skills/<name>/SKILL.md` (`../agent-skills/SKILL.md#claude-code`) |
| **VS Code / Copilot** | Deprecated | `.github/prompts/<name>.prompt.md` | `.github/skills/<name>/SKILL.md` (`../agent-skills/SKILL.md#github-copilot--vs-code`) |
| **Cursor** | Deprecated | `.cursor/commands/<name>.md` | `.cursor/skills/<name>/SKILL.md` (`../agent-skills/SKILL.md#cursor`) |
| **OpenAI Codex** | Deprecated & Removed | `.codex/prompts/<name>.md`, `~/.codex/prompts/` | `.agents/skills/<name>/SKILL.md` or `.codex/skills/<name>/SKILL.md` (`../agent-skills/SKILL.md#openai-codex--chatgpt`) |
| **Gemini CLI** | Deprecated | `.gemini/commands/<name>.toml` | `.agents/skills/<name>/SKILL.md` (`../agent-skills/SKILL.md#google-antigravity`) |
| **OpenCode** | Active (optional) | `.opencode/commands/<name>.md` | `.opencode/skills/<name>/SKILL.md` (`../agent-skills/SKILL.md#opencode`) |
| **Nous Hermes** | Unified on Skills | `skills/<name>/SKILL.md` | `../agent-skills/SKILL.md#nous-hermes-agent` |

## Standard Conversion Steps

1. **Relocate into a skill folder**: Move `<command-dir>/<name>.<ext>` into `<skill-dir>/<name>/SKILL.md` (`../agent-skills/SKILL.md#package-layout`, `../agent-skills/SKILL.md#platform-locations`); remove or archive the old file to avoid duplicate slash entries.
2. **Normalize metadata**: Add lowercase hyphenated `name` (matching the folder) and a minimal `description` (`../agent-skills/SKILL.md#frontmatter--naming`).
3. **Preserve manual / slash-only invocation**: Apply the harness's manual-only setting from `../agent-skills/SKILL.md#invocation-control` so side-effecting commands are not auto-invoked.
4. **Adapt syntax & unsupported keys**: Strip or relocate command-only keys and update placeholders per the harness notes below; extract bulky content into `references/`, `scripts/`, or `templates/` (`../agent-skills/SKILL.md#package-layout`).

## Per-Harness Conversion Details

### Google Antigravity
- **Paths**: Workspace `.agents/workflows/` (legacy `.agent/workflows/`, `_agents/workflows/`) or global `~/.gemini/config/workflows/`, `~/.gemini/antigravity/global_workflows/` → `.agents/skills/<name>/SKILL.md` or `~/.gemini/config/skills/<name>/SKILL.md`.
- **Keys**: Remove `mode`, `temperature`, `max_turns`, `capabilities.*`, and `inheritCustomizations`; move isolated tool/model policies to `../agent-subagents/SKILL.md#google-antigravity` if needed.

### Claude Code
- **Paths**: Global `~/.claude/commands/` → `~/.claude/skills/<name>/SKILL.md`. Flatten `/dir:name` subdirectories or package them as a plugin.
- **Keep**: `argument-hint`, `allowed-tools`, `model`, `effort`, `context: fork`, `paths`, and body substitutions (`$ARGUMENTS`, `$1..$N`, `` !`cmd` ``). Leave `.claude/workflows/*.js` as scripted JS workflows (see below).

### VS Code / GitHub Copilot
- **Paths**: Global `~/.config/Code/User/prompts/` → `~/.copilot/skills/<name>/SKILL.md`; strip the `.prompt.md` suffix.
- **Keys**: Drop `model`, `tools`, `agent`, `target`, and `handoffs`; move explicit `model`/`tools`/handoff overrides to a custom agent (`../agent-subagents/SKILL.md#github-copilot--vs-code`) if needed.
- **Variables**: Keep `${workspaceFolder}`, `${file}`, `${selectedText}`; replace `#file:` refs with relative links to bundled files.

### Cursor
- **Paths**: Global `~/.cursor/commands/` → `~/.cursor/skills/<name>/SKILL.md`; keep the body verbatim.
- **Keys**: Drop `argument-hint` and `allowed-tools`.

### OpenAI Codex / ChatGPT
- **Paths**: Global `~/.codex/prompts/<name>.md` → `~/.agents/skills/<name>/SKILL.md` or `~/.codex/skills/<name>/SKILL.md`.
- **Keys & placeholders**: Keep strict agentskills.io metadata; drop `argument-hint`; refactor `$ARGUMENTS`, `$1..$9`, and `$UPPERCASE_NAME` into natural-language instructions.
- **Invocation**: Apply Codex's manual-only policy from `../agent-skills/SKILL.md#invocation-control` (explicit `$<name>` / `/skills` invocation).

### Gemini CLI
- **Format**: Convert `.toml` (`description`, `prompt`) into `SKILL.md` YAML frontmatter + Markdown body; flatten `/dir:name` subdirectories into hyphenated folder names.
- **Placeholders**: Replace `{{args}}` with `$ARGUMENTS` or natural-language instructions.

### OpenCode
- **When to convert**: Keep `.opencode/commands/` for manual macros needing `$1..$n`, `!<cmd>`, or `agent`/`model`/`subtask` overrides (see Active Command Formats below).
- **When migrating to a skill**: Strip `agent`, `model`, and `subtask`; bundle supporting files under `.opencode/skills/<name>/`.

### Nous Hermes Agent
- Already unified on `skills/<name>/SKILL.md`; no file conversion required.

## Active Command Formats

### OpenCode Commands
- Docs: <https://opencode.ai/docs/commands/>
- **Locations**: Workspace `.opencode/commands/<name>.md`, global `~/.config/opencode/commands/<name>.md`, or `opencode.json` `command` map (`description`, `template`, `agent`, `model`, `subtask`). Project definitions override global on name collisions.
- **Markdown keys**: `description`, `agent`, `model`, `subtask: true` (isolated child session returning summary only).
- **Placeholders**: `$ARGUMENTS`, `$1..$n` (**greedy highest positional rule**: highest `$n` consumes position `$n` plus all remaining args; if no placeholders appear, OpenCode auto-appends user args), and `@path` file inclusion.
- **Pre-execution shell injection**: `!<cmd>` (no backticks). **MUST be strictly static and read-only** (e.g. `!git diff --staged`). **MUST NOT** interpolate `$ARGUMENTS` or `$1..$n` (quoted or unquoted) inside `!<cmd>`, because OpenCode substitutes placeholders before shell parsing. Consume user arguments only in the Markdown prompt body (or let the agent invoke a bundled argv-validated script via its tool runner rather than `!<cmd>`).

### Claude Code Scripted JS Workflows
- Docs: <https://code.claude.com/docs/en/workflows>
- **Locations**: Workspace `.claude/workflows/<name>.js` or global `~/.claude/workflows/<name>.js`; invoked via `/workflows`.
- **Runtime**: Sandboxed (no dynamic `import()`), max **16 concurrent** / **1,000 runs**.
- **Contract**: Exports `meta = { name, description }`; exposes `args`, `agent(prompt, {schema, label, phase, model, tools})` (returns `null` on failure — filter with `.filter(Boolean)`), `pipeline(items, ...stages)`, `parallel(thunks)`.

## Maintenance Guide

- Re-verify harness deprecation status, active command syntax, and upstream documentation links when any supported platform updates its command or workflow format.
- Keep `../agent-skills/SKILL.md#invocation-control` as the single source of truth for invocation keys rather than copying frontmatter keys here.
- Re-validate `evals/skills/agent-commands/evals.json` with `python3 scripts/evals.py evals/skills/agent-commands/evals.json --mode schema` and `--mode triggers` (default `--runner dry-run`) after editing this skill.

## References

- **Google Antigravity**: [Workflows to skills migration](https://antigravity.google/docs/migration/workflows-to-skills) · [Legacy workflows docs](https://antigravity.google/docs/ide/workflows/#workflows)
- **Claude Code**: [Skills (merged commands)](https://code.claude.com/docs/en/skills) · [Commands](https://code.claude.com/docs/en/commands) · [Scripted workflows](https://code.claude.com/docs/en/workflows)
- **VS Code / GitHub Copilot**: [Prompt files (legacy/migration)](https://code.visualstudio.com/docs/agent-customization/prompt-files) · [Agent skills](https://code.visualstudio.com/docs/copilot/customization/agent-skills)
- **Cursor**: [Skills (commands migration)](https://cursor.com/docs/context/skills) · [Legacy commands](https://cursor.com/docs/agent/chat/commands)
- **OpenAI Codex / ChatGPT**: [Custom prompts (deprecated)](https://learn.chatgpt.com/docs/custom-prompts) · [Build skills](https://learn.chatgpt.com/docs/build-skills)
- **Gemini CLI**: [Gemini CLI transition notice](https://geminicli.com/docs/) · [Legacy TOML custom commands](https://geminicli.com/docs/cli/custom-commands) · [Antigravity CLI](https://antigravity.google/docs/cli)
- **OpenCode**: [Commands (active)](https://opencode.ai/docs/commands/) · [Skills](https://opencode.ai/docs/skills/)
- **Nous Hermes Agent**: [Creating skills](https://hermes-agent.nousresearch.com/docs/developer-guide/creating-skills)
