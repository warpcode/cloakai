# Authoring Prompts & Visual Diagrams

Universal principles for writing system prompts, task instructions, and diagrams on modern reasoning and agentic models. Choose the container artifact (`SKILL.md`, `.agent.md`, `.prompt.md`, or rule file) first via `../agent-skills/references/artifact-decision-matrix.md`.

For scheduled unattended repository agents (`bolt`, `sentinel`, `ratchet`, `docs-auditor`, `flake-hunter`, `release-scribe`, `test-smith`, `workflow-warden`), see `@references/prompts/maintenance-agents.md`.

## Core Principles (Goal Scoping Over Micromanagement)

1. **Define "Done", Not the Method**: State the objective, boundaries, and verifiable exit criteria. Let the model determine how to reach them.
2. **Drop Artificial Reasoning Scaffolding**: Do NOT add `"think step by step"`, manual scratchpads, least-to-most scripts, or forced every-turn state-block rewrites on modern reasoning models — they waste output tokens and constrain internal reasoning.
3. **Zero-Shot by Default**: Start zero-shot with crisp constraints. Add 1–2 minimal few-shot examples only for fragile syntax, non-standard DSLs, or recurring edge-case failures.
4. **New-Hire Mental Model**: Assume zero unstated workspace context. State defaults, fallback behaviors, and file paths explicitly.

## Structure & Variable Hygiene

Organize prompts with explicit Markdown headers rather than pseudo-XML wrappers (`<context>`, `<input>`):

- `## Context` — Scope, environment, inputs, and repo pointers.
- `## Rules` — Front-loaded RFC 2119 constraints (`MUST` / `MUST NOT` / `SHOULD`) and negative constraints.
- `## Task` — Single unambiguous objective and acceptance criteria.
- `## Output Contract` — Machine- or human-verifiable return format (rubric, unified diff, checklist, or JSON schema).

Use `{{UPPERCASE_SNAKE}}` inside Markdown code fences for dynamic template slots.

## Precision, Grounding & Output Contracts

- **Calibrated specificity**: Give exact commands for fragile operations; give heuristics for judgment calls.
- **Instruction atomicity**: One action per bullet/step — compound sentences get partially executed.
- **Consistent terminology**: One concept, one term across the whole prompt.
- **Resilient directives**: Explain *why* behind non-obvious prohibitions so rules survive ambiguous edge cases.
- **Quantify vague adjectives**: Replace `"be concise"` or `"handle errors gracefully"` with bounded criteria (word/sentence cap, exact exit code, error payload shape, time window).
- **Cite-or-abstain**: Require exact `file:///path#L10-L20` pointers for factual claims and explicit abstention when evidence is missing — never invent findings.
- **Clarify-before-act gate**: Stop and ask before irreversible or high-blast-radius ambiguity instead of guessing silently.
- **Output contracts**: Prefer verdict-first summaries, severity rubrics (`CRITICAL` / `WARNING` / `SUGGESTION`), unified diffs, or structured checklists over open-ended prose.

## Visual Diagrams (Mermaid.js Standard)

- **NEVER** use ASCII art, box-drawing characters (`┌─┐`, `│`), or text arrows (`──►`, `-->`) in prompts or docs.
- **ALWAYS** use native fenced `mermaid` blocks: `flowchart LR` (pipelines), `flowchart TD` (hierarchies/decision trees), `sequenceDiagram` (interactions), `stateDiagram-v2` (states/gates), `erDiagram` (schemas).
- **Quote labels with special chars**: `id["Label (Extra Info)"]` — unquoted parentheses, brackets, braces, or slashes break Mermaid parsing. Avoid HTML tags inside labels.
- **Skip diagrams when simpler wins**: Use numbered lists for 2–3 linear steps and tables for key-value mappings.

## Quick Audit Checklist

- [ ] Defines verifiable "done" criteria rather than micromanaged steps
- [ ] Zero `"think step by step"`, scratchpads, or pseudo-XML wrapper tags
- [ ] Explicit Markdown sections (`Context`, `Rules`, `Task`, `Output Contract`) + negative constraints
- [ ] Cite-or-abstain grounding and clarify-before-act gate where applicable
- [ ] Zero ASCII art; valid quoted Mermaid.js labels where diagrams add value
- [ ] Concise (`< 500` lines) with zero unquantified vague directives
