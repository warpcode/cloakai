# agents/

Container definitions that wrap compiled plugins from [`../dist/`](../dist/) (never directly from [`../plugins/`](../plugins/), so container images and locally installed plugins stay identical).

## Layout

```text
agents/
├── dev.Dockerfile              cloakai/dev:latest (code-review & release-notes skills)
├── big-pickle.Dockerfile       cloakai/big-pickle:latest (free model assistant, adds Python/Node)
├── cloakai-entrypoint.sh       run-cmd | mcp | mcp-http | shell
├── cloakai-healthcheck.sh      HTTP MCP initialize probe (for mcp-http)
└── isolation-flags             canonical isolation flags shared across scripts and tests
```

## Images

Both Dockerfiles share the same base structure: copy `/docker-agent` statically from `docker/docker-agent:latest` onto `debian:bookworm-slim` (glibc is required because the `opencode` installer produces a glibc binary), install `opencode` and move it from `/root/.opencode/bin/opencode` to `/usr/local/bin/opencode` (removing `/root/.opencode` because `opencode` writes `.gitignore` into its install dir and fails under `--read-only`), set XDG env vars plus `OPENCODE_DISABLE_AUTOUPDATE=1` and `OPENCODE_DISABLE_MODELS_FETCH=1`, copy `dist/${PLUGIN}` to `/agent`, and set `ENTRYPOINT ["/usr/local/bin/cloakai-entrypoint"]`.

| Dockerfile | Default `ARG PLUGIN` | Extra packages | Healthcheck script | `WORKDIR` |
| --- | --- | --- | --- | --- |
| `dev.Dockerfile` | `dev` | `bash`, `ca-certificates`, `curl`, `git`, `ripgrep`, `procps` | Yes (`/usr/local/bin/cloakai-healthcheck`) | `/workspace` |
| `big-pickle.Dockerfile` | `big-pickle` | `ca-certificates`, `curl`, `git`, `ripgrep`, `python3`, `nodejs`, `npm` | No | `/agent` |

Build commands:

```bash
# dev image (compiles first)
./scripts/build.sh

# custom plugin using dev.Dockerfile
PLUGIN=custom IMAGE=cloakai/custom ./scripts/build.sh

# big-pickle image (scripts/build.sh hardcodes agents/dev.Dockerfile today)
./scripts/compile.sh --quiet
docker build -f agents/big-pickle.Dockerfile -t cloakai/big-pickle:latest .
```

## Entrypoint modes (`cloakai-entrypoint.sh`)

| Mode | Command executed | Notes |
| --- | --- | --- |
| `run-cmd <cmd...>` | `exec "$@"` | Used by `cloakai agents` / `cloakai prompt`; executes the command from `agent.json` verbatim |
| `mcp` | `exec docker-agent serve mcp /agent/agent.yaml -a dev` | **Stdio** MCP server (writes zero startup noise to stdout); used by `cloakai mcp` and client `mcp.json` configs |
| `mcp-http` | `exec docker-agent serve mcp /agent/agent.yaml -a dev --http --listen 0.0.0.0:8081 --insecure-no-auth` | Networked HTTP MCP server for internal-only networks; never publish its port |
| `shell [args...]` | `exec /bin/bash "$@"` | Interactive shell for debugging |

Two current discrepancies in `cloakai-entrypoint.sh`:
- Lines 40 and 52 hardcode `-a dev` for `mcp` and `mcp-http`, whereas `plugins/big-pickle/io.github.warpcode.cloakai/agent.json` declares `-a big-pickle`.
- Defaulting an empty mode arg to `run` falls into the `*)` usage arm (exit `2`); `scripts/run.sh:148` still passes `run` instead of `run-cmd`.

Note: root [`../docker-compose.yml`](../docker-compose.yml) runs `cloakai-llama` (`llama-server` + LiteLLM), not an agent container.

## Healthcheck (`cloakai-healthcheck.sh`)

Used for `mcp-http` services (not `run-cmd` one-shots or stdio `mcp`): sends a streamable-HTTP JSON-RPC `initialize` `POST` to `http://127.0.0.1:${CLOAKAI_MCP_PORT:-8081}/mcp` with an 8s timeout and checks for `"serverInfo"` in the SSE-framed response.

## `isolation-flags`

A comment-annotated shell word list read by `scripts/run.sh`, `scripts/isolation-tests.sh`, and verified against `plugins/*/io.github.warpcode.cloakai/agent.json` and `dist/agents.json` by `scripts/check-isolation-parity.sh`:

```text
--read-only
--tmpfs /tmp
--tmpfs /root/.local
--tmpfs /root/.config
--tmpfs /root/.cache
--cap-drop=ALL
--security-opt no-new-privileges
--pids-limit=1024
--memory=4g
--cpus=2
```

- All four `--tmpfs` mounts are required under `--read-only` (see [`../docs/verification/phase-0.md`](../docs/verification/phase-0.md) Check 3).
- `--network` is intentionally omitted: there is no cloakai-managed default network. An agent attaches to a network only if its `agent.json` declares `"network"` (neither `dev` nor `big-pickle` does today).
- `--privileged` and `/var/run/docker.sock` are deliberately absent and rejected by `scripts/check-isolation-parity.sh`.

## Cleaning up containers

Both `cloakai agents`/`prompt` and `cloakai mcp` pass `--rm` and label containers with:
- `cloakai.call=1`
- `cloakai.started=<epoch>`
- `cloakai.instance=<agent-name>`

For abnormal exits (Ctrl-C, test timeouts, killed clients):

```bash
# List active or leftover agent containers
cloakai status
docker ps -a --filter "label=cloakai.call=1"

# Dry-run or run age-based reaper (default --max-lifetime 900s)
python3 scripts/cloakai-reap.py --once --dry-run
python3 scripts/cloakai-reap.py --once

# Force-remove all labeled containers
docker ps -aq --filter "label=cloakai.call=1" | xargs -r docker rm -f
```
