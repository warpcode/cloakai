# Janas-LLM (`qwen4-35b-a3b` Q4_K_M)

Standalone Docker stack for running **Qwen4-35B-A3B** via [Janas-LLM](https://github.com/prabanta-dev/janas) (`v2026.12.16`) on Linux (`ubuntu:26.04`, Mesa `26.2.4`, multi-arch `amd64` → `x86_64` / `arm64` → `aarch64`, `io_uring` enabled via [seccomp-io-uring.json](seccomp-io-uring.json)) using a capped expert LRU cache (`--cache 3.0`), 4-bit value KV cache (`--kv k8v4`), single 32k context slot (`--ctx 32768 --parallel 1`), and NVMe `O_DIRECT` expert streaming.

> **Note:** Header comments in [`Dockerfile`](Dockerfile) (lines 6 and 12) still mention `--cache 1.5` and `qwen4-35b-a3b-iq1m`; the actual defaults in `Dockerfile` `ENV`, `entrypoint.sh`, and `docker-compose.yml` are `qwen4-35b-a3b` (`Q4_K_M`, `gq4km.jns`), `JANAS_CACHE_GIB=3.0`, `JANAS_CTX=32768`, `JANAS_PARALLEL=1`, and `JANAS_MEM_LIMIT=8g`.

## Why Janas catalog builds instead of the LookAtMyQuant 3.5 GB split?

The YouTube breakdown ([`IkCeyjlgGSM`](https://www.youtube.com/watch?v=IkCeyjlgGSM)) covers two separate runtimes:

- **LookAtMyQuant's 3.5 GB mobile split** (`shinmegamiboson/Qwen4-35B-A3B-LookAtMyQuant-3.5-10.6GB`, superseded by `3.5-17.1GB`):
  - **3.5 GB is peak RAM, not disk size** — the checkpoint is still **18.6–19.9 GB on disk** with cold experts streamed from flash storage.
  - The `lamq` runtime supports only **Apple Silicon (MLX)** and **NVIDIA CUDA** (no x86_64 CPU or AMD GPU backend).
  - Janas's `lamq2jns` converter explicitly rejects `-split` packs (`format "qwen4-packed-1-split"`).
- **Janas-LLM catalog builds (`qwen4-35b-a3b` Q4_K_M default, or `qwen4-35b-a3b-iq1m` UD-IQ1_M for strict ~3.5–4.5 GB RAM):**
  - `qwen4-35b-a3b` (`Q4_K_M`, 33.8 GB on disk) is the active default for highest Qwen4 fidelity (~5.5–6.5 GB RAM target, `mem_limit: 8g`).
  - `qwen4-35b-a3b-iq1m` (`UD-IQ1_M`, 22.36 GB on disk, ~10.8 GB if held whole in RAM; n-gram table always kept on disk) reaches a ~3.5–4.5 GB RAM budget natively on x86_64 CPU with `--cache 1.5 --kv k8v4` and `O_DIRECT` NVMe streaming.

## Quick start

```sh
# 1. Build the image (downloads and SHA-256-verifies Janas release + diag archives)
docker compose -f infra/janas/docker-compose.yml build

# 2. (Optional) Pre-download the ~33.8 GB Q4_K_M model into ~/.local/share/janas/models
mkdir -p "${HOME}/.local/share/janas/models" "${HOME}/.cache/janas"
docker compose -f infra/janas/docker-compose.yml run --rm janas \
  janas-get qwen4-35b-a3b --jns --dir /models

# 3. Start the server directly (auto-downloads if step 2 was skipped)
docker compose -f infra/janas/docker-compose.yml up -d

# Or launch via the root host thermal-guard wrapper (sets CPU/iGPU/timeout rails first)
./run.sh -d
./temps.sh
```

The container runs as non-root user `janas` (UID/GID `1000` by default) with a Docker `HEALTHCHECK` against `GET http://127.0.0.1:${JANAS_PORT}/health` (`--interval=30s --timeout=5s --start-period=180s --retries=3`).

### Pass-through CLI commands

[`entrypoint.sh`](entrypoint.sh) unsets wrapper-only `JANAS_*` variables and execs any of these directly when passed as the first argument:
`janas-server`, `janas-get`, `janas-chat`, `janas-bench`, `janas-mcp`, `janas-gpu-check`, `jns_check`, `gguf2jns`, `lamq2jns`, `bash`, `sh`, `id`.

### Endpoints

Bound to `127.0.0.1:${JANAS_HOST_PORT:-8081}` by default (to avoid colliding with `cloakai-llama` on `8080`):

- OpenAI-compatible API: `http://127.0.0.1:8081/v1/chat/completions`
- Models list: `http://127.0.0.1:8081/v1/models`
- Healthcheck: `http://127.0.0.1:8081/health`
- Engine monitor (Prometheus `/metrics` + live UI): `http://127.0.0.1:8081/monitor`
- Built-in web chat UI: `http://127.0.0.1:8081/test`

Browser pages and Thunderbird/Firefox extensions (such as ThunderAI) send an `Origin` header and are rejected with `403 origin_not_allowed` unless allowlisted via `JANAS_ALLOW_ORIGIN` (comma-separated list passed to `--allow-origin`, e.g. in `infra/janas/.env`). Prefer explicit origins (such as `moz-extension://<uuid>`) over `*`, especially when `JANAS_API_KEY` is unset.

## Memory & model tuning

| Mode | Environment overrides | Approx. RAM | Notes |
| --- | --- | --- | --- |
| **Q4_K_M streaming (default)** | `JANAS_MODEL=qwen4-35b-a3b` `JANAS_CACHE_GIB=3.0` `JANAS_KV=k8v4` `JANAS_CTX=32768` `JANAS_PARALLEL=1` `JANAS_MEM_LIMIT=8g` | ~5.5–6.5 GB | Highest Qwen4 fidelity; single 32k slot; CPU-only (`JANAS_GPU=0`); NVMe `O_DIRECT` streaming |
| **Q4_K_M balanced streaming** | `JANAS_MODEL=qwen4-35b-a3b` `JANAS_CACHE_GIB=4` `JANAS_KV=k8v4` `JANAS_MEM_LIMIT=9g` | ~6–8 GB | Fewer SSD reads during decode |
| **UD-IQ1_M streaming** | `JANAS_MODEL=qwen4-35b-a3b-iq1m` `JANAS_CACHE_GIB=3.0` `JANAS_KV=k8v4` `JANAS_CTX=65536` `JANAS_PARALLEL=1` `JANAS_MEM_LIMIT=7g` | ~5–5.5 GB | Smaller disk (`22.4 GB`), faster cold reads |
| **Strict ~3.5–4.5 GB streaming** | `JANAS_MODEL=qwen4-35b-a3b-iq1m` `JANAS_CACHE_GIB=1.5` `JANAS_KV=k8v4` `JANAS_CTX=65536` `JANAS_PARALLEL=1` `JANAS_MEM_LIMIT=6g` | ~3.5–4.5 GB | Smaller expert cache; more SSD reads during prefill/decode |
| **Full in-memory (UD-IQ1_M)** | `JANAS_MODEL=qwen4-35b-a3b-iq1m` `JANAS_CACHE_GIB=9` `JANAS_KV=8` `JANAS_MEM_LIMIT=13g` | ~11–12 GB | All experts resident (n-gram table stays on disk) |

Repeated long system prompts and conversation prefixes are cached on disk in `~/.cache/janas` via `JANAS_KEEP_DISK_DAY=4` (up to **4 GiB/day** written to protect SSD endurance; set to `0` to disable writing while still reading existing caches).

### Catalog models supported by `entrypoint.sh`

| `JANAS_MODEL` | Resolved `.jns` filename | Quantization / Notes |
| --- | --- | --- |
| `qwen4-35b-a3b` *(default)* | `qwen4-35b-a3b-gq4km.jns` | ggml-org Q4_K_M (`33.8 GB`); highest accuracy, fast CPU decode |
| `qwen4-35b-a3b-imatrix` | `qwen4-35b-a3b-q4km.jns` | imatrix Q4_K_M |
| `qwen4-35b-a3b-iq1m` | `qwen4-35b-a3b-unsloth-iq1m.jns` | unsloth UD-IQ1_M (`22.4 GB`); smallest disk, fastest CPU decode |
| `qwen4-35b-a3b-lamq-14.7` | `qwen4-35b-a3b-lamq-14.7.jns` | LookAtMyQuant 14.7 GB trellis (`22.7 GB`); higher accuracy, ~2.5× slower CPU decode |
| `qwen4-35b-a3b-lamq-19.1` | `qwen4-35b-a3b-lamq-19.1.jns` | LookAtMyQuant 19.1 GB trellis |
| `qwen4-35b-a3b-gsq` | `qwen4-35b-a3b-gsq-iq3xxs.jns` | ISTA-DASLab GSQ-RCO IQ3_XXS (`37.3 GB`); strong accuracy + fast CPU decode |
| *(custom path or slug)* | `$JANAS_MODEL` or `$JANAS_MODELS/$JANAS_MODEL.jns` | Or override directly with `JANAS_MODEL_FILE` |

## Environment variables & build args

| Variable | Default | Where used / Notes |
| --- | --- | --- |
| `JANAS_VERSION` *(build arg)* | `v2026.12.16` | Release tag (`latest` also supported) |
| `JANAS_UID` / `JANAS_GID` *(build args)* | `1000` / `1000` | UID/GID of container `janas` user (replaces base `ubuntu` user/group if colliding) |
| `JANAS_MEM_LIMIT` | `8g` | Compose `mem_limit` |
| `JANAS_HOST_PORT` | `8081` | Host loopback port mapped to container `:8080` |
| `JANAS_MODELS_HOST_DIR` | `${HOME}/.local/share/janas/models` | Host NVMe bind mount → `/models` (`JANAS_MODELS`) |
| `JANAS_CACHE_HOST_DIR` | `${HOME}/.cache/janas` | Host cache bind mount → `/cache` (`JANAS_CACHE_DIR`) |
| `RENDER_GID` | `110` | Host GID of `/dev/dri/renderD128` (note: root `docker-compose.yml` defaults to `107`; `run.sh` auto-detects) |
| `JANAS_MODEL` / `JANAS_MODEL_NAME` | `qwen4-35b-a3b` | Catalog slug and served `--name` |
| `JANAS_MODEL_FILE` | *(unset)* | Explicit `.jns`/`.gguf` path overriding slug resolution |
| `JANAS_CACHE_GIB` | `3.0` | Passed to `--cache` |
| `JANAS_KV` | `k8v4` | Passed to `--kv` |
| `JANAS_CTX` | `32768` | Passed to `--ctx` |
| `JANAS_PARALLEL` | `1` | Passed to `--parallel` |
| `JANAS_GPU` | `0` | `0` passes `--no-gpu` (CPU-only default) |
| `MESA_SHADER_CACHE_DIR` | `/cache/mesa` | Created at startup when set |
| `JANAS_MONITOR` / `JANAS_TEST_UI` | `1` / `1` | Enable `--monitor` and `--test` UI |
| `JANAS_AUTO_DOWNLOAD` | `1` | Run `janas-get <slug> --jns --dir /models` if model file is missing |
| `JANAS_KEEP_DISK_DAY` | `4` | Daily SSD cache write cap in GiB (`0` disables writes) |
| `JANAS_NO_MTP` | `0` | `1` passes `--no-mtp` to `janas-get` and `janas-server` |
| `JANAS_API_KEY` | *(empty)* | Passed to `--api-key` (never logged by `entrypoint.sh`) |
| `JANAS_THINK` / `JANAS_QUALITY` / `JANAS_LANGFIX` / `JANAS_RESERVE_GIB` | *(empty)* | Optional `--think`, `--quality`, `--langfix`, `--reserve` flags (`entrypoint.sh`) |
| `JANAS_ALLOW_ORIGIN` | *(empty)* | Comma-separated origins passed as repeated `--allow-origin` flags |
| `JANAS_HOST` / `JANAS_PORT` | `0.0.0.0` / `8080` | Container bind address/port (`Dockerfile` / `entrypoint.sh`) |

## Security & host NVMe `O_DIRECT` notes

- [`seccomp-io-uring.json`](seccomp-io-uring.json) allows `io_uring_setup`, `io_uring_enter`, and `io_uring_register` on top of the standard Docker seccomp baseline so async NVMe `O_DIRECT` streaming works without `--privileged`.
- Keep `JANAS_MODELS_HOST_DIR` on a real host NVMe filesystem — **do not** store `.jns` files on container overlayfs or `tmpfs`.
- Ensure host mount directories are writable by UID/GID `1000` (or rebuild with `JANAS_UID=$(id -u) JANAS_GID=$(id -g)`).

## Measured benchmarks (AMD Ryzen 5 5600H, CPU-only, `k8v4`)

| Model & Cache | Calibration (blocks / 2–16 / 1 tok) | Probe A Prefill (443 tok) | Probe A Decode (cold) | Probe B Decode (64 tok warm) | Expert Slots | RAM Usage |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| **`qwen4-35b-a3b` Q4_K_M (`3.0 GiB`, `ubuntu:26.04` + `io_uring`, `32k` ctx)** *(active, CPU `boost=0`)* | calibrated 6t | **31.3 tok/s** (`14.13 s`) | **8.5 tok/s** (`3.77 s`, 32t) | — | `1,820` (`3.2 / 18.1 GB`) | `7.15 GiB / 8 GiB` |
| `qwen4-35b-a3b` Q4_K_M (`4.0 GiB`, Bookworm, no `io_uring`, `64k` ctx) | `34.3` / `47.5` / `129.5` ms/tok (6t) | 28.3 tok/s (`15.68 s`) | 5.8 tok/s (`2.76 s`, 16t) | **9.9 tok/s** (`6.48 s`) | `2,427` (`4.3 / 18.1 GB`) | `7.88 GiB / 9 GiB` |
| `qwen4-35b-a3b-iq1m` UD-IQ1_M (`3.0 GiB`, Bookworm, no `io_uring`, `64k` ctx) | `29.2` / `52.2` / `98.8` ms/tok (6t) | 35.0 tok/s (`12.64 s`) | 8.6 tok/s (`1.87 s`, 16t) | — | `3,674` (`3.2 / 9.0 GB`) | `5.28 GiB / 7 GiB` |

## Optional GPU testing (AMD Vega 7 / RADV)

CPU-only (`JANAS_GPU=0`, calibrated to **6 physical cores**) is kept as the default. On the earlier Bookworm image (`Mesa 22.3.6`, `AMD Radeon Graphics (RADV RENOIR)`, `/dev/dri/renderD128` GID `110`), `janas-gpu-check` passed **4,480 / 4,480** products (`0` wrong, `0` shaders at fault) via Janas's `float64`-emulated FMA path — however, that emulation made prefill **~12× slower** than CPU AVX2:

| Config (`443`–`444` tok prompt, `3.0 GiB` cache) | Prefill | Decode (cold 16 tok) | RAM |
| --- | ---: | ---: | ---: |
| **CPU-only calibrated (`JANAS_GPU=0`, 6 threads)** | **35.0 tok/s** (`12.64 s`) | **8.6 tok/s** (`1.87 s`) | **5.28 GiB / 7 GiB** |
| Vega 7 GPU Run 1 (warmup, `JANAS_GPU=1`) | 4.6 tok/s (`96.83 s`) | 0.4 tok/s (`45.54 s`) | — |
| Vega 7 GPU Run 2 (uncached, `JANAS_GPU=1`) | 2.9 tok/s (`151.46 s`) | 3.6 tok/s (`4.50 s`) | 5.72 GiB / 7 GiB |

Bypassing `float64` FMA emulation (`JANAS_GPU_XFMA=0` + `JANAS_GPU_SELFCHECK=0`, native FP32 shaders) was also tested **in isolation** (`127.0.0.1:8089`, `qwen4-35b-a3b` Q4_K_M, `3.0 GiB` cache, `32k` ctx):
- **Bookworm / Mesa `22.3.6`:** Run 1 (`443` tok) took `99.16 s` (`4.5 tok/s`) prefill / `4.69 s` (`6.8 tok/s` CPU decode, coherent), and Run 2 (`444` tok uncached) timed out at `180 s` (`< 2.5 tok/s`, `14%` GPU busy, `1.21 s` disk wait).
- **Ubuntu `26.04` / Mesa `26.2.4` + `io_uring` + `JANAS_GPU_MOE=1` + `JANAS_QUALITY=medium`:** `radv_enable_unified_heap_on_apu=true` **breaks** `VK_EXT_external_memory_host` importing in Janas (`GPU: it cannot share the model's memory`). Without it, Vega 7 imported host memory cleanly (`flags 0xe`) — but with host SCLK stuck at `400 MHz` (`manual`), Janas logged `pass not whole on the GPU: the weights not on the GPU yet` and Run 1 timed out at `180 s` (`4.77 s` disk wait). Keep `JANAS_GPU=0` while host clocks are locked; re-test only after unlocking host Vega 7 SCLK (`auto` / `1500 MHz`).

`/dev/dri` passthrough and `MESA_SHADER_CACHE_DIR=/cache/mesa` remain configured in `docker-compose.yml` for re-testing:

```sh
docker compose -f infra/janas/docker-compose.yml run --rm janas janas-gpu-check
JANAS_GPU=1 JANAS_PROMPT_ON=gpu docker compose -f infra/janas/docker-compose.yml up -d
```
