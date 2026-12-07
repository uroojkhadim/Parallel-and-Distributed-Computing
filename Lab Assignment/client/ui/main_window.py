"""GPUShare Client main window and application orchestrator."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from client.network.api_client import ApiClient
from client.network.ws_client import JobSocket
from client.services.experiments import ExperimentStore
from client.services.settings import ClientSettings
from client.workers.workers import TaskWorker, TransferWorker
from shared.networking.protocol import DEFAULT_HTTP_PORT
from shared.ui import theme
from shared.ui.widgets import Badge, Toast, status_tone
from shared.utils.paths import APP_SUBTITLE, APP_TITLE

log = logging.getLogger("gpushare.client.window")

NAV_ITEMS = [
    ("dashboard", "Dashboard", "dashboard"),
    ("dataset", "Dataset", "dataset"),
    ("training", "Training", "training"),
    ("monitor", "Monitor", "monitor"),
    ("results", "Results", "results"),
    ("history", "History", "history"),
    ("experiments", "Experiments", "experiments"),
    ("settings", "Settings", "settings"),
]


class ClientWindow(QMainWindow):
    server_state_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_TITLE} Client — {APP_SUBTITLE}")
        self.setMinimumSize(1180, 760)
        self.resize(1380, 880)
        self.setWindowIcon(theme.logo_icon())

        self.settings = ClientSettings.load()
        self.experiments = ExperimentStore()
        self.api: ApiClient | None = None
        self.server_info: dict = {}
        self.server_status: dict = {}
        self.online = False
        self.analysis: dict | None = None
        self.current_job: dict | None = None
        self.job_source: str = ""
        self.last_submission: dict = {}
        self._connect_worker = None
        self._heartbeat_worker = None
        self._transfer_worker: TransferWorker | None = None
        self._submit_worker = None
        self._local_worker = None
        self._nav_buttons: dict[str, QPushButton] = {}

        self.job_socket = JobSocket(self)
        self.job_socket.job_update.connect(self._on_job_update)
        self.job_socket.connection_changed.connect(self._on_socket_state)

        self._build_ui()
        self.apply_theme(self.settings.theme)
        self._start_timers()

        QTimer.singleShot(400, self._auto_connect_saved)

    # ------------------------------------------------------------------- layout
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("Root")
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_sidebar())
        root.addWidget(self._build_content(), 1)
        self.setCentralWidget(central)

        self.toast = Toast(self)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(238)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 22, 16, 18)
        layout.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(theme.app_icon_pixmap(40))
        logo.setFixedSize(40, 40)
        brand_row.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        title = QLabel(APP_TITLE)
        title.setObjectName("BrandTitle")
        subtitle = QLabel("REMOTE AI COMPUTING")
        subtitle.setObjectName("BrandSubtitle")
        brand_text.addWidget(title)
        brand_text.addWidget(subtitle)
        brand_row.addLayout(brand_text)
        brand_row.addStretch(1)
        layout.addLayout(brand_row)
        layout.addSpacing(22)

        section = QLabel("WORKSPACE")
        section.setObjectName("NavSection")
        layout.addWidget(section)
        layout.addSpacing(6)

        nav_container = QWidget()
        nav_container.setObjectName("SidebarNav")
        nav_layout = QVBoxLayout(nav_container)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(3)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        for key, label, icon_name in NAV_ITEMS:
            button = QPushButton(f"  {label}")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setIconSize(QSize(18, 18))
            button.setMinimumHeight(38)
            button.setIcon(theme.icon(icon_name, theme.palette()["sidebar_text"], 18))
            button.clicked.connect(lambda _=False, page=key: self.show_page(page))
            self._nav_group.addButton(button)
            nav_layout.addWidget(button)
            self._nav_buttons[key] = button
        layout.addWidget(nav_container)
        layout.addStretch(1)

        separator = QFrame()
        separator.setFixedHeight(1)
        separator.setStyleSheet("background: rgba(255,255,255,0.08);")
        layout.addWidget(separator)
        layout.addSpacing(10)

        self.sidebar_status = QLabel("●  Not connected")
        self.sidebar_status.setObjectName("SidebarFooter")
        self.sidebar_status.setWordWrap(True)
        layout.addWidget(self.sidebar_status)
        footer = QLabel(f"v1.0 · {APP_SUBTITLE}")
        footer.setObjectName("SidebarFooter")
        footer.setWordWrap(True)
        layout.addWidget(footer)
        return sidebar

    def _build_content(self) -> QWidget:
        from client.ui.pages.dashboard import DashboardPage
        from client.ui.pages.dataset_page import DatasetPage
        from client.ui.pages.experiments_page import ExperimentsPage
        from client.ui.pages.history_page import HistoryPage
        from client.ui.pages.monitor_page import MonitorPage
        from client.ui.pages.results_page import ResultsPage
        from client.ui.pages.settings_page import SettingsPage
        from client.ui.pages.training_page import TrainingPage

        content = QWidget()
        content.setObjectName("ContentArea")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 18, 28, 22)
        layout.setSpacing(14)

        topbar = QHBoxLayout()
        topbar.setSpacing(10)
        self.connection_badge = Badge("OFFLINE", "danger")
        topbar.addWidget(self.connection_badge)
        self.connection_label = QLabel("Not connected to a server")
        self.connection_label.setProperty("role", "hint")
        topbar.addWidget(self.connection_label)
        topbar.addStretch(1)
        self.theme_button = QPushButton("Dark theme")
        self.theme_button.setProperty("variant", "chip")
        self.theme_button.setCursor(Qt.PointingHandCursor)
        self.theme_button.clicked.connect(self.toggle_theme)
        topbar.addWidget(self.theme_button)
        layout.addLayout(topbar)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {
            "dashboard": DashboardPage(self),
            "dataset": DatasetPage(self),
            "training": TrainingPage(self),
            "monitor": MonitorPage(self),
            "results": ResultsPage(self),
            "history": HistoryPage(self),
            "experiments": ExperimentsPage(self),
            "settings": SettingsPage(self),
        }
        for key, _label, _icon in NAV_ITEMS:
            self.stack.addWidget(self.pages[key])
        layout.addWidget(self.stack, 1)
        return content

    # -------------------------------------------------------------------- pages
    def show_page(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        button = self._nav_buttons.get(key)
        if button and not button.isChecked():
            button.setChecked(True)
        self._refresh_nav_icons()
        refresh = getattr(page, "on_show", None)
        if callable(refresh):
            refresh()

    def _refresh_nav_icons(self) -> None:
        palette = theme.palette()
        for key, _label, icon_name in NAV_ITEMS:
            button = self._nav_buttons.get(key)
            if button is None:
                continue
            color = "#ffffff" if button.isChecked() else palette["sidebar_text"]
            button.setIcon(theme.icon(icon_name, color, 18))

    # ------------------------------------------------------------------- theme
    def toggle_theme(self) -> None:
        self.apply_theme("dark" if self.settings.theme != "dark" else "light")

    def apply_theme(self, name: str) -> None:
        self.settings.theme = name
        self.settings.save()
        theme.set_theme(name)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.stylesheet(name))
        self.theme_button.setText("Light theme" if name == "dark" else "Dark theme")
        self._refresh_nav_icons()
        for page in self.pages.values():
            rebuild = getattr(page, "rebuild_theme", None)
            if callable(rebuild):
                rebuild()

    # ------------------------------------------------------------------ toasts
    def toast_message(self, message: str, tone: str = "info", duration: int = 5200) -> None:
        self.toast.show_message(message, tone, duration)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if getattr(self, "toast", None) is not None and self.toast.isVisible():
            self.toast._reposition()

    # --------------------------------------------------------------- connection
    def require_api(self) -> ApiClient | None:
        if self.api is None or not self.online:
            self.toast_message("Connect to a GPUShare Server first (Dashboard → Connection).", "warning")
            self.show_page("dashboard")
            return None
        return self.api

    def connect_to(self, host: str, port: int, token: str, name: str = "") -> None:
        host = (host or "").strip()
        if not host:
            self.toast_message("Enter the server IP address.", "warning")
            return
        try:
            port = int(port)
        except (TypeError, ValueError):
            self.toast_message("Port must be a number.", "danger")
            return
        api = ApiClient(host, port, token.strip())
        self.connection_badge.set_status("CONNECTING", "info")
        self.connection_label.setText(f"Connecting to {host}:{port}…")

        def probe():
            return {"info": api.ping(), "status": api.status()}

        worker = TaskWorker(probe)
        worker.done.connect(lambda payload: self._on_connected(api, payload, host, port, token.strip(), name))
        worker.failed.connect(lambda message: self._on_connect_failed(api, message))
        self._connect_worker = worker
        worker.start()

    def _on_connected(self, api: ApiClient, payload: dict, host: str, port: int, token: str, name: str) -> None:
        if self.api is not None and self.api is not api:
            self.api.close()
        self.api = api
        self.server_info = payload.get("info", {})
        self.server_status = payload.get("status", {})
        self.online = True
        self.settings.upsert_server(host=host, port=port, token=token, name=self.server_info.get("name") or name)
        self.settings.remember_last(host, port)
        self.connection_badge.set_status("ONLINE", "success")
        self.connection_label.setText(f"{self.server_info.get('name', 'GPUShare Server')} · {host}:{port}")
        self.sidebar_status.setText(
            f"●  Connected\n{self.server_info.get('gpu_name', 'CPU')}\n{host}:{port}"
        )
        self.server_state_changed.emit(True)
        self.toast_message(
            f"Connected to {self.server_info.get('name', 'server')} "
            f"({self.server_info.get('gpu_name', 'CPU')})",
            "success",
        )
        dashboard = self.pages.get("dashboard")
        if dashboard is not None:
            dashboard.on_server_connected()
        for page in self.pages.values():
            hook = getattr(page, "on_server_connected", None)
            if callable(hook) and page is not dashboard:
                hook()

    def _on_connect_failed(self, api: ApiClient, message: str) -> None:
        api.close()
        self.online = False
        self.connection_badge.set_status("OFFLINE", "danger")
        self.connection_label.setText("Not connected to a server")
        self.sidebar_status.setText("●  Not connected")
        self.toast_message(message, "danger", 8000)
        dashboard = self.pages.get("dashboard")
        if dashboard is not None:
            dashboard.set_connection_error(message)

    def disconnect_server(self) -> None:
        self.job_socket.close()
        if self.api is not None:
            self.api.close()
        self.api = None
        self.online = False
        self.server_info = {}
        self.server_status = {}
        self.connection_badge.set_status("OFFLINE", "danger")
        self.connection_label.setText("Disconnected")
        self.sidebar_status.setText("●  Not connected")
        self.server_state_changed.emit(False)
        self.toast_message("Disconnected from the server.", "info")
        self.pages["dashboard"].on_disconnected()

    def _auto_connect_saved(self) -> None:
        host, port = self.settings.last_host, int(self.settings.last_port or DEFAULT_HTTP_PORT)
        if not host:
            self.show_page("dashboard")
            return
        entry = self.settings.find_server(host, port)
        token = (entry or {}).get("token", "")
        self.connect_to(host, port, token, (entry or {}).get("name", ""))

    # -------------------------------------------------------------- heartbeat
    def _start_timers(self) -> None:
        self._heartbeat = QTimer(self)
        self._heartbeat.setInterval(10000)
        self._heartbeat.timeout.connect(self._heartbeat_tick)
        self._heartbeat.start()

    def _heartbeat_tick(self) -> None:
        if self.api is None or not self.online:
            return
        if self._heartbeat_worker is not None and self._heartbeat_worker.isRunning():
            return
        worker = TaskWorker(self.api.status)
        worker.done.connect(self._on_heartbeat_ok)
        worker.failed.connect(self._on_heartbeat_failed)
        self._heartbeat_worker = worker
        worker.start()

    def _on_heartbeat_ok(self, status: dict) -> None:
        self.server_status = status
        self.connection_badge.set_status("ONLINE", "success")
        dashboard = self.pages.get("dashboard")
        if dashboard is not None:
            dashboard.update_status(status)

    def _on_heartbeat_failed(self, message: str) -> None:
        if not self.online:
            return
        self.online = False
        self.connection_badge.set_status("RECONNECTING", "warning")
        self.connection_label.setText("Server unreachable — retrying automatically")
        self.sidebar_status.setText("●  Connection lost")
        self.job_socket.close()
        self.toast_message(f"Lost connection to the server: {message}", "danger", 8000)

    # ------------------------------------------------------------- submission
    def set_analysis(self, analysis: dict | None) -> None:
        self.analysis = analysis
        training = self.pages.get("training")
        if training is not None:
            training.on_dataset_changed()

    def start_remote_training(self, mode: str, config: dict, job_name: str) -> None:
        api = self.require_api()
        if api is None:
            return
        if not self.analysis:
            self.toast_message("Select and validate a dataset first.", "warning")
            self.show_page("dataset")
            return
        analysis = self.analysis
        self.last_submission = {
            "mode": mode.upper(),
            "config": dict(config),
            "dataset": analysis.get("name", "dataset"),
            "dataset_images": analysis.get("total_images", 0),
            "classes": len(analysis.get("classes", [])),
        }
        training = self.pages["training"]
        training.set_busy(True, "Uploading dataset…")

        worker = TransferWorker(
            api,
            analysis["root"],
            analysis.get("name") or "dataset",
            self.settings.work_dir,
            float(config["val_split"]),
            float(config["test_split"]),
            int(config["seed"]),
        )
        worker.phase.connect(training.on_transfer_phase)
        worker.log_line.connect(training.append_log)
        worker.completed.connect(lambda result: self._on_transfer_done(result, mode, config, job_name))
        worker.failed.connect(lambda message: self._on_transfer_failed(message))
        self._transfer_worker = worker
        worker.start()
        self.show_page("training")

    def _on_transfer_done(self, result: dict, mode: str, config: dict, job_name: str) -> None:
        training = self.pages["training"]
        self.last_submission["transfer"] = result
        training.on_transfer_phase("submitting", 100.0, "Submitting training job…", 0.0)
        if self.api is None:
            training.set_busy(False)
            self.toast_message("Connection lost before the job could be submitted.", "danger")
            return
        device = {"B": "cpu", "C": "cuda", "D": "auto"}.get(mode.upper(), "auto")
        job_config = dict(config)
        job_config["device"] = device
        transfer_info = {
            "transfer_seconds": result.get("transfer_seconds", 0.0),
            "dataset_name": result.get("summary", {}).get("name", "dataset"),
            "archive_bytes": result.get("archive_bytes", 0),
            "average_speed_bps": result.get("average_speed_bps", 0.0),
            "receive_seconds": result.get("receive_seconds", 0.0),
        }
        from client.workers.workers import SubmitJobWorker

        worker = SubmitJobWorker(
            self.api,
            name=job_name,
            dataset_id=result["dataset_id"],
            config=job_config,
            experiment_mode=mode.upper(),
            transfer_info=transfer_info,
            notes=f"Uploaded from {self.settings.last_host}",
        )
        worker.completed.connect(lambda job: self._on_job_submitted(job, job_config))
        worker.failed.connect(lambda message: self._on_submit_failed(message))
        self._submit_worker = worker
        worker.start()

    def _on_transfer_failed(self, message: str) -> None:
        self.pages["training"].set_busy(False)
        self.pages["training"].append_log(f"Transfer failed: {message}")
        self.toast_message(f"Dataset upload failed: {message}", "danger", 9000)

    def _on_submit_failed(self, message: str) -> None:
        self.pages["training"].set_busy(False)
        self.pages["training"].append_log(f"Submission failed: {message}")
        self.toast_message(f"Job submission failed: {message}", "danger", 9000)

    def _on_job_submitted(self, job: dict, config: dict) -> None:
        training = self.pages["training"]
        training.set_busy(False)
        training.append_log(f"Job {job.get('id', '')[:8]} queued on the server")
        self.last_submission["job_id"] = job.get("id")
        self.current_job = job
        self.job_source = "remote"
        monitor = self.pages["monitor"]
        monitor.start_remote(job, self.api, self.last_submission)
        self.show_page("monitor")
        self.toast_message("Training job submitted — monitoring started.", "success")

    def cancel_transfer(self) -> None:
        if self._transfer_worker is not None and self._transfer_worker.isRunning():
            self._transfer_worker.cancel()
            self.toast_message("Cancelling upload…", "warning")

    # --------------------------------------------------------------- local job
    def start_local_training(self, config: dict, job_name: str) -> None:
        if not self.analysis:
            self.toast_message("Select and validate a dataset first.", "warning")
            self.show_page("dataset")
            return
        from client.workers.workers import LocalTrainWorker

        analysis = self.analysis
        self.last_submission = {
            "mode": "A",
            "config": dict(config),
            "dataset": analysis.get("name", "dataset"),
            "dataset_images": analysis.get("total_images", 0),
            "classes": len(analysis.get("classes", [])),
        }
        worker = LocalTrainWorker(analysis["root"], config, job_name)
        job_stub = {
            "id": worker.job_id,
            "name": job_name,
            "status": "running",
            "config": dict(config),
            "device_requested": config.get("device", "auto"),
            "device_used": "cpu",
            "dataset_name": analysis.get("name", "dataset"),
            "class_names": analysis.get("classes", []),
            "progress": {"epoch": 0, "total_epochs": config.get("epochs", 0), "percent": 0.0},
            "history": [],
            "logs": [],
            "hardware": {},
            "metrics": {},
            "experiment_mode": "A",
        }
        self._local_worker = worker
        self.current_job = job_stub
        self.job_source = "local"
        monitor = self.pages["monitor"]
        monitor.start_local(worker, job_stub, self.last_submission)
        self.show_page("monitor")
        self.toast_message("Local training started on this computer.", "info")

    def _on_job_update(self, job: dict) -> None:
        self.current_job = job
        monitor = self.pages.get("monitor")
        if monitor is not None and self.job_source == "remote":
            monitor.apply_job(job)
        results = self.pages.get("results")
        if results is not None:
            results.note_job_update(job)

    def _on_socket_state(self, connected: bool) -> None:
        monitor = self.pages.get("monitor")
        if monitor is not None and self.job_source == "remote":
            monitor.set_socket_state(connected)

    # ------------------------------------------------------------- completion
    def on_job_finished(self, job: dict, source: str, artifacts: dict | None = None) -> None:
        if source == "remote" and self.job_socket.active:
            self.job_socket.close()
        submission = self.last_submission or {}
        metrics = job.get("metrics") or {}
        config = job.get("config") or submission.get("config") or {}
        hardware = job.get("hardware") or {}
        transfer = submission.get("transfer") or {}
        record = {
            "mode": str(job.get("experiment_mode") or submission.get("mode") or "D").upper(),
            "job_id": job.get("id", ""),
            "job_name": job.get("name", "training-run"),
            "dataset": submission.get("dataset") or job.get("dataset_name", ""),
            "dataset_images": submission.get("dataset_images", 0),
            "classes": len(job.get("class_names") or []) or submission.get("classes", 0),
            "model": config.get("model_name", ""),
            "epochs": config.get("epochs", ""),
            "batch_size": config.get("batch_size", ""),
            "image_size": config.get("image_size", ""),
            "device": metrics.get("device_used") or job.get("device_used", "cpu"),
            "gpu_name": metrics.get("gpu_name") or hardware.get("gpu_name", ""),
            "training_seconds": metrics.get("training_seconds", 0.0),
            "testing_seconds": metrics.get("testing_seconds", 0.0),
            "total_seconds": round(
                float(metrics.get("training_seconds", 0.0)) + float(metrics.get("testing_seconds", 0.0)), 3
            ),
            "transfer_seconds": transfer.get("transfer_seconds", metrics.get("transfer_seconds", 0.0)),
            "transfer_speed_mbps": (transfer.get("average_speed_bps", 0.0) / 1024**2),
            "test_accuracy": metrics.get("test_accuracy", 0.0),
            "val_accuracy": metrics.get("best_val_accuracy", 0.0),
            "test_loss": metrics.get("test_loss", 0.0),
            "peak_cpu_percent": metrics.get("peak_cpu_percent", hardware.get("cpu_percent", 0.0)),
            "peak_gpu_percent": metrics.get("peak_gpu_utilization", hardware.get("gpu_utilization") or 0.0),
            "peak_ram_percent": metrics.get("peak_ram_percent", hardware.get("ram_percent", 0.0)),
            "images_per_second": metrics.get("images_per_second", 0.0),
            "notes": job.get("notes", ""),
        }
        self.experiments.add(record)
        results_page = self.pages.get("results")
        if results_page is not None:
            results_page.on_job_completed(job, artifacts, job.get("id"))
        for key in ("history", "experiments"):
            page = self.pages.get(key)
            if page is not None:
                refresh = getattr(page, "refresh", None)
                if callable(refresh):
                    refresh()


def create_window() -> ClientWindow:
    return ClientWindow()
