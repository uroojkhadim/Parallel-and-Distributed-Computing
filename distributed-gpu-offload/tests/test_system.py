"""
End-to-end tests over loopback (CPU encoding via --cpu-fallback, so no GPU required):

    python -m unittest tests.test_system -v

Covers: handshake + latency, auth rejection, full offload round-trip with checksum
verification, and resilience (connection cut mid-upload -> automatic resume).
"""
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "common"), str(ROOT / "client")]

from net_client import OffloadClient, OffloadError          # noqa: E402
from protocol import sha256_file                             # noqa: E402


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FlakyProxy:
    """TCP proxy that kills the first client->server connection after `cut_after` bytes."""
    def __init__(self, target_port, cut_after):
        self.target, self.cut_after, self.cut = target_port, cut_after, False
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._pipe, args=(c,), daemon=True).start()

    def _pipe(self, c):
        s = socket.create_connection(("127.0.0.1", self.target))

        def c2s():
            total = 0
            try:
                while True:
                    data = c.recv(65536)
                    if not data:
                        break
                    if not self.cut and total + len(data) > self.cut_after:
                        self.cut = True
                        s.sendall(data[: max(0, self.cut_after - total)])
                        break
                    s.sendall(data)
                    total += len(data)
            except OSError:
                pass
            for x in (c, s):
                try:
                    x.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                x.close()

        def s2c():
            try:
                while True:
                    data = s.recv(65536)
                    if not data:
                        break
                    c.sendall(data)
            except OSError:
                pass

        threading.Thread(target=c2s, daemon=True).start()
        threading.Thread(target=s2c, daemon=True).start()


class SystemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.port = free_port()
        cls.token = "t0ken"
        cls.proc = subprocess.Popen(
            [sys.executable, str(ROOT / "server" / "server.py"), "--host", "127.0.0.1", "--port", str(cls.port),
             "--workdir", str(cls.dir / "ws"), "--token", cls.token, "--cpu-fallback"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.video = cls.dir / "clip.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "4", "-c:v", "libx264", "-b:v", "6M",
                        "-c:a", "aac", "-shortest", str(cls.video)], check=True)
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", cls.port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=10)
        cls.tmp.cleanup()

    def client(self, port=None, token=None, **kw):
        logs = []
        c = OffloadClient("127.0.0.1", port or self.port, self.token if token is None else token,
                          log=logs.append, **kw)
        return c, logs

    def test_handshake_and_latency(self):
        c, _ = self.client()
        info = c.check_worker(pings=3)
        self.assertEqual(info["loss_pct"], 0)
        self.assertLess(info["rtt_avg_ms"], 100)

    def test_bad_token_rejected(self):
        c, _ = self.client(token="wrong")
        with self.assertRaises(OffloadError):
            c.check_worker()

    def test_unreachable_worker_reports_friendly_error(self):
        c = OffloadClient("127.0.0.1", free_port(), "x", log=lambda m: None)
        with self.assertRaises(OffloadError) as ctx:
            c.check_worker()
        self.assertIn("refused", str(ctx.exception))

    def test_full_roundtrip_with_checksum(self):
        c, logs = self.client()
        res = c.render(self.video, self.dir / "out1", {"resolution": "480p", "bitrate": "1M", "preset": "Fast",
                                                       "codec": "libx264"})
        out = Path(res["output"])
        self.assertTrue(out.exists() and out.stat().st_size > 0)
        self.assertEqual(res["retries"], 0)
        self.assertTrue(any("checksum verified" in m for m in logs))
        self.assertGreater(res["server_render_s"], 0)

    def test_resume_after_connection_cut_mid_upload(self):
        proxy = FlakyProxy(self.port, cut_after=self.video.stat().st_size // 3)
        c, logs = self.client(port=proxy.port)
        res = c.render(self.video, self.dir / "out2", {"resolution": "480p", "bitrate": "1M", "preset": "Fast",
                                                       "codec": "libx264"})
        self.assertTrue(proxy.cut, "proxy should have cut the first upload")
        self.assertGreaterEqual(res["retries"], 1)
        self.assertTrue(any("Resuming upload" in m for m in logs), logs)
        self.assertTrue(Path(res["output"]).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
