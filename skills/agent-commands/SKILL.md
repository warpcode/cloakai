---
name: agent-commands
description: Use when creating or validating slash commands or .prompt.md files.
---

# Slash Command Authoring

Standalone guide for thin, user-invoked `/name` entrypoints. Commands bind parameters and route to an agent or skill; they do not hold domain knowledge or long SOPs.

## Routing

| Need | Reference | Template |
|---|---|---|
| Skill vs Agent vs Command vs Rule vs Hook | `@references/artifact-decision-matrix.md` | — |
| Creating or auditing a command | `@references/commands.md` | `templates/commands/` |
| Platform formats (Claude Code, Copilot, Cursor, Antigravity, Codex, Gemini CLI, OpenCode, Hermes) | `@references/commands/platforms/` | — |

Templates: `review-checklist`, `parameterized-directive`, `isolated-subtask`, `sequential-workflow`, `scripted-workflow.js`.

## Black-Box Validator

| Script | Invocation | Run when |
|---|---|---|
| `@scripts/validate_commands.py` | `python3 <skill-dir>/scripts/validate_commands.py <command-path>` | Creating or editing `.prompt.md` / slash commands; checks frontmatter, placeholders, shell pre-exec safety (exit `0`/`1`) |

Related skills: `agent-skills`, `agent-subagents`, `agent-rules`, `agent-hooks`, `agent-prompts`.
