---
name: agent-subagents
description: Use when creating or validating subagents, coordinators, or .agent.md.
---

# Agent & Subagent Authoring

Standalone guide for role personas and multi-agent orchestration. Agents own *who* executes and *in what order*; domain knowledge belongs in skills.

## Routing

| Need | Reference | Template |
|---|---|---|
| Skill vs Agent vs Command vs Rule vs Hook | `@references/artifact-decision-matrix.md` | — |
| Creating or auditing an agent | `@references/agents.md` | `templates/agents/` |
| Least-privilege tools, model tiers, descriptions | `@references/agents/best-practices.md` | — |
| Code-review agent design | `@references/agents/code-review.md` | `templates/agents/auditor-reviewer.md` |
| Platform schemas (Claude Code, Copilot, Cursor, Antigravity, Codex, OpenCode, Hermes) | `@references/agents/platforms/` | — |

Templates: `researcher-explorer`, `auditor-reviewer`, `specialist-implementer`, `maintenance-janitor`, `coordinator-orchestrator`.

## Black-Box Validators

Run `python3 <skill-dir>/scripts/<name> <agent-path>` (exit `0`/`1`, per-check `PASS|FAIL|WARN`).

| Script | Run when |
|---|---|
| `@scripts/validate_agents.py` | Creating or editing any `.agent.md` / agent spec |
| `@scripts/validate_antigravity.py` | Editing Antigravity-compatible agents (strict frontmatter and tools) |

Related skills: `agent-skills`, `agent-commands`, `agent-rules`, `agent-hooks`, `agent-prompts` (prompt body craft for persona text).
