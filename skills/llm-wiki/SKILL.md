---
name: llm-wiki
description: >
  Core schema, invariants, and router for the agent-agnostic Markdown LLM-Wiki
  knowledge store (~/knowledge or KNOWLEDGE_DIR). Routes to wiki-ingest,
  wiki-search, wiki-lint, and wiki-remember.
user-invocable: false
disable-slash-command: true
---

# LLM-Wiki Knowledge Store

Portable workflows for operating a Git-backed Obsidian Markdown knowledge store enforced by `.githooks/pre-commit`, `uv run scripts/*.py`, and `gitleaks`.

## Vault Discovery

- Resolve the primary vault via `${KNOWLEDGE_DIR:-$HOME/knowledge}` unless the user explicitly names another vault path.
- Always pass `--root <vault>` to vault-local scripts. Scripts ignore `KNOWLEDGE_DIR` and resolve strictly from `--root` or their own repo root so invoking a script from another workspace can never accidentally mutate the wrong vault.
- Never reference or bridge isolated personal repositories from non-personal workspaces.

## User-Invokable Skills

| Intent / Task | Skill |
|---|---|
| Ingest a technical source, repo doc, URL clip, physical asset, or DIY build | `wiki-ingest` |
| Search and answer a question index-first with citations (and optional refile) | `wiki-search` |
| Run the self-contained 4-actor lint/audit loop and propose bounded repairs | `wiki-lint` |
| Remember a specific fact/decision/preference or wrap up session takeaways | `wiki-remember` |

## Core Invariants

- **Layer 2 container routing**: `projects/<slug>/` for codebases/bounded initiatives, `areas/<slug>/` for ongoing infrastructure and life domains. `<slug>` MUST be unique across both containers so moving a domain preserves `project: <slug>`, `id`, and all `[[wikilinks]]`. Always route via `<vault>/index.md` → `<vault>/(projects|areas)/<domain>/index.md` before opening note bodies.
- **Layer 1 `raw/` immutability & placement**: Never edit, rename, or delete existing files under `raw/` (`<= 2 MiB` preferred; `> 5 MiB` blocked). Place web clips/articles/transcripts in `raw/clippings/`, PDFs/datasheets/warranties in `raw/manuals/`, and photos/diagrams/receipts in `raw/assets/`. Do not copy code-repo docs into `raw/`—reference them via `source_repo`, `source_path`, and `source_sha`.
- **Self-contained lint freshness**: Do not assume a background scheduler/timer is active. Check `graph-health.md`'s `Generated:` date (and the latest `lint` line in `log.md`); if lint has not run for `> 7` days (or after bulk edits), run or recommend `wiki-lint`.
- **Zero secrets**: Store Vault/KeePassXC pointer strings only (`vault: secret/...`), never credentials or tokens.
- **Dividing Rule**: Canonical system docs and DR runbooks stay in code repositories. Wiki `(projects|areas)/<domain>/runbooks/` hold thin pointer stubs (`source_repo`, `source_path`, `source_sha`) with no duplicated shell commands.
- **Explicit conflicts & rules**: Never silently overwrite contradicting facts—insert a `> [!warning] Conflict` callout citing both sources/dates. Never use bare ADR numbers as meta-references; write rules and decisions explicitly.
- **Naming (Obsidian 1.9+)**: Flat `<slug>-<kind>-<topic>.md` (`reference -> ref`, `diy-project -> diy`), `id == filename_stem`, `project: <slug>`, `summary <= 140` chars, plural YAML lists (`tags`, `aliases`, `cssclasses`, no `#` in tags), and `[[filename-stem]]` wikilinks only (no `#^block-id`).
- **ADR immutability**: Never rewrite an accepted ADR body. Supersede via a new ADR with bidirectional `supersedes`/`superseded_by` links.

## Vault Script Commands

```sh
uv run <vault>/scripts/index.py --root <vault>
uv run <vault>/scripts/index.py --root <vault> --check
uv run <vault>/scripts/check.py --root <vault> --write-report graph-health.md
uv run <vault>/scripts/log_append.py --root <vault> <op> "<subject>" "<summary>"
```
