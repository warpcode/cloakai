# Skill Platform Extensions

Standard agentskills.io keys shared across platforms: `name`, `description`, `license`, `compatibility` (max 500 chars), `allowed-tools`, and `metadata` (string map). Discovery paths live in `@references/skills.md`.

Only platform-specific extensions, substitutions, and quirks are listed below.

## Google Antigravity

- **Extra discovery paths**: legacy `.agent/skills/`, `_agents/skills/`, `_agent/skills/`; plugins `plugins/<plugin>/skills/<name>/`; declarative `skills.json` and `plugins.json` (workspace or `~/.gemini/config/`).
- **Precedence**: workspace hierarchical walk (CWD -> root) > workspace `skills.json`/`plugins.json` > global `~/.gemini/config/skills/` & `~/.agents/skills/` > built-ins > global `skills.json`.
- **Frontmatter**: standard keys only; unknown keys are ignored.
- **Agent scoping & dedupe**: subagents restrict skills via `skills: ["name"]` (or `[]` to disable all); deduplicated by canonical resolved path; metadata-only until activated.

## Claude Code

- **Frontmatter extensions**:
  - Invocation: `when_to_use` (extra trigger phrases), `argument-hint`, `arguments` (named arg specs), `disable-model-invocation: true` (slash-only), `user-invocable: false` (hidden from `/` menu).
  - Execution: `allowed-tools`, `disallowed-tools`, `model`, `effort` (`low|medium|high|max` or numeric), `context: fork`, `agent` (subagent type for fork), `background: true`, `hooks` (`PreToolUse`/`PostToolUse`), `paths` (glob activation), `shell` (`bash|powershell`).
- **Body substitutions**: `` !`command` `` dynamic injection; `$ARGUMENTS`, `$1..$N`, `$@`; `${CLAUDE_SKILL_DIR}`, `${CLAUDE_PROJECT_DIR}`, `${CLAUDE_SESSION_ID}`.
- **Portability**: proprietary keys may warn on generic agentskills.io runners. Directory name sets the slash command; `name` is the display title.

## OpenAI Codex / ChatGPT

- **Paths**: `.codex/skills/<name>/`, `.agents/skills/<name>/`, `~/.codex/skills/<name>/`, `~/.agents/skills/<name>/`.
- **Frontmatter**: strict agentskills.io standard only (`license`, `compatibility`, `allowed-tools`, `metadata`). Unknown keys are ignored.

## GitHub Copilot / VS Code

- **Discovery settings**: also scans `.claude/skills/` and `.agents/skills/`; custom dirs via `chat.agentSkillsLocations`; extensions contribute via `contributes.chatSkills` in `package.json`. Multi-root workspaces scan each root's `.github/skills/`.
- **Frontmatter extensions**: `argument-hint`, `user-invocable`, `disable-model-invocation`, experimental `context: fork` + `agent`, `paths`.
- **Variables**: `${workspaceFolder}`, `${file}`, `${selectedText}`.
- **Gotcha**: plugins auto-prefix namespaces (`/plugin:skill`); slashes or manual prefixes in frontmatter `name` fail silently or error.

## Cursor

- **Discovery**: also loads `.claude/skills/` and `.codex/skills/`. Walks skill roots recursively (category subfolders are organizational only). Nested subdir skills (`apps/web/.cursor/skills/<name>/`) auto-scope to that subtree without explicit `paths`.
- **Frontmatter extensions**: `paths` (or legacy `globs`), `alwaysApply`, `disable-model-invocation`, `user-invocable`, plus Custom Mode badge `icon` (`beaker|rocket|bug|shield|terminal|sparkle|zap|book|code|gear|file|globe|search`) and `color` (`default|green|cyan|blue|purple|magenta|orange|yellow|red|brand`). Unknown icons fall back to lightning.

## Nous Hermes Agent

- **Top-level keys**: `version`, `author`, `platforms` (`[macos, linux, windows]`), `required_environment_variables` (`{name, prompt, help, required_for}`), `required_credential_files` (`{path, description}`), legacy alias `prerequisites.env_vars`.
- **`metadata.hermes.*`**: `tags`, `related_skills`, `requires_toolsets`, `requires_tools`, `fallback_for_toolsets`, `fallback_for_tools`, `config` (`{key, description, default, prompt}` via `hermes config migrate`), and `blueprint` (`{schedule, deliver, prompt, no_agent}`).
- **Body directives**: `${HERMES_SKILL_DIR}`, `${HERMES_SESSION_ID}`, opt-in `` !`command` ``, `[[as_document]]` (send generated file as attachment).

## OpenCode

- **Discovery**: also loads `.claude/skills/` and `.agents/skills/` (project & global).
- **Frontmatter extensions**: `user-invocable`, `disable-model-invocation` (unknown keys ignored).
- **Access control (`opencode.json`)**: `permission.skill` supports `"allow"`, `"deny"`, and `"ask"` with wildcard patterns (e.g. `"git-*"`). Individual agents can override or set `"tools": { "skill": false }`.
