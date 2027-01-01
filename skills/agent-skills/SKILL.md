---
name: agent-skills
description: Use when creating, validating, or evaluating SKILL.md skills.
user-invocable: false
disable-slash-command: true
---

# Agent Skills Authoring

Standalone guide and validator suite for skill packages. Skills are **domain knowledge centres + single-agent workflows + black-box scripts**; role personas and multi-agent orchestration belong in `agent-subagents`.

## Hard Prohibitions for `SKILL.md`

- **No subagent JSON orchestration or delegation protocols** — put them in an agent or command.
- **No dated war stories** — distill timeless gotchas into `@references/`; turn repeated commands into `@scripts/`.
- **No shell loops, `jq` chains, or inline `python3 -c`** — put deterministic logic behind `--help` in `@scripts/`.

## Routing

| Need | Resource | Template |
|---|---|---|
| Choosing Skill vs Agent vs Command vs Rule vs Hook | `@references/artifact-decision-matrix.md` | `templates/knowledge-centre.md` |
| Layout, naming, description rules, CLI wrapping & decomposition | `@references/skills.md` | `templates/skills/tool-workflow.md` |
| Black-box script conventions & gap reporting | `@references/script-standards.md` | `templates/skills/tool-workflow.md` |
| Cost rubric, empirical script usage & audit report | `@references/audit-workflow.md` | — |
| Platform-specific keys & quirks (7 tools) | `@references/platforms.md` | — |
| Running schema, trigger & paired task evals | `@workflows/run-skill-evals.md` | `evals/evals.json` |

## Black-Box Scripts

Run `python3 <skill-dir>/scripts/<name>` with `--help`; do not read source.

| Script | Invocation | Purpose | Output |
|---|---|---|---|
| `@scripts/validate.py` | `validate.py [--strict-evals] [--json] <skill-dir>` | Validate package structure, `@` links, script compile/tests, `evals/evals.json` (incl. `files[]` & trigger sanity) | `<check> : PASS\|FAIL\|WARN` or JSON `{results, failed}` (exit 0/1) |
| `@scripts/evals.py` | `evals.py --mode schema\|triggers\|tasks [--json] [--out <path>] <skill-dir>` | Eval schema alias, metadata-only routing simulation, paired task benchmarks | Text summary or JSON `{mode, ok, results}` (exit 0/1) |
| `@scripts/audit_bundled_scripts.py` | `audit_bundled_scripts.py [--sessions 200] [--json] <skill-dir>` | Audit empirical bundled script usage across recent sessions | JSON `{skills, total_skills, total_scripts}` |

Other artifact types: `agent-subagents`, `agent-commands`, `agent-rules`, `agent-hooks`, `agent-prompts`.
