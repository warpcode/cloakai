# Authoring Commands & Workflows

Commands and workflows are thin user- or agent-invocable `/name` entrypoints that bind parameters and dispatch to an Agent or Skill — see `../agent-skills/references/artifact-decision-matrix.md`.

For prompt body craft (goal scoping, negative constraints, output contracts), see `../agent-prompts/references/prompts.md`.

## Discovery & Location Matrix

| Platform | Workspace Path | Global Path | Invocation |
|---|---|---|---|
| **Google Antigravity** | `.agents/workflows/<name>.md` (or `.agents/commands/`) | `~/.gemini/antigravity/global_workflows/`, `~/.gemini/config/workflows/` | `/<name>` |
| **Claude Code** | `.claude/commands/<name>.md`, `.claude/workflows/<name>.js` | `~/.claude/commands/`, `~/.claude/workflows/` | `/<name>` (`/dir:name`), `/workflows` |
| **VS Code / Copilot** | `.github/prompts/<name>.prompt.md` (`chat.promptFilesLocations`) | `~/.config/Code/User/prompts/` | `/<name>` |
| **OpenCode** | `.opencode/commands/<name>.md`, `opencode.json` (`command`) | `~/.config/opencode/commands/` | `/<name>` |
| **Cursor** | `.cursor/commands/<name>.md`, `plugin.json` (`commands`) | `~/.cursor/commands/` | `/<name>` |
| **OpenAI Codex** | `.codex/prompts/<name>.md` (or `.codex/commands/`) | `~/.codex/prompts/` | `/<name>` or `/prompts:<name>` |
| **Gemini CLI** | `.gemini/commands/<name>.toml` | `~/.gemini/commands/` | `/<name>` (`/dir:name`) |
| **Nous Hermes** | `skills/<name>/SKILL.md` | `~/.hermes/skills/<name>/SKILL.md` | `/<skill-name>` |

Project-level commands override global definitions on name collisions.

## Parameter & Context Interpolation Standard

- **Full args**: `$ARGUMENTS` (or `{{args}}` in Gemini CLI).
- **Positional args**: `$1`, `$2`, ..., `$n` (use `${1:-default}` where supported).
- **Interactive inputs**: `${input:var:placeholder}` (Copilot/VS Code).
- **File inclusions**: `@path` / `@file`.
- **Pre-execution shell injection**: `` !`cmd` `` (or OpenCode `!<cmd>`). **MUST be read-only inspection only** (e.g. `` !`git diff --staged` ``) and **MUST NOT** interpolate unquoted user args (`$ARGUMENTS`, `$1..$9`, `{{args}}`).

## Platform Dialect Deltas

### Google Antigravity
- Docs: <https://antigravity.google/docs/ide/workflows/#workflows>
- Legacy fallback paths: `.agent/workflows/`, `_agents/workflows/`. **12,000-character cap** per file.
- Keys: `name`, `description`, `argument-hint`, `mode` (`workflow` | `subagent` | `prompt`), `model`, `temperature`, `max_turns`, `user-invocable`, `inheritCustomizations`, `capabilities.{allowed_tools, allowed_skills, allowed_mcp_servers, allowed_bash_commands}`.
- Variables: `$SELECTION`, `$FILE` / `$CURRENT_FILE`, `$ARGUMENTS` / `{{args}}`, `$1..$n`, `@path`, `` !`cmd` ``.

### Claude Code
- Docs: <https://code.claude.com/docs/en/commands>, <https://code.claude.com/docs/en/workflows>
- Subdirectory namespacing: `.claude/commands/git/review.md` → `/git:review`.
- Markdown keys: `description`, `argument-hint`, `allowed-tools`, `model`, `effort` (`low|medium|high|max`), `disable-model-invocation`, `context: fork`, `subagent-type`, `visible: false`, `paths`.
- **Scripted JS workflows (`.claude/workflows/<name>.js`)**: sandboxed (no dynamic `import()`), max **16 concurrent** / **1,000 runs**. Exports `meta = { name, description }`; exposes `args`, `agent(prompt, {schema, label, phase, model, tools})` (returns `null` on failure — filter with `.filter(Boolean)`), `pipeline(items, ...stages)`, `parallel(thunks)`. Starter template: `templates/commands/scripted-workflow.js`.

### VS Code / GitHub Copilot
- Docs: <https://code.visualstudio.com/docs/agent-customization/prompt-files>
- Mandatory `.prompt.md` suffix.
- Keys: `name`, `description`, `argument-hint`, `agent` (`ask|plan|edit|agent` or custom agent), `model` (string or fallback array), `tools`, `target`, `handoffs: [{label, agent, prompt, send, model}]` (`send: false` pre-fills for review).
- Variables & context: `${input:var:placeholder}`, `${selection}`, `${file}`, `${file:path}`, `${command:id}`, `#file:`, `#codebase`, `#changes`, `#terminal`.

### OpenCode
- Docs: <https://opencode.ai/docs/commands/>
- Also configurable via `opencode.json` `command` map (`description`, `template`, `agent`, `model`, `subtask`).
- Keys: `description`, `agent`, `model`, `subtask: true` (isolated child session returning summary only).
- **Greedy highest positional rule**: highest `$n` consumes position `$n` plus all remaining args; if no placeholders appear, OpenCode auto-appends user args. Shell injection uses `!<cmd>` (no backticks).

### Cursor
- Docs: <https://cursor.com/docs/reference/plugins#cursor-plugin-component-discovery>
- Symlinks are **not** followed in plugin component discovery.
- Keys: `name`, `description`, `argument-hint`, `user-invocable: false`, `allowed-tools`.
- Mentions/vars: `@File`, `@Folder`, `@Codebase`, `@Git`, `@Terminal`, `@Chat`, `@Docs`, `@Web`, `$SELECTION`, `${VAR_NAME}`.

### OpenAI Codex / ChatGPT
- Docs: <https://learn.chatgpt.com/docs/build-skills>
- Keys: `description`, `argument-hint`, `allowed-tools`.
- Placeholders: `$ARGUMENTS`, `$1..$9`, `$UPPERCASE_NAME` (`KEY=value` or prompted), `$$` escapes literal `$`.

### Gemini CLI
- Docs: <https://antigravity.google/docs/cli>
- **TOML format** (`.gemini/commands/<name>.toml`): keys `description`, `prompt`; placeholder `{{args}}`; subdirectory namespacing (`/git:commit`).

### Nous Hermes Agent
- Docs: <https://hermes-agent.nousresearch.com/docs/developer-guide/creating-skills>
- Every `SKILL.md` registers as `/<skill-name>`. Supports `required_environment_variables`, `metadata.hermes.blueprint` (`{schedule, deliver, prompt, no_agent}`), interactive slot-filling, `${HERMES_SKILL_DIR}`, `${HERMES_SESSION_ID}`, `` !`cmd` ``, and `[[as_document]]`.

## Starter Template & Validation

- Scripted multi-subagent workflow (Claude Code JS): `templates/commands/scripted-workflow.js`
- Validate: `python3 <skill-dir>/scripts/validate_commands.py <path-to-command-or-dir>` (checks filename casing, YAML/TOML/JS syntax, `description`, body, and shell pre-exec safety).
