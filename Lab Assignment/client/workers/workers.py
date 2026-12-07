"""Background workers used by the client GUI.

Every network call, archive creation and training run happens here so the Qt
event loop never blocks.
"""

from __future__ import annotations

import logging
import time
import traceback
import uuid
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from client.network.api_client import ApiClient
from client.network.discovery import discover_servers
from client.network.transfer import DatasetTransfer, UploadCancelled
from client.services.analysis import analyze_dataset
from client.services.local_training import run_local_training
from shared.monitoring import HardwareMonitor
from shared.training.trainer import Callbacks, ControlState
from shared.utils.paths import storage_root

log = logging.getLogger("gpushare.client.workers")


class TaskWorker(QThread):
    """Runs one callable off the GUI thread."""

    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable, *args, **kwargs) -> None:
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:  # noqa: D401
        try:
            self.done.emit(self._fn(*self._args, **self._kwargs))
        except Exception as exc:
            log.debug("task failed: %s", exc, exc_info=True)
            self.failed.emit(str(exc) or exc.__class__.__name__)


class DiscoveryWorker(QThread):
    found = Signal(list)
    scan_done = Signal()

    def __init__(self, extra_hosts: list[str] | None = None, timeout: float = 2.5) -> None:
        super().__init__()
        self.extra_hosts = extra_hosts or []
        self.timeout = timeout

    def run(self) -> None:
        try:
            servers = discover_servers(self.timeout, self.extra_hosts)
            self.found.emit(servers)
        except Exception as exc:
            log.warning("discovery failed: %s", exc)
            self.found.emit([])
        finally:
            self.scan_done.emit()


class AnalyzeWorker(QThread):
    analyzed = Signal(dict)
    failed = Signal(str)

    def __init__(self, root: str, val_split: float, test_split: float, seed: int) -> None:
        super().__init__()
        self.root = root
        self.val_split = val_split
        self.test_split = test_split
        self.seed = seed

    def run(self) -> None:
        try:
            self.analyzed.emit(analyze_dataset(Path(self.root), self.val_split, self.test_split, self.seed))
        except Exception as exc:
            self.failed.emit(str(exc))


class TransferWorker(QThread):
    phase = Signal(str, float, str, float)  # phase, percent, detail, speed B/s
    log_line = Signal(str)
    completed = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        api: ApiClient,
        dataset_root: str,
        dataset_name: str,
        work_dir: Path,
        val_split: float,
        test_split: float,
        seed: int,
    ) -> None:
        super().__init__()
        self.transfer = DatasetTransfer(
            api,
            Path(dataset_root),
            dataset_name,
            Path(work_dir),
            val_split,
            test_split,
            seed,
        )
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            result = self.transfer.run(
                on_progress=lambda phase, percent, detail, speed: self.phase.emit(
                    phase, percent, detail, speed
                ),
                cancel=lambda: self._cancel,
            )
            self.log_line.emit(
                f"Dataset uploaded: {result['archive_bytes'] / 1024**2:.1f} MB in "
                f"{result['transfer_seconds']:.1f}s ({result['average_speed_bps'] / 1024**2:.1f} MB/s)"
            )
            self.completed.emit(result)
        except UploadCancelled:
            self.failed.emit("Upload cancelled")
        except Exception as exc:
            log.debug("transfer failed", exc_info=True)
            self.failed.emit(str(exc))


class SubmitJobWorker(QThread):
    completed = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        api: ApiClient,
        *,
        name: str,
        dataset_id: str,
        config: dict,
        experiment_mode: str,
        transfer_info: dict,
        notes: str = "",
    ) -> None:
        super().__init__()
        self.api = api
        self.payload = dict(
            name=name,
            dataset_id=dataset_id,
            config=config,
            experiment_mode=experiment_mode,
            transfer_info=transfer_info,
            notes=notes,
        )

    def run(self) -> None:
        try:
            response = self.api.submit_job(**self.payload)
            self.completed.emit(response.get("job", {}))
        except Exception as exc:
            self.failed.emit(str(exc))


class LocalTrainWorker(QThread):
    """Experiment A: real training on this computer."""

    log_line = Signal(str)
    status_changed = Signal(str)
    progress = Signal(dict)
    epoch = Signal(dict)
    telemetry = Signal(dict)
    completed = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        dataset_root: str,
        config: dict,
        job_name: str,
        output_dir: Path | None = None,
    ) -> None:
        super().__init__()
        self.dataset_root = dataset_root
        self.config = dict(config)
        self.job_name = job_name
        self.job_id = uuid.uuid4().hex
        self.control = ControlState()
        self.output_dir = Path(output_dir) if output_dir else storage_root("client") / "jobs" / self.job_id
        self.monitor = HardwareMonitor()
        self._last_progress_emit = 0.0
        self._last_telemetry = 0.0

    # ------------------------------------------------------------ user controls
    def pause(self) -> None:
        self.control.pause()

    def resume(self) -> None:
        self.control.resume()

    def cancel(self) -> None:
        self.control.request_cancel()

    # --------------------------------------------------------------------- run
    def _sample_telemetry(self, force: bool = False) -> None:
        now = time.time()
        if not force and now - self._last_telemetry < 1.0:
            return
        self._last_telemetry = now
        try:
            stats = self.monitor.sample()
            stats["device_in_use"] = "cpu"
            self.telemetry.emit(stats)
        except Exception:
            pass

    def run(self) -> None:
        callbacks = Callbacks(
            log=lambda message: self.log_line.emit(message),
            status=lambda status: self.status_changed.emit(status),
            progress=self._on_progress,
            epoch=lambda row: self.epoch.emit(row),
        )
        try:
            self._sample_telemetry(force=True)
            result = run_local_training(
                dataset_root=Path(self.dataset_root),
                config=self.config,
                output_dir=self.output_dir,
                callbacks=callbacks,
                control=self.control,
                job_name=self.job_name,
                job_id=self.job_id,
            )
            result["job_id"] = self.job_id
            result["job_name"] = self.job_name
            self.monitor.close()
            if result.get("status") == "completed":
                self.completed.emit(result)
            elif result.get("status") == "cancelled":
                self.failed.emit("Training cancelled")
            else:
                self.failed.emit(result.get("error") or "Training failed")
        except Exception as exc:
            log.error("local training failed: %s", traceback.format_exc(limit=3))
            self.monitor.close()
            self.failed.emit(str(exc))

    def _on_progress(self, data: dict) -> None:
        now = time.time()
        if now - self._last_progress_emit < 0.12 and data.get("percent", 0) < 100:
            self._sample_telemetry()
            return
        self._last_progress_emit = now
        self.progress.emit(data)
        self._sample_telemetry()


class DownloadWorker(QThread):
    progress = Signal(int, int)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, api: ApiClient, job_id: str, destination: Path) -> None:
        super().__init__()
        self.api = api
        self.job_id = job_id
        self.destination = Path(destination)
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            path = self.api.download_results(
                self.job_id,
                self.destination,
                progress=lambda done, total: self.progress.emit(done, total),
                cancel=lambda: self._cancel,
            )
            self.completed.emit(str(path))
        except Exception as exc:
            self.failed.emit(str(exc))
