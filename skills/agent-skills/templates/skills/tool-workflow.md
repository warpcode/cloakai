---
name: <tool>-<workflow>
description: Use when querying or running [procedure] for [Tool/Service or target artifacts].
---

# <Tool / Workflow> Skill

Single-agent tool-backed workflow (**GATHER -> REASON -> ACT**). See `@references/script-standards.md` for script conventions.

## Prerequisites

- Env / auth: `[VARS]` via secrets mechanism (never hardcode plaintext secrets).
- Connection / preflight check: `python3 <skill-dir>/scripts/<preflight>.py` (single call verifying identity and reachability).

## Bundled Scripts

| Script | Purpose (1 question) | Output Schema | Run When |
|---|---|---|---|
| `@scripts/<gather>.py` | [Gather consistent state snapshot + gaps] | `{..., "gaps": [...]}` | [Before any judgment or mutation] |
| `@scripts/<act>.py --apply` | [Apply confirmed mutation] | `{"ok": bool, ...}` | [Only after user approval] |

## Workflow Phases

1. **Gather** — Run `<skill-dir>/scripts/<gather>.py` to capture identity, current state, and explicit gaps in one snapshot (use `--out <dir>` for large payloads).
2. **Reason** — Evaluate findings and surface any `gaps` explicitly; never infer pass from missing data.
3. **Act** *(if mutating)* — Obtain explicit confirmation, then run `<skill-dir>/scripts/<act>.py --apply`.
4. **Verify** — Run `[validation command]`; exit code carries the verdict.

## Anti-Rationalization Guardrails

- *"Too simple to validate."* → Small changes break integration points silently; verify unconditionally.
- *"Only 2–3 commands, I'll chain them."* → Atomic chains risk stale snapshots and drift; bundle them into one script.
- *"No destructive action needed confirmation."* → Remote/destructive mutations are irreversible; confirm first.

## Exit Criteria

- **Objective outcomes**: Exit `0` plus parsed verification JSON or logs.
- **Subjective outcomes**: Structured qualitative review checklist with explicit gaps.
