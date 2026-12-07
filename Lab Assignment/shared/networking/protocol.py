"""Wire protocol constants and discovery helpers (pure standard library)."""

from __future__ import annotations

import json
import socket
from dataclasses import dataclass, asdict
from typing import Iterable

DISCOVERY_PORT = 50505
DEFAULT_HTTP_PORT = 8765
MAGIC = "GPUShare/1"
DISCOVER_REQUEST = b"GPUShare/1:discover"
TOKEN_HEADER = "X-GPUShare-Token"
MAX_CHUNK_SIZE = 8 * 1024 * 1024


@dataclass
class ServerAnnouncement:
    name: str
    hostname: str
    ip: str
    port: int
    version: str
    auth_required: bool = True
    gpu: str = "CPU"
    status: str = "idle"

    def to_bytes(self) -> bytes:
        payload = {"magic": MAGIC, "kind": "announce", **asdict(self)}
        return json.dumps(payload).encode("utf-8")

    @classmethod
    def from_payload(cls, payload: dict) -> "ServerAnnouncement":
        return cls(
            name=str(payload.get("name") or "GPUShare Server"),
            hostname=str(payload.get("hostname") or ""),
            ip=str(payload.get("ip") or ""),
            port=int(payload.get("port") or DEFAULT_HTTP_PORT),
            version=str(payload.get("version") or "0"),
            auth_required=bool(payload.get("auth_required", True)),
            gpu=str(payload.get("gpu") or "CPU"),
            status=str(payload.get("status") or "idle"),
        )


def parse_announcement(raw: bytes) -> ServerAnnouncement | None:
    if len(raw) > 8192:
        return None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("magic") != MAGIC:
        return None
    if payload.get("kind") != "announce":
        return None
    try:
        return ServerAnnouncement.from_payload(payload)
    except (TypeError, ValueError):
        return None


def broadcast_targets() -> Iterable[str]:
    """Global broadcast plus each interface's subnet broadcast address."""
    targets = {"255.255.255.255"}
    try:
        import psutil

        for name, addrs in psutil.net_if_addrs().items():
            if name.lower().startswith(("loopback", "lo")):
                continue
            for addr in addrs:
                if addr.family == socket.AF_INET and addr.broadcast:
                    targets.add(addr.broadcast)
    except Exception:  # psutil optional at this layer
        pass
    targets.add("127.0.0.1")
    return sorted(targets)


def server_api_base(host: str, port: int) -> str:
    return f"http://{host}:{port}"


def ws_url(host: str, port: int, path: str, token: str = "") -> str:
    base = f"ws://{host}:{port}{path}"
    if token:
        base += f"?token={token}"
    return base


def free_tcp_port(preferred: int = DEFAULT_HTTP_PORT) -> int:
    for candidate in (preferred, preferred + 1, preferred + 2, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("0.0.0.0", candidate))
                return sock.getsockname()[1]
            except OSError:
                continue
    raise OSError("no free TCP port available")
