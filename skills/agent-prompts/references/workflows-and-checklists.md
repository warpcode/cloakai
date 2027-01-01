# Workflows, Checklists, Parameterized & Discovery Prompt Structures

Body skeletons for task guides, phase-gated workflows, audit/verification checklists, parameterized prompts, and guided discovery / interview protocols. Every skeleton follows the stored-prompt envelope (`../SKILL.md#stored-prompt-envelope`); frontmatter and paths live in `../../agent-skills/SKILL.md` and `../../agent-commands/SKILL.md`.

## 1. Flexible Task Guide / Runbook

- **Use when**: Teaching an on-demand capability or repeatable procedure where context, gotchas, and troubleshooting help.
- **Avoid when**: Hard sequential stops or human approvals are mandatory between stages (use a **Phased Workflow**).
- **Resource distinction**: Keep static outputs (*as-is*), editable scaffolds, on-demand docs, and black-box scripts in separate folders.

```markdown
# <Capability Name>
One-sentence statement of what this guide enables.

## When to Use
- Use when <concrete user intent or scenario 1>.
- Use when <scenario 2>.
- Do NOT use for <adjacent task — point to right guide>.

## Prerequisites *(optional)*
- <Required skill, MCP server, tool, CLI/command, or auth/config> — `<check or install command>`

## Procedure (or Decision Guidelines)
Use **numbered steps** only when order matters; use **bullets** for open-ended work.
1. <Imperative action> — `<exact command or reference>`
2. <Imperative action> — expected outcome: `<observable check>`

## Gotchas
- **Never** `<action>` — `<underlying failure mode>`.

## Troubleshooting
| Symptom | Solution |
|---|---|
| `<Observable error or hang>` | `<Exact diagnostic or fix>` |

## Verification
- Run `<command>` and confirm `<exit code / output>`.

## Maintenance Guide
- Re-smoke-test commands and update `Gotchas`/`Troubleshooting` whenever tools, APIs, or observed failure modes change.

## References *(optional)*
- [<External Doc / Spec>](<url>) — <what it verifies>
```

## 2. Phased Workflow (Phase-Gated Protocol)

- **Use when**: Multi-stage operations with real risk of skipping orientation, mutating before approval, or forgetting post-action verification.
- **Avoid when**: The task is 2–3 linear steps or purely exploratory.

```markdown
# <Workflow Name>
Read-only until Phase <M>, where <mutation> requires explicit approval.

## When to Use
- Use when running <multi-stage operation with mutation/risk>.
- Do NOT use for <simple read-only lookup or trivial edit>.

## Prerequisites *(optional)*
- <Required skills, MCP servers, tools, CLIs, or auth> — `<check command>`

## Core Invariants
1. **Gather before judging**: Capture state once before forming conclusions.
2. **Zero silent omissions**: Surface every gap/error explicitly — never default missing checks to passing.
3. **Gated mutations**: Never execute `<mutating action>` before the approval gate.

### Phase 0: Orient & Preflight *(Read-only)*
**Why**: `<Failure mode prevented by orienting first.>`
1. Gather `<state, context, blockers>` via `<command>`. Stop if `<hard blocker>`.
**Exit Gate**: `<Observable condition proving state is safe.>`

### Phase 1: <Analyze / Plan / Scan>
**Why**: `<One-line rationale.>`
1. <Atomic action>; classify each item as `<Category A | Category B | Blocker>`.
**Exit Gate**: `<Observable condition.>`

### Phase 2: Approval Gate *(Before Mutating)*
Present: (1) **Context & state**, (2) **Exact plan** (+ what is left out), (3) **Findings, checks & gaps**. Wait for explicit approval.
**Exit Gate**: Explicit approval received for exact scope and plan.

### Phase 3: Execute & Verify
1. Apply approved actions one unit at a time; halt and report on failure.
2. Run `<verification command>` to confirm landed state matches the plan.
**Exit Gate**: `<Final state confirmed and remaining gaps reported.>`

## Maintenance Guide
- Adjust phase gates when approval rules, tooling, or failure modes change; remove obsolete phases rather than layering exceptions.

## References *(optional)*
- [<Policy / Upstream Doc>](<url>) — <what it verifies>
```

**Strict Sequential / State-Tracked Variant**: Use *only* when a workflow spans many turns or cannot safely combine stages — add upfront mandatory rules (no skipping/combining phases), track state in one agreed artifact (TODO list or external file), and stay quiet between gates until completion.

## 3. Audit / Review / Verification Checklist

- **Use when**: Reviewing code, docs, configs, PRs, or outputs against objective criteria without silently passing unchecked items.
- **Avoid when**: Creating new content from scratch with no review criteria.

```markdown
# <Target> Audit Checklist
One-line summary of what this checklist verifies.

## When to Use
- Use when auditing, reviewing, or verifying <target artifact>.
- Do NOT use for <greenfield authoring without review criteria>.

## Prerequisites *(optional)*
- <Required skills, MCP servers, tools, CLIs, or auth> — `<check command>`

## Scope & Grounding
- Read-only unless asked to apply fixes. **Cite-or-abstain**: `<file:line or command output>` required.
- **Explicit gaps**: Mark unrun or unreadable checks as `GAP`, never `PASS`.

## Checklist Criteria
### <Category 1: e.g., Correctness / Security>
- [ ] <Binary, verifiable assertion>
### <Category 2: e.g., Completeness / Tests>
- [ ] <Binary, verifiable assertion>

## Severity & Verdict Rubric
- **CRITICAL / FAIL**: `<blocks completion; concrete impact>`
- **WARNING**: `<real defect or risk; non-blocking>`
- **SUGGESTION**: `<optional improvement>`
- **GAP**: `<could not verify — state why; never inflate severity on missing evidence>`

## Priority Signals (Gap vs. Defect)
| Observation | Proof Required Before Calling a Defect |
|---|---|
| `<Missing guarantee in snippet>` | Check caller/config/upstream contract first — otherwise report as `GAP`, not `DEFECT` |
| `<Suspicious pattern or rule violation>` | Trace a reachable path and concrete violated requirement; document the compensating controls checked |

## Output Contract
1. **Verdict**: `<PASS | FAIL | APPROVE | REQUEST_CHANGES>` + counts (`Critical / Warning / Suggestion / Gap`).
2. **Coverage Denominator**: Report executed, evaluated, and skipped counts explicitly (`N/M evaluated, K gaps`) — never hide unverified checks inside a headline pass percentage.
3. **Findings**: Table of `Severity | Location | Defect & Impact | Evidence | Fix`.
4. **Unverified / Gaps**: List every skipped check and what is needed to verify it.

## Maintenance Guide
- Add checks for newly observed defects; prune criteria that are now enforced automatically by CI or linters.

## References *(optional)*
- [<Standard / Checklist Source>](<url>) — <what it verifies>
```

## 4. Parameterized / Input-Driven Task Prompt

- **Use when**: A reusable prompt runs with different targets, paths, or modes supplied by the user or workspace context.
- **Avoid when**: Parameters are fixed or obvious from a single repository command.

```markdown
# <Task Name>
One-line summary of what this parameterized task produces.

## When to Use
- Use when executing <repeatable task> with caller-supplied `<target/mode>`.
- Do NOT use when <fixed-scope guide applies>.

## Prerequisites *(optional)*
- <Required skills, MCP servers, tools, CLIs, or auth> — `<check command>`

## Inputs
| Parameter | Required | Default | Description |
|---|---|---|---|
| `<target>` | Yes | — | `<What it identifies and valid format>` |
| `<mode>` | No | `<default>` | `<Enum values and behavior>` |
| `<outputDir>` | Derived | `<base>/<target>` | `<Where outputs are written>` |

**Resolution order**: (1) explicit user prompt → (2) active file/selection → (3) workspace defaults → (4) **if still missing, ask and stop** before mutating.

## Workflow & Output Definition
1. Validate `<inputs>`, execute `<core task>` on `<target>`, and verify `<success criteria>`.
2. **Format & location**: `<exact path or response format>`. **Failure triggers**: `<when to halt/retry/ask>`.

## Maintenance Guide
- Update input tables, defaults, and validation steps when parameters or downstream output paths change.

## References *(optional)*
- [<Template / Spec Source>](<url>) — <what it verifies>
```

## 5. Guided Discovery / Interview Protocol

- **Use when**: Requirements, boundaries, or trade-offs must be uncovered interactively before producing a design, plan, or spec (e.g., scoping, architecture discovery, requirements interviews).
- **Avoid when**: All inputs are already known or the task runs unattended (use a **Parameterized Task Prompt** or **Scheduled / Unattended Agent**).

```markdown
# <Discovery Topic>
One-line summary of the design, plan, or spec this interview produces.

## When to Use
- Use when requirements, constraints, or trade-offs are unclear before building or designing `<target>`.
- Do NOT use when a complete spec already exists or the run is unattended.

## Prerequisites *(optional)*
- <Existing specs, repo docs, or decision records to read first before asking questions>

## Interview Rules
- **One turn = one decision**: Connect each question briefly to the last answer (what changed → what remains open → question). Never bundle unrelated topics into one prompt.
- **Early-sketch SLA**: Deliver a first useful sketch immediately when context suffices, or no later than turn 3; continue probing material gaps afterward (depth follows gaps, not a fixed round cap).
- **Do not ask what you can inspect**: Read accessible files/docs first; ask the user for goals, authority, and trade-offs rather than framework minutiae.
- **Stop phrases**:
  - `"that's enough"` / `"go with this for now"` → deliver the best artifact from accumulated context **in the same turn** with open gaps labeled.
  - `"stop"` / `"pause for today"` → halt immediately without generating a new design.
- **Handle unknowns honestly**: On `"I don't know"`, propose a justified option labeled as a `proposal` or log an `open question` with an owner and check.

## Coverage Map & Provenance Register
Track every material area without blurring a proposal with a user decision:

| Area | Decision / Constraint | Status | Owner / Verification |
|---|---|---|---|
| `<Scope / cases / authority / failure / feasibility>` | `<Summary>` | `source-confirmed \| user requirement \| proposal \| assumption \| open question \| not applicable` | `<Who closes it & how>` |

## Readiness & Handoff
Report three independent statuses at completion (never collapse them into one percentage):
1. **Knowledge**: Confirmed vs. proposed vs. open items in the register.
2. **Agreement**: `conditional` | `for approval` | `user-approved` (requires explicit confirmation of the current version).
3. **Handoff**: `sketch` | `detailed with blockers` | `ready for stated scope`.

## Maintenance Guide
- Refine the coverage-map areas when recurring missed requirements appear; keep interview rules focused on decision impact rather than fixed question counts.

## References *(optional)*
- [<Upstream Pattern / Spec>](<url>) — <what it verifies; note verification date and caveats>
```
