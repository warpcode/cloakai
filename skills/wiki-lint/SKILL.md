---
name: wiki-lint
description: >
  Run a self-contained 4-actor lint and health audit on the LLM-Wiki knowledge
  store (index freshness, schema, links, secrets, size caps, conflicts, orphans,
  stale stubs, and cross-repo source_sha drift) and propose a bounded repair
  plan. Use when auditing, checking, or fixing wiki health or when
  graph-health.md is stale.
user-invocable: false
disable-slash-command: true
---

# Wiki Lint & Audit Workflow

Self-contained health check for `${KNOWLEDGE_DIR:-$HOME/knowledge}` (or a user-specified vault path). Do **not** assume a background systemd/launchd timer is active.

## Four-Actor Loop
1. **Obsidian**: Visual graph view, backlinks, and 1.9+ Bases tables for human discovery.
2. **Python (`check.py`)**: Deterministic checks producing `graph-health.md`.
3. **Agent (`llm-wiki`)**: Interprets mechanical findings + semantic contradictions and proposes a bounded repair plan.
4. **Human**: Approves edits before modifying specs, ADRs, `memory/MEMORY.md`, or deleting/merging notes.

## Steps

1. Resolve target vault `${KNOWLEDGE_DIR:-$HOME/knowledge}` (or user-specified path). Run this workflow directly whenever requested or when `graph-health.md`'s `Generated:` date (or latest `lint` line in `log.md`) is `> 7` days old.
2. Do **not** auto-delete notes, rewrite accepted ADR bodies, or modify `memory/MEMORY.md` without explicit approval.
3. Run deterministic index check and report generation (always pass `--root <vault>`):
   ```sh
   uv run <vault>/scripts/index.py --root <vault> --check
   uv run <vault>/scripts/check.py --root <vault> --write-report graph-health.md
   ```
4. If `check.py` exits `2` (critical secret leak or `> 5 MiB` file), **stop immediately**, report the offending path/line without echoing secret values, and ask the user to remove/rotate manually.
5. Read `<vault>/graph-health.md` and highlight:
   - Errors (container/root allowlist violations, duplicate `<slug>` across `projects/` and `areas/`, schema, naming, broken/block links, lifecycle/archive mismatches, `MEMORY.md` cap).
   - Open `> [!warning] Conflict` callouts awaiting human resolution.
   - Superseded ADR references inside active specs.
   - Code-SHA drift warnings and `skipped (unmapped repo)` entries.
   - True orphans, oversized notes (`> 150` lines), and stale stubs (`< 100` words, `> 30` days; `asset`/`moc`/`runbook` exempt).
   - Count of `trust: candidate` entries in `memory/decisions-log.md` awaiting promotion review.
   - **Multi-item fan-out**: When multiple items are flagged across domains/repos and the runtime supports subagents, fan out parallel read-only inspection to lightweight (`flash`) subagents; keep repair-plan synthesis and human approval in the parent.
6. Present a numbered, bounded repair plan listing exact files and proposed diffs. Wait for approval before executing destructive or semantic edits.
7. After approved edits, re-run `index.py`, `check.py --write-report graph-health.md`, and `log_append.py --root <vault> lint "<subject>" "<summary>"`.
