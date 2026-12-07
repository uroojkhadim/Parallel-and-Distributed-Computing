"""Logging configuration shared by both applications."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from .paths import log_dir

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(role: str, level: int = logging.INFO) -> logging.Logger:
    """Configure the root logger once and return the application logger."""
    root = logging.getLogger()
    if getattr(root, "_gpushare_configured", False):
        return logging.getLogger("gpushare")

    root.setLevel(level)
    formatter = logging.Formatter(_FORMAT)

    file_handler = RotatingFileHandler(
        log_dir() / f"{role}.log",
        maxBytes=4 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    # A frozen windowed build has no console; avoid writing to a dead stream.
    if sys.stderr is not None and sys.stderr.isatty():
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        root.addHandler(console)

    root._gpushare_configured = True  # type: ignore[attr-defined]
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("matplotlib").setLevel(logging.WARNING)
    return logging.getLogger("gpushare")
