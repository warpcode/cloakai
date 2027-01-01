# Prompt Body Structures Overview

Choose a prompt body structure based on **what the prompt does** (always-on context, single guardrail, phased procedure, checklist, role, or contract), not its file extension or harness.

## Universal Stored-Prompt Envelope

Wrap every stored prompt file (skills, rules/instructions, subagents, reusable commands — not one-off user prompts) with:

```markdown
# <Name / Topic>
<One-sentence summary of what this prompt is for.>

## When to Use *(if applicable — e.g. rules/instructions, skills)*
- Use when ... *(primarily dos; include narrow do-nots only to prevent misrouting)*

## Prerequisites *(if applicable — required skills, MCPs, tools, CLIs, or auth)*
- <Required skill, MCP server, tool, or CLI — e.g., installed and authenticated `gh` CLI>

<Archetype-specific body sections from the matrix below>

## Maintenance Guide *(always required)*
- <When/how to review, update, prune, and re-verify this prompt.>

## References *(if applicable — external sources for later verification/updates)*
- [<Source>](<url>) — <what it verifies>
```

## Archetype Selector Matrix

| What the Prompt Does | Archetype | Typical Length | Reference |
|---|---|---|---|
| Persistent repo map, commands & universal invariants loaded every turn | **Global / Root Memory** | `< 150–200` lines | `@references/structures/memory-and-rules.md` |
| Short, scannable conventions attached on matching work | **Compact Heuristics Cheat Sheet** | `40–100` lines | `@references/structures/memory-and-rules.md` |
| Full coding/domain specification with patterns & examples | **Domain Standard** | `100–300` lines | `@references/structures/memory-and-rules.md` |
| Enforcing one strict behavioral rule with carve-outs | **Single-Rule Guardrail Contract** | `60–180` lines | `@references/structures/memory-and-rules.md` |
| Open-ended runbook or repeatable procedure loaded on demand | **Flexible Task Guide** | `80–250` lines | `@references/structures/workflows-and-checklists.md` |
| Multi-stage operation requiring hard exit or approval gates | **Phased Workflow** | `100–300` lines | `@references/structures/workflows-and-checklists.md` |
| Auditing, reviewing, or verifying artifacts against binary criteria | **Audit / Verification Checklist** | `50–150` lines | `@references/structures/workflows-and-checklists.md` |
| Reusable task accepting dynamic user/context inputs | **Parameterized Task Prompt** | `60–180` lines | `@references/structures/workflows-and-checklists.md` |
| Uncovering unclear requirements interactively before design/planning | **Guided Discovery / Interview** | `80–180` lines | `@references/structures/workflows-and-checklists.md` |
| Isolated specialist running with no parent conversation history | **Specialist Role Persona** | `40–120` lines | `@references/structures/roles-and-orchestrators.md` |
| Coordinating multiple subagents or sequential handoffs | **Multi-Agent Orchestrator / Handoff** | `80–200` lines | `@references/structures/roles-and-orchestrators.md` |
| Specifying config schemas, I/O contracts, exit codes & recipes | **Technical Contract & Recipe Reference** | `120–350` lines | `@references/structures/technical-contracts.md` |
| Unattended scheduled coding run with no human & local clone only | **Scheduled / Unattended Agent** | standalone | `@references/structures/roles-and-orchestrators.md` |

## Composability Rules

Most production prompts combine **one primary archetype** with **one small embedded block**:

- **Phased Workflow + Verification Checklist**: End the final phase with binary `- [ ]` exit checks.
- **Specialist Persona + Audit Checklist**: Give a read-only reviewer persona a grouped checklist and verdict-first rubric.
- **Domain Standard + Technical Contract**: Keep principles and Good/Bad code in the standard; link out to a separate contract for exhaustive config schemas and runtime tables.
- **Parameterized Prompt + Flexible Task Guide**: Put `## Inputs` (with resolution priority and missing-input stop rule) above a concise procedure.
- **Guided Discovery + Phased Workflow (or Specialist Persona)**: Run the interview protocol to populate the provenance register before entering an execution or design phase.
- **Never overload Global / Root Memory**: Keep root memory strictly as a map, commands, non-negotiables, and pointers — never embed phased workflows, checklists, or tutorials in always-on context.

## Frontmatter & Container Boundary

These guides intentionally omit harness-specific frontmatter, paths, and tool names. Once the body structure is chosen, wrap it with the target container's schema:

- Rules / root memory → `../agent-rules/SKILL.md`
- Skills → `../agent-skills/SKILL.md`
- Subagents → `../agent-subagents/SKILL.md`
- Commands / workflows → `../agent-commands/SKILL.md`
- Deterministic hooks (for hard binary enforcement) → `../agent-hooks/SKILL.md`
