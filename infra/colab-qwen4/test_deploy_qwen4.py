"""Offline unit tests for the simplified 6-rule infra/colab-qwen4/deploy_qwen4.py."""
from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import deploy_qwen4 as dq  # noqa: E402


class _FakeProc:
    def __init__(self, alive: bool = True) -> None:
        self._alive = alive
        self.pid = 1234

    def poll(self) -> int | None:
        return None if self._alive else 255

    def terminate(self) -> None:
        self._alive = False

    def wait(self, timeout: float | None = None) -> int:
        self._alive = False
        return 0

    def kill(self) -> None:
        self._alive = False


class TestActivityGate(unittest.TestCase):
    def test_is_inference_request(self) -> None:
        self.assertTrue(dq.is_inference_request(b"POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\n\r\n"))
        self.assertTrue(dq.is_inference_request(b"POST /v1/completions HTTP/1.1\r\n\r\n"))
        self.assertFalse(dq.is_inference_request(b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n"))
        self.assertFalse(dq.is_inference_request(b"GET /v1/models HTTP/1.1\r\nHost: localhost\r\n\r\n"))
        self.assertFalse(dq.is_inference_request(b"GET /props HTTP/1.1\r\n\r\n"))
        self.assertFalse(dq.is_inference_request(b"OPTIONS /v1/chat/completions HTTP/1.1\r\n\r\n"))

    def test_sleeping_proxy_ignores_get_and_wakes_on_post(self) -> None:
        # Echo server standing in for the SSH-forwarded llama-server.
        up_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        up_sock.bind(("127.0.0.1", 0))
        up_sock.listen(5)
        up_port = up_sock.getsockname()[1]

        def _upstream() -> None:
            while True:
                try:
                    conn, _ = up_sock.accept()
                except OSError:
                    return
                with conn:
                    req = conn.recv(4096)
                    if req:
                        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")

        t = threading.Thread(target=_upstream, daemon=True)
        t.start()

        now = [100.0]
        proxy = dq.ActivityProxy(local_port=0, upstream_port=up_port, wake_timeout=3.0, now_fn=lambda: now[0])
        proxy.start()
        try:
            # 1. GET /health while sleeping must return 503, NOT wake, NOT reset idle.
            now[0] = 500.0
            with socket.create_connection(("127.0.0.1", proxy.local_port), timeout=2) as c:
                c.sendall(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                resp = c.recv(4096)
            self.assertIn(b"503 Service Unavailable", resp)
            self.assertFalse(proxy.wake_event.is_set())
            self.assertEqual(proxy.idle_seconds(), 400.0)

            # 2. POST /v1/chat/completions sets wake_event, updates activity, forwards once ready.
            def _wake() -> None:
                proxy.wake_event.wait(timeout=2.0)
                proxy.ready_event.set()

            threading.Thread(target=_wake, daemon=True).start()
            now[0] = 600.0
            with socket.create_connection(("127.0.0.1", proxy.local_port), timeout=3) as c:
                c.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 2\r\n\r\n{}")
                resp = c.recv(4096)
            self.assertIn(b"200 OK", resp)
            self.assertTrue(proxy.wake_event.is_set())
            self.assertEqual(proxy.idle_seconds(), 0.0)
        finally:
            proxy.stop()
            up_sock.close()

    def test_parse_llama_metrics(self) -> None:
        sample = """
# HELP llamacpp:prompt_tokens_total Number of prompt tokens processed.
llamacpp:prompt_tokens_total 1234
llamacpp:tokens_predicted_total 567
llamacpp:prompt_tokens_seconds 68.5
llamacpp:predicted_tokens_seconds 41.2
llamacpp:requests_processing 1
llamacpp:requests_deferred 0
llamacpp:kv_cache_usage_ratio 0.23
unrelated_metric 99
"""
        parsed = dq.parse_llama_metrics(sample)
        self.assertEqual(parsed["prompt_tokens_total"], 1234.0)
        self.assertEqual(parsed["tokens_predicted_total"], 567.0)
        self.assertEqual(parsed["prompt_tok_s"], 68.5)
        self.assertEqual(parsed["decode_tok_s"], 41.2)
        self.assertEqual(parsed["requests_processing"], 1.0)
        self.assertEqual(parsed["kv_cache_ratio"], 0.23)
        self.assertNotIn("unrelated_metric", parsed)

    def test_compute_kv_cache_ratio_from_slots(self) -> None:
        slots = [
            {"n_ctx": 131072, "is_processing": True, "n_prompt_tokens": 32768},
            {"n_ctx": 131072, "is_processing": True, "n_prompt_tokens": 16384},
            {"n_ctx": 131072, "is_processing": False, "n_prompt_tokens": 0},
        ]
        self.assertAlmostEqual(dq.compute_kv_cache_ratio(slots), 0.375)
        self.assertEqual(dq.compute_kv_cache_ratio([{"n_ctx": 100, "n_prompt_tokens": 500}]), 1.0)
        self.assertIsNone(dq.compute_kv_cache_ratio([]))

    def test_parse_llama_metrics_derives_speed_when_gauges_zero(self) -> None:
        sample = """
llamacpp:prompt_tokens_total 1000
llamacpp:prompt_seconds_total 20
llamacpp:tokens_predicted_total 50
llamacpp:tokens_predicted_seconds_total 10
llamacpp:prompt_tokens_seconds 0
llamacpp:predicted_tokens_seconds 0
"""
        parsed = dq.parse_llama_metrics(sample)
        self.assertAlmostEqual(parsed["prompt_tok_s"], 50.0)
        self.assertAlmostEqual(parsed["decode_tok_s"], 5.0)

    def test_monitor_and_status_routes_do_not_wake_or_reset_idle(self) -> None:
        now = [100.0]
        proxy = dq.ActivityProxy(
            local_port=0,
            upstream_port=1,
            now_fn=lambda: now[0],
            status_fn=lambda: {
                "state": "sleeping",
                "idle_seconds": proxy.idle_seconds(),
                "idle_limit_seconds": 3600.0,
                "idle_remaining_seconds": 3600.0 - proxy.idle_seconds(),
                "in_flight": 0,
                "metrics": {},
            },
        )
        proxy.start()
        try:
            now[0] = 400.0
            with socket.create_connection(("127.0.0.1", proxy.local_port), timeout=2) as c:
                c.sendall(b"GET /_status HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                resp = c.recv(8192).decode("utf-8")
            self.assertTrue(resp.startswith("HTTP/1.1 200 OK"))
            body = json.loads(resp.split("\r\n\r\n", 1)[1])
            self.assertEqual(body["state"], "sleeping")
            self.assertEqual(body["idle_seconds"], 300.0)
            self.assertFalse(proxy.wake_event.is_set())
            self.assertEqual(proxy.idle_seconds(), 300.0)

            with socket.create_connection(("127.0.0.1", proxy.local_port), timeout=2) as c:
                c.sendall(b"GET /monitor HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                html_resp = c.recv(16384).decode("utf-8")
            self.assertTrue(html_resp.startswith("HTTP/1.1 200 OK"))
            self.assertIn("text/html", html_resp)
            self.assertIn("/_status", html_resp)
            self.assertFalse(proxy.wake_event.is_set())
            self.assertEqual(proxy.idle_seconds(), 300.0)
        finally:
            proxy.stop()


class TestSixRuleKeeper(unittest.TestCase):
    def _ok(self) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

    def _fail(self) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="missing")

    def test_no_session_creates_installs_and_forwards(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            return self._ok()

        now = [0.0]
        proxy = dq.ActivityProxy(0, 1, now_fn=lambda: now[0])
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4", hf_token="hf-secret"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        self.assertTrue(proxy.ready_event.is_set())
        creates = [c for c in cmds if c[:2] == ["colab", "new"]]
        self.assertEqual(creates, [["colab", "new", "-s", "qwen4", "--gpu", "L4"]])
        self.assertTrue(any(c[:2] == ["colab", "upload"] and c[-1] == dq.DEFAULT_REMOTE_SCRIPT for c in cmds))
        self.assertTrue(any(c[:2] == ["colab", "exec"] and "--timeout" in c and "0" in c for c in cmds))
        # HF_TOKEN never appears in argv.
        self.assertFalse(any("hf-secret" in " ".join(c) for c in cmds))

    def test_no_session_defaults_to_l4(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        creates = [c for c in cmds if c[:2] == ["colab", "new"]]
        self.assertEqual(len(creates), 1)
        self.assertEqual(creates[0][creates[0].index("--gpu") + 1], "L4")

    def test_l4_unavailable_falls_back_to_t4(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            if cmd[:2] == ["colab", "new"] and "L4" in cmd:
                return self._fail()
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        creates = [c for c in cmds if c[:2] == ["colab", "new"]]
        self.assertEqual([c[c.index("--gpu") + 1] for c in creates], ["L4", "T4"])
        self.assertNotIn("--high-mem", creates[0])
        self.assertIn("--high-mem", creates[1])

    def test_g4_omits_unsupported_high_mem_flag(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4", gpu="G4", high_mem=True),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        creates = [c for c in cmds if c[:2] == ["colab", "new"]]
        self.assertEqual(creates, [["colab", "new", "-s", "qwen4", "--gpu", "G4"]])

    def test_a100_and_h100_omit_high_mem_flag(self) -> None:
        for gpu in ("A100", "H100"):
            with self.subTest(gpu=gpu):
                cmds: list[list[str]] = []

                def fake_run(cmd, **kw):
                    cmds.append(cmd)
                    if cmd[:2] == ["colab", "status"]:
                        return self._fail()
                    return self._ok()

                proxy = dq.ActivityProxy(0, 1)
                keeper = dq.ColabKeeper(
                    dq.KeeperConfig(session="qwen4", gpu=gpu, high_mem=True),
                    proxy=proxy,
                    ssh_port=19999,
                    run_fn=fake_run,
                    popen_fn=lambda *a, **kw: _FakeProc(True),
                    health_fn=lambda _u: True,
                    sleep_fn=lambda _s: None,
                )
                self.assertEqual(keeper.step(), "ready")
                creates = [c for c in cmds if c[:2] == ["colab", "new"]]
                self.assertEqual(creates, [["colab", "new", "-s", "qwen4", "--gpu", gpu]])

    def test_adopts_matching_untracked_browser_session(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            if cmd[:2] == ["colab", "sessions"]:
                return subprocess.CompletedProcess(
                    args=cmd,
                    returncode=0,
                    stdout=(
                        "[?] gpu-l4-browser | Hardware: L4 | Shape: Standard | Variant: GPU\n"
                    ),
                    stderr="",
                )
            if "--colab-helper" in cmd and "attach" in cmd:
                return subprocess.CompletedProcess(
                    args=cmd, returncode=0, stdout="ATTACHED gpu-l4-browser\n", stderr=""
                )
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4", gpu="L4"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        creates = [c for c in cmds if c[:2] == ["colab", "new"]]
        self.assertEqual(creates, [])
        self.assertFalse(any(c[:2] == ["colab", "stop"] for c in cmds))
        helper = next(c for c in cmds if "--colab-helper" in c and "attach" in c)
        self.assertEqual(helper[helper.index("--gpu") + 1], "L4")

    def test_public_api_create_used_for_premium_gpu(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            if cmd[:2] == ["colab", "sessions"]:
                return self._ok()
            if "--colab-helper" in cmd and "create" in cmd:
                return subprocess.CompletedProcess(
                    args=cmd, returncode=0, stdout="READY gpu-g4-api\n", stderr=""
                )
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4", gpu="G4", gcp_project="proj-123"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        self.assertEqual([c for c in cmds if c[:2] == ["colab", "new"]], [])
        helper = next(c for c in cmds if "--colab-helper" in c and "create" in c)
        self.assertEqual(helper[helper.index("--gpu") + 1], "G4")
        self.assertEqual(helper[helper.index("--project") + 1], "proj-123")
        self.assertNotIn("--high-mem", helper)

    def test_public_api_l4_failure_falls_back_to_t4_cli(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            if cmd[:2] == ["colab", "sessions"]:
                return self._ok()
            if "--colab-helper" in cmd and "create" in cmd:
                raise subprocess.CalledProcessError(3, cmd, output="", stderr="NO_RUNTIMES")
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4", gpu="L4", gcp_project="proj-123"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        creates = [c for c in cmds if c[:2] == ["colab", "new"]]
        self.assertEqual(creates, [["colab", "new", "-s", "qwen4", "--gpu", "T4", "--high-mem"]])

    def test_cpu_runtime_omits_gpu_flag_and_keeps_high_mem(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4-cpu", gpu="CPU", local_port=18083, remote_port=18081),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        creates = [c for c in cmds if c[:2] == ["colab", "new"]]
        self.assertEqual(len(creates), 1)
        self.assertNotIn("--gpu", creates[0])
        self.assertNotIn("CPU", creates[0])
        self.assertIn("--high-mem", creates[0])

    def test_idle_destroys_session_and_post_wakes(self) -> None:
        cmds: list[list[str]] = []
        now = [0.0]
        proxy = dq.ActivityProxy(0, 1, now_fn=lambda: now[0])
        proxy.ready_event.set()
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4", idle_minutes=60.0),
            proxy=proxy,
            ssh_port=19999,
            run_fn=lambda cmd, **kw: (cmds.append(cmd), self._ok())[1],
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        keeper.ssh_proc = _FakeProc(True)
        now[0] = 3599.0
        self.assertEqual(keeper.step(), "ok")
        now[0] = 3600.0
        self.assertEqual(keeper.step(), "slept")
        self.assertTrue(keeper.sleeping)
        self.assertFalse(proxy.ready_event.is_set())
        self.assertIn(["colab", "stop", "-s", "qwen4"], cmds)

        # Still sleeping until a POST triggers wake_event.
        self.assertEqual(keeper.step(), "sleeping")
        proxy.wake_event.set()
        self.assertEqual(keeper.step(), "ready")
        self.assertFalse(keeper.sleeping)

    def test_broken_rebuilds_and_trips_circuit_breaker(self) -> None:
        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4", max_failures=1, max_rebuilds=1),
            proxy=proxy,
            ssh_port=19999,
            run_fn=lambda cmd, **kw: self._fail() if cmd[:2] == ["colab", "new"] else self._ok(),
            popen_fn=lambda *a, **kw: _FakeProc(False),
            health_fn=lambda _u: False,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "rebuilt")
        self.assertEqual(keeper.rebuilds, 1)
        self.assertEqual(keeper.step(), "circuit_open")

    def test_stop_session_prunes_stale_state_on_failure(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "stop"]:
                return self._fail()
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            health_fn=lambda _u: False,
        )
        keeper._stop_session()
        self.assertIn(["colab", "stop", "-s", "qwen4"], cmds)
        self.assertIn(["colab", "sessions"], cmds)

    def test_parse_colab_sessions_including_orphans(self) -> None:
        text = (
            "[?] gpu-t4-hm-ut-ass1a0-3ld7zu5fnzcbx | Hardware: T4 | Shape: High-RAM | Variant: GPU\n"
            "[qwen4] gpu-l4-s-ut-ass1b0-abc | Hardware: L4 | Shape: Standard | Variant: GPU\n"
            "[colab] No active sessions found on server.\n"
        )
        self.assertEqual(
            dq.parse_colab_sessions(text),
            [
                ("?", "gpu-t4-hm-ut-ass1a0-3ld7zu5fnzcbx"),
                ("qwen4", "gpu-l4-s-ut-ass1b0-abc"),
            ],
        )

    def test_create_cleans_orphaned_session_before_allocating(self) -> None:
        cmds: list[list[str]] = []
        sessions_calls = [0]

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            if cmd[:2] == ["colab", "sessions"]:
                sessions_calls[0] += 1
                if sessions_calls[0] == 1:
                    return subprocess.CompletedProcess(
                        args=cmd,
                        returncode=0,
                        stdout="[?] gpu-t4-orphan | Hardware: T4 | Shape: High-RAM | Variant: GPU\n",
                        stderr="",
                    )
                return self._ok()
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        stop_orphan = cmds.index(["colab", "stop", "-s", "gpu-t4-orphan"])
        create = cmds.index(["colab", "new", "-s", "qwen4", "--gpu", "L4"])
        self.assertLess(stop_orphan, create)

    def test_allocation_refused_stops_orphan_and_retries_same_gpu(self) -> None:
        cmds: list[list[str]] = []
        sessions_calls = [0]
        new_calls = [0]

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            if cmd[:2] == ["colab", "sessions"]:
                sessions_calls[0] += 1
                if sessions_calls[0] == 2:
                    return subprocess.CompletedProcess(
                        args=cmd,
                        returncode=0,
                        stdout="[?] gpu-t4-orphan | Hardware: T4 | Shape: High-RAM | Variant: GPU\n",
                        stderr="",
                    )
                return self._ok()
            if cmd[:2] == ["colab", "new"]:
                new_calls[0] += 1
                if new_calls[0] == 1:
                    return subprocess.CompletedProcess(
                        args=cmd,
                        returncode=1,
                        stdout="[colab] Creating session 'qwen4'...\n",
                        stderr=(
                            "[colab] Allocation refused (precondition failed). This can mean "
                            "too many active sessions, or a temporary usage or capacity limit.\n"
                        ),
                    )
                return self._ok()
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        creates = [c for c in cmds if c[:2] == ["colab", "new"]]
        self.assertEqual([c[c.index("--gpu") + 1] for c in creates], ["L4", "L4"])
        self.assertIn(["colab", "stop", "-s", "gpu-t4-orphan"], cmds)

    def test_timed_out_create_cleans_orphan_before_fallback(self) -> None:
        cmds: list[list[str]] = []
        sessions_calls = [0]

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "status"]:
                return self._fail()
            if cmd[:2] == ["colab", "sessions"]:
                sessions_calls[0] += 1
                if sessions_calls[0] == 2:
                    return subprocess.CompletedProcess(
                        args=cmd,
                        returncode=0,
                        stdout="[?] gpu-l4-orphan | Hardware: L4 | Shape: Standard | Variant: GPU\n",
                        stderr="",
                    )
                return self._ok()
            if cmd[:2] == ["colab", "new"] and "L4" in cmd:
                raise subprocess.TimeoutExpired(cmd, dq.SESSION_CREATE_TIMEOUT)
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            popen_fn=lambda *a, **kw: _FakeProc(True),
            health_fn=lambda _u: True,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(keeper.step(), "ready")
        stop_orphan = cmds.index(["colab", "stop", "-s", "gpu-l4-orphan"])
        t4_create = cmds.index(["colab", "new", "-s", "qwen4", "--gpu", "T4", "--high-mem"])
        self.assertLess(stop_orphan, t4_create)

    def test_stop_session_stops_orphaned_endpoint(self) -> None:
        cmds: list[list[str]] = []

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if cmd[:2] == ["colab", "stop"] and cmd[-1] == "qwen4":
                return self._fail()
            if cmd[:2] == ["colab", "sessions"]:
                return subprocess.CompletedProcess(
                    args=cmd,
                    returncode=0,
                    stdout="[?] gpu-t4-orphan | Hardware: T4 | Shape: High-RAM | Variant: GPU\n",
                    stderr="",
                )
            return self._ok()

        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(
            dq.KeeperConfig(session="qwen4"),
            proxy=proxy,
            ssh_port=19999,
            run_fn=fake_run,
            health_fn=lambda _u: False,
        )
        keeper._stop_session()
        self.assertIn(["colab", "stop", "-s", "qwen4"], cmds)
        self.assertIn(["colab", "stop", "-s", "gpu-t4-orphan"], cmds)

    def test_stream_command_aborts_when_colab_connection_lost(self) -> None:
        proxy = dq.ActivityProxy(0, 1)
        keeper = dq.ColabKeeper(dq.KeeperConfig(session="qwen4"), proxy=proxy, ssh_port=19999)
        code = "import time; print('RuntimeError: Connection was lost.', flush=True); time.sleep(60)"
        with mock.patch.object(dq, "_log"):
            with self.assertRaisesRegex(RuntimeError, "connection lost"):
                keeper._stream_command("bootstrap", [sys.executable, "-c", code], timeout=10)
        self.assertTrue(dq._is_colab_connection_lost("RuntimeError: Connection was lost."))
        self.assertTrue(dq._is_colab_connection_lost("Kernel died before the code finished."))
        self.assertFalse(dq._is_colab_connection_lost("Fetching 2 files: 100%"))


class TestCudaAndAuthHelpers(unittest.TestCase):
    def test_select_cuda_release_avoids_newer_minor(self) -> None:
        release = {
            "assets": [
                {"name": "llama-b1-bin-ubuntu-cuda-13.5-x64.tar.gz", "browser_download_url": "https://x/cuda13.5.tar.gz"},
                {"name": "llama-b1-bin-ubuntu-cuda-12.8-x64.tar.gz", "browser_download_url": "https://x/cuda12.8.tar.gz"},
                {"name": "cudart-llama-b1-bin-ubuntu-cuda-12.8-x64.tar.gz", "browser_download_url": "https://x/cudart12.8.tar.gz"},
            ]
        }
        primary, cudart = dq.select_cuda_release(release, cuda_major=13, cuda_minor=0)
        self.assertEqual(primary, "https://x/cuda12.8.tar.gz")
        self.assertEqual(cudart, "https://x/cudart12.8.tar.gz")

    def test_download_model_401_retries_anonymously(self) -> None:
        calls: list[dict] = []

        class _Err401(Exception):
            response = mock.Mock(status_code=401)

        def fake_dl(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                raise _Err401("401 expired")
            p = Path(kwargs["local_dir"]) / "UD-IQ2_XXS"
            p.mkdir(parents=True, exist_ok=True)
            (p / "m-00001-of-00002.gguf").write_bytes(b"a")
            (p / "m-00002-of-00002.gguf").write_bytes(b"b")

        fake_hf = mock.Mock(snapshot_download=fake_dl)
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(dq.importlib.util, "find_spec", return_value=object()),
                mock.patch.dict(sys.modules, {"huggingface_hub": fake_hf, "hf_xet": mock.Mock()}),
            ):
                main = dq.download_model("iq2-xxs", Path(tmp), hf_token="expired")
        self.assertEqual(calls[0]["token"], "expired")
        self.assertIs(calls[1]["token"], False)
        self.assertEqual(calls[0]["allow_patterns"], ["UD-IQ2_XXS/*.gguf"])
        self.assertTrue(main.name.endswith("-00001-of-00002.gguf"))

    def test_ssh_agent_pubkey_and_identities_only(self) -> None:
        self.assertIsNone(dq.select_agent_pubkey("ssh-rsa AAAA user@host\n"))
        self.assertEqual(
            dq.select_agent_pubkey("ecdsa-sha2-nistp256 AAAAe\nssh-ed25519 AAAAed\n"),
            "ssh-ed25519 AAAAed",
        )
        with tempfile.TemporaryDirectory() as tmp:
            empty_ssh = Path(tmp) / "ssh"
            empty_ssh.mkdir()
            ident, ephem = dq.resolve_ssh_identity(None, ssh_dir=empty_ssh, agent_fn=lambda: "ssh-ed25519 AAAAagent")
            try:
                self.assertEqual(ident, str(ephem))
                assert ephem is not None
                self.assertEqual(ephem.stat().st_mode & 0o777, 0o600)
                cmd = dq.build_ssh_forward_cmd("qwen4", 12345, 18080, ident)
                self.assertIn("IdentitiesOnly=yes", cmd)
                self.assertIn("ControlMaster=no", cmd)
                self.assertIn("127.0.0.1:12345:127.0.0.1:18080", cmd)
                self.assertEqual(cmd[-1], "root@colab-runtime")
            finally:
                if ephem:
                    ephem.unlink(missing_ok=True)

    def test_start_server_defaults_to_256k_and_metrics_on_t4(self) -> None:
        captured: list[list[str]] = []

        def fake_popen(cmd, **kw):
            captured.append(cmd)
            return _FakeProc(True)

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with (
                mock.patch.object(dq, "detect_gpu", return_value=("Tesla T4", 15360, 51.0, 13, 0)),
                mock.patch.object(
                    dq,
                    "_llama_flags",
                    return_value={"--load-mode", "--lazy-mode", "-fa", "-np", "--kv-unified", "-ot", "--no-warmup", "--metrics"},
                ),
                mock.patch.object(dq.subprocess, "Popen", side_effect=fake_popen),
                mock.patch.object(dq, "is_server_running", return_value=True),
            ):
                dq.start_server("iq2-xxs", work / "llama-server", work / "m.gguf", work_dir=work)
                dq.start_server("iq2-xxs", work / "llama-server", work / "m.gguf", parallel=1, work_dir=work)

        self.assertEqual(len(captured), 2)
        cmd = captured[0]
        self.assertEqual(cmd[cmd.index("--ctx-size") + 1], "262144")
        self.assertEqual(cmd[cmd.index("-np") + 1], "2")
        self.assertEqual(cmd[cmd.index("--load-mode") + 1], "mmap")
        self.assertEqual(cmd[cmd.index("--lazy-mode") + 1], "on")
        self.assertIn("--kv-unified", cmd)
        self.assertIn("--metrics", cmd)
        self.assertIn("--no-warmup", cmd)
        self.assertNotIn("--n-cpu-moe", cmd)
        self.assertEqual(captured[1][captured[1].index("-np") + 1], "1")

    def test_start_server_load_mode_override(self) -> None:
        captured: list[list[str]] = []

        def fake_popen(cmd, **kw):
            captured.append(cmd)
            return _FakeProc(True)

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with (
                mock.patch.object(dq, "detect_gpu", return_value=("Tesla T4", 15360, 51.0, 13, 0)),
                mock.patch.object(
                    dq,
                    "_llama_flags",
                    return_value={"--load-mode", "--lazy-mode", "-fa", "-np", "--kv-unified", "--no-warmup", "--metrics"},
                ),
                mock.patch.object(dq.subprocess, "Popen", side_effect=fake_popen),
                mock.patch.object(dq, "is_server_running", return_value=True),
            ):
                dq.start_server("iq4-xs", work / "llama-server", work / "m.gguf", work_dir=work, load_mode="none")
                dq.start_server("iq4-xs", work / "llama-server", work / "m.gguf", work_dir=work, load_mode="auto")

        none_cmd, auto_cmd = captured
        self.assertEqual(none_cmd[none_cmd.index("--load-mode") + 1], "none")
        self.assertEqual(none_cmd[none_cmd.index("--lazy-mode") + 1], "off")
        self.assertNotIn("--load-mode", auto_cmd)
        self.assertNotIn("--lazy-mode", auto_cmd)

    def test_start_server_moe_cache_warmup_env(self) -> None:
        envs: list[dict[str, str]] = []

        def fake_popen(cmd, **kw):
            envs.append(dict(kw.get("env") or {}))
            return _FakeProc(True)

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with (
                mock.patch.object(dq, "detect_gpu", return_value=("Tesla T4", 15360, 51.0, 13, 0)),
                mock.patch.object(dq, "_llama_flags", return_value=set()),
                mock.patch.object(dq.subprocess, "Popen", side_effect=fake_popen),
                mock.patch.object(dq, "is_server_running", return_value=True),
            ):
                dq.start_server("iq4-xs", work / "llama-server", work / "m.gguf", work_dir=work)
                dq.start_server("iq4-xs", work / "llama-server", work / "m.gguf", work_dir=work, moe_cache_warmup="off")

        self.assertNotIn("LLAMA_MOE_CACHE_WARMUP", envs[0])
        self.assertEqual(envs[1].get("LLAMA_MOE_CACHE_WARMUP"), "0")

    def test_start_server_modern_tweaks(self) -> None:
        captured: list[list[str]] = []

        def fake_popen(cmd, **kw):
            captured.append(cmd)
            return _FakeProc(True)

        modern_flags = {
            "--load-mode", "--lazy-mode", "-fa", "-np", "--kv-unified", "-ot",
            "--threads", "--threads-batch", "--ubatch-size", "--no-reasoning-preserve",
            "--no-warmup", "--metrics", "--spec-type", "--moe-cache-fit",
            "--moe-cache-cpu-share", "--alias",
        }
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with (
                mock.patch.object(dq, "detect_gpu", return_value=("Tesla T4", 15360, 51.0, 13, 0)),
                mock.patch.object(dq.os, "cpu_count", return_value=8),
                mock.patch.object(dq, "_llama_flags", return_value=modern_flags),
                mock.patch.object(dq.subprocess, "Popen", side_effect=fake_popen),
                mock.patch.object(dq, "is_server_running", return_value=True),
            ):
                dq.start_server("iq4-xs", work / "llama-server", work / "m.gguf", work_dir=work)

        cmd = captured[0]
        self.assertEqual(cmd[cmd.index("--ctx-size") + 1], "262144")
        self.assertEqual(cmd[cmd.index("--cache-type-k") + 1], "q4_0")
        self.assertEqual(cmd[cmd.index("--cache-type-v") + 1], "q4_0")
        self.assertEqual(cmd[cmd.index("-np") + 1], "2")
        self.assertEqual(cmd[cmd.index("--threads") + 1], "6")
        self.assertEqual(cmd[cmd.index("--threads-batch") + 1], "6")
        self.assertEqual(cmd[cmd.index("--ubatch-size") + 1], "1024")
        self.assertEqual(cmd[cmd.index("--load-mode") + 1], "mmap")
        self.assertEqual(cmd[cmd.index("--lazy-mode") + 1], "on")
        self.assertEqual(cmd[cmd.index("--spec-type") + 1], "draft-mtp,ngram-simple")
        self.assertEqual(cmd[cmd.index("--moe-cache-cpu-share") + 1], "0.5")
        self.assertIn("--moe-cache-fit", cmd)
        self.assertIn("--no-reasoning-preserve", cmd)
        self.assertEqual(cmd[cmd.index("--alias") + 1], "Qwen4-35B-A3B")
        self.assertNotIn("-ngl", cmd)
        self.assertNotIn("-ot", cmd)
        self.assertNotIn("--n-cpu-moe", cmd)
        self.assertNotIn("--moe-cache-mib", cmd)

    def test_start_server_retries_oom_with_more_cpu_moe(self) -> None:
        captured: list[list[str]] = []
        attempts = {"n": 0}

        def fake_popen(cmd, **kw):
            captured.append(cmd)
            attempts["n"] += 1
            if attempts["n"] == 1:
                kw["stdout"].write(
                    b"ggml_backend_cuda_buffer_type_alloc_buffer: allocating 263.14 MiB on device 0: "
                    b"cudaMalloc failed: out of memory\n"
                )
                return _FakeProc(False)
            return _FakeProc(True)

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with (
                mock.patch.object(dq, "detect_gpu", return_value=("Tesla T4", 15360, 51.0, 13, 0)),
                mock.patch.object(
                    dq,
                    "_llama_flags",
                    return_value={"--load-mode", "--lazy-mode", "-fa", "-np", "--kv-unified", "-ot", "--no-warmup", "--metrics", "--n-cpu-moe", "--moe-cache-mib"},
                ),
                mock.patch.object(dq.subprocess, "Popen", side_effect=fake_popen),
                mock.patch.object(dq, "is_server_running", return_value=True),
            ):
                dq.start_server("iq4-xs", work / "llama-server", work / "m.gguf", work_dir=work)

        self.assertEqual(len(captured), 2)
        first, second = captured
        self.assertEqual(first[first.index("--n-cpu-moe") + 1], "24")
        self.assertEqual(first[first.index("--moe-cache-mib") + 1], "1024")
        self.assertEqual(second[second.index("--n-cpu-moe") + 1], "32")
        self.assertNotIn("--moe-cache-mib", second)

    def test_start_server_cpu_defaults(self) -> None:
        captured: list[list[str]] = []

        def fake_popen(cmd, **kw):
            captured.append(cmd)
            return _FakeProc(True)

        modern_flags = {
            "--load-mode", "--lazy-mode", "-fa", "-np", "--kv-unified", "-ot",
            "--threads", "--threads-batch", "--batch-size", "--ubatch-size",
            "--no-reasoning-preserve", "--no-warmup", "--metrics", "--spec-type",
            "--moe-cache-fit", "--moe-cache-cpu-share", "--n-cpu-moe",
        }
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with (
                mock.patch.object(dq, "detect_gpu", return_value=("CPU", 0, 51.0, 12, 0)),
                mock.patch.object(dq.os, "cpu_count", return_value=8),
                mock.patch.object(dq, "_llama_flags", return_value=modern_flags),
                mock.patch.object(dq.subprocess, "Popen", side_effect=fake_popen),
                mock.patch.object(dq, "is_server_running", return_value=True),
            ):
                dq.start_server("iq4-xs", work / "llama-server", work / "m.gguf", port=18081, work_dir=work)

        cmd = captured[0]
        self.assertEqual(cmd[cmd.index("--port") + 1], "18081")
        self.assertEqual(cmd[cmd.index("--ctx-size") + 1], "32768")
        self.assertEqual(cmd[cmd.index("-np") + 1], "1")
        self.assertEqual(cmd[cmd.index("--threads") + 1], "6")
        self.assertEqual(cmd[cmd.index("--threads-batch") + 1], "8")
        self.assertEqual(cmd[cmd.index("--batch-size") + 1], "2048")
        self.assertEqual(cmd[cmd.index("--ubatch-size") + 1], "2048")
        self.assertNotIn("-ngl", cmd)
        self.assertNotIn("--moe-cache-fit", cmd)
        self.assertNotIn("--moe-cache-cpu-share", cmd)
        self.assertNotIn("-ot", cmd)
        self.assertNotIn("--n-cpu-moe", cmd)

    def test_default_quant_by_gpu_tier(self) -> None:
        self.assertEqual(dq.parse_args(["--gpu", "L4"]).quant, "iq4-xs")
        self.assertEqual(dq.parse_args(["--gpu", "T4"]).quant, "iq4-xs")
        self.assertEqual(dq.parse_args(["--gpu", "CPU"]).quant, "iq4-xs")
        self.assertEqual(dq.parse_args(["--gpu", "A100"]).quant, "iq4-nl")
        self.assertEqual(dq.parse_args(["--gpu", "H100"]).quant, "iq4-nl")
        self.assertEqual(dq.parse_args(["--gpu", "L4", "--quant", "iq4-nl"]).quant, "iq4-nl")

    def test_parse_args_gcp_project(self) -> None:
        args = dq.parse_args(["--gcp-project", "proj-123"])
        self.assertEqual(args.gcp_project, "proj-123")

    def test_parse_args_cpu_and_custom_ports(self) -> None:
        args = dq.parse_args([
            "--session", "qwen4-cpu", "--gpu", "CPU", "--local-port", "18083",
            "--port", "18081", "--spec-type", "draft-mtp", "--spec-draft-n-max", "2",
        ])
        self.assertEqual(args.gpu, "CPU")
        self.assertEqual(args.session, "qwen4-cpu")
        self.assertEqual(args.local_port, 18083)
        self.assertEqual(args.port, 18081)
        self.assertEqual(args.spec_type, "draft-mtp")
        self.assertEqual(args.spec_draft_n_max, 2)

    def test_next_oom_fallback_progresses_then_stops(self) -> None:
        self.assertEqual(dq._next_oom_fallback(16, 1024, 262144, 2, True), (24, 0, 262144, 2))
        self.assertEqual(dq._next_oom_fallback(64, 1024, 262144, 2, True), (64, 0, 262144, 2))
        self.assertIsNone(dq._next_oom_fallback(64, 0, 262144, 2, True))


class TestNotebookValidity(unittest.TestCase):
    def test_notebook_json_and_syntax(self) -> None:
        nb = json.loads((HERE / "qwen4_colab.ipynb").read_text("utf-8"))
        self.assertEqual(nb.get("nbformat"), 4)
        for idx, cell in enumerate(c for c in nb["cells"] if c["cell_type"] == "code"):
            ast.parse("".join(cell["source"]), filename=f"cell{idx}")


if __name__ == "__main__":
    unittest.main()
