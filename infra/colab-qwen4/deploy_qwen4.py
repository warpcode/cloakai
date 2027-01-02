#!/usr/bin/env python3
"""Minimal self-healing Colab deployer for Qwen4-35B-A3B (6-rule loop).

  1. if idle >= 60 min       -> colab stop (zero cost, wakes on next POST)
  2. if no session           -> adopt a matching untracked runtime, else create:
                                Public API if --gcp-project set (premium GPUs),
                                otherwise colab new --gpu L4 (fallback to T4 High-RAM; --gpu CPU omits --gpu)
  3. if no binary/model      -> install cuda-12.8 llama-server + HF Xet GGUF
  4. if server not running   -> start llama-server on :18080 (full GPU on L4/T4)
  5. if port not forwarded   -> ssh -N -L via colab ssh --proxy-mode --force
  6. if broken (N failures)  -> colab stop + rebuild from rule 2

Real-activity idle detection uses a local HTTP Activity Gate on --local-port:
only POST inference requests reset the idle timer or wake a sleeping VM.
Health checks hit the internal SSH tunnel port directly and never reset idle.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import dataclasses
import importlib.util
import json
import os
import queue
import re
import select
import shlex
import shutil
import signal
import socket
import socketserver
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

DEFAULT_REPO = "unsloth/Qwen4-35B-A3B-GGUF"
MODEL_ALIAS = "Qwen4-35B-A3B"
DEFAULT_WORK_DIR = Path("/content")
DEFAULT_REMOTE_PORT = 18080
DEFAULT_REMOTE_SCRIPT = "/content/deploy_qwen4.py"
DEFAULT_REMOTE_TOKEN = "/content/.hf_token"
GITHUB_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases"
SESSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# `colab new` can legitimately take 1-3 min plus internal retries/backoff.
SESSION_CREATE_TIMEOUT = 300.0
_COLAB_SESSION_LINE_RE = re.compile(r"^\[([^\]]+)\]\s+([^\s|]+)\s*\|")
# Request --high-mem only for T4 and CPU runtimes. Other accelerators either
# only offer one shape (L4) or reject/fail to allocate shape=hm (G4/A100/H100).
_HIGH_MEM_GPUS = frozenset({"T4"})

# Verified Hugging Face directory globs inside unsloth/Qwen4-35B-A3B-GGUF.
# Shard 1 holds model+experts; shard 2 holds the ~11 GB IQ4_NL engram table.
QUANTS: dict[str, tuple[str, ...]] = {
    "iq1-m": ("UD-IQ1_M/*.gguf",),
    "iq2-xxs": ("UD-IQ2_XXS/*.gguf",),
    "iq2-m": ("UD-IQ2_M/*.gguf",),
    "iq3-xxs": ("UD-IQ3_XXS/*.gguf",),
    "iq4-xs": ("UD-IQ4_XS/*.gguf",),
    "iq4-nl": ("UD-IQ4_NL/*.gguf",),
    "q3-k-xl": ("UD-Q3_K_XL/*.gguf",),
    "q4-k-m": ("UD-Q4_K_M/*.gguf",),
}

# Verified live on Colab T4 (15 GiB VRAM, 51 GiB High-RAM):
# UD-IQ2_XXS shard 1 (~12 GiB) fits 100% in VRAM with engram on CPU RAM.
T4_CPU_MOE: dict[str, tuple[int, int]] = {
    "iq1-m": (0, 0),
    "iq2-xxs": (0, 0),
    "iq2-m": (6, 1024),
    "iq3-xxs": (12, 1024),
    "iq4-xs": (24, 1024),
    "iq4-nl": (28, 1024),
    "q3-k-xl": (20, 1024),
    "q4-k-m": (32, 1024),
}


def _log(msg: str) -> None:
    print(f"[qwen4] {msg}", flush=True)


def _run(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    check: bool = True,
    capture: bool = False,
    timeout: int | None = None,
    input_data: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        env=env,
        check=check,
        text=True,
        input=input_data,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        timeout=timeout,
    )


def _fmt_err(exc: Exception) -> str:
    if not isinstance(exc, subprocess.CalledProcessError):
        return str(exc)
    out = [f"exit {exc.returncode}: {exc.cmd!r}"]
    for label, raw in (("stderr", exc.stderr), ("stdout", exc.stdout)):
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else (raw or "")
        if text.strip():
            out.append(f"--- {label} ---\n" + "\n".join(text.strip().splitlines()[-15:]))
    return "\n".join(out)


def _is_allocation_refused(exc: Exception) -> bool:
    """True when `colab new` failed with HTTP 412 precondition failed."""
    texts = [str(exc)]
    if isinstance(exc, subprocess.CalledProcessError):
        for raw in (exc.stdout, exc.stderr):
            if raw:
                texts.append(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw)
    text = "\n".join(texts).lower()
    return "allocation refused" in text or "precondition failed" in text


def _find_colab_python() -> str | None:
    """Return the interpreter used by the installed `colab` CLI entry point."""
    exe = shutil.which("colab")
    if not exe:
        return None
    try:
        first = Path(exe).read_text("utf-8", "replace").splitlines()[0]
    except (OSError, IndexError):
        return None
    if not first.startswith("#!"):
        return None
    parts = shlex.split(first[2:].strip())
    if not parts:
        return None
    candidate = parts[0]
    if Path(candidate).name == "env" and len(parts) > 1:
        candidate = shutil.which(parts[1]) or ""
    return candidate if candidate and Path(candidate).exists() else None


def _colab_helper_cmd(helper_args: list[str]) -> list[str] | None:
    py = _find_colab_python()
    if not py:
        return None
    return [py, str(Path(__file__).resolve()), "--colab-helper", *helper_args]


def _colab_helper_main(argv: list[str]) -> int:
    """Internal helper run under the Colab CLI's venv Python.

    Workarounds for the tunnel assignment endpoint's ~30s 503 timeout:
      attach  adopt an untracked runtime (e.g. one started from the web UI)
      create  allocate through the async Public API (colaboratory.googleapis.com)
    """
    import sys
    import uuid

    parser = argparse.ArgumentParser(prog="deploy_qwen4.py --colab-helper")
    sub = parser.add_subparsers(dest="cmd", required=True)
    attach_p = sub.add_parser("attach")
    attach_p.add_argument("--name", required=True)
    attach_p.add_argument("--gpu", required=True)
    attach_p.add_argument("--high-mem", action="store_true")
    create_p = sub.add_parser("create")
    create_p.add_argument("--name", required=True)
    create_p.add_argument("--gpu", required=True)
    create_p.add_argument("--project", required=True)
    create_p.add_argument("--high-mem", action="store_true")
    create_p.add_argument("--wait", type=float, default=300.0)
    args = parser.parse_args(argv)

    try:
        from colab_cli.auth import AuthProvider, get_credentials
        from colab_cli.client import Client, Prod
        from colab_cli.state import SessionState, StateStore
    except Exception as exc:
        print(f"colab_cli unavailable: {exc}", file=sys.stderr)
        return 1

    try:
        session = get_credentials(AuthProvider.OAUTH2)
        client = Client(Prod(), session)
        store = StateStore()
    except Exception as exc:
        print(f"Colab CLI auth/state error: {exc}", file=sys.stderr)
        return 1

    gpu = args.gpu.strip().upper()
    cpu = gpu in ("", "CPU", "NONE")

    def _matches(a) -> bool:
        if cpu:
            if a.accelerator.value.upper() not in ("", "NONE"):
                return False
        elif a.accelerator.value.upper() != gpu:
            return False
        if args.high_mem and (cpu or gpu == "T4"):
            return a.machine_shape.name == "HIGH_RAM"
        return True

    def _session_for(a) -> SessionState:
        p = a.runtime_proxy_info
        return SessionState(
            name=args.name,
            token=p.token,
            url=p.url,
            endpoint=a.endpoint,
            token_expires_at=p.expires_at(),
            variant=a.variant.name,
            accelerator=a.accelerator.value,
            machine_shape=a.machine_shape.name,
        )

    def _register_from_tunnel(runtime_url: str) -> str | None:
        for _ in range(10):
            try:
                assignments = client.list_assignments()
            except Exception as exc:
                print(f"Listing Colab assignments failed: {exc}", file=sys.stderr)
                assignments = []
            for a in assignments:
                if a.runtime_proxy_info.url.rstrip("/") == runtime_url.rstrip("/"):
                    store.add(_session_for(a))
                    return a.endpoint
            time.sleep(2)
        return None

    if args.cmd == "attach":
        try:
            assignments = client.list_assignments()
        except Exception as exc:
            print(f"Listing Colab assignments failed: {exc}", file=sys.stderr)
            return 1
        tracked = {s.endpoint for s in store.list().values()}
        candidates = [
            a for a in assignments if a.endpoint not in tracked and _matches(a)
        ]
        if not candidates:
            print(f"No untracked {args.gpu} assignment found.", file=sys.stderr)
            return 4
        if len(candidates) > 1:
            print(
                f"Multiple untracked {args.gpu} assignments found: "
                + ", ".join(a.endpoint for a in candidates),
                file=sys.stderr,
            )
            return 5
        chosen = candidates[0]
        store.add(_session_for(chosen))
        print(f"ATTACHED {chosen.endpoint}", flush=True)
        return 0

    api = "https://colaboratory.googleapis.com/v1beta/"

    def _call(method: str, path: str, *, timeout: float = 60.0, **kwargs):
        headers = {"x-goog-user-project": args.project}
        r = session.request(method, api + path, headers=headers, timeout=timeout, **kwargs)
        try:
            body = r.json()
        except ValueError:
            body = {}
        if not r.ok:
            err = body.get("error", {}) if isinstance(body, dict) else {}
            raise RuntimeError(
                f"HTTP {r.status_code} {err.get('status', '')}: "
                f"{str(err.get('message', r.text))[:400]}"
            )
        return body

    def _delete_runtime(rid: str) -> None:
        try:
            _call("DELETE", f"runtimes/{rid}", params={"allowMissing": "true"})
        except Exception as exc:
            print(
                f"WARNING: could not delete Colab API runtime {rid}: {exc}",
                file=sys.stderr,
            )

    rid = f"qwen4-{uuid.uuid4().hex[:12]}"
    created = False
    try:
        specs_body = _call("GET", "runtimespecs")
        specs = [
            s
            for s in specs_body.get("runtimeSpecs", [])
            if s.get("eligible")
            and str((s.get("key") or {}).get("accelerator", "")).upper() == gpu
        ]
        if not specs:
            print(
                f"No eligible Public API runtime spec for {args.gpu} "
                f"(project {args.project}).",
                file=sys.stderr,
            )
            return 1
        preferred_shape = "SHAPE_HIGHMEM" if args.high_mem else "SHAPE_STANDARD"
        specs.sort(
            key=lambda s: (
                (s.get("key") or {}).get("variant") != "VARIANT_GPU",
                (s.get("key") or {}).get("shape") != preferred_shape,
            )
        )
        spec_key = specs[0]["key"]
        started = time.monotonic()
        op = _call(
            "POST",
            "runtimes",
            params={"runtimeId": rid, "requestId": str(uuid.uuid4())},
            json={"runtimeSpec": spec_key},
        )
        created = True
        while not op.get("done"):
            if time.monotonic() - started > args.wait:
                raise RuntimeError(f"timed out after {args.wait:.0f}s waiting for {args.gpu}")
            op_name = op.get("name")
            if not op_name:
                raise RuntimeError("Public API returned an operation without a name")
            tick = time.monotonic()
            op = _call("GET", f"{op_name}:wait", params={"timeout": "30s"})
            if not op.get("done") and time.monotonic() - tick < 5:
                time.sleep(5)
        if op.get("error"):
            err = op["error"]
            details = [
                d.get("reason")
                for d in err.get("details", [])
                if isinstance(d, dict) and d.get("reason")
            ]
            msg = err.get("message") or ""
            reason_text = ", ".join(details) or msg[:300]
            print(f"Colab Public API error for {args.gpu}: {reason_text}", file=sys.stderr)
            if created:
                _delete_runtime(rid)
            if "NO_RUNTIMES" in reason_text or "NO_RUNTIMES" in msg:
                return 3
            return 1
        runtime = _call("GET", f"runtimes/{rid}")
        info = runtime.get("connectionInfo") or {}
        url = str(info.get("url", "")).rstrip("/")
        if not url:
            raise RuntimeError("Public API runtime has no connection URL")
        endpoint = _register_from_tunnel(url)
        if not endpoint:
            raise RuntimeError(
                "runtime started but did not appear in tunnel assignments"
            )
        print(f"READY {endpoint}", flush=True)
        return 0
    except Exception as exc:
        print(f"Public API allocation failed for {args.gpu}: {exc}", file=sys.stderr)
        if created:
            _delete_runtime(rid)
        return 1


def parse_colab_sessions(text: str) -> list[tuple[str, str]]:
    """Parse `colab sessions` output into ``(local_name, endpoint)`` pairs.

    Locally-tracked sessions appear as ``[name] endpoint | ...`` while
    server-side assignments with no local state (orphans) appear as
    ``[?] endpoint | ...``.
    """
    sessions: list[tuple[str, str]] = []
    for line in text.splitlines():
        m = _COLAB_SESSION_LINE_RE.match(line.strip())
        if m:
            sessions.append((m.group(1), m.group(2)))
    return sessions


def _http_ok(url: str, timeout: float = 3.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _tail(path: Path, n: int = 30) -> str:
    try:
        return "\n".join(path.read_text("utf-8", "replace").splitlines()[-n:])
    except OSError:
        return ""


def _validate_session(name: str) -> str:
    cleaned = name.strip()
    if not SESSION_RE.match(cleaned):
        raise ValueError(f"Invalid session name: {name!r}")
    return cleaned


def _is_cpu_gpu(gpu: str) -> bool:
    """Return True when the requested Colab runtime is CPU-only."""
    return gpu.strip().upper() in ("", "CPU", "NONE")


def _uses_high_mem(gpu: str, high_mem: bool) -> bool:
    """Return True when `--high-mem` should be passed for this runtime."""
    return high_mem and (_is_cpu_gpu(gpu) or gpu.strip().upper() in _HIGH_MEM_GPUS)


def default_quant_for_gpu(gpu: str) -> str:
    """Default quant tier: UD-IQ4_XS on L4/T4/CPU, UD-IQ4_NL on higher GPUs."""
    upper = gpu.strip().upper()
    if upper in ("", "CPU", "NONE", "T4", "L4"):
        return "iq4-xs"
    return "iq4-nl"


def _parse_cuda_ver(text: str) -> tuple[int, int] | None:
    m = re.search(r"(?:CUDA Version:|release)\s*(\d+)\.(\d+)", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def detect_gpu() -> tuple[str, int, float, int, int]:
    """Return (gpu_name, vram_mib, ram_gib, cuda_major, cuda_minor)."""
    ram_gib = 0.0
    try:
        m = re.search(r"^MemTotal:\s+(\d+)\s+kB", Path("/proc/meminfo").read_text(), re.M)
        if m:
            ram_gib = round(int(m.group(1)) / (1024 * 1024), 1)
    except OSError:
        pass

    name, vram_mib, cuda = "CPU", 0, (12, 0)
    if shutil.which("nvidia-smi"):
        p = _run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            check=False, capture=True, timeout=15,
        )
        if p.returncode == 0 and p.stdout.strip():
            parts = [x.strip() for x in p.stdout.splitlines()[0].split(",", 1)]
            if len(parts) == 2:
                name, vram_mib = parts[0], int(float(parts[1]))
        p = _run(["nvidia-smi"], check=False, capture=True, timeout=15)
        if p.returncode == 0 and (ver := _parse_cuda_ver(p.stdout)):
            cuda = ver
    return name, vram_mib, ram_gib, cuda[0], cuda[1]


def select_cuda_release(
    releases: list[dict[str, Any]] | dict[str, Any],
    cuda_major: int = 12,
    cuda_minor: int = 0,
) -> tuple[str, str | None]:
    """Pick the highest Ubuntu x64 CUDA tarball <= host driver (avoids PTX errors)."""
    items = [releases] if isinstance(releases, dict) else [
        r for r in releases if isinstance(r, dict) and len(r.get("assets") or []) > 5
    ]
    primary_re = re.compile(r"^llama-.*ubuntu.*cuda.*x64.*\.tar\.gz$", re.I)
    host_ver = (cuda_major, cuda_minor)

    for rel in items:
        assets = rel.get("assets") or []
        cands: list[tuple[tuple[int, int], str, str]] = []
        for a in assets:
            n, u = str(a.get("name") or ""), str(a.get("browser_download_url") or "")
            low = n.lower()
            if not n or not u or low.startswith("cudart-") or "arm64" in low or "aarch64" in low:
                continue
            if not primary_re.search(n):
                continue
            m = re.search(r"cuda-(\d+)(?:\.(\d+))?", n, re.I)
            ver = (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)
            cands.append((ver, n, u))
        if not cands:
            continue
        compat = [c for c in cands if c[0] <= host_ver]
        ver, cname, curl = max(compat, key=lambda c: c[0]) if compat else min(cands, key=lambda c: c[0])
        tag = f"{ver[0]}.{ver[1]}" if ver[1] else str(ver[0])
        cudart = None
        for pat in (rf"^cudart-.*ubuntu.*cuda-{re.escape(tag)}.*x64.*\.tar\.gz$", r"^cudart-.*ubuntu.*cuda.*x64.*\.tar\.gz$"):
            rx = re.compile(pat, re.I)
            for a in assets:
                an, au = str(a.get("name") or ""), str(a.get("browser_download_url") or "")
                if "arm64" not in an.lower() and "aarch64" not in an.lower() and rx.search(an):
                    cudart = au
                    break
            if cudart:
                break
        return curl, cudart
    raise RuntimeError("No compatible Ubuntu x64 CUDA llama.cpp release tarball found.")


def _fetch_and_extract(url: str, dest: Path) -> None:
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tf:
        tar_path = Path(tf.name)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "cloakai-qwen4/1.0"})
        with urllib.request.urlopen(req, timeout=300) as r, tar_path.open("wb") as out:
            shutil.copyfileobj(r, out)
        with tarfile.open(tar_path, "r:gz") as arc:
            if sys.version_info >= (3, 12):
                arc.extractall(dest, filter="data")
            else:
                arc.extractall(dest)
    finally:
        tar_path.unlink(missing_ok=True)


def _install_llama(work_dir: Path, cuda_major: int, cuda_minor: int) -> Path:
    bin_dir = work_dir / "bin"
    binary = bin_dir / "llama-server"
    if binary.is_file() and os.access(binary, os.X_OK):
        return binary

    req = urllib.request.Request(GITHUB_RELEASES_API, headers={"Accept": "application/vnd.github+json", "User-Agent": "cloakai-qwen4/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        releases = json.loads(r.read().decode("utf-8"))
    primary_url, cudart_url = select_cuda_release(releases, cuda_major, cuda_minor)
    _log(f"Downloading llama-server: {primary_url}")

    with tempfile.TemporaryDirectory(dir=str(work_dir)) as tmp:
        ext = Path(tmp)
        _fetch_and_extract(primary_url, ext)
        if cudart_url:
            _log(f"Downloading CUDA runtime: {cudart_url}")
            _fetch_and_extract(cudart_url, ext)
        bin_dir.mkdir(parents=True, exist_ok=True)
        for root, _, files in os.walk(ext):
            for f in files:
                if f == "llama-server" or ".so" in f:
                    src, dst = Path(root) / f, bin_dir / f
                    dst.unlink(missing_ok=True)
                    if src.is_symlink():
                        os.symlink(os.readlink(src), dst)
                    else:
                        shutil.copy2(src, dst)
                        if f == "llama-server":
                            dst.chmod(dst.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if not binary.is_file():
        raise RuntimeError(f"llama-server missing after extract in {bin_dir}")
    return binary


def _is_hf_401(exc: Exception) -> bool:
    resp = getattr(exc, "response", None)
    if getattr(resp, "status_code", None) == 401:
        return True
    s = str(exc).lower()
    return "401" in s or "unauthorized" in s


def download_model(quant: str, models_dir: Path, hf_token: str | None = None) -> Path:
    """Download Qwen4 GGUF via HF Xet, retrying anonymously on expired-token 401."""
    if quant not in QUANTS:
        raise ValueError(f"Unknown quant {quant!r}; choose from {sorted(QUANTS)}")
    if importlib.util.find_spec("hf_xet") is None or importlib.util.find_spec("huggingface_hub") is None:
        _run([sys.executable, "-m", "pip", "install", "-q", "-U", "huggingface_hub", "hf-xet"])
    os.environ["HF_XET_HIGH_PERFORMANCE"] = "1"
    from huggingface_hub import snapshot_download  # type: ignore[import-not-found]

    target = models_dir / quant
    target.mkdir(parents=True, exist_ok=True)
    patterns = list(QUANTS[quant])
    _log(f"Downloading {DEFAULT_REPO} ({patterns[0]}) -> {target}")
    try:
        snapshot_download(repo_id=DEFAULT_REPO, allow_patterns=patterns, local_dir=str(target), token=hf_token)
    except Exception as exc:
        if hf_token and _is_hf_401(exc):
            _log("WARNING: HF_TOKEN rejected with 401; retrying anonymously for public repo...")
            snapshot_download(repo_id=DEFAULT_REPO, allow_patterns=patterns, local_dir=str(target), token=False)
        else:
            raise
    shards = sorted(target.rglob("*.gguf"))
    first = [p for p in shards if re.search(r"-00001-of-\d+\.gguf$", p.name)]
    if not shards:
        raise RuntimeError(f"No .gguf files found in {target}")
    return first[0] if first else shards[0]


def ensure_installed(quant: str = "iq4-xs", work_dir: Path = DEFAULT_WORK_DIR, hf_token: str | None = None) -> tuple[Path, Path]:
    """Install llama-server and download the quant in parallel."""
    work_dir.mkdir(parents=True, exist_ok=True)
    name, vram_mib, ram_gib, cmaj, cmin = detect_gpu()
    _log(f"Hardware: {name} ({vram_mib} MiB VRAM, {ram_gib:.1f} GiB RAM, CUDA {cmaj}.{cmin})")
    if 13000 <= vram_mib < 21000 and ram_gib < 24.0:
        _log("WARNING: T4 Standard RAM (<24 GiB) is tight; use --high-mem.")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_bin = pool.submit(_install_llama, work_dir, cmaj, cmin)
        f_mod = pool.submit(download_model, quant, work_dir / "models", hf_token)
        return f_bin.result(), f_mod.result()


def is_server_running(port: int = DEFAULT_REMOTE_PORT) -> bool:
    return _http_ok(f"http://127.0.0.1:{port}/health", timeout=2.0)


def _stop_stale_llama_servers(wait_seconds: float = 5.0) -> None:
    """Terminate leftover llama-server processes when /health is not responding."""
    me = os.getpid()
    targets: list[int] = []
    try:
        entries = list(Path("/proc").iterdir())
    except OSError:
        return
    for entry in entries:
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == me:
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        parts = [p.decode("utf-8", "replace") for p in raw.split(b"\0") if p]
        if not parts or Path(parts[0]).name != "llama-server":
            continue
        targets.append(pid)

    if not targets:
        return

    _log(f"Terminating stale llama-server process(es): {targets}")
    for pid in targets:
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass

    def _alive(pid: int) -> bool:
        try:
            state = Path(f"/proc/{pid}/stat").read_text("utf-8", "replace").rsplit(")", 1)[1].split()[0]
            return state != "Z"
        except (OSError, IndexError):
            return False

    deadline = time.monotonic() + wait_seconds
    remaining = [pid for pid in targets if _alive(pid)]
    while remaining and time.monotonic() < deadline:
        time.sleep(0.2)
        remaining = [pid for pid in remaining if _alive(pid)]
    for pid in remaining:
        try:
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    if remaining:
        _log(f"Force-killed stale llama-server process(es): {remaining}")
    time.sleep(0.5)


def _llama_flags(binary: Path, env: dict[str, str]) -> set[str]:
    p = _run([str(binary), "--help"], env=env, check=False, capture=True, timeout=15)
    return set(re.findall(r"(?<!\w)(--[a-zA-Z0-9-]+|-[a-zA-Z]{1,4})(?=[\s,=]|$)", (p.stdout or "") + (p.stderr or "")))


def _is_cuda_oom(log_text: str) -> bool:
    """Detect llama.cpp CUDA allocation failures that offloading more MoE can fix."""
    low = log_text.lower()
    return any(
        needle in low
        for needle in (
            "out of memory",
            "cudamalloc failed",
            "failed to allocate cuda",
            "failed to allocate compute",
            "failed to allocate cuda0 buffer",
        )
    )


def _is_spec_failure(log_text: str) -> bool:
    """Detect speculative-decoding setup failures so we can retry without it."""
    low = log_text.lower()
    return any(
        needle in low
        for needle in (
            "speculative",
            "spec-type",
            "draft-mtp",
            "draft model",
            "ngram",
        )
    )


def _is_colab_connection_lost(line: str) -> bool:
    """Detect transient/lost Colab runtime connections from `colab exec`."""
    low = line.lower()
    return any(
        marker in low
        for marker in (
            "connection was lost",
            "session appears to be lost",
            "kernel died before the code finished",
            "kernel was restarted",
        )
    )


def _next_oom_fallback(
    n_cpu_moe: int,
    cache_mib: int,
    ctx: int,
    parallel: int,
    can_offload_moe: bool,
) -> tuple[int, int, int, int] | None:
    """Next conservative flags after OOM: offload more MoE, then drop MoE cache.

    Context size and parallel slots are intentionally preserved.
    """
    if can_offload_moe and n_cpu_moe < 64:
        return min(64, max(8, n_cpu_moe + 8)), 0, ctx, parallel
    if cache_mib > 0:
        return n_cpu_moe, 0, ctx, parallel
    return None


def _stream_file_lines(path: Path, stop: threading.Event) -> None:
    """Print lines appended to `path` as they arrive until `stop` is set."""
    try:
        fh = path.open("r", encoding="utf-8", errors="replace")
    except OSError:
        return
    with fh:
        buf = ""
        while True:
            chunk = fh.read()
            if chunk:
                buf += chunk
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    if line.strip():
                        _log(f"  [llama] {line}")
                if stop.is_set():
                    rest = fh.read()
                    buf += rest
                    for line in buf.splitlines():
                        if line.strip():
                            _log(f"  [llama] {line}")
                    return
                continue
            if stop.is_set():
                if buf.strip():
                    _log(f"  [llama] {buf.strip()}")
                return
            time.sleep(0.2)


def start_server(
    quant: str,
    binary: Path,
    model: Path,
    port: int = DEFAULT_REMOTE_PORT,
    ctx_size: int | None = None,
    parallel: int | None = None,
    work_dir: Path = DEFAULT_WORK_DIR,
    ready_timeout: int = 600,
    load_mode: str = "mmap",
    moe_cache_warmup: str = "on",
    spec_types: str = "draft-mtp,ngram-simple",
    spec_draft_n_max: int | None = None,
) -> int:
    """Start llama-server detached with hardware-tuned flags and wait for /health.

    If CUDA runs out of memory while reserving compute buffers, retry with more
    MoE layers offloaded to CPU RAM while preserving context size and parallelism.
    """
    gpu_name, vram_mib, _, _, _ = detect_gpu()
    is_cpu = vram_mib <= 0 or gpu_name.strip().upper() == "CPU"
    # Qwen4-35B-A3B has a native 1M context; the shared q4_0 KV pool is only
    # ~5.6 KiB/token, so 512k costs ~2.8 GiB regardless of parallel slots.
    # T4 stays at 256k: its measured ~2 GiB free VRAM can't absorb +1.4 GiB.
    if vram_mib >= 36000:
        ctx, n_cpu_moe, cache_mib, ctk, ctv, offload_engram = 524288, 0, 0, "q8_0", "q8_0", vram_mib < 60000
    elif vram_mib >= 21000:
        ctx, n_cpu_moe, cache_mib, ctk, ctv, offload_engram = 524288, 8, 2048, "q4_0", "q4_0", True
    elif vram_mib >= 13000:
        n_cpu_moe, cache_mib = T4_CPU_MOE.get(quant, (6, 1024))
        ctx, ctk, ctv, offload_engram = 262144, "q4_0", "q4_0", True
    else:
        ctx, n_cpu_moe, cache_mib, ctk, ctv, offload_engram = 32768, 0, 0, "q4_0", "q4_0", not is_cpu

    # --kv-unified shares one KV pool across slots, so extra parallel slots
    # cost compute buffers, not KV memory; keep np high on GPU tiers.
    if parallel is not None:
        effective_parallel = parallel
    elif vram_mib >= 21000:
        effective_parallel = 4
    elif vram_mib >= 13000:
        effective_parallel = 2
    else:
        effective_parallel = 1
    ctx = ctx_size or ctx
    cpu_threads = max(1, min(6, os.cpu_count() or 6))
    # CPU prompt processing benefits from all SMT threads plus a larger ubatch;
    # generation stays at 6 threads to avoid SMT contention.
    cpu_batch_threads = max(1, min(8, os.cpu_count() or cpu_threads)) if is_cpu else cpu_threads

    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = f"{binary.parent}:{env.get('LD_LIBRARY_PATH', '')}".rstrip(":")
    if moe_cache_warmup == "off":
        # Filling the GPU MoE cache up front from mmap can add minutes to startup.
        env["LLAMA_MOE_CACHE_WARMUP"] = "0"
    else:
        env.pop("LLAMA_MOE_CACHE_WARMUP", None)
    flags = _llama_flags(binary, env)
    can_offload_moe = "--n-cpu-moe" in flags
    use_fit = not is_cpu and "--moe-cache-fit" in flags
    spec_type = spec_types if "--spec-type" in flags and spec_types not in ("", "none") else None

    def _build_cmd(
        n_cpu_moe: int,
        cache_mib: int,
        ctx_len: int,
        n_parallel: int,
        *,
        fit: bool,
        spec: str | None,
    ) -> list[str]:
        cmd = [
            str(binary), "-m", str(model), "--host", "127.0.0.1", "--port", str(port),
            "--ctx-size", str(ctx_len),
            "--cache-type-k", ctk, "--cache-type-v", ctv,
        ]
        if "--alias" in flags:
            cmd.extend(["--alias", MODEL_ALIAS])
        elif "-a" in flags:
            cmd.extend(["-a", MODEL_ALIAS])
        # --moe-cache-fit needs to pick GPU layer count itself; an explicit
        # -ngl makes its memory fitting abort. CPU-only runtimes stay on CPU.
        if not fit and not is_cpu:
            cmd.extend(["-ngl", "99"])
        # mmap keeps startup fast (host experts are not read until needed);
        # `none` pins/loads the whole model up front, which can add minutes.
        if "--load-mode" in flags and load_mode != "auto":
            cmd.extend(["--load-mode", load_mode])
        if "--lazy-mode" in flags and load_mode != "auto":
            cmd.extend(["--lazy-mode", "on" if load_mode == "mmap" else "off"])
        if "-fa" in flags:
            cmd.extend(["-fa", "on"])
        if "-np" in flags:
            cmd.extend(["-np", str(n_parallel)])
        elif "--parallel" in flags:
            cmd.extend(["--parallel", str(n_parallel)])
        if n_parallel > 1 and "--kv-unified" in flags:
            cmd.append("--kv-unified")
        # --fit/--moe-cache-fit manages tensor placement itself and aborts if
        # tensor_buft_overrides was set by the user.
        if offload_engram and not fit and "-ot" in flags:
            cmd.extend(["-ot", "per_layer_token_embd=CPU"])
        if "--threads" in flags:
            cmd.extend(["--threads", str(cpu_threads)])
        elif "-t" in flags:
            cmd.extend(["-t", str(cpu_threads)])
        if "--threads-batch" in flags:
            cmd.extend(["--threads-batch", str(cpu_batch_threads)])
        elif "-tb" in flags:
            cmd.extend(["-tb", str(cpu_batch_threads)])
        if is_cpu:
            if "--batch-size" in flags:
                cmd.extend(["--batch-size", "2048"])
            elif "-b" in flags:
                cmd.extend(["-b", "2048"])
            if "--ubatch-size" in flags:
                cmd.extend(["--ubatch-size", "2048"])
            elif "-ub" in flags:
                cmd.extend(["-ub", "2048"])
        elif vram_mib >= 13000:
            if "--ubatch-size" in flags:
                cmd.extend(["--ubatch-size", "1024"])
            elif "-ub" in flags:
                cmd.extend(["-ub", "1024"])
        if "--no-reasoning-preserve" in flags:
            cmd.append("--no-reasoning-preserve")
        if "--no-warmup" in flags:
            cmd.append("--no-warmup")
        if "--metrics" in flags:
            cmd.append("--metrics")
        if spec and "--spec-type" in flags:
            cmd.extend(["--spec-type", spec])
            if spec_draft_n_max is not None and "--spec-draft-n-max" in flags:
                cmd.extend(["--spec-draft-n-max", str(spec_draft_n_max)])
        if fit and "--moe-cache-fit" in flags:
            cmd.append("--moe-cache-fit")
            if "--moe-cache-cpu-share" in flags:
                cmd.extend(["--moe-cache-cpu-share", "0.5"])
        if not fit:
            if n_cpu_moe > 0 and can_offload_moe:
                cmd.extend(["--n-cpu-moe", str(n_cpu_moe)])
            if n_cpu_moe > 0 and cache_mib > 0 and "--moe-cache-mib" in flags:
                cmd.extend(["--moe-cache-mib", str(cache_mib)])
        return cmd

    log_path = work_dir / "llama-server.log"
    no_progress: tuple[int, int, int, int] | None = None
    for attempt in range(1, 9):
        cmd = _build_cmd(n_cpu_moe, cache_mib, ctx, effective_parallel, fit=use_fit, spec=spec_type)
        _log(f"Starting llama-server: {' '.join(cmd)}")
        t0 = time.monotonic()
        with log_path.open("wb") as logf:
            proc = subprocess.Popen(cmd, env=env, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
        tail_stop = threading.Event()
        tail_thread = threading.Thread(target=_stream_file_lines, args=(log_path, tail_stop), daemon=True)
        tail_thread.start()
        exited: int | None = None
        timed_out = False
        try:
            deadline = time.monotonic() + ready_timeout
            while time.monotonic() < deadline:
                code = proc.poll()
                if code is not None:
                    exited = code
                    break
                if is_server_running(port):
                    moe_desc = "fit" if use_fit else str(n_cpu_moe)
                    _log(
                        f"llama-server ready in {time.monotonic() - t0:.1f}s "
                        f"(pid={proc.pid}, port={port}, n_cpu_moe={moe_desc}, ctx={ctx}, "
                        f"np={effective_parallel}, fit={use_fit}, spec={spec_type or 'none'})"
                    )
                    return proc.pid
                time.sleep(0.5)
            timed_out = exited is None
            if timed_out:
                try:
                    proc.kill()
                except OSError:
                    pass
        finally:
            tail_stop.set()
            tail_thread.join(timeout=2.0)
        if timed_out:
            raise TimeoutError(f"llama-server did not become healthy in {ready_timeout}s:\n{_tail(log_path)}")
        tail = _tail(log_path)
        if spec_type and _is_spec_failure(tail) and "--spec-type" in flags:
            _log(f"llama-server speculative decoding failed ({spec_type}); retrying without speculative decoding")
            spec_type = None
            continue
        nxt = _next_oom_fallback(n_cpu_moe, cache_mib, ctx, effective_parallel, can_offload_moe) if _is_cuda_oom(tail) else None
        if use_fit and _is_cuda_oom(tail) and can_offload_moe:
            use_fit = False
            n_cpu_moe = min(64, max(n_cpu_moe + 8, 32))
            cache_mib = 0
            _log(
                f"llama-server OOM with --moe-cache-fit (ctx={ctx}, np={effective_parallel}); "
                f"retrying manual n_cpu_moe={n_cpu_moe}, cache=0MiB"
            )
            continue
        if nxt is not None and nxt != no_progress:
            _log(
                f"llama-server OOM (n_cpu_moe={n_cpu_moe}, cache={cache_mib}MiB, ctx={ctx}); "
                f"retrying with n_cpu_moe={nxt[0]}, cache={nxt[1]}MiB, ctx={nxt[2]}, np={nxt[3]}"
            )
            no_progress = (n_cpu_moe, cache_mib, ctx, effective_parallel)
            n_cpu_moe, cache_mib, ctx, effective_parallel = nxt
            continue
        raise RuntimeError(f"llama-server exited ({exited}):\n{tail}")
    raise RuntimeError(f"llama-server still out of memory after retries:\n{_tail(log_path)}")


def ensure_remote_ready(
    quant: str = "iq4-xs",
    port: int = DEFAULT_REMOTE_PORT,
    ctx_size: int | None = None,
    parallel: int | None = None,
    load_mode: str = "mmap",
    moe_cache_warmup: str = "on",
    spec_types: str = "draft-mtp,ngram-simple",
    spec_draft_n_max: int | None = None,
    hf_token: str | None = None,
    hf_token_file: Path | None = None,
    work_dir: Path = DEFAULT_WORK_DIR,
) -> None:
    """In-Colab entrypoint: skip if running, else install/download and start."""
    if is_server_running(port):
        _log(f"llama-server already healthy on http://127.0.0.1:{port}/v1")
        return
    _stop_stale_llama_servers()
    token = hf_token
    if not token and hf_token_file and hf_token_file.is_file():
        token = hf_token_file.read_text("utf-8").strip() or None
    if not token:
        token = os.environ.get("HF_TOKEN") or None
    binary, model = ensure_installed(quant=quant, work_dir=work_dir, hf_token=token)
    start_server(
        quant=quant,
        binary=binary,
        model=model,
        port=port,
        ctx_size=ctx_size,
        parallel=parallel,
        load_mode=load_mode,
        moe_cache_warmup=moe_cache_warmup,
        spec_types=spec_types,
        spec_draft_n_max=spec_draft_n_max,
        work_dir=work_dir,
    )


# ---------------------------------------------------------------------------
# SSH identity resolution (supports ~/.ssh/ and ssh-agent public keys)
# ---------------------------------------------------------------------------

def select_agent_pubkey(ssh_add_output: str) -> str | None:
    """Return first Ed25519 (preferred) or ECDSA pubkey from `ssh-add -L` (skips RSA)."""
    ecdsa = None
    for line in (l.strip() for l in ssh_add_output.splitlines()):
        if not line or line.startswith("#"):
            continue
        if line.startswith("ssh-ed25519 "):
            return line
        if ecdsa is None and line.startswith(("ecdsa-sha2-nistp256 ", "ecdsa-sha2-nistp384 ", "ecdsa-sha2-nistp521 ")):
            ecdsa = line
    return ecdsa


def resolve_ssh_identity(
    identity: str | None = None,
    *,
    ssh_dir: Path | None = None,
    session: str = "qwen4",
    agent_fn: Callable[[], str | None] | None = None,
) -> tuple[str | None, Path | None]:
    """Return (identity_path, temp_pub_to_unlink). Never writes private keys."""
    if identity:
        p = Path(os.path.expanduser(identity))
        if p.is_file():
            return str(p), None
        sib = p.with_suffix("") if p.suffix == ".pub" else p.with_suffix(".pub")
        return (str(sib), None) if sib.is_file() else (None, None)

    base = ssh_dir or (Path.home() / ".ssh")
    for name in ("id_ed25519.pub", "id_ecdsa.pub"):
        if (base / name).is_file():
            return str(base / name), None

    def _query_agent() -> str | None:
        if not shutil.which("ssh-add"):
            return None
        p = _run(["ssh-add", "-L"], check=False, capture=True, timeout=5)
        return select_agent_pubkey(p.stdout) if p.returncode == 0 and p.stdout else None

    pubkey = (agent_fn or _query_agent)()
    if not pubkey:
        return None, None
    fd, tmp_name = tempfile.mkstemp(prefix=f"qwen4-agent-{_validate_session(session)}-", suffix=".pub")
    pub_path = Path(tmp_name)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(pubkey + "\n")
    os.chmod(pub_path, 0o600)
    return str(pub_path), pub_path


def build_ssh_forward_cmd(
    session: str,
    local_port: int,
    remote_port: int = DEFAULT_REMOTE_PORT,
    identity: str | None = None,
) -> list[str]:
    """Build hardened OpenSSH port-forward argv bridged through `colab ssh --proxy-mode`."""
    safe = _validate_session(session)
    proxy = f"colab ssh --proxy-mode --force -s {safe}"
    priv_id = None
    if identity:
        exp = os.path.expanduser(identity)
        proxy += f" --identity {shlex.quote(exp)}"
        ep = Path(exp)
        sib = ep.with_suffix("") if ep.suffix == ".pub" else ep
        priv_id = str(sib) if sib.is_file() else str(ep)
    cmd = [
        "ssh", "-N", "-L", f"127.0.0.1:{local_port}:127.0.0.1:{remote_port}",
        "-o", "ControlMaster=no", "-o", "ControlPath=none",
        "-o", "ExitOnForwardFailure=yes",
        "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
        "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
        "-o", f"ProxyCommand={proxy}",
    ]
    if priv_id:
        cmd.extend(["-o", "IdentitiesOnly=yes", "-i", priv_id])
    cmd.append("root@colab-runtime")
    return cmd


# ---------------------------------------------------------------------------
# Local HTTP Activity Gate (real inference POSTs only; ignores GET /health)
# ---------------------------------------------------------------------------

_METRIC_KEYS: dict[str, str] = {
    "llamacpp:prompt_tokens_total": "prompt_tokens_total",
    "llamacpp:prompt_seconds_total": "prompt_seconds_total",
    "llamacpp:tokens_predicted_total": "tokens_predicted_total",
    "llamacpp:tokens_predicted_seconds_total": "predicted_seconds_total",
    "llamacpp:prompt_tokens_seconds": "prompt_tok_s",
    "llamacpp:predicted_tokens_seconds": "decode_tok_s",
    "llamacpp:requests_processing": "requests_processing",
    "llamacpp:requests_deferred": "requests_deferred",
    "llamacpp:kv_cache_usage_ratio": "kv_cache_ratio",
}

_DASHBOARD_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Qwen4 Colab Monitor</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px;max-width:860px}
h1{font-size:20px;margin:0 0 16px;display:flex;align-items:center;gap:12px}
.badge{font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px;text-transform:uppercase;background:#334155}
.ready{background:#166534;color:#dcfce7}.sleeping{background:#1e3a8a;color:#dbeafe}
.starting,.rebuilding{background:#92400e;color:#fef3c7}.circuit_open{background:#991b1b;color:#fee2e2}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:16px 0}
.card{background:#1e293b;border:1px solid #334155;border-radius:10px;padding:14px}
.label{font-size:12px;color:#94a3b8;margin-bottom:4px}.val{font-size:22px;font-weight:600}
.bar{height:8px;background:#334155;border-radius:999px;overflow:hidden;margin-top:8px}
.fill{height:100%;background:#38bdf8;transition:width .4s}
.err{background:#450a0a;border:1px solid #991b1b;color:#fecaca;border-radius:8px;padding:10px;font-family:monospace;font-size:12px;white-space:pre-wrap;display:none;margin-top:12px}
a{color:#38bdf8;text-decoration:none;margin-right:16px;font-size:14px}a:hover{text-decoration:underline}
.meta{color:#94a3b8;font-size:13px;margin-top:12px}
</style></head><body>
<h1>Qwen4 Colab Monitor <span id="badge" class="badge">...</span></h1>
<div class="card"><div class="label">Idle Auto-Destroy Countdown (POST inference only; GET polls ignored)</div>
<div class="val" id="idle">--</div><div class="bar"><div id="fill" class="fill" style="width:0%"></div></div></div>
<div class="grid">
  <div class="card"><div class="label">Decode Speed</div><div class="val" id="dec">--</div></div>
  <div class="card"><div class="label">Prefill Speed</div><div class="val" id="pre">--</div></div>
  <div class="card"><div class="label">In-Flight Requests</div><div class="val" id="inf">--</div></div>
  <div class="card"><div class="label">KV Cache Usage</div><div class="val" id="kv">--</div></div>
  <div class="card"><div class="label">Prompt Tokens</div><div class="val" id="pt">--</div></div>
  <div class="card"><div class="label">Predicted Tokens</div><div class="val" id="gt">--</div></div>
  <div class="card"><div class="label">Rebuilds</div><div class="val" id="reb">--</div></div>
  <div class="card"><div class="label">Session / GPU</div><div class="val" id="sess" style="font-size:16px">--</div></div>
</div>
<div id="err" class="err"></div>
<div class="meta"><a href="/">Chat UI</a><a href="/_status">JSON /_status</a><a href="/metrics">Prometheus /metrics</a>
<span id="updated"></span></div>
<script>
const fmtDur=s=>{if(s==null)return'off';s=Math.max(0,Math.floor(s));const m=Math.floor(s/60),sec=s%60;return m+'m '+String(sec).padStart(2,'0')+'s';};
const fmtNum=(v,u='')=>v==null?'--':(Number(v).toFixed(1)+u);
async function tick(){
  try{
    const r=await fetch('/_status',{cache:'no-store'});const d=await r.json();const m=d.metrics||{};
    const b=document.getElementById('badge');b.textContent=d.state||'unknown';b.className='badge '+(d.state||'');
    if(d.idle_limit_seconds>0){
      const rem=d.idle_remaining_seconds??0;
      document.getElementById('idle').textContent=d.state==='sleeping'?'Sleeping (wake on POST)':fmtDur(rem)+' remaining ('+fmtDur(d.idle_seconds)+' idle)';
      document.getElementById('fill').style.width=Math.min(100,100*(d.idle_seconds/d.idle_limit_seconds))+'%';
    }else{document.getElementById('idle').textContent='Disabled ('+fmtDur(d.idle_seconds)+' idle)';document.getElementById('fill').style.width='0%';}
    document.getElementById('dec').textContent=fmtNum(m.decode_tok_s,' tok/s');
    document.getElementById('pre').textContent=fmtNum(m.prompt_tok_s,' tok/s');
    document.getElementById('inf').textContent=d.in_flight??0;
    document.getElementById('kv').textContent=m.kv_cache_ratio==null?'--':(m.kv_cache_ratio*100).toFixed(1)+'%';
    document.getElementById('pt').textContent=m.prompt_tokens_total==null?'--':Math.round(m.prompt_tokens_total);
    document.getElementById('gt').textContent=m.tokens_predicted_total==null?'--':Math.round(m.tokens_predicted_total);
    document.getElementById('reb').textContent=(d.rebuilds??0)+' / '+(d.max_rebuilds||'∞');
    document.getElementById('sess').textContent=(d.session||'')+' · '+(d.gpu||'')+' · '+(d.quant||'');
    const e=document.getElementById('err');
    if(d.last_error){e.style.display='block';e.textContent='Last error: '+d.last_error;}else{e.style.display='none';}
    document.getElementById('updated').textContent='Updated '+new Date().toLocaleTimeString();
  }catch(err){document.getElementById('updated').textContent='Poll failed: '+err;}
}
tick();setInterval(tick,3000);
</script></body></html>
"""


def parse_llama_metrics(text: str) -> dict[str, float]:
    """Extract key operational gauges/counters from llama-server /metrics.

    Recent llama.cpp exposes the throughput gauges only transiently (they read 0
    on most scrapes), so fall back to averaging the cumulative token/seconds
    counters when the gauge is absent or zero.
    """
    parsed: dict[str, float] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        name = parts[0].split("{", 1)[0]
        key = _METRIC_KEYS.get(name)
        if not key:
            continue
        try:
            parsed[key] = float(parts[1])
        except ValueError:
            continue
    if not parsed.get("prompt_tok_s") and (secs := parsed.get("prompt_seconds_total", 0.0)) > 0:
        parsed["prompt_tok_s"] = parsed.get("prompt_tokens_total", 0.0) / secs
    if not parsed.get("decode_tok_s") and (secs := parsed.get("predicted_seconds_total", 0.0)) > 0:
        parsed["decode_tok_s"] = parsed.get("tokens_predicted_total", 0.0) / secs
    return parsed


def compute_kv_cache_ratio(slots: list[dict[str, Any]]) -> float | None:
    """Estimate KV occupancy from llama-server /slots when /metrics omits it."""
    used = 0.0
    capacity = 0.0
    for slot in slots:
        if not isinstance(slot, dict):
            continue
        try:
            n_ctx = float(slot.get("n_ctx") or 0)
            n_tokens = float(slot.get("n_prompt_tokens") or 0)
        except (TypeError, ValueError):
            continue
        # --kv-unified shares one KV pool sized to a slot's full n_ctx.
        capacity = max(capacity, n_ctx)
        if n_tokens > 0:
            used += n_tokens
    if capacity <= 0:
        return None
    return min(1.0, max(0.0, used / capacity))


def _parse_request_target(first_bytes: bytes) -> tuple[str, str]:
    """Return (METHOD, PATH) from the first HTTP request line."""
    line = first_bytes.split(b"\r\n", 1)[0].split(b"\n", 1)[0]
    parts = line.split()
    if len(parts) < 2:
        return "", ""
    method = parts[0].decode("ascii", "ignore").upper()
    path = parts[1].decode("ascii", "ignore").split("?", 1)[0]
    return method, path


def _send_http_response(sock: socket.socket, status: str, content_type: str, body: bytes) -> None:
    headers = (
        f"HTTP/1.1 {status}\r\n"
        f"Content-Type: {content_type}\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Cache-Control: no-store\r\n"
        "Connection: close\r\n\r\n"
    ).encode("ascii")
    sock.sendall(headers + body)


def is_inference_request(first_bytes: bytes) -> bool:
    """Return True only for HTTP POST requests (never GET /health, /v1/models, etc.)."""
    method, _ = _parse_request_target(first_bytes)
    return method == "POST"


class ActivityProxy:
    """Loopback TCP proxy tracking real POST inference activity + /monitor UI."""

    def __init__(
        self,
        local_port: int,
        upstream_port: int,
        wake_timeout: float = 300.0,
        now_fn: Callable[[], float] = time.monotonic,
        status_fn: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self.local_port = local_port
        self.upstream_port = upstream_port
        self.wake_timeout = wake_timeout
        self._now = now_fn
        self.status_fn = status_fn
        self._lock = threading.Lock()
        self.last_activity = self._now()
        self.in_flight = 0
        self.wake_event = threading.Event()
        self.ready_event = threading.Event()
        self._server: socketserver.ThreadingTCPServer | None = None
        self._thread: threading.Thread | None = None

    def touch_activity(self) -> None:
        with self._lock:
            self.last_activity = self._now()

    def idle_seconds(self) -> float:
        with self._lock:
            return 0.0 if self.in_flight > 0 else max(0.0, self._now() - self.last_activity)

    def _default_status(self) -> dict[str, Any]:
        return {
            "state": "ready" if self.ready_event.is_set() else "sleeping",
            "idle_seconds": round(self.idle_seconds(), 1),
            "in_flight": self.in_flight,
        }

    def start(self) -> None:
        proxy = self

        class _Handler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                client = self.request
                try:
                    chunk = client.recv(8192)
                except OSError:
                    return
                if not chunk:
                    return
                method, path = _parse_request_target(chunk)
                # Local monitoring routes never touch idle state or wake a sleeping VM.
                if method == "GET" and path == "/_status":
                    payload = (proxy.status_fn or proxy._default_status)()
                    _send_http_response(client, "200 OK", "application/json", json.dumps(payload).encode("utf-8"))
                    return
                if method == "GET" and path in ("/monitor", "/_dashboard"):
                    _send_http_response(client, "200 OK", "text/html; charset=utf-8", _DASHBOARD_HTML.encode("utf-8"))
                    return

                is_inf = method == "POST"
                if is_inf:
                    with proxy._lock:
                        proxy.in_flight += 1
                        proxy.last_activity = proxy._now()
                upstream: socket.socket | None = None
                try:
                    if not proxy.ready_event.is_set():
                        if not is_inf:
                            _send_http_response(
                                client,
                                "503 Service Unavailable",
                                "application/json",
                                b'{"status":"sleeping","wake_on_post":true}',
                            )
                            return
                        proxy.wake_event.set()
                        if not proxy.ready_event.wait(timeout=proxy.wake_timeout):
                            _send_http_response(
                                client,
                                "503 Service Unavailable",
                                "application/json",
                                b'{"error":"colab_wake_timeout"}',
                            )
                            return
                    upstream = socket.create_connection(("127.0.0.1", proxy.upstream_port), timeout=10)
                    upstream.sendall(chunk)
                    sockets = [client, upstream]
                    while True:
                        readable, _, _ = select.select(sockets, [], [], 30.0)
                        if not readable:
                            continue
                        for s in readable:
                            data = s.recv(65536)
                            if not data:
                                return
                            (upstream if s is client else client).sendall(data)
                except OSError:
                    return
                finally:
                    if upstream is not None:
                        upstream.close()
                    if is_inf:
                        with proxy._lock:
                            proxy.in_flight = max(0, proxy.in_flight - 1)
                            proxy.last_activity = proxy._now()

        class _Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self._server = _Server(("127.0.0.1", self.local_port), _Handler)
        self.local_port = int(self._server.server_address[1])
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


# ---------------------------------------------------------------------------
# Host-side 6-rule reconcile loop
# ---------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True)
class KeeperConfig:
    session: str = "qwen4"
    gpu: str = "L4"
    high_mem: bool = True
    quant: str = "iq4-xs"
    ctx_size: int | None = None
    parallel: int | None = None
    load_mode: str = "mmap"
    moe_cache_warmup: str = "on"
    spec_types: str = "draft-mtp,ngram-simple"
    spec_draft_n_max: int | None = None
    local_port: int = 8080
    remote_port: int = DEFAULT_REMOTE_PORT
    idle_minutes: float = 60.0
    interval: float = 15.0
    max_failures: int = 3
    max_rebuilds: int = 10
    ssh_identity: str | None = None
    hf_token: str | None = None
    gcp_project: str | None = None
    stop_on_exit: bool = False
    script_path: Path = dataclasses.field(default_factory=lambda: Path(__file__).resolve())


class ColabKeeper:
    """Implements the 6-rule self-healing loop with idle auto-destroy + wake-on-POST."""

    def __init__(
        self,
        config: KeeperConfig,
        *,
        proxy: ActivityProxy | None = None,
        ssh_port: int | None = None,
        run_fn: Callable[..., subprocess.CompletedProcess[str]] = _run,
        popen_fn: Callable[..., Any] = subprocess.Popen,
        health_fn: Callable[[str], bool] = _http_ok,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        _validate_session(config.session)
        self.cfg = config
        self.ssh_port = ssh_port or _pick_free_port()
        self.proxy = proxy or ActivityProxy(config.local_port, self.ssh_port)
        self._run = run_fn
        self._popen = popen_fn
        self._health = health_fn
        self._sleep = sleep_fn
        self.ssh_proc: Any | None = None
        self.ssh_log = Path(tempfile.gettempdir()) / f"qwen4-ssh-{config.session}.log"
        self._identity: str | None = config.ssh_identity
        self._temp_pub: Path | None = None
        self.sleeping = False
        self.failures = 0
        self.rebuilds = 0
        self.state = "starting"
        self.last_error: str | None = None
        self._prev_metric_counters: dict[str, float] | None = None
        self._last_speeds: dict[str, float] = {}
        self.proxy.status_fn = self.status_snapshot

    def _fetch_metrics(self) -> dict[str, float]:
        if not self.proxy.ready_event.is_set():
            return {}
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.ssh_port}/metrics", timeout=1.5) as resp:
                if resp.status != 200:
                    return {}
                parsed = parse_llama_metrics(resp.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, TimeoutError, OSError):
            return {}

        if "kv_cache_ratio" not in parsed:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.ssh_port}/slots", timeout=1.5) as resp:
                    if resp.status == 200:
                        slots = json.loads(resp.read().decode("utf-8", "replace"))
                        ratio = compute_kv_cache_ratio(slots) if isinstance(slots, list) else None
                        if ratio is not None:
                            parsed["kv_cache_ratio"] = ratio
            except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                pass

        counters = ("prompt_tokens_total", "prompt_seconds_total", "tokens_predicted_total", "predicted_seconds_total")
        prev = self._prev_metric_counters
        if prev is not None:
            if any(parsed.get(k, 0.0) < prev.get(k, 0.0) for k in counters):
                self._last_speeds.clear()  # server restarted; counters reset
                prev = None
            else:
                for speed_key, tok_key, sec_key in (
                    ("prompt_tok_s", "prompt_tokens_total", "prompt_seconds_total"),
                    ("decode_tok_s", "tokens_predicted_total", "predicted_seconds_total"),
                ):
                    dtok = parsed.get(tok_key, 0.0) - prev.get(tok_key, 0.0)
                    dsec = parsed.get(sec_key, 0.0) - prev.get(sec_key, 0.0)
                    if dtok > 0 and dsec > 0:
                        self._last_speeds[speed_key] = dtok / dsec
        for key, val in self._last_speeds.items():
            parsed[key] = val
        self._prev_metric_counters = {k: parsed.get(k, 0.0) for k in counters}
        return parsed

    def status_snapshot(self) -> dict[str, Any]:
        idle_sec = self.proxy.idle_seconds()
        limit_sec = self.cfg.idle_minutes * 60.0 if self.cfg.idle_minutes > 0 else 0.0
        remaining = max(0.0, limit_sec - idle_sec) if limit_sec > 0 else None
        return {
            "state": self.state,
            "session": self.cfg.session,
            "gpu": self.cfg.gpu,
            "high_mem": _uses_high_mem(self.cfg.gpu, self.cfg.high_mem),
            "gcp_project": self.cfg.gcp_project,
            "quant": self.cfg.quant,
            "local_port": self.proxy.local_port,
            "remote_port": self.cfg.remote_port,
            "idle_seconds": round(idle_sec, 1),
            "idle_limit_seconds": round(limit_sec, 1),
            "idle_remaining_seconds": round(remaining, 1) if remaining is not None else None,
            "in_flight": self.proxy.in_flight,
            "rebuilds": self.rebuilds,
            "max_rebuilds": self.cfg.max_rebuilds,
            "failures": self.failures,
            "last_error": self.last_error,
            "ssh_alive": self._ssh_alive(),
            "metrics": self._fetch_metrics(),
        }

    @property
    def ssh_health_url(self) -> str:
        return f"http://127.0.0.1:{self.ssh_port}/health"

    def _ssh_alive(self) -> bool:
        return self.ssh_proc is not None and self.ssh_proc.poll() is None

    def _stop_ssh(self) -> None:
        if self.ssh_proc is not None and self.ssh_proc.poll() is None:
            self.ssh_proc.terminate()
            try:
                self.ssh_proc.wait(timeout=5)
            except Exception:
                self.ssh_proc.kill()
        self.ssh_proc = None

    def _start_ssh(self) -> bool:
        self._stop_ssh()
        cmd = build_ssh_forward_cmd(self.cfg.session, self.ssh_port, self.cfg.remote_port, self._identity)
        _log(f"Forwarding 127.0.0.1:{self.ssh_port} -> Colab :{self.cfg.remote_port} (client :{self.cfg.local_port})")
        with self.ssh_log.open("ab") as lf:
            self.ssh_proc = self._popen(cmd, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT)
        for _ in range(15):
            if not self._ssh_alive():
                _log(f"SSH exited ({self.ssh_proc.poll()}):\n{_tail(self.ssh_log, 15)}")
                return False
            if self._health(self.ssh_health_url):
                return True
            self._sleep(1.0)
        return False

    def _list_server_sessions(self) -> list[tuple[str, str]]:
        """Run `colab sessions`, which syncs/prunes local state and lists server assignments."""
        try:
            proc = self._run(["colab", "sessions"], check=False, capture=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            _log(f"Could not list Colab sessions: {_fmt_err(exc)}")
            return []
        if proc.returncode != 0:
            err = subprocess.CalledProcessError(
                proc.returncode, ["colab", "sessions"], output=proc.stdout, stderr=proc.stderr
            )
            _log(f"Could not list Colab sessions: {_fmt_err(err)}")
            return []
        return parse_colab_sessions(proc.stdout or "")

    def _stop_colab_endpoint(self, endpoint: str) -> bool:
        cmd = ["colab", "stop", "-s", endpoint]
        try:
            proc = self._run(cmd, check=False, capture=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            _log(f"Failed to stop orphaned Colab session {endpoint!r}: {_fmt_err(exc)}")
            return False
        if proc.returncode != 0:
            err = subprocess.CalledProcessError(
                proc.returncode, cmd, output=proc.stdout, stderr=proc.stderr
            )
            _log(f"Failed to stop orphaned Colab session {endpoint!r}: {_fmt_err(err)}")
            return False
        _log(f"Stopped orphaned Colab session {endpoint!r}.")
        return True

    def _adopt_untracked_session(self, sessions: list[tuple[str, str]]) -> bool:
        """Attach the requested GPU to an existing untracked server assignment.

        Browser-created runtimes appear as ``[?]`` in `colab sessions` but the
        0.8.x CLI has no attach command. Reuse them before letting the cleanup
        pass stop (and bill) a perfectly good VM.
        """
        if not any(name == "?" for name, _ in sessions):
            return False
        helper_args = ["attach", "--name", self.cfg.session, "--gpu", self.cfg.gpu]
        if _uses_high_mem(self.cfg.gpu, self.cfg.high_mem):
            helper_args.append("--high-mem")
        cmd = _colab_helper_cmd(helper_args)
        if not cmd:
            return False
        try:
            proc = self._run(cmd, check=False, capture=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            _log(f"Could not check existing untracked Colab sessions: {_fmt_err(exc)}")
            return False
        out = proc.stdout or ""
        if proc.returncode == 0 and any(
            line.startswith("ATTACHED ") for line in out.splitlines()
        ):
            endpoint = next(
                line.split(None, 1)[1] for line in out.splitlines() if line.startswith("ATTACHED ")
            )
            _log(
                f"Adopted existing untracked Colab session {endpoint!r} "
                f"as {self.cfg.session!r}."
            )
            return True
        return False

    def _cleanup_orphaned_sessions(
        self,
        *,
        reason: str,
        include_named: bool = False,
        sessions: list[tuple[str, str]] | None = None,
    ) -> int:
        """Stop server-side assignments with no usable local session state.

        Orphaned assignments occupy the account's active-session slot and make
        new `colab new` allocations fail with HTTP 412. ``colab stop --all``
        only iterates local sessions, so orphans must be stopped by endpoint.
        """
        targets: list[str] = []
        for name, endpoint in (self._list_server_sessions() if sessions is None else sessions):
            if name == "?" or (include_named and name == self.cfg.session):
                targets.append(endpoint)
        if not targets:
            return 0
        _log(f"Found {len(targets)} orphaned Colab session(s) ({reason}); stopping...")
        stopped = 0
        for endpoint in targets:
            if self._stop_colab_endpoint(endpoint):
                stopped += 1
        return stopped

    def _stop_session(self) -> None:
        self._stop_ssh()
        self.proxy.ready_event.clear()
        proc = self._run(["colab", "stop", "-s", self.cfg.session], check=False, capture=True, timeout=60)
        if proc.returncode != 0:
            # google-colab-cli leaves stale local session entries if unassign
            # returns 404; `colab sessions` syncs against the backend and prunes
            # them, and exposes any orphaned server-side assignments as `[?]`.
            _log(
                f"colab stop for session {self.cfg.session!r} failed (exit {proc.returncode}); "
                "syncing/pruning stale local session state and stopping orphaned server-side sessions..."
            )
            self._cleanup_orphaned_sessions(
                reason=f"after failed `colab stop -s {self.cfg.session}`",
                include_named=True,
            )

    def _run_annotated(
        self,
        label: str,
        cmd: list[str],
        *,
        update_every: float = 10.0,
        **run_kwargs: Any,
    ) -> subprocess.CompletedProcess[str]:
        """Run a blocking command while printing elapsed-time heartbeats."""
        boxed: dict[str, Any] = {}

        def _target() -> None:
            try:
                boxed["proc"] = self._run(cmd, **run_kwargs)
            except BaseException as exc:  # propagate to caller thread
                boxed["exc"] = exc

        t0 = time.monotonic()
        thread = threading.Thread(target=_target, daemon=True)
        thread.start()
        next_update = update_every
        while True:
            thread.join(timeout=0.25)
            if not thread.is_alive():
                break
            elapsed = time.monotonic() - t0
            if elapsed >= next_update:
                _log(f"  ... {label} ({elapsed:.0f}s elapsed)")
                next_update = elapsed + update_every
        if "exc" in boxed:
            raise boxed["exc"]
        return boxed["proc"]

    def _stream_command(
        self,
        label: str,
        cmd: list[str],
        *,
        input_data: str | None = None,
        timeout: float = 600,
        update_every: float = 15.0,
        line_prefix: str = "  [vm] ",
    ) -> None:
        """Run a command, logging its output lines live as they arrive."""
        if self._run is not _run:
            # Injected runner (unit tests): preserve synchronous behaviour.
            proc = self._run_annotated(
                label,
                cmd,
                check=True,
                capture=True,
                timeout=timeout,
                input_data=input_data,
                update_every=update_every,
            )
            for line in (proc.stdout or "").splitlines():
                if line.strip():
                    _log(f"{line_prefix}{line}")
            return

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if input_data is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
        )
        if input_data is not None and proc.stdin is not None:
            proc.stdin.write(input_data)
            proc.stdin.close()
        lines: "queue.Queue[str | None]" = queue.Queue()

        def _reader() -> None:
            try:
                assert proc.stdout is not None
                for line in proc.stdout:
                    lines.put(line.rstrip("\n"))
            finally:
                lines.put(None)

        threading.Thread(target=_reader, daemon=True).start()
        t0 = time.monotonic()
        next_update = update_every
        lost_line: str | None = None
        try:
            while True:
                elapsed = time.monotonic() - t0
                if elapsed >= timeout:
                    raise TimeoutError(f"{label} timed out after {timeout:.0f}s")
                try:
                    line = lines.get(timeout=min(0.5, max(0.05, timeout - elapsed)))
                except queue.Empty:
                    if elapsed >= next_update:
                        _log(f"  ... {label} ({elapsed:.0f}s elapsed)")
                        next_update = elapsed + update_every
                    continue
                if line is None:
                    break
                if line.strip():
                    _log(f"{line_prefix}{line}")
                    next_update = time.monotonic() - t0 + update_every
                    if _is_colab_connection_lost(line):
                        lost_line = line.strip()
                        break
            if lost_line is not None:
                raise RuntimeError(f"Colab connection lost during {label}: {lost_line}")
            rc = proc.wait()
            if rc != 0:
                raise subprocess.CalledProcessError(rc, cmd)
        finally:
            # `colab exec` can sometimes leave its websocket/client threads alive
            # after losing the kernel connection; do not let that hang the keeper.
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        pass
            if proc.stdout is not None:
                try:
                    proc.stdout.close()
                except OSError:
                    pass

    def _create_session(self) -> None:
        gpus = [self.cfg.gpu]
        if self.cfg.gpu.upper() == "L4":
            gpus.append("T4")
        # Reuse a matching untracked runtime (e.g. allocated in the web UI);
        # otherwise clear orphans left by a killed/timed-out `colab new`.
        server_sessions = self._list_server_sessions()
        if self._adopt_untracked_session(server_sessions):
            return
        self._cleanup_orphaned_sessions(
            reason="before creating a session", sessions=server_sessions
        )
        for idx, gpu in enumerate(gpus):
            high_mem = _uses_high_mem(gpu, self.cfg.high_mem)
            if (
                self.cfg.gcp_project
                and not _is_cpu_gpu(gpu)
                and gpu.upper() != "T4"
            ):
                helper_args = [
                    "create",
                    "--name",
                    self.cfg.session,
                    "--gpu",
                    gpu,
                    "--project",
                    self.cfg.gcp_project,
                    "--wait",
                    str(int(max(30.0, SESSION_CREATE_TIMEOUT - 30.0))),
                ]
                if high_mem:
                    helper_args.append("--high-mem")
                cmd = _colab_helper_cmd(helper_args)
                if cmd:
                    _log(
                        f"Creating session {self.cfg.session!r} ({gpu}) via Colab Public API "
                        f"(project {self.cfg.gcp_project})..."
                    )
                    t0 = time.monotonic()
                    try:
                        proc = self._run_annotated(
                            f"waiting for {gpu} session {self.cfg.session!r} via Public API",
                            cmd,
                            check=True,
                            capture=True,
                            timeout=SESSION_CREATE_TIMEOUT,
                        )
                        out = proc.stdout or ""
                        if proc.returncode == 0 and any(
                            line.startswith("READY ") for line in out.splitlines()
                        ):
                            _log(
                                f"Session {self.cfg.session!r} ready on {gpu} via Public API "
                                f"in {time.monotonic() - t0:.0f}s"
                            )
                            return
                        exc: Exception = RuntimeError(
                            "Public API helper did not confirm a READY session: "
                            + (proc.stderr or out)[-500:]
                        )
                    except (OSError, subprocess.SubprocessError) as public_exc:
                        exc = public_exc
                    if idx + 1 < len(gpus):
                        fallback = gpus[idx + 1]
                        mem_note = "High-RAM" if _uses_high_mem(fallback, self.cfg.high_mem) else "standard RAM"
                        _log(
                            f"GPU {gpu} unavailable via Public API ({_fmt_err(exc)}); "
                            f"falling back to {fallback} ({mem_note})..."
                        )
                        continue
                    raise exc
            if _is_cpu_gpu(gpu):
                cmd = ["colab", "new", "-s", self.cfg.session]
            else:
                cmd = ["colab", "new", "-s", self.cfg.session, "--gpu", gpu]
            if high_mem:
                cmd.append("--high-mem")
            _log(f"Creating session {self.cfg.session!r} ({gpu}, high_mem={high_mem})... (this can take 1-3 min)")
            t0 = time.monotonic()
            for attempt in range(2):
                try:
                    proc = self._run_annotated(
                        f"waiting for session {self.cfg.session!r} to become ready",
                        cmd,
                        check=True,
                        capture=True,
                        timeout=SESSION_CREATE_TIMEOUT,
                    )
                    if proc.returncode != 0:
                        raise subprocess.CalledProcessError(proc.returncode, cmd, output=proc.stdout, stderr=proc.stderr)
                except (OSError, subprocess.SubprocessError) as exc:
                    # A failed or timed-out `colab new` may still have allocated
                    # a server-side session; stop any orphan before retrying or
                    # falling back so it cannot block the next allocation.
                    stopped = self._cleanup_orphaned_sessions(
                        reason=f"after failed `colab new` ({gpu})"
                    )
                    if attempt == 0 and _is_allocation_refused(exc) and stopped:
                        _log("Allocation refused; retrying after stopping orphaned session(s)...")
                        continue
                    if idx + 1 < len(gpus):
                        fallback = gpus[idx + 1]
                        mem_note = "High-RAM" if _uses_high_mem(fallback, self.cfg.high_mem) else "standard RAM"
                        _log(
                            f"GPU {gpu} unavailable or session creation failed ({_fmt_err(exc)}); "
                            f"falling back to {fallback} ({mem_note})..."
                        )
                        break
                    raise
                _log(f"Session {self.cfg.session!r} ready on {gpu} in {time.monotonic() - t0:.0f}s")
                return

    def _ensure_remote(self) -> None:
        _log(f"Uploading deploy script to session {self.cfg.session!r}...")
        self._run(["colab", "upload", "-s", self.cfg.session, str(self.cfg.script_path), DEFAULT_REMOTE_SCRIPT], check=True, capture=True, timeout=60)
        argv = ["python3", DEFAULT_REMOTE_SCRIPT, "--remote", "--quant", self.cfg.quant, "--port", str(self.cfg.remote_port)]
        if self.cfg.ctx_size is not None:
            argv.extend(["--ctx-size", str(self.cfg.ctx_size)])
        if self.cfg.parallel is not None:
            argv.extend(["--parallel", str(self.cfg.parallel)])
        if self.cfg.load_mode != "mmap":
            argv.extend(["--load-mode", self.cfg.load_mode])
        if self.cfg.moe_cache_warmup != "on":
            argv.extend(["--moe-cache-warmup", self.cfg.moe_cache_warmup])
        if self.cfg.spec_types != "draft-mtp,ngram-simple":
            argv.extend(["--spec-type", self.cfg.spec_types])
        if self.cfg.spec_draft_n_max is not None:
            argv.extend(["--spec-draft-n-max", str(self.cfg.spec_draft_n_max)])
        if self.cfg.hf_token:
            fd, tmp = tempfile.mkstemp(prefix="qwen4-tok-")
            tp = Path(tmp)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(self.cfg.hf_token + "\n")
                os.chmod(tp, 0o600)
                _log(f"Uploading HF token to session {self.cfg.session!r}...")
                self._run(["colab", "upload", "-s", self.cfg.session, str(tp), DEFAULT_REMOTE_TOKEN], check=True, capture=True, timeout=30)
            finally:
                tp.unlink(missing_ok=True)
            argv.extend(["--hf-token-file", DEFAULT_REMOTE_TOKEN])

        code = (
            "import os, subprocess, sys\n"
            f"if os.path.isfile({DEFAULT_REMOTE_TOKEN!r}): os.chmod({DEFAULT_REMOTE_TOKEN!r}, 0o600)\n"
            f"p = subprocess.Popen({argv!r}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)\n"
            "[print(l, end='', flush=True) for l in p.stdout]\n"
            "sys.exit(p.wait())\n"
        )
        _log(
            f"Running remote bootstrap in {self.cfg.session!r} "
            f"(quant={self.cfg.quant}; verify/install llama-server, check/download model, start server; "
            "cold starts can take a few minutes)..."
        )
        self._stream_command(
            f"remote bootstrap running in {self.cfg.session!r}",
            ["colab", "exec", "-s", self.cfg.session, "--timeout", "0"],
            input_data=code,
            timeout=600,
            update_every=15.0,
        )

    def step(self) -> str:
        # Rule 1: idle >= idle_minutes -> destroy VM (zero cost until next POST).
        if self.cfg.idle_minutes > 0 and not self.sleeping and self.proxy.idle_seconds() >= self.cfg.idle_minutes * 60:
            _log(f"Idle for >= {self.cfg.idle_minutes:.0f} min (no POST inference); destroying session {self.cfg.session!r}.")
            self._stop_session()
            self.sleeping = True
            self.state = "sleeping"
            return "slept"

        # Wake on real POST traffic while sleeping.
        if self.sleeping:
            if not self.proxy.wake_event.is_set():
                self.state = "sleeping"
                return "sleeping"
            _log("POST inference received while sleeping; waking Colab VM...")
            self.proxy.wake_event.clear()
            self.proxy.touch_activity()
            self.sleeping = False
            self.failures = 0
            self.state = "starting"

        # Fast path: tunnel up and remote /health == 200.
        if self._ssh_alive() and self._health(self.ssh_health_url):
            self.failures = 0
            self.last_error = None
            self.state = "ready"
            self.proxy.ready_event.set()
            return "ok"

        self.proxy.ready_event.clear()
        self.state = "starting"
        try:
            # Rule 2: if no session -> create session.
            has_session = self._run(["colab", "status", "-s", self.cfg.session], check=False, capture=True, timeout=30).returncode == 0
            if not has_session:
                self._create_session()
            # Rule 3 & 4: if no model/server or not running -> install & start.
            self._ensure_remote()
            # Rule 5: if not port-forwarded -> port forward.
            if self._start_ssh():
                self.failures = 0
                self.last_error = None
                self.state = "ready"
                self.proxy.ready_event.set()
                return "ready"
            self.failures += 1
            self.last_error = f"SSH port-forward health check failed ({self.failures}/{self.cfg.max_failures})"
        except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
            self.failures += 1
            self.last_error = _fmt_err(exc)
            _log(f"Repair attempt failed ({self.failures}/{self.cfg.max_failures}): {self.last_error}")

        # Rule 6: if broken -> rebuild (with circuit breaker).
        if self.failures >= self.cfg.max_failures:
            if self.cfg.max_rebuilds > 0 and self.rebuilds >= self.cfg.max_rebuilds:
                self.state = "circuit_open"
                _log(f"Circuit breaker open: reached max_rebuilds={self.cfg.max_rebuilds}.")
                return "circuit_open"
            self.rebuilds += 1
            self.failures = 0
            self.state = "rebuilding"
            _log(f"Broken; rebuilding session {self.cfg.session!r} (rebuild #{self.rebuilds})...")
            self._stop_session()
            self._sleep(min(60.0, 10.0 * self.rebuilds))
            return "rebuilt"
        return "retrying"

    def run(self) -> int:
        for b in ("colab", "ssh"):
            if not shutil.which(b):
                raise RuntimeError(f"Required tool {b!r} not found on PATH.")
        ident, temp_pub = resolve_ssh_identity(self.cfg.ssh_identity, session=self.cfg.session)
        if not ident:
            raise RuntimeError("No Ed25519/ECDSA SSH key found in ~/.ssh/ or ssh-agent (Colab rejects RSA).")
        self._identity, self._temp_pub = ident, temp_pub
        if temp_pub:
            _log(f"Using Ed25519/ECDSA pubkey from ssh-agent: {temp_pub}")

        stopping = False
        signal.signal(signal.SIGINT, lambda *_: _set_stop())
        signal.signal(signal.SIGTERM, lambda *_: _set_stop())

        def _set_stop() -> None:
            nonlocal stopping
            stopping = True

        self.proxy.start()
        _log(
            f"Monitor: http://127.0.0.1:{self.proxy.local_port}/monitor | "
            f"Chat: http://127.0.0.1:{self.proxy.local_port}/ | "
            f"OpenAI: http://127.0.0.1:{self.proxy.local_port}/v1 "
            f"(idle destroy: {self.cfg.idle_minutes:.0f}m, wake-on-POST)"
        )
        try:
            while not stopping:
                if self.step() == "circuit_open":
                    return 2
                if self.sleeping:
                    self.proxy.wake_event.wait(timeout=min(5.0, self.cfg.interval))
                else:
                    slept = 0.0
                    while not stopping and slept < self.cfg.interval:
                        self._sleep(min(1.0, self.cfg.interval - slept))
                        slept += 1.0
            return 0
        finally:
            self.proxy.stop()
            self._stop_ssh()
            if self._temp_pub:
                self._temp_pub.unlink(missing_ok=True)
            if self.cfg.stop_on_exit:
                self._stop_session()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Minimal 6-rule self-healing Qwen4-35B-A3B Colab runner.")
    p.add_argument("--remote", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--colab-watch", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--session", default="qwen4", help="Colab session name (default: qwen4).")
    p.add_argument("--gpu", default="L4", help="Colab GPU type (default: L4 with automatic fallback to T4; e.g. A100, or CPU for a CPU-only runtime).")
    p.add_argument("--high-mem", action=argparse.BooleanOptionalAction, default=True, help="Request High-RAM VM for T4/CPU runtimes only (default: enabled).")
    p.add_argument("--quant", default=None, choices=sorted(QUANTS), help="Quant slug (default: iq4-xs/UD-IQ4_XS on L4/T4/CPU, iq4-nl/UD-IQ4_NL on higher GPUs).")
    p.add_argument("--ctx-size", type=int, default=None, help="Override context size.")
    p.add_argument("--parallel", "-np", type=int, default=None, help="Parallel llama-server slots sharing unified KV (default: 2 on GPU, 1 on CPU).")
    p.add_argument("--load-mode", choices=("mmap", "none", "auto"), default="mmap", help="llama.cpp model load mode (default: mmap for fast startup; none loads/pins the full model up front).")
    p.add_argument("--moe-cache-warmup", choices=("on", "off"), default="on", help="Fill the GPU MoE cache at startup (on, default for fast first requests) or lazily on demand (off).")
    p.add_argument("--spec-type", default="draft-mtp,ngram-simple", help="Comma-separated llama.cpp speculative types (default: draft-mtp,ngram-simple; use ngram-simple or none to disable MTP).")
    p.add_argument("--spec-draft-n-max", type=int, default=None, help="Number of tokens to draft per step for MTP speculative decoding (llama.cpp default: 3; CPU tuning often prefers 2).")
    p.add_argument("--local-port", type=int, default=8080, help="Local client port (default: 8080; use another port to run alongside an existing keeper).")
    p.add_argument("--port", type=int, default=DEFAULT_REMOTE_PORT, help=f"Remote Colab port (default: {DEFAULT_REMOTE_PORT}).")
    p.add_argument("--idle-minutes", type=float, default=60.0, help="Destroy VM after N idle min with no POST inference (0=off, default: 60).")
    p.add_argument("--interval", type=float, default=15.0, help="Check interval in seconds (default: 15).")
    p.add_argument("--max-rebuilds", type=int, default=10, help="Circuit breaker max rebuilds (0=unlimited, default: 10).")
    p.add_argument("--ssh-identity", "-i", default=None, help="Ed25519/ECDSA key path (.pub or private).")
    p.add_argument("--hf-token-file", type=Path, default=None, help="Optional file containing HF_TOKEN.")
    p.add_argument("--gcp-project", default=os.environ.get("COLAB_GCP_PROJECT"), help="GCP project ID with colaboratory.googleapis.com enabled; allocate premium GPUs through the async Public API instead of the CLI's 30s-timeout tunnel assign.")
    p.add_argument("--stop-on-exit", action="store_true", help="Stop Colab VM on Ctrl-C.")
    args = p.parse_args(argv)
    if args.quant is None:
        args.quant = default_quant_for_gpu(args.gpu)
    return args


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv[:1] == ["--colab-helper"]:
        return _colab_helper_main(raw_argv[1:])
    args = parse_args(argv)
    if args.remote:
        ensure_remote_ready(
            quant=args.quant,
            port=args.port,
            ctx_size=args.ctx_size,
            parallel=args.parallel,
            load_mode=args.load_mode,
            moe_cache_warmup=args.moe_cache_warmup,
            spec_types=args.spec_type,
            spec_draft_n_max=args.spec_draft_n_max,
            hf_token_file=args.hf_token_file,
        )
        return 0
    hf_token = args.hf_token_file.read_text("utf-8").strip() if args.hf_token_file and args.hf_token_file.is_file() else os.environ.get("HF_TOKEN")
    cfg = KeeperConfig(
        session=args.session,
        gpu=args.gpu,
        high_mem=args.high_mem,
        quant=args.quant,
        ctx_size=args.ctx_size,
        parallel=args.parallel,
        load_mode=args.load_mode,
        moe_cache_warmup=args.moe_cache_warmup,
        spec_types=args.spec_type,
        spec_draft_n_max=args.spec_draft_n_max,
        local_port=args.local_port,
        remote_port=args.port,
        idle_minutes=args.idle_minutes,
        interval=args.interval,
        max_rebuilds=args.max_rebuilds,
        ssh_identity=args.ssh_identity,
        hf_token=hf_token or None,
        gcp_project=args.gcp_project,
        stop_on_exit=args.stop_on_exit,
    )
    return ColabKeeper(cfg).run()


if __name__ == "__main__":
    raise SystemExit(main())
