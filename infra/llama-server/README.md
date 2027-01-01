# `llama-server` (Vulkan) + LiteLLM native reasoning proxy

Serves every backend in [`../../models.ini`](../../models.ini) through a single `llama-server` router (Vulkan/RADV passthrough) behind a LiteLLM proxy that exposes role-based aliases and native OpenAI `reasoning_effort` parameters. Multiple roles sharing a backbone (for example `reason-fast` and `utility` → `lfm3-1.7b`) route to the same resident model without triggering a swap.

> **Note:** Comments in the root `Dockerfile` and `docker-compose.yml` still mention an older six-rung `-fast/-low/-medium/-high/-vhigh/-max` alias ladder and internal port `:8082`. Ground truth is `make_litellm_config.py` (native `reasoning_effort`) and `entrypoint.sh` (`LLAMA_PORT=8081`).

## Architecture & layout

| File | Role |
| --- | --- |
| [`../../Dockerfile`](../../Dockerfile) | `python:3.12-slim-bookworm` + official `ggml-org/llama.cpp` Ubuntu Vulkan x64 release (`LLAMA_TAG`, default `latest`) + `litellm[proxy]` and `prisma` (also installs `PyYAML`) |
| [`../../docker-compose.yml`](../../docker-compose.yml) | Compose project `cloakai-llama`, service `llama-modes`, `/dev/dri` passthrough, port `8080:8080`, `restart: unless-stopped` |
| [`../../models.ini`](../../models.ini) | Global `[*]` defaults plus **15** backend model sections (engine/hardware physics only) |
| [`make_litellm_config.py`](make_litellm_config.py) | CLI generator (`--models-preset`, `--api-base`, `--output`) emitting LiteLLM `model_list` and `litellm_settings` |
| [`entrypoint.sh`](entrypoint.sh) | Generates `/tmp/litellm.yaml`, checks `llama-server --list-devices` for `Vulkan`, starts `llama-server` router on `:8081` (`--no-webui`), waits up to 120s for `/health`, then runs `litellm` on `:8080` |

`entrypoint.sh` uses `wait -n` so if either `llama-server` or `litellm` exits, both are terminated and the container stops (`init: true` reaps orphans).

## Native reasoning effort support

LiteLLM advertises `supports_reasoning: true`, `reasoning_effort_levels`, `default_reasoning_effort`, and `supported_openai_params: ["reasoning_effort"]` via `model_info` for thinking roles:

| Effort level | Behavior | Roles supporting it |
| --- | --- | --- |
| `"none"` | Thinking disabled; generates content immediately | `utility` (default), `reason`, `reason-fast`, `reason-low` |
| `"low"` | Thinking enabled | `code` (default), `reason`, `reason-fast`, `reason-low`, `utility` |
| `"medium"` | Thinking enabled | `reason` (default), `reason-fast` (default), `reason-low` (default), `utility` |
| `"high"` | Thinking enabled | `code`, `reason`, `reason-fast`, `reason-low`, `utility` |

- `code` (`spark-x2.6-4b`) accepts only `["low", "high"]`, defaulting to `"low"`.
- `code-fast` (`spark-x2.6-1.7b`) and `vision` (`lfm3-vl-2b`) force `chat_template_kwargs: {"enable_thinking": false}` without advertising `reasoning_effort`.
- `utility` and `reason-fast` both route to `openai/lfm3-1.7b`; `utility` passes `reasoning_effort: "none"` and `enable_thinking: false`, while `reason-fast` passes `enable_thinking: true`.
- `make_litellm_config.py` skips reasoning metadata on any section containing `embeddings` or `reranking`.

## Global `[*]` defaults in `models.ini`

Tuned for an AMD Ryzen 5 5600H APU with stock GTT and safe CPU overflow:

| Key | Value | Key | Value |
| --- | --- | --- | --- |
| `fit` / `fit-target` / `fit-ctx` | `on` / `1024` MiB / `16384` | `threads` / `threads-batch` | `4` / `6` |
| `gpu-layers` | `auto` | `batch-size` / `ubatch-size` | `1024` / `512` |
| `cache-type-k` / `cache-type-v` | `q8_0` / `q8_0` | `poll` / `poll-batch` | `0` / `0` |
| `flash-attn` | `on` | `prio` / `prio-batch` | `0` / `0` |
| `cache-reuse` | `256` | `parallel` | `1` |
| `context-shift` | `false` | `repack` | `true` |
| `warmup` | `false` | `backend-sampling` / `op-offload` | `true` / `true` |
| `jinja` | `true` | | |

## Model catalog & backend mapping

`make_litellm_config.py` maps role aliases to `models.ini` sections using per-role `provider` (default `openai`). Any section in `models.ini` not claimed by `ROLE_ALIASES` falls through and is exposed under its raw section name as `openai/<section>`. `max_input_tokens` and `max_tokens` are computed as `ctx-size // parallel` (fallback `32768`).

> **Code/config drift (`decision` role):** `models.ini` (lines 443–460) and commit `c5f26b0` document swapping the `decision` role from `[kev-0.8b]` to `[d1-2b]` (`hosted_vllm/d1-2b`). However, `make_litellm_config.py` line 138 currently sets `"backend": "kev-4b"` (`"provider": "hosted_vllm"`). As a result, `decision` currently routes to `hosted_vllm/kev-4b`, and `[d1-2b]` is exposed only via unmapped passthrough as `openai/d1-2b`.

| LiteLLM Alias | `models.ini` Section | Provider Prefix | Underlying `hf-repo` | Pool `ctx-size` / `np` (per slot) | KV (`K`/`V`) | Speculative / Special | Sampler overrides (LiteLLM) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `chat` | `[gemma-4-e4b]` | `openai/` | `unsloth/gemma-4-E4B-it-qat-GGUF:UD-Q4_K_XL` + MTP drafter (`/models/gemma4-mtp/gemma-4-E4B-it-qat-MTP-Q4_0.gguf`) | `131072` / `2` (`65536`) | `q8_0` / `q4_0` | `draft-mtp` (`n-max=2`), `no-mmproj`, `context-shift=true` | `temp=1.0`, `top_p=0.95`, `top_k=64` |
| `fim` | `[qwen2.5-coder-3b]` | `openai/` | `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF:Q4_K_M` | `16384` / `2` (`8192`) | `q8_0` / `q8_0` | `context-shift=true`, `cache-ram=512`, `ubatch=128` | `temp=0.0` |
| `code` | `[spark-x2.6-4b]` | `openai/` | `bartowski/Spark-X2.6-4B-GGUF:Q5_K_M` | `131072` / `2` (`65536`) | `q8_0` / `q4_0` | `ngram-mod` (`16`/`8`/`12`), `no-mmproj`, `ubatch=256` | `temp=0.2`, `top_p=0.9`, `reasoning_effort=low` |
| `code-fast` *(opt-in)* | `[spark-x2.6-1.7b]` | `openai/` | `XHToken/Spark-X2.6-1.7B-GGUF:Q4_K_M` | `16384` / `1` (`16384`) | `q8_0` / `q4_0` | `context-shift=true`, `no-mmproj`, `ubatch=256` | `temp=0.2`, `top_p=0.9`, `enable_thinking=false` |
| `reason` | `[ornith-1.5-9b]` | `openai/` | `protoLabsAI/Ornith-1.5-9B-MTP-GGUF:IQ4_XS` | `65536` / `1` (`65536`) | `q8_0` / `q4_0` | `draft-mtp` (`n-max=1`), `no-mmproj`, `ubatch=256` | `temp=0.6`, `top_p=0.95`, `presence_penalty=0.0`, `top_k=20`, `min_p=0.0` |
| `reason-fast` | `[lfm3-1.7b]` | `openai/` | `LiquidAI/LFM3-1.7B-GGUF:QAD-Q4_0` | `262144` / `4` (`65536`) | `q8_0` / `q8_0` | `batch=2048`, `ubatch=256`, `cache-reuse=256` | `temp=0.1`, `top_k=50`, `repeat_penalty=1.1`, `enable_thinking=true` |
| `utility` | `[lfm3-1.7b]` | `openai/` | `LiquidAI/LFM3-1.7B-GGUF:QAD-Q4_0` | `262144` / `4` (`65536`) | `q8_0` / `q8_0` | *(shared resident instance with `reason-fast`)* | `temp=0.1`, `reasoning_effort=none`, `top_k=50`, `repeat_penalty=1.1`, `enable_thinking=false` |
| `reason-low` | `[qwen3.5-4b]` | `openai/` | `unsloth/Qwen3.5-4B-MTP-GGUF:UD-Q4_K_XL` | `131072` / `2` (`65536`) | `q8_0` / `q8_0` | `draft-mtp` (`n-max=1`), `no-mmproj`, `ubatch=256` | `temp=0.6`, `top_p=0.95`, `presence_penalty=0.0`, `top_k=20`, `min_p=0.0` |
| `vision` | `[lfm3-vl-2b]` | `openai/` | `LiquidAI/LFM3-VL-2B-GGUF:QAD-Q4_0` (+ auto `mmproj`) | `16384` / `1` (`16384`) | `q8_0` / `q8_0` | `batch=2048`, `ubatch=256`, `flash-attn=on` | `temp=0.2`, `top_k=50`, `repeat_penalty=1.1`, `enable_thinking=false` |
| `ocr` | `[paddleocr-vl-1.6]` | `openai/` | `PaddlePaddle/PaddleOCR-VL-1.6-GGUF` *(unquantized BF16 + mmproj)* | `8192` / `1` (`8192`) | `q8_0` / `q8_0` | `batch=2048`, `ubatch=1024` | `temp=0.0` |
| *(passthrough `d1-2b`; documented as `decision` in `models.ini`)* | `[d1-2b]` | `openai/` *(unmapped)* | `LiquidAI/d1-2B-GGUF:Q8_0` (+ auto `mmproj`) | `32768` / `4` (`8192`) | `q8_0` / `q8_0` | `batch=2048`, `ubatch=2048` (`/v1/systemone`), `flash-attn=on` | *(none)* |
| `decision` *(current code in `make_litellm_config.py`)* | `[kev-4b]` | `hosted_vllm/` | `ggml-org/Kev-4B-GGUF:Q4_K_M` | `4096` / `1` (`4096`) | `q8_0` / `q8_0` | `batch=1024`, `ubatch=1024`, `flash-attn=on`, `backend-sampling=false` | *(none)* |
| `embed` | `[embeddinggemma-2]` | `openai/` | `ggml-org/embeddinggemma-2-GGUF:Q8_0` | `8192` / `1` (`8192`) | `q8_0` / `q8_0` | `embeddings=true`, `batch=8192`, `ubatch=8192` | *(none)* |
| `rerank` | `[qwen3-reranker-0.6b]` | `openai/` | `mradermacher/Qwen3-Reranker-0.6B-GGUF:Q8_0` *(ungated mirror)* | `8192` / `1` (`8192`) | `q8_0` / `q8_0` | `reranking=true`, `batch=8192`, `ubatch=8192` | *(none)* |
| `asr` | `[qwen3-asr-0.6b]` | `openai/` | `ggml-org/Qwen3-ASR-0.6B-GGUF:Q8_0` | `2048` / `1` (`2048`) | `q8_0` / `q8_0` | — | *(none)* |
| `asr-ab-test` | `[parakeet-unified-en-0.6b]` | `openai/` | `handy-computer/parakeet-unified-en-0.6b-gguf:Q5_K_M` | `2048` / `1` (`2048`) | `q8_0` / `q8_0` | `transcribe.cpp` GGUF port (not a `llama.cpp` runtime) | *(none)* |

Inline benchmark notes, A/B verdicts, and slot histories are recorded directly in [`../../models.ini`](../../models.ini). (The previously linked `docs/model-performance-benchmarks.md` does not exist in this repository.)

### LiteLLM global settings

`make_litellm_config.py` emits:
- `litellm_settings`: `drop_params: true`, `sse_keepalive_ping_interval_seconds: 15`, `request_timeout: 600`
- per-model `litellm_params`: `api_key: "llama-local"` (internal router key), `stream_timeout: 600`, `timeout: 600`, `keepalive_seconds: 15`

## Configuration, env vars, ports & volumes

| Variable / Setting | Default | Notes |
| --- | --- | --- |
| `LLAMA_TAG` *(build arg)* | `latest` | Pin to a `ggml-org/llama.cpp` tag (e.g. `b11968`) for reproducibility |
| `RENDER_GID` | `107` | Host GID of `/dev/dri/renderD128` (`stat -c %g /dev/dri/renderD128`) |
| `LITELLM_MASTER_KEY` | `sk-cloak-local` | Local dev default bearer key; override before exposing beyond loopback |
| `MODELS_MAX` | `1` | Max resident models in `llama-server` router |
| `MODELS_PRESET` | `/app/models.ini` | Preset file path inside container |
| `LLAMA_OFFLINE` | `0` | Set `1` to skip Hugging Face manifest checks |
| `LLAMA_CACHE` / `HF_HOME` | `/models` | Shared model cache bind mount (`${HOME}/.cache/llama.cpp:/models`) |
| `GGML_BACKEND_PATH` | `/usr/local/lib/libggml-vulkan.so` | Vulkan backend library |
| `radv_enable_unified_heap_on_apu` | `true` | RADV unified heap tuning for APU |
| `GGML_VK_FORCE_MAX_ALLOCATION_SIZE` | `3221225472` | 3 GiB max single Vulkan allocation (prevents GTT OOM panics on 16 GiB RAM) |
| `GGML_VK_MAX_NODES_PER_SUBMIT` | `1` | Single-node submits on `gfx90c` to avoid 2s `amdgpu` `lockup_timeout` resets |
| Port `8080:8080` | published | LiteLLM OpenAI-compatible proxy (`/v1`, health `/health/liveliness`) |
| Port `8081` | internal only | `llama-server` router (`--no-webui`, health `/health`); not published in `docker-compose.yml` |
| `./models.ini:/app/models.ini:ro` | bind mount | Restart container to apply `models.ini` edits |
| `${HOME}/.cache/llama.cpp:/models` | bind mount | Shared GGUF cache with host-side `llama-server` |

## Run

```sh
RENDER_GID=$(stat -c %g /dev/dri/renderD128) docker compose up --build
```

Note: root [`../../run.sh`](../../run.sh) currently launches `infra/janas/docker-compose.yml` (`llama-modes` is commented out on line 167). Keep host-side thermal rails (CPU boost off, `amd-pstate-epp` `balance_performance`, ACPI `balanced`, Vega 7 OD SCLK cap `1500 MHz`, `amdgpu` `timeout_period=30`) on the host; the container cannot and should not modify host sysfs policies. Use [`../../temps.sh`](../../temps.sh) for quick CPU/GPU/fan/profile readouts.

## Probing reasoning effort

```sh
# 1. Non-thinking generation (immediate response, no thinking tokens)
curl -fsS http://localhost:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${LITELLM_MASTER_KEY:-sk-cloak-local}" \
  -d '{"model":"utility","messages":[{"role":"user","content":"2+2?"}],"reasoning_effort":"none","max_tokens":256}' \
  | jq '{reasoning: (.choices[0].message.reasoning_content // "" | length), content: .choices[0].message.content}'

# 2. Reasoning-enabled generation (includes reasoning_content)
curl -fsS http://localhost:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${LITELLM_MASTER_KEY:-sk-cloak-local}" \
  -d '{"model":"reason","messages":[{"role":"user","content":"2+2?"}],"reasoning_effort":"medium","max_tokens":256}' \
  | jq '{reasoning: (.choices[0].message.reasoning_content // "" | length), content: .choices[0].message.content}'
```

Compare `reasoning` length across `"none"` (`0` tokens), `"low"`, `"medium"`, and `"high"` on the same canonical role alias.

Use `code-fast` only when prioritizing throughput; it remains separate from `code` because repo-level coding quality has not been validated.
