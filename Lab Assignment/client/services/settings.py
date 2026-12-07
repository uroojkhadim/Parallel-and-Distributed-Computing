"""Persistent client settings (known servers, token, defaults, theme)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from shared.utils.paths import config_dir, storage_root


@dataclass
class ClientSettings:
    servers: list[dict] = field(default_factory=list)
    theme: str = "light"
    default_config: dict = field(default_factory=dict)
    download_dir: str = ""
    last_dataset_dir: str = ""
    last_export_dir: str = ""
    last_host: str = ""
    last_port: int = 8765

    @property
    def config_path(self) -> Path:
        return config_dir() / "client.json"

    @classmethod
    def load(cls) -> "ClientSettings":
        path = config_dir() / "client.json"
        if path.exists():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                known = {f for f in cls.__dataclass_fields__}
                return cls(**{k: v for k, v in payload.items() if k in known})
            except Exception:
                pass
        settings = cls()
        settings.save()
        return settings

    def save(self) -> None:
        self.config_path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    # ------------------------------------------------------------------ servers
    def upsert_server(self, *, host: str, port: int, token: str, name: str = "") -> None:
        for entry in self.servers:
            if entry.get("host") == host and int(entry.get("port", 0)) == int(port):
                entry.update({"token": token, "name": name or entry.get("name", ""), "host": host, "port": int(port)})
                self.save()
                return
        self.servers.append({"host": host, "port": int(port), "token": token, "name": name})
        self.save()

    def find_server(self, host: str, port: int) -> dict | None:
        for entry in self.servers:
            if entry.get("host") == host and int(entry.get("port", 0)) == int(port):
                return entry
        return None

    def remember_last(self, host: str, port: int) -> None:
        self.last_host = host
        self.last_port = int(port)
        self.save()

    def forget_server(self, host: str, port: int) -> None:
        self.servers = [
            s for s in self.servers if not (s.get("host") == host and int(s.get("port", 0)) == int(port))
        ]
        self.save()

    @property
    def downloads_dir(self) -> Path:
        if self.download_dir:
            path = Path(self.download_dir)
        else:
            path = storage_root("client") / "downloads"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def work_dir(self) -> Path:
        path = storage_root("client") / "work"
        path.mkdir(parents=True, exist_ok=True)
        return path
