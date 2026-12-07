"""WebSocket job monitor built on QWebSocket with automatic reconnection."""

from __future__ import annotations

import json
import logging

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtWebSockets import QWebSocket

log = logging.getLogger("gpushare.client.ws")


class JobSocket(QObject):
    """Streams live job updates for one job id."""

    job_update = Signal(dict)
    connection_changed = Signal(bool)
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._socket = QWebSocket()
        self._socket.textMessageReceived.connect(self._on_message)
        self._socket.connected.connect(self._on_connected)
        self._socket.disconnected.connect(self._on_disconnected)
        self._socket.errorOccurred.connect(self._on_error)
        self._url = QUrl()
        self._job_id = ""
        self._active = False
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setInterval(2000)
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.timeout.connect(self._reconnect)
        self._attempts = 0

    # ------------------------------------------------------------------ public
    @property
    def active(self) -> bool:
        return self._active

    def open(self, url: str, job_id: str) -> None:
        self.close()
        self._url = QUrl(url)
        self._job_id = job_id
        self._active = True
        self._attempts = 0
        self._socket.open(self._url)

    def close(self) -> None:
        self._active = False
        self._reconnect_timer.stop()
        try:
            self._socket.close()
        except Exception:
            pass

    # ------------------------------------------------------------------ slots
    def _on_connected(self) -> None:
        self._attempts = 0
        self.connection_changed.emit(True)

    def _on_disconnected(self) -> None:
        self.connection_changed.emit(False)
        if self._active and self._attempts < 30:
            self._attempts += 1
            self._reconnect_timer.start()

    def _on_error(self, error) -> None:
        message = self._socket.errorString() or str(error)
        log.debug("websocket error: %s", message)
        if self._active:
            self.failed.emit(message)

    def _reconnect(self) -> None:
        if self._active:
            self._socket.open(self._url)

    def _on_message(self, message: str) -> None:
        try:
            payload = json.loads(message)
        except json.JSONDecodeError:
            return
        if payload.get("type") == "job_update" and payload.get("job"):
            self.job_update.emit(payload["job"])
