"""Live training monitor: progress, charts, hardware, epochs and logs."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from client.ui.pages.base import BasePage
from shared.ui import theme
from shared.ui.widgets import (
    Badge,
    Card,
    ChartWidget,
    LogView,
    RingGauge,
    StatCard,
    status_tone,
)
from shared.utils.paths import human_duration


class MonitorPage(BasePage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Monitor",
            "Live training telemetry streamed over WebSocket from the server, or measured locally for experiment A.",
        )
        self.api = None
        self.job: dict | None = None
        self.source = "remote"
        self.worker = None
        self.submission: dict = {}
        self._reported = set()
        self._started_at = 0.0
        self._build()

    # ------------------------------------------------------------------- build
    def _build(self) -> None:
        self.pause_button = QPushButton("Pause")
        self.pause_button.setProperty("variant", "chip")
        self.pause_button.clicked.connect(lambda: self.control("pause"))
        self.header.add_action(self.pause_button)
        self.resume_button = QPushButton("Resume")
        self.resume_button.setProperty("variant", "chip")
        self.resume_button.clicked.connect(lambda: self.control("resume"))
        self.header.add_action(self.resume_button)
        self.cancel_button = QPushButton("Cancel job")
        self.cancel_button.setProperty("variant", "danger")
        self.cancel_button.clicked.connect(lambda: self.control("cancel"))
        self.header.add_action(self.cancel_button)

        info_row = QHBoxLayout()
        info_row.setSpacing(12)
        self.status_badge = Badge("IDLE", "neutral")
        info_row.addWidget(self.status_badge)
        self.job_label = QLabel("No job is being monitored yet.")
        self.job_label.setProperty("role", "muted")
        info_row.addWidget(self.job_label, 1)
        self.socket_badge = Badge("NO LINK", "neutral")
        info_row.addWidget(self.socket_badge)
        self.device_badge = Badge("DEVICE —", "neutral")
        info_row.addWidget(self.device_badge)
        self.body.addLayout(info_row)

        stats = QHBoxLayout()
        stats.setSpacing(14)
        self.epoch_stat = StatCard("Epoch", "0 / 0", "Not started", "primary", "training")
        self.train_acc_stat = StatCard("Train accuracy", "—", "Batch accuracy", "accent", "results")
        self.val_acc_stat = StatCard("Validation accuracy", "—", "Per epoch", "success", "check")
        self.eta_stat = StatCard("Elapsed", "0s", "ETA —", "primary", "history")
        for card in (self.epoch_stat, self.train_acc_stat, self.val_acc_stat, self.eta_stat):
            stats.addWidget(card, 1)
        self.body.addLayout(stats)

        progress_card = Card("Training progress")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        progress_card.body().addWidget(self.progress_bar)
        detail_row = QHBoxLayout()
        self.detail_label = QLabel("Waiting for a job.")
        self.detail_label.setProperty("role", "hint")
        detail_row.addWidget(self.detail_label, 1)
        self.status_detail = QLabel("")
        self.status_detail.setProperty("role", "hint")
        detail_row.addWidget(self.status_detail)
        progress_card.body().addLayout(detail_row)
        self.body.addWidget(progress_card)

        charts = QHBoxLayout()
        charts.setSpacing(16)
        self.accuracy_chart = ChartWidget("Accuracy vs epoch", "epoch", "%", percent=True)
        self.loss_chart = ChartWidget("Loss vs epoch", "epoch", "loss")
        charts.addWidget(self.accuracy_chart, 1)
        charts.addWidget(self.loss_chart, 1)
        self.body.addLayout(charts)

        hardware = Card("Hardware during training")
        rings = QHBoxLayout()
        rings.setSpacing(12)
        self.cpu_gauge = RingGauge("CPU", 0, "primary")
        self.gpu_gauge = RingGauge("GPU", 0, "accent")
        self.ram_gauge = RingGauge("RAM", 0, "success")
        for gauge in (self.cpu_gauge, self.gpu_gauge, self.ram_gauge):
            rings.addWidget(gauge, 1)
        hardware.body().addLayout(rings)
        self.gpu_note = QLabel("GPU telemetry appears when training runs on an NVIDIA GPU.")
        self.gpu_note.setProperty("role", "hint")
        self.gpu_note.setWordWrap(True)
        hardware.body().addWidget(self.gpu_note)
        self.body.addWidget(hardware)

        bottom = QHBoxLayout()
        bottom.setSpacing(16)
        epoch_card = Card("Epoch history")
        self.epoch_table = QTableWidget(0, 6)
        self.epoch_table.setHorizontalHeaderLabels(
            ["Epoch", "Train loss", "Train acc", "Val loss", "Val acc", "Time"]
        )
        self.epoch_table.verticalHeader().setVisible(False)
        self.epoch_table.setEditTriggers(QTableWidget.NoEditTriggers)
        header = self.epoch_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        self.epoch_table.setMinimumHeight(220)
        epoch_card.body().addWidget(self.epoch_table)
        bottom.addWidget(epoch_card, 3)

        log_card = Card("Live logs")
        self.log_view = LogView()
        self.log_view.setMinimumHeight(220)
        log_card.body().addWidget(self.log_view)
        bottom.addWidget(log_card, 2)
        self.body.addLayout(bottom)

        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._tick_elapsed)
        self._clock.start()

    # ---------------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if self.job is None:
            self._set_controls("idle")

    def start_remote(self, job: dict, api, submission: dict) -> None:
        self.source = "remote"
        self.api = api
        self.submission = submission or {}
        self.job = dict(job)
        self._started_at = time.time()
        self.epoch_table.setRowCount(0)
        self.log_view.setPlainText("")
        self.accuracy_chart.clear()
        self.loss_chart.clear()
        self._reported.clear()
        self.job_label.setText(f"{job.get('name', 'job')} · {job.get('id', '')[:8]} · server")
        self.socket_badge.set_status("CONNECTING", "info")
        if api is not None:
            self.window.job_socket.open(api.ws_job_url(job.get("id", "")), job.get("id", ""))
        self.apply_job(self.job)

    def start_local(self, worker, job_stub: dict, submission: dict) -> None:
        self.source = "local"
        self.api = None
        self.worker = worker
        self.submission = submission or {}
        self.job = dict(job_stub)
        self._started_at = time.time()
        self.epoch_table.setRowCount(0)
        self.log_view.setPlainText("")
        self.accuracy_chart.clear()
        self.loss_chart.clear()
        self._reported.clear()
        self.job_label.setText(f"{job_stub.get('name', 'job')} · local run on this computer")
        self.socket_badge.set_status("LOCAL", "info")
        worker.progress.connect(self._on_local_progress)
        worker.epoch.connect(self._on_local_epoch)
        worker.log_line.connect(self._on_local_log)
        worker.telemetry.connect(self._on_local_telemetry)
        worker.status_changed.connect(self._on_local_status)
        worker.completed.connect(self._on_local_completed)
        worker.failed.connect(self._on_local_failed)
        self.apply_job(self.job)

    def set_socket_state(self, connected: bool) -> None:
        if self.source != "remote":
            return
        self.socket_badge.set_status("LIVE" if connected else "RECONNECTING", "success" if connected else "warning")

    # ------------------------------------------------------------------- update
    def apply_job(self, job: dict) -> None:
        if not job:
            return
        self.job = job
        progress = job.get("progress") or {}
        status = str(job.get("status", "queued"))
        self.status_badge.set_status(status.upper(), status_tone(status))
        total_epochs = progress.get("total_epochs") or (job.get("config") or {}).get("epochs", 0) or 0
        epoch = progress.get("epoch", 0)
        self.epoch_stat.set_value(f"{epoch} / {total_epochs}", status.title())
        self.train_acc_stat.set_value(
            f"{float(progress.get('train_accuracy', 0)) * 100:.2f}%",
            f"loss {float(progress.get('train_loss', 0)):.4f}",
        )
        self.val_acc_stat.set_value(
            f"{float(progress.get('val_accuracy', 0)) * 100:.2f}%",
            f"loss {float(progress.get('val_loss', 0)):.4f}",
        )
        elapsed = float(progress.get("elapsed_seconds", 0) or 0)
        if not elapsed and self._started_at:
            elapsed = time.time() - self._started_at
        eta = float(progress.get("eta_seconds", 0) or 0)
        self.eta_stat.set_value(
            human_duration(elapsed),
            "calculating ETA…" if eta <= 0 and status in ("running", "preparing") else f"ETA {human_duration(eta)}",
        )
        percent = float(progress.get("percent", 0) or 0)
        self.progress_bar.setValue(int(percent * 10))
        batch = progress.get("batch", 0)
        total_batches = progress.get("total_batches", 0)
        self.detail_label.setText(
            f"Epoch {epoch}/{total_epochs}"
            + (f" · batch {batch}/{total_batches}" if total_batches else "")
            + f" · {human_duration(elapsed)} elapsed"
        )
        self.status_detail.setText(
            f"batch loss {float(progress.get('train_loss', 0)):.4f}"
            if status == "running" else status.title()
        )
        hardware = job.get("hardware") or {}
        self._apply_hardware(hardware, job)
        device_used = str(job.get("device_used") or "cpu").upper()
        requested = str(job.get("device_requested") or "").lower()
        if requested == "cuda" and device_used.lower() != "cuda":
            self.device_badge.set_status("CPU FALLBACK", "warning")
            self.device_badge.setToolTip(
                "CUDA was requested but is not available on the server; training ran on CPU."
            )
        else:
            self.device_badge.set_status(f"DEVICE {device_used}", "info" if device_used == "CPU" else "success")
        self._update_charts(job.get("history") or [])
        self._update_epoch_table(job.get("history") or [])
        logs = job.get("logs") or []
        if logs:
            self.log_view.set_lines(logs[-200:])
        self._set_controls(status)
        if status in ("completed", "failed", "cancelled") and job.get("id") not in self._reported:
            self._reported.add(job.get("id"))
            self._finish(job)

    def _apply_hardware(self, hardware: dict, job: dict) -> None:
        if not hardware:
            return
        self.cpu_gauge.set_value(hardware.get("cpu_percent"), f"RAM {hardware.get('ram_percent', 0):.0f}%")
        self.ram_gauge.set_value(hardware.get("ram_percent"), "System memory")
        gpu_util = hardware.get("gpu_utilization")
        vram_used = hardware.get("gpu_memory_used_mb")
        vram_total = hardware.get("gpu_memory_total_mb")
        self.gpu_gauge.set_value(
            gpu_util if gpu_util is not None else 0,
            f"{vram_used:.0f}/{vram_total:.0f} MB" if vram_used and vram_total else "not available",
        )
        name = hardware.get("gpu_name") or ""
        temp = hardware.get("gpu_temperature_c")
        if hardware.get("gpu_available") or (name and str(job.get("device_used")).lower() == "cuda"):
            self.gpu_note.setText(
                f"{name or 'NVIDIA GPU'}"
                + (f" · {temp:.0f} °C" if temp is not None else "")
                + (f" · {vram_used:.0f} / {vram_total:.0f} MB VRAM" if vram_used and vram_total else "")
            )
        else:
            self.gpu_note.setText("No GPU telemetry: training is using the CPU on this machine.")

    def _update_charts(self, history: list) -> None:
        if not history:
            return
        epochs = [row["epoch"] for row in history]
        self.accuracy_chart.set_series(
            [
                {
                    "label": "Train",
                    "color": theme.palette()["primary"],
                    "points": list(zip(epochs, [row["train_accuracy"] * 100 for row in history])),
                },
                {
                    "label": "Validation",
                    "color": theme.palette()["accent"],
                    "points": list(zip(epochs, [row["val_accuracy"] * 100 for row in history])),
                },
            ]
        )
        self.loss_chart.set_series(
            [
                {
                    "label": "Train",
                    "color": theme.palette()["primary"],
                    "points": list(zip(epochs, [row["train_loss"] for row in history])),
                },
                {
                    "label": "Validation",
                    "color": theme.palette()["success"],
                    "points": list(zip(epochs, [row["val_loss"] for row in history])),
                },
            ]
        )

    def _update_epoch_table(self, history: list) -> None:
        if len(history) == self.epoch_table.rowCount():
            return
        self.epoch_table.setRowCount(len(history))
        for row_index, row in enumerate(history):
            values = [
                row.get("epoch", ""),
                f"{row.get('train_loss', 0):.4f}",
                f"{row.get('train_accuracy', 0) * 100:.2f}%",
                f"{row.get('val_loss', 0):.4f}",
                f"{row.get('val_accuracy', 0) * 100:.2f}%",
                f"{row.get('seconds', 0):.1f}s",
            ]
            for column, value in enumerate(values):
                self.epoch_table.setItem(row_index, column, QTableWidgetItem(str(value)))
        if history:
            self.epoch_table.scrollToBottom()

    def _set_controls(self, status: str) -> None:
        status = status.lower()
        self.pause_button.setEnabled(status == "running")
        self.resume_button.setEnabled(status == "paused")
        self.cancel_button.setEnabled(status in ("queued", "preparing", "running", "paused"))

    def _tick_elapsed(self) -> None:
        if self.job is None or self.source == "remote":
            return
        if str(self.job.get("status")) in ("running", "paused") and self._started_at:
            elapsed = time.time() - self._started_at
            self.eta_stat.set_value(human_duration(elapsed), self.eta_stat.caption_label.text())

    # ------------------------------------------------------------------ control
    def control(self, action: str) -> None:
        if self.job is None:
            return
        if self.source == "local":
            if self.worker is None:
                return
            if action == "pause":
                self.worker.pause()
                self.status_badge.set_status("PAUSED", "warning")
            elif action == "resume":
                self.worker.resume()
                self.status_badge.set_status("RUNNING", "info")
            elif action == "cancel":
                self.worker.cancel()
                self.window.toast_message("Cancel requested — the current batch will finish first.", "warning")
            return
        if self.api is None:
            self.window.toast_message("Not connected to the server.", "danger")
            return
        from client.workers.workers import TaskWorker

        worker = TaskWorker(self.api.control_job, self.job.get("id", ""), action)
        worker.done.connect(lambda result: self._on_control_result(action, result))
        worker.failed.connect(lambda message: self.window.toast_message(message, "danger"))
        self._control_worker = worker
        worker.start()

    def _on_control_result(self, action: str, result: dict) -> None:
        self.window.toast_message(f"Server: {result.get('message', action)}", "info")
        if action == "pause":
            self.status_badge.set_status("PAUSING", "warning")
        elif action == "resume":
            self.status_badge.set_status("RESUMING", "info")

    # ------------------------------------------------------------------- local
    def _on_local_status(self, status: str) -> None:
        if self.job is not None:
            self.job["status"] = status
            self.status_badge.set_status(status.upper(), status_tone(status))
            self._set_controls(status)

    def _on_local_progress(self, data: dict) -> None:
        if self.job is None:
            return
        self.job["progress"] = {**self.job.get("progress", {}), **data}
        self.job["status"] = data.get("status", "running")
        if data.get("device"):
            self.job["device_used"] = data["device"]
        self.apply_job(self.job)

    def _on_local_epoch(self, row: dict) -> None:
        if self.job is None:
            return
        self.job.setdefault("history", []).append(row)
        self._update_charts(self.job["history"])
        self._update_epoch_table(self.job["history"])

    def _on_local_log(self, line: str) -> None:
        if self.job is None:
            return
        self.job.setdefault("logs", []).append(line)
        self.log_view.append_line(line)

    def _on_local_telemetry(self, stats: dict) -> None:
        if self.job is None:
            return
        self.job["hardware"] = {**self.job.get("hardware", {}), **stats}
        self._apply_hardware(self.job["hardware"], self.job)

    def _on_local_completed(self, result: dict) -> None:
        if self.job is None:
            return
        self.job["status"] = "completed"
        self.job["metrics"] = result.get("metrics", {})
        self.job["history"] = result.get("history", [])
        self.job["device_used"] = result.get("device_used", "cpu")
        self.job["artifacts"] = result.get("artifacts", {})
        self.job["logs"] = self.job.get("logs", []) + ["Training finished"]
        self.apply_job(self.job)
        self._finish(self.job, artifacts=result.get("artifacts"))

    def _on_local_failed(self, message: str) -> None:
        if self.job is None:
            return
        cancelled = "cancel" in message.lower()
        self.job["status"] = "cancelled" if cancelled else "failed"
        self.job["error"] = message
        self.log_view.append_line(f"ERROR: {message}")
        self.apply_job(self.job)
        self.window.toast_message(
            "Training cancelled." if cancelled else f"Training failed: {message}",
            "warning" if cancelled else "danger",
            9000,
        )

    # ------------------------------------------------------------------ finish
    def _finish(self, job: dict, artifacts: dict | None = None) -> None:
        status = job.get("status")
        if status == "completed":
            self.window.toast_message(
                f"Training completed · test accuracy "
                f"{float((job.get('metrics') or {}).get('test_accuracy', 0)) * 100:.2f}%",
                "success",
                7000,
            )
        elif status == "failed":
            self.window.toast_message(
                f"Training failed: {job.get('error') or 'see logs'}", "danger", 9000
            )
        if status == "completed":
            self.window.on_job_finished(job, self.source, artifacts)
