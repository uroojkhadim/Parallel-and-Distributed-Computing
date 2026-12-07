"""Scrollable page base class for the client."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from shared.ui.widgets import PageHeader


class BasePage(QWidget):
    def __init__(self, window, title: str, subtitle: str = "") -> None:
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        self.header = PageHeader(title, subtitle)
        layout.addWidget(self.header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0, 0, 6, 4)
        self.body.setSpacing(16)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll, 1)

    # Hooks used by the shell.
    def on_show(self) -> None:
        pass

    def on_server_connected(self) -> None:
        pass

    def rebuild_theme(self) -> None:
        pass
