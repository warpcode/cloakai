---
name: agent-prompts
description: Use when writing or refactoring system, pattern, or maintenance prompts.
user-invocable: false
disable-slash-command: true
---

# Prompt & Maintenance Agent Authoring

Standalone guide to prompt body craft and scheduled maintenance prompts. Choose the container artifact (`SKILL.md`, `.agent.md`, `.prompt.md`, or rule) first via the decision matrix.

## Routing

| Need | Resource |
|---|---|
| Choosing the container artifact | `../agent-skills/references/artifact-decision-matrix.md` |
| Goal scoping, structure, grounding, output contracts & Mermaid rules | `@references/prompts.md` |
| Scheduled maintenance agent design rules | `@references/prompts/maintenance-agents.md` |
| Shared protocol for unattended repo agents | `@references/prompts/maintenance-agents/protocol.md` |

Maintenance agent prompts live in `references/prompts/maintenance-agents/agents/` (`bolt`, `sentinel`, `ratchet`, `docs-auditor`, `flake-hunter`, `release-scribe`, `test-smith`, `workflow-warden`).

This skill has no bundled scripts.

Related skills: `agent-skills`, `agent-subagents`, `agent-commands`, `agent-rules`, `agent-hooks`.
