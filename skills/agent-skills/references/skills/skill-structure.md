# Skill Structure & Frontmatter Reference

Comprehensive specifications for directory layouts, frontmatter keys, naming conventions, and multi-platform locations adhering to the agentskills.io standard.

---

## Platform Locations

| Surface | Workspace Scope | Personal / Global Scope |
|---|---|---|
| Portable Standard | `.agents/skills/<name>/` | `~/.agents/skills/<name>/SKILL.md` |
| Claude Code | `.claude/skills/<name>/` | `~/.claude/skills/<name>/` |
| Copilot / VS Code | `.github/skills/<name>/` | `~/.copilot/skills/<name>/` |
| OpenCode | `.opencode/skills/<name>/` | also reads `~/.claude/skills/` |
| Cursor | `.cursor/skills/<name>/` | `~/.cursor/skills/<name>/` |
| Codex | `.codex/skills/<name>/` | `~/.codex/skills/<name>/` |
| Antigravity | `.agents/skills/<name>/` | `~/.gemini/config/skills/<name>/` |

> [!NOTE]
> Write ONE skill package against the open standard; target platform directories via symlinks or sync workflows rather than creating divergent forks.

---

## Directory & Package Layout

```
<skill-name>/
├── SKILL.md                  # Required: YAML frontmatter + 1-hop routing hub (<500 lines)
├── references/               # Optional: Declarative domain docs loaded on demand
│   ├── environments.md
│   └── architecture.md
├── workflows/                # Optional: Portable single-agent checklists & execution steps
│   └── code-review.md
├── scripts/                  # Optional: Executable black-box helpers (see references/skills/script-standards.md)
│   └── validate.py
├── templates/                # Optional: Fixed output structures & schemas
│   └── output-spec.md
└── evals/                    # Required: Trigger & task evaluation cases + assertions
    └── evals.json
```

---

## Frontmatter Specification

### Required Keys

```yaml
---
name: <folder-name>          # Must match the folder name exactly
description: Use when <actions> <core artifacts or formats>.
---
```

### Naming Conventions

Pattern: `<optional-prefix>-<domain>-<task-or-type>` (lowercase, hyphen-separated).

| Family Prefix | Domain Scope | Examples |
|---|---|---|
| `agent-skills` | Authoring and validating skill packages | `agent-skills` |
| `code-` | Codebase engineering, architecture, database, TDD, perf, security | `code-engineering`, `code-security-audit`, `code-infra-docker` |
| `git-` / `github-` | Version control & GitHub platform operations | `git-expert`, `github` |
| `shell-` | Shell scripting, idioms, and environment configuration | `shell-scripting` |
| `database-` | Schema migration, query optimization, data modeling | *(merged into `code-engineering`)* |
| `project-` / `task-` / `pm-` | Project planning, PRDs, ADRs, task decomposition, progress tracking | `project-management` |
| (none) | Standalone tools, products, or converters | `email-classifier`, `jira` |

### Description Rules (Mandatory Token Efficiency)

The `description` field is loaded into the system prompt of **every conversation turn** across all installed skills, so every extra word taxes every turn. Make it **as small as possible while still passing trigger and task evals legitimately**:

1. **Single-Clause `Use when ...` Format**: State the action boundary and load-bearing domain nouns/file types in one clause (e.g. `Use when creating, validating, or evaluating SKILL.md skills.`). Never duplicate verbs across two sentences (`"Author and validate X. Use when creating or validating X."`).
2. **Token & Character Budget**: Target **<= 120 characters** (~10–15 words). `validate.py` emits a `WARN` above **200 characters** and a hard `FAIL` above the **1024-character** platform cap.
3. **No Platform Lists or Eval Stuffing**: Omit platform enumerations (`across Claude, Copilot, Cursor...`) and never stuff phrases copied from `evals/evals.json` test queries; include only genuine domain terms that separate the skill from sibling skills.
4. **Empirically Verified Floor**: Shrink `description` until removing another token would drop metadata-only routing below `recall >= 0.9` or raise `fpr > 0.1` in `evals.py --mode triggers` (see `@workflows/run-skill-evals.md`).

---

## Platform-Specific Extensions

Consult platform reference documents when layering optional extension fields:

| Platform | Extension Features | Reference |
|---|---|---|
| Claude Code | Invocation control, tool grants, model/effort, forked context, `!` injection | `@references/skills/platforms/claude-code.md` |
| Copilot / VS Code | `argument-hint`, `user-invocable`, experimental `context: fork` | `@references/skills/platforms/copilot-vscode.md` |
| OpenCode | `license`, `compatibility`, `metadata` map | `@references/skills/platforms/opencode.md` |
| Cursor | `paths` file scoping, Custom Mode badges (`icon`/`color`), `metadata` | `@references/skills/platforms/cursor.md` |
| Codex | `license`, `compatibility`, `metadata` map | `@references/skills/platforms/codex.md` |
| Antigravity | Declarative JSON discovery (`skills.json`/`plugins.json`), agent scoping | `@references/skills/platforms/antigravity.md` |
| Hermes Agent | Version/platform gating, tool requirements, env vars, blueprints | `@references/skills/platforms/hermes.md` |

