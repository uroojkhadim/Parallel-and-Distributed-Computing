"""UDP discovery: broadcast probes and unicast fallback."""

from __future__ import annotations

import socket
import threading

from client.network.discovery import discover_servers, probe_host
from shared.networking.protocol import DISCOVER_REQUEST, ServerAnnouncement


def _start_responder(port: int, name: str = "unit-server") -> tuple[threading.Thread, threading.Event]:
    stop = threading.Event()

    def serve() -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
        sock.settimeout(0.2)
        try:
            while not stop.is_set():
                try:
                    data, address = sock.recvfrom(2048)
                except socket.timeout:
                    continue
                if data != DISCOVER_REQUEST:
                    continue
                announcement = ServerAnnouncement(
                    name=name,
                    hostname="unit-host",
                    ip="127.0.0.1",
                    port=8765,
                    version="1.0.0",
                    gpu="CPU",
                )
                sock.sendto(announcement.to_bytes(), address)
        finally:
            sock.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return thread, stop


def test_unicast_probe_finds_server():
    port = 51423
    thread, stop = _start_responder(port)
    try:
        found = probe_host("127.0.0.1", 8765, timeout=1.5, discovery_port=port)
        assert found is not None
        assert found.name == "unit-server"
        assert found.port == 8765
    finally:
        stop.set()
        thread.join(timeout=2)


def test_broadcast_discovery_uses_port_parameter():
    port = 51424
    thread, stop = _start_responder(port, name="broadcast-server")
    try:
        servers = discover_servers(timeout=1.2, extra_hosts=["127.0.0.1"], port=port)
        assert any(s.name == "broadcast-server" for s in servers)
    finally:
        stop.set()
        thread.join(timeout=2)
