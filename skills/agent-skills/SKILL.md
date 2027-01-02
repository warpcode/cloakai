---
name: agent-skills
description: Use when creating, validating, or evaluating SKILL.md skills.
user-invocable: false
disable-slash-command: true
---

# Agent Skills Structure

Structural guide for `SKILL.md` packages: layout, discovery paths, frontmatter, minimal descriptions, platform extensions, script packaging, evals, and container selection. Prompt body craft lives in `../agent-prompts/SKILL.md`.

## When to Use

- Use when creating, structuring, validating, or evaluating `SKILL.md` packages and root eval suites.
- Use when deciding between Rules, Skills, Subagents, Commands, and Hooks (`#artifact-decision-matrix`).
- Do NOT use for prompt body craft — route to `agent-prompts`.
- Do NOT use for standalone rules, hooks, subagents, or commands/command migrations (including active `.opencode/commands/*.md` and `.claude/workflows/*.js`) — route to `agent-rules`, `agent-hooks`, `agent-subagents`, or `agent-commands`.

## Package Layout

Author one skill package against the open standard and mirror it into platform directories via symlinks or sync scripts rather than maintaining forks.

```text
<skill-name>/
├── SKILL.md            # Required: YAML frontmatter + concise body (<500 lines; target <120)
├── references/         # Optional: supporting markdown docs loaded on demand
├── workflows/          # Optional: step-by-step markdown files (tracked by evals coverage)
├── templates/          # Optional: output/config templates or static boilerplate
└── scripts/            # Optional: helper scripts + scripts/tests/test_*.py
```

- **Progressive disclosure**: Keep `SKILL.md` under **500 lines** (target **< 120** when acting as a routing hub). Offload bulky documentation to `references/`, discrete procedures to `workflows/`, and repeatable mechanical logic (shell loops, pipe chains, inline `python3 -c`) to `scripts/`.
- **1-hop linking**: Link `@references/*`, `@workflows/*`, `@templates/*`, and `@scripts/*` directly from `SKILL.md` so loaders resolve every bundled resource in one hop.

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

Standard agentskills.io keys shared across platforms: `name`, `description`, `license`, `compatibility` (max 500 chars), `allowed-tools`, and `metadata` (string map).

- **`name`**: Required, lowercase hyphenated (`^[a-z0-9]+(-[a-z0-9]+)*$`), matching the skill folder name exactly.
- **`description`**: Required; loaded on **every conversation turn** across the full skill catalog. Keep it as small as possible while still invoking the skill accurately:
  - Single-clause phrasing such as `Use when <actions> <core artifacts or formats>.` (no redundant capability + trigger sentences).
  - Target **<= 120 chars**; **<= 200 chars** recommended budget; **1024 chars** platform cap.
  - Avoid platform lists or eval-query keyword stuffing; trim until removing another token would degrade trigger accuracy (target `recall >= 0.9`, `fpr <= 0.1`, measured with an external blind eval harness or manual review — `python3 scripts/evals.py evals/skills/<folder>/evals.json --mode triggers` validates/formats trigger prompts in `dry-run` mode and collects raw responses with `--runner agy|claude`, without scoring `recall`/`fpr`).

## Invocation Control

Authoritative mapping of invocation behavior to per-harness frontmatter/config keys. Other skills link here rather than repeating exact key names.

### Invocation Modes

| Mode | Visible in `/` menu? | Auto-invoked by model? | Typical Use |
|---|---|---|---|
| **Default (Both)** | Yes | Yes | General reusable skills |
| **Manual / Slash-only** | Yes | No | Migrated legacy commands, side-effecting actions |
| **Model-only / Background** | No | Yes | Reference/context skills triggered implicitly |
| **Disabled** | No | No | Archived or inactive skills |

### Per-Harness Invocation Keys

| Harness | Manual / Slash-only | Model-only / Hide from `/` | Notes |
|---|---|---|---|
| **Google Antigravity** | `disable-model-invocation: true` | `disable-slash-command: true` | `disable-slash-command` defaults to `false` |
| **Claude Code** | `disable-model-invocation: true` | `user-invocable: false` | Directory name maps to `/<name>` |
| **GitHub Copilot / VS Code** | `disable-model-invocation: true` | `user-invocable: false` | `user-invocable` defaults to `true` |
| **Cursor** | `disable-model-invocation: true` | `user-invocable: false` | — |
| **OpenCode** | `disable-model-invocation: true` or `metadata.opencode/autoinvoke: false` | `user-invocable: false` | Native metadata key mirrors Claude Code flag |
| **OpenAI Codex / ChatGPT** | `agents/openai.yaml` (`policy: { allow_implicit_invocation: false }`) | — | Default `true`; explicit `$skill-name` / `/skills` only |
| **Nous Hermes Agent** | `disable-model-invocation: true` | `user-invocable: false` | Every `SKILL.md` registers as `/<skill-name>` (use `/skill <name>` on built-in collision) |

## Platform Extensions

Only platform-specific extensions, substitutions, and quirks are listed below.

### Google Antigravity

- **Extra discovery paths**: legacy `.agent/skills/`, `_agents/skills/`, `_agent/skills/`; plugins `plugins/<plugin>/skills/<name>/`; declarative `skills.json` and `plugins.json` (workspace or `~/.gemini/config/`).
- **Precedence**: workspace hierarchical walk (CWD -> root) > workspace `skills.json`/`plugins.json` > global `~/.gemini/config/skills/` & `~/.agents/skills/` > built-ins > global `skills.json`.
- **Frontmatter**: standard keys plus `disable-model-invocation` and `disable-slash-command` (see `#invocation-control`); unknown keys are ignored.
- **Agent scoping & dedupe**: subagents restrict skills via `skills: ["name"]` (or `[]` to disable all); deduplicated by canonical resolved path; metadata-only until activated.

### Claude Code

- **Frontmatter extensions**:
  - Invocation: `when_to_use` (extra trigger phrases), `argument-hint`, `arguments` (named arg specs), `disable-model-invocation: true` (slash-only), `user-invocable: false` (hidden from `/` menu).
  - Execution: `allowed-tools`, `disallowed-tools`, `model`, `effort` (`low|medium|high|max` or numeric), `context: fork`, `agent` (subagent type for fork), `background: true`, `hooks` (`PreToolUse`/`PostToolUse`), `paths` (glob activation), `shell` (`bash|powershell`).
- **Body substitutions**: `` !`command` `` dynamic injection; `$ARGUMENTS`, `$1..$N`, `$@`; `${CLAUDE_SKILL_DIR}`, `${CLAUDE_PROJECT_DIR}`, `${CLAUDE_SESSION_ID}`.
- **Portability**: proprietary keys may warn on generic agentskills.io runners. Directory name sets the slash command; `name` is the display title.

### OpenAI Codex / ChatGPT

- **Paths**: `.codex/skills/<name>/`, `.agents/skills/<name>/`, `~/.codex/skills/<name>/`, `~/.agents/skills/<name>/`.
- **Frontmatter**: strict agentskills.io standard only (`license`, `compatibility`, `allowed-tools`, `metadata`). Unknown keys are ignored.
- **Invocation policy**: optional `agents/openai.yaml` with `policy.allow_implicit_invocation: false` restricts a skill to explicit `$skill-name` / `/skills` invocation (see `#invocation-control`).

### GitHub Copilot / VS Code

- **Discovery settings**: also scans `.claude/skills/` and `.agents/skills/`; custom dirs via `chat.agentSkillsLocations`; extensions contribute via `contributes.chatSkills` in `package.json`. Multi-root workspaces scan each root's `.github/skills/`.
- **Frontmatter extensions**: `argument-hint`, `user-invocable`, `disable-model-invocation`, experimental `context: fork` + `agent`, `paths`.
- **Variables**: `${workspaceFolder}`, `${file}`, `${selectedText}`.
- **Gotcha**: plugins auto-prefix namespaces (`/plugin:skill`); slashes or manual prefixes in frontmatter `name` fail silently or error.

### Cursor

- **Discovery**: also loads `.claude/skills/` and `.codex/skills/`. Walks skill roots recursively (category subfolders are organizational only). Nested subdir skills (`apps/web/.cursor/skills/<name>/`) auto-scope to that subtree without explicit `paths`.
- **Frontmatter extensions**: `paths` (or legacy `globs`), `alwaysApply`, `disable-model-invocation`, `user-invocable`, plus Custom Mode badge `icon` (`beaker|rocket|bug|shield|terminal|sparkle|zap|book|code|gear|file|globe|search`) and `color` (`default|green|cyan|blue|purple|magenta|orange|yellow|red|brand`). Unknown icons fall back to lightning.

### Nous Hermes Agent

- **Top-level keys**: `version`, `author`, `platforms` (`[macos, linux, windows]`), `required_environment_variables` (`{name, prompt, help, required_for}`), `required_credential_files` (`{path, description}`), legacy alias `prerequisites.env_vars`.
- **`metadata.hermes.*`**: `tags`, `related_skills`, `requires_toolsets`, `requires_tools`, `fallback_for_toolsets`, `fallback_for_tools`, `config` (`{key, description, default, prompt}` via `hermes config migrate`), and `blueprint` (`{schedule, deliver, prompt, no_agent}`).
- **Invocation**: every `SKILL.md` registers as `/<skill-name>` (use `/skill <name>` on built-in command collision); supports `disable-model-invocation` and `user-invocable` (see `#invocation-control`).
- **Body directives**: `${HERMES_SKILL_DIR}`, `${HERMES_SESSION_ID}`, opt-in `` !`command` ``, `[[as_document]]` (send generated file as attachment).

### OpenCode

- **Discovery**: also loads `.claude/skills/` and `.agents/skills/` (project & global).
- **Frontmatter extensions**: `user-invocable`, `disable-model-invocation`, `metadata.opencode/autoinvoke` (see `#invocation-control`; unknown keys ignored).
- **Access control (`opencode.json`)**: `permission.skill` supports `"allow"`, `"deny"`, and `"ask"` with wildcard patterns (e.g. `"git-*"`). Individual agents can override or set `"tools": { "skill": false }`.

## Bundled Scripts

Keep helper scripts under `scripts/` self-contained and easy to invoke from any working directory:

- **Runtime**: Prefer Python 3 stdlib (zero external dependencies). When third-party packages are needed, use `uvx <pkg>` or bundle `pyproject.toml` + `uv.lock` and invoke with `uv run --locked python ...`. Use Bash only for thin wrappers (`set -euo pipefail`, strict double-quoting, passing `bash -n` and `shellcheck`).
- **Interface**: Provide accurate `--help` output and documented exit codes (`0` = ok, non-zero = error/failure). Move repeated shell loops, pipe chains, or inline `python3 -c` snippets into scripts.
- **Invocation**: Reference scripts in `SKILL.md` as `@scripts/<name>` with CWD-independent invocations (`python3 <skill-dir>/scripts/<name> [args]`) so no script sits unreferenced.
- **Tests**: Place `unittest` suites (named `test_*.py`) under `scripts/tests/`.

## Validation & Evals

Every created or edited skill package must satisfy:
1. Valid YAML frontmatter, lowercase hyphenated `name` matching the folder name, `< 500` line `SKILL.md`, and all linked resources exist.
2. Minimal `description` verified against trigger queries (target `recall >= 0.9`, `fpr <= 0.1` via an external blind eval harness or manual review — portable skill folders do not bundle an internal runner script; in repositories providing `scripts/evals.py`, run `python3 scripts/evals.py evals/skills/<folder>/evals.json --mode triggers` to validate trigger-entry structure and prepare prompts under `--runner dry-run`, or collect raw responses with `--runner agy|claude` without scoring `recall`/`fpr`).
3. Root eval data in `evals/skills/<folder>/evals.json` contains `>= 3` task evals with concrete `assertions`, `>= 5` positive and `>= 5` negative `triggers`, and 100% coverage of every `workflows/*.md` file.
4. Before creating a new skill, check the repo and `~/.agents/skills/` for existing duplicates or overlapping names.

## Artifact Decision Matrix

Single canonical reference shared across the `agent-*` skills for choosing the right container artifact based on structure, frontmatter, loading model, and execution mechanism.

Rules, Skills, Commands, and Subagents are all prompt containers — the main differences between them are folder/file layout, frontmatter, and lifecycle, not prompt style. Prompt body craft for any container lives in `agent-prompts`.

### Choosing the Right Artifact

| Mechanism & Lifecycle | Artifact | Typical Paths / Format | Companion Skill |
|---|---|---|---|
| Always-on, path-scoped (`applyTo`/`globs`/`paths`), or model-decision prompt context loaded into the active session | **Rule** | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/instructions/*.instructions.md`, `.cursor/rules/*.mdc`, `.agents/rules/*.md`, `.claude/rules/*.md` | `agent-rules` |
| On-demand multi-file package (metadata-only until triggered) bundling markdown, optional `references/`/`workflows/`/`templates/`/`scripts/`, and root eval data | **Skill** | `.agents/skills/<name>/SKILL.md` (and platform mirrors) | `agent-skills` |
| Isolated execution context with dedicated `model`, tool allow/deny or `permission` policy, workspace mode, and turn caps | **Subagent / Agent** | `.agents/agents/<name>.md`, `.claude/agents/<name>.md`, `.github/agents/<name>.agent.md`, `.opencode/agents/<name>.md`, `.hermes/agents/<name>.yaml` | `agent-subagents` |
| Explicit user-invoked `/name` entrypoint binding arguments, file/selection context, or scripted JS flows (active standalone formats; legacy command formats on most harnesses are deprecated in favor of manual-only Skills — see `#invocation-control`) | **Command** | Active: `.opencode/commands/*.md`, `.claude/workflows/*.js`; legacy/deprecated: `.github/prompts/*.prompt.md`, `.claude/commands/*.md`, `.agents/workflows/*.md`, `.gemini/commands/*.toml` | `agent-commands` |
| Deterministic code executed automatically on lifecycle events (`PreToolUse`, `PostToolUse`, `Stop`, etc.) | **Hook** | `hooks.json`, `.claude/settings.json`, `.github/hooks/*.json`, `.opencode/plugins/*.ts` | `agent-hooks` |
| Prompt body craft (goal scoping, structure, output contracts, Mermaid rules, maintenance prompts) inside any container | **Prompt** | Body content of any container above | `agent-prompts` |

### Structural Boundaries

1. **Rules vs Skills**: A Rule is a single file (root memory or frontmatter-scoped) attached automatically by scope/glob. A Skill is a named folder package loaded on demand from its `description`, supporting bundled resources, scripts, and evals.
2. **Skills vs Subagents**: A Skill loads into the caller's active session with no separate tool/model sandbox. A Subagent runs in an isolated context window with its own model tier, tool permissions, and optional worktree/workspace isolation.
3. **Commands vs Skills / Subagents**: Most harnesses have merged/deprecated standalone commands into manual-only Skills (see `#invocation-control`); `agent-commands` covers legacy migration plus the active standalone formats (`.opencode/commands/*.md`, `.claude/workflows/*.js`). Reuse a Skill or Subagent when the same logic must be triggered automatically or shared across entrypoints.
4. **Rules vs Hooks**: Rules supply probabilistic prompt context. Hooks execute deterministic code at lifecycle events; pair them when an invariant must be enforced reliably.

## Maintenance Guide

- Re-verify discovery paths, frontmatter extensions, and invocation keys whenever a supported harness updates its skill loader.
- Keep `#invocation-control` and `#artifact-decision-matrix` canonical so sibling `agent-*` skills link here rather than duplicating keys or matrices.
- Validate edits with `python3 scripts/evals.py evals/skills/agent-skills/evals.json --mode schema` and `--mode triggers` (default `--runner dry-run`). Note that `scripts/evals.py` checks schema and trigger-entry structure only — verify eval counts (`>= 3`), `assertions`, trigger balance (`>= 5` pos/neg), and 100% `workflows/*.md` coverage manually.

## References

- [Agent Skills Specification](https://agentskills.io) (verified 2027-01-02) — open standard for `SKILL.md` packages
- **Google Antigravity**: [Skills docs](https://antigravity.google/docs/skills) (verified 2027-01-02)
- **Claude Code**: [Skills docs](https://code.claude.com/docs/en/skills) (verified 2027-01-02)
- **VS Code / GitHub Copilot**: [Agent skills docs](https://code.visualstudio.com/docs/copilot/customization/agent-skills) (verified 2027-01-02)
- **Cursor**: [Skills docs](https://cursor.com/docs/context/skills) (verified 2027-01-02)
- **OpenAI Codex / ChatGPT**: [Build skills](https://learn.chatgpt.com/docs/build-skills) (verified 2027-01-02)
- **OpenCode**: [Skills docs](https://opencode.ai/docs/skills/) (verified 2027-01-02)
- **Nous Hermes Agent**: [Creating skills](https://hermes-agent.nousresearch.com/docs/developer-guide/creating-skills) (verified 2027-01-02)
