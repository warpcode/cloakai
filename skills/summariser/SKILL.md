---
name: summariser
description: Use when summarising any document, thread, transcript, diff, or paper, or producing brief (TL;DR), executive, action, technical, incident, distill, decision, delta, or research summaries.
user-invocable: false
disable-slash-command: true
---

# Summariser

Produce predictable, verifiable summaries using nine strict output modes. **Never "just summarise"**: every output MUST conform to one mode below and begin with `Mode: <mode>`.

## When to Use

- Use when summarising documents, threads, transcripts, PR diffs, incident logs, multi-doc context bundles, redlines, or research papers across the nine output modes below.
- Do NOT use for prose rewriting or de-AI editing — route to `natural-writing`.
- Do NOT use for drafting new workplace documents, emails, or statements — route to `document-authoring`.
- Do NOT use for authoring a new ADR/MADR — route to `project-management`.
- Do NOT use for full bug or security code reviews — route to `code-review` (workflow) or `code-engineering` (rubrics).

## Mode Selection

| Mode | Source signals (used for inference) | Audience / Intent | Mandatory Output |
|---|---|---|---|
| `brief` | Any source with no stronger signal (articles, docs, emails, posts) — **the default** | Quick orientation | One-line TL;DR, 2–4 sentence summary, optional detail bullets |
| `executive` | Board update, strategy doc, quarterly report; request names a VP, board, or stakeholder | Stakeholder / PM briefing | 3–5 bullets (fewer if < 3 distinct facts), bottom-line impact, decisions needed |
| `action` | Meeting transcript, standup notes, email thread with assigned tasks; request asks for "actions", "todos", "follow-ups" | Tracking follow-ups | Owners, deliverables, deadlines, and blockers only |
| `technical` | PR diff, RFC, design doc, technical specification, commit log | Engineering review | Architecture changes, breaking changes, dependencies, and edge cases |
| `incident` | Alert log, outage transcript, Slack war-room export, post-mortem draft | Incident review / handoff | Chronological timeline, root cause, blast radius, and mitigation |
| `distill` | Long conversation, multi-doc bundle; request mentions another LLM, context window, or handoff prompt | Another LLM context window | Dense, lossless compression of facts, constraints, IDs, and open items |
| `decision` | Debate thread, steering/design meeting, RFC discussion where options were weighed; request asks "what did we decide" | Decision log / audit trail | Decision, status, context, options with outcomes, consequences, dissent |
| `delta` | Two versions of one prose document (policy, spec, contract, terms, config doc), a redline, or tracked changes; request asks "what changed" | Change review | Compared versions, added, removed, changed (old → new), impact |
| `research` | Academic paper, preprint, benchmark, vendor study, white paper, literature bundle | Evidence assessment | Question, method, findings, evidence strength, limitations, citation |

1. **Explicit mode**: If the user names a mode (or an unambiguous synonym: "TL;DR" → `brief`, "what changed" → `delta`, "decision log" → `decision`, "abstract" / "paper summary" → `research`), follow it strictly.
2. **Self-assessed mode**: If no mode is named, assess the source material and request against the **Source signals** column and pick the single best-fitting mode yourself. Do not ask the user which mode to use.
   - Audience cues in the request outrank artifact type (a post-mortem "for the VP" → `executive`; the same post-mortem "for the on-call handoff" → `incident`).
   - Code or commit diffs → `technical`; prose document versions → `delta`.
   - `delta` requires two versions, a redline, or tracked changes. With only one version, do not use `delta`.
3. **Default**: If no mode's signals clearly match, or two modes fit equally well after applying the cues above, use `brief`. Never blend modes or emit generic prose.
4. **Declare the choice**: Line 1 is `Mode: <mode>`. When the mode was not explicitly requested, append the basis: `Mode: <mode> (inferred: <short signal>)` or `Mode: brief (default)`.

## Core Invariants & Source Fidelity

- **Prefix line 1 with `Mode: <mode>`** so callers and downstream tools can verify the contract used.
- **No invention**: Never invent owners, deadlines, root causes, metrics, decisions, rejection reasons, or findings. Use consistent gap markers: `TBD` (missing owner/deadline in `action`), `Unknown` (unestablished root cause in `incident`), and `[UNSTATED]` (omitted impact/scope/detail across modes).
- **Conflicts**: Report conflicting statements with attribution rather than silently picking one.
- **Exact identifiers**: Preserve ticket IDs, PR numbers, timestamps (with timezone), file paths, symbol names, endpoints, config keys, schema fields, error codes, versions, DOIs, clause numbers, and quantitative figures verbatim.
- **Plain, direct prose**: Apply `natural-writing` (sibling skill) rules — no padded intros (*"Here is a summary of..."*), closing morals, promotional adjectives, or chatbot residue. Match the source's locale spelling unless specified otherwise (default British English).
- **No silent truncation**: If input length or ambiguity leaves part of the source uncovered, state the gap explicitly.

## 1. `brief`

```markdown
Mode: brief

**TL;DR**: [One sentence, ≤ 30 words, bottom line up front.]

**Summary**: [2–4 sentences covering the main point, key supporting facts, and any conclusion or ask.]

**Detail**:
- [Optional: up to 5 bullets of the most important specifics]
```

- Lead with the conclusion or main claim, not the source's chronology or framing.
- Omit **Detail** for short sources (roughly one page or less) where the Summary already covers every material point.
- Keep the source's own hedges and attributions (*"the author argues"*, *"reportedly"*); do not upgrade opinion to fact.

## 2. `executive`

```markdown
Mode: executive

- [Key point 1 — concrete fact or outcome]
- [Key point 2 — concrete fact or outcome]
- [Key point 3 — concrete fact or outcome]
(3–5 bullets; fewer only if the source has < 3 distinct facts — note why)

**Bottom-line impact**: [Cost, schedule, revenue, risk, or customer effect, or `[UNSTATED]`.]
**Decisions needed**: [Specific decision(s), decision owner, and deadline — or `None stated`.]
```

- Target 3–5 lead bullets. Combine minor points rather than exceeding 5; do not pad below 3 if the source genuinely has fewer facts (note why instead).
- Lead with outcomes and risk, not process chronology.
- Exclude implementation internals, code snippets, and meeting banter unless they directly change risk, cost, or schedule.

## 3. `action`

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

## 4. `technical`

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

## 5. `incident`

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

## 6. `distill`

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

## 7. `decision`

```markdown
Mode: decision

**Decision**: [What was decided, in one sentence — or `Not yet decided`]
**Status**: [Proposed | Accepted | Rejected | Deferred | Superseded | `[UNSTATED]`]
**Decided by / when**: [Person, group, or forum and date — or `[UNSTATED]`]

**Context**: [Problem, forcing constraint, and deadline that prompted the decision]

**Options considered**:
| Option | For | Against | Outcome |
|---|---|---|---|
| [Option A] | [Stated advantages] | [Stated drawbacks] | [Chosen / Rejected — stated reason or `[UNSTATED]`] |

**Consequences**: [Accepted trade-offs, follow-up work, revisit triggers — or `None stated`]
**Dissent / open points**: [Attributed objections and unresolved questions — or `None stated`]
```

- Summarise a decision already discussed in the source; authoring a new ADR/MADR belongs to `project-management` (sibling skill).
- Never invent rejection reasons or pros/cons; write `[UNSTATED]` where the source gives none.
- If no decision was reached, set **Decision** to `Not yet decided`, **Status** to `Proposed` or `Deferred`, and still list the options.
- Keep attributed dissent even when it lost; it is part of the audit trail.

## 8. `delta`

```markdown
Mode: delta

**Compared**: [Old version identifier/date] → [New version identifier/date]

**Added**:
- [New clause/section/requirement, with location (§, heading, line)]

**Removed**:
- [Deleted content, with location]

**Changed**:
- [Location]: `[old wording/value]` → `[new wording/value]`

**Impact**: [Who or what is affected and how (obligations, limits, deadlines, behaviour) — or `[UNSTATED]`]
```

- Quote old and new values verbatim for every changed number, date, limit, obligation, or modal verb (`may` → `must`).
- Ignore pure formatting, whitespace, and renumbering unless it changes meaning; note bulk renumbering in one line.
- Write `None` for an empty Added/Removed/Changed section rather than omitting it.
- Label impact you infer rather than read in the source as `[Inferred impact]`.
- For code or commit diffs use `technical` instead.

## 9. `research`

```markdown
Mode: research

**Question / Aim**: [What the work set out to answer]
**Method**: [Study design, dataset/sample and n, setting, duration, comparison/baseline]

**Findings**:
- [Result with exact figures: effect sizes, confidence intervals, p-values, benchmark scores, units]

**Evidence strength**: [Strong | Moderate | Weak | Unclear] — [Basis: design, sample size, replication, peer-review status, funding/conflicts of interest]
**Limitations**:
- [Author-stated limitation]
- [Inferred limitation] [Limitation the source does not state]

**Citation**: [Authors, year, title, venue, DOI/URL — mark missing parts `[UNSTATED]`]
```

- Preserve the source's hedging and causal language exactly: do not turn *"associated with"* into *"causes"*, or *"may reduce"* into *"reduces"*.
- **Evidence strength** is your assessment; base it only on stated features of the work and say which features drove the rating.
- Separate author-stated limitations from `[Inferred limitation]` entries.
- For multiple sources, repeat **Findings** and **Citation** per source with attribution, then add **Agreement / conflict** noting where sources agree or disagree.

## Maintenance Guide

- Keep the nine mode templates, source signals, and `evals/skills/summariser/evals.json` aligned whenever a mode is added or modified.
- Re-validate `evals/skills/summariser/evals.json` with `python3 scripts/evals.py evals/skills/summariser/evals.json` (and `--mode triggers`) after edits.
