# Qwen4-35B-A3B on Google Colab (`T4 High-RAM` / `L4` / `A100`)

Minimal single-file 6-rule runner ([deploy_qwen4.py](deploy_qwen4.py)) plus a thin 3-cell notebook ([qwen4_colab.ipynb](qwen4_colab.ipynb)).

## Quick Start

```sh
# Install google-colab-cli once
uv tool install google-colab-cli

# Keep Qwen4 available at http://127.0.0.1:8082/v1 (destroys VM after 60m idle, wakes on next POST)
python3 infra/colab-qwen4/deploy_qwen4.py \
  --session qwen4 \
  --gpu T4 \
  --high-mem \
  --quant iq4-xs \
  --local-port 8082 \
  --idle-minutes 60
```

`ssh-agent` keys (`ssh-add -L`) work automatically: if no `~/.ssh/id_ed25519.pub` or `id_ecdsa.pub` exists, the runner exports the first Ed25519/ECDSA **public** key to a temporary `0600` `.pub` file (deleted on exit) and passes `-o IdentitiesOnly=yes`. Google Colab rejects RSA (`id_rsa`).

## The 6 Rules

1. **Idle ≥ `--idle-minutes` (default `60`)** → `colab stop` (zero compute cost until next `POST` inference request).
2. **No session** → `colab new --gpu <gpu> [--high-mem]`.
3. **No binary / model** → downloads prebuilt CUDA tarball (`<= host driver`, e.g. `cuda-12.8` on Colab's CUDA `13.0` driver) + `unsloth/Qwen4-35B-A3B-GGUF` via HF Xet (anonymous fallback on HTTP `401`) in parallel.
4. **Server not running** → starts `llama-server` on remote `:18080` (Colab occupies `:8080`) with **128k (`131072`) unified KV context**, **`-np 4` parallel slots** (override via `--parallel`), and full-GPU T4 flags (`-ngl 99 --kv-unified --no-warmup -fa on --metrics -ot per_layer_token_embd=CPU`). Qwen4's 3:1 recurrent/full-attention hybrid (only 10 full-attention layers, 2 KV heads × 256 dim) keeps the 128k `q8_0`/`q4_0` KV cache compact. If CUDA runs out of memory (e.g. larger quants like `iq4-xs` on a 15 GiB T4), the launcher automatically retries with +8 `--n-cpu-moe` layers, then disables the MoE cache, then halves context/parallelism.
5. **Port not forwarded** → opens `ssh -N -L` via `colab ssh --proxy-mode --force` with keepalives (`ControlMaster=no`, `ControlPath=none`).
6. **Broken (`3` consecutive failures)** → `colab stop` + rebuild from rule 2 (guarded by `--max-rebuilds`).

## How Real-Activity Idle Detection Works

```text
Client (LiteLLM / IDE / curl) ──► 127.0.0.1:8082 (ActivityProxy)
                                       │  resets idle ONLY on POST requests
                                       │  pauses idle while POST is in flight
                                       │  GET /health & /v1/models return 503 while sleeping
                                       ▼
                                  127.0.0.1:<ephemeral_port> (ssh -N -L) ──► Colab :18080
                                       ▲
Keeper health checks ──────────────────┘  bypass :8082 completely
```

- Health probes never touch the idle timer.
- Polling `GET /health` or `GET /v1/models` from clients neither resets idle nor wakes a sleeping VM.
- Any real `POST` (e.g. `/v1/chat/completions`) resets the idle timer, pauses it for the duration of streaming responses, and automatically wakes a destroyed VM.

## Operational Dashboard

When the keeper is running on `--local-port 8082`:

- **`http://127.0.0.1:8082/monitor`** *(alias `/_dashboard`)* — auto-refreshing operational dashboard showing VM state (`ready` / `sleeping` / `starting` / `rebuilding`), idle auto-destroy countdown bar, decode/prefill tok/s, in-flight requests, KV cache %, token totals, rebuild count, and last error.
- **`http://127.0.0.1:8082/_status`** — JSON snapshot powering the dashboard.
- **`http://127.0.0.1:8082/metrics`** — Prometheus metrics (`--metrics` enabled on `llama-server`).
- **`http://127.0.0.1:8082/`** — built-in `llama-server` Chat UI.

None of `/monitor`, `/_dashboard`, `/_status`, or `/metrics` reset the idle timer or wake a sleeping VM.

## Measured Live Benchmark (Colab Tesla T4 High-RAM, `iq2-xxs`)

| Metric | Measured Value |
| --- | ---: |
| Model download (`UD-IQ2_XXS`, 23.4 GB, cold Xet) | ~68 s *(cached: **0.4 s**)* |
| Prebuilt CUDA 12.8 `llama-server` (`b13662`) | ~23 s |
| Server load (`--n-cpu-moe 0 -np 4 --kv-unified --no-warmup`, 128k ctx) | **5.4 s** |
| VRAM usage (128k unified KV, 4 slots, `q8_0`/`q4_0`) | **12.8–12.9 / 15.0 GiB** *(2.0 GiB free)* |
| Single-stream prefill / decode | **79.9 tok/s** prefill / **45.4 tok/s** decode |
| 4× concurrent aggregate *(4 slots at once)* | **54.9 tok/s** total *(21.7–23.3 tok/s per stream)* |

## Notebook Usage

Open [qwen4_colab.ipynb](qwen4_colab.ipynb) on a **T4 GPU + High-RAM** (or **L4**) runtime and run Cell 1. It reuses `/content/deploy_qwen4.py` if present or fetches it from GitHub, then serves `http://127.0.0.1:18080/v1`.

## Offline Tests

```sh
python3 -m py_compile infra/colab-qwen4/deploy_qwen4.py infra/colab-qwen4/test_deploy_qwen4.py
python3 -m unittest discover -s infra/colab-qwen4 -p "test_*.py" -v
```
