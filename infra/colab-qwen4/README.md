# Qwen4-35B-A3B on Google Colab (`L4` / `T4 High-RAM` / `A100`)

Single-file 6-rule keeper ([deploy_qwen4.py](deploy_qwen4.py)) plus a thin 3-cell notebook ([qwen4_colab.ipynb](qwen4_colab.ipynb)).

## Quick start

```sh
# Install google-colab-cli once
uv tool install google-colab-cli

# Keep Qwen4 available at http://127.0.0.1:8082/v1
# (default --local-port is 8080; use 8082 to avoid colliding with cloakai-llama)
python3 infra/colab-qwen4/deploy_qwen4.py \
  --session qwen4 \
  --gpu L4 \
  --quant iq4-xs \
  --local-port 8082 \
  --idle-minutes 60
```

`ssh-agent` keys (`ssh-add -L`) work automatically: if no `~/.ssh/id_ed25519.pub` or `id_ecdsa.pub` exists, the runner exports the first Ed25519/ECDSA **public** key to a temporary `0600` `.pub` file (deleted on exit) and passes `-o IdentitiesOnly=yes`. Google Colab rejects RSA (`id_rsa`).

### Premium GPUs: CLI 503 vs web UI / Public API

`google-colab-cli` 0.8.x often fails `colab new --gpu L4/G4/A100` with HTTP `503` after ~30s while the Colab web UI allocates the same GPU (upstream issues `googlecolab/google-colab-cli#282`, `#398`). Two workarounds are built in:

1. **Adopt a web-UI runtime**: create the L4/G4/A100 runtime in the browser, then start the keeper. Before allocating or stopping, it adopts a matching untracked `[?]` server assignment into the local CLI session state and reuses it.
2. **Create through the async Public API**: pass `--gcp-project <PROJECT_ID>` (or set `COLAB_GCP_PROJECT`). Premium GPU allocation then uses `POST https://colaboratory.googleapis.com/v1beta/runtimes` + `operations:wait` instead of the 30s tunnel `POST /tun/m/assign`. One-time setup: enable the free Colab API on a Google Cloud project owned by the same account, e.g. <https://console.developers.google.com/apis/api/colaboratory.googleapis.com/overview?project=PROJECT_ID>. `T4` and `CPU` still use the normal fast CLI path.

```sh
# After enabling colaboratory.googleapis.com on the project once:
python3 infra/colab-qwen4/deploy_qwen4.py \
  --session qwen4 --gpu G4 --gcp-project YOUR_PROJECT_ID \
  --local-port 8082 --idle-minutes 60
```

### Running a CPU keeper alongside the L4 keeper

Use a separate session name and local port so both keepers can run at once (a Colab runtime has one accelerator, so CPU needs its own session):

```sh
python3 infra/colab-qwen4/deploy_qwen4.py \
  --session qwen4-cpu \
  --gpu CPU \
  --high-mem \
  --quant iq2-xxs \
  --spec-type draft-mtp \
  --spec-draft-n-max 2 \
  --local-port 8083 \
  --port 18080 \
  --idle-minutes 60
```

- `--gpu CPU` creates a CPU runtime by omitting `--gpu` from `colab new`.
- `--local-port` must differ from the L4 keeper's local port (e.g. `8082` → `8083`).
- `--port` is the port inside the CPU runtime's own VM; it can stay `18080` because the VM is separate, or be changed if desired.
- The CPU tier defaults to `32k` context, `-np 1`, CPU-only flags (no `-ngl`/GPU MoE cache flags), and uses `--high-mem` (only CPU and T4 request High-RAM).
- CPU prefill defaults to `--threads 6 --threads-batch 8 --batch-size 2048 --ubatch-size 2048` (generation stays at 6 threads; prompt processing uses all 8 vCPUs and a larger ubatch).
- Measured on Colab CPU High-RAM (8 vCPUs / 4 cores): `iq2-xxs` with `--spec-type draft-mtp --spec-draft-n-max 2` was best overall (~9 tok/s normal decode, ~12 tok/s on repetitive output, ~28 tok/s baseline prefill → ~34.5 tok/s with the CPU batch/ubatch tuning). `ngram-simple` added overhead on CPU, and `--load-mode none` had a much slower cold start with no measurable decode gain, so the CPU example keeps fast mmap loading.

## CLI flags & environment variables

| Flag / Env var | Default | Notes |
| --- | --- | --- |
| `--session` | `qwen4` | Colab session name (`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`) |
| `--gpu` | `L4` | Colab GPU type (e.g. `L4`, `T4`, `A100`); `CPU` creates a CPU-only runtime (omits `--gpu` from `colab new`); if `L4` is unavailable, falls back to `T4` High-RAM |
| `--high-mem` / `--no-high-mem` | enabled | Request High-RAM VM for `T4` and CPU runtimes only; ignored for `L4`/`G4`/`A100`/`H100` |
| `--quant` | auto | One of `iq1-m`, `iq2-xxs`, `iq2-m`, `iq3-xxs`, `iq4-xs`, `iq4-nl`, `q3-k-xl`, `q4-k-m`; auto picks **`iq4-xs` (`UD-IQ4_XS`) for L4/T4/CPU** and **`iq4-nl` (`UD-IQ4_NL`) for higher GPUs (A100/H100/G4)** |
| `--ctx-size` | auto by VRAM | Override `llama-server` `--ctx-size` |
| `--parallel`, `-np` | `4` (GPU) / `1` (CPU) | Parallel slots sharing unified KV (`--kv-unified` when `> 1`) |
| `--local-port` | `8080` | Local `ActivityProxy` port (`127.0.0.1`); pass a different port (e.g. `8082` or `8083`) to run alongside `cloakai-llama` or another Colab keeper |
| `--port` | `18080` | Remote Colab `llama-server` port (Colab occupies `:8080`) |
| `--idle-minutes` | `60` | Destroy VM after N minutes without `POST` inference (`0` disables) |
| `--interval` | `15` | Health reconcile loop interval in seconds |
| `--max-rebuilds` | `10` | Circuit breaker cap (`0` = unlimited); exits with status `2` when open |
| `--ssh-identity`, `-i` | auto | Explicit Ed25519/ECDSA key path (`.pub` or private) |
| `--hf-token-file` / `HF_TOKEN` | *(unset)* | Optional Hugging Face token (uploaded temporarily with mode `0600`; falls back anonymously on HTTP `401`) |
| `--gcp-project` / `COLAB_GCP_PROJECT` | *(unset)* | GCP project ID with `colaboratory.googleapis.com` enabled; allocates `L4`/`G4`/`A100`/`H100` via the async Public API instead of the CLI tunnel assign |
| `--stop-on-exit` | off | Call `colab stop` on Ctrl-C / SIGTERM |

SSH logs are written to `<tempdir>/qwen4-ssh-<session>.log` (e.g. `/tmp/qwen4-ssh-qwen4.log`).

## Quant slugs & VRAM-tier defaults (`start_server`)

All quants pull from `unsloth/Qwen4-35B-A3B-GGUF` (shard 1 = model/experts, shard 2 = ~11 GiB `IQ4_NL` engram table):

| Hardware VRAM | Default `ctx` | `n_cpu_moe` / `moe_cache_mib` | KV (`K`/`V`) | Engram to CPU (`-ot per_layer_token_embd=CPU`) | Default `parallel` |
| --- | --- | --- | --- | --- | --- |
| `>= 36,000` MiB (e.g. A100) | `524288` | `0` / `0` | `q8_0` / `q8_0` | if `< 60,000` MiB | `4` |
| `>= 21,000` MiB (e.g. L4) | `524288` | `8` / `2048` | `q4_0` / `q4_0` | yes | `4` |
| `>= 13,000` MiB (e.g. T4) | `262144` | per `T4_CPU_MOE` below | `q4_0` / `q4_0` | yes | `2` |
| `< 13,000` MiB (CPU/small GPU) | `32768` | `0` / `0` | `q4_0` / `q4_0` | yes | `1` |

`T4_CPU_MOE` table on Tesla T4 (15 GiB VRAM, 51 GiB High-RAM):
- `iq1-m`: `(0, 0)`
- `iq2-xxs`: `(0, 0)`
- `iq2-m`: `(6, 1024)`
- `iq3-xxs`: `(12, 1024)`
- `iq4-xs`: `(24, 1024)` *(default for L4/T4/CPU)*
- `iq4-nl`: `(28, 1024)`
- `q3-k-xl`: `(20, 1024)`
- `q4-k-m`: `(32, 1024)`

## The 6 rules

1. **Idle ≥ `--idle-minutes` (default `60`)** → `colab stop` (zero compute cost until next `POST` inference request).
2. **No session** → if `colab sessions` shows an untracked `[?]` assignment matching the requested GPU (e.g. started in the Colab web UI), adopt it into the local CLI session state and reuse it. Otherwise stop non-matching orphaned server-side assignments, then allocate: premium GPUs via the async Public API when `--gcp-project` is set, else `colab new -s <session> --gpu <gpu> [--high-mem]` (defaults to `L4`; `--high-mem` is passed only for `T4` and CPU; if `L4` is unavailable, falls back to **T4 High-RAM**). A failed/timed-out `colab new` is also reconciled so a server-side allocation the CLI left behind is stopped before retrying; an allocation refused with HTTP `412` triggers an orphan cleanup and one retry on the same GPU.
3. **No binary / model** → downloads prebuilt Ubuntu x64 CUDA tarball (`<= host driver`, e.g. `cuda-12.8` on Colab's CUDA `13.0` driver) + `unsloth/Qwen4-35B-A3B-GGUF` via HF Xet (anonymous fallback on HTTP `401`) in parallel.
4. **Server not running** → starts `llama-server` on remote `:18080` (Colab occupies `:8080`) with `--alias Qwen4-35B-A3B` (so `/v1/models` and responses expose `Qwen4-35B-A3B` regardless of quant), **512k (`524288`) unified KV context on A100/L4** (T4: `256k`; the model's native context is 1M and the shared `q4_0` KV pool is only ~5.6 KiB/token), **`-np 4` parallel slots on A100/L4 (`-np 2` on T4)** (override via `--parallel`), 6 CPU threads (`--threads 6 --threads-batch 6`), and tuned T4 flags (`--kv-unified --no-warmup -fa on --metrics -ctk q4_0 -ctv q4_0 --ubatch-size 1024 --no-reasoning-preserve`). Recent llama.cpp builds get `--moe-cache-fit` (auto-picks CPU MoE placement, GPU MoE cache, batches from free VRAM/CPUs; because `--fit` owns placement, `-ngl` and `-ot` are omitted in fit mode), `--moe-cache-cpu-share 0.5`, and `--spec-type draft-mtp,ngram-simple` (Qwen4's built-in MTP/next-token head plus n-gram speculation). Model loading defaults to `--load-mode mmap --lazy-mode on` for fast startup (host experts are mapped, not read eagerly). `--moe-cache-warmup` defaults to `on` (prefills the ~7.4 GiB GPU MoE cache; disabling it makes the first prompt dramatically slower without avoiding the MTP setup delay). `--spec-type` defaults to `draft-mtp,ngram-simple`; disabling MTP (`--spec-type ngram-simple`) cuts llama-server load from ~2m45s to ~16s, but drops decode from ~32 tok/s to ~7.6 tok/s. Use `--load-mode none` to pin/load all host experts into RAM for potentially faster decode/host-tier caching, at the cost of several minutes of extra startup time; `--load-mode auto` lets llama.cpp's fit logic choose. If fit still fails or CUDA runs out of memory, the launcher falls back to manual `-ngl 99 -ot per_layer_token_embd=CPU --n-cpu-moe N` / no MoE cache without shrinking context size or parallel slots.
5. **Port not forwarded** → opens `ssh -N -L` via `colab ssh --proxy-mode --force` with keepalives (`ControlMaster=no`, `ControlPath=none`, `ExitOnForwardFailure=yes`, `ServerAliveInterval=15`).
6. **Broken (`3` consecutive failures)** → `colab stop` (plus orphan cleanup via `colab sessions`) + rebuild from rule 2 (guarded by `--max-rebuilds`).

## How real-activity idle detection works

```text
Client (LiteLLM / IDE / curl) ──► 127.0.0.1:8082 (ActivityProxy)
                                       │  resets idle ONLY on POST requests
                                       │  pauses idle while POST is in flight
                                       │  GET /health, /v1/models, /metrics return 503 while sleeping
                                       ▼
                                  127.0.0.1:<ephemeral_port> (ssh -N -L) ──► Colab :18080
                                       ▲
Keeper health checks ──────────────────┘  bypass :8082 completely
```

- Health probes never touch the idle timer.
- Polling `GET /health`, `GET /v1/models`, or `GET /metrics` from clients neither resets idle nor wakes a sleeping VM (returning `503` while sleeping).
- Any real `POST` (e.g. `/v1/chat/completions`) resets the idle timer, pauses it for the duration of streaming responses, and automatically wakes a destroyed VM (up to `wake_timeout=300s`).

## Operational dashboard

When the keeper is running (e.g. `--local-port 8082`):

- **`http://127.0.0.1:8082/monitor`** *(alias `/_dashboard`)* — auto-refreshing HTML dashboard (served locally by `ActivityProxy`) showing VM state (`ready` / `sleeping` / `starting` / `rebuilding` / `circuit_open`), idle countdown bar, decode/prefill tok/s, in-flight requests, KV cache %, token totals, rebuild count, and last error.
- **`http://127.0.0.1:8082/_status`** — JSON snapshot powering the dashboard (served locally).
- **`http://127.0.0.1:8082/metrics`** — Prometheus metrics proxied from `llama-server` when ready (`503` when sleeping).
- **`http://127.0.0.1:8082/`** — built-in `llama-server` Chat UI (`503` when sleeping).

None of `/monitor`, `/_dashboard`, `/_status`, or `/metrics` reset the idle timer or wake a sleeping VM.

## Measured live benchmark (Colab Tesla T4 High-RAM, `iq2-xxs`)

| Metric | Measured value |
| --- | ---: |
| Model download (`UD-IQ2_XXS`, 23.4 GB, cold Xet) | ~68 s *(cached: **0.4 s**)* |
| Prebuilt CUDA 12.8 `llama-server` (`b13662`) | ~23 s |
| Server load (`--n-cpu-moe 0 -np 4 --kv-unified --no-warmup`, 128k ctx) | **5.4 s** |
| VRAM usage (128k unified KV, 4 slots, `q8_0`/`q4_0`) | **12.8–12.9 / 15.0 GiB** *(2.0 GiB free)* |
| Single-stream prefill / decode | **79.9 tok/s** prefill / **45.4 tok/s** decode |
| 4× concurrent aggregate *(4 slots at once)* | **54.9 tok/s** total *(21.7–23.3 tok/s per stream)* |

## Notebook usage

Open [qwen4_colab.ipynb](qwen4_colab.ipynb) on an **L4 GPU + High-RAM** runtime (fallback: **T4 GPU + High-RAM**). Parameters in Cell 1: `QUANT` (default `"iq4-xs"`), `CTX_SIZE` (`0` = auto), and `SCRIPT_SOURCE_URL` (raw GitHub `main` URL for `deploy_qwen4.py`).
- Cell 1 installs and starts `http://127.0.0.1:18080/v1` (reusing `/content/deploy_qwen4.py` if present).
- Cell 2 runs a `/v1/chat/completions` smoke test and prints timings.
- Cell 3 checks `nvidia-smi` + `/content/llama-server.log` tail (`ACTION="status"`) or stops `llama-server` (`ACTION="stop"`).

*(Note: Cell 0 markdown still cites an earlier `~11.1 GiB VRAM` / `6 s load` figure; the measured 128k/4-slot values are in the table above.)*

## Offline tests

```sh
python3 -m py_compile infra/colab-qwen4/deploy_qwen4.py infra/colab-qwen4/test_deploy_qwen4.py
python3 -m unittest discover -s infra/colab-qwen4 -p "test_*.py" -v
```
