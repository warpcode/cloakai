---
name: agent-subagents
description: Use when creating or validating subagents, coordinators, or .agent.md.
user-invocable: false
disable-slash-command: true
---

# Agent & Subagent Structure

Structural guide for custom agent and subagent definitions: discovery paths, file formats, frontmatter schemas, tool policies, and harness quirks. Keep agent definitions scoped to their target harness — paths, frontmatter keys, tool names, and permission models do not transfer verbatim. For container selection see `../agent-skills/SKILL.md#artifact-decision-matrix`; for prompt body craft see `../agent-prompts/SKILL.md`.

## When to Use

- Use when creating, validating, or converting custom agent and subagent definitions across Antigravity, Claude Code, Copilot `.agent.md`, OpenCode, Codex, Cursor, and Hermes.
- Use when checking attested Antigravity tool names, model enums, or platform permission models.
- Do NOT use for on-demand multi-file skill packages — route to `agent-skills`.
- Do NOT use for prompt body persona/orchestrator craft — route to `agent-prompts`.

## Discovery Matrix

| Platform | Workspace Path | Global Path | Pattern |
|---|---|---|---|
| **Google Antigravity** | `.agents/agents/` | `~/.gemini/config/agents/` | `<name>.md` or `<name>/agent.md` |
| **Claude Code** | `.claude/agents/` | `~/.claude/agents/` | `<name>.md` |
| **Copilot / VS Code** | `.github/agents/` | `~/.copilot/agents/` | `<name>.agent.md` |
| **OpenCode** | `.opencode/agents/` (or `.opencode/agent/`) | `~/.config/opencode/agents/` | `<name>.md` |
| **OpenAI Codex** | `.codex/agents/` | `~/.codex/config.toml` | `<name>.md` / TOML |
| **Cursor** | `.cursor/agents/` | `~/.cursor/agents/` | `<name>.md` |
| **Hermes Agent** | `.hermes/agents/` | `~/.hermes/agents/` | `<name>.yaml` |

## Google Antigravity

Docs: <https://antigravity.google/docs/subagents/>

> **Warning**: Unmapped or misspelled tool names in `tools` can hang the subagent process. Check all tool names against the attested list below.

- **Documented frontmatter keys** (14): `name` *(req)*, `description` *(req)*, `tools`, `mainAgent`, `subagent`, `model`, `workspace`, `commandExecutionPolicy`, `mcpServers`, `skills`, `plugins`, `excludeDefaultComponents`, `inheritMcp`, `inheritCustomizations`. (Unknown keys are ignored — stick to documented keys for forward compatibility.)
- **Enums**:
  - `model`: `inherit` | `flash_lite` | `flash` | `pro`
  - `workspace`: `inherit` | `branch` | `share`
  - `commandExecutionPolicy`: `off` | `auto` | `eager` | `sandbox`
- **Attested tool names**:
  - IDE/subagent docs: `view_file`, `replace_file_content`, `grep_search`, `list_dir`, `run_command`, `invoke_subagent`, `google_web_search`, `web_fetch`
  - Hub/plugin runtime: `read_file`, `write_file`, `edit_file`, `send_message`, `ask_question`, `list_resources`, `read_resource`, `manage_task`
- **Plugin JSON (`agent.json`)**: supports `name`, `description`, `model`, `options.thinking_level`, and `config.customAgent.{systemPromptSections, toolNames, systemPromptConfig.includeSections}`.
- **Execution modes**: `invoke_subagent` (isolated background session), OS `--sandbox`, or Python SDK (`CapabilitiesConfig`, `LocalAgentConfig`).

## Claude Code

Docs: <https://code.claude.com/docs/en/sub-agents>

- **ID**: filename without `.md`.
- **Keys**: `name`, `description` *(req)*, `tools`, `disallowedTools`, `model` (`sonnet` | `opus` | `haiku` | `inherit`), `effort` (`low` | `medium` | `high` | `max`), `maxTurns` (int), `memory`, `isolation` (`"worktree"`), `background` (bool), `permissionMode` (`interactive` | `bypass`), `hooks`, `skills`.
- **Plugin restriction**: plugin-shipped agents disallow `hooks`, `permissionMode`, and dynamic MCP registration.

## GitHub Copilot / VS Code

Docs: <https://code.visualstudio.com/docs/agent-customization/custom-agents>

- **Suffix**: `.agent.md` required (also configurable via `chat.agentFilesLocations`).
- **Keys**: `name`, `description` *(req)*, `model` (string or ordered fallback array), `tools` (allowlist, supports wildcards like `github/*`), `user-invocable` (bool, default `true`), `agents` (subagent delegation allowlist), `target` (`vscode` | `github-copilot`), `handoffs`, `argument-hint`, `hooks`.
- **Built-in tool namespaces**: `read/readFile`, `edit/editFiles`, `codebase`, `search`, `vscode/newWorkspace`, `vscode/getProjectSetupInfo`, `execute/runInTerminal`, `execute/runTask`, `execute/runTests`, `execute/getTerminalOutput`, `read/terminalSelection`, `web/fetch`, `read/problems`, plus MCP `<server>/*`.

## OpenCode

Docs: <https://opencode.ai/docs/agents/>

- **Keys**: `description` *(req)*, `mode` (`primary` | `subagent` | `all`), `model` (`provider/model-id`), `temperature` (float), **singular `permission`** mapping (replaces legacy `tools`), `steps` (int loop cap), `hidden` (bool), `color`.
- **`permission` syntax** (never plural `permissions`):
  ```yaml
  permission:
    read: allow
    edit: deny
    websearch: allow
    bash:
      "git status": allow
      "git diff*": allow
      "*": ask
  ```

## OpenAI Codex / ChatGPT

Docs: <https://learn.chatgpt.com/docs/agent-configuration/subagents>

- **Markdown**: `.codex/agents/<name>.md` (`name`, `description`, `model`, `tools`, `temperature`).
- **TOML**: `.codex/config.toml` `[agents.<name>]` with `description`, `model`, `tools`, `temperature`.
- **Routing**: reference specialized agents from root `AGENTS.md`.

## Cursor

Docs: <https://cursor.com/docs/agent-customization>

- **Keys**: `name`, `description` *(req)*, `model`, `tools`, `paths` (glob list).

## Nous Hermes Agent

Docs: <https://hermes-agent.nousresearch.com/docs/developer-guide/creating-agents>

- **Pure YAML** (`.hermes/agents/<name>.yaml`, no `---` markdown wrapper): `name`, `version`, `description`, `model.{provider, model_id, temperature}`, `tools.{allowed, denied}`, `system_prompt` (block scalar).

## General Structural Rules

- **Author platform frontmatter independently**: Do not copy keys verbatim across harnesses (for example, OpenCode uses singular `permission`, Antigravity documents a fixed 14-key schema and ignores unknown keys — stick to documented keys for forward compatibility — and Hermes uses pure YAML).
- **Minimal delegation `description`**: Keep `description` concise and specific so the router delegates accurately without inflating metadata context.
- **Least-privilege config**: Restrict `tools`, `permission`, or `disallowedTools` to what the subagent needs, choose the lightest appropriate `model` tier, and set turn/workspace caps (`maxTurns`, `steps`, `workspace`/`isolation`) where the harness supports them.

## Maintenance Guide

- Re-verify attested Antigravity tool names, frontmatter keys, and per-harness permission schemas whenever a supported platform updates its agent specification.
- Keep cross-links to `../agent-skills/SKILL.md#artifact-decision-matrix` and `../agent-prompts/SKILL.md` accurate.
- Re-validate `evals/skills/agent-subagents/evals.json` with `python3 scripts/evals.py evals/skills/agent-subagents/evals.json --mode schema` and `--mode triggers` (default `--runner dry-run`, which validates trigger-entry structure only — it does not enforce minimum counts or score recall/FPR) after edits.

## References

- **Google Antigravity**: [Subagents docs](https://antigravity.google/docs/subagents/) (verified 2027-01-02)
- **Claude Code**: [Sub-agents docs](https://code.claude.com/docs/en/sub-agents) (verified 2027-01-02)
- **VS Code / GitHub Copilot**: [Custom agents docs](https://code.visualstudio.com/docs/agent-customization/custom-agents) (verified 2027-01-02)
- **OpenCode**: [Agents docs](https://opencode.ai/docs/agents/) (verified 2027-01-02)
- **OpenAI Codex / ChatGPT**: [Subagents docs](https://learn.chatgpt.com/docs/agent-configuration/subagents) (verified 2027-01-02)
- **Cursor**: [Agent customization docs](https://cursor.com/docs/agent-customization) (verified 2027-01-02)
- **Nous Hermes Agent**: [Creating agents docs](https://hermes-agent.nousresearch.com/docs/developer-guide/creating-agents) (verified 2027-01-02)
