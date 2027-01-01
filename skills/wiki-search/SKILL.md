---
name: wiki-search
description: >
  Search and answer questions from the LLM-Wiki knowledge store using cheap
  index-first retrieval with exact [[note-id]] wikilink citations and optional
  refiling of reusable syntheses. Use when querying, looking up, or checking
  facts in ~/knowledge or KNOWLEDGE_DIR.
user-invocable: false
disable-slash-command: true
---

# Wiki Search Workflow

Answer questions from `${KNOWLEDGE_DIR:-$HOME/knowledge}` (or a user-specified vault path) without reading domain folders wholesale.

## Steps

1. Resolve target vault `${KNOWLEDGE_DIR:-$HOME/knowledge}` (or user-specified path).
2. Read `<vault>/index.md`, then read only the relevant `<vault>/(projects|areas)/<domain>/index.md` file(s). Ignore `archive/` unless the user explicitly asks for historical records.
3. Check lint freshness opportunistically: glance at `<vault>/graph-health.md`'s `Generated:` date (or latest `lint` line in `<vault>/log.md`). If `> 7` days old, mention it and offer to run `wiki-lint`.
4. Filter frontmatter metadata cheaply with `rg` before opening bodies:
   - Active notes: `rg "^status: (active|decided)" <vault>/(projects|areas)/<slug> -g '!**/archive/**' -l`
   - Topic search: `rg -i "^summary:.*<term>" <vault>/(projects|areas)/<slug> -g '!**/archive/**'`
5. Open only the specific notes or heading sections needed.
   - **Cross-domain / >5-note fan-out**: When a query spans multiple domains or >5 candidate notes and the runtime supports subagents, fan out parallel read-only frontmatter/note sweeps to lightweight (`flash`) subagents with explicit output schemas; keep final synthesis in the parent.
6. Synthesize a concise answer citing exact `[[note-id]]` wikilinks and underlying `raw/` or `source_repo:source_path` evidence for all numbers, dates, and constraints.
7. If the store lacks the answer or a mapped `source_sha` has drifted, state so explicitly — never speculate.
8. If the answer produces a reusable comparison, synthesis, or decision summary, offer to file it back as a new note using `wiki-ingest` (and log with `log_append.py --root <vault> query-refile "<topic>" "<summary>"`).
