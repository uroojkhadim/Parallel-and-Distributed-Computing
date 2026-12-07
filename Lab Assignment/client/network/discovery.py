"""LAN discovery client: broadcasts a UDP probe and collects server replies."""

from __future__ import annotations

import logging
import socket
import time
from dataclasses import dataclass

from shared.networking.protocol import (
    DISCOVER_REQUEST,
    DISCOVERY_PORT,
    ServerAnnouncement,
    broadcast_targets,
    parse_announcement,
)

log = logging.getLogger("gpushare.client.discovery")


@dataclass
class DiscoveredServer:
    name: str
    hostname: str
    ip: str
    port: int
    version: str
    gpu: str = "CPU"
    auth_required: bool = True
    status: str = "idle"

    @classmethod
    def from_announcement(cls, item: ServerAnnouncement) -> "DiscoveredServer":
        return cls(
            name=item.name,
            hostname=item.hostname,
            ip=item.ip,
            port=item.port,
            version=item.version,
            gpu=item.gpu,
            auth_required=item.auth_required,
            status=item.status,
        )

    @property
    def label(self) -> str:
        return f"{self.name} — {self.ip}:{self.port}"


def discover_servers(
    timeout: float = 2.5,
    extra_hosts: list[str] | None = None,
    port: int = DISCOVERY_PORT,
) -> list[DiscoveredServer]:
    """Broadcast a probe and collect announcements for ``timeout`` seconds."""
    found: dict[tuple[str, int], DiscoveredServer] = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", 0))
        sock.settimeout(0.25)
        targets = list(broadcast_targets())
        for host in extra_hosts or []:
            targets.append(host)
        for target in targets:
            try:
                sock.sendto(DISCOVER_REQUEST, (target, port))
            except OSError:
                continue
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                data, address = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            announcement = parse_announcement(data)
            if announcement is None:
                continue
            # trust the packet source for reachability, keep the advertised port
            ip = announcement.ip or address[0]
            if ip in ("0.0.0.0", "127.0.0.1"):
                ip = address[0]
            found[(ip, announcement.port)] = DiscoveredServer.from_announcement(announcement)
    finally:
        sock.close()
    return sorted(found.values(), key=lambda s: s.name.lower())


def probe_host(
    host: str,
    port: int,
    timeout: float = 2.0,
    discovery_port: int = DISCOVERY_PORT,
) -> DiscoveredServer | None:
    """Unicast discovery probe (manual IP entry, works when broadcast is blocked)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(timeout)
        sock.sendto(DISCOVER_REQUEST, (host, discovery_port))
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                data, address = sock.recvfrom(4096)
            except socket.timeout:
                return None
            announcement = parse_announcement(data)
            if announcement and (announcement.port == port or not port):
                return DiscoveredServer.from_announcement(announcement)
    except OSError as exc:
        log.debug("unicast discovery failed: %s", exc)
    finally:
        sock.close()
    return None
