---
name: agent-rules
description: Use when writing or validating rules (AGENTS.md, CLAUDE.md, .instructions.md, .mdc).
user-invocable: false
disable-slash-command: true
---

# Rules & Instructions Authoring

Standalone guide for persistent guardrails. Rules *guide* via prompt context; deterministic enforcement belongs in `agent-hooks`.

## Routing

| Need | Resource |
|---|---|
| Skill vs Agent vs Command vs Rule vs Hook | `../agent-skills/references/artifact-decision-matrix.md` |
| Platform matrix, dialects, budgets & authoring rules (7 platforms) | `@references/rules.md` |
| Simulating path-scoped rules via lifecycle hooks | `../agent-hooks/references/simulating-rules.md` |

## Black-Box Validator

| Script | Invocation | Run when |
|---|---|---|
| `@scripts/validate_rules.py` | `python3 <skill-dir>/scripts/validate_rules.py <rule-path>` | Creating or editing `AGENTS.md` / `.instructions.md` / `.mdc`; checks syntax, dialects, mixed keys, and char/line budgets (exit `0`/`1`) |

Related skills: `agent-skills`, `agent-subagents`, `agent-commands`, `agent-hooks`, `agent-prompts`.
