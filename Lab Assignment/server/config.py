"""Persistent server configuration (port, name, pairing token, limits)."""

from __future__ import annotations

import json
import secrets
import socket
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from shared.networking.protocol import DEFAULT_HTTP_PORT
from shared.utils.paths import APP_VERSION, config_dir, resolve_local_ip


def _default_name() -> str:
    try:
        host = socket.gethostname()
    except OSError:
        host = "server"
    return f"GPUShare ({host})"


@dataclass
class ServerConfig:
    name: str = field(default_factory=_default_name)
    port: int = DEFAULT_HTTP_PORT
    token: str = field(default_factory=lambda: secrets.token_hex(6))
    auth_required: bool = True
    max_dataset_gb: float = 40.0
    auto_start: bool = False
    allow_cpu_jobs: bool = True
    theme: str = "light"

    @property
    def config_path(self) -> Path:
        return config_dir() / "server.json"

    @classmethod
    def load(cls) -> "ServerConfig":
        path = config_dir() / "server.json"
        if path.exists():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                known = {f.name for f in fields(cls)}
                return cls(**{k: v for k, v in payload.items() if k in known})
            except Exception:
                pass
        config = cls()
        config.save()
        return config

    def save(self) -> None:
        self.config_path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @property
    def max_dataset_bytes(self) -> int:
        return int(self.max_dataset_gb * 1024**3)

    def local_ip(self) -> str:
        return resolve_local_ip()

    def reset_token(self) -> str:
        self.token = secrets.token_hex(6)
        self.save()
        return self.token

    @property
    def version(self) -> str:
        return APP_VERSION
