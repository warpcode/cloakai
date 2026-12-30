---
name: agent-prompts
description: Use when writing or refactoring system, pattern, or maintenance prompts.
---

# Prompt & Maintenance Agent Authoring

Standalone guide to prompt body craft. Choose the container artifact (skill, agent, command, rule) first via the decision matrix.

## Routing

| Need | Reference | Template |
|---|---|---|
| Choosing the container artifact | `@references/artifact-decision-matrix.md` | — |
| Overview, 5-layer stack, archetypes | `@references/prompts.md` | `templates/prompts/` |
| Goal scoping and modern model guidance | `@references/prompts/modern-prompt-principles.md` | — |
| Pattern selection matrices | `@references/prompts/pattern-catalog-and-matrices.md` | `templates/prompts/pattern-library.md` |
| Orchestration topologies | `@references/prompts/orchestration-and-topologies.md` | `templates/prompts/archetype-autonomous-supervisor.md` |
| Mermaid.js diagrams in prompts | `@references/prompts/visual-diagrams.md` | — |
| Scheduled maintenance prompts | `@references/prompts/maintenance-agents.md` | `references/prompts/maintenance-agents/protocol.md` |

Archetype templates: `surgical-implementer`, `fact-based-auditor`, `autonomous-supervisor`, `sop-task-runner`. Maintenance agent prompts live in `references/prompts/maintenance-agents/agents/` (bolt, sentinel, ratchet, docs-auditor, flake-hunter, release-scribe, test-smith, workflow-warden).

This skill has no bundled scripts.

Related skills: `agent-skills`, `agent-subagents`, `agent-commands`, `agent-rules`, `agent-hooks`.
