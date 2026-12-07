"""UDP LAN discovery responder: answers GPUShare discovery broadcasts."""

from __future__ import annotations

import logging
import socket
import threading

from shared.networking.protocol import DISCOVER_REQUEST, DISCOVERY_PORT, ServerAnnouncement

log = logging.getLogger("gpushare.discovery")


class DiscoveryResponder:
    def __init__(self, get_announcement, port: int = DISCOVERY_PORT) -> None:
        self.get_announcement = get_announcement
        self.port = port
        self.sock: socket.socket | None = None
        self.thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> bool:
        if self.thread and self.thread.is_alive():
            return True
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(("", self.port))
            sock.settimeout(0.5)
        except OSError as exc:
            log.warning("LAN discovery unavailable on UDP %s: %s", self.port, exc)
            return False
        self.sock = sock
        self._stop.clear()
        self.thread = threading.Thread(target=self._loop, name="discovery", daemon=True)
        self.thread.start()
        log.info("LAN discovery responder listening on UDP %s", self.port)
        return True

    def stop(self) -> None:
        self._stop.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2.0)
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def _loop(self) -> None:
        assert self.sock is not None
        while not self._stop.is_set():
            try:
                data, address = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break
            if data.strip() != DISCOVER_REQUEST:
                continue
            try:
                announcement: ServerAnnouncement = self.get_announcement()
                self.sock.sendto(announcement.to_bytes(), address)
                log.debug("Answered discovery from %s", address[0])
            except OSError:
                continue
            except Exception:
                log.exception("discovery reply failed")
