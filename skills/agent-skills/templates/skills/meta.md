---
name: <capability>-meta
description: Use when creating, auditing, or refining SKILL.md skill packages.
---

# Meta / self-improving template

Use for skills that author, audit, or optimize other skills.
Check existing coverage first — no duplicates.

### Objective
Convert repeated procedures and developer corrections into reusable skills.

### Improvement Loop

#### Step 1: Ingest
1. Scan the transcript for repeated procedures/corrections/tool issues.
2. Isolate the reusable core pattern from conversation-specific state.

#### Step 2: Scaffold
1. Generate valid frontmatter (folder name == `name`; minimal single-clause `Use when ...` description <=200 chars).
2. Write the body in third-person imperative using the closest category template.
3. Append Gotchas capturing the exact error/correction that triggered creation
   (the triggering error is the highest-value debugging context).

### What NOT to Do
- No duplicate/overlapping skills — grep repo + `~/.agents/skills/` first.
- No essays; frame everything as executable workflows.

### Validation Gate
- Run the `agent-skills` validator (`scripts/validate.py`) on the new skill.
