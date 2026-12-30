# Authoring Agent Skills

Standards, package layout, CLI-wrapping decomposition, and verification rules for skill packages conforming to the agentskills.io open standard.

## Package Layout & Discovery

Write one skill package against the open standard; mirror it into platform directories via symlinks or sync scripts rather than maintaining forks.

```text
<skill-name>/
├── SKILL.md            # Required: YAML frontmatter + 1-hop routing hub (<500 lines; target <120)
├── references/         # Optional: Declarative domain docs, schemas, timeless gotchas
├── workflows/          # Optional: Portable single-agent checklists (no personas/subagent JSON)
├── templates/          # Optional: Fixed output skeletons or report schemas
├── scripts/            # Optional: Black-box helpers + scripts/tests/test_*.py
└── evals/evals.json    # Required: >=5+ / >=5- triggers, >=3 task evals, 100% workflow coverage
```

- **1-hop routing**: Link both `@workflows/*.md` and `@references/*.md` / `@scripts/*` directly from `SKILL.md` in one table so agents never miss second-hop links.
- **No orchestration or war stories in `SKILL.md`**: Put role personas and multi-agent delegation in `agent-subagents` (`.agent.md`), timeless pitfalls in `references/`, and shell loops/`jq` chains/`python3 -c` in `scripts/`.
- **Tool-agnostic `workflows/`**: Keep `workflows/*.md` free of personas, subagent JSON delegation, and harness-specific tool names.

### Platform Locations

| Surface | Workspace Path | Global / User Path |
|---|---|---|
| Portable standard | `.agents/skills/<name>/` | `~/.agents/skills/<name>/` |
| Antigravity | `.agents/skills/<name>/` | `~/.gemini/config/skills/<name>/` |
| Claude Code | `.claude/skills/<name>/` | `~/.claude/skills/<name>/` |
| Copilot / VS Code | `.github/skills/<name>/` | `~/.copilot/skills/<name>/` |
| Cursor | `.cursor/skills/<name>/` | `~/.cursor/skills/<name>/` |
| Codex | `.codex/skills/<name>/` | `~/.codex/skills/<name>/` |
| OpenCode | `.opencode/skills/<name>/` | `~/.config/opencode/skills/<name>/` |
| Hermes | `skills/<name>/` | `~/.hermes/skills/<name>/` |

## Frontmatter & Naming

- `name` must be lowercase hyphenated (`<optional-prefix>-<domain>-<task>`) and match the folder name exactly. Common prefixes: `agent-` (authoring), `code-` (engineering/security/infra), `git-`/`github-` (VCS), `pm-` (planning/tickets), `shell-` (scripting), `wiki-` (knowledge store), or unprefixed for standalone tools (`jira`, `youtube`).
- `description` loads on **every conversation turn** across the full skill catalog:
  - Single-clause `Use when <actions> <core artifacts or formats>.` (never repeat capability + trigger sentences).
  - Target **<= 120 chars**; `validate.py` emits `WARN` above **200 chars** and `FAIL` above **1024 chars**.
  - No platform lists or eval-query keyword stuffing; shrink until removing another token drops `evals.py --mode triggers` below `recall >= 0.9` or raises `fpr > 0.1`.

## Pure Knowledge Centre vs Tool-Backed Skills

- **Pure Knowledge Centre**: Concise `SKILL.md` routing hub pointing to `@references/` and `templates/`; do not force `GATHER -> REASON -> ACT` SOP prose onto static reference domains.
- **Tool-Backed Skills (CLI Wrapping)**: Write scripts first, smoke-test them, then write `SKILL.md` to route to them.
  1. **Discovery**: Inspect `<cmd> --help`, subcommand help, version, and machine-readable flags (`--json`, `--format=json`, `-o json`, `--quiet`, `--no-color`).
  2. **Scope limiting**: Exclude interactive, OAuth, or browser-only flows (e.g. `gh auth login`, `gh browse`, `gh codespace create`) and document why.
  3. **Decomposition**:
     - Keep combined if total content fits under **~250 lines** and shares flags.
     - Split by domain when activating one combined skill loads **>40% irrelevant context** or domains serve distinct agent roles (e.g. `gh-pr`, `gh-issue`, `gh-repo`).
     - Split read vs write when audit agents need strict read-only access or writes require approval gates; otherwise keep combined and mark mutating commands `⚠ WRITE`.
     - Overlapping concepts across co-activated skills are acceptable; avoid duplicating identical command recipes.
  4. **Scriptability**: Apply `@references/script-standards.md` — bundle any >=2-call sequence into one gather/composite script rather than documenting atomic call chains.

## Verification & Output Contract

Every created or edited skill package must satisfy:
1. `python3 <skill-dir>/scripts/validate.py --strict-evals <target-skill>` passes with zero `FAIL`s and zero unintended `WARN`s.
2. `evals/evals.json` has `>= 3` task evals with concrete `assertions`, `>= 5` positive and `>= 5` negative `triggers`, and 100% coverage of every `workflows/*.md` file (see `@workflows/run-skill-evals.md`).
3. `SKILL.md` is `< 500` lines (target `< 120` for routing hubs) with a minimal single-clause `Use when ...` `description` passing metadata-only trigger routing (`recall >= 0.9`, `fpr <= 0.1`).
4. Before creating a new skill, check the repo and `~/.agents/skills/` for existing duplicates or natural homes.
