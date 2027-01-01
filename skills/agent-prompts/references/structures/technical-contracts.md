# Technical Contract & Recipe Reference Structure

Body skeleton for documenting deterministic systems, CLIs, hook contracts, config schemas, plugin APIs, or integration specs. Follows the stored-prompt envelope (`@references/structures/overview.md`); frontmatter and paths depend on the container (`../agent-skills/SKILL.md#artifact-decision-matrix`).

## When to Use / Avoid

- **Use when**: Correctness depends on exact file layouts, JSON/YAML/CLI schemas, stdin/stdout/exit-code contracts, and concrete worked recipes.
- **Avoid when**: Giving high-level principles (use a **Domain Standard**) or guiding an interactive procedure (use a **Task Guide** or **Phased Workflow**).

## Skeleton

`````markdown
# <System / Tool> Reference
One-sentence definition of what `<System>` does and its core guarantee (e.g., deterministic, synchronous, idempotent).

## When to Use
- Use when configuring, authoring, or debugging `<system>` schemas and runtime behavior.
- Do NOT use for <tasks better served by a different system — see "When Wrong Tool" below>.

## Prerequisites *(optional)*
- <Required runtime, CLI, MCP server, tool, or auth/config> — `<check command>`

## Layout
```text
<root>/
├── <config-file>      # What it configures
└── <impl-or-script>   # Implementation / entrypoints
```

## Config / Schema
```<json|yaml|toml>
{ "<key>": "<value>" }
```

| Field | Required | Default | Purpose |
|---|---|---|---|
| `<key>` | Yes | — | `<Exact behavior and allowed values>` |
| `<opt>` | No | `<val>` | `<When to set it>` |

| Situation | Use |
|---|---|
| `<Condition A>` | `<Config A>` |
| `<Condition B>` | `<Config B>` |

## Runtime Contract
| Channel | Format / Meaning |
|---|---|
| `<stdin / args>` | `<Exact schema; flag double-encoded or surprising fields>` |
| `<env / cwd>` | `<Variables and working directory contract>` |

| Trigger / Outcome | Exit Code | Stdout | Stderr | Host Action |
|---|---|---|---|---|
| `<Allow / pass>` | `0` | `<empty or schema>` | empty | `<Continues>` |
| `<Structured deny>` | `0` or `2` | `<JSON schema>` | `<reason>` | `<Blocks with reason>` |
| `<Unexpected error>` | non-zero | empty | `<diagnostics>` | `<Fails loudly>` |

## Worked Examples
### Example 1: <Most Common Real Use Case>
**Why it matters**: `<One sentence on what problem this recipe solves.>`
**Config / Implementation**: `<minimal runnable snippets>`

| Scenario | Output | Exit | Host Action |
|---|---|---|---|
| `<Normal path>` | `<output>` | `0` | `<result>` |
| `<Blocked / fail path>` | `<output>` | `<code>` | `<result>` |

## When <System> Is the Wrong Tool
| Avoid `<System>` For | Better Fit |
|---|---|
| `<Open-ended judgment / prose guidance>` | `<Rule or skill>` |
| `<Long multi-step workflows>` | `<Agent / script / workflow>` |
| `<Heavy repo-wide jobs / daemons>` | `<CI / background service>` |

## Design Rules & Anti-Patterns
| Rule | Why |
|---|---|
| `<Single responsibility>` | `<Concrete failure prevented>` |
| `<Observe/dry-run first>` | `<Safety rationale>` |
| `<Bounded, idempotent, redacted>` | `<Determinism & leak prevention rationale>` |

- **Anti-pattern**: `<what breaks and why>`

## Portability & Version Notes
- `<Platform/version difference — exact caveat>`

## Maintenance Guide
- Re-verify field names, payload shapes, exit codes, and worked examples against upstream docs on every major/minor version bump.
- Remove deprecated options and flag version-gated behavior inline.

## References
- [<Official Upstream Docs>](<url>) — <authoritative schema/contract to re-verify against>
`````

## Structural Tips

- **Flag surprises inline**: Highlight double-encoded JSON, silent defaults, non-matching exit codes, or version-gated fields right next to the table that documents them.
- **Keep examples testable**: Pair every worked example with a `Scenario | Output | Exit | Action` table covering happy and failure paths.
- **Keep `## References` current**: Technical contracts drift faster than behavioral rules.
