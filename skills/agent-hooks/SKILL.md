---
name: agent-hooks
description: Use when creating or validating agent hooks (hooks.json, guard plugins).
user-invocable: false
disable-slash-command: true
---

# Lifecycle Hook Structure

Structural guide for deterministic lifecycle hooks: discovery paths, event maps, platform contracts, handler schemas, and code templates. Hooks provide **deterministic lifecycle gates, command blockers, auto-formatters, and dynamic context injectors**. Rules *guide* probabilistically via prompt context; hooks *enforce* via code — pair both when a hard binary gate is required. For container selection see `../agent-skills/SKILL.md#artifact-decision-matrix`; for prompt body craft see `../agent-prompts/SKILL.md`.

## When to Use

- Use when creating, validating, or debugging deterministic lifecycle hooks (`hooks.json`, `.claude/settings.json`, `.github/hooks/*.json`, `.opencode/plugins/*.ts`).
- Use when blocking dangerous tool calls, running post-edit formatters, or dynamically injecting path-scoped rules.
- Do NOT use for persistent prompt-only rule files — route to `agent-rules`.
- Do NOT use for on-demand multi-file skill packages — route to `agent-skills`.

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
- Starter template: `@templates/hooks/opencode-guard-plugin.ts`.

### OpenAI Codex / ChatGPT
- Docs: <https://learn.chatgpt.com/docs/agent-configuration/rules>
- **Workspace trust required**: project `.codex/` hooks are ignored in untrusted workspaces.
- `.codex/hooks.json` (flat handler objects under event arrays) or `.codex/config.toml` `[hooks]`.
- `PreToolUse`: exit `0` + `{"allow": true|false, "reason": "..."}`, or exit `2` hard block.
- `UserPromptSubmit`: plain stdout appended to prompt context (or Claude-compatible `{"hookSpecificOutput": {"additionalContext": "..."}}` JSON), trusted workspaces only. Note: `@templates/hooks/rule-injector.sh` emits `hookSpecificOutput.additionalContext` JSON for Claude/Copilot; adapt it to print plain stdout if targeting Codex plain-text injection.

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

## Simulating Path-Scoped Rules & Guardrails

Canonical pattern for enforcing path-scoped instructions and hard guardrails on platforms without native frontmatter glob engines (e.g. Codex, OpenCode) or when prompt rules alone are not reliable enough. For native rule frontmatter dialects, see `../agent-rules/SKILL.md`.

### Pattern 1: Dynamic Path-Scoped Rule Injection

Inspect modified/staged/untracked files from git, match YAML frontmatter globs (`applyTo` / `globs` / `paths`) across `.github/instructions`, `.agents/rules`, and `.claude/rules`, and emit matching rule markdown as structured context JSON.

- **Reusable script**: `@templates/hooks/rule-injector.sh` with companion `@templates/hooks/rule_injector.py` (keep both files in the same directory; requires only `python3` standard library modules with zero external dependencies — do not copy inline, adapt directly).

| Platform | Config File | Event | Injection Format |
|---|---|---|---|
| **Claude Code** | `.claude/settings.json` | `UserPromptSubmit` | `hookSpecificOutput.additionalContext` |
| **Copilot / VS Code** | `.github/hooks/rules.json` | `SessionStart` | `hookSpecificOutput.additionalContext` |
| **Google Antigravity** | `.agents/hooks.json` | `PreInvocation` | `injectSteps: [{"ephemeralMessage": "..."}]` |
| **OpenAI Codex** | `.codex/hooks.json` | `UserPromptSubmit` | Plain stdout or `additionalContext` (trusted workspaces only) |

### Pattern 2: Hard Deterministic Guardrails (`PreToolUse` / `tool.execute.before`)

Prompt rules can be missed under long context. Intercept tool calls before execution whenever a violation must be blocked deterministically.

```mermaid
flowchart TD
    A["Agent requests tool call"] --> B["PreToolUse / tool.execute.before"]
    B --> C{"Secret file (.env*, *.pem, id_rsa) or destructive cmd (rm -rf, push --force)?"}
    C -->|Yes| D["BLOCK (exit 2 / throw Error / decision: deny)"]
    C -->|No| E["ALLOW (exit 0)"]
```

- **OpenCode TypeScript plugin**: adapt `@templates/hooks/opencode-guard-plugin.ts` (`@opencode-ai/plugin` `tool.execute.before`, throwing `Error` to abort).
- **Claude / Copilot / Codex / Antigravity**: attach a fast fail-closed script to `PreToolUse` returning exit `2` with the policy reason on `stderr` (or platform deny JSON — see Platform Contracts above).
- Never use exit `1` expecting a deterministic block; standard block status across Claude, Copilot, Antigravity, Codex, and Cursor is **exit `2`** (or explicit JSON `deny` / `allow: false`).

## Maintenance Guide

- Re-verify platform hook event names, config paths, and stdin/stdout schemas when any supported harness ships breaking changes.
- Run `bash -n` and `shellcheck` on `@templates/hooks/rule-injector.sh`, and run `python3 -m unittest discover -s skills/agent-hooks/templates/hooks/tests -v` after editing `@templates/hooks/rule_injector.py`.
- Re-validate `evals/skills/agent-hooks/evals.json` with `python3 scripts/evals.py evals/skills/agent-hooks/evals.json --mode schema` and `--mode triggers` (default `--runner dry-run`) after edits.

## References

- **Claude Code**: [Hooks reference](https://code.claude.com/docs/en/hooks#hooks-reference) (verified 2027-01-02)
- **VS Code / GitHub Copilot**: [Hooks docs](https://code.visualstudio.com/docs/agent-customization/hooks) (verified 2027-01-02)
- **Google Antigravity**: [Hooks docs](https://antigravity.google/docs/hooks/) (verified 2027-01-02)
- **OpenCode**: [Plugins docs](https://opencode.ai/docs/plugins/) (verified 2027-01-02)
- **OpenAI Codex / ChatGPT**: [Agent configuration & rules](https://learn.chatgpt.com/docs/agent-configuration/rules) (verified 2027-01-02)
- **Cursor**: [Hooks docs](https://cursor.com/docs/agent-customization/hooks) (verified 2027-01-02)
- **Nous Hermes Agent**: [Lifecycle hooks docs](https://hermes-agent.nousresearch.com/docs/developer-guide/lifecycle-hooks) (verified 2027-01-02)
