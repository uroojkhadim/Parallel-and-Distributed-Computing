"""Client dashboard: connection, LAN discovery, server telemetry and recent jobs."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from client.ui.pages.base import BasePage
from client.workers.workers import DiscoveryWorker, TaskWorker
from shared.networking.protocol import DEFAULT_HTTP_PORT
from shared.ui import theme
from shared.ui.widgets import Badge, Card, KeyValueRow, RingGauge, StatCard, status_tone


class DashboardPage(BasePage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Dashboard",
            "Connect to a LAN compute server, track its resources and launch training jobs.",
        )
        self._jobs_worker = None
        self._discovery_worker = None

        refresh = QPushButton("Refresh")
        refresh.setProperty("variant", "chip")
        refresh.clicked.connect(self.refresh_jobs)
        self.header.add_action(refresh)
        self.discover_button = QPushButton("Scan LAN")
        self.discover_button.setProperty("variant", "primary")
        self.discover_button.clicked.connect(self.scan_lan)
        self.header.add_action(self.discover_button)

        self._build_stats()
        self._build_middle()
        self._build_recent_jobs()
        self.body.addStretch(1)

    # ------------------------------------------------------------------- build
    def _build_stats(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(14)
        self.connection_stat = StatCard("Connection", "Offline", "No server connected", "danger", "network")
        self.gpu_stat = StatCard("Server GPU", "—", "Waiting for connection", "accent", "chip")
        self.active_stat = StatCard("Active jobs", "0", "Nothing training", "primary", "training")
        self.queue_stat = StatCard("Queue", "0", "No waiting jobs", "success", "history")
        for card in (self.connection_stat, self.gpu_stat, self.active_stat, self.queue_stat):
            row.addWidget(card, 1)
        self.body.addLayout(row)

    def _build_middle(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)

        connection_card = Card("Server connection")
        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.addWidget(QLabel("Server IP"), 0, 0)
        self.host_edit = QLineEdit(self.window.settings.last_host or "")
        self.host_edit.setPlaceholderText("192.168.1.50")
        form.addWidget(self.host_edit, 0, 1)
        form.addWidget(QLabel("Port"), 0, 2)
        self.port_edit = QSpinBox()
        self.port_edit.setRange(1, 65535)
        self.port_edit.setValue(int(self.window.settings.last_port or DEFAULT_HTTP_PORT))
        form.addWidget(self.port_edit, 0, 3)
        form.addWidget(QLabel("Pairing token"), 1, 0)
        entry = self.window.settings.find_server(
            self.host_edit.text(), self.port_edit.value()
        ) or {}
        self.token_edit = QLineEdit(entry.get("token", ""))
        self.token_edit.setPlaceholderText("Token shown in GPUShare Server")
        self.token_edit.setEchoMode(QLineEdit.Password)
        form.addWidget(self.token_edit, 1, 1, 1, 3)
        connection_card.body().addLayout(form)

        buttons = QHBoxLayout()
        self.connect_button = QPushButton("Connect")
        self.connect_button.setProperty("variant", "primary")
        self.connect_button.clicked.connect(self._connect)
        buttons.addWidget(self.connect_button)
        self.disconnect_button = QPushButton("Disconnect")
        self.disconnect_button.setProperty("variant", "danger")
        self.disconnect_button.clicked.connect(self.window.disconnect_server)
        buttons.addWidget(self.disconnect_button)
        buttons.addStretch(1)
        connection_card.body().addLayout(buttons)

        self.connection_hint = QLabel("Use Scan LAN to find servers automatically, or type the IP address.")
        self.connection_hint.setProperty("role", "hint")
        self.connection_hint.setWordWrap(True)
        connection_card.body().addWidget(self.connection_hint)

        connection_card.body().addWidget(
            QLabel("DISCOVERED SERVERS")
        )
        connection_card.body().itemAt(connection_card.body().count() - 1).widget().setProperty(
            "role", "cardTitle"
        )
        self.discovered_container = QWidget()
        self.discovered_layout = QVBoxLayout(self.discovered_container)
        self.discovered_layout.setContentsMargins(0, 0, 0, 0)
        self.discovered_layout.setSpacing(6)
        self.discovered_empty = QLabel("No servers discovered yet. Press Scan LAN.")
        self.discovered_empty.setProperty("role", "hint")
        self.discovered_layout.addWidget(self.discovered_empty)
        connection_card.body().addWidget(self.discovered_container)

        row.addWidget(connection_card, 3)

        hardware_card = Card("Server resources")
        rings = QHBoxLayout()
        rings.setSpacing(10)
        self.cpu_gauge = RingGauge("CPU", 0, "primary")
        self.gpu_gauge = RingGauge("GPU", 0, "accent")
        self.ram_gauge = RingGauge("RAM", 0, "success")
        for gauge in (self.cpu_gauge, self.gpu_gauge, self.ram_gauge):
            rings.addWidget(gauge, 1)
        hardware_card.body().addLayout(rings)

        self.hw_rows = {
            "device": KeyValueRow("Execution device", "—"),
            "torch": KeyValueRow("PyTorch", "—"),
            "gpu": KeyValueRow("GPU", "—"),
            "vram": KeyValueRow("GPU memory", "—"),
            "temp": KeyValueRow("GPU temperature", "—"),
            "clients": KeyValueRow("Connected clients", "—"),
        }
        for row_widget in self.hw_rows.values():
            hardware_card.body().addWidget(row_widget)
        hardware_card.body().addStretch(1)
        row.addWidget(hardware_card, 2)
        self.body.addLayout(row)

    def _build_recent_jobs(self) -> None:
        card = Card("Recent jobs")
        self.jobs_table = QTableWidget(0, 6)
        self.jobs_table.setHorizontalHeaderLabels(
            ["Job", "Status", "Mode", "Device", "Test accuracy", "Created"]
        )
        self.jobs_table.verticalHeader().setVisible(False)
        self.jobs_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.jobs_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.jobs_table.setMinimumHeight(190)
        header = self.jobs_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 6):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        card.body().addWidget(self.jobs_table)
        self.jobs_hint = QLabel("Connect to a server to see its job history.")
        self.jobs_hint.setProperty("role", "hint")
        card.body().addWidget(self.jobs_hint)
        self.body.addWidget(card)

    # ------------------------------------------------------------------ events
    def on_show(self) -> None:
        if self.window.online:
            self.refresh_jobs()
            self.update_status(self.window.server_status)

    def on_server_connected(self) -> None:
        self.connection_stat.set_value("Online", self.window.server_info.get("name", "server"))
        self.connection_stat.value_label.setStyleSheet(f"color: {theme.palette()['success']};")
        self.connect_button.setText("Reconnect")
        self.token_edit.setText(
            (self.window.settings.find_server(
                self.window.api.host if self.window.api else "", self.window.api.port if self.window.api else 0
            ) or {}).get("token", self.token_edit.text())
        )
        self.update_status(self.window.server_status)
        self.refresh_jobs()

    def on_disconnected(self) -> None:
        palette = theme.palette()
        self.connection_stat.set_value("Offline", "No server connected")
        self.connection_stat.value_label.setStyleSheet(f"color: {palette['danger']};")
        self.cpu_gauge.set_value(0, "")
        self.gpu_gauge.set_value(0, "")
        self.ram_gauge.set_value(0, "")
        for key_row in self.hw_rows.values():
            key_row.set_value("—")
        self.gpu_stat.set_value("—", "Waiting for connection")
        self.active_stat.set_value("0", "Nothing training")
        self.queue_stat.set_value("0", "No waiting jobs")
        self.jobs_table.setRowCount(0)
        self.jobs_hint.setText("Connect to a server to see its job history.")

    def set_connection_error(self, message: str) -> None:
        self.connection_stat.set_value("Offline", "Connection failed")
        self.connection_stat.value_label.setStyleSheet(f"color: {theme.palette()['danger']};")
        self.connection_hint.setText(message)
        self.connection_hint.setStyleSheet(f"color: {theme.palette()['danger']};")

    def _connect(self) -> None:
        if self.token_edit.text().strip() == "":
            self.window.toast_message("Enter the pairing token shown in GPUShare Server.", "warning")
            return
        self.host_edit.setText(self.host_edit.text().strip())
        self.window.connect_to(
            self.host_edit.text(), self.port_edit.value(), self.token_edit.text(), self.host_edit.text()
        )

    def scan_lan(self) -> None:
        if self._discovery_worker is not None and self._discovery_worker.isRunning():
            return
        self.discover_button.setEnabled(False)
        self.discover_button.setText("Scanning…")
        self.discovered_empty.setText("Scanning the local network for GPUShare servers…")
        worker = DiscoveryWorker(timeout=2.5)
        worker.found.connect(self._on_discovered)
        worker.scan_done.connect(self._on_scan_done)
        self._discovery_worker = worker
        worker.start()

    def _on_scan_done(self) -> None:
        self.discover_button.setEnabled(True)
        self.discover_button.setText("Scan LAN")

    def _on_discovered(self, servers: list) -> None:
        while self.discovered_layout.count():
            item = self.discovered_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if not servers:
            label = QLabel(
                "No server responded. Make sure GPUShare Server is running, both computers are on the "
                "same network, and the firewall allows UDP 50505."
            )
            label.setWordWrap(True)
            label.setProperty("role", "hint")
            self.discovered_layout.addWidget(label)
            return
        for server in servers:
            label = QLabel(
                f"Name: {server.name}\nGPU: {server.gpu}\nAddress: {server.ip}:{server.port}"
            )
            button = QPushButton(f"{server.name}  ·  {server.ip}:{server.port}")
            button.setProperty("variant", "chip")
            button.setToolTip(label.text())
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(
                lambda _=False, s=server: self._use_discovered(s)
            )
            self.discovered_layout.addWidget(button)

    def _use_discovered(self, server) -> None:
        self.host_edit.setText(server.ip)
        self.port_edit.setValue(server.port)
        entry = self.window.settings.find_server(server.ip, server.port) or {}
        if entry.get("token"):
            self.token_edit.setText(entry["token"])
        self.connection_hint.setText(
            f"Selected {server.name} ({server.gpu}). Enter its pairing token if this is a first-time connection."
        )

    def update_status(self, status: dict) -> None:
        if not status:
            return
        hardware = status.get("hardware", {}) or {}
        self.connection_stat.set_value("Online", status.get("name", "server"))
        self.cpu_gauge.set_value(
            hardware.get("cpu_percent"), f"RAM {hardware.get('ram_percent', 0):.0f}%"
        )
        self.ram_gauge.set_value(hardware.get("ram_percent"), "System memory")
        if hardware.get("gpu_available"):
            vram_used = hardware.get("gpu_memory_used_mb") or 0
            vram_total = hardware.get("gpu_memory_total_mb") or 0
            self.gpu_gauge.set_value(
                hardware.get("gpu_utilization") or 0,
                f"{vram_used:.0f}/{vram_total:.0f} MB" if vram_total else "",
            )
            self.gpu_stat.set_value(
                hardware.get("gpu_name") or "NVIDIA GPU",
                f"{vram_total:.0f} MB VRAM" if vram_total else "NVML available",
            )
            self.gpu_stat.caption_label.setStyleSheet(f"color: {theme.palette()['accent']};")
        else:
            self.gpu_gauge.set_value(0, "No NVIDIA GPU")
            self.gpu_stat.set_value("CPU only", "No NVIDIA GPU detected")
            self.gpu_stat.caption_label.setStyleSheet(f"color: {theme.palette()['muted']};")
        self.active_stat.set_value(str(status.get("active_jobs", 0)), "Running now")
        self.queue_stat.set_value(str(status.get("queue_length", 0)), "Waiting to start")
        torch_ok = status.get("torch_cuda")
        self.hw_rows["device"].set_value("CUDA GPU" if torch_ok else "CPU")
        self.hw_rows["torch"].set_value(status.get("version", "—"))
        self.hw_rows["gpu"].set_value(hardware.get("gpu_name") or "not available")
        vram_total = hardware.get("gpu_memory_total_mb")
        self.hw_rows["vram"].set_value(f"{vram_total:.0f} MB" if vram_total else "—")
        temp = hardware.get("gpu_temperature_c")
        self.hw_rows["temp"].set_value(f"{temp:.0f} °C" if temp is not None else "not reported")
        self.hw_rows["clients"].set_value(", ".join(status.get("connected_clients", [])) or "—")

    def refresh_jobs(self) -> None:
        api = self.window.api if self.window.online else None
        if api is None:
            return
        if self._jobs_worker is not None and self._jobs_worker.isRunning():
            return
        worker = TaskWorker(api.list_jobs)
        worker.done.connect(self._populate_jobs)
        worker.failed.connect(lambda message: self.jobs_hint.setText(f"Could not load jobs: {message}"))
        self._jobs_worker = worker
        worker.start()

    def _populate_jobs(self, jobs: list) -> None:
        self.jobs_table.setRowCount(0)
        if not jobs:
            self.jobs_hint.setText("No jobs yet. Prepare a dataset and submit a training job.")
            return
        self.jobs_hint.setText(f"{len(jobs)} job(s) stored on the server.")
        for job in jobs[:8]:
            row = self.jobs_table.rowCount()
            self.jobs_table.insertRow(row)
            metrics = job.get("metrics") or {}
            accuracy = metrics.get("test_accuracy")
            values = [
                job.get("name", "—"),
                job.get("status", "—"),
                job.get("experiment_mode", "—"),
                job.get("device_used", "—"),
                f"{float(accuracy) * 100:.2f}%" if accuracy is not None else "—",
                job.get("created_at", "—"),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 1:
                    tone = status_tone(str(value))
                    color_key = {
                        "success": "success",
                        "danger": "danger",
                        "info": "primary",
                        "warning": "warning",
                    }.get(tone, "muted")
                    item.setForeground(theme.color(color_key))
                self.jobs_table.setItem(row, column, item)
        active = sum(1 for j in jobs if j.get("status") in ("running", "preparing", "paused"))
        queued = sum(1 for j in jobs if j.get("status") == "queued")
        self.active_stat.set_value(str(active), "Running now")
        self.queue_stat.set_value(str(queued), "Waiting to start")

    def rebuild_theme(self) -> None:
        self.on_disconnected() if not self.window.online else self.update_status(self.window.server_status)
