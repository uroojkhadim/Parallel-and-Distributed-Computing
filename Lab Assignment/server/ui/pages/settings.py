"""Server settings: identity, port, limits, pairing token and firewall."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
)

from server.services.firewall import add_firewall_rules
from server.ui.pages.base import ServerPage
from shared.networking.protocol import DISCOVERY_PORT
from shared.training.runtime import describe_torch
from shared.ui import theme
from shared.ui.widgets import Card, KeyValueRow, divider
from shared.utils.paths import APP_VERSION, config_dir, log_dir


class ServerSettingsPage(ServerPage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Settings",
            "Server identity, network port, upload limits and Windows Firewall assistance.",
        )
        self._build_identity()
        self._build_network()
        self._build_info()
        self.body.addStretch(1)

    def _build_identity(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)

        card = Card("Identity & limits")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.addWidget(QLabel("Server name"), 0, 0)
        self.name_edit = QLineEdit(self.window.config.name)
        grid.addWidget(self.name_edit, 0, 1)
        grid.addWidget(QLabel("API port"), 1, 0)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(int(self.window.config.port))
        grid.addWidget(self.port_spin, 1, 1)
        grid.addWidget(QLabel("Max dataset size (GB)"), 2, 0)
        self.limit_spin = QDoubleSpinBox()
        self.limit_spin.setRange(1.0, 500.0)
        self.limit_spin.setDecimals(1)
        self.limit_spin.setValue(float(self.window.config.max_dataset_gb))
        grid.addWidget(self.limit_spin, 2, 1)
        card.body().addLayout(grid)

        card.body().addWidget(divider())
        self.auth_check = QCheckBox("Require pairing token from clients")
        self.auth_check.setChecked(bool(self.window.config.auth_required))
        card.body().addWidget(self.auth_check)
        self.cpu_check = QCheckBox("Allow CPU training jobs")
        self.cpu_check.setChecked(bool(self.window.config.allow_cpu_jobs))
        card.body().addWidget(self.cpu_check)
        self.autostart_check = QCheckBox("Start the server automatically when the application opens")
        self.autostart_check.setChecked(bool(self.window.config.auto_start))
        card.body().addWidget(self.autostart_check)

        save = QPushButton("Save settings")
        save.setProperty("variant", "primary")
        save.clicked.connect(self._save)
        card.body().addWidget(save, 0, Qt.AlignLeft)
        self.save_hint = QLabel(
            "Changing the port restarts the API server so clients have to reconnect."
        )
        self.save_hint.setProperty("role", "hint")
        self.save_hint.setWordWrap(True)
        card.body().addWidget(self.save_hint)
        row.addWidget(card, 1)

        token_card = Card("Pairing token")
        self.token_label = QLabel(self.window.config.token)
        self.token_label.setProperty("role", "mono")
        self.token_label.setStyleSheet(
            f"color: {theme.palette()['primary']}; font-family: 'Cascadia Mono', monospace; "
            "font-size: 15px; font-weight: 700;"
        )
        token_card.body().addWidget(self.token_label)
        hint = QLabel(
            "Share this token with the client once. Regenerating it disconnects existing clients "
            "until they enter the new token."
        )
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        token_card.body().addWidget(hint)
        buttons = QHBoxLayout()
        copy = QPushButton("Copy")
        copy.setProperty("variant", "chip")
        copy.clicked.connect(self._copy_token)
        buttons.addWidget(copy)
        regenerate = QPushButton("Regenerate")
        regenerate.setProperty("variant", "danger")
        regenerate.clicked.connect(self._regenerate)
        buttons.addWidget(regenerate)
        buttons.addStretch(1)
        token_card.body().addLayout(buttons)
        row.addWidget(token_card, 1)
        self.body.addLayout(row)

    def _build_network(self) -> None:
        card = Card("LAN & Windows Firewall")
        self.net_rows = {
            "ip": KeyValueRow("LAN IP address", self.window.config.local_ip()),
            "api": KeyValueRow("API port (TCP)", str(self.window.config.port)),
            "discovery": KeyValueRow("Discovery (UDP)", str(DISCOVERY_PORT)),
            "rule": KeyValueRow("Firewall rules", "not created by GPUShare"),
        }
        for row_widget in self.net_rows.values():
            card.body().addWidget(row_widget)
        text = QLabel(
            "GPUShare never disables Windows Firewall. Press the button below to create inbound "
            "allow-rules for private and domain networks — Windows shows its own administrator prompt."
        )
        text.setProperty("role", "hint")
        text.setWordWrap(True)
        card.body().addWidget(text)
        buttons = QHBoxLayout()
        firewall = QPushButton("Create firewall rules")
        firewall.setProperty("variant", "primary")
        firewall.clicked.connect(self._create_rules)
        buttons.addWidget(firewall)
        copy = QPushButton("Copy netsh commands")
        copy.setProperty("variant", "chip")
        copy.clicked.connect(self._copy_commands)
        buttons.addWidget(copy)
        buttons.addStretch(1)
        card.body().addLayout(buttons)
        self.body.addWidget(card)

    def _build_info(self) -> None:
        card = Card("Application information")
        info = describe_torch()
        rows = {
            "version": KeyValueRow("GPUShare Server", APP_VERSION),
            "torch": KeyValueRow("PyTorch", f"{info['version']} · CUDA {info['cuda_build'] or 'n/a'}"),
            "gpu": KeyValueRow("GPU", info["gpu_name"] if info["cuda_available"] else "CPU only"),
            "storage": KeyValueRow("Storage", str(self.window.manager.storage)),
            "config": KeyValueRow("Configuration", str(config_dir())),
            "logs": KeyValueRow("Logs", str(log_dir())),
        }
        for row_widget in rows.values():
            card.body().addWidget(row_widget)
        self.body.addWidget(card)

    # ------------------------------------------------------------------ actions
    def on_show(self) -> None:
        self.token_label.setText(self.window.config.token)
        self.net_rows["ip"].set_value(self.window.config.local_ip())
        self.net_rows["api"].set_value(str(self.window.config.port))
        self.port_spin.setValue(int(self.window.config.port))
        self.name_edit.setText(self.window.config.name)
        self.limit_spin.setValue(float(self.window.config.max_dataset_gb))

    def _save(self) -> None:
        config = self.window.config
        port_changed = int(self.port_spin.value()) != int(config.port)
        config.name = self.name_edit.text().strip() or config.name
        config.port = int(self.port_spin.value())
        config.max_dataset_gb = float(self.limit_spin.value())
        config.auth_required = self.auth_check.isChecked()
        config.allow_cpu_jobs = self.cpu_check.isChecked()
        config.auto_start = self.autostart_check.isChecked()
        config.save()
        self.window.toast_message("Settings saved.", "success")
        if port_changed:
            self.window.restart_server_for_port_change()
            self.window.toast_message(
                f"API server restarted on port {config.port}.", "info"
            )
        self.on_show()

    def _copy_token(self) -> None:
        QApplication.clipboard().setText(self.window.config.token)
        self.window.toast_message("Pairing token copied.", "success")

    def _regenerate(self) -> None:
        answer = QMessageBox.question(
            self,
            "Regenerate token",
            "Generate a new pairing token? Connected clients must enter the new token.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        token = self.window.config.reset_token()
        self.token_label.setText(token)
        self.window.toast_message("New pairing token generated.", "success")

    def _create_rules(self) -> None:
        ok, message = add_firewall_rules(self.window.config.port, DISCOVERY_PORT)
        self.net_rows["rule"].set_value("created" if ok else "not created")
        self.window.toast_message(message, "success" if ok else "warning", 12000)

    def _copy_commands(self) -> None:
        commands = (
            f'netsh advfirewall firewall add rule name="GPUShare Server" dir=in action=allow '
            f"protocol=TCP localport={self.window.config.port}\n"
            f'netsh advfirewall firewall add rule name="GPUShare Discovery" dir=in action=allow '
            f"protocol=UDP localport={DISCOVERY_PORT}"
        )
        QApplication.clipboard().setText(commands)
        self.window.toast_message("netsh commands copied to the clipboard.", "success")
