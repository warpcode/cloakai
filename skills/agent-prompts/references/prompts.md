# Universal Prompt Body Craft

Writing principles and reusable structural devices for prompt bodies inside any container (rule, skill, subagent, or command). Pick the body archetype first via `@references/structures/overview.md`; pick container paths and frontmatter via `../agent-skills/SKILL.md#artifact-decision-matrix`.

## Core Principles

1. **Define "Done", Not the Method**: State the objective, boundaries, and verifiable exit criteria. Let modern reasoning models determine the implementation steps unless sequence genuinely matters.
2. **Drop Artificial Reasoning Scaffolding**: Do NOT add `"think step by step"`, manual scratchpads, least-to-most scripts, or forced every-turn state-block rewrites — they waste tokens and constrain internal reasoning.
3. **Zero-Shot by Default**: Start zero-shot with crisp constraints. Add 1–2 minimal few-shot examples only for fragile syntax, non-standard formats, or recurring edge-case failures.
4. **New-Hire Mental Model**: Assume zero unstated workspace context. State defaults, fallback behaviors, and file paths explicitly.
5. **Focus on What the Model Doesn't Know**: Omit standard language syntax, generic advice, and page-1 official docs. Spend tokens on non-obvious conventions, traps, version quirks, and project-specific invariants.

## Stored-Prompt Envelope

Every **stored prompt file** (skills, rules/instructions, subagents, reusable commands — not ad-hoc one-off user prompts) MUST wrap its archetype body in this envelope:

1. **`# <Name / Topic>` + purpose line** *(always required)*: Main Markdown heading matching the file/topic name, immediately followed by a 1-sentence summary of what the prompt is for.
2. **`## When to Use`** *(when applicable — especially rules/instructions and skills)*: Concrete dos and do-nots of when to activate it, **primarily dos** with narrow do-not exclusions. Omit only where scope is unconditional (e.g., always-on global/root memory).
3. **`## Prerequisites`** *(when applicable)*: Required skills, MCP servers, tools, CLIs/commands, or auth/config needed before using the prompt (e.g., an installed and authenticated `gh` CLI, with a quick check or install command).
4. **Archetype body sections**: Choose the shape that matches what the prompt does (`@references/structures/overview.md`).
5. **`## Maintenance Guide`** *(always required)*: How and when to review, update, prune, or re-verify this prompt file.
6. **`## References`** *(when applicable — directly after `## Maintenance Guide`)*: External docs, specs, or sources used to author the prompt so maintainers can re-verify or update it later. For evolving docs/specs, record the verification date and any caveats or corrections next to the link.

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
- **Variable slots**: Use `{{UPPERCASE_SNAKE}}` inside Markdown code fences for dynamic template slots; keep terminology consistent (one concept, one term).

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

- [ ] Stored-prompt envelope: `# <Name / Topic>` + purpose line, `## When to Use` (where applicable), `## Prerequisites` (where applicable), `## Maintenance Guide`, and `## References` (where external sources apply)
- [ ] Right altitude: heuristics + concrete examples, zero hypothetical-rule bloat
- [ ] Zero textbook fluff, TOC bloat, or `"think step by step"` scaffolding
- [ ] Atomic imperative bullets, paired Good/Bad examples, and purpose-built tables
- [ ] Proactive `Gotchas` separated from reactive `Troubleshooting` where applicable
- [ ] Cite-or-abstain grounding and clarify-before-act gate where applicable
- [ ] Zero prompt-framing leakage instructions; valid quoted Mermaid.js labels (no ASCII art)
- [ ] Concise, with bulky sections split into references where helpful and within platform budgets
