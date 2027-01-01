---
name: wiki-remember
description: >
  Save a specific fact, decision, preference, or end-of-session takeaways into
  the LLM-Wiki memory log (memory/decisions-log.md) as dated trust: candidate
  entries. Use when the user says "remember this", "note this down", or wants to
  wrap up a session into the wiki.
user-invocable: false
disable-slash-command: true
---

# Wiki Remember & Wrap-Up Workflow

Agent-agnostic memory capture for `${KNOWLEDGE_DIR:-$HOME/knowledge}` (or a user-specified vault path). Supports both single-item capture ("remember that...") and full end-of-session wrap-up.

## Steps

1. Resolve target vault `${KNOWLEDGE_DIR:-$HOME/knowledge}` (or user-specified path).
2. Distill **only durable takeaways** (skip chatter, transient debugging, and already-committed code details):
   - Specific facts, constraints, or standing preferences the user asked to remember.
   - Decisions made (with rationale and affected `[[note-id]]` or repo path).
   - New open tasks or unresolved follow-ups.
   - Conflicts spotted against existing wiki specs, ADRs, or `memory/MEMORY.md`.
3. **Zero secrets**: Never record secret values, tokens, passwords, or private personal data in non-personal vaults. Store Vault/KeePassXC pointer strings only (`vault: secret/...`).
4. Check `<vault>/memory/decisions-log.md` to avoid appending exact duplicates, and check whether the new item contradicts `memory/MEMORY.md` (if so, flag it explicitly to the user—do **not** overwrite).
5. Format each item as a dated bullet tagged `trust: candidate` and append to `<vault>/memory/decisions-log.md`:
   ```markdown
   - [YYYY-MM-DD] <category>: <concise statement with [[note-id]] or repo ref> (trust: candidate)
   ```
   Suggested categories: `decision`, `preference`, `fact`, `task`, `conflict`.
6. Do **not** edit `memory/MEMORY.md`, specs, or ADRs directly during capture/wrap-up. Report the appended candidates so they can be promoted during human review or lint triage.
7. Log the capture (always pass `--root <vault>`):
   ```sh
   uv run <vault>/scripts/log_append.py --root <vault> memory "decisions-log.md" "appended N candidate(s)"
   ```
