---
name: agent-skills
description: Use when creating, validating, or evaluating SKILL.md skills.
---

# Agent Skills Authoring

Standalone guide and validator suite for skill packages. Skills are **domain knowledge centres + single-agent workflows + black-box scripts**; role personas and multi-agent orchestration belong in agents (see the `agent-subagents` skill).

## Hard Prohibitions & Requirements for `SKILL.md`

- **Minimal, token-efficient `description`** — `description` loads into every turn across the entire skill catalog. Keep it as small as possible (single `Use when ...` clause, `<= 200` chars without warning, target `<= 120` chars) while passing `evals.py --mode triggers` (`recall >= 0.9`, `fpr <= 0.1`); never repeat capability + trigger sentences, list platform names, or stuff benchmark-specific phrases.
- **No subagent JSON orchestration or delegation protocols** — put them in an agent or command.
- **No dated war stories** — distill timeless gotchas into `@references/`; turn repeated commands into `@scripts/`.
- **No shell loops, `jq` chains, or inline `python3 -c`** — put deterministic logic behind `--help` in `@scripts/`.

## Routing

| Need | Reference / Workflow | Template |
|---|---|---|
| Choosing Skill vs Agent vs Command vs Rule vs Hook | `@references/artifact-decision-matrix.md` | `templates/knowledge-centre.md` |
| Creating or auditing a skill package | `@references/skills.md` | `templates/skills/` |
| Package layout and naming | `@references/skills/skill-structure.md` | — |
| Script conventions | `@references/skills/script-standards.md` | — |
| Audit procedure | `@references/skills/audit-workflow.md` | — |
| Wrapping a CLI as a skill | `@references/skills/cli-integration/cli-to-skill.md` | `templates/skills/integration-tool.md` |
| Running schema, trigger, and task evals | `@workflows/run-skill-evals.md` | `evals/evals.json` |

## Black-Box Scripts

Run `python3 <skill-dir>/scripts/<name>` with `--help`; do not read source.

| Script | Invocation | Purpose | Output |
|---|---|---|---|
| `@scripts/validate.py` | `validate.py [--strict-evals] [--json] <skill-dir>` | Validate package structure, `@` links, script compile/tests, `evals/evals.json` | `<check> : PASS\|FAIL\|WARN` or JSON `{results, failed}` (exit 0/1) |
| `@scripts/evals.py` | `evals.py --mode schema\|triggers\|tasks [--json] [--out <path>] <skill-dir>` | Eval schema + workflow coverage, metadata-only routing simulation, task benchmarks | Text summary or JSON `{mode, ok, results}` (exit 0/1) |
| `@scripts/audit_bundled_scripts.py` | `audit_bundled_scripts.py [--sessions 200] [--json] <skill-dir>` | Audit empirical bundled script usage across recent sessions | JSON `{skills, total_skills, total_scripts}` |

Other artifact types are covered by sibling skills: `agent-subagents`, `agent-commands`, `agent-rules`, `agent-hooks`, `agent-prompts`.
