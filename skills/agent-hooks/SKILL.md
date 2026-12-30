---
name: agent-hooks
description: Use when creating or validating agent hooks (hooks.json, guard plugins).
---

# Lifecycle Hook Authoring

Standalone guide for deterministic gates. Hooks *enforce* through code at lifecycle events; rules only *guide* (see `agent-rules`). Pair them when a hard gate is required.

## Routing

| Need | Reference | Template |
|---|---|---|
| Skill vs Agent vs Command vs Rule vs Hook | `@references/artifact-decision-matrix.md` | — |
| Creating or debugging hooks | `@references/hooks.md` | `templates/hooks/` |
| Simulating path-scoped rules through hooks | `@references/hooks/simulating-rules.md` | `templates/hooks/rule-simulator-hook.json`, `rule-injector.sh` |
| Platform event models and handler types | `@references/hooks/platforms/` | — |

Templates: `security-gate`, `auto-formatter`, `stop-verifier`, `audit-logger`, `rule-simulator-hook`, `rule-injector.sh`, `opencode-guard-plugin.ts`.

## Black-Box Validator

| Script | Invocation | Run when |
|---|---|---|
| `@scripts/validate_hooks.py` | `python3 <skill-dir>/scripts/validate_hooks.py <hook-path>` | Creating or editing `hooks.json` or hook scripts; checks matchers, events, handler executables (exit `0`/`1`) |

Related skills: `agent-skills`, `agent-subagents`, `agent-commands`, `agent-rules`, `agent-prompts`.
