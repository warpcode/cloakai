---
name: agent-commands
description: Use when creating or validating slash commands or .prompt.md files.
user-invocable: false
disable-slash-command: true
---

# Slash Command Authoring

Standalone guide for thin, user-invoked `/name` entrypoints. Commands bind parameters and route to an agent or skill; they do not hold domain knowledge or long SOPs.

## Routing

| Need | Resource | Template |
|---|---|---|
| Skill vs Agent vs Command vs Rule vs Hook | `../agent-skills/references/artifact-decision-matrix.md` | — |
| Discovery matrix, placeholders & platform deltas (8 platforms) | `@references/commands.md` | `templates/commands/scripted-workflow.js` |

## Black-Box Validator

| Script | Invocation | Run when |
|---|---|---|
| `@scripts/validate_commands.py` | `python3 <skill-dir>/scripts/validate_commands.py <command-path>` | Creating or editing `.prompt.md`, slash commands, `.toml`, or `.js` workflows; checks frontmatter, filename, and shell pre-exec safety (exit `0`/`1`) |

Related skills: `agent-skills`, `agent-subagents`, `agent-rules`, `agent-hooks`, `agent-prompts`.
