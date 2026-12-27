# cloakai

`cloakai` has two complementary parts in one repository:

1. **Portable AI agent plugins, compiler, CLI, and isolated containers** — define an agent plugin once under `plugins/`, compile it into per-client formats (`dist/` and `clients/`), and run it ephemerally or over MCP stdio in hardened containers (`bin/cloakai`, `cli/`, `agents/`).
2. **Local and Colab LLM inference stacks** — tuned model serving for an AMD Ryzen 5 5600H / Radeon Vega 7 APU host and Google Colab:
   - **`llama-server` (Vulkan) + LiteLLM proxy** (root `Dockerfile`, `docker-compose.yml`, `models.ini`, `infra/llama-server/`)
   - **Janas-LLM CPU streaming container** (`infra/janas/`, launched by root `run.sh` with host thermal guard and monitored via `temps.sh`)
   - **Google Colab Qwen4-35B-A3B self-healing runner** (`infra/colab-qwen4/`)

## Table of Contents

- [Why portable plugins](#why-portable-plugins)
- [Quick start](#quick-start)
- [The `cloakai` CLI](#the-cloakai-cli)
- [Source plugins and compiler](#source-plugins-and-compiler)
- [Container isolation and runtime](#container-isolation-and-runtime)
- [Local and Colab inference stacks](#local-and-colab-inference-stacks)
- [Scripts reference](#scripts-reference)
- [Repository layout](#repository-layout)
- [Testing and verification](#testing-and-verification)
- [Documentation index](#documentation-index)
- [Known code/config discrepancies](#known-codeconfig-discrepancies)
- [Known debt](#known-debt)

## Why portable plugins

Every AI harness expects a different configuration shape: `opencode` reads `opencode.json` with an `mcp` key, Antigravity (`agy`) reads `mcp_config.json` with `serverUrl` (for remote entries) and its own `plugin.json` schema, VS Code and OpenHands read namespace directories alongside the root manifest, Claude Code expects `.claude-plugin/plugin.json`, and Gemini CLI reads `mcp_config.json`. Keeping those trees in sync by hand drifts immediately.

One source plugin under `plugins/<name>/` compiles deterministically into all target layouts using four translation rules (`compiler/cloakai_compiler/`), with no per-client branching in the source tree.

## Quick start

### Agent plugins and CLI

```bash
# 1. Compile plugins/ -> dist/ and clients/ (no Docker required)
./scripts/compile.sh

# 2. Check for drift against committed dist/ and clients/
PYTHONPATH=compiler python3 -m cloakai_compiler plugins/* --check

# 3. Install into local clients (supports --dry-run, --only=<target>, PLUGIN=<name>)
./scripts/install.sh --dry-run

# 4. Build the dev agent image (compiles first)
./scripts/build.sh

# 5. Invoke the CLI (add bin/ to PATH or run via ./bin/cloakai)
./bin/cloakai agents
./bin/cloakai prompt big-pickle "what is 1+1"
./bin/cloakai doctor
```

For `big-pickle`, build its image directly until `scripts/build.sh` supports selecting its Dockerfile (see [Known code/config discrepancies](#known-codeconfig-discrepancies)):

```bash
./scripts/compile.sh --quiet
docker build -f agents/big-pickle.Dockerfile -t cloakai/big-pickle:latest .
```

### Inference stacks

```bash
# Option A: llama-server (Vulkan) + LiteLLM proxy on http://localhost:8080/v1
RENDER_GID=$(stat -c %g /dev/dri/renderD128) docker compose up --build

# Option B: Janas-LLM Qwen4-35B-A3B CPU streaming on http://127.0.0.1:8081/v1
# (via root thermal guard wrapper; applies CPU boost/EPP/iGPU clock/timeout rails first)
./run.sh -d
./temps.sh

# Option C: Janas-LLM directly without host sysfs changes
docker compose -f infra/janas/docker-compose.yml up --build -d

# Option D: Qwen4-35B-A3B on Google Colab (local ActivityProxy on 127.0.0.1:8082)
python3 infra/colab-qwen4/deploy_qwen4.py --local-port 8082
```

## The `cloakai` CLI

`bin/cloakai` is a thin symlink-safe wrapper that resolves the repository root, prepends it to `PYTHONPATH`, and executes `${CLOAKAI_PYTHON:-python3} -m cli.main "$@"`.

```bash
cloakai [--catalog PATH] <subcommand> [options]
```

| Subcommand | Alias | Flags / Arguments | Purpose |
| --- | --- | --- | --- |
| `agents` | — | `[name] [prompt...] [--timeout N] [--json] [--env VAR]` | Omit `name` to list agents (`--json` emits the catalogue map); provide `name` and prompt to run one ephemeral task (`--rm`) |
| `prompt` | — | `<name> [prompt...] [--timeout N] [--env VAR]` | Short verb dispatching to the same ephemeral path as `cloakai agents <name> ...` |
| `mcp` | — | `<name> [--env VAR]` | Long-lived but disposable MCP server over stdio (`os.execvpe("docker", ...)` replaces the Python process so stdin EOF destroys the container) |
| `show` | — | `<name>` | Print one agent's entry from `dist/agents.json` as formatted JSON |
| `status` | `ps` | — | List active containers labeled `cloakai.call=1` (`CONTAINER ID`, `AGENT`, `UPTIME`, `STATUS`) |
| `doctor` | — | — | Verify catalogue JSON, `docker` on `PATH`, each agent's local image, and any declared Docker network |

### CLI environment variables and defaults

| Variable / Flag | Default | Notes |
| --- | --- | --- |
| `--catalog PATH` / `CLOAKAI_CATALOG` | `dist/agents.json` | `--catalog` takes precedence over `CLOAKAI_CATALOG` |
| `CLOAKAI_PYTHON` | `python3` | Interpreter invoked by `bin/cloakai` |
| `--timeout N` | `900` | Seconds before an ephemeral `agents` / `prompt` run times out (exit code `124`) |
| `--env VAR` | *(none)* | Repeatable; validates `VAR` against `^[A-Za-z_][A-Za-z0-9_]*$` and passes `--env VAR` so secret values stay in the environment instead of process `argv` |

### Two invocation shapes (no shared daemon)

There is deliberately no `cloakai serve` and no shared gateway daemon:

- **`agents` / `prompt` (ephemeral):** passes `--rm -i` and executes `run-cmd <agent entrypoints.run> "<prompt>"`. Container is removed on exit.
- **`mcp` (disposable stdio):** passes `--rm -i` and executes `mcp`, serving MCP over stdio until stdin closes. Every client spawns its own isolated container.

Every container carries labels `cloakai.call=1`, `cloakai.started=<epoch>`, and `cloakai.instance=<name>` for `cloakai status` and orphan reaping via `scripts/cloakai-reap.py`.

The CLI holds no isolation policy: every flag comes from `dist/agents.json`, generated from each plugin's `agent.json`, and the CLI never mounts a host directory.

## Source plugins and compiler

### Bundled plugins

| Plugin | Image | Upstream (`agent.json`) | Skills | MCP server key | Network |
| --- | --- | --- | --- | --- | --- |
| `plugins/dev/` | `cloakai/dev:latest` | `opencode` / `big-pickle` @ `https://opencode.ai/zen/v1` | `code-review`, `release-notes` | `agents` (`stdio` `docker run --rm -i cloakai/dev:latest mcp`) | `null` (default bridge) |
| `plugins/big-pickle/` | `cloakai/big-pickle:latest` | `opencode` / `big-pickle` @ `https://opencode.ai/zen/v1` | *(none)* | `big-pickle` (`stdio` `docker run --rm -i cloakai/big-pickle:latest mcp`) | `null` (default bridge) |

Both plugins currently declare `env: {}` and `network: null`, targeting the unauthenticated `opencode/big-pickle` model on `https://opencode.ai/zen/v1`. No host credential is required for `big-pickle`.

For authenticated providers behind `docker-agent` or `opencode`, pass credentials via `--env VAR` (or `-e VAR` with `docker run`) rather than embedding them in files:

| Container mode | Runtime | Credential variables (when using an OpenAI-compatible provider) |
| --- | --- | --- |
| `run-cmd` | `opencode` | `OPENAI_API_KEY` (and `OPENCODE_CONFIG_CONTENT` / `OPENCODE_API_KEY` as needed) |
| `mcp` / `mcp-http` | `docker-agent` | `OPENAI_API_KEY` (`agent.yaml` declares `provider: openai`) |

### The four compiler rules and six targets

`compiler/cloakai_compiler/` (Python stdlib only) validates against the vendored schemas in `schemas/` (never fetched at runtime), copies Rule 1 outputs byte-for-byte, applies Rules 2–4 via `clients.py` and `strategies.py`, and also emits cloakai's own runtime artifacts (`dist/<plugin>/agent.yaml`, `dist/<plugin>/instructions.md`, and merged `dist/agents.json`):

| Rule | Target ID (`clients.py`) | Kind / Strategy | Output path | Notes |
| --- | --- | --- | --- | --- |
| 1 | *(conformant root)* | copy | `dist/<plugin>/{plugin.json,mcp.json,skills/}` | Byte-identical to source |
| 2 | `vscode` | `namespace` | `dist/<plugin>/com.github.copilot/` | Skills + agent markdown inside namespace |
| 2 | `openhands` | `namespace` | `dist/<plugin>/dev.openhands/` | Skills + agent markdown inside namespace |
| 3 | `antigravity` | `tree:antigravity` | `dist/<plugin>/google.antigravity/` | Closed 3-key `plugin.json`, `mcp_config.json` (`serverUrl` for remote), agent frontmatter mapped from `agent.json` |
| 3 | `claude-code` | `tree:claude-code` | `dist/<plugin>/.claude-plugin/` | Manifest at `.claude-plugin/plugin.json` plus `.mcp.json` |
| 4 | `opencode` | `config:opencode` | `clients/opencode.json` | Uses `mcp` key, `type: "local"` with `command` argv array for stdio (`type: "remote"` for HTTP, never `sse`), plus `agent` metadata |
| 4 | `gemini-cli` | `config:gemini-cli` | `clients/mcp_config.json` | Same structure as `mcp.json`, rewriting remote `url` to `serverUrl` |

Note: `clients/` holds a single file per config-only target (`clients/opencode.json`, `clients/mcp_config.json`), so when compiling multiple plugins (`plugins/big-pickle` then `plugins/dev`), the last compiled plugin wins in `clients/`.

### Compiler CLI flags

```bash
PYTHONPATH=compiler python3 -m cloakai_compiler [PLUGIN ...] \
  [--out dist] [--clients-out clients] [--keep] [--quiet] [--check]
```

- `--check` compiles into a temporary directory and reports any drift in `dist/` or `clients/` without modifying the working tree (exits `1` on drift).
- `--keep` skips cleaning `--out` and `--clients-out` before writing.
- Determinism is enforced by sorted iteration, stable key ordering, LF newlines, no timestamps, and no absolute host paths.
- Validation (`validate.py`) fails loudly on invalid plugin names, `$schema` version mismatch between `plugin.json` and `mcp.json`, non-kebab-case or mismatched skill names, symlinks or `..` path traversal, reserved env keys (`PLUGIN_ROOT`, `PLUGIN_DATA`), headers in package `mcp.json`, malformed remote URLs (must be `http`/`https` with hostname, no fragment, no userinfo), and unsupported nested YAML frontmatter (flat scalars plus `>`/`|` block scalars are accepted).

### Direct image usage (no gateway)

An image speaks MCP over stdio directly with no background service required:

```bash
docker run --rm -i cloakai/dev:latest mcp
opencode mcp add cloakai -- docker run --rm -i cloakai/dev:latest mcp
agy mcp add cloakai -- docker run --rm -i cloakai/dev:latest mcp
```

For authenticated providers without writing keys to disk:

```bash
bash -c 'export OPENAI_API_KEY="$(...)"; exec docker run -i --rm \
  -e OPENAI_API_KEY cloakai/dev:latest mcp'
```

## Container isolation and runtime

```text
                host
   ┌────────────────────────────────────────────────┐
   │  cloakai agents / prompt / mcp                 │
   │        │                                       │
   │        ▼                                       │
   │  ┌──────────────┐   docker run --rm -i         │
   │  │ agent        │──────────────────────────┐   │
   │  │ --read-only  │                          │   │
   │  │ 4 tmpfs      │   default bridge         │   │
   │  │ cap-drop=ALL │   (unless agent.json     │   │
   │  │ no-new-privs │    declares "network")   │   │
   │  │ no socket    │──────────────────────────┘   │
   │  │ no mounts    │      destroyed on exit       │
   │  └──────────────┘                              │
   └────────────────────────────────────────────────┘
                            │
                            ▼
                 https://opencode.ai/zen/v1
                 (or declared upstream)
```

`agents/isolation-flags` is the versioned flag file shared by `scripts/run.sh`, `scripts/isolation-tests.sh`, and checked against `plugins/*/io.github.warpcode.cloakai/agent.json` and `dist/agents.json` by `scripts/check-isolation-parity.sh`:

| Control | Flag(s) | Status |
| --- | --- | --- |
| Read-only root filesystem | `--read-only` | Enforced |
| Ephemeral scratch space | `--tmpfs /tmp`, `/root/.local`, `/root/.config`, `/root/.cache` | Enforced |
| Capabilities dropped | `--cap-drop=ALL` (`CapEff=0`) | Enforced |
| Privilege escalation blocked | `--security-opt no-new-privileges` | Enforced |
| Resource limits | `--pids-limit=1024`, `--memory=4g`, `--cpus=2` | Enforced |
| Docker socket | absent | Never mounted |
| Host workspace | absent by default | Opt-in only (`scripts/run.sh --workspace PATH`) |
| Network egress | **not isolated by default** | Default bridge unless `agent.json` sets `"network"` |

The former agent-facing gateway and managed `internal`/`egress` Compose proxy stack were removed (see historical measurements in [docs/gateway-verification.md](docs/gateway-verification.md) and [docs/phase-2.md](docs/phase-2.md)). Today, `scripts/run.sh` still checks for `CLOAKAI_NETWORK` (default `cloakai-internal`) and refuses to fall back to the default bridge if missing; `bin/cloakai` attaches `--network` only when `agent.json` declares one (neither `dev` nor `big-pickle` does today).

### Agent image details

See [agents/README.md](agents/README.md) for full details on `dev.Dockerfile`, `big-pickle.Dockerfile`, `cloakai-entrypoint.sh`, `cloakai-healthcheck.sh`, and `isolation-flags`.

### What is not automatic

- **No scheduler, queue, or concurrency cap.** Nothing limits how many agent containers run concurrently.
- **`scripts/cloakai-reap.py`** provides age-based orphan reaping for `cloakai.call=1` containers (`--once`, `--interval`, `--max-lifetime`, `--dry-run`, `--json`, `--instance`, `--print-instance-id`) for abnormal exits (Ctrl-C, OOM, killed client). Normal CLI exits already pass `--rm`.

## Local and Colab inference stacks

Beyond the portable agent plugins, this repository hosts three inference deployments and host thermal tooling.

### 1. `llama-server` (Vulkan) + LiteLLM native reasoning proxy

- Files: [Dockerfile](Dockerfile), [docker-compose.yml](docker-compose.yml), [models.ini](models.ini), [infra/llama-server/entrypoint.sh](infra/llama-server/entrypoint.sh), [infra/llama-server/make_litellm_config.py](infra/llama-server/make_litellm_config.py)
- Docs: [infra/llama-server/README.md](infra/llama-server/README.md)
- Exposes LiteLLM on `8080:8080` (`http://localhost:8080/v1`, health `/health/liveliness`); `llama-server` router runs internally on `127.0.0.1:8081` (bound `0.0.0.0:8081` inside the container, `--no-webui`, `--models-max ${MODELS_MAX:-1}`).
- Serves **15** backend sections from `models.ini` through role aliases (`chat`, `fim`, `code`, `code-fast`, `reason`, `reason-fast`, `utility`, `reason-low`, `vision`, `ocr`, `decision`, `embed`, `rerank`, `asr`, `asr-ab-test`) with native OpenAI `reasoning_effort` support (`none`/`low`/`medium`/`high` on reasoning seats; `low`/`high` on `code`). Multiple roles targeting the same backend (e.g. `reason-fast` and `utility` → `lfm3-1.7b`) share one resident model without swapping.
- Passes `/dev/dri` (RADV APU Vulkan stabilisers: `radv_enable_unified_heap_on_apu=true`, `GGML_VK_FORCE_MAX_ALLOCATION_SIZE=3221225472`, `GGML_VK_MAX_NODES_PER_SUBMIT=1`), mounts `./models.ini:/app/models.ini:ro` and `${HOME}/.cache/llama.cpp:/models`. Default `LITELLM_MASTER_KEY` is `sk-cloak-local` (override for non-local exposure).

### 2. Janas-LLM (`qwen4-35b-a3b` CPU streaming)

- Files: [infra/janas/Dockerfile](infra/janas/Dockerfile), [infra/janas/docker-compose.yml](infra/janas/docker-compose.yml), [infra/janas/entrypoint.sh](infra/janas/entrypoint.sh), [infra/janas/seccomp-io-uring.json](infra/janas/seccomp-io-uring.json)
- Docs: [infra/janas/README.md](infra/janas/README.md)
- Runs [Janas-LLM](https://github.com/prabanta-dev/janas) `v2026.12.16` on `ubuntu:26.04` (Mesa `26.2.4`, `io_uring` enabled via custom seccomp profile) with CPU-only default (`JANAS_GPU=0`), `O_DIRECT` expert streaming from a host NVMe bind mount (`${HOME}/.local/share/janas/models:/models`), disk prompt caching (`${HOME}/.cache/janas:/cache`, `JANAS_KEEP_DISK_DAY=4`), and capped LRU expert cache (`JANAS_CACHE_GIB=3.0`, `JANAS_KV=k8v4`, `JANAS_CTX=32768`, `JANAS_MEM_LIMIT=8g`).
- Bound to loopback `127.0.0.1:${JANAS_HOST_PORT:-8081}:8080` so it does not collide with `cloakai-llama` on `8080`.

### 3. Host thermal guard (`run.sh`) and monitor (`temps.sh`)

- **[run.sh](run.sh)** is a host-side wrapper for the AMD Ryzen 5 5600H / Radeon Vega 7 rig (requires `docker`, `/dev/dri`, and `sudo` for sysfs writes). It exports the Mesa/RADV Vulkan env vars (`radv_enable_unified_heap_on_apu=true`, `GGML_VK_FORCE_MAX_ALLOCATION_SIZE=3221225472`, `GGML_VK_MAX_NODES_PER_SUBMIT=1`), then applies five safeguards before starting `docker compose -f infra/janas/docker-compose.yml up --build "$@"` (`llama-modes` is currently commented out on line 167):
  1. Disables CPU boost (`cpufreq/boost = 0`) to cap the 5600H at 3.3 GHz base clock.
  2. Sets `amd-pstate-epp` `energy_performance_preference`, preferring `balance_performance` → `balance_power` → `power`.
  3. Sets ACPI `platform_profile` to `balanced` (fallback: `asus-nb-wmi/throttle_thermal_policy = 0`).
  4. Attempts to cap Vega 7 OverDrive `SCLK` via `pp_od_clk_voltage` (`manual` → `s 0 200` → `s 1 1500` → `c` → `auto`).
  5. Raises `/sys/module/amdgpu/parameters/timeout_period` from `0` (~2s default) to `30`s so deep-KV compute-ring prefills do not trigger `device lost` resets.
  - Exports `RENDER_GID` from `/dev/dri/renderD128` (fallback `107`).
  - Note: `trap restore_settings EXIT` is currently commented out (line 88), so settings stay applied after exit unless restored manually or re-enabled.
- **[temps.sh](temps.sh)** prints a one-line thermal snapshot from `/sys/class/hwmon/hwmon4/temp1_input` (CPU), `hwmon7/temp1_input` (GPU), `hwmon5/fan1_input` (fan RPM), and `asus-nb-wmi/throttle_thermal_policy` (`0`=Balanced, `1`=Performance, `2`=Silent).

### 4. Google Colab Qwen4-35B-A3B runner

- Files: [infra/colab-qwen4/deploy_qwen4.py](infra/colab-qwen4/deploy_qwen4.py), [infra/colab-qwen4/qwen4_colab.ipynb](infra/colab-qwen4/qwen4_colab.ipynb), [infra/colab-qwen4/test_deploy_qwen4.py](infra/colab-qwen4/test_deploy_qwen4.py)
- Docs: [infra/colab-qwen4/README.md](infra/colab-qwen4/README.md)
- Self-healing 6-rule keeper using `google-colab-cli` + OpenSSH port forwarding + a local `ActivityProxy` (default `--local-port 8080`; pass `--local-port 8082` to avoid colliding with `cloakai-llama`). Destroys the VM after `--idle-minutes` (default `60`) with no `POST` inference and wakes automatically on the next `POST`. Includes `/monitor` (`/_dashboard`), `/_status`, and `/metrics`.

### Host port map summary

| Stack | Default host bind | Internal port |
| --- | --- | --- |
| `cloakai-llama` (LiteLLM proxy) | `0.0.0.0:8080` | `8080` (`llama-server` router internal on `8081`) |
| `cloakai-janas` (Janas-LLM) | `127.0.0.1:8081` | `8080` |
| `deploy_qwen4.py` (Colab ActivityProxy) | `127.0.0.1:8080` *(example uses `8082`)* | remote Colab `18080` |

## Scripts reference

| Script | Purpose | Requires Docker / network |
| --- | --- | --- |
| `scripts/compile.sh` | Compile all `plugins/*` (or specified plugin dirs) into `dist/` and `clients/` | No |
| `scripts/install.sh` | Install/print instructions for `antigravity`, `opencode`, `vscode`, `openhands`, `claude-code` (`--dry-run`, `--only=<target>`, `PLUGIN=<name>`) | No |
| `scripts/build.sh` | Compile, then build `agents/dev.Dockerfile` (`IMAGE`, `PLUGIN`) | Yes |
| `scripts/run.sh` | Run an agent image under `agents/isolation-flags` with opt-in `--workspace [PATH]` (or `CLOAKAI_PROJECT`), requiring `CLOAKAI_NETWORK` (default `cloakai-internal`) | Yes |
| `scripts/test.sh` | Full test runner: live CLI e2e, direct-use probe, live `big-pickle` prompts, CLI & compiler unit tests, isolation parity, determinism, reaper, output conformance, live client checks, isolation suite, OpenHands conformance (`SKIP_ISOLATION=1`, `SKIP_CONFORMANCE=1`) | Yes (for live layers) |
| `scripts/check-isolation-parity.sh` / `.py` | Compare `plugins/*/io.github.warpcode.cloakai/agent.json`, `dist/agents.json`, and `agents/isolation-flags` | No |
| `scripts/check-direct-use.sh` | Run `tests.direct_use` inside `cloakai/probe:latest` (`tests/probe.Dockerfile`) to confirm stdio MCP without a gateway | Yes |
| `scripts/isolation-tests.sh` | Run container isolation assertions (socket absence, egress, opt-in network/peer, default no-mount + control, read-only rootfs, `CapEff=0`, live model call, no baked creds, compose `mem_limit` OOM test) | Yes |
| `scripts/conformance.sh` | Run pinned OpenHands (`infra/conformance/`, `openhands-ai==1.11.0`, `openhands-sdk==1.34.0`) strict skill loader against `dist/$PLUGIN` (`CLOAKAI_MCP_URL` optional for live HTTP `tools/list`) | Yes |
| `scripts/cloakai-reap.py` | Age-based reaper for `cloakai.call=1` containers (`--once`, `--interval`, `--max-lifetime`, `--dry-run`, `--json`, `--instance`, `--print-instance-id`) | Yes (except `--print-instance-id`) |
| `scripts/test_reaper.py` | Live integration tests for `scripts/cloakai-reap.py` (spares live/unlabelled/unknown-age, reaps hung, `--dry-run`, `--json`) | Yes |
| `scripts/test_run_workspace.sh` | Regression test verifying `scripts/run.sh --workspace .` resolves relative paths against caller `$PWD` | No (ignores Docker failure) |
| `scripts/measure_coldstart.py` | Benchmark `bash`, `docker run --rm`, `create`, `start`, warm pool, and `exec`; writes `docs/gateway-coldstart.json` | Yes |

## Repository layout

```text
bin/cloakai                         CLI launcher symlink-safe wrapper (adds repo root to PYTHONPATH)
cli/                                `cloakai` CLI (agents | prompt | mcp | show | status/ps | doctor)
├── main.py                         argparse entrypoint & subcommands
├── registry.py                     catalogue loader, env substitution, docker argv builder, probes
└── tests/test_cli.py               47 offline unit tests

plugins/                            SOURCE plugins — edit here
├── dev/                            code-review & release-notes skills, cloakai/dev:latest
└── big-pickle/                     free model assistant, cloakai/big-pickle:latest

compiler/cloakai_compiler/          deterministic Python compiler (stdlib only)
├── __main__.py                     CLI (--out, --clients-out, --keep, --quiet, --check)
├── clients.py                      6 target definitions (Rules 2–4)
├── strategies.py                   tree:antigravity, tree:claude-code, config:opencode, config:gemini-cli
├── context.py                      per-target emission context
├── compile.py                      Rule 1, Rule 2, runtime agent.yaml/instructions.md, dist/agents.json
├── validate.py                     strict manifest, MCP, URL, frontmatter, and path-traversal checks
└── tests/test_compiler.py          77 offline unit tests

agents/                             agent container images, entrypoint, healthcheck, isolation flags
├── dev.Dockerfile
├── big-pickle.Dockerfile
├── cloakai-entrypoint.sh           run-cmd | mcp | mcp-http | shell
├── cloakai-healthcheck.sh          HTTP MCP initialize probe
├── isolation-flags                 canonical isolation flag list
└── README.md

schemas/                            5 vendored JSON Schemas (never fetched at runtime)
dist/                               GENERATED plugin trees + agents.json (committed; see #16)
clients/                            GENERATED opencode.json and mcp_config.json (committed)
scripts/                            compile, install, build, run, test, parity, reaper, conformance
tests/                              live Docker/MCP probe tests (cli_end_to_end.py, direct_use.py, probe.Dockerfile)

Dockerfile                          llama-server (Vulkan) + LiteLLM image
docker-compose.yml                  cloakai-llama stack (:8080)
models.ini                          global [*] defaults + 15 backend model definitions
run.sh                              host thermal guard + Janas-LLM Compose launcher
temps.sh                            Ryzen/Vega/Asus hwmon thermal reader

infra/
├── llama-server/                   entrypoint.sh, make_litellm_config.py, README.md
├── janas/                          Dockerfile, docker-compose.yml, entrypoint.sh, seccomp-io-uring.json, README.md
├── colab-qwen4/                    deploy_qwen4.py, qwen4_colab.ipynb, test_deploy_qwen4.py (12 tests), README.md
└── conformance/                    pinned OpenHands Dockerfile & check_openhands.py

docs/
├── verification/phase-0.md         Phase 0 empirical verification (+ probes/)
├── phase-1.md .. phase-3.md        historical phase records
├── gateway-verification.md         historical gateway measurements (+ gateway-coldstart.json)
└── gateway-coldstart.json          raw cold-start benchmark data
```

## Testing and verification

### Offline checks (no Docker, no GPU, no external network)

```bash
# Compiler unit tests (77 tests)
PYTHONPATH=compiler python3 -m unittest discover -s compiler/tests -v

# CLI unit tests (47 tests)
python3 -m unittest discover -s cli/tests -t . -v

# Colab Qwen4 keeper unit tests (12 tests)
python3 -m unittest discover -s infra/colab-qwen4 -p "test_*.py" -v

# Isolation flag parity (agent.json <-> agents/isolation-flags <-> dist/agents.json)
./scripts/check-isolation-parity.sh

# Drift check (verifies dist/ and clients/ match plugins/ without modifying them)
PYTHONPATH=compiler python3 -m cloakai_compiler plugins/* --check

# Colab script syntax check
python3 -m py_compile infra/colab-qwen4/deploy_qwen4.py infra/colab-qwen4/test_deploy_qwen4.py
```

### Full suite (requires Docker, built images, and network for live checks)

```bash
./scripts/test.sh
# Optional flags: SKIP_ISOLATION=1 SKIP_CONFORMANCE=1 IMAGE=cloakai/dev PLUGIN=dev

# Regression test for relative --workspace resolution (needs cloakai-internal network)
./scripts/test_run_workspace.sh
```

Note on client coverage: OpenHands conformance runs headlessly in `infra/conformance/` (pinned `openhands-ai==1.11.0`, `openhands-sdk==1.34.0`). VS Code cannot be run headlessly because its chat plugin subsystem requires an authenticated Copilot session; it is covered by static bundle analysis in [docs/verification/phase-0.md](docs/verification/phase-0.md) Check 2.

## Documentation index

- [agents/README.md](agents/README.md) — agent Dockerfiles, entrypoint modes, healthcheck, isolation flags, cleanup
- [infra/llama-server/README.md](infra/llama-server/README.md) — `llama-server` Vulkan + LiteLLM proxy, `models.ini` catalog, reasoning effort, env vars
- [infra/janas/README.md](infra/janas/README.md) — Janas-LLM container, model/memory tuning, `O_DIRECT`, benchmarks, GPU testing
- [infra/colab-qwen4/README.md](infra/colab-qwen4/README.md) — Colab Qwen4-35B-A3B 6-rule keeper, `ActivityProxy`, dashboard, CLI flags, benchmarks
- [docs/verification/phase-0.md](docs/verification/phase-0.md) — historical Phase 0 empirical checks (with [docs/verification/probes/](docs/verification/probes/))
- [docs/phase-1.md](docs/phase-1.md), [docs/phase-2.md](docs/phase-2.md), [docs/phase-3.md](docs/phase-3.md) — historical phase records
- [docs/gateway-verification.md](docs/gateway-verification.md) — historical gateway verification & cold-start measurements ([docs/gateway-coldstart.json](docs/gateway-coldstart.json))

## Known code/config discrepancies

The following issues exist in source/config files as of this audit (not modified during docs-only work):

1. **`decision` alias backend mismatch:** `models.ini` and commit `c5f26b0` state the `decision` role was swapped to `[d1-2b]`, but `infra/llama-server/make_litellm_config.py` line 138 still maps `"decision"` to `"backend": "kev-4b"` (`hosted_vllm/kev-4b`), leaving `[d1-2b]` exposed only via unmapped passthrough as `openai/d1-2b`.
2. **Router port comment drift:** `infra/llama-server/entrypoint.sh` runs `llama-server` on internal port `8081`, while a comment in root `Dockerfile` references `8082` (and root `Dockerfile` / `docker-compose.yml` comments still describe the older six-rung `-fast/-low/-medium/-high/-vhigh/-max` alias ladder).
3. **`run.sh` thermal restore disabled:** `trap restore_settings EXIT` is commented out at `run.sh:88`, so sysfs changes persist after exit; `run.sh:169` launches `infra/janas/docker-compose.yml` while `llama-modes` is commented out at `run.sh:167`.
4. **`infra/janas/Dockerfile` header comments:** lines 6 and 12 still mention `--cache 1.5` and `qwen4-35b-a3b-iq1m`, while `ENV`, `entrypoint.sh`, and `docker-compose.yml` default to `qwen4-35b-a3b` and `3.0` GiB.
5. **`scripts/run.sh` entrypoint mode mismatch:** line 148 invokes `$IMAGE run "$@"`, whereas `agents/cloakai-entrypoint.sh` dispatches `{run-cmd|mcp|mcp-http|shell}` (so `run` prints usage and exits `2`). `scripts/run.sh` also still requires `CLOAKAI_NETWORK` (default `cloakai-internal`).
6. **`agents/cloakai-entrypoint.sh` hardcoded `-a dev`:** lines 40 and 52 hardcode `-a dev` for `mcp` and `mcp-http`, which conflicts with `plugins/big-pickle/io.github.warpcode.cloakai/agent.json` (`-a big-pickle`).
7. **`scripts/build.sh` hardcoded Dockerfile:** line 21 always builds `agents/dev.Dockerfile`, even when `PLUGIN=big-pickle`.
8. **`scripts/install.sh` omits `gemini-cli`:** `--help` reads all 6 target IDs from `clients.py`, but there is no `if wants gemini-cli;` block to print/install `clients/mcp_config.json`.
9. **`tests/direct_use.py`:** imports `sys` twice, omits `import subprocess` (referenced in `_cleanup()`), and never calls `_cleanup()`.
10. **`scripts/isolation-tests.sh`:** line 158 uses `os.environ` without importing `os` (silenced to `""` by `2>/dev/null`), and line 45 appends `--network $NETWORK` inside the `while` loop once per non-comment line in `agents/isolation-flags` rather than once.
11. **`scripts/measure_coldstart.py`:** line 47 checks for a `NETWORK_PLACEHOLDER` token that is no longer present in `agents/isolation-flags`.
12. **`clients/` multi-plugin overwrite:** compiling both `plugins/big-pickle` and `plugins/dev` writes the same `clients/opencode.json` and `clients/mcp_config.json` paths, so the last plugin (`dev`) overwrites earlier entries.
13. **`infra/colab-qwen4/qwen4_colab.ipynb`:** Cell 0 markdown cites `~11.1 GiB VRAM` and `6 s load` (earlier measurement), whereas `infra/colab-qwen4/README.md` records `12.8–12.9 / 15.0 GiB` VRAM and `5.4 s` load for `iq2-xxs` with 128k unified KV and 4 slots.

## Known debt

### Move `dist/` from committed to CI-generated (#16)

`dist/` (and `clients/`) are deliberately committed so a fresh clone is immediately installable with no build step:

```bash
git clone https://github.com/warpcode/cloakai
agy plugin install ./dist/dev/google.antigravity
```

This matches local-directory install flows for VS Code (`chat.pluginLocations`), OpenHands, and `agy`, at the cost of generated diffs and potential drift if `scripts/compile.sh` is skipped. See `.gitignore` for the `!dist/` negation rule.

**Exit conditions to move generation to CI:**
- Compiler unit tests cover all four rules and lint checks (currently 77 tests pass).
- The `agy` frontmatter schema is confirmed and vendored (currently transcribed in `schemas/antigravity-agent-frontmatter.json`).
- A CI job publishes generated plugin trees to a fetchable artifact (release asset, container image, or branch).
- Install instructions target the published artifact rather than the working tree.

Issues: [#11 epic](https://github.com/warpcode/cloakai/issues/11) ·
[#12 Phase 0](https://github.com/warpcode/cloakai/issues/12) ·
[#13 Phase 1](https://github.com/warpcode/cloakai/issues/13) ·
[#14 Phase 2](https://github.com/warpcode/cloakai/issues/14) ·
[#15 Phase 3](https://github.com/warpcode/cloakai/issues/15) ·
[#16 Move dist/ to CI](https://github.com/warpcode/cloakai/issues/16)
