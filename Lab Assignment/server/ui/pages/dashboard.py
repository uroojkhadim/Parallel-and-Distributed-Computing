"""Server dashboard: control, live resources and the active training job."""

from __future__ import annotations

import shutil
import socket
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from server.services.firewall import add_firewall_rules
from server.ui.pages.base import ServerPage
from server.workers.server_thread import ApiServer  # noqa: F401  (type reference)
from shared.networking.protocol import DISCOVERY_PORT
from shared.training.runtime import describe_torch
from shared.ui import theme
from shared.ui.widgets import Badge, Card, KeyValueRow, RingGauge, StatCard, status_tone
from shared.utils.paths import human_duration, human_size


class ServerDashboardPage(ServerPage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Dashboard",
            "Server state, local resources, connected clients and the job currently training.",
        )
        firewall = QPushButton("Create firewall rules")
        firewall.setProperty("variant", "chip")
        firewall.clicked.connect(self._create_firewall_rules)
        self.header.add_action(firewall)

        self._build_stats()
        self._build_middle()
        self._build_active_job()
        self.body.addStretch(1)

    def _build_stats(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(14)
        self.state_stat = StatCard("Server", "Stopped", "Not accepting connections", "danger", "server")
        self.device_stat = StatCard("Compute device", "CPU", "Detecting…", "accent", "chip")
        self.jobs_stat = StatCard("Active jobs", "0", "Queue 0", "primary", "training")
        self.clients_stat = StatCard("Connected clients", "0", "—", "success", "network")
        for card in (self.state_stat, self.device_stat, self.jobs_stat, self.clients_stat):
            row.addWidget(card, 1)
        self.body.addLayout(row)

    def _build_middle(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)

        info = Card("Server identity")
        self.info_rows = {
            "name": KeyValueRow("Server name", self.window.config.name),
            "host": KeyValueRow("Hostname", socket.gethostname()),
            "ip": KeyValueRow("LAN IP address", self.window.config.local_ip()),
            "port": KeyValueRow("API port", str(self.window.config.port)),
            "discovery": KeyValueRow("Discovery port", f"UDP {DISCOVERY_PORT}"),
            "storage": KeyValueRow("Storage folder", str(self.window.manager.storage)),
        }
        for row_widget in self.info_rows.values():
            info.body().addWidget(row_widget)

        token_row = QHBoxLayout()
        token_row.addWidget(QLabel("Pairing token"))
        self.token_label = QLabel(self.window.config.token)
        self.token_label.setProperty("role", "mono")
        self.token_label.setStyleSheet(
            f"color: {theme.palette()['primary']}; font-family: 'Cascadia Mono', monospace; font-weight: 700;"
        )
        token_row.addWidget(self.token_label, 1)
        copy_button = QPushButton("Copy")
        copy_button.setProperty("variant", "chip")
        copy_button.clicked.connect(self._copy_token)
        token_row.addWidget(copy_button)
        info.body().addLayout(token_row)
        hint = QLabel(
            "The client asks for this token once. It is stored in %APPDATA%\\GPUShare\\config\\server.json."
        )
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        info.body().addWidget(hint)
        row.addWidget(info, 3)

        resources = Card("Resources")
        rings = QHBoxLayout()
        rings.setSpacing(10)
        self.cpu_gauge = RingGauge("CPU", 0, "primary")
        self.gpu_gauge = RingGauge("GPU", 0, "accent")
        self.ram_gauge = RingGauge("RAM", 0, "success")
        for gauge in (self.cpu_gauge, self.gpu_gauge, self.ram_gauge):
            rings.addWidget(gauge, 1)
        resources.body().addLayout(rings)
        self.resource_rows = {
            "gpu": KeyValueRow("GPU", "—"),
            "vram": KeyValueRow("GPU memory", "—"),
            "temp": KeyValueRow("GPU temperature", "—"),
            "torch": KeyValueRow("PyTorch", "—"),
            "disk": KeyValueRow("Free disk", "—"),
            "datasets": KeyValueRow("Datasets", "—"),
        }
        for row_widget in self.resource_rows.values():
            resources.body().addWidget(row_widget)
        self.clients_label = QLabel("Clients: —")
        self.clients_label.setProperty("role", "hint")
        self.clients_label.setWordWrap(True)
        resources.body().addWidget(self.clients_label)
        resources.body().addStretch(1)
        row.addWidget(resources, 2)
        self.body.addLayout(row)

    def _build_active_job(self) -> None:
        card = Card("Active training job")
        header = QHBoxLayout()
        self.job_badge = Badge("IDLE", "neutral")
        header.addWidget(self.job_badge)
        self.job_label = QLabel("No job is running. Waiting for a client submission.")
        self.job_label.setProperty("role", "muted")
        header.addWidget(self.job_label, 1)
        self.device_badge = Badge("DEVICE —", "neutral")
        header.addWidget(self.device_badge)
        card.body().addLayout(header)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setFormat("%p%")
        card.body().addWidget(self.progress)
        self.detail_label = QLabel("")
        self.detail_label.setProperty("role", "hint")
        self.detail_label.setWordWrap(True)
        card.body().addWidget(self.detail_label)

        controls = QHBoxLayout()
        self.pause_button = QPushButton("Pause")
        self.pause_button.setProperty("variant", "chip")
        self.pause_button.clicked.connect(lambda: self._control("pause"))
        controls.addWidget(self.pause_button)
        self.resume_button = QPushButton("Resume")
        self.resume_button.setProperty("variant", "chip")
        self.resume_button.clicked.connect(lambda: self._control("resume"))
        controls.addWidget(self.resume_button)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setProperty("variant", "danger")
        self.cancel_button.clicked.connect(lambda: self._control("cancel"))
        controls.addWidget(self.cancel_button)
        controls.addStretch(1)
        open_jobs = QPushButton("Open queue")
        open_jobs.setProperty("variant", "ghost")
        open_jobs.clicked.connect(lambda: self.window.show_page("jobs"))
        controls.addWidget(open_jobs)
        card.body().addLayout(controls)
        self.active_job_id: str | None = None
        self._set_job_buttons("idle")
        self.body.addWidget(card)

    # ------------------------------------------------------------------ refresh
    def refresh(self, manager) -> None:
        hardware = manager.sample_hardware()
        info = describe_torch()
        self.cpu_gauge.set_value(hardware.get("cpu_percent"), f"RAM {hardware.get('ram_percent', 0):.0f}%")
        self.ram_gauge.set_value(hardware.get("ram_percent"), "System memory")
        if hardware.get("gpu_available"):
            self.gpu_gauge.set_value(
                hardware.get("gpu_utilization") or 0,
                f"{hardware.get('gpu_memory_used_mb', 0):.0f}/{hardware.get('gpu_memory_total_mb', 0):.0f} MB",
            )
            self.device_stat.set_value(
                hardware.get("gpu_name") or "NVIDIA GPU",
                "CUDA ready" if info["cuda_available"] else "NVML only (no CUDA torch)",
            )
        else:
            self.gpu_gauge.set_value(0, "No NVIDIA GPU")
            self.device_stat.set_value("CPU only", "No NVIDIA GPU detected")
        self.resource_rows["gpu"].set_value(hardware.get("gpu_name") or "not available")
        vram_total = hardware.get("gpu_memory_total_mb")
        self.resource_rows["vram"].set_value(f"{vram_total:.0f} MB" if vram_total else "—")
        temp = hardware.get("gpu_temperature_c")
        self.resource_rows["temp"].set_value(f"{temp:.0f} °C" if temp is not None else "—")
        self.resource_rows["torch"].set_value(
            f"{info['version']} · CUDA {info['cuda_build'] or 'n/a'}"
        )
        try:
            usage = shutil.disk_usage(self.window.manager.storage)
            self.resource_rows["disk"].set_value(f"{human_size(usage.free)} free")
        except OSError:
            self.resource_rows["disk"].set_value("—")
        datasets = manager.list_datasets()
        self.resource_rows["datasets"].set_value(
            f"{len(datasets)} · {human_size(sum(d.get('size_bytes', 0) for d in datasets))}"
        )
        clients = manager.connected_clients()
        self.clients_label.setText("Clients: " + (", ".join(clients) if clients else "none connected"))
        self.clients_stat.set_value(str(len(clients)), ", ".join(clients) if clients else "No client connected")
        self.jobs_stat.set_value(
            str(manager.active_count()), f"Queue {manager.queue_length()}"
        )

        jobs = [j for j in manager.list_jobs() if j.get("status") in ("running", "preparing", "paused")]
        if not jobs:
            self.job_badge.set_status("IDLE", "neutral")
            self.job_label.setText("No job is running. Waiting for a client submission.")
            self.progress.setValue(0)
            self.detail_label.setText("")
            self.device_badge.set_status("DEVICE —", "neutral")
            self.active_job_id = None
            self._set_job_buttons("idle")
            return
        job = jobs[0]
        self.active_job_id = job.get("id")
        status = str(job.get("status", "running"))
        self.job_badge.set_status(status.upper(), status_tone(status))
        self.job_label.setText(
            f"{job.get('name')} · {job.get('id', '')[:8]} · {job.get('dataset_name', '')}"
        )
        progress = job.get("progress") or {}
        self.progress.setValue(int(float(progress.get("percent", 0)) * 10))
        self.detail_label.setText(
            f"Epoch {progress.get('epoch', 0)}/{progress.get('total_epochs', 0)} · "
            f"batch {progress.get('batch', 0)}/{progress.get('total_batches', 0)} · "
            f"train acc {float(progress.get('train_accuracy', 0)) * 100:.2f}% · "
            f"val acc {float(progress.get('val_accuracy', 0)) * 100:.2f}% · "
            f"elapsed {human_duration(progress.get('elapsed_seconds', 0))} · "
            f"ETA {human_duration(progress.get('eta_seconds', 0))}"
        )
        device = str(job.get("device_used", "cpu")).upper()
        requested = str(job.get("device_requested", "")).lower()
        if requested == "cuda" and device != "CUDA":
            self.device_badge.set_status("CPU FALLBACK", "warning")
        else:
            self.device_badge.set_status(f"DEVICE {device}", "success" if device == "CUDA" else "info")
        self._set_job_buttons(status)

    def _set_job_buttons(self, status: str) -> None:
        status = status.lower()
        self.pause_button.setEnabled(status == "running")
        self.resume_button.setEnabled(status == "paused")
        self.cancel_button.setEnabled(status in ("running", "paused", "preparing"))

    def _control(self, action: str) -> None:
        if not self.active_job_id:
            return
        ok, message = self.window.manager.control(self.active_job_id, action)
        if ok:
            self.window.toast_message(f"{message} for job {self.active_job_id[:8]}", "info")
        else:
            self.window.toast_message(message, "warning")

    def on_server_state(self, running: bool) -> None:
        if running:
            self.state_stat.set_value("Running", f"{self.window.config.local_ip()}:{self.window.config.port}")
        else:
            self.state_stat.set_value("Stopped", "Not accepting connections")

    def on_show(self) -> None:
        self.refresh(self.window.manager)
        self.on_server_state(self.window.running)
        self.token_label.setText(self.window.config.token)
        self.info_rows["name"].set_value(self.window.config.name)
        self.info_rows["ip"].set_value(self.window.config.local_ip())
        self.info_rows["port"].set_value(str(self.window.config.port))

    def _copy_token(self) -> None:
        QApplication.clipboard().setText(self.window.config.token)
        self.window.toast_message("Pairing token copied to the clipboard.", "success")

    def _create_firewall_rules(self) -> None:
        ok, message = add_firewall_rules(self.window.config.port, DISCOVERY_PORT)
        self.window.toast_message(message, "success" if ok else "warning", 12000)
