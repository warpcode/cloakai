#!/usr/bin/env bash
# ==============================================================================
# Janas-LLM container entrypoint
# - Supports direct CLI pass-through for Janas binaries and shells.
# - Auto-downloads the configured catalog model via janas-get if missing.
# - Starts janas-server tuned for ~3.5-4 GB RAM via expert LRU cache capping.
# ==============================================================================
set -euo pipefail

# Unset wrapper-only JANAS_* env vars so Janas binaries do not warn about
# unrecognized environment variable names.
unset_wrapper_env() {
    unset JANAS_MODEL JANAS_MODEL_FILE JANAS_MODEL_NAME JANAS_CACHE_GIB \
          JANAS_KV JANAS_CTX JANAS_PARALLEL JANAS_HOST JANAS_PORT \
          JANAS_MONITOR JANAS_TEST_UI JANAS_AUTO_DOWNLOAD \
          JANAS_KEEP_DISK_DAY JANAS_NO_MTP JANAS_THINK JANAS_QUALITY \
          JANAS_RESERVE_GIB JANAS_ALLOW_ORIGIN
}

# Pass-through mode for helper/debug commands.
if [ $# -gt 0 ]; then
    case "$1" in
        janas-server|janas-get|janas-chat|janas-bench|janas-mcp|janas-gpu-check|jns_check|gguf2jns|lamq2jns|bash|sh|id)
            unset_wrapper_env
            exec "$@"
            ;;
    esac
fi

JANAS_MODELS="${JANAS_MODELS:-/models}"
JANAS_CACHE_DIR="${JANAS_CACHE_DIR:-/cache}"
JANAS_MODEL="${JANAS_MODEL:-qwen4-35b-a3b}"
JANAS_MODEL_NAME="${JANAS_MODEL_NAME:-qwen4-35b-a3b}"
JANAS_CACHE_GIB="${JANAS_CACHE_GIB:-3.0}"
JANAS_KV="${JANAS_KV:-k8v4}"
JANAS_CTX="${JANAS_CTX:-32768}"
JANAS_PARALLEL="${JANAS_PARALLEL:-1}"
JANAS_GPU="${JANAS_GPU:-0}"
JANAS_HOST="${JANAS_HOST:-0.0.0.0}"
JANAS_PORT="${JANAS_PORT:-8080}"
JANAS_MONITOR="${JANAS_MONITOR:-1}"
JANAS_TEST_UI="${JANAS_TEST_UI:-1}"
JANAS_AUTO_DOWNLOAD="${JANAS_AUTO_DOWNLOAD:-1}"
JANAS_KEEP_DISK_DAY="${JANAS_KEEP_DISK_DAY:-4}"
JANAS_NO_MTP="${JANAS_NO_MTP:-0}"

resolve_model_file() {
    if [ -n "${JANAS_MODEL_FILE:-}" ]; then
        printf '%s\n' "${JANAS_MODEL_FILE}"
        return
    fi

    case "${JANAS_MODEL}" in
        qwen4-35b-a3b-iq1m)
            printf '%s/qwen4-35b-a3b-unsloth-iq1m.jns\n' "${JANAS_MODELS}"
            ;;
        qwen4-35b-a3b-lamq-14.7)
            printf '%s/qwen4-35b-a3b-lamq-14.7.jns\n' "${JANAS_MODELS}"
            ;;
        qwen4-35b-a3b-lamq-19.1)
            printf '%s/qwen4-35b-a3b-lamq-19.1.jns\n' "${JANAS_MODELS}"
            ;;
        qwen4-35b-a3b-gsq)
            printf '%s/qwen4-35b-a3b-gsq-iq3xxs.jns\n' "${JANAS_MODELS}"
            ;;
        qwen4-35b-a3b)
            printf '%s/qwen4-35b-a3b-gq4km.jns\n' "${JANAS_MODELS}"
            ;;
        qwen4-35b-a3b-imatrix)
            printf '%s/qwen4-35b-a3b-q4km.jns\n' "${JANAS_MODELS}"
            ;;
        *)
            if [ -f "${JANAS_MODEL}" ]; then
                printf '%s\n' "${JANAS_MODEL}"
            else
                printf '%s/%s.jns\n' "${JANAS_MODELS}" "${JANAS_MODEL}"
            fi
            ;;
    esac
}

model_file="$(resolve_model_file)"

if [ ! -f "${model_file}" ]; then
    if [ "${JANAS_AUTO_DOWNLOAD}" = "1" ] && [ -n "${JANAS_MODEL}" ]; then
        get_args=("${JANAS_MODEL}" --jns --dir "${JANAS_MODELS}")
        if [ "${JANAS_NO_MTP}" = "1" ]; then
            get_args+=(--no-mtp)
        fi
        echo "[janas] Model file not found at ${model_file}; downloading ${JANAS_MODEL} via janas-get..."
        (unset_wrapper_env; exec janas-get "${get_args[@]}")
    fi
fi

if [ ! -f "${model_file}" ]; then
    echo "[janas] ERROR: model file not found: ${model_file}" >&2
    echo "[janas] Run: janas-get ${JANAS_MODEL} --jns --dir ${JANAS_MODELS}" >&2
    echo "[janas] Or set JANAS_MODEL_FILE to an existing .jns/.gguf path." >&2
    exit 1
fi

args=(
    "${model_file}"
    --host "${JANAS_HOST}"
    --port "${JANAS_PORT}"
    --name "${JANAS_MODEL_NAME}"
    --ctx "${JANAS_CTX}"
    --cache "${JANAS_CACHE_GIB}"
    --kv "${JANAS_KV}"
    --cache-dir "${JANAS_CACHE_DIR}"
    --keep-disk-day "${JANAS_KEEP_DISK_DAY}"
)

if [ -n "${JANAS_PARALLEL}" ]; then
    args+=(--parallel "${JANAS_PARALLEL}")
fi
if [ "${JANAS_GPU}" = "0" ]; then
    args+=(--no-gpu)
fi
if [ "${JANAS_NO_MTP}" = "1" ]; then
    args+=(--no-mtp)
fi
if [ "${JANAS_MONITOR}" = "1" ]; then
    args+=(--monitor)
fi
if [ "${JANAS_TEST_UI}" = "1" ]; then
    args+=(--test)
fi
if [ -n "${JANAS_API_KEY:-}" ]; then
    args+=(--api-key "${JANAS_API_KEY}")
fi
if [ -n "${JANAS_THINK:-}" ]; then
    args+=(--think "${JANAS_THINK}")
fi
if [ -n "${JANAS_QUALITY:-}" ]; then
    args+=(--quality "${JANAS_QUALITY}")
fi
if [ -n "${JANAS_LANGFIX:-}" ]; then
    args+=(--langfix "${JANAS_LANGFIX}")
fi
if [ -n "${JANAS_RESERVE_GIB:-}" ]; then
    args+=(--reserve "${JANAS_RESERVE_GIB}")
fi
if [ -n "${JANAS_ALLOW_ORIGIN:-}" ]; then
    IFS=',' read -r -a allow_origins <<< "${JANAS_ALLOW_ORIGIN}"
    for origin in "${allow_origins[@]}"; do
        origin="${origin#"${origin%%[![:space:]]*}"}"
        origin="${origin%"${origin##*[![:space:]]}"}"
        if [ -n "${origin}" ]; then
            args+=(--allow-origin "${origin}")
        fi
    done
fi

if [ $# -gt 0 ]; then
    args+=("$@")
fi

# Never log JANAS_API_KEY.
auth_state="disabled"
if [ -n "${JANAS_API_KEY:-}" ]; then
    auth_state="enabled"
fi

if [ -n "${MESA_SHADER_CACHE_DIR:-}" ]; then
    mkdir -p "${MESA_SHADER_CACHE_DIR}"
fi

echo "[janas] Starting janas-server: model=${model_file} name=${JANAS_MODEL_NAME} listen=${JANAS_HOST}:${JANAS_PORT} ctx=${JANAS_CTX} parallel=${JANAS_PARALLEL} cache=${JANAS_CACHE_GIB}GiB kv=${JANAS_KV} gpu=${JANAS_GPU} mtp_disabled=${JANAS_NO_MTP} auth=${auth_state} allow_origin=${JANAS_ALLOW_ORIGIN:-none}"

unset_wrapper_env
exec janas-server "${args[@]}"
