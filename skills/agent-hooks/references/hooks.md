# Authoring Agent Lifecycle Hooks

Hooks provide **deterministic lifecycle gates, command blockers, auto-formatters, and dynamic context injectors**. Rules *guide* probabilistically via prompt context; hooks *enforce* via code — pair both when a hard binary gate is required. See `../agent-skills/references/artifact-decision-matrix.md`.

## Discovery Matrix

| Platform | Hook Location | Format | Handler Types |
|---|---|---|---|
| **Claude Code** | `.claude/settings(.local).json`, `~/.claude/settings.json`, plugin `hooks/hooks.json`, skill/agent `hooks:` | JSON (`"hooks": {...}`) | `command`, `http`, `mcp_tool`, `prompt`, `agent` |
| **Copilot / VS Code** | `.github/hooks/*.json`, `~/.copilot/hooks/`, `.claude/settings.json`, `.agent.md` `hooks:` | JSON (`"hooks": {...}`) | `command` (`windows`/`linux`/`osx` overrides) |
| **Antigravity** | `.agents/hooks.json`, `.agent/hooks.json`, `~/.gemini/config/hooks.json`, plugin `hooks.json` | JSON (top-level named map) | `command` (protojson stdin, JSON stdout) |
| **OpenCode** | `.opencode/plugins/*.ts\|js`, `~/.config/opencode/plugins/`, `opencode.json` (`"plugin"`) | TS/JS module (`@opencode-ai/plugin`) | Async JS/TS functions, Bun `$` |
| **Codex** | `.codex/hooks.json`, `~/.codex/hooks.json`, `.codex/config.toml` (`[hooks]`) | JSON / TOML | `command` |
| **Cursor** | `.cursor/hooks.json`, `~/.cursor/hooks.json` | JSON (`"version": 1, "hooks": {...}`) | `command` |
| **Hermes Agent** | `~/.hermes/config.yaml`, `hermes/agent-hooks/` | YAML / Python | Python `register(ctx)` or shell |

## Lifecycle Event Equivalence Map

| Intent | Claude Code | Copilot / VS Code | Antigravity | OpenCode | Codex | Cursor | Hermes |
|---|---|---|---|---|---|---|---|
| **Session Start** | `SessionStart` | `SessionStart` | — | `session.created` | `SessionStart` | `sessionStart` | `session_start` |
| **Pre User Prompt** | `UserPromptSubmit` | — | `PreInvocation` | `tui.prompt.append` | `UserPromptSubmit` | `beforeSubmitPrompt` | `pre_llm_call` |
| **Pre Tool Run** | `PreToolUse` | `PreToolUse` | `PreToolUse` | `tool.execute.before` | `PreToolUse` | `preToolUse` | `pre_tool_call` |
| **Post Tool Run** | `PostToolUse` | `PostToolUse` | `PostToolUse` | `tool.execute.after` | `PostToolUse` | `postToolUse` | `post_tool_call` |
| **Agent Stop** | `Stop` | `Stop` | `Stop` | `session.idle` | `SessionEnd` | `stop` | `session_end` |
| **Subagent** | `SubagentStart`/`Stop` | `SubagentStart`/`Stop` | — | — | — | — | — |

## Universal Contract & Writing Rules

- **Exit `0`** + empty stdout = pass-through; **Exit `0`** + JSON stdout = structured decision/context (`permissionDecision`, `additionalContext`, `injectSteps`); **Exit `2`** = hard block feeding `stderr` directly to the agent.
- **Failure policy**: fail-closed (exit `2`) for security gates; fail-open for advisory linters/injectors.
- **Speed & portability**: keep hooks `< 1–2s`, idempotent, with explicit `timeout` (`5–30s`) and root variables (`${CLAUDE_PROJECT_DIR}`, `$PROJECT_ROOT`).

## Platform Contracts & Quirks

### Claude Code
- Docs: <https://code.claude.com/docs/en/hooks#hooks-reference>
- Multiple sources merge (do not replace). Supports 31 events including `Setup`, `UserPromptExpansion`, `StopFailure`, `PermissionRequest`, `PermissionDenied`, `PostToolUseFailure`, `PostToolBatch`, `TeammateIdle`, `TaskCreated`, `TaskCompleted`, `InstructionsLoaded`, `ConfigChange`, `CwdChanged`, `DirectoryAdded`, `FileChanged`, `WorktreeCreate`/`Remove`, `PreCompact`/`PostCompact`, `Elicitation`/`Result`, `Notification`, `MessageDisplay`.
- **Handler `if` filter** avoids process spawning (e.g. `"if": "Bash(rm *)"`, `"Edit(*.ts)"`).
- **Handler types**: `command` (shell form vs exec form with `args: [...]`), `http` (`url`, `headers`, `allowedEnvVars`), `mcp_tool` (`server`, `tool`, `input`), `prompt`, `agent`.
- **Env vars**: `CLAUDE_PROJECT_DIR`, `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA`.
- **Output**: `{decision, reason, hookSpecificOutput: {hookEventName, permissionDecision: "allow"|"deny"|"ask", permissionDecisionReason, additionalContext}}`. `Stop` forces continuation up to **8 loops**.

### Copilot / VS Code
- Docs: <https://code.visualstudio.com/docs/agent-customization/hooks>
- Also reads `.claude/settings(.local).json` and custom agent `hooks:` frontmatter (requires `chat.useCustomAgentHooks: true`). Configure custom locations via `chat.hookFilesLocations`.
- **Command properties**: `command`, OS overrides (`windows`, `linux`, `osx`), `cwd`, `timeout` / `timeoutSec` (default `30`), `env`.
- **Output**: top-level `{continue, stopReason, systemMessage}` plus Claude-compatible `hookSpecificOutput`.

### Google Antigravity
- Docs: <https://antigravity.google/docs/hooks/>
- **Top-level named hook map** (NOT `"hooks": {...}`): `{"safety-gate": {"enabled": true, "PreToolUse": [{"matcher": "run_command", "hooks": [...]}]}}`.
- `PreToolUse` / `PostToolUse` are grouped (`matcher` + `hooks`); `PreInvocation` / `PostInvocation` / `Stop` are **flat handler lists**.
- **Protojson camelCase stdin**: `toolCall.name`, `toolCall.args`, `conversationId`, `workspacePaths`, `transcriptPath`, `artifactDirectoryPath`.
- **Stdout**:
  - `PreToolUse`: `{"decision": "allow"|"deny"|"ask"|"force_ask", "reason": "...", "overwrite": {...}}`
  - `PreInvocation`: `{"injectSteps": [{"ephemeralMessage": "..."} | {"userMessage": "..."} | {"toolCall": {...}}]}`
  - `Stop`: `{"decision": "continue", "reason": "..."}`

### OpenCode
- Docs: <https://opencode.ai/docs/plugins/>
- `.opencode/plugins/*.ts|js` or `opencode.json` `"plugin": [...]` (auto-installed via Bun).
- Export async `Plugin` from `@opencode-ai/plugin` receiving `{ project, client, $, directory, worktree }` returning handlers:
  - `"tool.execute.before": async (input, output) => { ... }` — mutate `output.args` or `throw new Error(...)` to abort.
  - `"tool.execute.after"`, `"shell.env"` (mutate `output.env`), `"session.*"`, `"tui.prompt.append"`, `"message.updated"`, `"permission.asked"`, or register tools via `tool({...})`.
- Starter template: `templates/hooks/opencode-guard-plugin.ts`.

### OpenAI Codex / ChatGPT
- Docs: <https://learn.chatgpt.com/docs/agent-configuration/rules>
- `.codex/hooks.json` (flat handler objects under event arrays) or `.codex/config.toml` `[hooks]`.
- `PreToolUse`: exit `0` + `{"allow": true|false, "reason": "..."}`, or exit `2` hard block.

### Cursor
- Docs: <https://cursor.com/docs/agent-customization/hooks>
- Requires `"version": 1` and camelCase events (`sessionStart`, `beforeSubmitPrompt`, `preToolUse`, `postToolUse`, `stop`).
- `stop`: non-zero exit or `{"decision": "block"}` keeps agent running; exit `2` feeds stderr to model.

### Nous Hermes Agent
- Docs: <https://hermes-agent.nousresearch.com/docs/developer-guide/lifecycle-hooks>
- `~/.hermes/config.yaml` (`plugins.enabled:`, `hooks:`) + Python modules exporting `register(ctx)` with `@ctx.hooks.on("<event>")` (`raise PermissionError(...)` blocks `pre_tool_call`; `pre_llm_call` mutates `messages`). Diagnostics: `hermes hooks list`, `hermes hooks doctor`.

## Compact Recipes (Claude / Copilot JSON)

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|runTerminalCommand",
        "hooks": [{ "type": "command", "command": "./scripts/security-gate.sh", "timeout": 10 }]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [{ "type": "command", "command": "npx prettier --write .", "timeout": 15 }]
      }
    ],
    "Stop": [
      {
        "hooks": [{ "type": "command", "command": "./scripts/verify-tests.sh", "timeout": 30 }]
      }
    ]
  }
}
```

For dynamic path-scoped rule injection and guardrails on platforms without native glob engines, see `@references/simulating-rules.md`.

## Validation

```bash
python3 <skill-dir>/scripts/validate_hooks.py <path-to-hook-file-or-dir>
```
