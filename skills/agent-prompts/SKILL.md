---
name: agent-prompts
description: Use when writing, structuring, or refactoring prompt bodies for rules, skills, agents, or maintenance tasks.
user-invocable: false
disable-slash-command: true
---

# agent-prompts

Harness-agnostic guide to writing and structuring prompt bodies. Rules, skills, subagents, and commands share the same prompt-body craft and differ only in container paths and frontmatter (`../agent-skills/SKILL.md#artifact-decision-matrix`); body structure follows *what the prompt does*, not its file extension.

## When to Use

- **Use when** authoring, structuring, or refactoring any stored prompt body (rule, skill, subagent, reusable command, or scheduled unattended prompt).
- **Use when** choosing between body archetypes (memory, domain standard, guardrail, task guide, phased workflow, checklist, role, orchestrator, or technical contract).
- **Do NOT use** for harness-specific paths, extensions, or frontmatter schemas — route to `agent-rules`, `agent-skills`, `agent-subagents`, `agent-commands`, or `agent-hooks`.

## Archetype Selector & Routing

Choose a prompt body structure based on **what the prompt does** (always-on context, single guardrail, phased procedure, checklist, role, or contract), not its file extension or harness.

| What the Prompt Does | Archetype | Typical Length | Reference |
|---|---|---|---|
| Persistent repo map, commands & universal invariants loaded every turn | **Global / Root Memory** | `< 150–200` lines | `@references/memory-and-rules.md` |
| Short, scannable conventions attached on matching work | **Compact Heuristics Cheat Sheet** | `40–100` lines | `@references/memory-and-rules.md` |
| Full coding/domain specification with patterns & examples | **Domain Standard** | `100–300` lines | `@references/memory-and-rules.md` |
| Enforcing one strict behavioral rule with carve-outs | **Single-Rule Guardrail Contract** | `60–180` lines | `@references/memory-and-rules.md` |
| Open-ended runbook or repeatable procedure loaded on demand | **Flexible Task Guide** | `80–250` lines | `@references/workflows-and-checklists.md` |
| Multi-stage operation requiring hard exit or approval gates | **Phased Workflow** | `100–300` lines | `@references/workflows-and-checklists.md` |
| Auditing, reviewing, or verifying artifacts against binary criteria | **Audit / Verification Checklist** | `50–150` lines | `@references/workflows-and-checklists.md` |
| Reusable task accepting dynamic user/context inputs | **Parameterized Task Prompt** | `60–180` lines | `@references/workflows-and-checklists.md` |
| Uncovering unclear requirements interactively before design/planning | **Guided Discovery / Interview** | `80–180` lines | `@references/workflows-and-checklists.md` |
| Isolated specialist running with no parent conversation history | **Specialist Role Persona** | `40–120` lines | `@references/roles-and-orchestrators.md` |
| Coordinating multiple subagents or sequential handoffs | **Multi-Agent Orchestrator / Handoff** | `80–200` lines | `@references/roles-and-orchestrators.md` |
| Specifying config schemas, I/O contracts, exit codes & recipes | **Technical Contract & Recipe Reference** | `120–350` lines | `@references/technical-contracts.md` |
| Unattended scheduled coding run with no human & local clone only | **Scheduled / Unattended Agent** | `100–250` lines (standalone) | `@references/roles-and-orchestrators.md` |

### Composability Rules

Most production prompts combine **one primary archetype** with **one small embedded block**:

- **Phased Workflow + Verification Checklist**: End the final phase with binary `- [ ]` exit checks.
- **Specialist Persona + Audit Checklist**: Give a read-only reviewer persona a grouped checklist and verdict-first rubric.
- **Domain Standard + Technical Contract**: Keep principles and Good/Bad code in the standard; link out to a separate contract for exhaustive config schemas and runtime tables.
- **Parameterized Prompt + Flexible Task Guide**: Put `## Inputs` (with resolution priority and missing-input stop rule) above a concise procedure.
- **Guided Discovery + Phased Workflow (or Specialist Persona)**: Run the interview protocol to populate the provenance register before entering an execution or design phase.
- **Never overload Global / Root Memory**: Keep root memory strictly as a map, commands, non-negotiables, and pointers — never embed phased workflows, checklists, or tutorials in always-on context.

### Frontmatter & Container Boundary

These guides intentionally omit harness-specific frontmatter, paths, and tool names. Once the body structure is chosen, pick the container artifact (`../agent-skills/SKILL.md#artifact-decision-matrix`) and wrap it with the target container's schema:

- Rules / root memory → `../agent-rules/SKILL.md`
- Skills → `../agent-skills/SKILL.md`
- Subagents → `../agent-subagents/SKILL.md`
- Commands / workflows → `../agent-commands/SKILL.md`
- Deterministic hooks (for hard binary enforcement) → `../agent-hooks/SKILL.md`

## Stored-Prompt Envelope

Every **stored prompt file** (skills, rules/instructions, subagents, reusable commands — not ad-hoc one-off user prompts) SHOULD wrap its archetype body in this envelope (recommended for long-lived prompt packages):

1. **`# <Name / Topic>` + purpose line** *(always required)*: Main Markdown heading matching the file/topic name, immediately followed by a 1-sentence summary of what the prompt is for.
2. **`## When to Use`** *(when applicable — especially rules/instructions and skills)*: Concrete dos and do-nots of when to activate it, **primarily dos** with narrow do-not exclusions. Omit only where scope is unconditional (e.g., always-on global/root memory).
3. **`## Prerequisites`** *(when applicable)*: Required skills, MCP servers, tools, CLIs/commands, or auth/config needed before using the prompt (e.g., an installed and authenticated `gh` CLI, with a quick check or install command).
4. **Archetype body sections**: Choose the shape that matches what the prompt does (`#archetype-selector--routing`).
5. **`## Maintenance Guide`** *(recommended for long-lived prompt packages)*: How and when to review, update, prune, or re-verify this prompt file.
6. **`## References`** *(when applicable — directly after `## Maintenance Guide`)*: External docs, specs, or sources used to author the prompt so maintainers can re-verify or update it later. For evolving docs/specs, record the verification date and any caveats or corrections next to the link.

```markdown
# <Name / Topic>
<One-sentence summary of what this prompt is for.>

## When to Use *(if applicable — e.g. rules/instructions, skills)*
- Use when ... *(primarily dos; include narrow do-nots only to prevent misrouting)*

## Prerequisites *(if applicable — required skills, MCPs, tools, CLIs, or auth)*
- <Required skill, MCP server, tool, or CLI — e.g., installed and authenticated `gh` CLI>

<Archetype-specific body sections from the matrix above>

## Maintenance Guide *(recommended)*
- <When/how to review, update, prune, and re-verify this prompt.>

## References *(if applicable — external sources for later verification/updates)*
- [<Source>](<url>) — <what it verifies>
```

## Core Principles

1. **Define "Done", Not the Method**: State the objective, boundaries, and verifiable exit criteria. Let modern reasoning models determine the implementation steps unless sequence genuinely matters.
2. **Drop Artificial Reasoning Scaffolding**: Do NOT add `"think step by step"`, manual scratchpads, least-to-most scripts, or forced every-turn state-block rewrites — they waste tokens and constrain internal reasoning.
3. **Zero-Shot by Default**: Start zero-shot with crisp constraints. Add 1–2 minimal few-shot examples only for fragile syntax, non-standard formats, or recurring edge-case failures.
4. **New-Hire Mental Model**: Assume zero unstated workspace context. State defaults, fallback behaviors, and file paths explicitly.
5. **Focus on What the Model Doesn't Know**: Omit standard language syntax, generic advice, and page-1 official docs. Spend tokens on non-obvious conventions, traps, version quirks, and project-specific invariants.

## Instruction Altitude (Goldilocks Zone)

Start with the smallest rule set that fully defines expected outcomes. Add constraints only after **observed failures**, never hypothetical edge cases.

| Altitude | Failure Mode | Result |
|---|---|---|
| **Over-specified** | Brittle if-else prose and hardcoded paths | Breaks on unlisted cases |
| **Under-specified** | Assumes shared context and vague goals | Generic, inconsistent outputs |
| **Right altitude** | Clear heuristics + concrete examples | Stable, generalizable quality |

## Reusable Structural Devices

- **Bold-lead imperative bullets**: One atomic action per bullet starting with an imperative verb (`Run`, `Use`, `Do NOT` — not `you should` or `try to avoid`).
- **Paired `Good` / `Bad` examples**: Show `Acceptable` vs `Unacceptable` (or `Good` / `Bad`) snippets with a 1-line *why* explaining the failure mode.
- **Purpose-built tables**:
  - `Rule | Why` for invariants and design rules
  - `Symptom | Fix` for reactive troubleshooting
  - `Scenario | Output | Exit | Action` for runtime behavior matrices
  - `Avoid for | Better fit` to define scope boundaries
- **Blockquote core invariant**: Put a single non-negotiable rule in a `>` blockquote directly under the top heading when the entire prompt exists to enforce it.
- **Proactive `Gotchas` vs reactive `Troubleshooting`**: Put warnings that prevent mistakes before execution in `## Gotchas` (**bold** constraint + *why*); put fixes for observed failures in `## Troubleshooting` (`Symptom | Fix`).
- **Verification / self-check checklists**: End prompts with binary `- [ ]` checks tied to observable outcomes or runnable commands.
- **Output hygiene**: Do not echo prompt framing (`"as requested"`, `"per the prompt"`), rationale, or change-narrating comments into generated files. Write outputs as if they always belonged there, using generic placeholder data (`example.com`, `Jane Doe`).
- **Quantify vague adjectives**: Replace `"be concise"` or `"handle errors gracefully"` with bounded criteria (line/word cap, exact exit code, error shape, time window).
- **Cite-or-abstain & clarify-before-act**: Require exact `file:line` pointers for factual claims and explicit abstention when evidence is missing; stop and ask before irreversible or high-blast-radius ambiguity.
- **Pointer pattern & progressive disclosure**: Link canonical files instead of pasting large boilerplate blocks. Split bulky prompt bodies into focused references when progressive disclosure improves clarity, and stay within target platform budgets.
- **Variable & placeholder slots**: Use `{{UPPERCASE_SNAKE}}` for runtime template variables interpolated by tools/scripts, and `<angle-bracket prose>` for human/LLM structural outline placeholders; keep terminology consistent (one concept, one term).

## Visual Diagrams (Mermaid.js Standard)

- **NEVER** use ASCII art, box-drawing characters (`┌─┐`, `│`), or text arrows (`──►`, `-->`) in prompts or docs.
- **ALWAYS** use native fenced `mermaid` blocks: `flowchart LR` (pipelines), `flowchart TD` (hierarchies/decision trees), `sequenceDiagram` (interactions), `stateDiagram-v2` (states/gates), `erDiagram` (schemas).
- **Quote labels with special chars**: `id["Label (Extra Info)"]` — unquoted parentheses, brackets, braces, or slashes break Mermaid parsing. Avoid HTML tags inside labels.
- **Skip diagrams when simpler wins**: Use numbered lists for 2–3 linear steps and tables for key-value mappings.

## Body Anti-Patterns

- **Textbook introductions & Tables of Contents**: Waste tokens repeating basics or indexing short files.
- **Hypothetical-rule inflation**: Adding rules for failures that have never happened.
- **`ABSOLUTE MANDATORY NEVER` stacking**: Prose cannot enforce binary gates reliably under long context — pair or offload hard invariants to a deterministic hook (`../agent-hooks/SKILL.md`) or script.
- **Mixed-purpose sprawl**: Cramming a multi-phase workflow, tutorial, and style guide into one always-on file.
- **Artificial CoT / chatter loops**: `"Think step by step"` prompts, scratchpads, or mandatory status banners on every turn.

## Quick Audit Checklist

- [ ] Stored-prompt envelope: `# <Name / Topic>` + purpose line, `## When to Use` (where applicable), `## Prerequisites` (where applicable), `## Maintenance Guide` (recommended), and `## References` (where external sources apply)
- [ ] Right altitude: heuristics + concrete examples, zero hypothetical-rule bloat
- [ ] Zero textbook fluff, TOC bloat, or `"think step by step"` scaffolding
- [ ] Atomic imperative bullets, purpose-built tables, and paired Good/Bad examples where applicable
- [ ] Proactive `Gotchas` separated from reactive `Troubleshooting` where applicable
- [ ] Cite-or-abstain grounding and clarify-before-act gate where applicable
- [ ] Zero prompt-framing leakage instructions; valid quoted Mermaid.js labels (no ASCII art)
- [ ] Concise, with bulky sections split into references where helpful and within platform budgets

## Maintenance Guide

- Review whenever model capabilities shift (for example, drop obsolete scaffolding) or a container skill adds/renames a cross-linked section.
- Keep universal craft, the stored-prompt envelope, and the archetype selector in `SKILL.md`; add concrete body skeletons under `references/` and register new archetypes in `## Archetype Selector & Routing`.
- Keep all body guides and skeletons harness-agnostic — move any frontmatter or path details into the companion container skills.
