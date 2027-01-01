# cloakai

cloakai is a local AI workspace for running and authoring AI agent resources.

It combines:

- a local llama.cpp + LiteLLM model router,
- a standalone Janas-LLM service for large MoE models,
- 38 reusable Agent Skills,
- path-scoped instructions,
- maintenance and review agents,
- repository-level evaluation data and an eval runner.

The primary model stack is hardware-tuned for AMD Vulkan and CPU systems, but
the skill and instruction files can be used independently of the containers.

## Model services

### llama.cpp + LiteLLM

The main service loads a resident GGUF model fleet through llama.cpp and exposes
role aliases through LiteLLM on `http://localhost:8080/v1`.

Examples of role aliases include `chat`, `code`, `fim`, `reason`, `reason-fast`,
`utility`, `vision`, `ocr`, `embed`, `rerank`, and `asr`.

```bash
RENDER_GID=$(stat -c %g /dev/dri/renderD128) docker compose up --build
```

Probe the service:

```bash
curl -fsS http://localhost:8080/health/liveliness

curl -fsS http://localhost:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${LITELLM_MASTER_KEY:-sk-cloak-local}" \
  -d '{"model":"utility","messages":[{"role":"user","content":"Say hello."}]}'
```

Model definitions and role aliases are configured in:

- [models.ini](models.ini)
- [infra/llama-server/make_litellm_config.py](infra/llama-server/make_litellm_config.py)
- [infra/llama-server/entrypoint.sh](infra/llama-server/entrypoint.sh)

See [infra/llama-server/README.md](infra/llama-server/README.md) for aliases,
reasoning efforts, sampling settings, and hardware-specific tuning.

### Janas-LLM

Janas provides a separate OpenAI-compatible service for the Qwen4-35B-A3B family.
It is exposed on loopback port `8081` by default so it does not collide with the
main service on port `8080`.

```bash
docker compose -f infra/janas/docker-compose.yml build
docker compose -f infra/janas/docker-compose.yml up -d
```

See [infra/janas/README.md](infra/janas/README.md) for model variants, memory
limits, NVMe `O_DIRECT` requirements, and benchmark results.

### Host thermal safeguards

[run.sh](run.sh) applies AMD Renoir/Zen 3 thermal and Vulkan safeguards before
starting the Janas stack. It expects Docker and `/dev/dri`; CPU boost, EPP,
Vega clock, and amdgpu timeout settings are host-side and require `sudo`.

```bash
./run.sh
```

## Agent resources

### Skills

Reusable skills live in [skills/](skills/). Each skill is a folder containing a
`SKILL.md` entry point and optional references, workflows, templates, or scripts.

Examples include:

- [agent-skills](skills/agent-skills/) for authoring skill packages,
- [github](skills/github/) for GitHub pull requests and issue workflows,
- [git-cli](skills/git-cli/) for Git CLI inspection, recovery, and safe pushes, [git-branch-strategies](skills/git-branch-strategies/) for branching strategies, and [git-worktrees](skills/git-worktrees/) for isolated worktrees,
- [code-review](skills/code-review/) for local and PR code review,
- [project-management](skills/project-management/) for specs and delivery plans,
- [code-security-audit](skills/code-security-audit/) for security review.

Skills are normal prompt resources: they do not require the model containers to
be running.

### Instructions

Workspace instruction files live in [instructions/](instructions/). They cover
global agent behavior and repository conventions, including Copilot, Go, and Zsh
settings.

Platform-specific instruction conventions are documented in
[agent-rules](skills/agent-rules/).

### Agents

Repository maintenance agents live in [.agents/agents/](.agents/agents/):

- `bolt` - implementation execution,
- `docs-auditor` - documentation consistency,
- `flake-hunter` - flaky test detection,
- `ratchet` - incremental quality enforcement,
- `release-scribe` - release documentation,
- `sentinel` - repository health,
- `test-smith` - test authoring,
- `workflow-warden` - workflow maintenance.

## Evaluations

Eval data is kept outside prompt folders, under [evals/skills/](evals/skills/):

```text
evals/
└── skills/
    └── <skill-folder>/
        └── evals.json
```

Each `evals.json` identifies its target skill with `skill_name` and is validated
against the matching [skills/](skills/) folder and `SKILL.md` frontmatter.

Run exactly one eval package at a time:

```bash
python3 scripts/evals.py evals/skills/github/evals.json
python3 scripts/evals.py evals/skills/github/evals.json --mode triggers
python3 scripts/evals.py evals/skills/github/evals.json --mode triggers --runner agy
python3 scripts/evals.py evals/skills/github/evals.json --json
```

The eval path is required. The runner does not discover or execute every eval
directory when invoked without a path.

Run the runner unit tests:

```bash
python3 -m unittest scripts.tests.test_evals
```

## Repository layout

```text
cloakai/
├── skills/                 reusable SKILL.md packages
├── evals/
│   └── skills/             eval JSON by skill folder
├── instructions/           workspace and language instructions
├── .agents/agents/         maintenance and review agents
├── infra/
│   ├── llama-server/       llama.cpp + LiteLLM configuration
│   ├── janas/              standalone Qwen4 service
│   └── colab-qwen4/        Colab deployment experiments
├── docs/                   architecture and verification notes
├── scripts/                repository-level scripts
├── models.ini              llama.cpp model fleet configuration
├── Dockerfile              main llama.cpp + LiteLLM image
├── docker-compose.yml      main model service
└── run.sh                  host AMD thermal safeguards + Janas launcher
```

## Working with skills

Create or update skills in [skills/](skills/) with the
[agent-skills](skills/agent-skills/) guidance.

A skill package should normally contain:

```text
<skill-name>/
├── SKILL.md
├── references/       optional on-demand documentation
├── workflows/        optional procedures
├── templates/        optional static output templates
└── scripts/          optional deterministic helpers and tests
```

Keep eval data in [evals/skills/<skill-name>/evals.json](evals/skills/) rather
than inside the skill prompt folder.
