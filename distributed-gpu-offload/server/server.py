#!/usr/bin/env python3
"""
Remote GPU worker daemon.

Listens for offload clients, accepts uploaded media + render settings, queues the job,
runs FFmpeg (NVENC), streams progress back, and serves the rendered file for download.

    python server/server.py --host 0.0.0.0 --port 5050 --token mysecret
"""
import argparse
import hmac
import logging
import os
import re
import shutil
import socket
import sys
import threading
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from engine import JobManager                                    # noqa: E402
from media import validate_settings                              # noqa: E402
from metrics import query_gpu                                    # noqa: E402
from protocol import (DEFAULT_PORT, HEARTBEAT_INTERVAL, PROTOCOL_VERSION, ProtocolError,  # noqa: E402
                      recv_file, recv_msg, send_file, send_msg, sha256_file, tune_socket)

log = logging.getLogger("server")
JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


class Context:
    def __init__(self, manager, token="", max_bytes=20 << 30, idle_timeout=60):
        self.manager, self.token = manager, token
        self.max_bytes, self.idle_timeout = max_bytes, idle_timeout


def sanitize_filename(name):
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", os.path.basename(str(name))).strip(" .")
    return name[:120] or "input.bin"


def err(conn, code, message):
    send_msg(conn, {"type": "ERROR", "code": code, "message": message})


def stream_events(conn, job, start=0):
    """Push job events to the client; emit heartbeats while idle so the client can detect dead links."""
    idx = start
    while True:
        with job.cond:
            if idx >= len(job.events) and not job.finished:
                job.cond.wait(HEARTBEAT_INTERVAL)
            batch = job.events[idx:]
            done = job.finished
        for ev in batch:
            send_msg(conn, ev)
        idx += len(batch)
        if not batch:
            if done:
                return
            send_msg(conn, {"type": "HEARTBEAT", "ts": time.time()})


def handle_submit(conn, msg, ctx):
    try:
        filename = sanitize_filename(msg.get("filename", ""))
        size = int(msg["size"])
        sha = str(msg["sha256"]).lower()
        job_id = str(msg.get("job_id") or uuid.uuid4().hex)
        settings = validate_settings(msg.get("settings") or {})
    except (KeyError, ValueError, TypeError) as exc:
        return err(conn, "BAD_REQUEST", str(exc))
    if not JOB_ID_RE.match(job_id) or not SHA_RE.match(sha):
        return err(conn, "BAD_REQUEST", "malformed job_id or sha256")
    if not 0 < size <= ctx.max_bytes:
        return err(conn, "TOO_LARGE", f"size must be 1..{ctx.max_bytes} bytes")

    job = ctx.manager.get_or_create(job_id, filename, size, sha, settings)
    if job.state != "UPLOADING":                     # resume after the client missed TRANSFER_OK
        send_msg(conn, {"type": "ACCEPT", "job_id": job_id, "offset": size})
        send_msg(conn, {"type": "TRANSFER_OK", "job_id": job_id, "already": True})
        return stream_events(conn, job, 0)
    if not job.upload_lock.acquire(blocking=False):
        return err(conn, "BUSY", "another connection is uploading this job")
    try:
        offset = job.part_path.stat().st_size if job.part_path.exists() else 0
        if offset > size:
            job.part_path.unlink()
            offset = 0
        if shutil.disk_usage(ctx.manager.workdir).free < (size - offset) * 2:
            return err(conn, "NO_DISK", "worker is out of disk space")
        send_msg(conn, {"type": "ACCEPT", "job_id": job_id, "offset": offset})
        log.info("job %s: receiving %s (%d bytes, resume at %d)", job_id[:8], filename, size, offset)
        recv_file(conn, job.part_path, offset, size)
        if sha256_file(job.part_path) != sha:
            job.part_path.unlink(missing_ok=True)
            log.warning("job %s: checksum mismatch, asking client to resend", job_id[:8])
            return send_msg(conn, {"type": "TRANSFER_BAD", "job_id": job_id})
        ctx.manager.enqueue(job)
    finally:
        job.upload_lock.release()
    send_msg(conn, {"type": "TRANSFER_OK", "job_id": job_id, "queue_depth": ctx.manager.queue_depth()})
    stream_events(conn, job, 0)


def handle_get_result(conn, msg, ctx):
    job = ctx.manager.get(str(msg.get("job_id", "")))
    if job is None or job.state != "DONE":
        return err(conn, "NO_RESULT", "no finished result for this job")
    size = job.result["size"]
    offset = max(0, min(int(msg.get("offset", 0)), size))
    send_msg(conn, {"type": "RESULT_META", "size": size, "sha256": job.result["sha256"],
                    "filename": job.result["filename"], "offset": offset})
    send_file(conn, job.out_path, offset)


def serve_connection(conn, addr, ctx):
    peer = f"{addr[0]}:{addr[1]}"
    try:
        tune_socket(conn)
        conn.settimeout(ctx.idle_timeout)
        hello = recv_msg(conn)
        if hello.get("type") != "HELLO":
            return err(conn, "BAD_REQUEST", "expected HELLO")
        if hello.get("version") != PROTOCOL_VERSION:
            return err(conn, "VERSION", f"server speaks protocol v{PROTOCOL_VERSION}")
        if ctx.token and not hmac.compare_digest(str(hello.get("token", "")), ctx.token):
            log.warning("%s: rejected (bad token)", peer)
            return err(conn, "AUTH", "invalid access token")
        send_msg(conn, {"type": "HELLO_ACK", "version": PROTOCOL_VERSION, "worker": socket.gethostname(),
                        "gpu": query_gpu(), "nvenc": ctx.manager.nvenc_ok,
                        "queue_depth": ctx.manager.queue_depth(), "busy": ctx.manager.running is not None,
                        "server_ts": time.time()})
        while True:
            msg = recv_msg(conn)
            kind = msg.get("type")
            if kind == "PING":
                send_msg(conn, {"type": "PONG", "ts": msg.get("ts"), "server_ts": time.time()})
            elif kind == "SUBMIT":
                handle_submit(conn, msg, ctx)
            elif kind == "ATTACH":
                job = ctx.manager.get(str(msg.get("job_id", "")))
                if job is None or job.state == "UPLOADING":
                    err(conn, "NO_SUCH_JOB", "unknown job (or upload not complete)")
                else:
                    stream_events(conn, job, int(msg.get("from_seq", 0)))
            elif kind == "GET_RESULT":
                handle_get_result(conn, msg, ctx)
            elif kind == "CANCEL":
                job = ctx.manager.get(str(msg.get("job_id", "")))
                if job:
                    ctx.manager.cancel(job)
                send_msg(conn, {"type": "CANCEL_OK"})
            elif kind == "CLEANUP":
                ctx.manager.cleanup(str(msg.get("job_id", "")))
                send_msg(conn, {"type": "CLEANUP_OK"})
            elif kind == "BYE":
                return
            else:
                err(conn, "BAD_REQUEST", f"unknown message type {kind!r}")
    except (ConnectionError, socket.timeout, OSError) as exc:
        log.info("%s: connection ended (%s)", peer, exc)
    except ProtocolError as exc:
        log.warning("%s: protocol error: %s", peer, exc)
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser(description="Remote GPU offload worker daemon")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--workdir", default="./workspace")
    ap.add_argument("--token", default=os.environ.get("OFFLOAD_TOKEN", ""), help="shared secret (or env OFFLOAD_TOKEN)")
    ap.add_argument("--cpu-fallback", action="store_true", help="encode with libx264 if NVENC is unavailable")
    ap.add_argument("--legacy-presets", action="store_true", help="use fast/medium/slow NVENC presets (FFmpeg < 4.4)")
    ap.add_argument("--max-size-gb", type=float, default=20)
    ap.add_argument("--idle-timeout", type=int, default=60, help="seconds a silent client may stall a transfer")
    ap.add_argument("--log-level", default="INFO")
    a = ap.parse_args()
    logging.basicConfig(level=a.log_level.upper(), format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    if not shutil.which(os.environ.get("FFMPEG_BIN", "ffmpeg")):
        sys.exit("ffmpeg not found on PATH - install it first (see README).")
    manager = JobManager(a.workdir, a.cpu_fallback, a.legacy_presets)
    gpu = query_gpu()
    log.info("GPU: %s", f"{gpu['name']} ({gpu['vram_total_mb']} MB VRAM)" if gpu else "none detected (nvidia-smi missing)")
    log.info("NVENC encode test: %s", "OK" if manager.nvenc_ok else "FAILED")
    if not manager.nvenc_ok and not a.cpu_fallback:
        log.warning("NVENC jobs will be rejected. Use --cpu-fallback for CPU encoding.")
    if not a.token:
        log.warning("No --token set: any host on the network may submit jobs.")

    ctx = Context(manager, a.token, int(a.max_size_gb * (1 << 30)), a.idle_timeout)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((a.host, a.port))
    srv.listen(16)
    log.info("Worker listening on %s:%d (workdir=%s)", a.host, a.port, Path(a.workdir).resolve())
    try:
        while True:
            conn, addr = srv.accept()
            threading.Thread(target=serve_connection, args=(conn, addr, ctx), daemon=True).start()
    except KeyboardInterrupt:
        log.info("shutting down")
    finally:
        srv.close()


if __name__ == "__main__":
    main()
