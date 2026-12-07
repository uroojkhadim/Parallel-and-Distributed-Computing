"""GPUShare Server main window: hosts the API, job queue and LAN discovery."""

from __future__ import annotations

import logging
import socket

from PySide6.QtCore import QSize, Qt, QTimer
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

from server.config import ServerConfig
from server.services.discovery import DiscoveryResponder
from server.services.jobs import JobManager
from server.workers.server_thread import ApiServer
from shared.networking.protocol import DISCOVERY_PORT
from shared.training.runtime import describe_torch, gpu_label
from shared.ui import theme
from shared.ui.widgets import Badge, Toast
from shared.utils.paths import APP_SUBTITLE, APP_TITLE, APP_VERSION, storage_root

log = logging.getLogger("gpushare.server.window")

NAV_ITEMS = [
    ("dashboard", "Dashboard", "dashboard"),
    ("jobs", "Jobs & queue", "training"),
    ("datasets", "Datasets", "dataset"),
    ("logs", "Logs", "monitor"),
    ("settings", "Settings", "settings"),
]


class ServerWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_TITLE} Server — {APP_SUBTITLE}")
        self.setMinimumSize(1180, 760)
        self.resize(1400, 880)
        self.setWindowIcon(theme.logo_icon())

        self.config = ServerConfig.load()
        self.manager = JobManager(storage_root("server"), self.config)
        self.manager.start()
        self.discovery = DiscoveryResponder(self._announcement)
        self.api_server: ApiServer | None = None
        self.running = False
        self.startup_error: str | None = None
        self._nav_buttons: dict[str, QPushButton] = {}

        self._build_ui()
        self.apply_theme(self.config.theme)
        self._start_timer()
        QTimer.singleShot(300, self._maybe_autostart)

    def _announcement(self):
        from shared.networking.protocol import ServerAnnouncement

        info = describe_torch()
        return ServerAnnouncement(
            name=self.config.name,
            hostname=socket.gethostname(),
            ip=self.config.local_ip(),
            port=int(self.config.port),
            version=APP_VERSION,
            auth_required=self.config.auth_required,
            gpu=info["gpu_name"] or "CPU",
            status="busy" if self.manager.active_count() else "idle",
        )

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

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(theme.app_icon_pixmap(40))
        logo.setFixedSize(40, 40)
        brand.addWidget(logo)
        text = QVBoxLayout()
        text.setSpacing(0)
        title = QLabel(APP_TITLE)
        title.setObjectName("BrandTitle")
        subtitle = QLabel("COMPUTE SERVER")
        subtitle.setObjectName("BrandSubtitle")
        text.addWidget(title)
        text.addWidget(subtitle)
        brand.addLayout(text)
        brand.addStretch(1)
        layout.addLayout(brand)
        layout.addSpacing(22)

        section = QLabel("CONTROL")
        section.setObjectName("NavSection")
        layout.addWidget(section)
        layout.addSpacing(6)

        nav = QWidget()
        nav.setObjectName("SidebarNav")
        nav_layout = QVBoxLayout(nav)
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
        layout.addWidget(nav)
        layout.addStretch(1)

        separator = QFrame()
        separator.setFixedHeight(1)
        separator.setStyleSheet("background: rgba(255,255,255,0.08);")
        layout.addWidget(separator)
        layout.addSpacing(10)
        self.sidebar_status = QLabel("●  Server stopped")
        self.sidebar_status.setObjectName("SidebarFooter")
        self.sidebar_status.setWordWrap(True)
        layout.addWidget(self.sidebar_status)
        footer = QLabel(f"v{APP_VERSION} · {gpu_label()}")
        footer.setObjectName("SidebarFooter")
        footer.setWordWrap(True)
        layout.addWidget(footer)
        return sidebar

    def _build_content(self) -> QWidget:
        from server.ui.pages.dashboard import ServerDashboardPage
        from server.ui.pages.datasets import ServerDatasetsPage
        from server.ui.pages.jobs import ServerJobsPage
        from server.ui.pages.logs import ServerLogsPage
        from server.ui.pages.settings import ServerSettingsPage

        content = QWidget()
        content.setObjectName("ContentArea")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 18, 28, 22)
        layout.setSpacing(14)

        topbar = QHBoxLayout()
        self.state_badge = Badge("STOPPED", "danger")
        topbar.addWidget(self.state_badge)
        self.address_label = QLabel("Server is not running")
        self.address_label.setProperty("role", "hint")
        topbar.addWidget(self.address_label)
        topbar.addStretch(1)
        self.toggle_button = QPushButton("Start server")
        self.toggle_button.setProperty("variant", "primary")
        self.toggle_button.clicked.connect(self.toggle_server)
        topbar.addWidget(self.toggle_button)
        self.theme_button = QPushButton("Dark theme")
        self.theme_button.setProperty("variant", "chip")
        self.theme_button.clicked.connect(self.toggle_theme)
        topbar.addWidget(self.theme_button)
        layout.addLayout(topbar)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {
            "dashboard": ServerDashboardPage(self),
            "jobs": ServerJobsPage(self),
            "datasets": ServerDatasetsPage(self),
            "logs": ServerLogsPage(self),
            "settings": ServerSettingsPage(self),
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
        hook = getattr(page, "on_show", None)
        if callable(hook):
            hook()

    def _refresh_nav_icons(self) -> None:
        palette = theme.palette()
        for key, _label, icon_name in NAV_ITEMS:
            button = self._nav_buttons.get(key)
            if button is None:
                continue
            color = "#ffffff" if button.isChecked() else palette["sidebar_text"]
            button.setIcon(theme.icon(icon_name, color, 18))

    # -------------------------------------------------------------------- theme
    def toggle_theme(self) -> None:
        self.apply_theme("dark" if self.config.theme != "dark" else "light")

    def apply_theme(self, name: str) -> None:
        self.config.theme = name
        self.config.save()
        theme.set_theme(name)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.stylesheet(name))
        self.theme_button.setText("Light theme" if name == "dark" else "Dark theme")
        self._refresh_nav_icons()
        for page in self.pages.values():
            hook = getattr(page, "rebuild_theme", None)
            if callable(hook):
                hook()

    def toast_message(self, message: str, tone: str = "info", duration: int = 5200) -> None:
        self.toast.show_message(message, tone, duration)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if getattr(self, "toast", None) is not None and self.toast.isVisible():
            self.toast._reposition()

    # ------------------------------------------------------------ server control
    def _maybe_autostart(self) -> None:
        if self.config.auto_start:
            self.start_server()

    def toggle_server(self) -> None:
        if self.running:
            self.stop_server()
        else:
            self.start_server()

    def start_server(self) -> None:
        if self.running:
            return
        self.manager.start()
        api = ApiServer(self.manager, self.config)
        api.started.connect(self._on_server_started)
        api.failed.connect(self._on_server_failed)
        api.stopped.connect(self._on_server_stopped)
        self.api_server = api
        api.start()
        self.discovery.start()
        self.state_badge.set_status("STARTING", "info")
        self.toggle_button.setEnabled(False)

    def _on_server_started(self, url: str) -> None:
        self.running = True
        self.toggle_button.setEnabled(True)
        self.toggle_button.setText("Stop server")
        self.toggle_button.setProperty("variant", "danger")
        self.toggle_button.style().unpolish(self.toggle_button)
        self.toggle_button.style().polish(self.toggle_button)
        self.state_badge.set_status("RUNNING", "success")
        self.address_label.setText(
            f"Listening on {self.config.local_ip()}:{self.config.port} · UDP discovery {DISCOVERY_PORT}"
        )
        self.sidebar_status.setText(
            f"●  Server running\n{self.config.local_ip()}:{self.config.port}\n"
            f"{self.manager.active_count()} active job(s)"
        )
        self.toast_message(f"GPUShare Server is online at {url}", "success", 7000)
        page = self.pages.get("dashboard")
        if page is not None:
            page.on_server_state(True)

    def _on_server_failed(self, message: str) -> None:
        self.running = False
        self.toggle_button.setEnabled(True)
        self.toggle_button.setText("Start server")
        self.state_badge.set_status("ERROR", "danger")
        self.address_label.setText(message)
        self.toast_message(message, "danger", 10000)
        try:
            self.discovery.stop()
        except Exception:
            pass

    def _on_server_stopped(self) -> None:
        self.running = False
        self.toggle_button.setEnabled(True)
        self.toggle_button.setText("Start server")
        self.toggle_button.setProperty("variant", "primary")
        self.toggle_button.style().unpolish(self.toggle_button)
        self.toggle_button.style().polish(self.toggle_button)
        self.state_badge.set_status("STOPPED", "danger")
        self.address_label.setText("Server is not running")
        self.sidebar_status.setText("●  Server stopped")
        page = self.pages.get("dashboard")
        if page is not None:
            page.on_server_state(False)

    def stop_server(self) -> None:
        self.state_badge.set_status("STOPPING", "warning")
        self.discovery.stop()
        if self.api_server is not None:
            self.api_server.stop()
            self.api_server = None
        self.manager.stop()
        self.running = False
        self.state_badge.set_status("STOPPED", "danger")
        self.toggle_button.setText("Start server")
        self.toggle_button.setEnabled(True)
        self.toggle_button.setProperty("variant", "primary")
        self.toggle_button.style().unpolish(self.toggle_button)
        self.toggle_button.style().polish(self.toggle_button)
        self.address_label.setText("Server is not running")
        self.sidebar_status.setText("●  Server stopped")
        self.toast_message("Server stopped. Running jobs were cancelled.", "warning")
        page = self.pages.get("dashboard")
        if page is not None:
            page.on_server_state(False)

    def restart_server_for_port_change(self) -> None:
        was_running = self.running
        if was_running:
            self.stop_server()
        self.config.save()
        if was_running:
            self.start_server()

    # -------------------------------------------------------------------- timer
    def _start_timer(self) -> None:
        self._timer = QTimer(self)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        active = [job for job in self.manager.list_jobs() if job.get("status") in ("running", "preparing", "paused")]
        if self.running:
            self.sidebar_status.setText(
                f"●  Server running\n{self.config.local_ip()}:{self.config.port}\n"
                f"{self.manager.active_count()} active · {self.manager.queue_length()} queued"
            )
        dashboard = self.pages.get("dashboard")
        if dashboard is not None and dashboard.isVisible():
            dashboard.refresh(self.manager)
        jobs_page = self.pages.get("jobs")
        if jobs_page is not None and jobs_page.isVisible():
            jobs_page.refresh_if_needed()

    # ------------------------------------------------------------------- closing
    def closeEvent(self, event) -> None:  # noqa: N802
        log.info("Shutting down server application")
        try:
            self.discovery.stop()
        except Exception:
            pass
        try:
            if self.api_server is not None:
                self.api_server.stop()
        except Exception:
            pass
        try:
            self.manager.stop()
        except Exception:
            pass
        super().closeEvent(event)
