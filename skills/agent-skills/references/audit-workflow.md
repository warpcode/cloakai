# Skill Audit Workflow

Procedure and report contract for auditing a skill package's cost, gather-first correctness, empirical script usage, and progressive disclosure.

## Audit Steps

1. **Static validation & trigger evals**: Run `@scripts/validate.py --strict-evals <target-skill>` and `@scripts/evals.py --mode triggers <target-skill>` (see `@workflows/run-skill-evals.md`). Verify `SKILL.md` is `< 500` lines (routing hub `< 120`), uses a minimal single-clause `Use when ...` `description` (`<= 200` chars), and keeps scripts compliant with `@references/script-standards.md`.
2. **Gather-before-act & scripting efficiency**:
   - Confirm mutations are preceded by one gather script that resolves identity once and takes one snapshot.
   - Check scripts for silent defaults (`or {}`, `or []`, `or False`, `get(..., default)`) on remote data that turn missing checks into passing verdicts.
   - Count tool calls per documented workflow step (`> 3` = missing bundle script); flag prose loops, `jq` chains, inline `python3 -c`, atomic call chains, unreached scripts, and large stdout payloads missing `--out`.
3. **Empirical script usage**: Run `python3 <skill-dir>/scripts/audit_bundled_scripts.py <target-skill> --sessions 200` (or `validate.py --audit-script-usage <target-skill>`):
   - **ACTIVE** (`>= 5` invocations): keep.
   - **LOW_USAGE** (`1-4` invocations): consider folding into a composite script.
   - **NEVER_USED** (`0` invocations, documented): evaluate for deprecation/removal.
   - **ORPHAN** (`0` invocations, undocumented): strong dead-code removal candidate.
4. **Generalization check**: Remove hardcoded paths, single-session over-fitting, and bare `MUST` stacking lacking rationale.

## Cost-of-Skill Rubric

| Metric | Formula | Bad | Good |
|---|---|---|---|
| Tool calls per workflow | documented invocations | `> 20` | `<= 5` |
| Calls per step | invocations / steps | `> 3` | `1` |
| Script-to-instruction ratio | scripts / documented steps | `0` | `>= 1` bundle per multi-call step |
| Correlation risk | steps reading same resource twice | `> 0` | `0` (one snapshot) |
| Gather coverage | facts needed to act / facts gathered first | `< 1` | `1` |
| Undeclared gaps | retrieval failures returned as defaults | `> 0` | `0` |

## Audit Report Contract

Always quantify mechanical savings (e.g. "14 calls collapsed into 1 bundle with `--out`, eliminating stdout truncation risk"), not vague prose feedback.

```markdown
# [Skill Name] Audit Report

## 1. Trigger Check
- **Description Quality**: [length, single-clause check, duplicate/stuffing findings]
- **Routing Reliability**: [recall/FPR or under/over-trigger risks]

## 2. Structure & Compliance
- **Frontmatter & Layout**: [PASS/FAIL]
- **Progressive Disclosure**: [SKILL.md lines, reference offloading]
- **Script Hygiene**: [`--help`, compile/tests, stdlib-default]

## 3. Gather-Before-Act
- **Gather Step**: [single script or "none"]
- **Coverage**: [facts needed / facts gathered]
- **Mutations Without Gather / Silent Defaults / Identity**: [findings + line refs]

## 4. Scripting Efficiency
- **Tool Calls Per Step**: [N]
- **Loops In Prose / Atomic Chains / Correlation Risk**: [locations]
- **Verdict**: [script-first | partially scripted | narration-only]

## 5. Empirical Script Usage (N sessions)
- **Active / Low Usage / Never Used / Orphan**: [script names + counts]

## 6. Recommended Actions
1. [Highest-impact fix first — typically the gather bundle script]
```
