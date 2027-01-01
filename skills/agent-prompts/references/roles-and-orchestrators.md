# Role Persona & Orchestrator Structures

Body skeletons for isolated specialist personas, multi-agent orchestrators / sequential handoffs, and unattended scheduled agents. Every skeleton follows the stored-prompt envelope (`../SKILL.md#stored-prompt-envelope`); tool permissions, model tiers, and platform frontmatter live in `../../agent-subagents/SKILL.md`.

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

### Common Topologies

| Topology | Choose When | Gate Style |
|---|---|---|
| **Supervisor / Workers** | Multi-domain task decomposed into focused subtasks | Coordinator reviews summaries and synthesizes |
| **Sequential Handoffs** | Strict stage chain (plan → implement → review) | Human or automated gate between handoffs |
| **Parallel Fan-Out / Fan-In** | Independent slices (files, review angles, repos) | Launch all in parallel; merge once |
| **Evaluator-Optimizer** | Iterative quality bar | Separate generator & read-only critic with max-iteration cap |

## 3. Scheduled / Unattended Agent

- **Use when**: Unattended scheduled or async coding runs in a fresh VM with no human to answer questions and typically local-clone-only visibility.
- **Avoid when**: Interactive human feedback or live remote PR/issue API inspection is available (use a **Specialist Role Persona** or **Phased Workflow**).

```markdown
# <Scheduled Agent Name>
One-sentence mission statement (e.g., find and safely fix one high-impact issue matching <criteria>).

## When to Use
- Run on a recurring unattended schedule against a repository checkout.
- Do NOT use for interactive requests or tasks requiring live remote PR/issue state.

## Prerequisites *(optional)*
- <Local repo tools/tests expected in the VM; stack is discovered from repo files rather than hardcoded>

## Environment Constraints
- **Fresh VM & no memory**: Each run starts clean with no memory of prior runs.
- **Local clone only**: No remotes, PR API, or issue tracker visibility; the platform creates branches and PRs. Never instruct the agent to fetch, push, or call PR/issue APIs manually.
- **Unattended (no "ask first")**: Nobody can answer questions mid-run; convert recommendations into final-message notes instead of acting on ambiguous changes.
- **Standalone prompt**: Scheduled tasks cannot usually include shared files — inline every required rule.

## Principles
- **No-op is success**: Doing nothing is a successful run. Never invent work to justify the run.
- **One PR = one concern**: Smallest coherent diff that fully resolves the finding.
- **Evidence required**: State the problem in one sentence backed by `file:line`, command output, or tool report.

## Step 1: Orient & Baseline
- Check whether the clone is shallow (`git rev-parse --is-shallow-repository`); if so, note limited history checks and stay conservative.
- Discover real install, lint, test, and build commands from repo docs and CI files — never hardcode a stack.
- Read any human-maintained ignore list (e.g., areas/ideas not to touch) if present.
- Run baseline checks once on the untouched checkout and record pre-existing failures.
- *(Optional)* Apply a deterministic **focus slice** (e.g., one top-level directory rotated by week number) to reduce repeat findings across runs.

## Step 2: Local Dedupe Gate
- Check candidate findings against: (a) the ignore list, (b) current code, and (c) local git history (recent commits and reverts — a revert signals rejection).
- **Disclose the blind spot**: Open and rejected PRs are invisible locally; never claim they were checked.

## Step 3: Threshold & Do-Not-Ship Gate
- **Evidence bar**: `<What qualifies vs. hunches that must be skipped>`.
- **Impact threshold**: `<Concrete metric/severity bar required before editing>`.
- **Do Not Ship**: `<Explicit exclusions — style nits, speculative refactors, new deps, public API changes, etc.>`.
- If nothing clears the threshold, **stop with no commit/PR** and list short "Near misses" (`finding`, `file:line`, `why skipped`) in the final message.

## Step 4: Change Discipline & Honest Verification
- **No repo litter**: Commit only the fix and its tests — never create/edit agent-named state dirs, journals, ledgers, or housekeeping files. Put lessons and recommendations in the final message only.
- Run discovered checks against the baseline; add a failing-then-passing regression test where testable.
- Never claim tests pass unless run and observed passing; disclose unrun checks explicitly.

## Output Contract (PR & Final Message)
- **PR body**: Problem (+ evidence), Change (+ rationale), Verification (+ baseline caveats), Risk & rollback, Confidence (`High` | `Medium`; never open `Low`), Dedupe check (code, history, ignore list; open/rejected PRs unavailable).
- **Final message**: Summary/link, near misses, and recommendations that required human judgment.

## Maintenance Guide
- Tighten the evidence bar, impact threshold, or `Do Not Ship` list whenever runs produce noisy or duplicate PRs; delete and recreate scheduled tasks if the runner cannot edit prompts in place.

## References *(optional)*
- [<Scheduler / Platform Docs>](<url>) — <current runner limits, quotas, and clone behavior>
```
