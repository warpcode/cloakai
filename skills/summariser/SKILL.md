---
name: summariser
description: Use when producing executive, action, technical, incident, or distill summaries.
disable-slash-command: true
---

# Summariser

Produce predictable, verifiable summaries using five strict output modes. **Never "just summarise"**: every output MUST conform to one mode below and begin with `Mode: <mode>`.

## Mode Selection

| Mode | Source Artifact | Audience / Intent | Mandatory Output |
|---|---|---|---|
| `executive` | Board update, strategy doc, quarterly report, long email thread | Stakeholder / PM briefing | 3–5 bullets, bottom-line impact, decisions needed |
| `action` | Meeting transcript, standup notes, email thread with tasks | Tracking follow-ups | Owners, deliverables, deadlines, and blockers only |
| `technical` | PR diff, RFC, design doc, technical specification | Engineering review | Architecture changes, breaking changes, dependencies, and edge cases |
| `incident` | Alert log, outage transcript, Slack war-room export, post-mortem draft | Incident review / handoff | Chronological timeline, root cause, blast radius, and mitigation |
| `distill` | Long conversation, multi-doc research bundle, prompt payload | Another LLM context window | Dense, lossless compression of facts, constraints, IDs, and open items |

1. **Explicit mode**: If the user names a mode, follow it strictly.
2. **Unambiguous inference**: If no mode is named, infer it only when source artifact and audience map unambiguously via the table above; declare `Mode: <mode>` on line 1.
3. **Ambiguous request**: If asked to "just summarise" with no clear cue, or if two modes fit equally well (e.g. an incident post-mortem for a VP: `executive` vs `incident`), ask which mode to use instead of blending modes or emitting generic prose.

## Core Invariants & Source Fidelity

- **Prefix line 1 with `Mode: <mode>`** so callers and downstream tools can verify the contract used.
- **No invention**: Never invent owners, deadlines, root causes, metrics, or decisions. Use consistent gap markers: `TBD` (missing owner/deadline in `action`), `Unknown` (unestablished root cause in `incident`), and `[UNSTATED]` (omitted impact/scope/detail across modes).
- **Conflicts**: Report conflicting statements with attribution rather than silently picking one.
- **Exact identifiers**: Preserve ticket IDs, PR numbers, timestamps (with timezone), file paths, symbol names, endpoints, config keys, schema fields, error codes, versions, and quantitative figures verbatim.
- **Plain, direct prose**: Apply `natural-writing` (sibling skill) rules — no padded intros (*"Here is a summary of..."*), closing morals, promotional adjectives, or chatbot residue. Match the source's locale spelling unless specified otherwise (default British English).
- **No silent truncation**: If input length or ambiguity leaves part of the source uncovered, state the gap explicitly.

## 1. `executive`

```markdown
Mode: executive

- [Key point 1 — concrete fact or outcome]
- [Key point 2 — concrete fact or outcome]
- [Key point 3 — concrete fact or outcome]
(3–5 bullets total; no more, no fewer)

**Bottom-line impact**: [Cost, schedule, revenue, risk, or customer effect, or `[UNSTATED]`.]
**Decisions needed**: [Specific decision(s), decision owner, and deadline — or `None stated`.]
```

- Strictly 3–5 lead bullets. Combine minor points rather than exceeding 5; do not pad below 3 if the source genuinely has fewer facts (note why instead).
- Lead with outcomes and risk, not process chronology.
- Exclude implementation internals, code snippets, and meeting banter unless they directly change risk, cost, or schedule.

## 2. `action`

```markdown
Mode: action

| Owner | Deliverable | Deadline | Blocker / Dependency |
|---|---|---|---|
| [Name or `TBD`] | [Concrete action/output] | [Date/time or `TBD`] | [Blocker or `None`] |
```

- Owners, deliverables, deadlines, and blockers **only** — no background discussion, opinions, decisions without tasks, or meeting recap prose.
- Mark unassigned owners or missing deadlines `TBD`; never guess or assign silently.
- Write `None` when no blockers are stated, or `[UNSTATED]` when the source implies unresolved issues without naming them.
- If the source contains zero action items, emit `No action items stated in source.` instead of inventing tasks.

## 3. `technical`

```markdown
Mode: technical

**Architecture changes**:
- [Component/layer/data-flow changes, file/module/API identifiers]

**Breaking changes**:
- [API, schema, CLI flag, config, or behavioural breaks — or `None stated`]

**Dependencies**:
- [New/removed/upgraded libraries, services, migrations, env vars, feature flags — or `None stated`]

**Edge cases & risks**:
- [Boundary conditions, concurrency/retry behaviour, failure modes, rollback limits, untested paths — or `None stated`]
```

- Preserve exact symbol names, endpoints, config keys, schema fields, and version numbers.
- Exclude marketing copy, project management status updates, and high-level goal restatements already captured by titles.
- Distinguish explicitly documented breaking changes/edge cases from inferred risks (label inferences `[Inferred risk]`).

## 4. `incident`

```markdown
Mode: incident

**Timeline**:
- `[YYYY-MM-DD HH:MM TZ]` — [Event / alert / action / state change]

**Root cause**: [Confirmed trigger and contributing cause — or `Unknown (not established in source)`]

**Blast radius**: [Affected services, regions, users/customers, duration, error rate/data loss — mark missing dimensions `[UNSTATED]`]

**Mitigation**:
- **Immediate**: [What stopped or contained the impact, or `None stated`]
- **Follow-up**: [Preventive/remediation actions with owner/ticket if stated, or `None stated`]
```

- Sort the timeline strictly chronologically and retain original timestamps/timezones verbatim (mark missing timestamps `[time unstated]`).
- Never speculate on root cause; if logs show only symptoms, state the symptom and write `Unknown` for confirmed root cause.
- Separate immediate containment from permanent remediation.
- Exclude unrelated chatter and blame language.

## 5. `distill`

```markdown
Mode: distill

**Goal / Context**: [1–2 tight lines stating scope and objective]
**Facts & Decisions**: [Compact bullet or semicolon-delimited lines retaining every material fact, decision, rationale, constraint, threshold, and metric]
**Identifiers & Paths**: [Exact names, URLs, paths, IDs, versions, commands, error strings, dates]
**Open Questions / Unresolved**: [Unanswered items, conflicts, assumptions, `[UNSTATED]` gaps]
```

- Optimise for **maximum fact density per token** while staying **lossless** for decisions, constraints, exact numbers, IDs, negation (`MUST NOT` vs `SHOULD NOT`), and unresolved conflicts.
- Strip filler, greetings, narrative transitions, repetition, and rhetorical framing completely.
- Do NOT drop caveats, conditional logic (*"only if X"*), or minority objections that change downstream reasoning.
- Do NOT replace specific values with vague paraphrases (*"a few hours"* instead of *"3.5h"*).
- Do NOT write conversational prose or instructions not present in the source.
