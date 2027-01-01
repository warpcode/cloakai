---
name: agent-subagents
description: Use when creating or validating subagents, coordinators, or .agent.md.
user-invocable: false
disable-slash-command: true
---

# Agent & Subagent Authoring

Standalone guide for role personas and multi-agent orchestration. Agents own *who* executes and *in what order*; domain knowledge belongs in skills.

## Routing

| Need | Resource | Template |
|---|---|---|
| Skill vs Agent vs Command vs Rule vs Hook | `../agent-skills/references/artifact-decision-matrix.md` | — |
| Archetypes, house rules, orchestration topologies, workflow | `@references/agents.md` | `templates/agents/auditor-reviewer.md`, `researcher-explorer.md`, `coordinator-orchestrator.md` |
| Platform schemas & tool names (7 platforms) | `@references/platforms.md` | — |

## Black-Box Validator

| Script | Invocation | Run when |
|---|---|---|
| `@scripts/validate_agents.py` | `python3 <skill-dir>/scripts/validate_agents.py [--platform auto\|antigravity\|claude\|copilot\|opencode\|hermes] <agent-path>` | Creating or editing any `.agent.md` / agent spec; `--platform antigravity` (auto-enabled under `.agents/agents/` or `.gemini/`) enforces documented keys and attested tool names (exit `0`/`1`) |

Related skills: `agent-skills`, `agent-commands`, `agent-rules`, `agent-hooks`, `agent-prompts`.
