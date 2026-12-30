# Script Standards & Black-Box Conventions

Standards for deterministic helper scripts bundled under `<skill-dir>/scripts/`.

## Language & Dependencies

- **Python 3 stdlib default**: Prefer zero external dependencies. When third-party packages are unavoidable, use `uvx <pkg>` for ephemeral single-tool runs or bundle `pyproject.toml` + `uv.lock` and invoke via `uv run --locked python ...`.
- **Bash only for thin CLI wrappers**: Use `set -euo pipefail`, strict double-quoting, and pass `bash -n` plus `shellcheck`. Never leave unquoted variables in command arguments.
- **Black-box CLI**: Provide accurate `argparse` `--help`, document expected output schema (JSON fields/types) and exit codes (`0` = ok, `1` = error, `2` = gate/verification failure). Agents inspect `--help`, never script source.

## Gather-First & Coverage Rules

Design tool-backed workflows as **GATHER (one script) -> REASON (agent) -> ACT (one confirmed call)**:

1. **Bundle, don't chain**: Any recurring sequence of >=2 sequential tool calls serving one question belongs in **one** script. Mechanical work (filtering, pagination, diffing, classifying, tallying) belongs in code, never in chat context.
2. **One consistent snapshot**: Resolve shared parameters (owner, repo, IDs, ref/SHA) once at the top and fetch everything before deriving verdicts so reads taken at different instants are never correlated as simultaneous.
3. **Explicit gaps (`None` vs `[]`)**: Unretrievable or missing remote fields must emit explicit gap fields — never silent `{}`, `[]`, or `false` defaults that invert verdicts:

```python
# Bad: retrieval failure becomes "CI passed with zero checks"
checks = rollup.get("statusCheckRollup") or []
ci = "PASS" if all(c.get("conclusion") == "SUCCESS" for c in checks) else "FAIL"

# Good: distinguish absent data from genuinely empty results
checks = rollup.get("statusCheckRollup")
if checks is None:
    ci, gap = "UNKNOWN", "statusCheckRollup absent from API response"
elif not checks:
    ci, gap = "NO_CHECKS", "no CI workflow configured"
else:
    ci, gap = ("PASS" if all(c.get("conclusion") == "SUCCESS" for c in checks) else "FAIL"), None
```

4. **Large payloads to `--out <dir>`**: Print compact JSON summary to stdout and progress/errors to stderr; write bulky payloads to a caller-specified `--out <dir>` (never a fixed temp path) so truncated stdout cannot mislead conclusions.
5. **Report-only by default**: Default invocations must not mutate state or write outside `--out`. Gate mutations behind an explicit flag (e.g. `--apply`, `--write`, `--delete-merged`) and confirm user approval.
6. **Verify before documenting**: Smoke-test every script invocation once before adding it to `SKILL.md`, and fail loudly naming the failing sub-call rather than swallowing errors.

## Naming & Routing

- **CRUD prefixes** (for wildcard permission policies): `get-` (single read), `list-` (collection), `search-` (filter/query), `create-`, `update-`, `delete-` (confirm).
- **Composite suffixes**: `-bundle` (fixed set gathered for one question), `-rollup` (N resources aggregated to state), `-audit` (read-only check with verdict).
- **CWD-independent invocation**: Agents execute from the workspace root, not the skill folder. In `SKILL.md`, tag scripts as `@scripts/<name>` and write invocations as `python3 <skill-dir>/scripts/<name> [args]`.
- **Routing-table row**: Give every script a purpose, output schema, and conditional **"Run when"** phrasing (e.g. `"when reviewing a PR diff > 500 lines"`, not `"reviews diffs"`).

## Testing & Compilation

- Ship `unittest` modules under `scripts/tests/` (auto-run by `validate.py`) and an assert-based `--self-test` flag delegating to them.
- Verify clean syntax (`py_compile`, `bash -n`/`shellcheck`, or `zsh -n`).
