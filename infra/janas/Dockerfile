# syntax=docker/dockerfile:1
# ==============================================================================
# Janas-LLM container (prabanta-dev/janas) for Qwen4-35B-A3B in ~3.5-4 GB RAM
# ------------------------------------------------------------------------------
# Runs janas-server with NVMe O_DIRECT expert streaming and capped expert LRU
# cache (--cache 1.5 --kv k8v4 by default). Model weights (.jns) live on a host
# bind mount at /models so O_DIRECT works cleanly and blobs survive rebuilds.
#
# Build:
#   docker compose -f infra/janas/docker-compose.yml build
#
# Run (auto-downloads qwen4-35b-a3b-iq1m on first start, ~22.4 GB on disk):
#   docker compose -f infra/janas/docker-compose.yml up -d
# ==============================================================================
FROM ubuntu:26.04

ARG TARGETARCH
ARG JANAS_VERSION=v2026.12.16
ARG JANAS_UID=1000
ARG JANAS_GID=1000

# Minimal runtime deps: TLS + curl for downloads/healthcheck, Vulkan ICD loader
# and Mesa drivers for optional GPU checks via janas-gpu-check.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates \
      curl \
      libvulkan1 \
      mesa-vulkan-drivers \
 && rm -rf /var/lib/apt/lists/*

# Download and SHA-256-verify official Janas release + diagnostics archives.
RUN set -eux; \
    arch="${TARGETARCH:-$(dpkg --print-architecture)}"; \
    case "${arch}" in \
      amd64) JANAS_ARCH="x86_64" ;; \
      arm64) JANAS_ARCH="aarch64" ;; \
      *) echo "Unsupported TARGETARCH: ${arch}" >&2; exit 1 ;; \
    esac; \
    if [ "${JANAS_VERSION}" = "latest" ]; then \
      base_url="https://github.com/prabanta-dev/janas/releases/latest/download"; \
    else \
      base_url="https://github.com/prabanta-dev/janas/releases/download/${JANAS_VERSION}"; \
    fi; \
    mkdir -p /tmp/janas-dl /tmp/janas-diag /opt/janas/lib; \
    for tarball in "janas-linux-${JANAS_ARCH}.tar.gz" "janas-diag-linux-${JANAS_ARCH}.tar.gz"; do \
      curl -fsSL "${base_url}/${tarball}" -o "/tmp/janas-dl/${tarball}"; \
      curl -fsSL "${base_url}/${tarball}.sha256" -o "/tmp/janas-dl/${tarball}.sha256"; \
      (cd /tmp/janas-dl && sha256sum -c "${tarball}.sha256"); \
    done; \
    tar -xzf "/tmp/janas-dl/janas-linux-${JANAS_ARCH}.tar.gz" --strip-components=1 -C /opt/janas; \
    install -m 0755 /opt/janas/lib/*.so* /usr/local/lib/; \
    find /opt/janas -mindepth 1 -maxdepth 1 -type f -executable \
      -exec install -m 0755 {} /usr/local/bin/ \; ; \
    ldconfig; \
    tar -xzf "/tmp/janas-dl/janas-diag-linux-${JANAS_ARCH}.tar.gz" --strip-components=1 -C /tmp/janas-diag; \
    install -m 0755 /tmp/janas-diag/gpu_check /usr/local/bin/janas-gpu-check; \
    rm -rf /tmp/janas-dl /tmp/janas-diag /opt/janas

# Non-root runtime user owning the mount points (ubuntu:26.04 ships UID/GID 1000 as 'ubuntu').
RUN existing_user="$(id -un "${JANAS_UID}" 2>/dev/null || true)"; \
    if [ -n "${existing_user}" ]; then userdel -r "${existing_user}" || true; fi; \
    existing_group="$(getent group "${JANAS_GID}" | cut -d: -f1 || true)"; \
    if [ -n "${existing_group}" ]; then groupdel "${existing_group}" || true; fi; \
    groupadd --gid "${JANAS_GID}" janas \
 && useradd --uid "${JANAS_UID}" --gid "${JANAS_GID}" --create-home --shell /bin/bash janas \
 && mkdir -p /models /cache \
 && chown -R janas:janas /models /cache

COPY --chmod=0755 entrypoint.sh /usr/local/bin/entrypoint.sh

ENV JANAS_MODELS=/models \
    JANAS_CACHE_DIR=/cache \
    JANAS_MODEL=qwen4-35b-a3b \
    JANAS_MODEL_NAME=qwen4-35b-a3b \
    JANAS_CACHE_GIB=3.0 \
    JANAS_KV=k8v4 \
    JANAS_CTX=32768 \
    JANAS_PARALLEL=1 \
    JANAS_GPU=0 \
    JANAS_HOST=0.0.0.0 \
    JANAS_PORT=8080 \
    JANAS_MONITOR=1 \
    JANAS_TEST_UI=1 \
    JANAS_AUTO_DOWNLOAD=1 \
    JANAS_KEEP_DISK_DAY=4 \
    JANAS_NO_MTP=0

USER janas
WORKDIR /models

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${JANAS_PORT}/health" || exit 1

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD []
