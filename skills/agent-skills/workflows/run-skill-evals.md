# Running Skill Evals

Verify `evals/evals.json` compliance, metadata-only trigger routing, and paired task benchmarks using `@scripts/validate.py` and `@scripts/evals.py` (inspect `--help` for flags and `grading.json`/`timing.json` schemas).

## 1. Static Schema & Trigger Gate

1. Run `python3 <skill-dir>/scripts/validate.py --strict-evals <target-skill>` (checks structure, `@` links, script compile/tests, `evals/evals.json` schema, `evals[].files`, negative trigger `expected_skill`, `>= 5+ / >= 5-` triggers, `>= 3` evals, and 100% `workflows/*.md` coverage).
2. Run metadata-only trigger routing against all sibling skills:
   - Dry-run bundle: `python3 <skill-dir>/scripts/evals.py --mode triggers <target-skill> --runner dry-run --out <out-dir>/trigger-prompts.json`
   - Automated judge (`agy` or `claude`): `python3 <skill-dir>/scripts/evals.py --mode triggers <target-skill> --runner agy --min-recall 0.9 --max-fpr 0.1`
   - Or dispatch isolated metadata-only judge subagents with each generated prompt and score `recall >= 0.9`, `fpr <= 0.1`.
3. **Description shrinking loop**: Trim frontmatter `description` to the shortest single-clause `Use when ...` phrasing (target `<= 120` chars, `WARN > 200`, zero platform lists or query-phrase stuffing) that keeps `recall >= 0.9` and `fpr <= 0.1`.

## 2. Paired Task Benchmarks

1. Generate paired manifests: `python3 <skill-dir>/scripts/evals.py --mode tasks <target-skill> --out <out-dir>/manifests.json`.
2. Spawn `with_skill` and baseline in the **same turn** so runtime conditions match:
   - New skill -> `without_skill`
   - Edited skill -> `old_skill` snapshot
3. Store graded outputs under `<out-dir>/iteration-N/<eval_dir>/<variant>/` (`grading.json` + optional `timing.json`; see `evals.py --help` for exact JSON keys).
4. Aggregate results: `python3 <skill-dir>/scripts/evals.py --mode tasks <target-skill> --grade-dir <out-dir>/iteration-N --out <out-dir>/iteration-N/benchmark.json`.

## 3. Review & Iterate

- Flag **non-discriminating assertions** (passing identically without the skill) and tighten them to test real skill value.
- Generalize fixes into `SKILL.md`, `workflows/`, `references/`, or `scripts/` — never patch only for a single test query.
- Re-run Steps 1–2 after every change.
