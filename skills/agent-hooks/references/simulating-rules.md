# Simulating Path-Scoped Rules & Guardrails with Hooks

Canonical cross-skill guide for enforcing path-scoped instructions and hard guardrails on platforms without native frontmatter glob engines (e.g. Codex, OpenCode) or when prompt rules alone are not reliable enough.

## Pattern 1: Dynamic Path-Scoped Rule Injection

Inspect modified/staged/untracked files from git, match YAML frontmatter globs (`applyTo` / `globs` / `paths`) across `.github/instructions`, `.agents/rules`, and `.claude/rules`, and emit matching rule markdown as structured context JSON.

- **Reusable script**: `templates/hooks/rule-injector.sh` (do not copy inline — adapt directly).

### Wiring by Platform

| Platform | Config File | Event | Injection Format |
|---|---|---|---|
| **Claude Code** | `.claude/settings.json` | `UserPromptSubmit` | `hookSpecificOutput.additionalContext` |
| **Copilot / VS Code** | `.github/hooks/rules.json` | `SessionStart` | `hookSpecificOutput.additionalContext` |
| **Google Antigravity** | `.agents/hooks.json` | `PreInvocation` | `injectSteps: [{"ephemeralMessage": "..."}]` |
| **OpenAI Codex** | `.codex/hooks.json` | `UserPromptSubmit` | Plain stdout or `additionalContext` (trusted workspaces only) |

## Pattern 2: Hard Deterministic Guardrails (`PreToolUse` / `tool.execute.before`)

Prompt rules can be missed under long context. Intercept tool calls before execution whenever a violation must be blocked deterministically.

```mermaid
flowchart TD
    A["Agent requests tool call"] --> B["PreToolUse / tool.execute.before"]
    B --> C{"Secret file (.env*, *.pem, id_rsa)<br/>or destructive cmd (rm -rf, push --force)?"}
    C -->|Yes| D["BLOCK (exit 2 / throw Error / decision: deny)"]
    C -->|No| E["ALLOW (exit 0)"]
```

- **OpenCode TypeScript plugin**: adapt `templates/hooks/opencode-guard-plugin.ts` (`@opencode-ai/plugin` `tool.execute.before`, throwing `Error` to abort).
- **Claude / Copilot / Codex / Antigravity**: attach a fast fail-closed script to `PreToolUse` returning exit `2` with the policy reason on `stderr` (or platform deny JSON — see `@references/hooks.md`).
- Never use exit `1` expecting a deterministic block; standard block status across Claude, Copilot, Antigravity, Codex, and Cursor is **exit `2`** (or explicit JSON `deny` / `allow: false`).
