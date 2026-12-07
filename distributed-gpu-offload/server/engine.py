"""Task queue manager + GPU execution engine (FFmpeg NVENC) for the worker daemon."""
import logging
import os
import queue
import shlex
import threading
import time
from pathlib import Path

from media import build_ffmpeg_cmd, nvenc_available, probe_duration, run_ffmpeg
from metrics import GpuSampler
from protocol import sha256_file

log = logging.getLogger("engine")
TERMINAL_STATES = {"DONE", "FAILED", "CANCELLED"}


class Job:
    def __init__(self, job_id, filename, size, sha256, settings, workdir):
        self.id, self.filename, self.size, self.sha256 = job_id, filename, size, sha256
        self.settings = settings
        self.state = "UPLOADING"
        self.events = []                      # append-only; clients can re-attach from any seq
        self.cond = threading.Condition()
        self.cancel = threading.Event()
        self.upload_lock = threading.Lock()
        self.part_path = Path(workdir, "uploads", f"{job_id}.part")
        self.in_path = Path(workdir, "uploads", f"{job_id}_{filename}")
        self.out_path = Path(workdir, "outputs", f"{job_id}.mp4")
        self.result = None

    @property
    def finished(self):
        return self.state in TERMINAL_STATES

    def emit(self, type_, **fields):
        with self.cond:
            self.events.append({"type": type_, "seq": len(self.events), **fields})
            if type_ in TERMINAL_STATES:
                self.state = type_
            self.cond.notify_all()

    def set_state(self, state):
        self.state = state
        self.emit("STATE", state=state)


class JobManager:
    def __init__(self, workdir, cpu_fallback=False, legacy_presets=False):
        self.workdir = Path(workdir)
        (self.workdir / "uploads").mkdir(parents=True, exist_ok=True)
        (self.workdir / "outputs").mkdir(parents=True, exist_ok=True)
        self.cpu_fallback, self.legacy_presets = cpu_fallback, legacy_presets
        self.jobs, self.lock = {}, threading.Lock()
        self.queue = queue.Queue()
        self.running = None
        self.nvenc_ok = nvenc_available()
        threading.Thread(target=self._worker_loop, name="gpu-worker", daemon=True).start()

    # ---- registry -------------------------------------------------------------
    def get(self, job_id):
        with self.lock:
            return self.jobs.get(job_id)

    def get_or_create(self, job_id, filename, size, sha256, settings):
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                job = self.jobs[job_id] = Job(job_id, filename, size, sha256, settings, self.workdir)
            return job

    def queue_depth(self):
        return self.queue.qsize() + (1 if self.running else 0)

    def enqueue(self, job):
        os.replace(job.part_path, job.in_path)
        job.set_state("QUEUED")
        self.queue.put(job)

    def cancel(self, job):
        job.cancel.set()
        if job.state == "UPLOADING":
            job.part_path.unlink(missing_ok=True)
            job.emit("CANCELLED")
        elif job.state == "QUEUED":
            job.emit("CANCELLED")

    def cleanup(self, job_id):
        job = self.get(job_id)
        if job is None:
            return
        for p in (job.part_path, job.in_path, job.out_path):
            p.unlink(missing_ok=True)
        with self.lock:
            self.jobs.pop(job_id, None)

    # ---- worker ---------------------------------------------------------------
    def _worker_loop(self):
        while True:
            job = self.queue.get()
            if job.finished:                  # cancelled while queued
                continue
            self.running = job
            try:
                self._run(job)
            except Exception as exc:          # noqa: BLE001 - report any engine failure to client
                log.exception("job %s failed", job.id)
                job.emit("FAILED", error=str(exc))
            finally:
                self.running = None
                job.in_path.unlink(missing_ok=True)

    def _run(self, job):
        settings = dict(job.settings)
        if settings["codec"].endswith("_nvenc") and not self.nvenc_ok:
            if not self.cpu_fallback:
                raise RuntimeError("NVENC is not available on this worker (start the daemon with --cpu-fallback to allow CPU encoding)")
            settings["codec"] = "libx264"
            job.emit("LOG", line="NVENC unavailable -> falling back to libx264 (CPU)")
        job.set_state("RUNNING")
        duration = probe_duration(job.in_path)
        cmd = build_ffmpeg_cmd(job.in_path, job.out_path, settings,
                               hwaccel=self.nvenc_ok, legacy_presets=self.legacy_presets)
        job.emit("LOG", line="$ " + shlex.join(cmd))
        last = {"t": 0.0, "pct": -1.0}

        def on_progress(pct, fps, speed, eta):
            now = time.monotonic()
            if now - last["t"] < 1.0 and pct != 100.0:
                return
            last.update(t=now, pct=pct)
            job.emit("PROGRESS", percent=None if pct is None else round(pct, 1),
                     fps=fps, speed=speed, eta=None if eta is None else round(eta, 1))

        sampler = GpuSampler().start()
        t0 = time.perf_counter()
        rc, tail, cancelled = run_ffmpeg(cmd, duration, on_progress,
                                         lambda line: job.emit("LOG", line=line), job.cancel)
        metrics = sampler.stop()
        metrics["render_seconds"] = round(time.perf_counter() - t0, 3)
        if cancelled:
            job.out_path.unlink(missing_ok=True)
            job.emit("CANCELLED")
            return
        if rc != 0:
            raise RuntimeError(f"ffmpeg exited with code {rc}: " + " | ".join(tail[-3:]))
        out_name = f"{Path(job.filename).stem}_{settings['resolution']}_{settings['codec']}.mp4"
        job.result = {"size": job.out_path.stat().st_size, "sha256": sha256_file(job.out_path), "filename": out_name}
        job.emit("DONE", result=job.result, metrics=metrics, encoder=settings["codec"])
