---
name: agent-hooks
description: Use when creating or validating agent hooks (hooks.json, guard plugins).
user-invocable: false
disable-slash-command: true
---

# Lifecycle Hook Authoring

Standalone guide for deterministic gates. Hooks *enforce* through code at lifecycle events; rules only *guide* (see `agent-rules`). Pair them when a hard gate is required.

## Routing

| Need | Resource | Template |
|---|---|---|
| Skill vs Agent vs Command vs Rule vs Hook | `../agent-skills/references/artifact-decision-matrix.md` | — |
| Discovery matrix, event map, platform contracts & recipes | `@references/hooks.md` | `templates/hooks/opencode-guard-plugin.ts` |
| Simulating path-scoped rules & hard guardrails | `@references/simulating-rules.md` | `templates/hooks/rule-injector.sh`, `templates/hooks/opencode-guard-plugin.ts` |

## Black-Box Validator

| Script | Invocation | Run when |
|---|---|---|
| `@scripts/validate_hooks.py` | `python3 <skill-dir>/scripts/validate_hooks.py <hook-path>` | Creating or editing `hooks.json` or TS/JS hook plugins; checks matchers, events, handler types, OS overrides, and timeouts (exit `0`/`1`) |

Related skills: `agent-skills`, `agent-subagents`, `agent-commands`, `agent-rules`, `agent-prompts`.
