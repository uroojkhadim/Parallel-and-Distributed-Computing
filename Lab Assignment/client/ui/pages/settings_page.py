"""Client settings: saved servers, theme, downloads and application information."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from client.ui.pages.base import BasePage
from shared.schemas.models import TrainingConfig
from shared.training.runtime import describe_torch
from shared.ui import theme
from shared.ui.widgets import Card, KeyValueRow
from shared.utils.paths import APP_VERSION, app_data_dir, config_dir, human_size, log_dir, storage_root


class SettingsPage(BasePage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Settings",
            "Connection bookmarks, appearance, storage locations and application information.",
        )
        self._build_servers()
        self._build_preferences()
        self._build_info()
        self.body.addStretch(1)

    def _build_servers(self) -> None:
        card = Card("Saved servers")
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Name", "Address", "Pairing token", ""])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setMaximumHeight(190)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        card.body().addWidget(self.table)
        hint = QLabel(
            "Tokens are stored locally so reconnecting to a known server happens automatically. "
            "Remove a server to forget its token."
        )
        hint.setProperty("role", "hint")
        hint.setWordWrap(True)
        card.body().addWidget(hint)
        self.body.addWidget(card)

    def _build_preferences(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)

        card = Card("Appearance & files")
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Theme"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Light", "light")
        self.theme_combo.addItem("Dark", "dark")
        self.theme_combo.setCurrentIndex(1 if self.window.settings.theme == "dark" else 0)
        self.theme_combo.currentIndexChanged.connect(
            lambda _: self.window.apply_theme(self.theme_combo.currentData())
        )
        theme_row.addWidget(self.theme_combo, 1)
        card.body().addLayout(theme_row)

        download_row = QHBoxLayout()
        download_row.addWidget(QLabel("Downloads"))
        self.download_edit = QLineEdit(str(self.window.settings.downloads_dir))
        self.download_edit.setReadOnly(True)
        download_row.addWidget(self.download_edit, 1)
        browse = QPushButton("Change…")
        browse.clicked.connect(self._pick_downloads)
        download_row.addWidget(browse)
        card.body().addLayout(download_row)

        reset = QPushButton("Reset training defaults")
        reset.setProperty("variant", "chip")
        reset.clicked.connect(self._reset_defaults)
        card.body().addWidget(reset, 0, Qt.AlignLeft)
        self.defaults_label = QLabel("")
        self.defaults_label.setProperty("role", "hint")
        self.defaults_label.setWordWrap(True)
        card.body().addWidget(self.defaults_label)
        row.addWidget(card, 1)

        about = Card("LAN & firewall")
        text = QLabel(
            "GPUShare uses three local ports:\n"
            "• TCP 8765 — HTTP API and WebSocket training updates\n"
            "• UDP 50505 — automatic server discovery\n\n"
            "Allow both on the Windows Firewall for private networks. The server's Settings page "
            "offers a one-click rule creation button; all traffic stays inside your LAN and no "
            "internet connection is required."
        )
        text.setWordWrap(True)
        about.body().addWidget(text)
        copy_button = QPushButton("Copy firewall command")
        copy_button.setProperty("variant", "chip")
        copy_button.clicked.connect(self._copy_firewall)
        about.body().addWidget(copy_button, 0, Qt.AlignLeft)
        row.addWidget(about, 1)
        self.body.addLayout(row)

    def _build_info(self) -> None:
        card = Card("Application information")
        info = describe_torch()
        rows = {
            "version": KeyValueRow("GPUShare Client", APP_VERSION),
            "torch": KeyValueRow(
                "PyTorch", f"{info['version']} (CUDA {info['cuda_build'] or 'n/a'})"
            ),
            "gpu": KeyValueRow(
                "Local GPU",
                info["gpu_name"] if info["cuda_available"] else "not available (CPU training)",
            ),
            "config": KeyValueRow("Configuration", str(config_dir())),
            "data": KeyValueRow("Application data", str(app_data_dir())),
            "storage": KeyValueRow("Local storage", str(storage_root("client"))),
            "logs": KeyValueRow("Logs", str(log_dir())),
        }
        for row_widget in rows.values():
            card.body().addWidget(row_widget)
        self.body.addWidget(card)

    # ------------------------------------------------------------------ events
    def on_show(self) -> None:
        self._populate_servers()
        self._update_defaults_label()

    def _populate_servers(self) -> None:
        servers = self.window.settings.servers
        self.table.setRowCount(0)
        for server in servers:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(str(server.get("name") or "GPUShare Server")))
            self.table.setItem(row, 1, QTableWidgetItem(f"{server.get('host')}:{server.get('port')}"))
            self.table.setItem(
                row, 2, QTableWidgetItem("••••••" + str(server.get("token", ""))[-4:])
            )
            button = QPushButton("Remove")
            button.setProperty("variant", "danger")
            button.clicked.connect(
                lambda _=False, host=server.get("host"), port=server.get("port"): self._remove(host, port)
            )
            self.table.setCellWidget(row, 3, button)

    def _remove(self, host: str, port: int) -> None:
        self.window.settings.forget_server(host, port)
        self._populate_servers()
        self.window.toast_message(f"Forgot server {host}:{port}", "info")

    def _pick_downloads(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose downloads folder", str(self.window.settings.downloads_dir))
        if folder:
            self.window.settings.download_dir = folder
            self.window.settings.save()
            self.download_edit.setText(folder)
            self.window.toast_message("Downloads folder updated.", "success")

    def _reset_defaults(self) -> None:
        self.window.settings.default_config = TrainingConfig().model_dump()
        self.window.settings.save()
        self._update_defaults_label()
        self.window.toast_message(
            "Training defaults restored. Reopen the Training page to see them applied.", "success"
        )

    def _update_defaults_label(self) -> None:
        config = self.window.settings.default_config or TrainingConfig().model_dump()
        self.defaults_label.setText(
            f"Defaults: {config.get('model_name')} · {config.get('epochs')} epochs · "
            f"batch {config.get('batch_size')} · lr {config.get('learning_rate')} · "
            f"{config.get('image_size')}px · split {config.get('val_split')}/{config.get('test_split')}"
        )

    def _copy_firewall(self) -> None:
        command = (
            'netsh advfirewall firewall add rule name="GPUShare Server" '
            "dir=in action=allow protocol=TCP localport=8765\n"
            'netsh advfirewall firewall add rule name="GPUShare Discovery" '
            "dir=in action=allow protocol=UDP localport=50505"
        )
        QApplication.clipboard().setText(command)
        self.window.toast_message("Firewall commands copied to the clipboard.", "success")
