"""Runs the GPUShare FastAPI application inside a background thread."""

from __future__ import annotations

import asyncio
import logging

from PySide6.QtCore import QObject, Signal

log = logging.getLogger("gpushare.server_thread")


class ApiServer(QObject):
    started = Signal(str)
    stopped = Signal()
    failed = Signal(str)

    def __init__(self, manager, config, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.config = config
        self.server = None
        self.thread = None
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def running(self) -> bool:
        return bool(self.server and getattr(self.server, "started", False))

    def start(self) -> None:
        if self.thread is not None and self.thread.is_alive():
            return
        import threading

        import uvicorn

        from server.api.app import create_app

        app = create_app(self.manager, self.config)
        uvicorn_config = uvicorn.Config(
            app,
            host="0.0.0.0",
            port=int(self.config.port),
            log_level="warning",
            access_log=False,
            lifespan="off",
            ws_ping_interval=20,
            ws_ping_timeout=20,
        )
        self.server = uvicorn.Server(uvicorn_config)
        self.thread = threading.Thread(target=self._run, name="api-server", daemon=True)
        self.thread.start()

    def _run(self) -> None:
        try:
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            self._loop.run_until_complete(self._serve())
        except Exception as exc:
            log.exception("API server crashed")
            self.failed.emit(f"Server failed to start on port {self.config.port}: {exc}")
        finally:
            try:
                if self._loop is not None and not self._loop.is_closed():
                    self._loop.close()
            except Exception:
                pass
            self._loop = None
            self.stopped.emit()

    async def _serve(self) -> None:
        assert self.server is not None
        task = asyncio.create_task(self.server.serve())
        checks = 0
        while not self.server.started and checks < 200:
            await asyncio.sleep(0.05)
            checks += 1
        if not self.server.started:
            self.failed.emit(
                f"Could not bind port {self.config.port}. Close the application using it or choose another port."
            )
            self.server.should_exit = True
        else:
            self.started.emit(f"http://{self.config.local_ip()}:{self.config.port}")
            log.info("API listening on 0.0.0.0:%s", self.config.port)
        await task

    def stop(self, timeout: float = 6.0) -> None:
        if self.server is not None:
            self.server.should_exit = True
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=timeout)
        self.server = None
        self.thread = None
