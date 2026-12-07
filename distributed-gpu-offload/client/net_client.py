"""Client-side networking: handshake, latency check, resumable upload, progress stream, verified download."""
import platform
import socket
import threading
import time
import uuid
from pathlib import Path

from protocol import (CLIENT_IDLE_TIMEOUT, CONNECT_TIMEOUT, DEFAULT_PORT, PROTOCOL_VERSION, ProtocolError,
                      human_size, recv_file, recv_msg, send_file, send_msg, sha256_file, tune_socket)


class OffloadError(Exception):
    """Fatal, user-presentable error (not retried)."""


class Cancelled(Exception):
    pass


class RetryableError(Exception):
    """Transient problem (e.g. checksum mismatch) that should trigger another attempt."""


def describe_net_error(exc, host, port):
    if isinstance(exc, ConnectionRefusedError):
        return f"connection refused by {host}:{port} - is the worker daemon running and the port open in the firewall?"
    if isinstance(exc, socket.timeout):
        return f"timed out talking to {host}:{port} - check the cable / IP settings / firewall"
    if isinstance(exc, socket.gaierror):
        return f"cannot resolve host '{host}'"
    return f"{type(exc).__name__}: {exc}"


class OffloadClient:
    def __init__(self, host, port=DEFAULT_PORT, token="", log=None, max_retries=5):
        self.host, self.port, self.token = host.strip(), int(port), token
        self.log = log or (lambda m: print(m, flush=True))
        self.max_retries = max_retries
        self.job_id = None
        self.retry_count = 0
        self._cancel = threading.Event()

    # ------------------------------------------------------------------ connection
    def _connect(self, timeout=CLIENT_IDLE_TIMEOUT):
        sock = socket.create_connection((self.host, self.port), timeout=CONNECT_TIMEOUT)
        try:
            tune_socket(sock)
            sock.settimeout(timeout)
            send_msg(sock, {"type": "HELLO", "version": PROTOCOL_VERSION, "token": self.token,
                            "client": platform.node()})
            ack = recv_msg(sock)
            if ack.get("type") == "ERROR":
                raise OffloadError(f"worker rejected the connection: {ack.get('message')}")
            if ack.get("type") != "HELLO_ACK":
                raise ProtocolError("unexpected handshake reply")
            return sock, ack
        except BaseException:
            sock.close()
            raise

    @staticmethod
    def _bye(sock):
        try:
            send_msg(sock, {"type": "BYE"})
        except OSError:
            pass
        finally:
            sock.close()

    def check_worker(self, pings=5):
        """Handshake + latency probe. Raises OffloadError with a friendly message if unreachable."""
        t0 = time.perf_counter()
        try:
            sock, ack = self._connect(timeout=3)
        except OffloadError:
            raise
        except (OSError, ProtocolError) as exc:
            raise OffloadError(describe_net_error(exc, self.host, self.port)) from exc
        handshake_ms = (time.perf_counter() - t0) * 1000
        rtts, lost = [], 0
        try:
            for i in range(pings):
                t = time.perf_counter()
                try:
                    send_msg(sock, {"type": "PING", "ts": t})
                    if recv_msg(sock).get("type") == "PONG":
                        rtts.append((time.perf_counter() - t) * 1000)
                except (OSError, ProtocolError):
                    lost += pings - i           # stream may be desynchronised: stop probing
                    break
                time.sleep(0.05)
        finally:
            self._bye(sock)
        return {"handshake_ms": handshake_ms,
                "rtt_min_ms": min(rtts) if rtts else None,
                "rtt_avg_ms": sum(rtts) / len(rtts) if rtts else None,
                "rtt_max_ms": max(rtts) if rtts else None,
                "loss_pct": 100.0 * lost / pings,
                "gpu": ack.get("gpu"), "nvenc": ack.get("nvenc"), "worker": ack.get("worker"),
                "queue_depth": ack.get("queue_depth", 0), "busy": ack.get("busy", False)}

    # ------------------------------------------------------------------ cancel
    def cancel(self):
        """Thread-safe: abort the running job (also tells the worker to stop FFmpeg / drop the upload)."""
        self._cancel.set()
        if not self.job_id:
            return
        try:
            sock, _ = self._connect(timeout=5)
            send_msg(sock, {"type": "CANCEL", "job_id": self.job_id})
            recv_msg(sock)
            self._bye(sock)
        except (OSError, OffloadError, ProtocolError):
            pass

    # ------------------------------------------------------------------ retry helper
    def _sleep(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self._cancel.is_set():
                raise Cancelled()
            time.sleep(0.1)

    def _retry(self, label, fn):
        delay = 1.0
        for attempt in range(1, self.max_retries + 1):
            if self._cancel.is_set():
                raise Cancelled()
            try:
                return fn()
            except (OSError, RetryableError) as exc:
                msg = exc if isinstance(exc, RetryableError) else describe_net_error(exc, self.host, self.port)
                if attempt == self.max_retries:
                    raise OffloadError(f"{label} failed after {attempt} attempts: {msg}") from exc
                self.retry_count += 1
                self.log(f"[{label}] {msg} -> retry {attempt}/{self.max_retries - 1} in {delay:.0f}s")
                self._sleep(delay)
                delay = min(delay * 2, 15)

    def _byte_cb(self, stage, total, base, on_progress, label):
        state = {"t": 0.0, "t0": time.perf_counter()}

        def cb(done):
            if self._cancel.is_set():
                raise Cancelled()
            now = time.perf_counter()
            if now - state["t"] < 0.1 and done < total:
                return
            state["t"] = now
            rate = (done - base) / max(now - state["t0"], 1e-6) / 1e6
            on_progress(stage, done / total, f"{label} {human_size(done)} / {human_size(total)}  @ {rate:.1f} MB/s")
        return cb

    # ------------------------------------------------------------------ phases
    def _upload_once(self, src, size, sha, settings, on_progress):
        sock, _ = self._connect()
        try:
            send_msg(sock, {"type": "SUBMIT", "job_id": self.job_id, "filename": src.name,
                            "size": size, "sha256": sha, "settings": settings})
            reply = recv_msg(sock)
            if reply.get("type") == "ERROR":
                raise OffloadError(f"worker refused the job: {reply.get('message')}")
            offset = int(reply["offset"])
            if offset:
                self.log(f"Resuming upload at {human_size(offset)} of {human_size(size)}")
            if offset < size:
                send_file(sock, src, offset, self._byte_cb("upload", size, offset, on_progress, "Uploading"))
            reply = recv_msg(sock)
            if reply.get("type") == "TRANSFER_BAD":
                raise RetryableError("worker reported a checksum mismatch on upload - resending from scratch")
            if reply.get("type") != "TRANSFER_OK":
                raise ProtocolError(f"unexpected reply {reply.get('type')}")
            self.log(f"Upload verified by worker (queue depth {reply.get('queue_depth', 0)})")
            return sock
        except BaseException:
            sock.close()
            raise

    def _monitor(self, sock, on_progress):
        next_seq, failures, delay = 0, 0, 1.0
        while True:
            try:
                if sock is None:
                    sock, _ = self._connect()
                    send_msg(sock, {"type": "ATTACH", "job_id": self.job_id, "from_seq": next_seq})
                    self.log("Re-attached to the running job")
                ev = recv_msg(sock)
                failures, delay = 0, 1.0
            except OSError as exc:
                if sock:
                    sock.close()
                sock = None
                failures += 1
                self.retry_count += 1
                if failures > self.max_retries:
                    raise OffloadError("lost contact with the worker: " + describe_net_error(exc, self.host, self.port))
                self.log(f"[render] link lost ({describe_net_error(exc, self.host, self.port)}); "
                         f"reconnecting in {delay:.0f}s ({failures}/{self.max_retries})")
                self._sleep(delay)
                delay = min(delay * 2, 15)
                continue
            kind = ev.get("type")
            if "seq" in ev:
                next_seq = ev["seq"] + 1
            if kind == "HEARTBEAT":
                continue
            if kind == "ERROR":
                raise OffloadError(ev.get("message", "worker error"))
            if kind == "LOG":
                self.log("worker: " + ev.get("line", ""))
            elif kind == "STATE":
                self.log(f"Job state: {ev.get('state')}")
            elif kind == "PROGRESS":
                pct = ev.get("percent")
                bits = [f"{ev['fps']:.0f} fps" if ev.get("fps") else None,
                        f"{ev['speed']:.1f}x" if ev.get("speed") else None,
                        f"ETA {ev['eta']:.0f}s" if ev.get("eta") is not None else None]
                on_progress("render", None if pct is None else pct / 100.0,
                            "GPU rendering  " + "  ".join(b for b in bits if b))
            elif kind == "DONE":
                return sock, ev
            elif kind == "FAILED":
                raise OffloadError("render failed on worker: " + ev.get("error", "unknown error"))
            elif kind == "CANCELLED":
                raise Cancelled()

    def _download_once(self, part, on_progress):
        offset = part.stat().st_size if part.exists() else 0
        sock, _ = self._connect()
        try:
            send_msg(sock, {"type": "GET_RESULT", "job_id": self.job_id, "offset": offset})
            meta = recv_msg(sock)
            if meta.get("type") == "ERROR":
                raise OffloadError(meta.get("message", "worker has no result"))
            offset = int(meta["offset"])
            if offset:
                self.log(f"Resuming download at {human_size(offset)}")
            recv_file(sock, part, offset, int(meta["size"]),
                      self._byte_cb("download", int(meta["size"]), offset, on_progress, "Downloading"))
            if sha256_file(part) != meta["sha256"]:
                part.unlink(missing_ok=True)
                raise RetryableError("downloaded file failed SHA-256 verification - re-downloading")
            self.log("Download checksum verified (SHA-256 match)")
            return meta
        finally:
            sock.close()

    # ------------------------------------------------------------------ public API
    def render(self, src, out_dir, settings, on_progress=None):
        """Offload one job. Returns a dict with output path and timing/utilisation metrics."""
        on_progress = on_progress or (lambda *a: None)
        self._cancel.clear()
        self.retry_count = 0
        src, out_dir = Path(src), Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        size = src.stat().st_size
        t_all = time.perf_counter()

        self.log(f"Hashing {src.name} ({human_size(size)}) ...")
        t = time.perf_counter()
        sha = sha256_file(src)
        hash_s = time.perf_counter() - t

        self.job_id = uuid.uuid4().hex
        self.log(f"Job {self.job_id[:8]} -> {self.host}:{self.port}  {settings}")
        try:
            t = time.perf_counter()
            sock = self._retry("upload", lambda: self._upload_once(src, size, sha, settings, on_progress))
            upload_s = time.perf_counter() - t

            t = time.perf_counter()
            sock, done = self._monitor(sock, on_progress)
            render_wait_s = time.perf_counter() - t
            if sock:
                self._bye(sock)

            final = out_dir / done["result"]["filename"]
            n = 1
            while final.exists():
                final = out_dir / f"{Path(done['result']['filename']).stem}_{n}{Path(final).suffix}"
                n += 1
            part = final.with_name(final.name + ".part")
            t = time.perf_counter()
            self._retry("download", lambda: self._download_once(part, on_progress))
            download_s = time.perf_counter() - t
            part.replace(final)
            try:
                sock, _ = self._connect(timeout=5)
                send_msg(sock, {"type": "CLEANUP", "job_id": self.job_id})
                recv_msg(sock)
                self._bye(sock)
            except (OSError, OffloadError, ProtocolError):
                pass
        except Cancelled:
            self.log("Job cancelled.")
            raise

        out_bytes = final.stat().st_size
        m = done.get("metrics", {})
        return {
            "job_id": self.job_id, "output": str(final), "input_bytes": size, "output_bytes": out_bytes,
            "hash_s": hash_s, "upload_s": upload_s, "render_wait_s": render_wait_s,
            "server_render_s": m.get("render_seconds"), "download_s": download_s,
            "total_s": time.perf_counter() - t_all,
            "upload_MBps": size / 1e6 / max(upload_s, 1e-6), "download_MBps": out_bytes / 1e6 / max(download_s, 1e-6),
            "gpu_util_avg": m.get("gpu_util_avg"), "gpu_util_max": m.get("gpu_util_max"),
            "vram_max_mb": m.get("vram_max_mb"), "encoder": done.get("encoder"), "retries": self.retry_count,
        }
