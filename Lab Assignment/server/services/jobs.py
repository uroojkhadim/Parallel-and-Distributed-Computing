"""Job records, the sequential job queue and server-side state persistence."""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Optional

from shared.monitoring import HardwareMonitor
from shared.training.trainer import ControlState
from shared.utils.archives import remove_tree

log = logging.getLogger("gpushare.jobs")

SAFE_ID = re.compile(r"^[a-f0-9]{16,32}$")
ACTIVE_STATUSES = {"queued", "preparing", "running", "paused"}


class JobRecord:
    """Thread-safe state of one training job."""

    def __init__(
        self,
        *,
        name: str,
        dataset_id: str,
        dataset_name: str,
        config: dict,
        experiment_mode: str = "D",
        notes: str = "",
        transfer_seconds: float = 0.0,
        job_dir: Path,
        job_id: str | None = None,
    ) -> None:
        self.id = job_id or uuid.uuid4().hex
        self.name = name
        self.dataset_id = dataset_id
        self.dataset_name = dataset_name
        self.config = config
        self.experiment_mode = experiment_mode
        self.notes = notes
        self.transfer_seconds = float(transfer_seconds or 0.0)
        self.job_dir = Path(job_dir)
        self.created_at = time.strftime("%Y-%m-%d %H:%M:%S")
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.status = "queued"
        self.error: Optional[str] = None
        self.class_names: list[str] = []
        self.device_used = "cpu"
        self.history: list[dict] = []
        self.logs: deque[str] = deque(maxlen=600)
        self.metrics: dict = {}
        self.classification_report_text = ""
        self.results_path: Optional[str] = None
        self.progress = {
            "epoch": 0,
            "total_epochs": int(config.get("epochs", 0)),
            "batch": 0,
            "total_batches": 0,
            "train_loss": 0.0,
            "val_loss": 0.0,
            "train_accuracy": 0.0,
            "val_accuracy": 0.0,
            "elapsed_seconds": 0.0,
            "eta_seconds": 0.0,
            "percent": 0.0,
        }
        self.hardware = {
            "cpu_percent": 0.0,
            "ram_percent": 0.0,
            "ram_used_bytes": 0,
            "ram_total_bytes": 0,
            "gpu_available": False,
            "gpu_name": "",
            "gpu_utilization": None,
            "gpu_memory_used_mb": None,
            "gpu_memory_total_mb": None,
            "gpu_temperature_c": None,
            "device_in_use": "cpu",
        }
        self.peak_cpu = 0.0
        self.peak_ram = 0.0
        self.peak_gpu: Optional[float] = None
        self.peak_gpu_memory: Optional[float] = None
        self.control = ControlState()
        self.lock = threading.RLock()

    # ------------------------------------------------------------------- state
    def set_status(self, status: str) -> None:
        with self.lock:
            if self.status == "cancelled" and status not in ("cancelled", "failed"):
                return
            self.status = status
            if status in ("running", "preparing") and not self.started_at:
                self.started_at = time.strftime("%Y-%m-%d %H:%M:%S")

    def add_log(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        with self.lock:
            self.logs.append(f"[{stamp}] {message}")
        log.info("[job %s] %s", self.id[:8], message)

    def update_progress(self, data: dict, manager: "JobManager" | None = None) -> None:
        with self.lock:
            self.progress.update({k: v for k, v in data.items() if k in self.progress})
            if manager is not None:
                self.hardware.update(
                    {k: v for k, v in manager.last_hardware.items() if k != "device_in_use"}
                )
                self.hardware["device_in_use"] = self.device_used

    def add_epoch(self, row: dict) -> None:
        with self.lock:
            self.history.append(row)
            self.progress["val_accuracy"] = row.get("val_accuracy", 0.0)
            self.progress["val_loss"] = row.get("val_loss", 0.0)
            self.progress["train_accuracy"] = row.get("train_accuracy", 0.0)
            self.progress["train_loss"] = row.get("train_loss", 0.0)

    def observe_hardware(self, stats: dict) -> None:
        with self.lock:
            self.hardware.update(stats)
            self.hardware["device_in_use"] = self.device_used
            self.peak_cpu = max(self.peak_cpu, float(stats.get("cpu_percent") or 0.0))
            self.peak_ram = max(self.peak_ram, float(stats.get("ram_percent") or 0.0))
            if stats.get("gpu_utilization") is not None:
                self.peak_gpu = max(self.peak_gpu or 0.0, float(stats["gpu_utilization"]))
            if stats.get("gpu_memory_used_mb") is not None:
                self.peak_gpu_memory = max(self.peak_gpu_memory or 0.0, float(stats["gpu_memory_used_mb"]))

    @property
    def results_available(self) -> bool:
        return bool(self.results_path) and Path(self.results_path).exists()

    def snapshot(self, queue_position: int = 0) -> dict:
        with self.lock:
            return {
                "id": self.id,
                "name": self.name,
                "status": self.status,
                "created_at": self.created_at,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "dataset_id": self.dataset_id,
                "dataset_name": self.dataset_name,
                "class_names": list(self.class_names),
                "config": dict(self.config),
                "experiment_mode": self.experiment_mode,
                "device_requested": self.config.get("device", "auto"),
                "device_used": self.device_used,
                "progress": dict(self.progress),
                "hardware": dict(self.hardware),
                "history": [dict(h) for h in self.history],
                "logs": list(self.logs)[-200:],
                "metrics": dict(self.metrics),
                "classification_report_text": self.classification_report_text,
                "error": self.error,
                "results_available": self.results_available,
                "queue_position": queue_position,
                "notes": self.notes,
            }

    def to_json(self) -> dict:
        payload = self.snapshot()
        payload.update(
            {
                "job_dir": str(self.job_dir),
                "transfer_seconds": self.transfer_seconds,
                "results_path": self.results_path,
                "classification_report_text": self.classification_report_text,
                "peak_cpu": self.peak_cpu,
                "peak_ram": self.peak_ram,
                "peak_gpu": self.peak_gpu,
                "peak_gpu_memory": self.peak_gpu_memory,
            }
        )
        payload.pop("hardware", None)
        return payload

    @classmethod
    def from_json(cls, payload: dict, job_dir: Path) -> "JobRecord":
        record = cls(
            name=payload.get("name", "training-run"),
            dataset_id=payload.get("dataset_id", ""),
            dataset_name=payload.get("dataset_name", ""),
            config=payload.get("config") or {},
            experiment_mode=payload.get("experiment_mode", "D"),
            notes=payload.get("notes", ""),
            transfer_seconds=payload.get("transfer_seconds", 0.0),
            job_dir=job_dir,
            job_id=payload.get("id"),
        )
        record.created_at = payload.get("created_at") or record.created_at
        record.started_at = payload.get("started_at")
        record.finished_at = payload.get("finished_at")
        record.status = payload.get("status", "queued")
        record.error = payload.get("error")
        record.class_names = payload.get("class_names", [])
        record.device_used = payload.get("device_used", "cpu")
        record.history = payload.get("history", [])
        record.metrics = payload.get("metrics", {})
        record.classification_report_text = payload.get("classification_report_text", "")
        record.results_path = payload.get("results_path")
        record.progress.update(payload.get("progress") or {})
        record.logs.extend(payload.get("logs", []))
        record.peak_cpu = payload.get("peak_cpu", 0.0)
        record.peak_ram = payload.get("peak_ram", 0.0)
        record.peak_gpu = payload.get("peak_gpu")
        record.peak_gpu_memory = payload.get("peak_gpu_memory")
        return record


class JobManager:
    """Sequential training queue with hardware sampling and persistence."""

    def __init__(self, storage_root: Path, config) -> None:
        self.storage = Path(storage_root)
        self.config = config
        self.jobs: dict[str, JobRecord] = {}
        self.pending: list[str] = []
        self.active_id: Optional[str] = None
        self.cond = threading.Condition()
        self._stop = threading.Event()
        self.worker: Optional[threading.Thread] = None
        self.sampler: Optional[threading.Thread] = None
        self.monitor = HardwareMonitor()
        self.last_hardware: dict = {}
        self.clients: dict[str, float] = {}
        self.clients_lock = threading.Lock()
        self._load_history()

    # ------------------------------------------------------------------- paths
    @property
    def datasets_dir(self) -> Path:
        return self.storage / "datasets"

    @property
    def jobs_dir(self) -> Path:
        return self.storage / "jobs"

    @property
    def uploads_dir(self) -> Path:
        return self.storage / "uploads"

    def dataset_dir(self, dataset_id: str) -> Path:
        if not SAFE_ID.match(dataset_id or ""):
            raise ValueError("invalid dataset id")
        path = self.datasets_dir / dataset_id
        if not path.is_dir():
            raise FileNotFoundError(f"dataset {dataset_id} not found on the server")
        return path

    def job_dir(self, job_id: str) -> Path:
        if not SAFE_ID.match(job_id or ""):
            raise ValueError("invalid job id")
        return self.jobs_dir / job_id

    # ------------------------------------------------------------------ life cycle
    def start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        self._stop.clear()
        self.worker = threading.Thread(target=self._worker_loop, name="job-worker", daemon=True)
        self.worker.start()
        self.sampler = threading.Thread(target=self._sampler_loop, name="hw-sampler", daemon=True)
        self.sampler.start()
        self.last_hardware = self.monitor.sample()
        log.info("Job manager started (storage=%s)", self.storage)

    def stop(self) -> None:
        self._stop.set()
        with self.cond:
            self.cond.notify_all()
        for record in list(self.jobs.values()):
            if record.status in ACTIVE_STATUSES:
                record.control.request_cancel()
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=3.0)
        self.monitor.close()
        log.info("Job manager stopped")

    # ------------------------------------------------------------------- queue
    def submit(
        self,
        *,
        name: str,
        dataset_id: str,
        dataset_name: str,
        config: dict,
        experiment_mode: str = "D",
        notes: str = "",
        transfer_seconds: float = 0.0,
    ) -> JobRecord:
        self.dataset_dir(dataset_id)  # validates existence + id format
        job_id = uuid.uuid4().hex
        record = JobRecord(
            name=name,
            dataset_id=dataset_id,
            dataset_name=dataset_name,
            config=config,
            experiment_mode=experiment_mode,
            notes=notes,
            transfer_seconds=transfer_seconds,
            job_dir=self.jobs_dir / job_id,
            job_id=job_id,
        )
        record.job_dir.mkdir(parents=True, exist_ok=True)
        record.add_log("Job queued")
        with self.cond:
            self.jobs[record.id] = record
            self.pending.append(record.id)
            self.cond.notify_all()
        self._persist(record)
        return record

    def control(self, job_id: str, action: str) -> tuple[bool, str]:
        record = self.jobs.get(job_id)
        if record is None:
            return False, "job not found"
        if action == "pause":
            if record.status != "running":
                return False, "only a running job can be paused"
            record.control.pause()
            record.add_log("Pause requested")
            return True, "pause requested"
        if action == "resume":
            if record.status != "paused":
                return False, "job is not paused"
            record.control.resume()
            record.add_log("Resume requested")
            record.set_status("running")
            return True, "resume requested"
        if action == "cancel":
            if record.status not in ("queued", "preparing", "running", "paused"):
                return False, "job already finished"
            record.control.request_cancel()
            if record.status == "queued":
                with self.cond:
                    if job_id in self.pending:
                        self.pending.remove(job_id)
                record.set_status("cancelled")
                record.finished_at = time.strftime("%Y-%m-%d %H:%M:%S")
                record.add_log("Job cancelled while queued")
                self._persist(record)
            else:
                record.add_log("Cancel requested")
            return True, "cancel requested"
        return False, f"unknown action: {action}"

    def get(self, job_id: str) -> Optional[JobRecord]:
        return self.jobs.get(job_id)

    def list_jobs(self) -> list[dict]:
        with self.cond:
            order = {jid: idx + 1 for idx, jid in enumerate(self.pending)}
        items = []
        for record in sorted(self.jobs.values(), key=lambda r: r.created_at, reverse=True):
            items.append(record.snapshot(order.get(record.id, 0)))
        return items

    def remove(self, job_id: str) -> bool:
        record = self.jobs.get(job_id)
        if record is None:
            return False
        if record.status in ("running", "preparing"):
            return False
        with self.cond:
            self.jobs.pop(job_id, None)
            if job_id in self.pending:
                self.pending.remove(job_id)
        remove_tree(record.job_dir)
        return True

    def queue_length(self) -> int:
        with self.cond:
            return len(self.pending)

    def active_count(self) -> int:
        return sum(1 for r in self.jobs.values() if r.status in ("running", "preparing", "paused"))

    # --------------------------------------------------------------- client tracking
    def touch_client(self, ip: str) -> None:
        with self.clients_lock:
            self.clients[ip] = time.time()

    def connected_clients(self) -> list[str]:
        with self.clients_lock:
            cutoff = time.time() - 120
            for ip, seen in list(self.clients.items()):
                if seen < cutoff:
                    self.clients.pop(ip, None)
            return sorted(self.clients.keys())

    # ----------------------------------------------------------------- hardware
    def sample_hardware(self, record: Optional[JobRecord] = None) -> dict:
        stats = self.monitor.sample()
        self.last_hardware = stats
        if record is not None:
            record.observe_hardware(stats)
        return stats

    def hardware_snapshot(self) -> dict:
        stats = self.last_hardware or self.monitor.sample()
        return dict(stats)

    def _sampler_loop(self) -> None:
        while not self._stop.is_set():
            try:
                stats = self.monitor.sample()
                self.last_hardware = stats
                with self.cond:
                    active = self.jobs.get(self.active_id) if self.active_id else None
                if active is not None and active.status in ("preparing", "running", "paused"):
                    active.observe_hardware(stats)
            except Exception:
                log.exception("hardware sampling failed")
            self._stop.wait(1.0)

    # ------------------------------------------------------------------- worker
    def _worker_loop(self) -> None:
        from server.engine.runner import execute_job

        while not self._stop.is_set():
            with self.cond:
                while not self.pending and not self._stop.is_set():
                    self.cond.wait(0.5)
                if self._stop.is_set():
                    return
                job_id = self.pending.pop(0)
                record = self.jobs.get(job_id)
                self.active_id = job_id
            if record is None or record.status == "cancelled":
                with self.cond:
                    self.active_id = None
                continue
            self.sample_hardware(record)
            try:
                execute_job(record, self)
            except Exception as exc:  # runner already handles errors; be defensive
                log.exception("unhandled job failure")
                record.error = str(exc)
                record.set_status("failed")
            finally:
                self._persist(record)
                with self.cond:
                    self.active_id = None
                    self.cond.notify_all()

    # -------------------------------------------------------------- persistence
    def _persist(self, record: JobRecord) -> None:
        try:
            record.job_dir.mkdir(parents=True, exist_ok=True)
            (record.job_dir / "job.json").write_text(
                json.dumps(record.to_json(), indent=2, default=str), encoding="utf-8"
            )
        except Exception:
            log.exception("could not persist job %s", record.id)

    def _load_history(self) -> None:
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        for job_dir in sorted(self.jobs_dir.iterdir()):
            if not job_dir.is_dir() or not SAFE_ID.match(job_dir.name):
                continue
            manifest = job_dir / "job.json"
            if not manifest.exists():
                continue
            try:
                record = JobRecord.from_json(json.loads(manifest.read_text(encoding="utf-8")), job_dir)
            except Exception:
                log.exception("skipping unreadable job %s", job_dir.name)
                continue
            if record.status in ("queued", "preparing", "running", "paused"):
                record.status = "failed"
                record.error = "Server stopped while the job was active; it must be resubmitted."
                record.add_log("Job interrupted by a server shutdown")
            self.jobs[record.id] = record
        if self.jobs:
            log.info("Restored %d job record(s) from %s", len(self.jobs), self.jobs_dir)

    # ----------------------------------------------------------------- datasets
    def list_datasets(self) -> list[dict]:
        items = []
        for dataset_dir in sorted(self.datasets_dir.iterdir()) if self.datasets_dir.exists() else []:
            if not dataset_dir.is_dir():
                continue
            manifest = dataset_dir / "dataset.json"
            if not manifest.exists():
                continue
            try:
                payload = json.loads(manifest.read_text(encoding="utf-8"))
            except Exception:
                continue
            items.append(payload)
        return items

    def delete_dataset(self, dataset_id: str) -> bool:
        try:
            path = self.dataset_dir(dataset_id)
        except (ValueError, FileNotFoundError):
            return False
        for record in self.jobs.values():
            if record.dataset_id == dataset_id and record.status in ACTIVE_STATUSES:
                return False
        remove_tree(path)
        return True
