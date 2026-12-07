"""Filesystem layout for GPUShare.

Data that must survive application restarts (configuration, pairing token,
job index, datasets, models, reports) is stored outside the installation
folder:

* Frozen (PyInstaller) builds  -> %LOCALAPPDATA%\\GPUShare\\<role>\\storage
* Development runs             -> <project>/storage (server) or
                                  <project>/storage/client_local (client)

Both locations can be redirected with GPUShare_STORAGE / GPUShare_APPDATA.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "GPUShare"
APP_TITLE = "GPUShare"
APP_SUBTITLE = "LAN-Based Remote AI Computing Platform"
APP_VERSION = "1.0.0"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def project_root() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def executable_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return project_root()


def resource_root() -> Path:
    """Root for bundled read-only resources (assets)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return project_root()


def assets_dir() -> Path:
    return resource_root() / "assets"


def app_data_dir() -> Path:
    override = os.environ.get("GPUShare_APPDATA")
    if override:
        base = Path(override)
    else:
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / ".gpushare"
        base = base / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def storage_root(role: str) -> Path:
    """role is 'server' or 'client'."""
    override = os.environ.get("GPUShare_STORAGE")
    if override:
        root = Path(override) / role
    elif is_frozen():
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local else app_data_dir()
        root = base / APP_NAME / role / "storage"
    else:
        project_storage = project_root() / "storage"
        root = project_storage if role == "server" else project_storage / "client_local"
    root.mkdir(parents=True, exist_ok=True)
    for sub in ("datasets", "jobs", "models", "reports", "uploads", "logs"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def config_dir() -> Path:
    path = app_data_dir() / "config"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def icon_path(name: str = "gpushare.ico") -> Path:
    candidate = assets_dir() / "icons" / name
    if candidate.exists():
        return candidate
    return assets_dir() / "icons" / "gpushare.png"


def human_size(num_bytes: float) -> str:
    value = float(num_bytes or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(value) < 1024.0 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{value:.1f} TB"


def human_duration(seconds: float) -> str:
    seconds = max(0, int(seconds or 0))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def resolve_local_ip() -> str:
    """Best-effort primary LAN IPv4 address (works offline)."""
    import socket

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("10.255.255.255", 1))
            return sock.getsockname()[0]
        finally:
            sock.close()
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
