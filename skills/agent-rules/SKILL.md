---
name: agent-rules
description: Use when writing or validating rules (AGENTS.md, CLAUDE.md, .instructions.md, .mdc).
---

# Rules & Instructions Authoring

Standalone guide for persistent guardrails. Rules *guide* via prompt context; deterministic enforcement belongs in hooks (see `agent-hooks`).

## Routing

| Need | Reference | Template |
|---|---|---|
| Skill vs Agent vs Command vs Rule vs Hook | `@references/artifact-decision-matrix.md` | — |
| Creating, transpiling, or auditing rules | `@references/rules.md` | `templates/rules/` |
| Writing effective, compact rules | `@references/rules/best-practices.md` | — |
| Simulating rules on platforms without native support | `@references/rules/hooks-and-simulation.md` | — |
| Platform dialects (Copilot, Cursor, Antigravity, Claude Code, Codex, OpenCode, Hermes) | `@references/rules/platforms/` | — |

Templates: `agent-safety-governance`, `ai-prompt-engineering-best-practices`, `api-mcp-development`, `language-framework-conventions`, `path-scoped-testing`.

## Black-Box Validator

| Script | Invocation | Run when |
|---|---|---|
| `@scripts/validate_rules.py` | `python3 <skill-dir>/scripts/validate_rules.py <rule-path>` | Creating or editing `AGENTS.md` / `.instructions.md` / `.mdc`; checks syntax, dialects, globs, token budgets (exit `0`/`1`) |

Related skills: `agent-skills`, `agent-subagents`, `agent-commands`, `agent-hooks`, `agent-prompts`.
