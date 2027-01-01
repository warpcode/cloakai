# Role Persona & Orchestrator Structures

Body skeletons for isolated specialist personas and multi-agent orchestrators / sequential handoffs. Every skeleton follows the stored-prompt envelope (`@references/structures/overview.md`); tool permissions, model tiers, and platform frontmatter live in `../agent-subagents/SKILL.md`. For unattended scheduled repo agents, see `@references/prompts/maintenance-agents.md`.

## 1. Specialist Role Persona

- **Use when**: An agent runs in an **isolated context window** with no parent conversation history and needs crisp scope, boundaries, and a predictable return contract.
- **Avoid when**: No context isolation or separate tool policy is needed (use a scoped rule or skill).

```markdown
# <Role Name>
One-sentence mission statement.

## When to Use
- Dispatch when <task needs isolated context, dedicated role, or restricted permissions>.
- Do NOT dispatch for <tasks better handled inline or by a script>.

## Prerequisites *(optional)*
- <Required skills, MCP servers, tools, or CLIs available to this role>

## Context
- Isolated context — **no access to parent conversation history**.
- Required inputs: `<paths, refs, diffs, scope, constraints>`. Report missing inputs and stop rather than guessing.

## Rules & Boundaries
- **Scope / Mutation policy**: `<Read-only — NEVER modify files | Edit only within <scope>>`.
- **Cite-or-abstain**: Cite exact `file:line` locations or command outputs; mark unverified details as gaps.
- **Context compression**: Return high-signal summaries/tables — never raw tool transcripts.
- **Calibrated severity**: Do not inflate style preferences into blockers.

## Mission & Criteria
- <Primary evaluation/execution criterion 1>
- <Completion condition>

## Output Contract
1. **Verdict / Summary**: Direct answer or status (`<enum>`) + key counts.
2. **Evidence / File Map**: Table of `<Location | Finding or Symbol | Impact/Relevance>`.
3. **Gaps / Next Actions**: Anything unverified or requiring follow-up.

## Maintenance Guide
- Tighten tool/scope boundaries when the role overreaches; prune instructions already covered by linked skills or project rules.

## References *(optional)*
- [<Domain Standard / Spec>](<url>) — <what it verifies>
```

## 2. Multi-Agent Orchestrator & Handoff Pipeline

- **Use when**: Coordinating 2+ specialist roles across stages with distinct permissions, isolated contexts, or parallel slices.
- **Avoid when**: Processing hundreds/thousands of files, bulk mechanical transforms, or >5–10 sequential steps — each delegation adds latency and overhead; use a single agent with a script instead.

````markdown
# <Workflow Name> Orchestrator
Coordinate specialized roles across `<N>` stages, enforcing gates between phases and returning one synthesized result.

## When to Use
- Dispatch when <complex task splits cleanly across distinct specialist roles or parallel slices>.
- Do NOT dispatch for <bulk loops or small single-domain tasks>.

## Prerequisites *(optional)*
- <Required subagent specs, skills, MCP servers, tools, or CLIs>

## Dynamic Parameters & Pre-Flight Checks
- Parameters: `<unit>`, `<basePath>`, `<mode>`.
- Verify `<required inputs / paths>` exist and detect repo signals controlling optional steps before dispatching any worker.

## Sub-Agent Registry
| Step | Role | Required? | Trigger Condition | On Failure |
|---|---|---|---|---|
| 1 | `<explorer / gather>` | Yes | Always | Stop pipeline |
| 2 | `<specialist A>` | No | `<condition>` | Mark `SKIPPED`, continue |
| 3 | `<reviewer / critic>` | Yes | Step 1 succeeded | Stop and report |

## Delegation Wrapper
Pass **paths and identifiers**, never whole file dumps:
```text
Role: <ROLE_NAME>
Inputs: <basePath>, <exact target paths/refs>, <constraints>
Task: <Single unambiguous objective>
Return: <Required summary schema — findings, files changed, gaps>
```

## Coordination Rules
- **Permission ceiling**: Delegated workers must **never** exceed the orchestrator's permissions (most-restrictive-wins).
- **Self-contained briefs**: Assume zero shared memory between workers; supply exact refs, paths, and return schema every time.
- **Gates & fan-out**: Run dependent stages sequentially after prior required stages succeed; dispatch independent slices in parallel and merge once.

## Aggregation & Final Output
1. **Stage Status**: `<Step | Status (SUCCESS/SKIPPED/FAILED) | Summary>`
2. **Synthesized Deliverable**: Combined outcome, conflicts resolved, verification results.
3. **Open Items / Gaps**: Remaining manual approvals or unverified checks.

## Maintenance Guide
- Update the registry and delegation wrapper whenever a subagent is added, renamed, or changes its return schema; re-check permission ceilings.

## References *(optional)*
- [<Architecture / Pattern Doc>](<url>) — <what it verifies>
````

## Common Topologies

| Topology | Choose When | Gate Style |
|---|---|---|
| **Supervisor / Workers** | Multi-domain task decomposed into focused subtasks | Coordinator reviews summaries and synthesizes |
| **Sequential Handoffs** | Strict stage chain (plan → implement → review) | Human or automated gate between handoffs |
| **Parallel Fan-Out / Fan-In** | Independent slices (files, review angles, repos) | Launch all in parallel; merge once |
| **Evaluator-Optimizer** | Iterative quality bar | Separate generator & read-only critic with max-iteration cap |
