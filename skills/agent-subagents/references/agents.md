# Authoring Subagent Definitions

Custom agents and subagents own **role personas, multi-step workflows, orchestration, isolated context windows, and least-privilege tool policies**. Domain knowledge and black-box scripts belong in Skills — see `../agent-skills/references/artifact-decision-matrix.md`.

Platform-specific paths, frontmatter keys, and exact tool names live in `@references/platforms.md`.

## Role Archetypes

| Archetype | Focus | Permissions & Model Tier | Template |
|---|---|---|---|
| **Auditor / Reviewer** | Read-only security, quality, diff review | `read: allow`, `edit: deny`, `bash: deny` (or `git diff` only); low temp | `templates/agents/auditor-reviewer.md` |
| **Researcher / Explorer** | Broad codebase grepping, log scans, web docs | `read: allow`, `edit: deny`, `web: allow`, `bash: deny`; cheap fast tier (`flash`, `haiku`, `gpt-4o-mini`) | `templates/agents/researcher-explorer.md` |
| **Coordinator Orchestrator** | Multi-stage decomposition, delegation, synthesis | Subagent-dispatch tool + top-tier reasoning model | `templates/agents/coordinator-orchestrator.md` |
| **Specialist Implementer** | Domain code generation / refactoring | `read: allow`, `edit: allow`, safe `bash`; flagship tier | *(adapt any template)* |
| **Maintenance Janitor** | Dead-code cleanup, tech debt | `read: allow`, `edit: allow`, test/lint `bash`; worktree isolation | *(adapt any template; enforce symlink safety & preserve error handling)* |

## House Rules & Best Practices

1. **Cheap model routing for high-noise exploration**: Broad grepping, file-tree sweeps, and large log reads MUST run on a lightweight tier (`flash`, `flash_lite`, `haiku`, `gpt-4o-mini`), never the flagship coordinator model.
2. **Least privilege by default**: Reviewers and explorers deny edits and unrestricted shell execution. Never ship a "God subagent" with all tools and vague instructions.
3. **Context completeness**: Subagents cannot see parent conversation history. Delegation prompts MUST supply explicit paths, target refs/diffs, constraints, and required output format.
4. **Loop caps (`maxTurns` / `steps`)**: Cap subagent loops (typically `10–25` turns) to prevent runaway retries on failures.
5. **Verdict-first output contract**: Return verdict/summary first, followed by evidence citing exact `file:///path#L10-L20` locations and confidence levels — never raw tool transcripts.
6. **No skill evals for pure subagents**: Validate subagents by schema correctness, least-privilege tool inspection, description trigger clarity, and one targeted test invocation.

## System Prompt Body Structure

Assemble subagent prompt bodies with four clean sections (see `../agent-prompts/references/prompts.md` for prompt craft):

- `## Context` — Scope, inputs, non-inherited state expectations.
- `## Rules` — Negative constraints, tool/safety boundaries, cite-or-abstain.
- `## Task` — Role goal and acceptance criteria (no manual step-by-step CoT scaffolding).
- `## Output Contract` — Machine- or synthesis-ready schema (verdict, table, diff, checklist).

## Multi-Agent Orchestration Topologies

| Topology | Use When | Notes |
|---|---|---|
| **Supervisor / Workers** | Complex multi-domain tasks | Coordinator decomposes, dispatches self-contained tasks, synthesizes one report |
| **Sequential Quality Gates** | Dependent phases (explore → implement → review) | Each stage passes explicit criteria before the next starts |
| **Parallel Fan-Out / Fan-In** | Independent slices (files, PRs, review angles) | Dispatch all read/audit workers in parallel; merge findings once |
| **Evaluator-Optimizer** | Iterative quality threshold | Separate generator and read-only critic with bounded max iterations |

## Creation & Validation Workflow

1. Pick archetype and target platform schema from `@references/platforms.md`.
2. Copy the nearest template from `templates/agents/`, keep only the target platform's frontmatter keys, and tighten tools/model tier.
3. Write a concise third-person `description` stating exact delegation triggers.
4. Validate:
   - General: `python3 <skill-dir>/scripts/validate_agents.py <path-to-agent-or-dir>`
   - Antigravity strict: `python3 <skill-dir>/scripts/validate_agents.py --platform antigravity <path>`
