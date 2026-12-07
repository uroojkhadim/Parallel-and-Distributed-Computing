"""Server log viewer with tail refresh."""

from __future__ import annotations

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

from server.ui.pages.base import ServerPage
from shared.ui.widgets import Card, LogView
from shared.utils.paths import log_dir


class ServerLogsPage(ServerPage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Logs",
            "Rotating application log written next to the configuration (4 MB per file, 3 backups).",
        )
        open_folder = QPushButton("Open log folder")
        open_folder.setProperty("variant", "chip")
        open_folder.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_dir())))
        )
        self.header.add_action(open_folder)

        card = Card("server.log")
        self.path_label = QLabel(str(log_dir() / "server.log"))
        self.path_label.setProperty("role", "mono")
        card.body().addWidget(self.path_label)
        self.view = LogView(max_lines=4000)
        self.view.setMinimumHeight(420)
        card.body().addWidget(self.view)
        self.body.addWidget(card)
        self.body.addStretch(1)

        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        path = log_dir() / "server.log"
        if not path.exists():
            self.view.setPlainText("No log file has been written yet.")
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                lines = handle.readlines()[-600:]
            self.view.set_lines([line.rstrip() for line in lines])
        except OSError as exc:
            self.view.setPlainText(f"Cannot read the log file: {exc}")
