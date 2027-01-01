---
name: agent-prompts
description: Use when writing, structuring, or refactoring prompt bodies for rules, skills, agents, or maintenance tasks.
user-invocable: false
disable-slash-command: true
---

# agent-prompts

Harness-agnostic guide to writing and structuring prompt bodies. Rules, skills, subagents, and commands share the same prompt-body craft and differ only in container paths and frontmatter (`../agent-skills/SKILL.md#artifact-decision-matrix`); body structure follows *what the prompt does*, not its file extension.

## When to Use

- **Use when** authoring, structuring, or refactoring any stored prompt body (rule, skill, subagent, reusable command, or scheduled maintenance prompt).
- **Use when** choosing between body archetypes (memory, domain standard, guardrail, task guide, phased workflow, checklist, role, orchestrator, or technical contract).
- **Do NOT use** for harness-specific paths, extensions, or frontmatter schemas — route to `agent-rules`, `agent-skills`, `agent-subagents`, `agent-commands`, or `agent-hooks`.

## Routing

| Need | Resource |
|---|---|
| Choosing the container artifact & frontmatter | `../agent-skills/SKILL.md#artifact-decision-matrix` |
| Universal writing craft, envelope, altitude, structural devices & Mermaid rules | `@references/prompts.md` |
| Selecting & composing prompt body structures | `@references/structures/overview.md` |
| Global/root memory, compact cheat sheets, domain standards & single-rule guardrails | `@references/structures/memory-and-rules.md` |
| Task guides, phased workflows, checklists/audits, interviews & parameterized prompts | `@references/structures/workflows-and-checklists.md` |
| Specialist personas & multi-agent orchestrators / handoffs | `@references/structures/roles-and-orchestrators.md` |
| Technical contracts, config schemas & recipe references | `@references/structures/technical-contracts.md` |
| Scheduled unattended maintenance agent design rules | `@references/prompts/maintenance-agents.md` |
| Shared protocol for unattended repo agents | `@references/prompts/maintenance-agents/protocol.md` |

Maintenance agent prompts live in `references/prompts/maintenance-agents/agents/` (`bolt`, `sentinel`, `ratchet`, `docs-auditor`, `flake-hunter`, `release-scribe`, `test-smith`, `workflow-warden`).

## Maintenance Guide

- Review whenever model capabilities shift (for example, drop obsolete scaffolding) or a container skill adds/renames a cross-linked section.
- Keep `SKILL.md` strictly as a 1-hop router; add new body archetypes under `references/structures/` and register them in `overview.md` and `## Routing`.
- Keep all body guides and skeletons harness-agnostic — move any frontmatter or path details into the companion container skills.
