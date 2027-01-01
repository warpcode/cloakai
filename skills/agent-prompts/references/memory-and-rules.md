# Memory, Rules & Guardrail Structures

Body skeletons for always-on context, scoped conventions, full domain standards, and single-rule behavioral contracts. Every skeleton follows the stored-prompt envelope (`../SKILL.md#stored-prompt-envelope`); frontmatter and paths live in `../../agent-rules/SKILL.md`.

## 1. Global / Root Memory

- **Use when**: Always-on context loaded every turn (e.g., `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`). Subdirectory files hold **deltas only**.
- **Avoid when**: Rules apply only to one language, path, or task. Omit `## When to Use` because scope is unconditional.

```markdown
# <Project or Global> Instructions
One-line purpose and scope (note if this subdirectory file overrides parent defaults).

## Repo Map
- `src/` — <core application code>
- `tests/` — <unit / integration suites>

## Commands
- Install / Test / Lint / Build: `<cmds>`

## Non-Negotiables
- **Do NOT** `<forbidden action>` — `<required alternative>`.
- **Approval gate**: Ask before `<irreversible or external action>`.
- **Precedence**: `<most specific source>` overrides `<default source>`.

## Pointers
- `<domain>` conventions → `<path/to/rule-or-doc>`
- `<workflow>` procedure → `<skill-or-doc-name>`

## Maintenance Guide
- Review when repo layout, build/test commands, or core invariants change; prune stale pointers.

## References *(optional)*
- [<Source>](<url>) — <what it verifies>
```

## 2. Compact Heuristics Cheat Sheet

- **Use when**: Conveying high-signal habits in 40–100 lines where every bullet changes default behavior.
- **Avoid when**: Deep schema documentation or step-by-step execution order is required.

```markdown
# <Name / Topic>
One-line summary of the outcome these heuristics optimize for.

## When to Use
- Use when <target work or file type>.
- Use when <secondary trigger>.
- Do NOT use for <adjacent scope — point to right file>.

## <Topic Area 1>
- **<Imperative rule>**: `<good example>` > `<bad example>`. One-line *why*.
- **<Imperative rule>**: Concrete action with exact convention or threshold.

## When <Tool / Approach> Struggles
- **<Symptom>**: <Concrete recovery action or extra context to supply>.

## Maintenance Guide
- Update when tool defaults, versions, or observed failure patterns change; remove obsolete workarounds.

## References *(optional)*
- [<Source>](<url>) — <what it verifies>
```

## 3. Full Domain Standard

- **Use when**: Documenting a complete coding, security, or architecture standard with reusable examples and anti-patterns.
- **Avoid when**: Teaching a sequential procedure (use a Task Guide or Phased Workflow instead).

````markdown
# <Name / Topic>
Scope sentence: what code, artifacts, or tasks these standards govern.

## When to Use
- Use when writing, reviewing, or refactoring <domain artifacts>.
- Use when <specific scenario>.
- Do NOT use for <excluded scope>.

## Prerequisites *(optional)*
- <Required skills, MCP servers, tools, CLIs, or versions> — `<check command>`

## Core Principles
- **<Principle>**: <One-line definition and *why* it matters>

## <Domain Area> Rules
- <Atomic imperative rule with exact threshold/command>

## Patterns to Follow
### Good Example — <Pattern Name>
```<lang>
// Recommended implementation
```
### Bad Example — <Anti-Pattern Name>
```<lang>
// Avoid — one-line reason why this fails
```

## Common Mistakes
- <Mistake — symptom or risk>

## Validation
- Lint / Test / Security check: `<commands>`

## Maintenance Guide
- Re-verify examples and commands on dependency/framework upgrades; add rules only after observed failures.

## References *(optional)*
- [<Official Spec / Docs>](<url>) — <what it verifies>
````

## 4. Single-Rule Behavioral Guardrail Contract

- **Use when**: Enforcing **one high-stakes behavioral invariant** where edge cases and carve-outs cause repeated drift.
- **Avoid when**: A deterministic check can block the violation automatically — enforce via a hook (`../../agent-hooks/SKILL.md`).

````markdown
# <Rule Name>
One-line intent statement.

## When to Use
- Apply whenever <situations where the rule governs output/behavior>.
- Do NOT apply when <explicit out-of-scope cases>.

## Core Rule
> **<Single crisp, unambiguous rule statement.>**
> <One-sentence reinforcement of what to do instead.>

## What Counts as <Violation> / What Belongs Instead
- **Violation**: <Category with short quoted example>
- **Expected**: <Expected behavior>

## Use Cases
### <Scenario 1>
**Input**: `<representative input>`
**Acceptable**: `<correct output>`
**Unacceptable**: `<violating output>` — <one-line reason it fails>

## Exceptions
- **<Legitimate carve-out>** — <exact boundary so it is not a loophole>.

## Self-Check Before Finishing
- [ ] <Binary check tied to an observable string/behavior>

## Troubleshooting
| Symptom | Fix |
|---|---|
| <Observable violation> | <Exact rewrite or corrective step> |

## Maintenance Guide
- Add new use cases when recurring violations appear; tighten exceptions rather than stacking emphatic prose.

## References *(optional)*
- [<Source>](<url>) — <what it verifies>
````
