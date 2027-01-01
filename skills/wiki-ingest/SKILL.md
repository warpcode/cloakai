---
name: wiki-ingest
description: >
  Ingest a new technical source, code repository doc, web clip, receipt/manual,
  physical asset, or DIY build into the LLM-Wiki knowledge store. Use when
  adding or updating notes from raw/ inputs, URLs, PDFs, or hardware/DIY info.
user-invocable: false
disable-slash-command: true
---

# Wiki Ingest Workflow

Add or update Layer 2 notes in `${KNOWLEDGE_DIR:-$HOME/knowledge}` (or a user-specified vault path) from immutable Layer 1 inputs or tracked code repositories.

## Layer 1 `raw/` Placement Rules

Place new immutable files under the matching subfolder using lowercase kebab-case (`YYYY-MM-DD-<slug>.<ext>` or `<vendor>-<model>-manual.pdf`; `<= 2 MiB` preferred, `> 5 MiB` blocked). Never edit, rename, or delete existing files in `raw/`.

| Input | Destination | Rule |
|---|---|---|
| Web clips, articles, emails, transcripts | `raw/clippings/` | Link via `sources:` in compiled note |
| Product/hardware PDFs, datasheets, warranties | `raw/manuals/` | If `> 5 MiB`, keep external and record URL + SHA-256 in `sources:` |
| Photos, diagrams, receipts, screenshots | `raw/assets/` | Matches Obsidian `attachmentFolderPath`; downscale photos |
| Docs living in a tracked code repository | *(do not copy)* | Reference via `source_repo`, `source_path`, `source_sha` |

## Steps

- **Batch fan-out**: For multi-source ingests, when the runtime supports subagents, fan out source reading, fact extraction, and frontmatter sweeps to lightweight (`flash`) subagents with explicit output schemas; keep conflict resolution and final validation in the parent.

1. Resolve target vault `${KNOWLEDGE_DIR:-$HOME/knowledge}` (or user-specified path). Read `<vault>/AGENTS.md`, `<vault>/index.md`, and `<vault>/(projects|areas)/<domain>/index.md` first.
2. Route bounded initiatives/codebases to `projects/<slug>/` and ongoing domains to `areas/<slug>/` (never create stray root folders or duplicate `<slug>` across both containers). Classify into one of the 9 canonical types (`spec`, `adr`, `plan`, `runbook`, `reference`, `idea`, `moc`, `asset`, `diy-project`) using `_templates/`. Name files `<slug>-<kind>-<topic>.md` (`reference -> ref`, `diy-project -> diy`) with `project: <slug>` and `id == filename_stem`.
3. Check for existing notes on the same topic via `rg` on frontmatter (`^summary:`, `^id:`, `^related:`) under `<vault>/(projects|areas)/<slug>/` and update in place rather than duplicating.
4. Compile by type:
   - **Technical sources**: Summarize verified facts, metrics, and decisions with exact `sources:` or `source_repo`/`source_path`/`source_sha` metadata.
   - **Runbooks**: Create a thin `type: runbook` pointer stub only (no duplicated shell command blocks).
   - **ADR changes**: Never rewrite accepted ADR bodies. Draft a new `NNNN-` ADR with `supersedes:` and mark the old ADR `status: superseded` with `superseded_by:`.
   - **Physical assets (`type: asset`)**: Record `purchase_date`, `warranty_until`, `service_interval_months`, `next_service`, `location`, and `serial_number` (Vault ref or redacted). Link related schedules/contractors and `raw/manuals/` file.
   - **DIY builds (`type: diy-project`)**: Assign `safety_tier` (`diy-appropriate | requires-professional | emergency`), dimensions/specs, BOM table, checklist, `estimated_cost`/`actual_cost`, and `## Log`. Link tool inventory notes.
5. **Contradiction check**: If the new source conflicts with an existing spec, ADR, or reference note, do **not** overwrite. Insert a `> [!warning] Conflict` callout citing both sources/dates and report it to the user.
6. Validate frontmatter (`id == filename_stem`, `summary <= 140` chars, plural YAML lists `tags`/`aliases`/`cssclasses`, no `#` in tags, no `#^block-id`).
7. Regenerate indexes, validate, and log (always pass `--root <vault>`):
   ```sh
   uv run <vault>/scripts/index.py --root <vault>
   uv run <vault>/scripts/check.py --root <vault> --write-report graph-health.md
   uv run <vault>/scripts/log_append.py --root <vault> ingest "<source>" "updated N pages"
   ```
8. Summarize created/updated notes, any skipped/unmapped repo checks, and any conflicts flagged.
