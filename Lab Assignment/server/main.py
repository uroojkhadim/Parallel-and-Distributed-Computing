"""GPUShare Server entry point.

Runs as ``python -m server.main`` (development) or GPUShare_Server.exe
(PyInstaller build). The GUI stays responsive because the API, discovery
responder and training queue all run in background threads.
"""

from __future__ import annotations

import logging
import multiprocessing
import os
import sys
import traceback
from pathlib import Path

if __package__ in (None, ""):  # allow `python server/main.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QMessageBox

from shared.ui import theme
from shared.utils.logging_setup import setup_logging
from shared.utils.paths import APP_VERSION, is_frozen


def _install_exception_hook(logger: logging.Logger) -> None:
    def handle(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logger.error("Unhandled exception:\n%s", text)
        try:
            QMessageBox.critical(
                None,
                "GPUShare Server — unexpected error",
                f"{exc_type.__name__}: {exc_value}\n\nDetails were written to the application log.",
            )
        except Exception:
            pass

    sys.excepthook = handle


def main() -> int:
    multiprocessing.freeze_support()
    logger = setup_logging("server")
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GPUShare.Server.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("GPUShare Server")
    app.setApplicationDisplayName("GPUShare Server")
    app.setOrganizationName("GPUShare")
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(theme.logo_icon())
    _install_exception_hook(logger)

    from server.ui.main_window import ServerWindow

    window = ServerWindow()
    window.show_page("dashboard")
    window.show()
    logger.info("GPUShare Server %s started (frozen=%s)", APP_VERSION, is_frozen())
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
