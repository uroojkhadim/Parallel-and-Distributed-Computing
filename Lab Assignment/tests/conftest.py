"""Shared pytest fixtures: isolated storage, a tiny image dataset, a live API."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

CLASS_NAMES = ("cats", "dogs")


def make_images(root: Path, per_class: int = 6, size: int = 32) -> Path:
    """Create an ImageFolder-style dataset with distinct colour per class."""
    from PIL import Image

    colours = {"cats": (210, 120, 40), "dogs": (40, 120, 210)}
    for name in CLASS_NAMES:
        folder = root / name
        folder.mkdir(parents=True, exist_ok=True)
        for index in range(per_class):
            shade = tuple(min(255, c + index * 6) for c in colours[name])
            Image.new("RGB", (size, size), shade).save(folder / f"{name}_{index:02d}.png")
    return root


@pytest.fixture()
def isolated_appdata(tmp_path, monkeypatch):
    appdata = tmp_path / "appdata"
    storage = tmp_path / "storage"
    appdata.mkdir()
    storage.mkdir()
    monkeypatch.setenv("GPUShare_APPDATA", str(appdata))
    monkeypatch.setenv("GPUShare_STORAGE", str(storage))
    return appdata, storage


@pytest.fixture()
def tiny_dataset(tmp_path) -> Path:
    return make_images(tmp_path / "dataset")


@pytest.fixture()
def live_server(isolated_appdata):
    """A real FastAPI app + JobManager (training worker threads included)."""
    from fastapi.testclient import TestClient

    from server.api.app import create_app
    from server.config import ServerConfig
    from server.services.jobs import JobManager

    _, storage = isolated_appdata
    config = ServerConfig(name="pytest-server", token="0123456789ab", auth_required=True)
    config.port = 8799
    manager = JobManager(storage / "server", config)
    manager.start()
    app = create_app(manager, config)
    client = TestClient(app)
    try:
        yield client, manager, config
    finally:
        manager.stop()


def auth_headers(config) -> dict:
    return {"X-GPUShare-Token": config.token}
